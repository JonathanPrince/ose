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

# the calibrated codes (human decision 2026-12-06): end 1 S A03, end 4 S 13E
CMP = {1: "80A03000", 2: "80000001", 3: "800C4000", 4: "8013E000", 5: "00000000"}
RCS = {"RUN": "0000", "CHECK": "0000"}
CASES = tuple(range(1, 11))


def end_lines(case, after_lock=0, after_tcbs=5, missing_k=0, dcb_open=0, sp0_rc=0, cmp=None, ended=1, lines=3,
              seen_k=64):
    """case 1-10; a control (6-10) has no subpool 1 block: seen_k less of
    the total is missing at "held"."""
    mode, control = an.base_of(case)
    p = "FFFF 10.00.00 JOB   12  +EXP4 "
    out = [p + "PROBE at=before sp0k=7800 sp1k=7800 totk=7820 tcbs=5 lock=0",
           p + "ATTACH rc=0 tcb=9F1234",
           p + "CHILD tcb=9F1234 mode=%d nosp1=%d sp0=0A0000 sp1=%s" % (mode, control,
                                                                        "000000" if control else "0B0000"),
           p + "GRAND tcb=9F2000 otc=9F1234 tcbs=7",
           p + "HELD lockrc=0 fp=0C0000 dcb=0C0100 written=3 gtask=0C0200 gtcb=9F2000 tcbs=7 ok=1",
           p + "READY posted=1",
           p + "PROBE at=held sp0k=7600 sp1k=7600 totk=%d tcbs=7 lock=4" % (7650 + (seen_k if control else 0))]
    code = int(cmp or CMP[mode], 16) & 0xFFFFFF
    if mode != 4:
        out += [p + "ENDING mode=%d" % mode]
        if mode == 5:
            out.append(p + "JOINED rc=0 tcbs=6")
        out.append(p + "WAITED ended=%d ecb=%08X" % (ended, (0x40000000 | code) if ended else 0))
        out.append(p + "TCBCMP try=00000000 cmp=%s" % (cmp or CMP[mode]))
        out.append(p + "DETACH rc=0 ecb=%08X" % (0x40000000 | code))
    else:
        out.append(p + "TCBCMP try=00000000 cmp=00000000")
        out.append(p + "DETACH rc=0 ecb=%08X" % (0x40000000 | code))
    out += [p + "PROBE at=after sp0k=7700 sp1k=7700 totk=7750 tcbs=%d lock=%d" % (after_tcbs, after_lock),
            p + "DCB try=00000000 addr=0C0100 oflgs=%02X open=%d" % (0x10 if dcb_open else 0, dcb_open),
            p + "SP0FREE addr=0A0000 rc=%d" % sp0_rc,
            p + "PROBE at=freed sp0k=7800 sp1k=7800 totk=%d tcbs=%d lock=0" % (7820 - missing_k, after_tcbs),
            p + "DATASET open=1 lines=%d" % lines,
            p + "END mode=%d nosp1=%d" % (mode, control)]
    return out


def all_ends(over=None, **kw):
    """the ten cases; over: {case: keyword arguments of that case}"""
    return an.exp4({m: end_lines(m, **dict(kw, **(over or {}).get(m, {}))) for m in CASES}, None,
                   {m: RCS for m in CASES})


