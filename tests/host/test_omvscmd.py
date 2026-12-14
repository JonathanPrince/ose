"""OSE-104 host tests: the built-ins' pure parts and the shell's source rules.

- omvsargs.c (word splitting), omvsenv.c (variables, environment block) and
  src/cmds/oseenvw.c (reading the block in a command) are compiled with the
  host C compiler and driven by tests/host/c-omvs/test_omvsenv.c.
- Every external name linked into OMVS, OMVST and ENVT is unique in its
  first 8 characters (MVS external names), and none collides with libc370,
  libufs or the OSE file layer.
- Source rules: the file built-ins run inside the SVC 244 window; the test
  file hooks exist only in the test build; the built-ins add no access
  check of their own (human decision 2026-12-02).
"""
import importlib.util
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

_spec = importlib.util.spec_from_file_location("test_libose", ROOT / "tests" / "host" / "test_libose.py")
_tl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tl)
external_functions = _tl._external_functions

SHELL = ["src/omvs/" + f for f in ("omvs.c", "omvsline.c", "omvsreg.c", "omvsexec.c", "omvsargs.c",
                                   "omvsenv.c", "omvscmd.c", "omvsterm.c", "omvsauth.c",
                                   "omvsscr.c")]   # OSE-210
SHELL += ["src/process/" + f for f in ("prargv.c", "prenv.c", "prbind.c", "prstat.c", "prtab.c", "prspawn.c")]
SHELL += ["src/ipc/osepipe.c", "src/ipc/osepipw.c", "src/ipc/osetty.c"]     # OSE-204, OSE-210
FS = ["src/libose/osefs.c", "src/libose/osemap.c", "src/libose/osestub.c", "src/libose/osepfd.c",
      "src/libose/osetfd.c", "src/libose/osetfdw.c", "src/libose/osettyf.c"]   # OSE-208, OSE-210
