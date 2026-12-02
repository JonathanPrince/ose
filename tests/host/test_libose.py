"""OSE-102 host tests: the pure mapping logic of the POSIX file layer.

src/libose/osemap.c is compiled with the host C compiler against libc370's
errno.h and UFSD's ufsdrc.h from the pinned sources (OSE's errno.h wraps
libc370's with #include_next, exactly as on the guest), and the C driver
tests/host/c-libose/test_osemap.c checks the errno mapping, path resolution,
the open() decision table, st_mode, the time conversion and lseek targets.

The headers are staged into a temporary directory so that OSE's POSIX headers
(sys/types.h, unistd.h, ...) never shadow the host's own.

Also checked here without a compiler: every external name in src/libose is
unique in its first 8 characters (MVS external names are truncated to 8,
upper case), and none collides with libc370 or libufs.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1].parent
LIBOSE = ROOT / "src" / "libose"
LIBC370 = ROOT / "artifacts" / "cache" / "libc370"
UFSD = ROOT / "artifacts" / "cache" / "src" / "ufsd"
CC = os.environ.get("OSE_HOST_CC") or shutil.which("gcc") or shutil.which("cc")


def _stage(tmp: Path):
    """oseinc: OSE errno.h + ose/; shim: libc370 errno.h without its target-only lines."""
    inc, shim = tmp / "oseinc", tmp / "shim"
    (inc / "ose").mkdir(parents=True)
    shim.mkdir()
    shutil.copy(LIBOSE / "include" / "errno.h", inc / "errno.h")
    for h in ("fsconst.h", "fs.h"):
        shutil.copy(LIBOSE / "include" / "ose" / h, inc / "ose" / h)
    src = (LIBC370 / "include" / "errno.h").read_text(encoding="latin-1")
    keep = [l for l in src.splitlines()
            if "sys/_cc370.h" not in l and "__errno" not in l]
    (shim / "errno.h").write_text("\n".join(keep) + "\n", encoding="ascii")
    return inc, shim


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
@unittest.skipUnless((LIBC370 / "include" / "errno.h").exists() and (UFSD / "include" / "ufsdrc.h").exists(),
                     "needs the pinned libc370 and ufsd sources (sh scripts/host/test-sources.sh; tests/guest/posix/build.sh)")
class OsemapC(unittest.TestCase):
    def test_osemap(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            inc, shim = _stage(tmp)
            exe = tmp / "test_osemap.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-Wno-unused-function",
                   "-I", str(inc), "-I", str(shim), "-I", str(LIBOSE), "-I", str(UFSD / "include"),
                   "-o", str(exe), str(ROOT / "tests" / "host" / "c-libose" / "test_osemap.c"),
                   str(LIBOSE / "osemap.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            self.assertIn("SUMMARY", r.stdout)
            self.assertEqual(r.returncode, 0, r.stdout)
            n, f = map(int, re.search(r"SUMMARY (\d+) (\d+)", r.stdout).groups())
            self.assertGreater(n, 90)
            self.assertEqual(f, 0, r.stdout)


_DEF = re.compile(r"^(?:[A-Za-z_][\w \*]*?[ \*])?([A-Za-z_]\w*)[ \t]*\([^;\n]*$", re.M)
_SKIP = {"if", "while", "for", "switch", "return", "sizeof"}


def _external_functions(text: str):
    """Names of non-static functions defined at file scope in C source text."""
    out = []
    for m in _DEF.finditer(text):
        line = m.group(0)
        if line.startswith(("static", "#", " ", "\t")) or m.group(1) in _SKIP:
            continue
        out.append(m.group(1))
    return out


class ExternalNames(unittest.TestCase):
    def test_libose_names_unique_in_8(self):
        names = []
        for c in sorted(LIBOSE.glob("*.c")):
            names += _external_functions(c.read_text(encoding="utf-8"))
        self.assertIn("open", names)
        self.assertIn("ose_path_resolve", names)
        seen = {}
        for n in names:
            k = n[:8].upper()
            self.assertNotIn(k, seen, f"{n} and {seen.get(k)} share the external name {k}")
            seen[k] = n

    @unittest.skipUnless((LIBC370 / "src").is_dir() and (UFSD / "client").is_dir(),
                         "needs the pinned libc370 and ufsd sources")
    def test_no_collision_with_libc370_or_libufs(self):
        ours = set()
        for c in LIBOSE.glob("*.c"):
            ours |= {n[:8].upper() for n in _external_functions(c.read_text(encoding="utf-8"))}
        asm = re.compile(r'asm\s*\(\s*"([^"]+)"\s*\)')
        clash, seen = [], set()
        for base in (LIBC370 / "src", LIBC370 / "include", UFSD / "client", UFSD / "include"):
            for p in base.rglob("*"):
                if p.suffix not in (".c", ".h"):
                    continue
                t = p.read_text(encoding="latin-1")
                names = asm.findall(t) + (_external_functions(t) if p.suffix == ".c" else [])
                seen.update(names)
                clash += [f"{p.relative_to(ROOT)}: {n}" for n in names if n[:8].upper() in ours]
        # the scan must see real definitions, or an empty clash list proves nothing
        for known in ("rename", "fopen", "ufsnew", "UFS#FOPN", "@@APFSET"):
            self.assertIn(known, seen)
        self.assertEqual(clash, [])

    def test_name_scanner(self):
        src = "int open(const char *p, int f, ...)\n{\n}\nstatic int fail(int e)\n{\n}\n" \
              "char *getcwd(char *b, size_t n)\n{\n}\nstruct dirent *readdir(DIR *d)\n{\n}\n"
        self.assertEqual(_external_functions(src), ["open", "getcwd", "readdir"])


if __name__ == "__main__":
    unittest.main()
