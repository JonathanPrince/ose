"""Export the reusable MVS/CE MVP package development platform as a standalone tree
(OSE-014, spec section 5.1 items 4 and 5).

  python -I scripts/export/export.py [--out DIR] [--name NAME] [--version V] [--allow-dirty]

Copies the files listed in scripts/export/files.txt byte for byte, at the same paths,
and generates README.md, THIRD-PARTY.md, HOSTS.md, LIMITATIONS.md, Makefile, VERSION,
.gitignore, LICENSE and MANIFEST.json (every file: path, source path, source commit, sha256).
Refuses to export (exit 1, nothing written):
  - a listed file that is missing, or that differs from the commit (unless --allow-dirty,
    which is then recorded in MANIFEST.json);
  - a listed path under artifacts/, tasks/ or .claude/, or docs/status.md;
  - content that looks like a credential (a PASSWORD= value other than a placeholder).
No third-party source or binary is copied: components are fetched at their pins by
the build scripts. Repository, licence and publication were decided by the human
on 2026-11-28 (spec section 9): REPO_URL, MIT for the platform's own files.
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = Path(__file__).with_name("files.txt")
REPO_URL = "https://github.com/JonathanPrince/mvp-dev"
FORBIDDEN = ("artifacts/", "tasks/", ".claude/", "docs/status.md")
# A password value in JCL, scripts or config is only allowed as a placeholder or variable
# (R14-2). The key matches in any case, with optional whitespace and a quote after it:
#  - quoted: 'X' or "X" is a literal unless it starts like a variable or template
#    ({ $ & < %): PASSWORD='TESTPW', password = "secret", "password": "x";
#  - unquoted, with or without whitespace around = or : (R14-2 round 2): a literal
#    when it has MVS password form (1-8 of A-Z 0-9 @ # $, not starting with $ or &)
#    and is not followed by an identifier character, so that PASSWORD=TESTPW,
#    password = TESTPW and password: TESTPW fail, but password=pw, PASSWORD=&PASS,
#    PASSWORD={pw} and password = self.get() pass;
#  - in configuration files (CONFIG_SUFFIXES), any unquoted value that is not a
#    variable or template, in any case: password = testpw fails there too.
_KEY = r"(?i:password)['\"]?"
PASSWORD_RX = re.compile(
    _KEY + r"\s*[=:]\s*(['\"])(?![{$&<%])[^'\"\s{}<>|()]{1,64}\1"
    r"|" + _KEY + r"[ \t]*[=:][ \t]*(?!PASS\b)(?![$&])[A-Z0-9@#$]{1,8}(?![\w.(\[{])")
CONFIG_SUFFIXES = (".ini", ".conf", ".cfg", ".cnf", ".toml", ".yaml", ".yml", ".env", ".properties")
CONFIG_PASSWORD_RX = re.compile(r"(?im)^[ \t]*[\w.-]*password[\w.-]*[ \t]*[=:][ \t]*(?![{$&<%'\"])\S+")


def credential(path: str, text: str):
    """The first literal-looking credential in text, or None."""
    m = PASSWORD_RX.search(text)
    if not m and (path.lower().endswith(CONFIG_SUFFIXES) or Path(path).name.lower() == ".env"):
        m = CONFIG_PASSWORD_RX.search(text)
    return m


class ExportError(Exception):
    pass


def git(*args):
    p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    if p.returncode != 0:
        raise ExportError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout


def file_list():
    out = []
    for line in FILES.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if any(line.startswith(f) for f in FORBIDDEN) or ".." in Path(line).parts or line.startswith("/"):
            raise ExportError(f"files.txt: {line} may not be exported")
        out.append(line)
    if len(out) != len(set(out)):
        raise ExportError("files.txt lists a path twice")
    return out


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def third_party() -> str:
    lock = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))
    deb = json.loads((ROOT / "upstream" / "debian" / "packages.lock.json").read_text(encoding="utf-8"))
    rows = "\n".join(
        f"| {c['name']} | {c.get('version') or ''} | `{c['commit'][:12]}` | {c.get('license_spdx')} | "
        f"{c.get('redistribution')} | {c.get('source_url')} |" for c in lock["components"])
    drows = "\n".join(f"| {p['name']} | {p['version']} | {p['license_spdx']} | {p['image']} |" for p in deb["packages"])
    return f"""# Third-party components

Nothing below is copied into this repository. The build scripts fetch each component at the pinned commit or hash shown, from its source, and refuse anything else. Pins, hashes, licence evidence and notes: `dependencies.lock.json` and `upstream/debian/packages.lock.json`; local patches: `upstream/*/patches/` (ADR-0004).

Licence and redistribution status are copied from the lock. **UNRESOLVED means not yet established**; do not redistribute those components or anything built from them (such as guest DASD images) until it is resolved.

## Guest and toolchain components ({len(lock['components'])})
| Component | Version | Commit | Licence (SPDX) | Redistribution | Source |
|---|---|---|---|---|---|
{rows}

