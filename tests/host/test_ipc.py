"""OSE-204 host tests: the bounded pipe (src/ipc/, src/libose/osepfd.c).

- src/ipc/osepipe.c and src/libose/osepfd.c are compiled with the host C
  compiler and driven by tests/host/c-ipc/test_osepipe.c, with stub CS, WAIT
  and POST that model the ECB bits and report a WAIT nobody would POST as a
  hang (design note docs/research/2026-12-10-bounded-pipe-design.md §8).
- Source rules: no ENQ or lock in the pipe code (§4, R204-6); the MVS
  operations are __cas, WAIT and POST (§7 R0); the process seams of §4
  (pr_thread's second try(), the reap fallback, FORCED before the first
  DETACH); the environment import ignores a third parameter word (§5).
- External names of the new files are unique in their first 8 characters
  among the shell's, libose's and the test module's (MVS external names).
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
IPC = ["src/ipc/osepipe.c", "src/ipc/osepipw.c"]
PFD = ["src/libose/osepfd.c"]


def _code(path):
    return re.sub(r"/\*.*?\*/", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)


def _body(text, start):
    body = text[text.index(start):]
    return body[:body.index("\n}\n")]


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class PureParts(unittest.TestCase):
    def test_osepipe(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            (tmp / "ose").mkdir()
            shutil.copy(ROOT / "src" / "libose" / "include" / "ose" / "fsconst.h", tmp / "ose" / "fsconst.h")
            exe = tmp / "test_osepipe.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(tmp), "-I", str(ROOT / "src" / "ipc"),
                   "-I", str(ROOT / "src" / "libose"), "-o", str(exe),
                   str(ROOT / "tests" / "host" / "c-ipc" / "test_osepipe.c"),
                   str(ROOT / "src" / "ipc" / "osepipe.c"), str(ROOT / "src" / "libose" / "osepfd.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 100)
            self.assertEqual(r.returncode, 0, r.stdout)


class SourceRules(unittest.TestCase):
    def test_no_enq_or_lock_in_the_pipe_code(self):
        # R204-6: the protocol takes no ENQ and calls no libc370 lock()
        # directly; atexit's transient ENQ is libc370's (design §4)
        for f in IPC + PFD:
            text = _code(f)
            self.assertNotRegex(text, r"\bENQ\b|\bDEQ\b", f)
            self.assertNotRegex(text, r"\b(lock|unlock|testlock|trylock)\s*\(", f)
            self.assertNotIn("mvs/lock.h", text, f)
        fs = _code("src/libose/osefs.c")
        self.assertNotRegex(fs, r"\b(lock|unlock)\s*\(|\bENQ\b", "osefs.c")

    def test_pure_parts_have_no_mvs_dependency(self):
        for f in ("src/ipc/osepipe.c", "src/libose/osepfd.c"):
            text = _code(f)
            self.assertNotRegex(text, r"#include\s*<(mvs|ibm|s370)/", f)
            self.assertNotIn("__asm__", text, f)

    def test_mvs_operations(self):
        text = _code("src/ipc/osepipw.c")
        self.assertIn("return __cas(mem, expect, value);", text)
        self.assertIn('"WAIT\\tECB=(%0)"', text)
        self.assertIn('"POST\\t(%0),0"', text)
        self.assertNotIn("cthread_wait", text)

    def test_wake_checks_forced_and_posts_only_a_waiter(self):
        body = _body(_code("src/ipc/osepipe.c"), "static void wake(")
        i_forced, i_cas = body.index("OSP_FORCED"), body.index("OSP_ECB_POSTED) == 0")
        i_wait, i_post = body.index("e & OSP_ECB_WAIT"), body.index("o->post(ecb")
        self.assertLess(i_forced, i_cas)
        self.assertLess(i_cas, i_wait)
        self.assertLess(i_wait, i_post)

    def test_reap_wakes_after_a_failed_cleanup(self):
        # R204-5: with pclose 0 the peer is woken even if the end was closed
        body = _body(_code("src/ipc/osepipe.c"), "int spt_reap(")
        i_close, i_if, i_peer = body.index("osp_close(x->p"), body.index("if (!pclose)"), body.index("osp_peer(x->p")
        self.assertLess(i_close, i_if)
        self.assertLess(i_if, i_peer)

    def test_registration_latch_only_on_zero(self):
        # R204-6: the latch is set only when atexit returned 0; pipe() fails
        # ENOMEM before it allocates anything
        text = _code("src/libose/osepfd.c")
        reg = _body(text, "static int registered(void)")
        self.assertIn("g_env->reg(opfd_term) != 0)\n        return ENOMEM;", reg)
        self.assertLess(reg.index("return ENOMEM"), reg.index("g_latch = 1"))
        pipe = _body(text, "int opfd_pipe(")
        self.assertLess(pipe.index("registered() != 0"), pipe.index("g_env->alloc("))
        take = _body(text, "static void take(void)")
        self.assertLess(take.index("registered() != 0"), take.index("g_fd[fd].kind = k[fd]"))

    def test_pr_thread_closes_in_a_second_try(self):
        text = _code("src/process/prspawn.c")
        body = _body(text, "static int pr_thread(")
        i_call, i_done = body.index("try(do_call, &m->req)"), body.index("m->req.done = 1;\n    if (m->pipes)")
        i_pc = body.index("try(do_pclose, m)")
        self.assertLess(i_call, i_done)
        self.assertLess(i_done, i_pc)
        self.assertIn("m->pclose = code == 0;", body)
        pc = _body(text, "static int do_pclose(")
        i_h1, i_set = pc.index("m->phook == 1"), pc.index("osp_setf(")
        i_h2, i_peer = pc.index("m->phook == 2"), pc.index("osp_peer(")
        self.assertLess(i_h1, i_set)
        self.assertLess(i_set, i_h2)
        self.assertLess(i_h2, i_peer)
        self.assertEqual(pc.count('"ABEND\\t3908"'), 2)

    def test_reap_and_forced_end(self):
        text = _code("src/process/prspawn.c")
        reap = _body(text, "static void reap(int i)")
        self.assertIn("spt_reap(&g_pipes, i, m->pclose == 1, osp_mvsops());", reap)
        self.assertLess(reap.index("cthread_detach"), reap.index("spt_reap"))
        self.assertLess(reap.index("spt_reap"), reap.index("free(m);"))
        end = _body(text, "int ose_end_all(void)")
        self.assertLess(end.index("spt_force(&g_pipes"), end.index('"DETACH (%1)'))
        self.assertLess(end.index("m->task->tcb = 0;"), end.index("spt_detached(&g_pipes, i"))
        self.assertLess(end.index("if (rc != 0) {"), end.index("spt_detached(&g_pipes, i"))

    def test_map_is_word_3_only_with_pipes(self):
        spawn = _body(_code("src/process/prspawn.c"), "int ose_spawn(")
        self.assertIn("m->plist[1] = (unsigned)m->env | 0x80000000U;", spawn)
        self.assertIn("m->plist[2] = (unsigned)&m->fdmap | 0x80000000U;", spawn)
        self.assertLess(spawn.index("osp_mapinit(&m->fdmap)"), spawn.index("cthread_create_ex("))
        self.assertLess(spawn.index("cthread_create_ex("), spawn.index("spt_give(&g_pipes"))

    def test_env_import_ignores_a_third_word(self):
        # design §5: ose_envblock reads word 2 by index; a third word is not seen
        text = _code("src/cmds/oseenv.c")
        self.assertIn("arraycount(&grt->grtptrs) < 2", text)
        self.assertIn("return arrayget(&grt->grtptrs, 2);", text)
        fs = _code("src/libose/osefs.c")
        self.assertIn("arraycount(&grt->grtptrs) < 3", fs)
        self.assertIn("return arrayget(&grt->grtptrs, 3);", fs)

    def test_pipe_left_the_stub_list(self):
        self.assertNotRegex(_code("src/libose/osestub.c"), r"\bint pipe\(")
        self.assertRegex(_code("src/libose/osefs.c"), r"\nint pipe\(int fds\[2\]\)\n\{")


class ExternalNames(unittest.TestCase):
    def test_names_unique_in_8(self):
        spec = importlib.util.spec_from_file_location("test_omvscmd", ROOT / "tests" / "host" / "test_omvscmd.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for files in (mod.SHELL + mod.FS + mod.TEST_ONLY,
                      ["tests/guest/ipc/pipet.c", "src/omvs/omvsterm.c"] + mod.FS + IPC):
            seen = {}
            for n, f in mod._names(list(dict.fromkeys(files))):
                k = n[:8].upper().replace("_", "@")
                self.assertNotIn(k, seen, f"{n} ({f}) and {seen.get(k)} share the external name {k}")
                seen[k] = (n, f)
        for n in ("OSP@READ", "OSP@WRIT", "OSP@PEER", "SPT@REAP", "OPFD@PIP", "OSE@PIPN", "OSE@PIPC", "PIPE"):
            self.assertIn(n, {k for k in seen} | {n2[:8].upper().replace("_", "@") for n2, _ in
                                                   mod._names(mod.SHELL + mod.FS)})
