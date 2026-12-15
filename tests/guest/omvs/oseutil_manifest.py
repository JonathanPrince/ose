#!/usr/bin/env python3
"""OSE-211: write OSEUTIL.manifest.json for a finished build (design note §7).

Usage: python -I tests/guest/omvs/oseutil_manifest.py BUILD_DIR > OSEUTIL.manifest.json

BUILD_DIR holds the members named in src/utils/oseutil.ini and OSEUTIL.xmit
(tests/guest/omvs/build.sh). The manifest records the package name and
version, each member with its source and sha256, the XMIT's sha256, the
source commit (and whether the tree was dirty), the pinned upstream files
compiled in, and the full text of each notice. Exit 0, or 1 with a message.
"""
from __future__ import annotations

import configparser
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def manifest(build: Path) -> dict:
    ini = configparser.ConfigParser(interpolation=None)
    ini.optionxform = str
    ini.read(ROOT / "src/utils/oseutil.ini", encoding="utf-8")
    lock = json.loads((ROOT / "ose.lock.json").read_text(encoding="utf-8"))
    members = []
    for name, src in ini["members"].items():
        p = build / name
        if not p.is_file():
            raise FileNotFoundError(f"member {name} not built: {p}")
        members.append({"member": name, "source": f"src/utils/{src}", "sha256": sha256(p)})
    xmit = build / "OSEUTIL.xmit"
    if not xmit.is_file():
        raise FileNotFoundError(f"{xmit} not built")
    upstream = []
    for spec in ini["shared"].get("cache", "").split():
        comp, path = spec.split(":", 1)
        c = next(c for c in lock["components"] if c["name"] == comp)
        f = next(f for f in c["files"] if f["path"] == path)
        upstream.append({"component": comp, "version": c["version"], "commit": c["commit"],
                         "file": path, "sha256": f["sha256"], "license_spdx": c["license_spdx"]})
    notices = []
    for comp, rel in ini["notices"].items():
        notices.append({"component": comp, "file": rel,
                        "text": (ROOT / rel).read_text(encoding="utf-8")})
    return {
        "name": ini["package"]["name"],
        "version": ini["package"]["version"],
        "summary": ini["package"]["summary"],
        "members": members,
        "xmit": {"file": "OSEUTIL.xmit", "sha256": sha256(xmit)},
        "shared_sources": [f"src/utils/{f}" for f in ini["shared"]["sources"].split()],
        "upstream": upstream,
        "source_commit": git("rev-parse", "HEAD"),
        "source_dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
        "notices": notices,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 1
    try:
        m = manifest(Path(argv[0]))
    except (OSError, KeyError, StopIteration, ValueError) as e:
        print(f"oseutil_manifest: {e}", file=sys.stderr)
        return 1
    sys.stdout.write(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
