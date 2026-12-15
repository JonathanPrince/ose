#!/usr/bin/env python3
"""Fetch a pinned upstream source into the cache outside Git (ADR-0004 decisions 4-5).

OSE-211: OSE compiles some upstream files unchanged (ADR-0012 R2) without
vendoring them. The component's entry in ose.lock.json names one release
asset (url, sha256), the archive's top directory (archive_root) and the files
used (files: path, sha256). This script:

  1. downloads the asset to artifacts/cache/<name>/, unless the cached copy
     already has the lock's sha256 (an https URL only; --asset uses a local
     copy instead, for offline use and the host tests);
  2. refuses an asset whose sha256 differs from the lock;
  3. extracts only the files listed, each of which must be a regular member
     at archive_root/<path> (no link, device, absolute path or '..');
  4. refuses an extracted file whose sha256 differs from the lock, and writes
     the files under artifacts/cache/<name>/<version>/.

The download is untrusted data: it is only hashed and read by tarfile; it is
never run and nothing else in it is extracted. Run with python -I.

Usage:
  python -I scripts/upstream/fetch.py [--lock F] [--cache D] [--asset F] NAME
  python -I scripts/upstream/fetch.py --verify [--lock F] [--cache D] NAME
      (offline: check the extracted files against the lock; print their dir)
Exit status: 0 ok, 1 refused or failed, 2 usage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHA256 = re.compile(r"^[0-9a-f]{64}$")
CHUNK = 1 << 16
MAX_ASSET = 64 << 20          # bytes; musl 1.2.5 is about 1.1 MiB
MAX_FILE = 4 << 20


class Refused(Exception):
    pass


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def safe_rel(path: str) -> str:
    """A relative POSIX path with no empty, '.' or '..' part; else Refused."""
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        raise Refused(f"unsafe path {path!r}")
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts) or ":" in parts[0]:
        raise Refused(f"unsafe path {path!r}")
    return path


def entry(lock: Path, name: str) -> dict:
    d = json.loads(lock.read_text(encoding="utf-8"))
    for c in d.get("components", []):
        if c.get("name") == name:
            break
    else:
        raise Refused(f"{lock.name}: no component {name!r}")
    arts = c.get("artifacts") or []
    if len(arts) != 1 or not SHA256.match(str(arts[0].get("sha256", ""))):
        raise Refused(f"{name}: needs exactly one artifact with a 64-hex sha256")
    files = c.get("files") or []
    if not files:
        raise Refused(f"{name}: no 'files' listed")
    for f in files:
        safe_rel(f.get("path"))
        if not SHA256.match(str(f.get("sha256", ""))):
            raise Refused(f"{name}: file {f.get('path')!r} needs a 64-hex sha256")
    safe_rel(str(c.get("archive_root", "")))
    safe_rel(str(c.get("version", "")))
    return c


def download(url: str, dest: Path) -> None:
    if not url.startswith("https://"):
        raise Refused(f"only https downloads are allowed: {url}")
    part = dest.with_name(dest.name + ".part")
    n = 0
    with urllib.request.urlopen(url, timeout=120) as r, open(part, "wb") as f:
        for b in iter(lambda: r.read(CHUNK), b""):
            n += len(b)
            if n > MAX_ASSET:
                f.close()
                part.unlink()
                raise Refused(f"{url}: larger than {MAX_ASSET} bytes")
            f.write(b)
    os.replace(part, dest)


def fetch(c: dict, cache: Path, asset: Path | None) -> Path:
    name = c["name"]
    art = c["artifacts"][0]
    comp = cache / name
    comp.mkdir(parents=True, exist_ok=True)
    cached = comp / safe_rel(posixpath.basename(art["url"]))
    if asset is not None:
        src = asset
    else:
        if not (cached.is_file() and sha256_file(cached) == art["sha256"]):
            download(art["url"], cached)
        src = cached
    got = sha256_file(src)
    if got != art["sha256"]:
        if src == cached:
            cached.unlink()
        raise Refused(f"{name}: asset sha256 {got} differs from the lock {art['sha256']}")
    out = comp / c["version"]
    want = {f"{c['archive_root']}/{f['path']}": f for f in c["files"]}
    found: dict[str, bytes] = {}
    with tarfile.open(src, "r:*") as t:
        for m in t:
            if m.name not in want:
                continue
            if m.name in found:
                raise Refused(f"{name}: member {m.name} appears twice")
            if not m.isreg():
                raise Refused(f"{name}: member {m.name} is not a regular file")
            if m.size > MAX_FILE:
                raise Refused(f"{name}: member {m.name} is larger than {MAX_FILE} bytes")
            fh = t.extractfile(m)
            found[m.name] = fh.read() if fh else b""
    for mname, f in want.items():
        if mname not in found:
            raise Refused(f"{name}: {mname} is not in the asset")
        h = hashlib.sha256(found[mname]).hexdigest()
        if h != f["sha256"]:
            raise Refused(f"{name}: {f['path']} sha256 {h} differs from the lock {f['sha256']}")
    for mname, f in want.items():
        dest = out / f["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(found[mname])
        os.replace(tmp, dest)
    return out


def verify(c: dict, cache: Path) -> Path:
    out = cache / c["name"] / c["version"]
    for f in c["files"]:
        p = out / f["path"]
        if not p.is_file():
            raise Refused(f"{c['name']}: {p} is missing; run python -I scripts/upstream/fetch.py {c['name']}")
        h = sha256_file(p)
        if h != f["sha256"]:
            raise Refused(f"{c['name']}: {p} sha256 {h} differs from the lock; "
                          f"run python -I scripts/upstream/fetch.py {c['name']}")
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Fetch a pinned upstream source (ADR-0004).")
    ap.add_argument("name")
    ap.add_argument("--lock", type=Path, default=ROOT / "ose.lock.json")
    ap.add_argument("--cache", type=Path, default=ROOT / "artifacts" / "cache")
    ap.add_argument("--asset", type=Path, help="use this local copy of the asset")
    ap.add_argument("--verify", action="store_true", help="only check the extracted files")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        c = entry(a.lock, a.name)
        out = verify(c, a.cache) if a.verify else fetch(c, a.cache, a.asset)
    except (Refused, OSError, tarfile.TarError, json.JSONDecodeError) as e:
        print(f"fetch: {e}", file=sys.stderr)
        return 1
    print(out.as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