## Build-host Debian packages (snapshot `{deb['snapshot']['timestamp']}`, pinned by .deb sha256)
| Package | Version | Licence (SPDX) | Image |
|---|---|---|---|
{drows}

The base image is `{deb['base_image']}`. All other Debian packages come from the same snapshot (ADR-0006).
"""


def readme(name, version, commit) -> str:
    return f"""# {name}: a reusable MVS/CE MVP package development platform

Version {version}. Extracted from the OSE project at commit `{commit}`; see `MANIFEST.json` for every file's source. Versioning, ownership and how OSE consumes releases: `docs/adr/0008-platform-version-and-ose-consumption.md` (semantic versioning). Repository: {REPO_URL}. Until the ADR-0008 cut-over is complete on the OSE side, each release here is an unedited export from OSE: fixes are made in OSE and released here under a new version.

Licence: MIT for the platform's own files (`LICENSE`). Third-party components are not included; they are fetched at their pins and keep their own licences (`THIRD-PARTY.md`).

Build a C program with the pinned cc370 toolchain, package it in the pinned MVP format, install it on a disposable MVS/CE guest through MVP's own installation path, check its behaviour, and roll the guest back. Everything package-specific lives in one `package.ini` per package; the scripts are shared. Two independent example packages are included.

## Start here
1. `docs/runbooks/build-host.md`: the host (Docker, non-root, pinned Debian image, Hercules 4.9.1 built from source).
2. `docs/runbooks/sysgen-and-ipl.md`: build the pinned MVS/CE guest, IPL it, native JES2 and TSO smoke tests.
3. `docs/runbooks/guest-lease-snapshot-restore.md`: leases, isolated guests, snapshots and verified restore.
4. `docs/runbooks/mvp-package-development.md`: **your package**: `package.ini`, build, install, test, roll back.

## Commands
| Make target | What it does |
|---|---|
| `make test-host` | host tests (no Docker, no guest) |
| `make test-sources` | fetch the pinned sysgen and MVP clones that 13 pin and MVP-patch host tests need (they skip without them) |
| `make doctor` | check the build host |
| `make fetch` | build the pinned Hercules image |
| `make toolchain` | build cc370 and libc370 at their pins |
| `make sysgen` | build the MVS/CE guest into `DASD_VOLUME` (about 50 minutes) |
| `make smoke` | two cold IPLs, JES2 and TSO smoke |
| `make build DIR=examples/mvp-tally` (or `make package DIR=…`) | build that package project: its load module and MVP package; without `DIR` it stops with usage |
| `make hello` | the original HELLO example recipe only (`src/utils/hello`; the `mvp-hello` package uses the same source) |
| `make install NAME=TALLY DASD_VOLUME=…` | install and test it on a guest |
| `make e2e BASE_SNAPSHOT=…` | both examples end to end, with rollback |
| `make lease-status`, `make restore …` | guest leases and restore |

## Layout
`scripts/` shared tooling; `examples/` the two packages; `upstream/` pins, manifests and patches of fetched components; `tests/` host and integration tests; `docs/` runbooks, the MVP research note and the platform's ADRs (numbering kept from OSE).

See `HOSTS.md` for where it has been run, `LIMITATIONS.md` before relying on it, and `THIRD-PARTY.md` for components and their licence status.
"""


LICENSE = """MIT License

Copyright (c) 2026 Jonathan Prince

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

HOSTS = """# Supported hosts and toolchain

| Item | Verified | Notes |
|---|---|---|
| Host OS | Windows 11 Pro, Docker Desktop (engine 29.x), Git Bash, Python 3.14 | the only host on which the full workflow has been run |
| Linux host | **unverified** | the scripts are POSIX sh plus Python 3 and the Docker CLI, with a POSIX branch for process liveness; no Linux run has been made |
| macOS host | **unverified** | not attempted |
| Build container | Debian bookworm, image pinned by digest; apt from snapshot `20261123T000000Z` | ADR-0003, ADR-0006 |
| Emulator | SDL Hercules 4.9.1 (`ee86c4de`), built from source, `make check` 293/293 | ADR-0006 |
| Guest | MVS/CE from MVS-sysgen/sysgen `4746195d` + patch P-01; MVP `4c004a59` + patch P-02 | `dependencies.lock.json` |
| C toolchain | cc370/as370/ld370 1.6.3 (`802dde1`), libc370 2.25.1 (`fcde4e88`), maclib370 1.0.0 (`e85286a7`) | |
| Terminal automation | s3270 4.1ga10 (Debian, pinned by .deb hash) | |
"""

