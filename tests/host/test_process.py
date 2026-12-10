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
        # R203-13: nothing is synthesized or reaped unless DETACH returned 0
        text = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        body = text[text.index("int ose_end_all(void)"):]
        body = body[:body.index("\n}\n")]
        i_rc, i_tcb = body.index("if (rc != 0) {"), body.index("m->task->tcb = 0;")
        self.assertLess(i_rc, i_tcb)
        self.assertIn("return failed ? -1 : n;", body)

    def test_detach_hook_abends_at_the_seam(self):
        # R203-17: hook 5 ABENDs after forced is set and before the DETACH;
        # it invents no DETACH return code
        text = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        body = text[text.index("int ose_end_all(void)"):]
        body = body[:body.index("\n}\n")]
        i_forced, i_hook = body.index("m->forced = 1;"), body.index("if (g_hook == 5)")
        i_abend, i_detach = body.index('"ABEND\\t3907"'), body.index('"DETACH (%1)')
        self.assertLess(i_forced, i_hook)
        self.assertLess(i_hook, i_abend)
        self.assertLess(i_abend, i_detach)
        self.assertNotRegex(body, r"detach_rc = [1-9]")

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