TEST_ONLY = ["tests/guest/omvs/omvsth.c"]
ENVT = ["tests/guest/omvs/envt.c", "src/cmds/oseenv.c", "src/cmds/oseenvw.c", "src/omvs/omvsterm.c"]


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class PureParts(unittest.TestCase):
    def test_split_env_block(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test_omvsenv.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(ROOT / "src" / "omvs"),
                   "-I", str(ROOT / "src" / "cmds"), "-o", str(exe),
                   str(ROOT / "tests" / "host" / "c-omvs" / "test_omvsenv.c"),
                   str(ROOT / "src" / "omvs" / "omvsargs.c"), str(ROOT / "src" / "omvs" / "omvsenv.c"),
                   str(ROOT / "src" / "omvs" / "omvsline.c"),
                   str(ROOT / "src" / "cmds" / "oseenvw.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 150)
            self.assertEqual(r.returncode, 0, r.stdout)


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class ScreenModel(unittest.TestCase):
    """OSE-210 step 2: src/omvs/omvsscr.c (design note 2026-12-12 §2-§5, §11)."""

    def test_screen_model(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test_omvsscr.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(ROOT / "src" / "omvs"), "-o", str(exe),
                   str(ROOT / "tests" / "host" / "c-omvs" / "test_omvsscr.c"),
                   str(ROOT / "src" / "omvs" / "omvsscr.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 350)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_no_svc_and_only_cp037_escape_forms(self):
        src = _code("src/omvs/omvsscr.c")
        self.assertNotIn("__asm__", src)
        self.assertNotIn("asm(", src)
        self.assertNotIn("#include \"omvs.h\"", src)
        # F2 (b): CP037 forms only; never the IBM-1047/bracket bytes of [ ] ^ not
        conv = src[src.index("static int escconv("):src.index("static int isintr(")]
        for b in ("0xAD", "0xBD", "0xB0", "0xD0"):
            self.assertNotIn("case " + b, conv)
        for b in ("0xBA", "0xBB", "0x4D", "0x5D", "0xC0", "0x5F", "0x6F", "0x7B", "0xF7"):
            self.assertIn("case " + b, conv)


def _names(files):
    out = []
    for f in files:
        out += [(n, f) for n in external_functions((ROOT / f).read_text(encoding="utf-8"))]
    return out


class ExternalNames(unittest.TestCase):
    def check_unique(self, files):
        seen = {}
        for n, f in _names(files):
            k = n[:8].upper().replace("_", "@")
            self.assertNotIn(k, seen, f"{n} ({f}) and {seen.get(k)} share the external name {k}")
            seen[k] = (n, f)
        return seen

    def test_omvst_names_unique_in_8(self):
        seen = self.check_unique(SHELL + FS + TEST_ONLY)
        for n in ("CMD@FIND", "SH@SPLIT", "SH@ENV@B", "TH@SHA", "OPEN"):
            self.assertIn(n, seen)

    def test_envt_names_unique_in_8(self):
        seen = self.check_unique(ENVT)
        self.assertIn("OSE@ENVI", seen)
        self.assertIn("OSE@ENVW", seen)

    @unittest.skipUnless((LIBC370 / "src").is_dir() and (UFSD / "client").is_dir(),
                         "needs the pinned libc370 and ufsd sources")
    def test_no_collision_with_libc370_or_libufs(self):
        ours = {n[:8].upper().replace("_", "@") for n, _ in _names(SHELL + TEST_ONLY + ENVT)
                if not n.startswith("main")}
        asm = re.compile(r'asm\s*\(\s*"([^"]+)"\s*\)')
        clash, seen = [], set()
        for base in (LIBC370 / "src", LIBC370 / "include", UFSD / "client", UFSD / "include"):
            for p in base.rglob("*"):
                if p.suffix not in (".c", ".h"):
                    continue
                t = p.read_text(encoding="latin-1")
                names = asm.findall(t) + (external_functions(t) if p.suffix == ".c" else [])
                seen.update(names)
                clash += [f"{p.relative_to(ROOT)}: {n}" for n in names
                          if n[:8].upper().replace("_", "@") in ours and n != "main"]
        for known in ("rename", "fopen", "ufsnew", "setenv", "@@APFSET"):
            self.assertIn(known, seen)
        self.assertEqual(clash, [])


def _code(path):
    return re.sub(r"/\*.*?\*/", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)


class SourceRules(unittest.TestCase):
    def test_file_builtins_in_the_window(self):
        src = _code("src/omvs/omvscmd.c")
        table = src[src.index("builtins[] = {"):src.index("{0, 0, 0}")]
        prod = table.split("#ifdef OMVS_TEST_HOOKS")[0]
        rows = dict((n, int(f)) for n, f in re.findall(r'\{"(\w+)", \w+, (\d)\}', prod))
        self.assertEqual(rows, {"echo": 0, "pwd": 0, "cd": 1, "ls": 1, "cat": 1, "cp": 1, "mkdir": 1, "rm": 1,
                                "export": 0, "unset": 0})
        shell = _code("src/omvs/omvs.c")
        body = shell[shell.index("static int run_builtin("):shell.index("static void run_line(const char *line)\n{")]
        order = ["files && auth_begin() != 0", "try(do_builtin", "files && auth_end()"]
        pos = [body.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))
        # a clear that fails after the built-in ends the shell (R101-1)
        after = body[body.index("files && auth_end()"):]
        self.assertTrue(re.match(r"files && auth_end\(\)\)\s*fatal_end\(1, attn_off\(\)\);", after))
        # the file layer is used only by the built-ins and the session close
        self.assertLess(shell.index("fs_left = fs_close();"), shell.index("finish();\n    if (fs_left)"))

    def test_session_close_fails_closed(self):
        """Review R104-1: the shell returns to READY only if the session is
        proven closed; otherwise it ends through fs_fatal() after finish()."""
        shell = _code("src/omvs/omvs.c")
        body = shell[shell.index("static int fs_close(void)"):shell.index("static void fs_fatal(void)")]
        prod = re.sub(r"#ifdef OMVS_TEST_HOOKS.*?#endif", "", body, flags=re.S)
        # a refused begin is reported, cleared and checked, and returns 1
        refused = prod[prod.index("if (auth_begin() != 0) {"):prod.index("code = try(do_term, 0);")]
        self.assertTrue(re.search(r"if \(auth_end\(\)\)\s*fatal_end\(1, attn_off\(\)\);", refused))
        self.assertIn("return 1;", refused)
        # after the close: clear and check at once, then the session must be gone
        after = prod[prod.index("code = try(do_term, 0);"):]
        self.assertTrue(re.match(r"code = try\(do_term, 0\);\s*if \(auth_end\(\)\)\s*fatal_end\(1, attn_off\(\)\);",
                                 after))
        self.assertIn("if (code || ose_fs_active()) {", after)
        self.assertEqual(prod.count("return 0;"), 2)       # nothing open; closed and proven gone
        self.assertLess(after.index("if (code || ose_fs_active())"), after.rindex("return 0;"))
        # main: the result is acted on after finish(), and fs_fatal never returns
        tail = shell[shell.index("fs_left = fs_close();"):]
        self.assertTrue(re.match(r"fs_left = fs_close\(\);\s*finish\(\);\s*if \(fs_left\)\s*fs_fatal\(\);", tail))
        fatal = shell[shell.index("static void fs_fatal(void)"):shell.index("static int shell(")]
        self.assertTrue(re.search(r'__asm__\("ABEND\\t3905"', fatal))
        self.assertIn("not returning to READY normally", fatal)
        # the two failure hooks exist only in the test build
        self.assertNotIn("g_term_hook", prod)
        self.assertNotIn("ahook_refuse", prod)
        auth = _code("src/omvs/omvsauth.c")
        begin = auth[auth.index("int auth_begin(void)"):auth.index("int auth_end(void)")]
        self.assertTrue(re.search(r"#ifdef OMVS_TEST_HOOKS\s*if \(fail_begin\)", begin))

    def test_hooks_only_in_test_build(self):
        src = _code("src/omvs/omvscmd.c")
        table = src[src.index("builtins[] = {"):src.index("{0, 0, 0}")]
        prod, test = table.split("#ifdef OMVS_TEST_HOOKS")
        self.assertNotIn("th_", prod)
        self.assertIn("th_mkfile", test)
        build = (ROOT / "tests" / "guest" / "omvs" / "build.sh").read_text(encoding="utf-8")
        omvs_line = [l for l in build.splitlines() if "-o $o/OMVS " in l][0]
        self.assertNotIn("omvsth.c", omvs_line)
        self.assertNotIn("OMVS_TEST_HOOKS", omvs_line)

    def test_no_access_check_of_their_own(self):
        """Access is UFSD's, on the object (human decision 2026-12-02): the
        built-ins call no owner, mode or RAKF check of their own."""
        src = _code("src/omvs/omvscmd.c")
        for word in ("st_uid", "st_gid", "S_IRUSR", "S_IWUSR", "RACHECK", "access(", "getuid", "geteuid"):
            self.assertNotIn(word, src)

    def test_env_passed_fresh_each_time(self):
        # OSE-209 (P1 (a)): a typed command is a job; the shell's variables
        # are rebuilt for each job before its first spawn, and ose_spawn
        # copies them into the child's own block (prenv.c)
        shell = _code("src/omvs/omvs.c")
        body = shell[shell.index("static void run_job("):shell.index("static void run_line(const char *line)\n{")]
        self.assertLess(body.index("build_env();"), body.index("ose_spawn(&g_job.pid[k]"))
        self.assertNotIn("static void run_external(", shell)
        sp = _code("src/process/prspawn.c")
        self.assertIn("envlen = pr_env_build(g_scratch, sizeof g_scratch, envp, cwd);", sp)
        self.assertIn("memcpy(m->env, g_scratch, (unsigned)envlen);", sp)
        ex = _code("src/omvs/omvsexec.c")
        self.assertIn("g_plist[1] = (unsigned)env | 0x80000000U;", ex)


if __name__ == "__main__":
    unittest.main()
