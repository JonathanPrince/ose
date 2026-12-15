"""OSE-103 host tests: the OMVS path-to-module registry (src/omvs/omvsreg.c),
compiled with the host C compiler twice, as OMVS and as the OMVST test build,
and driven by tests/host/c-omvs/test_omvsreg.c. omvsreg.c has no MVS
dependency; omvs.h only declares the MVS parts."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = os.environ.get("OSE_HOST_CC") or shutil.which("gcc") or shutil.which("cc")


@unittest.skipUnless(CC, "no host C compiler (gcc); set OSE_HOST_CC")
class Registry(unittest.TestCase):
    def build_and_run(self, defines):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test_omvsreg.exe"
            cmd = [CC, "-std=gnu99", "-Wall", "-Werror", *defines, "-I", str(ROOT / "src" / "omvs"),
                   "-o", str(exe), str(ROOT / "tests" / "host" / "c-omvs" / "test_omvsreg.c"),
                   str(ROOT / "src" / "omvs" / "omvsreg.c")]
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, f"compile failed:\n{b.stdout}\n{b.stderr}")
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            m = re.search(r"SUMMARY (\d+) (\d+)", r.stdout)
            self.assertIsNotNone(m, r.stdout)
            self.assertEqual(int(m.group(2)), 0, r.stdout)
            self.assertEqual(r.returncode, 0, r.stdout)
            return int(m.group(1))

    def test_omvs_registry(self):
        self.assertGreaterEqual(self.build_and_run([]), 50)

    def test_omvst_registry(self):
        self.assertGreater(self.build_and_run(["-DOMVS_TEST_HOOKS"]), 50)


class Source(unittest.TestCase):
    def test_registry_is_const_and_only_hello_and_oseutil_in_omvs(self):
        src = (ROOT / "src" / "omvs" / "omvsreg.c").read_text(encoding="utf-8")
        self.assertIn("static const REGENT registry[]", src)
        table = src[src.index("registry[] = {"):src.index("{0, 0}")]
        prod = table.split("#ifdef OMVS_TEST_HOOKS")[0]
        self.assertEqual(re.findall(r'\{"(/[^"]+)", "([A-Z0-9@#$]+)"\}', prod), [("/bin/hello", "HELLO"),
                         ("/bin/cat", "CAT"), ("/bin/wc", "WC"), ("/bin/head", "HEAD")])   # OSE-211

    def test_link_only_with_a_dcb(self):
        """The shell refuses external commands when it has no library DCB, so LINK
        is never issued without one (a DCB of 0 would search the link list).
        OSE-209 (P1 (a)): typed commands go through ose_spawn, which refuses
        without a DCB before ext_prepare; the shell no longer calls ext_run,
        and clears authorization before the first spawn of a job."""
        src = (ROOT / "src" / "omvs" / "omvs.c").read_text(encoding="utf-8")
        self.assertNotIn("ext_run(", re.sub(r"/\*.*?\*/", "", src, flags=re.S))
        job = src[src.index("static void run_job(char **stage, int n)\n{"):src.index("static void run_line(const char *line)\n{")]
        self.assertLess(job.index("auth_end()"), job.index("ose_spawn("))
        sp = (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8")
        spawn = sp[sp.index("int ose_spawn("):sp.index("int ose_pipnew(")]
        self.assertLess(spawn.index("if (!dcb)"), spawn.index("ext_prepare("))

    def test_run_order_in_omvsexec(self):
        """Review R103-1: the module is called only after: no copy of that name in the
        job pack area, BLDL finds it in the OSE library, LOAD with that DCB, and the
        new CDE is a job-pack-area CDE (CDJPA, not minor, not NIP) at LOAD's entry point.
        And the shell never LINKs (a DCB alone did not confine LINK in run 2)."""
        src = (ROOT / "src" / "omvs" / "omvsexec.c").read_text(encoding="utf-8")
        # OSE-203 split steps 1-4 (ext_prepare) and 6 (ext_unload) out of ext_run
        body = src[src.index("int ext_prepare("):]
        order = ["if (ext_jpa_find(member, 0))", "ext_bldl(member, dcb, &de) != 1",
                 "epa = ext_load_de(&de, dcb,", "c->CDATTR & CDJPA", "CDMIN | CDNIP",
                 "A24(c->CDENTPT) != A24(epa)", "*epa_out = epa;",
                 "void ext_unload(", "res->delete_rc = __delete(member)",
                 "int ext_run(", "ext_prepare(member, dcb, res, &epa) != EXT_RAN", "try(do_call",
                 "ext_unload(member, res)"]
        pos = [body.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))
        self.assertEqual(body.count("*epa_out = epa;"), 1)
        code = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
        self.assertNotIn("__linkx", code)
        self.assertNotIn("SVC\t6", code)
        # Round r2: the command path loads by the BLDL entry, never by name.
        self.assertNotIn("ext_load(", body)
        self.assertNotIn("__loadx", body)
        self.assertEqual(body.count("ext_load_de("), 1)
        # the entry swap exists only in the test build
        hooks = code.split("#ifdef OMVS_TEST_HOOKS")
        self.assertEqual(sum("swap_entry(member" in h.split("#endif")[0] for h in hooks[1:]), 1)
        # OSE-203: spawn uses the same steps 1-4, after its binding gate and
        # before the ATTACH; it never loads by name either
        sp = re.sub(r"/\*.*?\*/", "", (ROOT / "src" / "process" / "prspawn.c").read_text(encoding="utf-8"),
                    flags=re.S)
        body = sp[sp.index("int ose_spawn("):sp.index("static void poll_ended")]
        order = ["auth_jscb()", "why = pr_bcheck(&g_bind, &ops);", "if (why != PR_BIND_OK)", "room()",
                 "prt_alloc(", "ext_prepare(member, dcb, &m->ext, &epa) != EXT_RAN",
                 "cthread_create_ex(pr_thread, m, 0, 0)"]
        pos = [body.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))
        for bad in ("ext_load(", "__loadx", "__linkx", "SVC	6"):
            self.assertNotIn(bad, sp)
        self.assertNotIn("swap_entry(member", "".join(h.split("#endif", 1)[-1] for h in hooks[1:]) + hooks[0])

    def test_load_de_encoding(self):
        """LOAD DE= as the pinned MVS 3.8j macro encodes it (maclib370 LOAD.macro):
        R0 = minus the entry address (LNR), R1 = DCB with X'80000000' (ERRET), SVC 8."""
        src = (ROOT / "src" / "omvs" / "omvsexec.c").read_text(encoding="utf-8")
        fn = src[src.index("static void *ext_load_de("):src.index("void *ext_load(const char")]
        self.assertIn("0U - A24(de)", fn)
        self.assertIn("A24(dcb) | 0x80000000U", fn)
        self.assertIn('"SVC\\t8', fn)
        self.assertIn("b.ll = sizeof(DE76)", src)
        macro = ROOT / "artifacts" / "cache" / "maclib370" / "maclib" / "LOAD.macro"
        if macro.exists():
            m = macro.read_text(encoding="latin-1")
            self.assertIn("&DE=", m)
            self.assertIn("LNR   0,0", m)
            self.assertIn("X'80000000'", m)


if __name__ == "__main__":
    unittest.main()
