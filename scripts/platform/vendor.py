#!/usr/bin/env python3
"""Vendor the mvp-dev platform release into OSE (ADR-0008, OSE-016). Standard library only.

  python -I scripts/platform/vendor.py check [ROOT]
  python -I scripts/platform/vendor.py import --tag vX.Y.Z [--source URL|PATH] [--adopt-existing]

OSE pins one platform release in ose.lock.json (component "mvp-dev": tag, commit,
version and the sha256 of the release's MANIFEST.json). The release's files are vendored
at their platform paths, except the paths listed in the entry's "not_vendored"; the
release manifest is kept at upstream/platform/MANIFEST.json and its LICENSE at
upstream/platform/LICENSE.

check   Fails (exit 1, each problem named) if the kept manifest's sha256 or version
        differs from the pin, or if any vendored file or the LICENSE copy is missing or
        differs from the manifest. A local edit to a platform file is therefore a
        failing check, not a fork; platform changes are made in mvp-dev.
import  Clones the release tag from --source (default: the pin's source_url) and
        verifies the whole release contract (R16-1): MANIFEST.json lists exactly the
        tag's tracked files except itself, each once, as regular files with matching
        sha256, and the tag, VERSION and manifest version agree. The kept manifest of
        the current release must match the pin before it is trusted as the list of
        files OSE may replace or delete (R16-3); without one, only --adopt-existing
        (the initial cut-over) may import. Every path to be written or removed is
        checked before anything changes (R16-2): it must stay inside OSE, with no
        link or junction on the way and no existing file where a directory is
        needed. Then it copies the vendored files (each written beside its target
        and renamed into place), removes files the previous release vendored and
        this one does not, keeps the manifest and LICENSE, and updates the pin in
        ose.lock.json. It refuses to overwrite an existing OSE file that the previous
        release did not vendor, unless the bytes are identical or --adopt-existing is
        given (used once, at the cut-over, for files that were OSE's platform files).
        A refusal changes nothing in OSE.

Exit status: 0 ok; 1 check or verification failure; 2 usage or environment error.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
LOCK = "ose.lock.json"
COMPONENT = "mvp-dev"
KEPT_MANIFEST = "upstream/platform/MANIFEST.json"
KEPT_LICENSE = "upstream/platform/LICENSE"
SCHEMA = 2
SHA256 = re.compile(r"^[0-9a-f]{64}$")
FILE_MODES = {"100644", "100755"}


class Failure(Exception):
    """Verification failed (exit 1)."""


class UsageError(Exception):
    """Bad arguments or environment (exit 2)."""


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise UsageError(f"cannot read {path}: {e}") from e


def pin(lock: dict) -> dict:
    for c in lock.get("components", []):
        if c.get("name") == COMPONENT:
            return c
    raise UsageError(f"{LOCK} has no '{COMPONENT}' component")


def safe(rel) -> str:
    """rel if it is a plain relative POSIX path that means the same on Windows."""
    bad = not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel or ":" in rel
    if not bad:
        parts = rel.split("/")
        bad = any(x in ("", ".", "..") or x != x.strip() or x.endswith(".") or any(ord(ch) < 32 for ch in x)
                  for x in parts)
    if bad:
        raise Failure(f"unsafe path in manifest: {rel!r}")
    return rel


def entries(manifest: dict) -> dict[str, str]:
    """path -> sha256 for every manifest entry; each path safe and listed once."""
    files = manifest.get("files")
    if not isinstance(files, list):
        raise Failure("manifest 'files' is not a list")
    out: dict[str, str] = {}
    folded: set[str] = set()
    for f in files:
        if not isinstance(f, dict) or not SHA256.match(str(f.get("sha256", ""))):
            raise Failure(f"bad manifest entry: {f!r}")
        rel = safe(f.get("path"))
        if rel.casefold() in folded:
            raise Failure(f"path listed twice in manifest: {rel}")
        folded.add(rel.casefold())
        out[rel] = f["sha256"]
    return out


def vendored(manifest: dict, entry: dict) -> dict[str, str]:
    """path -> sha256 of the files OSE vendors from this release."""
    skip = set(entry.get("not_vendored", []))
    return {rel: h for rel, h in entries(manifest).items() if rel not in skip}


def is_link(p: Path) -> bool:
    """True for a symlink, or on Windows for any reparse point (junctions included).

    Uses os.lstat, not Path.is_junction (Python 3.12+), so the check keeps its
    junction protection on every supported Python (3.9+, R16-4)."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def unsafe_path(root: Path, rel: str) -> str | None:
    """Why root/rel cannot safely hold a regular file, or None (R16-2).

    Walks from root: no component may be a link or junction, an existing ancestor
    must be a directory and an existing leaf a regular file, and the resolved path
    must stay inside root."""
    cur = root
    parts = rel.split("/")
    for i, part in enumerate(parts):
        cur = cur / part
        shown = "/".join(parts[:i + 1])
        if is_link(cur):
            return f"{rel}: {shown} is a link or junction"
        if not cur.exists():
            break
        if i < len(parts) - 1 and not cur.is_dir():
            return f"{rel}: {shown} exists and is not a directory"
        if i == len(parts) - 1 and not cur.is_file():
            return f"{rel}: exists and is not a regular file"
    try:
        (root / rel).resolve().relative_to(root.resolve())
    except ValueError:
        return f"{rel}: resolves outside {root}"
    return None


