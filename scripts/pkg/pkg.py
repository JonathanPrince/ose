"""Build an MVP XMI package from a package directory (OSE-014, ADR-0007).

Package-neutral: everything specific to a package is in its package.ini (see
examples/*/package.ini). Runs in the pinned toolchain image (scripts/build.sh
package DIR), where cc370 and xmit370 are on PATH.

  pkg.py build DIR [--out OUTDIR]       (default OUTDIR: artifacts/packages/<NAME>)
  pkg.py check DIR                      (validate package.ini only; no toolchain)

Output in OUTDIR:
  <MODULE>, <MODULE>.xmit      the load module and its load-library XMIT (cc370)
  #001JCL                      the install job, from scripts/pkg/install.jcl
  mvp/cache.line               "NAME XMI VERSION" for MVP's cache
  mvp/desc/NAME                MVP description (Debian-control style)
  mvp/packages/NAME            the MVP payload: XMIT of FB/80 MVP.STAGING with
                               #001JCL (text) and LOAD (the module XMIT, binary)
  manifest.json                package metadata, test expectations, sha256 of all of the above
Reproducible: as370/ld370 stamps come from ASMDATE/ASMTIME/LDDATE/LDTIME (set by
scripts/build.sh) and the XMIT statistics date is derived from LDDATE.
"""
import argparse
import configparser
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).with_name("install.jcl")
NAME_RX = re.compile(r"[A-Z][A-Z0-9]{0,7}")
MEMBER_RX = re.compile(r"[A-Z@#$][A-Z0-9@#$]{0,7}")
DSN_RX = re.compile(r"(?=.{1,44}$)[A-Z@#$][A-Z0-9@#$]{0,7}(\.[A-Z@#$][A-Z0-9@#$]{0,7})+")
VOL_RX = re.compile(r"[A-Z0-9@#$]{1,6}")
VERSION_RX = re.compile(r"[0-9A-Za-z.+-]{1,16}")
RC_RX = re.compile(r"\d{4}")


class PkgError(Exception):
    pass


def load_config(pkgdir: Path) -> dict:
    ini = pkgdir / "package.ini"
    if not ini.is_file():
        raise PkgError(f"{ini}: not found")
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(ini, encoding="utf-8")

    def get(section, key):
        try:
            v = cp.get(section, key).strip()
        except (configparser.NoSectionError, configparser.NoOptionError):
            raise PkgError(f"{ini}: [{section}] {key} is missing")
        if not v:
            raise PkgError(f"{ini}: [{section}] {key} is empty")
        return v

    c = {
        "name": get("package", "name"), "version": get("package", "version"),
        "maintainer": get("package", "maintainer"), "homepage": get("package", "homepage"),
        "summary": get("package", "summary"),
        "description": " ".join(get("package", "description").split()),
        "sources": get("build", "sources").split(), "module": get("build", "module"),
        "library": get("install", "library"), "volume": get("install", "volume"),
        "test": {k: get("test", k) for k in ("batch_parm", "batch_rc", "batch_output", "tso_parm", "tso_output")},
    }
    checks = [("package name", c["name"], NAME_RX), ("version", c["version"], VERSION_RX),
              ("module", c["module"], MEMBER_RX), ("library", c["library"], DSN_RX),
              ("volume", c["volume"], VOL_RX), ("batch_rc", c["test"]["batch_rc"], RC_RX)]
    for what, value, rx in checks:
        if not rx.fullmatch(value):
            raise PkgError(f"{ini}: {what} {value!r} is not valid")
    for k in ("batch_parm", "tso_parm"):
        v = c["test"][k]
        if "'" in v or len(v) > 100 or not v.isascii():
            raise PkgError(f"{ini}: {k} must be ASCII, at most 100 characters and contain no quote")
    if len(c["summary"]) > 60:
        raise PkgError(f"{ini}: summary longer than 60 characters")
    for s in c["sources"]:
        if not (pkgdir / s).is_file():
            raise PkgError(f"{ini}: source {s} not found")
    return c


