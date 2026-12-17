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
                                   "omvsscr.c", "omvsredir.c")]   # OSE-210, OSE-212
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


class CatRouting(unittest.TestCase):
    """OSE-211 U2, U2b and U3b (design note 2026-12-14 §3.2-§3.6). The routing
    decides whether a cat command opens the SVC 244 window, so its order is
    checked here; sh_catext itself is host-run in c-omvs/test_omvsenv.c."""

    def test_builtin_cat_accepts_only_u_and_other_option_sets_unchanged(self):
        src = _code("src/omvs/omvscmd.c")
        heads = [(m.start(), m.group(1)) for m in re.finditer(r"static int (\w+)\(", src)]
        sets = {}
        for m in re.finditer(r'options\(argc, argv, "([^"]*)"', src):
            fn = [n for at, n in heads if at < m.start()][-1]
            sets[fn] = m.group(1)
        self.assertEqual(sets, {"b_ls": "a", "b_cat": "u", "b_cp": "", "b_mkdir": "", "b_rm": ""})

    def test_simple_cat_routes_by_operands_before_the_window(self):
        shell = _code("src/omvs/omvs.c")
        body = shell[shell.index("static void run_line(const char *line)\n{"):]
        body = body[:body.index("g_status = run_builtin(b, argc, argv, redir ? rfile : 0, redir == SH_REDIR_APPEND);")]
        order = ["b = cmd_find(word);", 'strcmp(word, "cat") == 0', "sh_catext(cc, cv)", "b = 0;",
                 "if (!b) {", "run_job(stage, 1);"]
        pos = [body.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("strncpy(cp, stage[0], OMVS_LINE_MAX);", body)   # the predicate splits a copy
        # R211-10: the copy is split as run_job splits (the process limit),
        # not with the built-in's SH_ARGS_MAX
        self.assertIn("*cv[PR_ARGS_MAX + 3];", body)
        self.assertIn("cc = sh_split(cp, cv, PR_ARGS_MAX + 2);", body)
        self.assertNotIn("sh_split(cp, cv, SH_ARGS_MAX)", body)
        self.assertIn("c = sh_split(stage[k], av[k], PR_ARGS_MAX + 2);", shell)
        self.assertRegex(_code("src/process/process.h"), r"#define PR_ARGS_MAX\s+49\b")

    def test_pipeline_refuses_builtin_cat_before_any_check_or_spawn(self):
        shell = _code("src/omvs/omvs.c")
        job = shell[shell.index("static void run_job(char **stage, int n)"):]
        job = job[:job.index("hold = k > 0 ? wr : -1;")]
        order = ['strcmp(word[k], "cat") == 0 && !sh_catext(c, av[k])',
                 "omvs: cat: a file operand needs the built-in cat, which cannot run in a pipeline",
                 "g_status = g_job.status = 2;", "sh_jobchk(", "auth_end()", "ose_spawn("]
        pos, at = [], 0
        for o in order:                       # each after the previous one
            at = job.index(o, at)
            pos.append(at)
        self.assertEqual(pos, sorted(pos))
        jb = shell[shell.index("static int job_builtin(const char *w)"):shell.index("static const char *job_resolve(")]
        self.assertLess(jb.index('strcmp(w, "cat") == 0'), jb.index("cmd_find(w)"))

    def test_u3b_hides_only_141_of_a_stage_that_is_not_last(self):
        shell = _code("src/omvs/omvs.c")
        self.assertIn("!(quiet && (e->rc & 0xFF) == 141)", shell)
        self.assertEqual(re.findall(r"stage_end\(word\[k\], &ends\[k\], ([^)]*)\)", shell), ["k < n - 1"])
        # the test build's _job line reports every stage's status (RCS), so a
        # guest test can see the 141 that U3b no longer prints
        self.assertIn('"OMVST JOBRC"', shell)

    def test_background_cat_unchanged(self):
        shell = _code("src/omvs/omvs.c")
        bg = shell[shell.index("static void run_background(const char *line)"):]
        bg = bg[:bg.index("ose_spawn(")]
        self.assertNotIn("sh_catext", bg)


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class RedirTarget(unittest.TestCase):
    """OSE-212 decision A1 (design note 2026-12-15 §5): rd_open over a fake
    file layer that fails every call in turn."""

    def test_rd_open(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test_omvsredir.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(ROOT / "src" / "omvs"), "-o", str(exe),
                   str(ROOT / "tests" / "host" / "c-omvs" / "test_omvsredir.c"),
                   str(ROOT / "src" / "omvs" / "omvsredir.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 80)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_pure(self):
        src = _code("src/omvs/omvsredir.c")
        self.assertNotIn("__asm__", src)
        self.assertNotIn("#include \"omvs.h\"", src)
        for call in ("open(", "read(", "write(", "unlink(", "stat("):
            self.assertIsNone(re.search(r"(?<![>\w])" + re.escape(call), src), call)


class Redirection(unittest.TestCase):
    """OSE-212 decisions G, W, O, S (design note 2026-12-15 §3-§7): the order
    that keeps the target inside the SVC 244 window and every refusal before
    a process or a window."""

    def setUp(self):
        self.shell = _code("src/omvs/omvs.c")
        self.cmd = _code("src/omvs/omvscmd.c")

    def body(self, src, head):
        i = src.index(head)
        return src[i:src.index("\n}\n", i)]

    def test_run_builtin_window_order(self):
        rb = self.body(self.shell, "static int run_builtin(")
        self.assertIn("files = cmd_files(b) || rfile;", rb)
        child = rb.index("ose_children() > 0")
        begin = rb.index("auth_begin()")
        tried = rb.index("try(do_builtin, &r)")
        abort = rb.index("try(do_redir_abort, &left)")
        end = rb.index("auth_end()", tried)
        self.assertLess(child, begin)
        self.assertLess(begin, tried)
        self.assertLess(tried, abort)
        self.assertLess(abort, end)
        db = self.body(self.shell, "static int do_builtin(")
        self.assertLess(db.index("cmd_rdbegin("), db.index("cmd_call("))
        self.assertLess(db.index("cmd_call("), db.index("cmd_rdend(0)"))
        # the target is opened nowhere else
        self.assertEqual(self.shell.count("cmd_rdbegin("), 1)
        self.assertEqual(self.cmd.count("rd_open("), 1)

    def test_abend_cleanup(self):
        """R212-1, R212-3, R212-4: after an ABEND, cmd_rdabort runs in its own
        try() while the redirection is active (bounded), inside the window;
        if it cannot prove everything closed, the shell ends fatally with
        the state kept instead of going on."""
        rb = self.body(self.shell, "static int run_builtin(")
        loop = rb.index("for (tries = 0; cmd_rdactive() && tries < 4; tries++)")
        tried = rb.index("try(do_redir_abort, &left)")
        fail = rb.index("cmd_rdfail();")
        fatal = rb.index("proc_fatal(", fail)
        self.assertLess(rb.index("try(do_builtin, &r)"), loop)
        self.assertLess(loop, tried)
        self.assertLess(tried, fail)
        self.assertLess(fatal, rb.index("if (files && auth_end())"))
        self.assertNotIn("cmd_rdforget", self.shell + self.cmd)
        # the shell's test is the state's own flag, set before rd_open's first call
        self.assertIn("return rd_active(&g_rd);", self.body(self.cmd, "int cmd_rdactive(void)"))
        rd = _code("src/omvs/omvsredir.c")
        op = self.body(rd, "int rd_open(")
        self.assertLess(op.index("st->active = 1;"), op.index("o->kind("))
        self.assertNotRegex(op, r"=\s*o->open\(")
        self.assertEqual(rd.count("o->open("), 1)                   # only in rd_openslot
        # R212-3: the target is closed by rd_end, recorded until the close returned
        end = self.body(self.cmd, "int cmd_rdend(int quiet)")
        self.assertIn("rd_end(&g_rdops, &g_rd)", end)
        self.assertNotIn("close(", end.replace("rd_end(", ""))
        self.assertIn("r = rd_close(o, &st->fd);", self.body(rd, "int rd_end("))
        ab = self.body(self.cmd, "int cmd_rdabort(void)")
        self.assertLess(ab.index("rd_abort(&g_rdops, &g_rd, &closed)"), ab.index("rd_init(&g_rd);"))
        self.assertIn("if (left == 0) {", ab)

    def test_interrupted_open_is_fatal(self):
        """R212-6: an open that did not return leaves a descriptor nobody
        recorded (libose fills its table entry before it returns); rd_abort
        never ends such a redirection, so the shell ends fatally, and the
        report names the interrupted open instead of "1 of 0"."""
        rd = _code("src/omvs/omvsredir.c")
        slot = self.body(rd, "static int rd_openslot(")
        self.assertLess(slot.index("st->opening = 1;"), slot.index("o->open("))
        self.assertLess(slot.index("o->open("), slot.index("st->opening = 0;"))
        ab = self.body(rd, "int rd_abort(")
        self.assertNotIn("st->opening = 0", ab)
        self.assertLess(ab.index("if (st->opening)"), ab.index("if (left == 0)"))
        fail = self.body(self.cmd, "static void rdfail_say(void)")
        self.assertIn("if (g_rd.opening)", fail)
        self.assertNotIn("g_rd.nchk ? g_rd.nchk : 1", self.cmd)
        # libose: the entry is filled before open returns (the case itself)
        op = self.body(_code("src/libose/osefs.c"), "int open(")
        self.assertLess(op.index("g_files[i].fp = fp;"), op.index("return OSE_FD_FIRST + i;"))

    def test_isopen_without_path_lookup(self):
        """R212-5: whether the layer still holds a descriptor comes from
        libose's own table (isatty), not from fstat's path lookup."""
        op = self.body(self.cmd, "static int op_isopen(int fd)")
        self.assertIn("isatty(fd)", op)
        self.assertIn("rd_tty_held(t, errno)", op)
        self.assertNotIn("stat(", op)
        fs = _code("src/libose/osefs.c")
        tty = self.body(fs, "int isatty(int fd)")
        self.assertIn("!ofile(fd)", tty)
        self.assertIn("errno = EBADF;", tty)
        self.assertIn("errno = ENOTTY;", tty)
        self.assertNotIn("lookup(", tty)

    def test_shell_refuses_exit_and_hooks_before_their_handlers(self):
        """R212-2: exit and test hooks that are not built-ins get decision W's
        refusal before shell() hands them to their own code."""
        sh = self.body(self.shell, "static int shell(")
        pre = sh.index("line_redir_pre(kind, line, job_builtin, &bad)")
        self.assertLess(pre, sh.index("switch (kind)"))
        self.assertLess(pre, sh.index("g_status = 2;", pre) + 1)
        self.assertIn("redir_say(rr, bad);", sh[pre:pre + 200])

    def test_run_line_refusals_first(self):
        rl = self.body(self.shell, "static void run_line(const char *line)\n{")
        scan = rl.index("redir = sh_redir(buf, rfile, sizeof rfile, &bad);")
        self.assertLess(scan, rl.index("n = sh_stages("))
        self.assertLess(rl.index("if (redir < 0)"), rl.index("n = sh_stages("))
        m5 = rl.index("if (redir && (bg || n > 1))")
        self.assertLess(m5, rl.index("run_background(stage[0])"))
        self.assertLess(m5, rl.index("run_job(stage, n)"))
        wait = rl.index('strcmp(word, "wait") == 0')
        self.assertLess(wait, rl.index("if (redir)", wait))
        self.assertLess(rl.index("if (redir)", wait), rl.index("run_wait(msg)"))
        ext = rl.index("if (!b) {")
        self.assertLess(rl.index("say(REDIR_M5)", ext), rl.index("run_job(stage, 1)"))
        self.assertIn("run_builtin(b, argc, argv, redir ? rfile : 0, redir == SH_REDIR_APPEND)", rl)
        self.assertIn("run_builtin(cmd_null(), 0, 0, rfile, redir == SH_REDIR_APPEND)", rl)
        self.assertEqual(self.shell.count("run_builtin("), 3)   # definition and two calls

    def test_output_split(self):
        """Decision O: standard output through cmd_put, diagnostics cmd_out."""
        for name in ("b_echo", "b_pwd", "ls_dir", "b_ls", "b_export"):
            self.assertIn("cmd_put(", self.body(self.cmd, f"static int {name}("), name)
        ls = self.body(self.cmd, "static int ls_dir(")
        self.assertIn('cmd_out(g_msg);\n        return 2;', ls)       # cannot open: diagnostic
        cat = self.body(self.cmd, "static int cat_file(")
        self.assertIn("if (g_sink >= 0) {", cat)
        self.assertIn("sink_write(buf, n)", cat)                     # bytes as they are
        for name in ("b_cd", "b_cp", "b_mkdir", "b_rm", "b_unset", "cp_one"):
            self.assertNotIn("cmd_put(", self.body(self.cmd, f"static int {name}("), name)

    def test_cat_input_is_output(self):
        rb = self.body(self.cmd, "int cmd_rdbegin(")
        self.assertLess(rb.index("same_path(argv[i], path)"), rb.index("rd_open("))
        self.assertIn('"cat: %.200s: input file is output file"', rb)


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
