"""OSE-211 host tests: the stream utilities cat, wc and head.

Design note docs/research/2026-12-14-stream-only-utilities-design.md §8.1.
- tests/host/c-utils/test_utils.c drives the utilities with scripted
  descriptor calls (-DUT_HOST_TEST): byte behaviour on EBCDIC input, the
  interrupt/EPIPE policy, options and statuses. musl getopt.c comes from the
  pinned cache (ose.lock.json "musl"; scripts/upstream/fetch.py), never from
  src/ (ADR 0004).
- The CP037 white-space table equals libc370's isspace at its pin.
- External names are unique in their first 8 characters and do not collide
  with libc370, libufs or the OSE file layer.
- src/utils/oseutil.ini agrees with the shell's registry.
"""
import configparser
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = os.environ.get("OSE_HOST_CC") or shutil.which("gcc") or shutil.which("cc")
LIBC370 = ROOT / "artifacts" / "cache" / "libc370"
UFSD = ROOT / "artifacts" / "cache" / "src" / "ufsd"


def _musl_dir():
    d = json.loads((ROOT / "ose.lock.json").read_text(encoding="utf-8"))
    c = next(c for c in d["components"] if c["name"] == "musl")
    return ROOT / "artifacts" / "cache" / "musl" / c["version"]


def _musl_ok():
    r = subprocess.run([os.environ.get("PYTHON", "python"), "-I", str(ROOT / "scripts" / "upstream" / "fetch.py"),
                        "--verify", "musl"], capture_output=True, text=True)
    return r.returncode == 0


MUSL = _musl_dir()
GETOPT = MUSL / "src" / "misc" / "getopt.c"

_spec = importlib.util.spec_from_file_location("test_libose", ROOT / "tests" / "host" / "test_libose.py")
_tl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tl)
external_functions, external_data = _tl._external_functions, _tl._external_data

UTILS = ["src/utils/lib/utlib.c", "src/utils/cat/cat.c", "src/utils/wc/wc.c", "src/utils/head/head.c"]
# what a utility module links besides itself (tests/guest/omvs/build.sh)
FS = ["src/libose/osefs.c", "src/libose/osemap.c", "src/libose/osestub.c", "src/libose/osepfd.c",
      "src/libose/osetfd.c", "src/libose/osetfdw.c", "src/libose/osettyf.c"]
IPC = ["src/ipc/osepipe.c", "src/ipc/osepipw.c", "src/ipc/osetty.c", "src/omvs/omvsterm.c"]
# musl getopt.c's external names (design note §4.5): getopt, optarg, optind,
# opterr, optopt, __optpos, __optreset, __getopt_msg
MUSL_NAMES = ["getopt", "optarg", "optind", "opterr", "optopt", "__optpos", "__optreset", "__getopt_msg"]


def _ext(n):
    return n[:8].upper().replace("_", "@")


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class Behaviour(unittest.TestCase):
    @unittest.skipUnless(_musl_ok(), "musl getopt.c not in the cache: python -I scripts/upstream/fetch.py musl")
    def test_utilities(self):
        with tempfile.TemporaryDirectory() as t:
            obj = Path(t) / "getopt.o"
            exe = Path(t) / "test_utils.exe"
            # upstream file, unchanged: compiled on its own, without -Werror
            # (host gcc warns about musl's unused && chain; cc370 -Wall is clean)
            g = subprocess.run([CC, "-std=gnu99", "-w", "-I", str(ROOT / "src/utils/lib/musl"),
                                "-c", "-o", str(obj), str(GETOPT)], capture_output=True, text=True)
            self.assertEqual(g.returncode, 0, g.stderr)
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-DUT_HOST_TEST", "-I", str(ROOT / "src/utils/lib"),
                   "-o", str(exe), str(ROOT / "tests/host/c-utils/test_utils.c")]
            cmd += [str(ROOT / f) for f in UTILS] + [str(obj)]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 75)
            self.assertEqual(r.returncode, 0, r.stdout)


