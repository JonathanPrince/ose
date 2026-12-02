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
        scr = "omvs: recovered from ABEND S000 U3901 - authorization cleared\nomvs: exit 134\n"
        self.assertEqual(oc.exit_codes(scr), [134])
        self.assertEqual(oc.RECOVERED.search(scr).groups(), ("000", "3901"))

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
        self.assertEqual({"1", "2", "2a", "3"} <= set(oc.REQUIRED.values()), True)


class TestDeployTemplate(unittest.TestCase):
    def test_template_markers(self):
        tpl = (ROOT / "tests" / "guest" / "omvs" / "deploy.jcl").read_text(encoding="ascii")
        self.assertEqual(tpl.count("\n{XMIT}\n"), 1)
        for key in ("{USER}", "{PASS}", "{HLQ}", "{VOLUME}", "{DLM}"):
            self.assertIn(key, tpl)
        for line in tpl.splitlines():
            self.assertLessEqual(len(line), 72, line)


if __name__ == "__main__":
    unittest.main()
