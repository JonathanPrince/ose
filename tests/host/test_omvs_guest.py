"""OSE-101 host tests for the OMVS guest harness (no guest, no Docker)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("omvscheck", ROOT / "tests" / "guest" / "omvs" / "omvscheck.py")
oc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(oc)


class TestParsing(unittest.TestCase):
    def test_probe_last_line_wins(self):
        scr = "OSEJSCB JSCBAUTH=1 TESTAUTH=0\nREADY\nOSEJSCB JSCBAUTH=0 TESTAUTH=4\nREADY\n"
        self.assertEqual(oc.last_probe(scr), (0, 4))
        self.assertIsNone(oc.last_probe("READY\n"))

    def test_states(self):
        scr = ("OMVST AUTH BEGIN rc=0\nOMVST AUTH-HELD JSCBAUTH=1 TESTAUTH=0 HELD=1\n"
               "OMVST AUTH-ENDED JSCBAUTH=0 TESTAUTH=4 HELD=0\n")
        self.assertEqual(oc.states(scr), {"AUTH-HELD": (1, 0, 1), "AUTH-ENDED": (0, 4, 0)})

    def test_exit_and_recovered(self):
        scr = ("omvs: recovered from ABEND S000 U3901\nomvs: authorization cleared (JSCBAUTH checked)\n"
               "omvs: exit 134\n")
        self.assertEqual(oc.exit_codes(scr), [134])
        self.assertEqual(oc.RECOVERED.search(scr).groups(), ("000", "3901"))

    def test_resources_line(self):
        scr = ("OSEJSCB JSCBAUTH=0 TESTAUTH=4\n"
               " OSEJSCB JSCBAUTH=0 TESTAUTH=4 TASKS=3 FREEK=5120 TOTALK=6000\n"
               " OSEJSCB-ADDR JSCB=9D3F2C JSTCB=9D9E70\n")
        self.assertEqual(oc.last_resources(scr), {"bit": 0, "testauth": 4, "tasks": 3, "freek": 5120,
                                                  "totalk": 6000, "jscb": "9D3F2C", "jstcb": "9D9E70"})
        self.assertEqual(oc.last_probe(scr), (0, 4))
        self.assertIsNone(oc.last_resources("OSEJSCB JSCBAUTH=0 TESTAUTH=4\n"))
        for line in scr.splitlines():
            self.assertLess(len(line), 80)

    def test_resources_stable(self):
        def p(t=3, f=100, tk=200):
            return {"bit": 0, "testauth": 4, "tasks": t, "freek": f, "jscb": "A", "jstcb": "B",
                    "totalk": tk}
        ok = oc.resources_stable
        self.assertTrue(ok({"b": p(), "y": p()}, "b"))
        self.assertTrue(ok({"b": p(), "y": p(f=104, tk=204)}, "b"))
        # R101-5: a drop from the baseline fails even if later probes agree
        self.assertFalse(ok({"b": p(), "x": p(f=96), "y": p(f=96)}, "b"))
        self.assertFalse(ok({"b": p(), "y": p(tk=196)}, "b"))            # total drops, largest same
        self.assertFalse(ok({"b": p(), "y": p(t=4)}, "b"))
        self.assertFalse(ok({"b": p(t=-1), "y": p(t=-1)}, "b"))
        self.assertFalse(ok({"b": p(), "y": None}, "b"))
        self.assertFalse(ok({"y": p()}, "b"))

    def test_fatal_end(self):
        clear = ("omvs: SECURITY: JSCBAUTH is still set after the SVC 244 clear.\n"
                 "omvs: not returning to READY normally. LOGOFF now to end this TSO session.\n"
                 "OMVST FATAL JSCBAUTH=1 TESTAUTH=0 HELD=0 JSCB=9D3F2C\n")
        self.assertTrue(oc.fatal_end_ok(clear, auth_set=True))
        self.assertFalse(oc.fatal_end_ok(clear + "omvs: exit 0\n", auth_set=True))
        self.assertFalse(oc.fatal_end_ok(clear, auth_set=False))
        stax = ("omvs: the attention exit was not cancelled (STAX rc=99).\n"
                "omvs: not returning to READY normally. LOGOFF now to end this TSO session.\n"
                "OMVST FATAL JSCBAUTH=0 TESTAUTH=4 HELD=0 JSCB=9D3F2C\n")
        self.assertTrue(oc.fatal_end_ok(stax, auth_set=False, stax_rc=99))
        self.assertFalse(oc.fatal_end_ok(stax, auth_set=False))
        self.assertFalse(oc.fatal_end_ok(stax.replace("FATAL JSCBAUTH=0", "FATAL JSCBAUTH=1"),
                                         auth_set=False, stax_rc=99))

    def test_state_with_jscb_still_parses(self):
        scr = "OMVST JSCB JSCBAUTH=0 TESTAUTH=4 HELD=0 JSCB=9D3F2C\n"
        self.assertEqual(oc.states(scr), {"JSCB": (0, 4, 0)})
        self.assertEqual(oc.STATE_JSCB.findall(scr), ["9D3F2C"])

    def test_nostax_message(self):
        m = oc.NOSTAX.search("omvs: attention exit could not be set (STAX rc=99) - not starting")
        self.assertEqual(m.group(1), "99")

    def test_redact(self):
        self.assertEqual(oc.redact("LOGON U/secret1 x secret2", ["secret1", "", "secret2"]),
                         "LOGON U/<redacted> x <redacted>")


class TestVerdict(unittest.TestCase):
    def test_all_true_passes(self):
        self.assertEqual(oc.verdict({k: True for k in oc.REQUIRED}), (True, [], []))

    def test_missing_and_false_fail(self):
        checks = {k: True for k in oc.REQUIRED}
        del checks["attention_clear"]
        checks["exit_clear"] = False
        ok, missing, failed = oc.verdict(checks)
        self.assertFalse(ok)
        self.assertEqual(missing, ["attention_clear"])
        self.assertEqual(failed, ["exit_clear"])

    def test_truthy_non_bool_is_not_a_pass(self):
        checks = {k: True for k in oc.REQUIRED}
        checks["deploy"] = 1
        self.assertFalse(oc.verdict(checks)[0])

    def test_unrecovered_probe_is_recorded_not_required(self):
        self.assertNotIn("abendx_clear", oc.REQUIRED)
        self.assertIn("next_start_clears", oc.REQUIRED)

    def test_every_card_item_covered(self):
        self.assertEqual({"1", "2", "2a", "3", "R101-1", "R101-2", "R101-6"} <= set(oc.REQUIRED.values()), True)


class TestDeployTemplate(unittest.TestCase):
    def test_template_markers(self):
        tpl = (ROOT / "tests" / "guest" / "omvs" / "deploy.jcl").read_text(encoding="ascii")
        self.assertEqual(tpl.count("\n{XMIT}\n"), 1)
        for key in ("{USER}", "{PASS}", "{HLQ}", "{VOLUME}", "{DLM}"):
            self.assertIn(key, tpl)
        for line in tpl.splitlines():
            self.assertLessEqual(len(line), 72, line)


class TestExternalCommands(unittest.TestCase):
    """OSE-103 parts of the harness."""

    def test_last_status(self):
        scr = ("OMVST STATUS RUNS=1 RC=0 ABEND=000000 LOADCODE=000 REFUSED=0 JLB=9D4F10\n$\n"
               "OMVST STATUS RUNS=5 RC=-1 ABEND=000000 LOADCODE=806 REFUSED=3 JLB=9D4F10\n$\n")
        self.assertEqual(oc.last_status(scr), {"runs": 5, "rc": -1, "abend": "000000", "load_code": "806",
                                               "refused": 3, "jlb": "9D4F10"})
        # the old LINK-era format must not parse
        self.assertIsNone(oc.last_status("OMVST STATUS LINKS=1 RC=0 ABEND=000000 LINKCODE=000 JLB=9D4F10\n"))

    def test_last_jpa(self):
        scr = "OMVST JPA HELLO FOUND=0 CDE=000000\n$\nOMVST JPA HELLO FOUND=2 CDE=9C1230\n"
        self.assertEqual(oc.last_jpa(scr), ("HELLO", 2, "9C1230"))
        self.assertIsNone(oc.last_jpa("nothing"))
        self.assertIn("x_loaded_copy_refused", oc.REQUIRED)
        self.assertIn("x_load_bound_to_entry", oc.REQUIRED)
        self.assertIsNone(oc.last_status("OSEJSCB JSCBAUTH=0\n"))
        self.assertIsNone(oc.last_status(None))

    def test_required_covers_ose103(self):
        items = {v for k, v in oc.REQUIRED.items() if k.startswith("x_")}
        for acc in ("103-1", "103-2", "103-3", "103-4a", "103-4b", "103-6"):
            self.assertTrue(any(acc in i for i in items), acc)

    def test_update_job_deck(self):
        spec = importlib.util.spec_from_file_location("omvs_guest", ROOT / "tests" / "guest" / "omvs" / "omvs_guest.py")
        og = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(og)
        text = og.guestjob.fill(og.UPDATE_JOB, {"USER": "MVSCE02", "PASS": "x", "DSN": "MVSCE01.OSE.LOAD"})
        self.assertIn("DSN=MVSCE01.OSE.LOAD(OMVS),DISP=SHR", text)
        self.assertIn("DSN=MVSCE01.OSE.LOAD(HELLO),DISP=SHR", text)
        self.assertTrue(all(len(l) <= 72 for l in text.splitlines()))
        # none of the refused words is a registered spelling (the resolver's own
        # cases are in tests/host/test_omvsreg.py)
        self.assertTrue(set(og.REFUSED).isdisjoint({"hello", "/bin/hello", "osejscb", "abendt", "br14"}))


if __name__ == "__main__":
    unittest.main()
