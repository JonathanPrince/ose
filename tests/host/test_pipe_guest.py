"""OSE-209 host tests for the guest driver tests/guest/pipe/pipe_guest.py.

The driver judges the shell by its message texts and by the `_job` line; a
change of wording in src/omvs/omvs.c must not make a guest check pass or
fail by accident. These tests run without a guest: they load the driver's
module and compare its oracles with the shell's source and with sample
screens.
"""
import importlib.util
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _driver():
    spec = importlib.util.spec_from_file_location("pipe_guest", ROOT / "tests" / "guest" / "pipe" / "pipe_guest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _strings(path):
    """The C string literals of a source file, adjacent ones joined."""
    text = re.sub(r"/\*.*?\*/", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)
    text = re.sub(r'"\s*\n\s*"', "", text)
    return [m.encode().decode("unicode_escape") for m in re.findall(r'"((?:[^"\\]|\\.)*)"', text)]


class Oracles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pg = _driver()
        cls.omvs = _strings("src/omvs/omvs.c")
        cls.spawn = _strings("src/process/prspawn.c")

    def matches_a_format(self, pattern, strings):
        """pattern (a regex over a printed line) matches some format string
        with %... replaced by a sample word."""
        for s in strings:
            line = re.sub(r"%\.?\d*s", "pipew", s)
            line = re.sub(r"%d", "5", line)
            if re.search(pattern, line):
                return True
        return False

    def test_refusal_messages_are_the_shells(self):
        for line, msg, want in self.pg.FP_CASES:
            if "cannot run twice" in msg or "command not found" in msg or "built-in cannot" in msg:
                generic = re.sub(r"^\w+: ", "", msg)          # the command word is a %s
                self.assertTrue(self.matches_a_format(generic, self.omvs), msg)
            else:
                self.assertTrue(self.matches_a_format(msg, self.omvs), msg)
            self.assertIn(want, (2, 126, 127))

    def test_spawn_reasons(self):
        for why in ("process table full, or module already running", "more than 49 words or 100 characters",
                    "a module of that name is already loaded"):
            self.assertIn(why, self.spawn)
        self.assertTrue(self.matches_a_format(r"pipew: not started: ", self.omvs))
        self.assertTrue(self.matches_a_format(r"ending the started commands of this pipeline \(pids", self.omvs))
        for m in ("omvs: %.200s: ended by ABEND U%04d", "omvs: %.200s: exit status %d"):
            self.assertIn(m, self.omvs)

    def test_job_line_format(self):
        fmt = [s for s in self.omvs if s.startswith("OMVST JOB ")]
        self.assertEqual(len(fmt), 1)
        line = fmt[0].replace("%d", "3", 1).replace("%d", "-1", 1).replace("%d", "0").replace("%u", "123")
        line += " 0 7 9"
        m = self.pg.JOB.search(line)
        self.assertIsNotNone(m, line)
        self.assertEqual(m.group(8).split(), ["0", "7", "9"])

    def test_tend_matches_the_shell(self):
        text = (ROOT / "src" / "omvs" / "omvs.c").read_text(encoding="utf-8")
        self.assertIn(f"#define T_END_TICKS {self.pg.T_END_TICKS}", text)

    def test_long_word_is_over_the_parm_limit(self):
        h = (ROOT / "src" / "process" / "process.h").read_text(encoding="utf-8")
        limit = int(re.search(r"#define PR_PARM_MAX\s+(\d+)", h).group(1))
        self.assertGreater(len(self.pg.LONG), limit)
        line = f"pipew w n=4096 seed=23 | pipec1 c id=1 {self.pg.LONG} | pipec3 c id=3"
        self.assertLessEqual(len(line), 255)

    def test_job_waits_for_the_prompt_after_the_end(self):
        calls = []

        def run(s, line, label, until, timeout=120):
            calls.append(until)
            return ""
        saved = self.pg.ig.run
        self.pg.ig.run = run
        try:
            self.pg.job(None, "a | b", "x", r"END")
        finally:
            self.pg.ig.run = saved
        rx = re.compile(calls[0], re.M)
        self.assertIsNone(rx.search("$\nEND\nmore"), "no prompt after the end line yet")
        self.assertIsNotNone(rx.search("$\nEND\nomvs: x: exit status 1\n $ "))

    def test_parsers(self):
        text = ("PIPEW SHA=" + "a" * 64 + "\n PIPEC2 SHA=" + "b" * 64 + "\n omvs: pipew: exit status 2\n"
                " PIPEC1 C EOF BYTES=65536\n")
        self.assertEqual(self.pg.shas(text), {"PIPEW": "a" * 64, "PIPEC2": "b" * 64})
        self.assertEqual(self.pg.messages(text), ["omvs: pipew: exit status 2"])
        self.assertEqual(self.pg.num(text, r"PIPEC1 C EOF BYTES=(\d+)"), 65536)

    def storage_ok(self, label, before, after, allow=(0, 0)):
        """after_case with stub probes returning (FREEK, TOTALK) = after."""
        pg = self.pg
        saved = (pg.ig.pstatus, pg.ig.freek, dict(pg.DATA))
        pg.ig.pstatus = lambda s, lab: {"children": 0, "pipes": 0, "bytes": 0}
        pg.ig.freek = lambda s, lab: after
        try:
            pg.after_case(None, label, before, allow)
            return pg.DATA["storage_ok"][label]
        finally:
            pg.ig.pstatus, pg.ig.freek = saved[0], saved[1]
            pg.DATA.clear()
            pg.DATA.update(saved[2])

    def test_storage_gates_total_and_largest_block_separately(self):
        # R209-4: the F-E figures of runs ...-38034, ...-38248, review r4's
        # ...-43240 and ...-46648: TOTALK 264 and FREEK 480 lost from 7288/7288;
        # OSE-210 (human decision 2026-12-14): FREEK 488 in runs ...-14208,
        # ...-15195 and ...-15652 with the full-screen shell, bound 488
        before, fe = (7288, 7288), (6808, 7024)
        forced = self.pg.FORCED_RESIDUE
        self.assertEqual(forced, (280, 488))
        self.assertTrue(self.storage_ok("fe", before, fe, forced))
        self.assertTrue(self.storage_ok("fe", before, (6800, 7024), forced))
        # the pre-r4 oracle passed this with 436 on TOTALK; FREEK must count
        self.assertFalse(self.storage_ok("fe", before, fe, (280, 436)))
        self.assertFalse(self.storage_ok("fe", before, (6799, 7024), forced))
        self.assertFalse(self.storage_ok("fe", before, (6808, 7007), forced))
        # a normal case: any loss of either figure fails
        self.assertTrue(self.storage_ok("f2", before, before))
        self.assertFalse(self.storage_ok("f2", before, (7280, 7288)))
        self.assertFalse(self.storage_ok("f2", before, (7288, 7280)))

    def test_caught_abend_allows_no_residue(self):
        # R209-5: a caught ABEND (try() returns) lost 0/0 in every run
        # (budget §2), so the forced-end allowance must not apply to F-A
        before = (7288, 7288)
        caught = self.pg.CAUGHT_RESIDUE
        self.assertEqual(caught, (0, 0))
        self.assertTrue(self.storage_ok("fa1", before, before, caught))
        self.assertFalse(self.storage_ok("fa1", before, (6808, 7024), caught))   # the F-E residue
        self.assertFalse(self.storage_ok("fa1", before, (6808, 7288), caught))   # fragmentation only
        self.assertFalse(self.storage_ok("fa1", before, (7288, 7287), caught))

    def test_residue_bounds_are_the_budgets(self):
        budget = (ROOT / "docs" / "research" / "2026-12-11-m2-comparison-and-storage-budget.md").read_text(
            encoding="utf-8")
        self.assertIn("largest block: **480 KiB** for one forced end", budget)
        self.assertIn("up to 280 KiB in EXP-004", budget)
        self.assertIn("Residue after a **caught** ABEND", budget)
        self.assertIn("| **0 KiB** largest block and total", budget)
        src = (ROOT / "tests" / "guest" / "pipe" / "pipe_guest.py").read_text(encoding="utf-8")
        self.assertRegex(src, r'after_case\(s, "fe", base, FORCED_RESIDUE\)')
        for case in ("fa1", "fa2", "fa3"):
            self.assertRegex(src, rf'after_case\(s, "{case}", base, CAUGHT_RESIDUE\)', case)
        # no other case gets an allowance
        self.assertEqual(len(re.findall(r"after_case\(s, \"\w+\", base, ", src)), 4)

    def test_every_required_check_is_set_somewhere(self):
        src = (ROOT / "tests" / "guest" / "pipe" / "pipe_guest.py").read_text(encoding="utf-8")
        for k in list(self.pg.REQUIRED) + list(self.pg.MEASURED):
            self.assertRegex(src, rf'CHECKS\["{k}"\]', k)


if __name__ == "__main__":
    unittest.main()