class SpaceTable(unittest.TestCase):
    def _table(self):
        src = (ROOT / "src/utils/lib/utlib.c").read_text(encoding="utf-8")
        body = src[src.index("ut_space[32] = {"):]
        body = re.sub(r"/\*.*?\*/", "", body[:body.index("};")], flags=re.S)
        vals = [int(v, 0) for v in re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b", body.split("{", 1)[1])]
        self.assertEqual(len(vals), 32)
        return {c for c in range(256) if (vals[c >> 3] >> (c & 7)) & 1}

    def test_table_is_the_six_cp037_spaces(self):
        self.assertEqual(self._table(), {0x05, 0x0B, 0x0C, 0x0D, 0x15, 0x40})

    @unittest.skipUnless((LIBC370 / "src/stdio/@@isbuf.c").is_file(), "needs the pinned libc370 source")
    def test_table_equals_libc370_isspace(self):
        t = (LIBC370 / "src/stdio/@@isbuf.c").read_text(encoding="latin-1")
        body = t[t.index("__isbufR[257] = {"):]
        vals = [int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{4})U", body)][:257]
        self.assertEqual(len(vals), 257)
        libc = {c for c in range(256) if vals[c + 1] & 0x0100}    # entry 0 is EOF
        self.assertEqual(libc, self._table())


class ExternalNames(unittest.TestCase):
    def _names(self, files):
        out = []
        for f in files:
            t = (ROOT / f).read_text(encoding="utf-8")
            out += [(n, f) for n in external_functions(t) + external_data(t) if n != "main"]
        return out

    def test_unique_in_8_with_what_a_utility_links(self):
        seen = {}
        # ut_space is defined over several lines, which the data regex does not see
        extra = [("ut_space", "src/utils/lib/utlib.c")] + [(n, "musl getopt.c") for n in MUSL_NAMES]
        for n, f in self._names(UTILS + FS + IPC) + extra:
            k = _ext(n)
            if k in seen and seen[k][0] == n:
                continue                          # the same name in several files is the linker's business
            self.assertNotIn(k, seen, f"{n} ({f}) and {seen.get(k)} share the external name {k}")
            seen[k] = (n, f)
        for k in ("UT@CTMAI", "UT@WCMAI", "UT@HDMAI", "UT@WCFED", "UT@HDTAK", "UT@SPACE", "GETOPT", "@@OPTPOS",
                  "@@OPTRES", "@@GETOPT"):
            self.assertIn(k, seen)

    @unittest.skipUnless((LIBC370 / "src").is_dir() and (UFSD / "client").is_dir(),
                         "needs the pinned libc370 and ufsd sources")
    def test_no_collision_with_libc370_or_libufs(self):
        ours = {_ext(n) for n, _ in self._names(UTILS)} | {_ext(n) for n in MUSL_NAMES + ["ut_space"]}
        asm = re.compile(r'asm\s*\(\s*"([^"]+)"\s*\)')
        clash, seen = [], set()
        for base in (LIBC370 / "src", LIBC370 / "include", UFSD / "client", UFSD / "include"):
            for p in base.rglob("*"):
                if p.suffix not in (".c", ".h"):
                    continue
                t = p.read_text(encoding="latin-1")
                names = asm.findall(t) + (external_functions(t) if p.suffix == ".c" else [])
                seen.update(names)
                clash += [f"{p.relative_to(ROOT)}: {n}" for n in names if _ext(n) in ours and n != "main"]
        for known in ("fopen", "ufsnew", "mbtowc"):
            self.assertIn(known, seen)
        self.assertEqual(clash, [], "libc370 must not define getopt or a UT_ name (design U-E4)")


class SourceRules(unittest.TestCase):
    def _code(self, f):
        return re.sub(r"/\*.*?\*/", "", (ROOT / f).read_text(encoding="utf-8"), flags=re.S)

    def test_no_stdio_and_only_fds_0_to_2(self):
        for f in UTILS:
            src = self._code(f)
            for bad in ("printf", "fputs", "fwrite", "putc", "puts(", "FILE", "fopen", "stdout", "stderr",
                        "exit(", "term_put", "__asm__"):
                self.assertNotIn(bad, src, f"{f}: {bad}")
            for m in re.findall(r"ut_(?:get|put)\((\d)", src):
                self.assertIn(m, "012", f)

    def test_every_getopt_call_has_a_leading_colon_and_opterr_0(self):
        for f in UTILS[1:]:
            src = self._code(f)
            calls = re.findall(r'getopt\(argc, argv, "([^"]*)"\)', src)
            self.assertEqual(len(calls), 1, f)
            self.assertTrue(calls[0].startswith(":"), f)
            self.assertIn("opterr = 0;", src)

    def test_getopt_not_vendored(self):
        self.assertEqual(sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("getopt.c")), [])


class Package(unittest.TestCase):
    """src/utils/oseutil.ini against the shell's registry (design note §7)."""

    def _ini(self):
        p = configparser.ConfigParser(interpolation=None)
        p.optionxform = str
        p.read(ROOT / "src/utils/oseutil.ini", encoding="utf-8")
        return p

    def _rows(self):
        src = (ROOT / "src/omvs/omvsreg.c").read_text(encoding="utf-8")
        prod = src[src.index("static const REGENT registry[] = {"):]
        prod = prod[:prod.index("#ifdef OMVS_TEST_HOOKS")]
        return dict(re.findall(r'\{"(/bin/[\w.]+)",\s*"(\w+)"\}', prod))

    def test_metadata(self):
        p = self._ini()
        self.assertEqual(p["package"]["name"], "OSEUTIL")
        self.assertRegex(p["package"]["version"], r"^\d+\.\d+\.\d+$")
        for k in ("summary", "description"):
            self.assertTrue(p["package"][k].strip())

    def test_members_exist_and_match_the_registry(self):
        p = self._ini()
        members = dict(p["members"])
        self.assertEqual(set(members), {"CAT", "WC", "HEAD"})
        for m, src in members.items():
            self.assertRegex(m, r"^[A-Z@#$][A-Z0-9@#$]{0,7}$")
            self.assertTrue((ROOT / "src/utils" / src).is_file(), src)
        for f in p["shared"]["sources"].split():
            self.assertTrue((ROOT / "src/utils" / f).is_file(), f)
        rows = self._rows()
        util_rows = {path: mem for path, mem in rows.items() if mem in members}
        self.assertEqual(util_rows, {"/bin/cat": "CAT", "/bin/wc": "WC", "/bin/head": "HEAD"})
        self.assertEqual(set(util_rows.values()), set(members))

    def test_notice_names_the_pinned_licence(self):
        p = self._ini()
        self.assertEqual(p["notices"]["musl"].split()[0], "upstream/musl/COPYRIGHT")
        self.assertTrue((ROOT / "upstream/musl/COPYRIGHT").is_file())


if __name__ == "__main__":
    unittest.main()


class Manifest(unittest.TestCase):
    """tests/guest/omvs/oseutil_manifest.py on a fake build directory."""

    def _run(self, d):
        return subprocess.run([os.environ.get("PYTHON", "python"), "-I",
                               str(ROOT / "tests/guest/omvs/oseutil_manifest.py"), str(d)],
                              capture_output=True, text=True, timeout=60)

    def test_manifest_records_members_xmit_pin_and_notice(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for m in ("CAT", "WC", "HEAD"):
                (d / m).write_bytes(m.encode() * 10)
            (d / "OSEUTIL.xmit").write_bytes(b"xmit")
            r = self._run(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            m = json.loads(r.stdout)
            self.assertEqual((m["name"], m["version"]), ("OSEUTIL", "0.1.0"))
            self.assertEqual([x["member"] for x in m["members"]], ["CAT", "WC", "HEAD"])
            import hashlib
            self.assertEqual(m["members"][0]["sha256"], hashlib.sha256(b"CAT" * 10).hexdigest())
            self.assertEqual(m["xmit"]["sha256"], hashlib.sha256(b"xmit").hexdigest())
            self.assertEqual(m["upstream"][0]["commit"], "0784374d561435f7c787a555aeab8ede699ed298")
            self.assertEqual(m["upstream"][0]["file"], "src/misc/getopt.c")
            self.assertIn("standard MIT license", m["notices"][0]["text"])
            self.assertRegex(m["source_commit"], r"^[0-9a-f]{40}$")

    def test_missing_member_fails(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "OSEUTIL.xmit").write_bytes(b"x")
            r = self._run(Path(t))
            self.assertEqual(r.returncode, 1)
            self.assertIn("member CAT not built", r.stderr)


BUILD = ROOT / "artifacts" / "evidence" / "ose-101" / "build"


@unittest.skipUnless((BUILD / "file370-CAT.txt").is_file(), "no build: sh tests/guest/omvs/build.sh")
class LinkMap(unittest.TestCase):
    """The members' composite ESD (file370 -v listings of the last build),
    design note §4.5: musl's names are present, distinct and in one section;
    no libose test seam is linked into a production member."""

    def _cesd(self, m):
        t = (BUILD / f"file370-{m}.txt").read_text(encoding="utf-8", errors="replace")
        return re.findall(r"CESD\s+\d+\s+(\S+)\s+(\w+)\s+addr=([0-9A-F]+)\s+owner=(\d+)", t)

    def test_members(self):
        for m in ("CAT", "WC", "HEAD"):
            rows = self._cesd(m)
            self.assertGreater(len(rows), 100, m)
            names = [r[0] for r in rows if r[1] == "LR"]
            self.assertEqual(len(names), len(set(names)), f"{m}: a label is defined twice")
            got = {r[0]: r for r in rows}
            musl = ["GETOPT", "OPTARG", "OPTIND", "OPTERR", "OPTOPT", "@@OPTPOS", "@@OPTRES", "@@GETOPT"]
            for n in musl:
                self.assertIn(n, got, f"{m}: {n}")
            self.assertEqual(len({got[n][3] for n in musl}), 1, f"{m}: musl names in one section")
            self.assertIn({"CAT": "UT@CTMAI", "WC": "UT@WCMAI", "HEAD": "UT@HDMAI"}[m], got)
            for seam in ("OPFD@SEA", "OTFD@TRO", "OTFD@NTR", "TH@SHA"):
                self.assertNotIn(seam, got, f"{m}: test-only name {seam} linked")