def install_jcl(c: dict) -> str:
    text = TEMPLATE.read_text(encoding="ascii")
    for k, v in (("NAME", c["name"]), ("VERSION", c["version"]), ("LIBRARY", c["library"]),
                 ("VOLUME", c["volume"])):
        text = text.replace("{" + k + "}", v)
    left = re.findall(r"\{[A-Z]+\}", text)
    if left:
        raise PkgError(f"install.jcl: unfilled {left}")
    for n, line in enumerate(text.splitlines(), 1):
        if len(line) > 80 or (line.startswith("//") and not line.startswith("//*") and len(line) > 71):
            raise PkgError(f"install job line {n} too long: {line!r}")
    return text


def desc_text(c: dict) -> str:
    words, lines, cur = c["description"].split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > 70:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return (f"Package: {c['name']}\nVersion: {c['version']}\nMaintainer: {c['maintainer']}\nDepends:\n"
            f"Homepage: {c['homepage']}\nDescription: {c['summary']}\n"
            + "".join(f" {l}\n" for l in lines))


def stats_date() -> str:
    """XMIT statistics date from LDDATE (YYDDD), so packages reproduce like HELLO."""
    ld = os.environ.get("LDDATE")
    if not ld or not re.fullmatch(r"\d{5}", ld):
        raise PkgError("LDDATE (YYDDD) must be set; run through scripts/build.sh package")
    d = datetime.date(2000 + int(ld[:2]), 1, 1) + datetime.timedelta(days=int(ld[2:]) - 1)
    return d.isoformat()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(pkgdir: Path, out: Path) -> dict:
    c = load_config(pkgdir)
    if out.exists():
        shutil.rmtree(out)
    (out / "mvp" / "desc").mkdir(parents=True)
    (out / "mvp" / "packages").mkdir(parents=True)
    module = out / c["module"]
    p = subprocess.run(["cc370", "-O1", "-o", str(module), *[str(pkgdir / s) for s in c["sources"]],
                        "-flinker-output=xmit"], capture_output=True, text=True)
    (out / "link.log").write_text(p.stdout + p.stderr, encoding="utf-8")
    if p.returncode != 0:
        raise PkgError(f"cc370 failed (rc {p.returncode}); see {out / 'link.log'}")
    xmit = module.with_name(module.name + ".xmit")
    if not xmit.is_file():
        raise PkgError(f"cc370 wrote no {xmit.name}")
    jcl = out / "#001JCL"
    jcl.write_text(install_jcl(c), encoding="ascii", newline="\n")
    spec = importlib.util.spec_from_file_location("pkgxmit", ROOT / "scripts" / "lib" / "pkgxmit.py")
    px = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(px)
    payload = out / "mvp" / "packages" / c["name"]
    try:
        px.build(payload, "MVP.STAGING", stats_date(), {"#001JCL": str(jcl)}, {"LOAD": xmit.read_bytes()})
    except px.PkgError as e:
        raise PkgError(f"package XMIT: {e}")
    (out / "mvp" / "cache.line").write_text(f"{c['name']} XMI {c['version']}\n", encoding="ascii", newline="\n")
    (out / "mvp" / "desc" / c["name"]).write_text(desc_text(c), encoding="ascii", newline="\n")
    files = [module, xmit, jcl, out / "mvp" / "cache.line", out / "mvp" / "desc" / c["name"], payload]
    manifest = {"package": c, "files": {f.relative_to(out).as_posix(): sha256(f) for f in files},
                "toolchain": subprocess.run(["cc370", "--version"], capture_output=True, text=True).stdout.strip()}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("dir", type=Path)
    b.add_argument("--out", type=Path)
    k = sub.add_parser("check")
    k.add_argument("dir", type=Path)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            c = load_config(a.dir)
            install_jcl(c)
            print(f"pkg: {a.dir}: {c['name']} {c['version']} OK")
            return 0
        name = load_config(a.dir)["name"]
        out = a.out or (ROOT / "artifacts" / "packages" / name)
        m = build(a.dir, out)
        for f, h in m["files"].items():
            print(f"{h}  {f}")
        print(f"pkg: built {name} {m['package']['version']} in {out}")
        return 0
    except PkgError as e:
        print(f"pkg: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