class TestExp4(unittest.TestCase):
    def test_completion(self):
        self.assertEqual(an.completion("800C4000"), (0x0C4, 0))
        self.assertEqual(an.completion("80000001"), (0, 1))
        self.assertIsNone(an.completion("xyz"))

    def test_all_pass_with_sp0_finding(self):
        r = all_ends()
        self.assertTrue(r["pass"], {m: e.get("missing") or e["problems"] for m, e in r["ends"].items()})
        self.assertEqual(r["finding_sp0_stays_with_driver"], list(CASES))
        e = r["ends"][3]
        self.assertEqual(e["completion"], {"system": "0C4", "user": 0})
        self.assertEqual(e["tcbs"], {"before": 5, "held": 7, "after": 5})
        self.assertEqual(r["ends"][1]["completion"], {"system": "A03", "user": 0})
        self.assertEqual(r["ends"][4]["completion"], {"system": "13E", "user": 0})
        self.assertEqual(r["ends"][5]["completion"], {"system": "000", "user": 0})
        for n in an.BASE:
            self.assertEqual((r["ends"][n]["sp1_released"], r["ends"][n]["sp1_seen_k"],
                              r["ends"][n]["sp1_left_k"]), (True, 64, 0))
            self.assertIsNone(r["ends"][n + an.CONTROL]["sp1_released"])

    def test_calibrated_codes(self):
        """Run 20261206T180534Z-990 saw S A03 (end 1) and S 13E (end 4); the
        old expectations 000 and 33E now fail."""
        self.assertTrue(an.one_end(1, end_lines(1), RCS)["right_code"])
        self.assertEqual(an.one_end(1, end_lines(1, cmp="00000000"), RCS)["outcome"], "fail")
        self.assertTrue(an.one_end(4, end_lines(4), RCS)["right_code"])
        self.assertEqual(an.one_end(4, end_lines(4, cmp="8033E000"), RCS)["outcome"], "fail")
        self.assertEqual(an.one_end(5, end_lines(5, cmp="80A03000"), RCS)["outcome"], "fail")

    def test_sp1_paired_with_the_control(self):
        """Human decision 2026-12-06: the abnormal-end runtime residue
        (256 KiB in run 20261206T180534Z-990) is in both cases and cancels."""
        r = all_ends(missing_k=280)                         # residue only: released
        self.assertEqual((r["outcome"], r["ends"][2]["sp1_released"], r["ends"][2]["sp1_left_k"]),
                         ("pass", True, 0))
        r = all_ends(over={2: {"missing_k": 344}, 7: {"missing_k": 280}})   # residue + the block: held
        self.assertEqual((r["outcome"], r["ends"][2]["outcome"], r["ends"][2]["sp1_released"]),
                         ("fail", "fail", False))
        self.assertIn("sp1 still held after the child ended", r["ends"][2]["problems"])
        r = all_ends(over={3: {"missing_k": 30}})           # neither: inconclusive
        self.assertEqual((r["outcome"], r["ends"][3]["sp1_released"]), ("inconclusive", None))
        self.assertFalse(r["pass"])
        r = all_ends(over={9: {"seen_k": 0}})               # the block is not visible: inconclusive
        self.assertEqual((r["outcome"], r["ends"][4]["sp1_released"]), ("inconclusive", None))
        self.assertTrue(r["ends"][4]["outcome"].startswith("inconclusive: the block is not visible"))
        r = all_ends(over={10: {"seen_k": 64, "missing_k": 0}, 5: {"missing_k": 16}})
        self.assertEqual(r["ends"][5]["sp1_released"], True)
        r = all_ends(over={5: {"missing_k": 17}})
        self.assertIsNone(r["ends"][5]["sp1_released"])

    def test_each_resource_held_fails(self):
        self.assertFalse(an.one_end(1, end_lines(1, after_lock=4), RCS)["enq_released"])
        self.assertFalse(an.one_end(1, end_lines(1, after_tcbs=6), RCS)["grandchild_released"])
        self.assertFalse(an.one_end(1, end_lines(1, dcb_open=1), RCS)["dcb_released"])
        self.assertEqual(an.one_end(5, end_lines(5, after_lock=4), RCS)["outcome"], "fail")

    def test_wrong_code_and_lost_records(self):
        self.assertEqual(an.one_end(3, end_lines(3, cmp="80000001"), RCS)["outcome"], "fail")
        self.assertEqual(an.one_end(1, end_lines(1, lines=0), RCS)["outcome"], "fail")    # return from main
        self.assertEqual(an.one_end(5, end_lines(5, lines=2), RCS)["outcome"], "fail")
        e = an.one_end(2, end_lines(2, lines=0), RCS)                                     # ABEND: reported
        self.assertEqual((e["outcome"], e["dataset_lines"]), ("pass", 0))
        # not ended but TCBCMP shows an end: contradictory; not ended and TCBCMP 0: the child hung, a fail
        self.assertTrue(an.one_end(2, end_lines(2, ended=0), RCS)["outcome"].startswith("incomplete"))
        e = an.one_end(2, end_lines(2, ended=0, cmp="00000000"), RCS)
        self.assertEqual(e["outcome"], "fail")
        self.assertIn("the child did not end within 60 s of the post", e["problems"])

    def test_incomplete_never_pass_or_fail(self):
        """R202-1: each of these gave 'pass' before."""
        full = end_lines(1)
        drop = lambda kind: [l for l in full if f"EXP4 {kind} " not in l]  # noqa: E731
        sub = lambda o, n: [l.replace(o, n) for l in full]                  # noqa: E731
        cases = {
            "no ATTACH": drop("ATTACH"), "no CHILD": drop("CHILD"), "no HELD": drop("HELD"),
            "no READY": drop("READY"), "no GRAND": drop("GRAND"), "no DCB": drop("DCB"),
            "no SP0FREE": drop("SP0FREE"), "no DATASET": drop("DATASET"), "no ENDING": drop("ENDING"),
            "no WAITED": drop("WAITED"), "no TCBCMP": drop("TCBCMP"),
            "acquisition failed": sub("ok=1", "ok=0"), "lock not acquired": sub("lockrc=0", "lockrc=4"),
            "no file": sub("fp=0C0000", "fp=000000"), "2 records": sub("written=3", "written=2"),
            "no subpool 1 block": sub("sp1=0B0000", "sp1=000000"),
            "ENQ never held": sub("tcbs=7 lock=4", "tcbs=7 lock=0"),
            "grandchild never appeared": sub("at=held sp0k=7600 sp1k=7600 totk=7650 tcbs=7",
                                             "at=held sp0k=7600 sp1k=7600 totk=7650 tcbs=6"),
            "END mode 4": sub("END mode=1 ", "END mode=4 "), "CHILD mode 4": sub("CHILD tcb=9F1234 mode=1",
                                                                               "CHILD tcb=9F1234 mode=4"),
            "child TCB not attached": sub("CHILD tcb=9F1234", "CHILD tcb=9F9999"),
            "DCB not the child's": sub("DCB try=00000000 addr=0C0100", "DCB try=00000000 addr=0C0500"),
            "DCB try garbage": sub("DCB try=00000000", "DCB try=XYZ"),
            "DCB open disagrees": sub("oflgs=00 open=0", "oflgs=10 open=0"),
            "SP0FREE not the child's": sub("SP0FREE addr=0A0000", "SP0FREE addr=0A8000"),
            "ECB not posted": sub("WAITED ended=1 ecb=40A03000", "WAITED ended=1 ecb=00A03000"),
            "TCBCMP disagrees": sub("cmp=80A03000", "cmp=800C4000"),
            "probe lock garbage": sub("tcbs=5 lock=0", "tcbs=5 lock=x"),
            "duplicate PROBE": full[:1] + full,
            "END not last": full + [full[1]],
            # review r2, R202-6: each of these gave 'pass' under rework r1
            "DETACH rc=8": sub("DETACH rc=0", "DETACH rc=8"),
            "HELD tcbs=99": sub("gtcb=9F2000 tcbs=7", "gtcb=9F2000 tcbs=99"),
            "GRAND tcbs=99": sub("otc=9F1234 tcbs=7", "otc=9F1234 tcbs=99"),
            "GRAND not the child's thread": sub("gtcb=9F2000", "gtcb=9F3000"),
            "GRAND not attached by the child": sub("otc=9F1234", "otc=9F5555"),
            "no gtcb": sub(" gtcb=9F2000", ""),
            "no otc": sub(" otc=9F1234", ""),
            "TCB 0": [l.replace("9F1234", "000000") for l in full],
            # human decision 2026-12-06: the controls and end 5
            "CHILD nosp1 absent": sub(" nosp1=0 sp0", " sp0"),
            "CHILD says control": sub("mode=1 nosp1=0", "mode=1 nosp1=1"),
            "END says control": sub("END mode=1 nosp1=0", "END mode=1 nosp1=1"),
            "JOINED in end 1": full[:-1] + ["FFFF +EXP4 JOINED rc=0 tcbs=6"] + full[-1:],
        }
        for name, lines in cases.items():
            self.assertNotEqual(lines, full, name)
            r = an.one_end(1, lines, RCS)
            with self.subTest(name):
                self.assertFalse(r["complete"], r.get("outcome"))
                self.assertTrue(r["outcome"].startswith("incomplete"))
        c = end_lines(6)                                    # the control of end 1
        self.assertTrue(an.one_end(6, c, RCS)["complete"])
        for o, n in (("sp1=000000", "sp1=0B0000"), ("nosp1=1 sp0", "nosp1=0 sp0"), ("sp0=0A0000", "sp0=000000")):
            with self.subTest(o):
                self.assertFalse(an.one_end(6, [l.replace(o, n) for l in c], RCS)["complete"])
        self.assertFalse(an.one_end(1, c, RCS)["complete"])                  # a control is not end 1
        j = end_lines(5)
        self.assertTrue(an.one_end(5, j, RCS)["complete"])
        for o, n in (("JOINED rc=0", "JOINED rc=-1"), ("JOINED rc=0 tcbs=6", "JOINED rc=0 tcbs=7"),
                     ("JOINED rc=0 tcbs=6", "JOINED rc=0")):
            with self.subTest(o + " -> " + n):
                self.assertFalse(an.one_end(5, [l.replace(o, n) for l in j], RCS)["complete"])
        self.assertFalse(an.one_end(5, [l for l in j if "JOINED" not in l], RCS)["complete"])
        self.assertFalse(an.one_end(1, full, {"RUN": "0000", "CHECK": "0012"})["complete"])
        self.assertFalse(an.one_end(1, full, None)["complete"])
        e4 = end_lines(4)
        self.assertFalse(an.one_end(4, [l.replace("cmp=00000000", "cmp=8033E000") for l in e4], RCS)["complete"])
        self.assertFalse(an.one_end(4, e4[:7] + ["FFFF +EXP4 ENDING mode=4"] + e4[7:], RCS)["complete"])
        self.assertFalse(an.one_end(4, [l.replace("DETACH rc=0 ecb=4013E000", "DETACH rc=0 ecb=00000000")
                                        for l in e4], RCS)["complete"])
        r = all_ends()
        r4 = an.exp4({m: end_lines(m) for m in (1, 2, 3, 4)}, None, {m: RCS for m in (1, 2, 3, 4)})
        self.assertEqual((r["outcome"], r4["outcome"]), ("pass", "incomplete"))
        # a control missing: its end has no subpool 1 result, and the run is incomplete
        r9 = an.exp4({m: end_lines(m) for m in CASES if m != 8}, None, {m: RCS for m in CASES})
        self.assertEqual((r9["outcome"], r9["ends"][3]["sp1_released"]), ("incomplete", None))

    def test_driver_abend_fails(self):
        r = an.exp4({m: end_lines(m) for m in CASES}, {2: ["IEF450I ... ABEND=S0C4"]},
                    {m: RCS for m in CASES})
        self.assertEqual(r["ends"][2]["outcome"], "fail")
        self.assertFalse(r["pass"])


