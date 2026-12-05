"""OSE-202 host tests: the EXP-004 analysis (tests/experiments/exp4/analyze.py).
No guest; the lines are shaped like EXP4D's, EXP4C's and OSEX4H's."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("exp4_analyze", ROOT / "tests" / "experiments" / "exp4" / "analyze.py")
an = importlib.util.module_from_spec(spec)
sys.modules["exp4_analyze"] = an
spec.loader.exec_module(an)

CMP = {1: "00000000", 2: "80000001", 3: "800C4000", 4: "8033E000"}


def end_lines(mode, after_lock=0, after_tcbs=5, missing_k=0, dcb_open=0, sp0_rc=0, cmp=None, ended=1):
    p = "FFFF 10.00.00 JOB   12  +EXP4 "
    out = [p + "PROBE at=before sp0k=7800 sp1k=7800 totk=7820 tcbs=5 lock=0",
           p + "ATTACH rc=0 tcb=9F1234",
           p + "CHILD tcb=9F1234 mode=%d sp0=0A0000 sp1=0B0000" % mode,
           p + "HELD lockrc=0 fp=0C0000 dcb=0C0100 written=3 gtask=0C0200 tcbs=7",
           p + "READY posted=1",
           p + "PROBE at=held sp0k=7600 sp1k=7600 totk=7650 tcbs=7 lock=4"]
    if mode != 4:
        out.append(p + "WAITED ended=%d ecb=%08X" % (ended, 0x40000000 | (int(cmp or CMP[mode], 16) & 0xFFFFFF)))
    out += [p + "TCBCMP try=00000000 cmp=%s" % (cmp or CMP[mode]),
            p + "DETACH rc=0 ecb=40000000",
            p + "PROBE at=after sp0k=7700 sp1k=7700 totk=7750 tcbs=%d lock=%d" % (after_tcbs, after_lock),
            p + "DCB try=00000000 addr=0C0100 oflgs=%02X open=%d" % (0x10 if dcb_open else 0, dcb_open),
            p + "SP0FREE addr=0A0000 rc=%d" % sp0_rc,
            p + "PROBE at=freed sp0k=7800 sp1k=7800 totk=%d tcbs=%d lock=0" % (7820 - missing_k, after_tcbs),
            p + "DATASET open=1 lines=3",
            p + "END mode=%d" % mode]
    return out


class TestExp4(unittest.TestCase):
    def test_completion(self):
        self.assertEqual(an.completion("800C4000"), (0x0C4, 0))
        self.assertEqual(an.completion("80000001"), (0, 1))
        self.assertIsNone(an.completion("xyz"))

    def test_all_pass_with_sp0_finding(self):
        r = an.exp4({m: end_lines(m) for m in (1, 2, 3, 4)})
        self.assertTrue(r["pass"], {m: e["problems"] for m, e in r["ends"].items()})
        self.assertEqual(r["finding_sp0_stays_with_driver"], [1, 2, 3, 4])
        e = r["ends"][3]
        self.assertEqual(e["completion"], {"system": "0C4", "user": 0})
        self.assertTrue(e["enq_held_while_held"])
        self.assertEqual(e["tcbs"], {"before": 5, "held": 7, "after": 5})

    def test_each_resource_held_fails(self):
        self.assertFalse(an.one_end(1, end_lines(1, after_lock=4))["enq_released"])
        self.assertFalse(an.one_end(1, end_lines(1, after_tcbs=6))["grandchild_released"])
        self.assertFalse(an.one_end(1, end_lines(1, dcb_open=1))["dcb_released"])
        e = an.one_end(1, end_lines(1, missing_k=64))
        self.assertFalse(e["sp1_released"])
        self.assertEqual(e["outcome"], "fail")
        self.assertTrue(an.one_end(1, end_lines(1, missing_k=60))["sp1_released"])

    def test_wrong_code_and_missing_lines(self):
        self.assertFalse(an.one_end(2, end_lines(2, cmp="00000000"))["right_code"])
        self.assertEqual(an.one_end(1, end_lines(1)[:-1])["outcome"], "fail")
        r = an.exp4({1: end_lines(1)}, {1: ["IEF450I OSE4XE1 RUN - ABEND S0C4"]})
        self.assertEqual(r["ends"][1]["outcome"], "fail")
        self.assertFalse(r["pass"])          # fewer than four ends is not a pass

    def test_dcb_unreadable_counts_released(self):
        lines = [l.replace("DCB try=00000000", "DCB try=000C4000") for l in end_lines(1)]
        self.assertTrue(an.one_end(1, lines)["dcb_released"])

    def test_step5(self):
        pr = lambda f: {"csafree": f}  # noqa: E731
        helper = ["STC  44  +EXP4 HELPER ACT=HOLD CSA=000ABC00 RC=00000000",
                  "STC  45  +EXP4 HELPER ACT=FREE CSA=000ABC00 RC=00000000"]
        r = an.step5({"S5BASE": pr(100000), "S5HELD": pr(95000), "S5CANCEL": pr(96000), "S5FREED": pr(100096)},
                     helper)
        self.assertTrue(r["block_still_allocated_after_cancel"])
        self.assertTrue(r["outcome"].startswith("finding"))
        self.assertEqual(r["csa_returned_by_free"], 4096)
        self.assertEqual(r["hold"]["CSA"], "000ABC00")
        r = an.step5({}, [helper[0], "STC  45  +EXP4 HELPER ACT=NOTM CSA=000ABC00 RC=00000008"])
        self.assertTrue(r["outcome"].startswith("inconclusive"))
        self.assertTrue(an.step5({}, [])["outcome"].startswith("not run"))


if __name__ == "__main__":
    unittest.main()