LIMITATIONS = """# Known limitations

- **Lab platform, not a security boundary.**
  - Guests use upstream MVS/CE's published default passwords.
  - Package installation runs as an ADMIN user.
  - MVP runs host shell commands inside the Hercules container (`SHCMDOPT ENABLE DIAG8`).
  - Keep every port on 127.0.0.1 (`GUEST_TN3270_PORT` binds there only).
- **Leases are cooperative.** Every script here takes a lease on each guest volume it changes. A hand-typed `docker run` bypasses that. Leases are per Docker host and account, not across machines.
- **MVP has no uninstall.** Rollback is the snapshot restore. A repeat install of an installed package is refused by MVP (`<NAME> IS ALREADY INSTALLED`).
- **MVP defect.** On every install, MVP prints `MVP999E - ERROR - CANNOT CHECK JOB LOG` (`GET_JOBNUM` does not retry), and may then check a stale `#001JCL`. The harness accepts that exact message only when its own check of every MVP-submitted job passes.
- **Package shape.** One C load module per package, as an MVP XMI package. Several modules, CLISTs, help members and MVP `Depends:` are not handled yet.
- **Evidence directory names** (`artifacts/evidence/ose-003`, `ose-004`, `ose-014`) are kept from the project the platform was extracted from.
- **Licences.** Several components are UNRESOLVED (`THIRD-PARTY.md`). Do not redistribute built guest images.
- **Hosts.** Verified on Windows only (`HOSTS.md`).
"""


def makefile() -> str:
    t = "\t"
    rules = [
        ("test-host", "$(PYTHON) -m unittest discover -s tests/host -v"),
        ("test-sources", "sh scripts/host/test-sources.sh"),
        ("doctor", "sh scripts/doctor.sh"),
        ("fetch", "sh scripts/host/hercules-image.sh"),
        ("toolchain", "sh scripts/build.sh toolchain && sh scripts/build.sh libc"),
        # the generic build selects a package project (R14-4); HELLO is an explicit example
        ("build", "sh scripts/build.sh package $(DIR)"),
        ("package", "sh scripts/build.sh package $(DIR)"),
        ("hello", "sh scripts/build.sh hello"),
        ("sysgen", "sh scripts/sysgen.sh run"),
        ("smoke", "sh scripts/smoke.sh all"),
        ("install", "sh scripts/pkg-guest.sh install $(NAME)"),
        ("e2e", "sh tests/integration/mvp/mvp_e2e.sh"),
        ("restore", '$(PYTHON) -I scripts/guest/guest.py restore --volume "$(DASD_VOLUME)" --name "$(SNAPSHOT)" --token "$(OSE_LEASE_TOKEN)"'),
        ("lease-status", "$(PYTHON) -I scripts/guest/guest.py lease status"),
    ]
    body = "".join(f"{n}:\n{t}{cmd}\n" for n, cmd in rules)
    return ("# Stable command surface; every target exits nonzero on failure.\nPYTHON ?= python3\n"
            f".PHONY: {' '.join(n for n, _ in rules)}\n\n" + body)


def export(out: Path, name: str, version: str, allow_dirty: bool) -> dict:
    commit = git("rev-parse", "HEAD").strip()
    files = file_list()
    missing = [f for f in files if not (ROOT / f).is_file()]
    if missing:
        raise ExportError(f"listed files missing: {missing}")
    dirty = [f for f in files if git("status", "--porcelain", "--", f).strip()]
    if dirty and not allow_dirty:
        raise ExportError(f"files differ from {commit[:12]} (commit first, or --allow-dirty): {dirty}")
    content = {f: (ROOT / f).read_bytes() for f in files}
    generated = {
        "README.md": readme(name, version, commit), "THIRD-PARTY.md": third_party(), "HOSTS.md": HOSTS,
        "LIMITATIONS.md": LIMITATIONS, "Makefile": makefile(), "VERSION": version + "\n",
        ".gitignore": "artifacts/\n__pycache__/\n*.pyc\n", "LICENSE": LICENSE,
    }
    # every file, copied or generated, is scanned before anything is written
    for f, text in [*((f, b.decode("utf-8", errors="replace")) for f, b in content.items()), *generated.items()]:
        m = credential(f, text)
        if m:
            raise ExportError(f"{f}: looks like a credential: {m.group(0)}")
    if out.exists():
        raise ExportError(f"{out} exists; export into a new directory")
    tmp = out.with_name(out.name + ".partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        for f, b in content.items():
            (tmp / f).parent.mkdir(parents=True, exist_ok=True)
            (tmp / f).write_bytes(b)
        for f, text in generated.items():
            (tmp / f).write_bytes(text.encode("utf-8"))
        manifest = {
            "name": name, "version": version, "source": "OSE", "source_commit": commit,
            "exported": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "dirty_files": dirty,
            "files": [{"path": f, "source": f, "sha256": sha256(b)} for f, b in sorted(content.items())],
            "generated": [{"path": f, "sha256": sha256(t.encode("utf-8"))} for f, t in sorted(generated.items())],
        }
        (tmp / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
        tmp.rename(out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--name", default="mvp-dev")
    ap.add_argument("--version", required=True)   # ADR-0008
    ap.add_argument("--out", type=Path)
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args(argv)
    out = a.out or ROOT / "artifacts" / "export" / f"{a.name}-{a.version}"
    try:
        m = export(out, a.name, a.version, a.allow_dirty)
    except ExportError as e:
        print(f"export: {e}", file=sys.stderr)
        return 1
    print(f"export: {len(m['files'])} files + {len(m['generated'])} generated from {m['source_commit'][:12]} into {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