def license_hash(manifest: dict) -> str | None:
    return next((f["sha256"] for f in manifest.get("files", []) if f["path"] == "LICENSE"), None)


def check(root: Path) -> list[str]:
    """Problems with the vendored release in root; [] when it matches the pin."""
    lock_path = root / LOCK
    if not lock_path.is_file():
        return [f"{LOCK}: missing"]
    try:
        entry = pin(read_json(lock_path))
    except UsageError as e:
        return [str(e)]
    mpath = root / KEPT_MANIFEST
    if not mpath.is_file():
        return [f"{KEPT_MANIFEST}: missing"]
    raw = mpath.read_bytes()
    errs = []
    if sha256_bytes(raw) != entry.get("manifest_sha256"):
        errs.append(f"{KEPT_MANIFEST}: sha256 differs from the {LOCK} pin")
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return errs + [f"{KEPT_MANIFEST}: invalid JSON: {e}"]
    if manifest.get("version") != entry.get("version"):
        errs.append(f"{KEPT_MANIFEST}: version {manifest.get('version')!r} differs from the pin {entry.get('version')!r}")
    try:
        files = vendored(manifest, entry)
    except (Failure, AttributeError) as e:
        return errs + [f"{KEPT_MANIFEST}: {e}"]
    for rel, h in sorted(files.items()):
        p = root / rel
        why = unsafe_path(root, rel)
        if why:
            errs.append(f"vendored platform path unsafe: {why}")
        elif not p.is_file():
            errs.append(f"vendored platform file missing: {rel}")
        elif sha256_bytes(p.read_bytes()) != h:
            errs.append(f"vendored platform file differs from mvp-dev {entry.get('version')}: {rel} "
                        "(make platform changes in mvp-dev)")
    for rel in (KEPT_MANIFEST, KEPT_LICENSE):
        why = unsafe_path(root, rel)
        if why:
            errs.append(f"unsafe path: {why}")
    lh = license_hash(manifest)
    lp = root / KEPT_LICENSE
    if lh and (not lp.is_file() or sha256_bytes(lp.read_bytes()) != lh):
        errs.append(f"{KEPT_LICENSE}: missing or differs from the release LICENSE")
    return errs


