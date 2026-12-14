"""OSE-203 host tests: the process prototype's pure parts (src/process/).

- prargv.c, prenv.c, prbind.c, prstat.c and prtab.c are compiled with the
  host C compiler with src/cmds/oseenvw.c and driven by
  tests/host/c-process/test_process.c (design note
  docs/research/2026-12-07-process-prototype-design.md, §1, §3-§5).
- Their external names are unique in the first 8 characters (MVS external
  names) among themselves and with the shell's own files.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = os.environ.get("OSE_HOST_CC") or shutil.which("gcc") or shutil.which("cc")

PROCESS = ["src/process/" + f for f in ("prargv.c", "prenv.c", "prbind.c", "prstat.c", "prtab.c")]


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class PureParts(unittest.TestCase):
    def test_process_pure_parts(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test_process.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", "-I", str(ROOT / "src" / "process"),
                   "-I", str(ROOT / "src" / "cmds"), "-o", str(exe),
                   str(ROOT / "tests" / "host" / "c-process" / "test_process.c"),
                   str(ROOT / "src" / "cmds" / "oseenvw.c")] + [str(ROOT / f) for f in PROCESS]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertGreaterEqual(int(m.group(1)), 450)
            self.assertEqual(r.returncode, 0, r.stdout)


class ExternalNames(unittest.TestCase):
    def test_names_unique_in_8(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("test_omvscmd", ROOT / "tests" / "host" / "test_omvscmd.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        seen = {}
        for n, f in mod._names(list(dict.fromkeys(mod.SHELL + mod.FS + PROCESS))):
            k = n[:8].upper().replace("_", "@")
            self.assertNotIn(k, seen, f"{n} ({f}) and {seen.get(k)} share the external name {k}")
            seen[k] = (n, f)
        for n in ("PR@ARGV@", "PR@ENV@B", "PR@BCHEC", "PR@STATU", "PRT@ALLO"):
            self.assertIn(n, seen)


class SourceRules(unittest.TestCase):
    def test_pure_parts_have_no_mvs_dependency(self):
        for f in PROCESS:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"#include\s*<(mvs|ibm)/", f)
            self.assertNotIn("__asm__", text, f)

    def test_binding_refuses_every_code_but_4(self):
        text = (ROOT / "src" / "process" / "prbind.c").read_text(encoding="utf-8")
        self.assertIn("if (idrc != 4)", text)

    def test_walk_fails_closed(self):
        # R203-12: a queue not ended within PR_WALK_MAX refuses; the major is
        # compared with the shell's actual major CDE found by pr_bshell
        text = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        self.assertRegex(text, r"if \(\+\+n > PR_WALK_MAX\)\s*return 0;")
        self.assertIn("o->walk_done = done;", text)
        self.assertIn("pr_bshell(c->CDNAME", text)
        self.assertNotIn("major_is_shell", text)

    def test_end_all_trusts_only_detach_rc_0(self):
        # R203-13: nothing is synthesized or reaped unless DETACH returned 0.
        # OSE-209: the DETACH is end_one(), shared by ose_end_all and ose_endset
        text = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        one = text[text.index("static int end_one(int i)\n{"):]
        one = one[:one.index("\n}\n")]
        i_rc, i_tcb = one.index("if (rc != 0)\n        return 0;"), one.index("m->task->tcb = 0;")
        self.assertLess(i_rc, i_tcb)
        body = text[text.index("int ose_end_all(void)"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("return failed ? -1 : n;", body)
        self.assertIn("if (end_one(i))", body)
        self.assertLess(body.index("spt_force(&g_pipes"), body.index("end_one(i)"))

    def test_detach_hook_abends_at_the_seam(self):
        # R203-17: hook 5 ABENDs after forced is set and before the DETACH;
        # it invents no DETACH return code
        text = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        body = text[text.index("static int end_one(int i)\n{"):]
        body = body[:body.index("\n}\n")]
        i_forced, i_hook = body.index("m->forced = 1;"), body.index("if (g_hook == 5)")
        i_abend, i_detach = body.index('"ABEND\\t3907"'), body.index('"DETACH (%1)')
        self.assertLess(i_forced, i_hook)
        self.assertLess(i_hook, i_abend)
        self.assertLess(i_abend, i_detach)
        self.assertNotRegex(body, r"detach_rc = [1-9]")
        self.assertEqual(text.count('"DETACH (%1)'), 1, "one DETACH site")

    def test_job_waits_only_for_its_own_pids(self):
        # OSE-209 §4-§5: the job path never reaps with ose_waitpid (it would
        # take a background child); ose_endset only after a refused spawn
        # and T_END, with JSCBAUTH checked after it; a failed DETACH is fatal
        text = (ROOT / "src" / "omvs" / "omvs.c").read_text(encoding="utf-8")
        job = text[text.index("static void run_job(char **stage, int n)\n{"):]
        job = job[:job.index("\n}\n")]
        self.assertNotIn("ose_waitpid(", job)
        self.assertNotIn("ose_end_all(", job)
        self.assertEqual(job.count("ose_endset("), 1)
        # OSE-210 (design 2026-12-12 §6, §15 J-4): F1's confirmed end in the
        # full-screen wait is the one other site, over the job's live pids only
        self.assertEqual(text.count("ose_endset("), 2, "run_job and F1's confirmed end")
        fsw = text[text.index("static int fs_wait(const int *pids, int n, int pid, int *st, PR_EXIT *e)\n{"):]
        fsw = fsw[:fsw.index("\n}\n")]
        self.assertEqual(fsw.count("ose_endset("), 1)
        self.assertNotIn("ose_end_all(", fsw)
        self.assertIn("if (k == FK_ENDJOB && pids) {", fsw)
        self.assertLess(fsw.index("if (k == FK_ENDJOB && pids) {"), fsw.index("ose_endset(pids, n)"))
        f_after = fsw[fsw.index("ose_endset(pids, n)"):]
        self.assertLess(f_after.index('proc_fatal("omvs: a process could not be ended (DETACH failed).");'),
                        f_after.index("if (auth_jscb())"))
        i_ref, i_tend = job.index("if (refused >= 0 && live > 0) {"), job.index("g_job.ticks < T_END_TICKS")
        i_end = job.index("ended = ose_endset(left, n);")
        self.assertLess(i_ref, i_tend)
        self.assertLess(i_tend, i_end)
        after = job[i_end:]
        self.assertLess(after.index('proc_fatal("omvs: a process could not be ended (DETACH failed).");'),
                        after.index("if (auth_jscb())"))
        self.assertIn("#define T_END_TICKS 50", text)
        self.assertLess(job.index("sh_jobchk("), job.index("ose_spawn("))
        self.assertLess(job.index("if (auth_end())"), job.index("ose_spawn("))
        # right to left: the loop counts down from the last stage
        self.assertIn("for (k = n - 1; k >= 0; k--) {", job)

    def test_endset_order(self):
        # OSE-209, review r3 conditions for the approved OSE-204 extension:
        # validate the set, then spt_fset (refuses before any change), then
        # FORCED before the first DETACH, then reap only listed slots
        text = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        body = text[text.index("int ose_endset(const int *pids, int n)\n{"):]
        body = body[:body.index("\n}\n")]
        order = ["prt_find(&g_tab, pids[j])", "errno = ECHILD;", "spt_fset(&g_pipes, sl, ns, 0, osp_mvsops())",
                 "errno = EBUSY;", "end_one(sl[k])", "reap(sl[k]);"]
        pos = [body.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))
        self.assertNotIn("spt_force(", body)
        self.assertNotIn("reap(i)", body, "never reaps an unlisted slot")
        self.assertIn("return failed ? -1 : ended;", body)
        ws = text[text.index("int ose_wset(const int *pids, int n"):]
        ws = ws[:ws.index("\n}\n")]
        self.assertIn("i = prt_xset(&g_tab, pids, n);", ws)
        self.assertIn("in_job(pids, n, g_tab.slot[i].pid)", ws)
        self.assertNotIn("prt_exited(", ws)

    def test_forced_reaps_check_jscbauth_before_fs_close(self):
        # R203-13/14: every forced reap goes through end_children(), which
        # checks JSCBAUTH; main ends fatally before fs_close() on any failure
        text = (ROOT / "src" / "omvs" / "omvs.c").read_text(encoding="utf-8")
        calls = re.findall(r"\bose_end_all\(\)", text)
        self.assertEqual(len(calls), 2, "ose_end_all only in end_children() and fatal_end()")
        main = text[text.index("int main("):]
        self.assertLess(main.index("end_children();"), main.index("fs_close()"))
        self.assertLess(main.index("if (g_proc_fatal)"), main.index("fs_close()"))
        ec = text[text.index("static int end_children(void)\n{"):]
        ec = ec[:ec.index("\n}\n")]
        self.assertIn("if (auth_jscb())", ec)
