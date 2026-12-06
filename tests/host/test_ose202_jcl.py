"""OSE-202 host tests: the JCL templates and generated job decks of EXP-002
and EXP-004 are valid job cards (run 20261205T163237Z-1028: a programmer
name of 21 characters made the cleanup job a JCL error, IEF452I), fill
completely and fit 80-byte cards (scripts/lib/guestjob.py jcl_cards)."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import guestjob  # noqa: E402

TEMPLATES = ["exp2/setup.jcl", "exp2/cleanup.jcl", "exp2/deploy.jcl", "exp4/deploy.jcl",
             "exp4/step5-setup.jcl", "exp4/step5-cleanup.jcl"]
VALUES = {"USER": "MVSCE01", "PASS": "XXXXXXXX", "HLQ": "MVSCE01", "VOLUME": "PUB000", "DLM": "@@",
          "XMIT": "X"}
JOBCARD = re.compile(r"^//(\S{1,8})\s+JOB\s+\(OSE\),'([^']*)'")


def check_card(test, text, where):
    first = text.split("\n", 1)[0]
    m = JOBCARD.match(first)
    test.assertIsNotNone(m, f"{where}: no job card: {first!r}")
    test.assertLessEqual(len(m.group(2)), 20, f"{where}: programmer name {m.group(2)!r} over 20 characters")
    guestjob.jcl_cards(text)          # raises on a statement over 71 or a card over 80 characters


class TestTemplates(unittest.TestCase):
    def test_templates(self):
        for rel in TEMPLATES:
            text = guestjob.fill((ROOT / "tests" / "experiments" / rel).read_text(encoding="ascii"), VALUES)
            check_card(self, text, rel)

    def test_generated_decks(self):
        spec = importlib.util.spec_from_file_location("exp4_jobs", ROOT / "tests" / "experiments" / "exp4" / "jobs.py")
        jobs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(jobs)
        self.assertEqual(sorted(jobs.MODES), list(range(1, 11)))
        for mode in jobs.MODES:
            check_card(self, jobs.end_jcl(f"OSE4XE{mode}", "MVSCE02", "XXXXXXXX", "MVSCE01.OSE.EXP4.LOAD",
                                          mode, f"MVSCE02.OSE.EXP4.M{mode}"), f"end {mode}")

if __name__ == "__main__":
    unittest.main()
