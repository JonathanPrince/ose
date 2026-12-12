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


def _code(path):
    return re.sub(r"/\*.*?\*/", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)


def _body(text, start):
    body = text[text.index(start):]
    return body[:body.index("\n}\n")]


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class OsetfdC(unittest.TestCase):
    """OSE-208: the terminal descriptors (design §2, §3, §7) with a scripted
    TGET, a recording TPUT and a fake atexit; -DOSE_TFD_SEAM for T-F1."""

    def _build(self, tmp, seam):
        (tmp / "ose").mkdir(exist_ok=True)
        shutil.copy(LIBOSE / "include" / "ose" / "fsconst.h", tmp / "ose" / "fsconst.h")
        exe = tmp / ("test_osetfd.exe" if seam else "osetfd.o")
        cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(tmp), "-I", str(ROOT / "src" / "ipc"),
               "-I", str(LIBOSE)]
        if seam:
            cmd += ["-DOSE_TFD_SEAM", "-o", str(exe), str(ROOT / "tests" / "host" / "c-libose" / "test_osetfd.c"),
                    str(LIBOSE / "osetfd.c"), str(ROOT / "src" / "ipc" / "osepipe.c")]
        else:
            cmd += ["-c", "-o", str(exe), str(LIBOSE / "osetfd.c")]
        b = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
        return exe

    def test_osetfd(self):
        with tempfile.TemporaryDirectory() as t:
            exe = self._build(Path(t), True)
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 100)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_builds_without_the_seam(self):
        with tempfile.TemporaryDirectory() as t:
            self._build(Path(t), False)


class OsetfdSource(unittest.TestCase):
    """OSE-208 source rules (design §4, §7, §8)."""

    def test_pure_part_has_no_svc_or_lock(self):
        text = _code("src/libose/osetfd.c")
        self.assertNotIn("__asm__", text)
        self.assertNotRegex(text, r"#include\s*<(mvs|ibm|s370)/")
        self.assertNotRegex(text, r"\bENQ\b|\b(lock|unlock)\s*\(")

    def test_svc_93_registers(self):
        # R0 omvsterm.c: TGET X'80' (EDIT,WAIT); TPUT X'08' (EDIT,WAIT,HOLD,
        # TPUT.macro .HOL and libc370 @@fflush.c TPUT_HOLD)
        text = _code("src/libose/osetfdw.c")
        self.assertIn("volatile unsigned r1 = 0x80000000U | ((unsigned)buf & 0x00FFFFFFU);",
                      _body(text, "static int mvs_tget("))
        self.assertIn("volatile unsigned r1 = 0x08000000U | ((unsigned)buf & 0x00FFFFFFU);",
                      _body(text, "static int mvs_tput("))
        self.assertEqual(text.count('"SVC\\t93\\n\\t"'), 2)
        self.assertNotIn("SVC\\t96", text)          # no STAX in libose (§4)

    def test_terminal_only_after_the_pipe_layer(self):
        fs = _code("src/libose/osefs.c")
        for fn, call in (("ssize_t read(", "otfd_read"), ("ssize_t write(", "otfd_write"),
                         ("int close(int fd)", "otfd_close"), ("int isatty(", "term_fd(fd)"),
                         ("int fstat(", "term_fd(fd)")):
            body = _body(fs, fn)
            self.assertLess(body.index("pipe_kind(fd)"), body.index(call), fn)
        # the map is the only selector: no TSO-context test (R208-4)
        self.assertNotRegex(_code("src/libose/osetfd.c"), r"ASCB|PSCB|ECT|LWA")
        take = _body(_code("src/libose/osetfd.c"), "static void take(void)")
        self.assertEqual(take.count("== OSE_FDK_TERM"), 3)

    def test_d1_order(self):
        # R208-7: suppression, then Ctrl-D, then the newline
        body = _body(_code("src/libose/osetfd.c"), "long otfd_read(")
        i1 = body.index("g_in[len - 1] == OTFD_ESC")
        i2 = body.index("g_in[len - 2] == OTFD_ESC")
        i3 = body.index("g_in[len++] = OTFD_NL")
        self.assertLess(i1, i2)
        self.assertLess(i2, i3)

    def test_spawn_null_sentinel(self):
        spawn = _body(_code("src/process/prspawn.c"), "int ose_spawn(")
        self.assertLess(spawn.index("fds[k] == OSE_SPAWN_NULL"), spawn.index("fds[k] < OSP_HBASE"))
        self.assertIn('return refuse(ENOTSUP, "only fd 0 can read end of file");', spawn)
        pc = _body(_code("src/process/prspawn.c"), "static int do_pclose(")
        self.assertIn("if (!osp_mapend(&m->fdmap, fd, &p, &end))", pc)
        self.assertNotIn("OSE_FDK_TERM", pc)
        self.assertIn("#define OSE_SPAWN_NULL (-2)", (ROOT / "src" / "process" / "process.h").read_text(encoding="utf-8"))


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


_DATA = re.compile(r"^(?!static\b|extern\b|typedef\b|return\b)[A-Za-z_][\w \*]*?[ \*]([A-Za-z_]\w*)"
                   r"[ \t]*(?:\[[^\]\n]*\])?[ \t]*(?:=[^;\n]*)?;", re.M)


def _external_data(text: str):
    """Names of non-static objects defined at file scope (one per line), e.g.
    the -DOSE_TFD_SEAM test variables: cc370 maps them to 8-character
    external names as it does functions (otfd_trace/otfd_traceon, R208-8)."""
    return [m.group(1) for m in _DATA.finditer(text)]


class ExternalNames(unittest.TestCase):
    def test_libose_names_unique_in_8(self):
        names = []
        for c in sorted(LIBOSE.glob("*.c")):
            t = c.read_text(encoding="utf-8")
            names += _external_functions(t) + _external_data(t)
        self.assertIn("otfd_failput", names)
        self.assertIn("otfd_trace", names)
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

    def test_data_scanner(self):
        src = ("int otfd_failput;\nint otfd_traceon;\nOTFD_TRACE otfd_trace[OTFD_NTRACE];\n"
               "static int g_x;\nextern int e;\n    int local;\nunsigned long n = 3;\n")
        names = _external_data(src)
        self.assertEqual(names, ["otfd_failput", "otfd_traceon", "otfd_trace", "n"])
        # the collision the guest build hit (IFO196, OTFD@TRA) is seen
        self.assertEqual({n[:8].upper() for n in names[1:3]}, {"OTFD_TRA"})

    def test_name_scanner(self):
        src = "int open(const char *p, int f, ...)\n{\n}\nstatic int fail(int e)\n{\n}\n" \
              "char *getcwd(char *b, size_t n)\n{\n}\nstruct dirent *readdir(DIR *d)\n{\n}\n"
        self.assertEqual(_external_functions(src), ["open", "getcwd", "readdir"])


if __name__ == "__main__":
    unittest.main()