def fetch(source: str, tag: str, dest: Path) -> str:
    """Clone tag into dest; return the commit it points to."""
    git = shutil.which("git")
    if not git:
        raise UsageError("git not found")
    p = subprocess.run([git, "-c", "core.autocrlf=false", "clone", "-q", "--depth", "1", "--branch", tag,
                        "--", source, str(dest)], capture_output=True, text=True)
    if p.returncode:
        raise UsageError(f"git clone {source} {tag}: {p.stderr.strip()}")
    p = subprocess.run([git, "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    return p.stdout.strip()


def tracked(tree: Path) -> dict[str, str]:
    """path -> git mode of every file tracked at the release commit."""
    p = subprocess.run([shutil.which("git") or "git", "-C", str(tree), "ls-files", "-s", "-z"],
                       capture_output=True, check=True)
    out = {}
    for rec in p.stdout.decode("utf-8").split("\0"):
        if rec:
            meta, path = rec.split("\t", 1)
            out[path] = meta.split()[0]
    return out


def verify_release(tree: Path, tag: str) -> tuple[dict, bytes]:
    """The release's manifest and its bytes, after checking the whole release contract."""
    raw = (tree / "MANIFEST.json").read_bytes()
    try:
        m = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise Failure(f"release MANIFEST.json is not valid JSON: {e}") from e
    if not isinstance(m, dict) or m.get("name") != COMPONENT or m.get("manifest_schema") != SCHEMA:
        raise Failure(f"release manifest is not a {COMPONENT} schema-{SCHEMA} manifest")
    version = m.get("version")
    try:
        file_version = (tree / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        file_version = None
    if not isinstance(version, str) or tag != "v" + version or file_version != version:
        raise Failure(f"tag {tag}, VERSION {file_version!r} and manifest version {version!r} do not agree")
    listed = entries(m)
    modes = tracked(tree)
    modes.pop("MANIFEST.json", None)
    errs = [f"tracked but not in the manifest: {p}" for p in sorted(set(modes) - set(listed))]
    errs += [f"in the manifest but not tracked: {p}" for p in sorted(set(listed) - set(modes))]
    errs += [f"not a regular file in the release (mode {modes[p]}): {p}" for p in sorted(modes)
             if p in listed and modes[p] not in FILE_MODES]
    errs += [f"differs from the manifest: {p}" for p, h in sorted(listed.items())
             if p in modes and modes[p] in FILE_MODES and sha256_bytes((tree / p).read_bytes()) != h]
    if errs:
        raise Failure("release does not match its own manifest: " + "; ".join(errs))
    return m, raw


def kept_manifest(root: Path, entry: dict, adopt: bool) -> dict[str, str]:
    """The files the current release vendored, from a kept manifest that matches the pin (R16-3)."""
    mpath = root / KEPT_MANIFEST
    why = unsafe_path(root, KEPT_MANIFEST)
    if why:
        raise Failure(f"unsafe path: {why}")
    if not mpath.is_file():
        if adopt:
            return {}          # the initial cut-over: nothing vendored yet
        raise Failure(f"{KEPT_MANIFEST} is missing; only the initial cut-over (--adopt-existing) "
                      "may import without the current release's manifest")
    raw = mpath.read_bytes()
    if sha256_bytes(raw) != entry.get("manifest_sha256"):
        raise Failure(f"{KEPT_MANIFEST} does not match the {LOCK} pin; restore it (git checkout) before importing")
    try:
        return vendored(json.loads(raw.decode("utf-8")), entry)
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError) as e:
        raise Failure(f"{KEPT_MANIFEST}: {e}") from e


def do_import(root: Path, tag: str, source: str | None, adopt: bool) -> int:
    lock_path = root / LOCK
    lock = read_json(lock_path)
    entry = pin(lock)
    source = source or entry["source_url"]
    old = kept_manifest(root, entry, adopt)
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "release"
        commit = fetch(source, tag, tree)
        manifest, raw = verify_release(tree, tag)
        new = vendored(manifest, entry)
        removed = sorted(set(old) - set(new))
        # preflight: every path written or removed, before any change (R16-2)
        problems = [why for rel in [*sorted(new), *removed, KEPT_MANIFEST, KEPT_LICENSE, LOCK]
                    if (why := unsafe_path(root, rel))]
        if problems:
            raise Failure("unsafe destination: " + "; ".join(problems))
        clash = [rel for rel in sorted(new) if rel not in old and (root / rel).is_file()
                 and (root / rel).read_bytes() != (tree / rel).read_bytes()]
        if clash and not adopt:
            raise Failure("would overwrite OSE files the previous release did not vendor "
                          f"(use --adopt-existing only at the cut-over): {clash}")
        changed = [rel for rel in sorted(new) if not (root / rel).is_file()
                   or (root / rel).read_bytes() != (tree / rel).read_bytes()]
        writes = [(rel, (tree / rel).read_bytes()) for rel in changed] + [(KEPT_MANIFEST, raw)]
        if (tree / "LICENSE").is_file():
            writes.append((KEPT_LICENSE, (tree / "LICENSE").read_bytes()))
        entry.update({"version": manifest["version"], "tag": tag, "commit": commit,
                      "manifest_sha256": sha256_bytes(raw),
                      "verified_date": datetime.date.today().isoformat(),
                      "verified_by": f"scripts/platform/vendor.py import --tag {tag}"})
        writes.append((LOCK, (json.dumps(lock, indent=2, ensure_ascii=False) + "\n").encode("utf-8")))
    apply(root, writes, removed)
    errs = check(root)
    for e in errs:
        print(f"vendor: {e}", file=sys.stderr)
    print(f"vendor: {COMPONENT} {tag} ({commit[:12]}): {len(new)} vendored files, "
          f"{len(changed)} changed, {len(removed)} removed{', adopted: ' + str(clash) if clash else ''}")
    for rel in changed:
        print(f"  updated {rel}")
    for rel in removed:
        print(f"  removed {rel}")
    return 1 if errs else 0


METADATA = (KEPT_MANIFEST, KEPT_LICENSE, LOCK)


def remove(path: Path) -> None:
    """Remove a dropped platform file (a seam for the R16-5 failure regression)."""
    path.unlink(missing_ok=True)


def stage(dest: Path, data: bytes) -> Path:
    """Write data to a new, uniquely named file beside dest and return its path.

    The file is created exclusively (mkstemp: O_CREAT|O_EXCL), so an existing file
    or link is never opened or overwritten (R16-2)."""
    fd, name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".vendor-tmp", dir=dest.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except BaseException:
        os.unlink(name)
        raise
    return Path(name)


def apply(root: Path, writes: list[tuple[str, bytes]], removed: list[str]) -> None:
    """Stage every write, rename the platform files into place, remove dropped
    files, and only then rename the completion metadata (kept manifest, LICENSE,
    lock; the lock last).

    A staging failure changes nothing: only files and directories this call created
    are removed. If a rename or removal fails, the old pin and kept manifest stay
    in place, so `check` fails until the import is repeated (R16-5)."""
    staged: list[tuple[Path, Path]] = []
    made: list[Path] = []

    def discard() -> None:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
        for d in reversed(made):
            try:
                d.rmdir()
            except OSError:
                pass

    try:
        for rel, data in sorted(writes, key=lambda w: (w[0] in METADATA, METADATA.index(w[0]) if w[0] in METADATA else 0)):
            dest = root / rel
            missing = [d for d in [dest.parent, *dest.parent.parents] if d.is_relative_to(root) and not d.exists()]
            for d in reversed(missing):
                d.mkdir()
                made.append(d)
            staged.append((stage(dest, data), dest))
    except OSError as e:
        discard()
        raise Failure(f"could not stage the import, nothing changed: {e}") from e
    payload = [(t, d) for t, d in staged if d.relative_to(root).as_posix() not in METADATA]
    meta = [(t, d) for t, d in staged if d.relative_to(root).as_posix() in METADATA]
    try:
        for tmp, dest in payload:
            os.replace(tmp, dest)
        for rel in removed:
            remove(root / rel)
    except OSError as e:
        for tmp, _ in meta:
            tmp.unlink(missing_ok=True)
        for tmp, _ in payload:
            tmp.unlink(missing_ok=True)
        raise Failure(f"import incomplete ({e}); the pin and kept manifest were not updated, so "
                      "`vendor.py check` fails until the import is repeated") from e
    for tmp, dest in meta:
        os.replace(tmp, dest)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("root", nargs="?", type=Path, default=ROOT)
    i = sub.add_parser("import")
    i.add_argument("--tag", required=True)
    i.add_argument("--source")
    i.add_argument("--root", type=Path, default=ROOT)
    i.add_argument("--adopt-existing", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            errs = check(a.root)
            for e in errs:
                print(f"vendor: {e}", file=sys.stderr)
            if not errs:
                print("vendor: OK")
            return 1 if errs else 0
        return do_import(a.root, a.tag, a.source, a.adopt_existing)
    except Failure as e:
        print(f"vendor: {e}", file=sys.stderr)
        return 1
    except UsageError as e:
        print(f"vendor: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
