"""OSE-201 host tests: the M2 experiment analysis (tests/experiments/m2/analyze.py).
No guest; the lines are shaped like the programs' output."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("m2_analyze", ROOT / "tests" / "experiments" / "m2" / "analyze.py")
an = importlib.util.module_from_spec(spec)
sys.modules["m2_analyze"] = an
spec.loader.exec_module(an)


def exp1_lines(fail_at=None, endbad=0, leak=0):
    out = [" EXP1 START asid=0021 tcbs=5 freek=7000 cap=2048"]
    for n in (1, 10):
        made = n if fail_at is None or n < fail_at else fail_at
        out += [f"EXP1 STEP stack=4096 n={n} created={made} fail={int(made < n)} endbad={endbad}",
                f"EXP1 PROBE stack=4096 n={n} at=before freek=7000 tcbs=5",
                f"EXP1 PROBE stack=4096 n={n} at=full freek={7000 - 8 * made} tcbs={5 + made}",
                f"EXP1 PROBE stack=4096 n={n} at=after freek=7000 tcbs=5",
                f"EXP1 LATSUM stack=4096 n={n} min=100 median=120 p95=150 max=160"]
        for i in range(0, made, 8):
            out.append(f"EXP1 LAT stack=4096 n={n} i={i} us=" + ",".join(["120"] * min(8, made - i)))
        if made < n:
            break
    out.append(f"EXP1 END freek={7000 - leak} tcbs=5")
    return out


class TestExp1(unittest.TestCase):
    def test_valid_run(self):
        r = an.exp1(exp1_lines())
        self.assertTrue(r["valid"], r["problems"])
        st = r["stacks"]["4096"]["steps"]["10"]
        self.assertEqual(st["k_per_subtask"], 8)
        self.assertEqual(st["tcbs_added"], 10)
        self.assertEqual(st["lat_us"]["median"], 120)
        self.assertEqual(len(st["lat_all"]), 10)
        self.assertIsNone(r["stacks"]["4096"]["capacity"])

    def test_capacity_and_problems(self):
        r = an.exp1(exp1_lines(fail_at=7))
        self.assertEqual(r["stacks"]["4096"]["capacity"], 7)
        self.assertTrue(r["valid"])
        self.assertFalse(an.exp1(exp1_lines(endbad=1))["valid"])
        bad = an.exp1(exp1_lines(leak=12))
        self.assertFalse(bad["valid"])
        self.assertEqual(bad["leak_k"], 12)
        self.assertFalse(an.exp1(exp1_lines()[:-1])["valid"])     # no END: did not finish

    def test_diagnostic_repeats_do_not_change_the_rule(self):
        lines = exp1_lines() + ["EXP1 RSTEP stack=4096 n=800 created=800 fail=0 endbad=0",
                                "EXP1 RPROBE stack=4096 n=800 at=after freek=6900 tcbs=5",
                                "EXP1 RPROBE rep=1 freek=6900 totalk=7000",
                                "EXP1 RPROBE rep=2 freek=6900 totalk=7000"]
        r = an.exp1(lines)
        self.assertTrue(r["valid"])
        self.assertNotIn("800", r["stacks"]["4096"]["steps"])
        self.assertEqual([d["freek"] for d in r["diagnostic"]["repeats"]], [6900, 6900])
        self.assertEqual(r["diagnostic"]["repeat_after"], [{"freek": 6900, "tcbs": 5}])


def exp3_lines(a2_static="0B0000", read_try="00000000", b_ppa="0C3000"):
    return [
        "EXP3 RUNTIME who=DRV tcb=009000 ppa=0A0000 crt=0A1000 grt=0A2000",
        "EXP3 STATIC who=A1 static=0A8000 main=0A7000 value=1",
        "EXP3 RUNTIME who=A1 tcb=009100 ppa=0B1000 crt=0B2000 grt=0B3000",
        "EXP3 STATIC who=A2 static=%s main=0A7000 value=1" % a2_static,
        "EXP3 RUNTIME who=A2 tcb=009200 ppa=0B5000 crt=0B6000 grt=0B7000",
        "EXP3 RUNTIME who=B tcb=009300 ppa=%s crt=0C4000 grt=0C5000" % b_ppa,
        "EXP3 CROSSREAD who=B addr=0B9000 try=%s mark_a=4096 of 4096" % read_try,
        "EXP3 CROSSWRITE who=B addr=0B9000 try=00000000",
        "EXP3 READBACK who=A1 bytes=4096 mark_a=0 mark_b=4096",
        "EXP3 END role=A2 cc=000000 sys=000 user=0",
        "EXP3 END role=B cc=000000 sys=000 user=0",
        "EXP3 END role=A1 cc=000000 sys=000 user=0",
    ]


class TestExp3(unittest.TestCase):
    def test_hypotheses_confirmed(self):
        r = an.exp3(exp3_lines())
        self.assertEqual((r["h3a"], r["h3b"], r["h3c"]), ("confirmed", "confirmed", "confirmed"))
        self.assertEqual(r["abended"], [])
        self.assertTrue(r["complete"])

    def test_refuted_and_refused(self):
        self.assertEqual(an.exp3(exp3_lines(a2_static="0A8000"))["h3a"], "refuted")
        self.assertEqual(an.exp3(exp3_lines(read_try="000C4000"))["h3b"], "refused")
        self.assertEqual(an.exp3(exp3_lines(b_ppa="0B1000"))["h3c"], "refuted")      # B = A1, both alive
        # B reusing A2's place after A2 ended is not a shared runtime
        self.assertEqual(an.exp3(exp3_lines(b_ppa="0B5000"))["h3c"], "confirmed")

    def test_incomplete_never_an_outcome(self):
        """R201-1: each omitted record, and an abended program, leaves every
        hypothesis incomplete (independent replay: no END records gave
        confirmed/confirmed/confirmed before the fix)."""
        full = exp3_lines()
        for i, line in enumerate(full):
            r = an.exp3(full[:i] + full[i + 1:])
            with self.subTest(dropped=line):
                self.assertFalse(r["complete"])
                self.assertTrue(all(r[h].startswith("incomplete") for h in ("h3a", "h3b", "h3c")), r)
        r = an.exp3([l for l in full if "EXP3 END" not in l])
        self.assertEqual(r["missing"], ["END A1", "END A2", "END B"])
        r = an.exp3([l.replace("role=B cc=000000 sys=000", "role=B cc=0C4000 sys=0C4") for l in full])
        self.assertEqual(r["abended"], ["B"])
        self.assertTrue(r["h3b"].startswith("incomplete: abended"))
        r = an.exp3([l.replace("grt=0B3000", "grt=") for l in full])     # corrupt field
        self.assertIn("RUNTIME A1", r["missing"])
        self.assertTrue(an.exp3([])["h3a"].startswith("incomplete"))


class TestExp5(unittest.TestCase):
    def lines(self, count, envs=("BATCH", "TSO")):
        out = []
        for w in envs:
            out += [f"EXP5 ENV where={w} asid=0021 asxb=ok",
                    "EXP5 ASXBUSER try=00000000 user=MVSCE02",
                    "EXP5 ACEE try=00000000 addr=0F0000 eye=ok sp=255 usri=MVSCE02 grpn=USER",
                    f"EXP5 PSWD try=00000000 readable=1 count={count}"]
        return out

    def test_no_exposure(self):
        r = an.exp5(self.lines(0))
        self.assertEqual(set(r), {"BATCH", "TSO"})
        self.assertTrue(r["TSO"]["acee_present"])
        self.assertEqual(r["TSO"]["acee_sp"], 255)
        self.assertEqual(r["TSO"]["pswd"], "no exposure")
        self.assertTrue(r["TSO"]["complete"])

    def test_finding(self):
        self.assertTrue(an.exp5(self.lines(6))["BATCH"]["pswd"].startswith("FINDING"))

    def test_not_readable(self):
        lines = [l for l in self.lines(0, ("BATCH",)) if "PSWD" not in l] \
            + ["EXP5 PSWD try=000C4000 readable=0 count=-1"]
        r = an.exp5(lines)
        self.assertEqual(r["BATCH"]["pswd"], "no exposure")
        self.assertFalse(r["BATCH"]["pswd_readable"])

    def test_incomplete_never_no_exposure(self):
        """R201-1: readable=1 with no count gave 'no exposure' before the fix."""
        cases = {"no count": ("count=0", ""), "bad count": ("count=0", "count=x"),
                 "negative count": ("count=0", "count=-1"), "no readable": ("readable=1 ", ""),
                 "no try": ("PSWD try=00000000 ", "PSWD "), "no grpn": (" grpn=USER", ""),
                 "no sp": (" sp=255", ""), "asxb missing": ("asxb=ok", "asxb=missing")}
        for name, (old, new) in cases.items():
            r = an.exp5([l.replace(old, new) for l in self.lines(0)])
            with self.subTest(name):
                self.assertTrue(r["BATCH"]["pswd"].startswith("incomplete"), r["BATCH"])
                self.assertFalse(r["BATCH"]["complete"])
        r = an.exp5([l for l in self.lines(0) if "ACEE" not in l])
        self.assertIn("ACEE (try, eye, sp, usri, grpn)", r["TSO"]["missing"])
        r = an.exp5([l for l in self.lines(0) if "ASXBUSER" not in l])
        self.assertIn("ASXBUSER", r["BATCH"]["missing"])


class TestAccepted(unittest.TestCase):
    def test_rc_and_completeness(self):
        five = an.exp5(TestExp5.lines(None, 0))
        self.assertTrue(an.accepted("5", "0000", five))
        self.assertFalse(an.accepted("5", "0004", five))
        self.assertFalse(an.accepted("5", None, five))
        self.assertFalse(an.accepted("5", "0000", an.exp5(TestExp5.lines(None, 0, ("BATCH",)))))
        self.assertFalse(an.accepted("5", "0000", an.exp5([l.replace("count=0", "")
                                                             for l in TestExp5.lines(None, 0)])))
        self.assertTrue(an.accepted("5", "0000", an.exp5(TestExp5.lines(None, 3))))   # a finding is an outcome
        self.assertTrue(an.accepted("3", "0000", an.exp3(exp3_lines())))
        self.assertFalse(an.accepted("3", "0008", an.exp3(exp3_lines())))
        self.assertFalse(an.accepted("3", "0000", an.exp3(exp3_lines()[:-1])))
        self.assertTrue(an.accepted("1", "0000", an.exp1(exp1_lines())))
        self.assertTrue(an.accepted("1", "0000", an.exp1(exp1_lines(leak=12))))   # invalid run, complete record
        self.assertFalse(an.accepted("1", "0000", an.exp1(exp1_lines()[:-1])))
        self.assertFalse(an.accepted("1", "0012", an.exp1(exp1_lines())))
        self.assertFalse(an.accepted("6", None, None))


HERC = ["HHC00811I Processor CP00: architecture mode S/370",
        "HHC00891I   6 00 02 --00  006_ASN_LX_REUSE            ASN-and-LX-Reuse Facility",
        "HHC00891W  45 05 04 Y-01* 045_INTERLOCKED_ACCESS_1   *Interlocked-Access Facility 1",
        "HHC00891I  75 09 10 --00  075_ACC_EX_FS_INDIC         Access-Exception-Fetch/Store-Indication Facility"]
DAL = ["IEE104I 10.00.00 ACTIVITY"]


class TestExp6(unittest.TestCase):
    def test_outcomes(self):
        r = an.exp6(HERC, DAL, [])
        self.assertEqual(r["outcome"], "none found in the inspected structures")
        self.assertEqual(r["facility_rows"], 3)
        self.assertEqual([(f["name"], f["status"]) for f in r["relevant_inactive"]], [("006_ASN_LX_REUSE", "--00")])
        self.assertEqual(an.exp6(HERC, DAL, ["CVT:10: LINKAGE TABLE ADDRESS"])["outcome"], "contrary evidence")

    def test_active_relevant_facility_is_contrary(self):
        """R201-2: an active ASN/LX row gave 'none found' before the fix."""
        active = [l.replace("--00 ", "Y-01*") for l in HERC]
        r = an.exp6(active, DAL, [])
        self.assertEqual(r["outcome"], "contrary evidence")
        self.assertIn("006_ASN_LX_REUSE", r["contrary"][0])
        for name, desc in (("XXX_DUAL_ADDR_SPACE", "Dual Address-Space Facility"),
                           ("XXX_PC", "Program-Call Facility"), ("XXX_LINKAGE_STACK", "Linkage Stack")):
            row = f"HHC00891W  99 0C 10 Y-01* {name:27} *{desc}"
            with self.subTest(name):
                self.assertEqual(an.exp6(HERC + [row], DAL, [])["outcome"], "contrary evidence")
        # an inactive one (status --00, I message) is reported, not contrary
        row = "HHC00891I  99 0C 10 --00  XXX_PC                      Program-Call Facility"
        r = an.exp6(HERC + [row], DAL, [])
        self.assertEqual(r["outcome"], "none found in the inspected structures")
        self.assertEqual(len(r["relevant_inactive"]), 2)

    def test_modified_rows_parsed(self):
        rows = an.facility_rows(HERC)
        self.assertEqual(rows[1]["status"], "Y-01*")
        self.assertTrue(rows[1]["current"] and rows[1]["modified"])
        self.assertEqual(rows[1]["description"], "Interlocked-Access Facility 1")
        self.assertFalse(any(an.XM_FACILITY.search(r["name"] + " " + r["description"]) for r in rows[1:]))

    def test_incomplete(self):
        self.assertTrue(an.exp6(HERC[:1], DAL, [])["outcome"].startswith("incomplete"))   # no table
        self.assertTrue(an.exp6(HERC, [], [])["outcome"].startswith("incomplete"))        # no D A,L
        self.assertFalse(an.accepted("6", None, an.exp6([], DAL, [])))
        self.assertTrue(an.accepted("6", None, an.exp6(HERC, DAL, [])))

    def test_macro_scan(self):
        hits = an.macro_scan({"X": "A DS F\nB DS A   ADDRESS OF ENTRY TABLE\n"})
        self.assertEqual(hits, ["X:2: B DS A   ADDRESS OF ENTRY TABLE"])

if __name__ == "__main__":
    unittest.main()
