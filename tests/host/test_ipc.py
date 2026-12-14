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
IPC = ["src/ipc/osepipe.c", "src/ipc/osepipw.c", "src/ipc/osetty.c"]   # osetty.c: OSE-210
PFD = ["src/libose/osepfd.c", "src/libose/osettyf.c"]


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
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-DOSE_PFD_SEAM", "-I", str(tmp), "-I", str(ROOT / "src" / "ipc"),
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


def _driver():
    spec = importlib.util.spec_from_file_location("ipc_guest", ROOT / "tests" / "guest" / "ipc" / "ipc_guest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DriverOracles(unittest.TestCase):
    """The guest driver's pass criteria (review r5: R204-11, R204-12)."""

    HP1 = "\n".join([
        " OMVST HP1 WAITING PID=2 RECB=809BDC68 RW=1",
        " OMVST HP1 ENDED 1 RECB=809BDC68 FLAGS=16",
        " OMVST HP1 POST TRY=202000 RECB=809BDC68",
        " OMVST HP1 CLOSE RC=0 LIVE=0",
    ])

    def test_kept_needs_freek_and_totalk(self):
        g = _driver()
        self.assertTrue(g.kept((6504, 6852), (6504, 6852)))
        self.assertFalse(g.kept((6504, 6852), (6504, 6848)))   # a 4 KiB object lost, largest block intact
        self.assertFalse(g.kept((6504, 6852), (6500, 6852)))
        self.assertFalse(g.kept(None, (6504, 6852)))
        self.assertFalse(g.kept((6504, 6852), None))

    def test_hp1_requires_s202_and_a_live_shell(self):
        g = _driver()
        self.assertTrue(g.hp1_result(self.HP1, True)[0])
        self.assertTrue(g.hp1_result(self.HP1.replace("FLAGS=16", "FLAGS=6"), True)[0])
        for bad in (self.HP1.replace("TRY=202000", "TRY=000000"),     # the POST succeeded
                    self.HP1.replace("TRY=202000", "TRY=0C4000"),     # another ABEND
                    self.HP1.replace("RECB=809BDC68 RW", "RECB=009BDC68 RW"),  # not waiting
                    self.HP1.replace("FLAGS=16", "FLAGS=2"),          # not FORCED
                    self.HP1.replace("POST TRY=202000 RECB=809BDC68", "POST TRY=202000 RECB=809BDC70"),
                    self.HP1.replace("LIVE=0", "LIVE=1"),
                    self.HP1.replace(" OMVST HP1 CLOSE RC=0 LIVE=0", "")):
            self.assertFalse(g.hp1_result(bad, True)[0], bad)
        self.assertFalse(g.hp1_result(self.HP1, False)[0])          # the shell ended

    def test_own_cases_use_kept_and_h_check_uses_hp1_result(self):
        text = (ROOT / "tests" / "guest" / "ipc" / "ipc_guest.py").read_text(encoding="utf-8")
        self.assertIn('CHECKS["a_own_return"] = st == "exit status 0" and kept(b, a)', text)
        self.assertIn('CHECKS["a_own_exit"] = st == "exit status 3" and kept(b, a)', text)
        self.assertIn('CHECKS["h_hp1_s202"], DATA["hp1"]["facts"] = hp1_result(text, alive)', text)
        self.assertNotIn("h_hp1_measured", text)


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class TtyChannel(unittest.TestCase):
    """OSE-210: the terminal channel (design 2026-12-12 §7, §14): the slot
    and hangup tests (R210-6, R210-7) and the channel tests, with the stub
    machine of test_osepipe.c."""

    def test_osetty(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test_osetty.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(ROOT / "src" / "ipc"),
                   "-I", str(ROOT / "src" / "libose"), "-o", str(exe),
                   str(ROOT / "tests" / "host" / "c-ipc" / "test_osetty.c"),
                   str(ROOT / "src" / "ipc" / "osetty.c"), str(ROOT / "src" / "ipc" / "osepipe.c"),
                   str(ROOT / "src" / "libose" / "osettyf.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 150)
            self.assertEqual(r.returncode, 0, r.stdout)


class TtySourceRules(unittest.TestCase):
    """OSE-210 rules the host test cannot run (prspawn.c is MVS code)."""

    def test_wrabt_is_osp_write_without_abort(self):
        text = _code("src/ipc/osepipe.c")
        self.assertIn("return osp_wrabt(p, buf, n, o, 0, 0);", _body(text, "long osp_write("))
        body = _body(text, "long osp_wrabt(")
        # the abort test only after the clear and its re-check, and after a wake
        i_clear, i_abort, i_wait = (body.index("clear_ecb(&p->wecb, o);"),
                                    body.rindex("if (abort && (e = abort(actx)) != 0)"),
                                    body.index("o->wait(&p->wecb, o->ctx);"))
        self.assertLess(i_clear, i_abort)
        self.assertLess(i_abort, i_wait)
        self.assertIn("if (abort && woke) {", body)

    def test_force_before_detach(self):
        body = _body(_code("src/process/prspawn.c"), "static int end_one(int i)")
        self.assertLess(body.index("ott_force(m->att, osp_mvsops());"), body.index("DETACH (%1)"))

    def test_cleanup_closes_the_ring(self):
        text = _code("src/process/prspawn.c")
        body = _body(text, "static int do_pclose(PR_MVS *m)")
        self.assertIn("osp_setf(m->ring, OSP_WCLOSED, o);", body)
        self.assertIn("osp_finish(m->ring, OSP_WRITE, o);", body)
        self.assertIn("if (m->pipes || m->ring) {", _body(text, "static int pr_thread("))

    def test_reap_drains_before_it_frees(self):
        body = _body(_code("src/process/prspawn.c"), "static void reap(int i)")
        i_det = body.index("cthread_detach(m->task)")
        i_drain = body.index("ott_drain(m->ring")
        i_free = body.index("free(m->ring);")
        self.assertLess(i_det, i_drain)
        self.assertLess(i_drain, i_free)

    def test_spawn_reader_rules(self):
        body = _body(_code("src/process/prspawn.c"), "int ose_spawn(")
        self.assertIn('"a terminal fd 0 only for a foreground job"', body)
        self.assertIn('"a second terminal reader in one job"', body)
        # the map gets TTY entries only under a session (full screen)
        self.assertIn("if (g_sess) {", body)
        self.assertIn("osp_maptty(&m->fdmap, k, m->att);", body)

    def test_hangup_before_the_wakes(self):
        body = _body(_code("src/process/prspawn.c"), "void ose_thup(void)")
        self.assertLess(body.index("ott_hangup(g_sess"), body.index("ott_hupw(m->att"))
        self.assertIn("!m->forced", body)

    def test_channel_has_no_svc_or_lock(self):
        for f in ("src/ipc/osetty.c", "src/libose/osettyf.c"):
            text = _code(f)
            self.assertNotIn("__asm__", text, f)
            self.assertNotRegex(text, r"\bENQ\b|\b(lock|unlock)\s*\(", f)
            self.assertNotRegex(text, r"#include\s*<(mvs|ibm|s370)/", f)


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
        # R204-5, R204-10: with pclose 0, or an end closed without its DONE
        # bit, a live peer is woken even if the end was closed
        body = _body(_code("src/ipc/osepipe.c"), "int spt_reap(")
        i_close = body.index("osp_close(x->p")
        i_if = body.index("if ((!pclose || !osp_done(x->p, k + 1, o)) && peer_live(x, k, alive))")
        i_peer = body.index("osp_peer(x->p")
        self.assertLess(i_close, i_if)
        self.assertLess(i_if, i_peer)

    def test_close_sets_done_after_the_wake(self):
        # R204-10: DONE only after the wake, in osp_close, osp_finish and
        # libose's close (whose test seam sits between flag and wake)
        text = _code("src/ipc/osepipe.c")
        for fn in ("int osp_close(", "int osp_finish("):
            body = _body(text, fn)
            self.assertLess(body.index("osp_peer(p, end, o);"), body.index("osp_setf(p, done_bit(end), o);"))
        close = _body(_code("src/libose/osepfd.c"), "int opfd_close(int fd)")
        i_set, i_seam, i_fin = close.index("osp_setf(p,"), close.index("opfd_seam();"), close.index("osp_finish(p, end")
        self.assertLess(i_set, i_seam)
        self.assertLess(i_seam, i_fin)
        self.assertIn("#ifdef OSE_PFD_SEAM", close)

    def test_close_seam_only_in_the_test_programs(self):
        build = (ROOT / "tests" / "guest" / "omvs" / "build.sh").read_text(encoding="utf-8")
        for line in build.splitlines():
            if "-o $o/OMVS " in line or "-o $o/OMVST " in line:
                self.assertNotIn("OSE_PFD_SEAM", line)
        self.assertIn("cc370 -O1 -DOSE_PFD_SEAM $inc -o $o/$m tests/guest/ipc/pipet.c", build)
        # OSE-208: the TPUT seam only in the terminal test modules
        for line in build.splitlines():
            if "-o $o/OMVS " in line or "-o $o/OMVST " in line or "pipet.c" in line:
                self.assertNotIn("OSE_TFD_SEAM", line)
        self.assertIn("cc370 -O1 -DOSE_TFD_SEAM $inc -o $o/$m tests/guest/tty/ttyt.c", build)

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
        i_call, i_done = body.index("try(do_call, &m->req)"), body.index("m->req.done = 1;\n    if (m->pipes || m->ring)")
        i_pc = body.index("try(do_pclose, m)")
        self.assertLess(i_call, i_done)
        self.assertLess(i_done, i_pc)
        self.assertIn("m->pclose = code == 0;", body)
        pc = _body(text, "static int do_pclose(")
        i_h1, i_set = pc.index("m->phook == 1"), pc.index("osp_setf(")
        i_h2, i_peer = pc.index("m->phook == 2"), pc.index("osp_finish(")
        self.assertLess(i_h1, i_set)
        self.assertLess(i_set, i_h2)
        self.assertLess(i_h2, i_peer)
        self.assertEqual(pc.count('"ABEND\\t3908"'), 2)

    def test_reap_and_forced_end(self):
        text = _code("src/process/prspawn.c")
        reap = _body(text, "static void reap(int i)")
        self.assertIn("spt_reap(&g_pipes, i, m->pclose == 1, reap_alive, reap_ops());", reap)
        # R204-10: the reap's POST is inside try(); only toward a live child
        self.assertIn("try(reap_post1, ecb)", _body(text, "static void reap_post("))
        alive = _body(text, "static int reap_alive(int j)")
        self.assertIn("PR_RUNNING", alive)
        self.assertIn("!(m->task->termecb & PR_ECB_POSTED)", alive)
        self.assertLess(reap.index("cthread_detach"), reap.index("spt_reap"))
        self.assertLess(reap.index("spt_reap"), reap.index("free(m);"))
        # OSE-209: the DETACH is end_one(), called by ose_end_all after
        # spt_force and by ose_endset after spt_fset (both before any DETACH)
        end = _body(text, "int ose_end_all(void)")
        self.assertLess(end.index("spt_force(&g_pipes"), end.index("end_one(i)"))
        es = _body(text, "int ose_endset(const int *pids, int n)")
        self.assertLess(es.index("spt_fset(&g_pipes"), es.index("end_one(sl[k])"))
        one = _body(text, "static int end_one(int i)")
        self.assertLess(one.index("m->task->tcb = 0;"), one.index("spt_detached(&g_pipes, i"))
        self.assertLess(one.index("if (rc != 0)"), one.index("spt_detached(&g_pipes, i"))
        self.assertEqual(text.count("end_one("), 3, "defined once, called by the two forced ends")

    def test_fset_checks_before_it_forces(self):
        # OSE-209 (approved OSE-204 extension, review r3): EBUSY before any
        # FORCED; spt_force is not used for a job
        body = _body(_code("src/ipc/osepipe.c"), "int spt_fset(")
        self.assertLess(body.index("return EBUSY;"), body.index("osp_setf(x->p, OSP_FORCED, o);"))
        self.assertEqual(body.count("osp_setf("), 1)
        self.assertNotIn("osp_peer(", body)

    def test_map_is_word_3(self):
        # OSE-204 wrote word 3 only with a pipe end; OSE-208 writes it for
        # every child (a TERM entry is the shell's terminal, R208-4)
        spawn = _body(_code("src/process/prspawn.c"), "int ose_spawn(")
        self.assertIn("m->plist[1] = (unsigned)m->env | 0x80000000U;", spawn)
        self.assertIn("m->plist[2] = (unsigned)&m->fdmap | 0x80000000U;", spawn)
        self.assertNotIn("if (m->pipes) {                     /* word 3", spawn)
        i_null = spawn.index("osp_mapnull(&m->fdmap)")
        i_w3 = spawn.index("m->plist[2] = (unsigned)&m->fdmap | 0x80000000U;")
        self.assertLess(i_null, i_w3)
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
