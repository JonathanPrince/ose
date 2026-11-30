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
import  Clones the release tag from --source (default: the pin's source_url), verifies
        every file of the release against its own MANIFEST.json, then copies the
        vendored files into OSE, removes files the previous release vendored and this
        one does not, keeps the manifest and LICENSE, and updates the pin in
        ose.lock.json. It refuses to overwrite an existing OSE file that the previous
        release did not vendor, unless the bytes are identical or --adopt-existing is
        given (used once, at the cut-over, for files that were OSE's platform files).
        Nothing in OSE is changed when a check fails.

Exit status: 0 ok; 1 check or verification failure; 2 usage or environment error.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import shutil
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


def safe(rel: str) -> str:
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or not p.parts or "\\" in rel or ":" in rel:
        raise Failure(f"unsafe path in manifest: {rel!r}")
    return rel


def vendored(manifest: dict, entry: dict) -> dict[str, str]:
    """path -> sha256 of the files OSE vendors from this release."""
    skip = set(entry.get("not_vendored", []))
    return {safe(f["path"]): f["sha256"] for f in manifest.get("files", []) if f["path"] not in skip}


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
    except Failure as e:
        return errs + [str(e)]
    for rel, h in sorted(files.items()):
        p = root / rel
        if not p.is_file():
            errs.append(f"vendored platform file missing: {rel}")
        elif sha256_bytes(p.read_bytes()) != h:
            errs.append(f"vendored platform file differs from mvp-dev {entry.get('version')}: {rel} "
                        "(make platform changes in mvp-dev)")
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


def verify_release(tree: Path, tag: str) -> tuple[dict, bytes]:
    raw = (tree / "MANIFEST.json").read_bytes()
    m = json.loads(raw.decode("utf-8"))
    if m.get("name") != COMPONENT or m.get("manifest_schema") != SCHEMA:
        raise Failure(f"release manifest is not a {COMPONENT} schema-{SCHEMA} manifest")
    if "v" + str(m.get("version")) != tag:
        raise Failure(f"release manifest version {m.get('version')!r} does not match tag {tag}")
    bad = [f["path"] for f in m["files"]
           if not (tree / safe(f["path"])).is_file() or sha256_bytes((tree / f["path"]).read_bytes()) != f["sha256"]]
    if bad:
        raise Failure(f"release tree does not match its own manifest: {bad}")
    return m, raw


def do_import(root: Path, tag: str, source: str | None, adopt: bool) -> int:
    lock_path = root / LOCK
    lock = read_json(lock_path)
    entry = pin(lock)
    source = source or entry["source_url"]
    old = {}
    if (root / KEPT_MANIFEST).is_file():
        old = vendored(read_json(root / KEPT_MANIFEST), entry)
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "release"
        commit = fetch(source, tag, tree)
        manifest, raw = verify_release(tree, tag)
        new = vendored(manifest, entry)
        # refuse before changing anything
        clash = [rel for rel in sorted(new) if rel not in old and (root / rel).exists()
                 and (not (root / rel).is_file() or (root / rel).read_bytes() != (tree / rel).read_bytes())]
        if clash and not adopt:
            raise Failure("would overwrite OSE files the previous release did not vendor "
                          f"(use --adopt-existing only at the cut-over): {clash}")
        changed = [rel for rel in sorted(new) if not (root / rel).is_file()
                   or (root / rel).read_bytes() != (tree / rel).read_bytes()]
        removed = sorted(set(old) - set(new))
        for rel in changed:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(tree / rel, root / rel)
        for rel in removed:
            if (root / rel).is_file():
                (root / rel).unlink()
        (root / KEPT_MANIFEST).parent.mkdir(parents=True, exist_ok=True)
        (root / KEPT_MANIFEST).write_bytes(raw)
        if (tree / "LICENSE").is_file():
            shutil.copyfile(tree / "LICENSE", root / KEPT_LICENSE)
    entry.update({"version": manifest["version"], "tag": tag, "commit": commit,
                  "manifest_sha256": sha256_bytes(raw),
                  "verified_date": datetime.date.today().isoformat(),
                  "verified_by": f"scripts/platform/vendor.py import --tag {tag}"})
    lock_path.write_bytes((json.dumps(lock, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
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