def s5_probe(csafree):
    return {"tag": "x", "csafree": csafree, "sqaleft": 1, "assigned": 7, "maxu": 32, "good": 3}


HOLD = ["FFFF 10.00.00 STC  150  +EXP4 HELPER ACT=HOLD CSA=00A1B000 RC=00000000"]


class TestStep5(unittest.TestCase):
    def run5(self, base=1_000_000, held=995_904, can=995_904, late=995_904, helper=HOLD, cancelled=True,
             missing=None):
        probes = {"S5BASE": s5_probe(base), "S5HELD": s5_probe(held), "S5CANCEL": s5_probe(can),
                  "S5LATE": s5_probe(late)}
        return an.step5(probes, missing or {}, helper, cancelled)

    def test_outcomes(self):
        self.assertEqual(self.run5()["outcome"], "finding: CSA not freed by the cancel")
        self.assertEqual(self.run5(can=1_000_000, late=1_000_000)["outcome"], "CSA freed by the cancel")
        self.assertTrue(self.run5(can=1_000_000)["outcome"].startswith("inconclusive"))
        self.assertTrue(self.run5(held=1_000_000)["outcome"].startswith("inconclusive"))

    def test_incomplete(self):
        self.assertFalse(self.run5(helper=[])["complete"])
        self.assertFalse(self.run5(helper=[HOLD[0].replace("RC=00000000", "RC=00000004")])["complete"])
        self.assertFalse(self.run5(helper=HOLD + [HOLD[0].replace("ACT=HOLD", "ACT=WEND")])["complete"])
        self.assertFalse(self.run5(helper=HOLD + HOLD)["complete"])
        self.assertFalse(self.run5(cancelled=False)["complete"])
        self.assertFalse(self.run5(missing={"S5LATE": ["RC 0008"]})["complete"])
        self.assertTrue(self.run5()["complete"])


if __name__ == "__main__":
    unittest.main()
