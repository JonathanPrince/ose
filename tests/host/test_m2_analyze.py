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


def exp1_lines(fail_at=None, endbad=0, leak=0, cap=100, fail_stack="4096"):
    """Both stack sizes, series 1, 10, 50, 100 (cap 100: then CAPPED), as exp1.c prints them."""
    out = ["EXP1 BEGIN", f" EXP1 START asid=0021 tcbs=5 freek=7000 totalk=7000 cap={cap}"]
    for stack in ("4096", "65536"):
        for n in an.exp1_series(cap):
            made = n if fail_at is None or stack != fail_stack or n < fail_at else fail_at
            lat = [100 + i for i in range(made)]
            out += [f"EXP1 STEP stack={stack} n={n} created={made} fail={int(made < n)} endbad={endbad}",
                    f"EXP1 PROBE stack={stack} n={n} at=before freek=7000 tcbs=5",
                    f"EXP1 PROBE stack={stack} n={n} at=full freek={7000 - 8 * made} tcbs={5 + made}",
                    f"EXP1 PROBE stack={stack} n={n} at=after freek=7000 tcbs=5"]
            if made:
                sm = an._latsum(lat)
                out.append(f"EXP1 LATSUM stack={stack} n={n} min={sm['min']} median={sm['median']} "
                           f"p95={sm['p95']} max={sm['max']}")
            for i in range(0, made, 8):
                out.append(f"EXP1 LAT stack={stack} n={n} i={i} us=" + ",".join(map(str, lat[i:i + 8])))
            if made < n:
                break
        else:
            out.append(f"EXP1 CAPPED stack={stack} last_n={an.exp1_series(cap)[-1]}")
    out.append(f"EXP1 END freek={7000 - leak} totalk=7000 tcbs=5")
    return out


class TestExp1(unittest.TestCase):
    def test_valid_run(self):
        r = an.exp1(exp1_lines())
        self.assertEqual(r["outcome"], "valid", r["missing"])
        self.assertTrue(r["valid"] and r["complete"])
        st = r["stacks"]["4096"]["steps"]["10"]
        self.assertEqual(st["k_per_subtask"], 8)
        self.assertEqual(st["tcbs_added"], 10)
        self.assertEqual(st["lat_us"]["median"], 104)
        self.assertEqual(len(st["lat_all"]), 10)
        self.assertIsNone(r["stacks"]["4096"]["capacity"])
        self.assertEqual(r["stacks"]["65536"]["capped"], 100)
        self.assertEqual(an.exp1_series(2048), [1, 10, 50, 100, 200, 400, 800, 1600])

    def test_capacity_and_problems(self):
        r = an.exp1(exp1_lines(fail_at=7, fail_stack="65536"))
        self.assertEqual(r["stacks"]["65536"]["capacity"], 7)
        self.assertEqual(r["outcome"], "valid", r["missing"])
        self.assertEqual(an.exp1(exp1_lines(endbad=1))["outcome"], "invalid")
        bad = an.exp1(exp1_lines(leak=12))
        self.assertEqual(bad["outcome"], "invalid")
        self.assertFalse(bad["valid"])
        self.assertEqual(bad["leak_k"], 12)

    def test_incomplete_never_an_outcome(self):
        """R201-4: each of these was complete/accepted (or merely 'invalid') before."""
        full = exp1_lines(fail_at=7, fail_stack="65536")
        cases = {
            "no END": full[:-1],
            "no START": [l for l in full if "START" not in l],
            "no STEP at all": [l for l in full if "EXP1 STEP" not in l],
            "one full probe": [l for l in full if "stack=4096 n=50 at=full" not in l],
            "no 64 KiB series": [l for l in full if "stack=65536" not in l],
            "no LAT": [l for l in full if "EXP1 LAT " not in l],
            "one LAT line": [l for l in full if "stack=4096 n=50 i=8 " not in l],
            "LATSUM disagrees": [l.replace("min=100", "min=99") if "n=50 min" in l else l for l in full],
            "no LATSUM": [l for l in full if "stack=4096 n=10 min" not in l],
            "no CAPPED": [l for l in full if "CAPPED" not in l],
            "series stops early": [l for l in full if "stack=4096 n=100" not in l and "CAPPED" not in l],
            "fail flag wrong": [l.replace("created=7 fail=1", "created=7 fail=0") for l in full],
            "created > n": [l.replace("n=1 created=1", "n=1 created=2") for l in full],
            "garbage freek": [l.replace("at=before freek=7000", "at=before freek=X") for l in full],
            "unexpected stack": full + ["EXP1 STEP stack=8192 n=1 created=1 fail=0 endbad=0"],
            "duplicate STEP": full + [l for l in full if "stack=4096 n=10 created" in l],
            "step after the failure": full[:-1] + ["EXP1 STEP stack=65536 n=100 created=0 fail=1 endbad=0",
                                                   full[-1]],
            "END freek garbage": full[:-1] + ["EXP1 END freek= totalk=7000 tcbs=5"],
        }
        for name, lines in cases.items():
            r = an.exp1(lines)
            with self.subTest(name):
                self.assertFalse(r["complete"], r["outcome"])
                self.assertTrue(r["outcome"].startswith("incomplete"))
                self.assertIsNone(r["valid"])
                self.assertFalse(an.accepted("1", "0000", r))

    def test_diagnostic_repeats_do_not_change_the_rule(self):
        lines = exp1_lines() + ["EXP1 RSTEP stack=4096 n=800 created=800 fail=0 endbad=0",
                                "EXP1 RPROBE stack=4096 n=800 at=after freek=6900 tcbs=5",
                                "EXP1 RPROBE rep=1 freek=6900 totalk=7000",
                                "EXP1 RPROBE rep=2 freek=6900 totalk=7000"]
        r = an.exp1(lines)
        self.assertEqual(r["outcome"], "valid", r["missing"])
        self.assertNotIn("800", r["stacks"]["4096"]["steps"])
        self.assertEqual([d["freek"] for d in r["diagnostic"]["repeats"]], [6900, 6900])
        self.assertEqual(r["diagnostic"]["repeat_after"], [{"freek": 6900, "tcbs": 5}])


def exp3_lines(a2_static="0B0000", read_try="00000000", b_ppa="0C3000"):
    return [
        "EXP3 RUNTIME who=DRV tcb=009000 ppa=0A0000 crt=0A1000 grt=0A2000",
        "EXP3 STATIC who=A1 static=0A8000 main=0A7000 value=1",
        "EXP3 RUNTIME who=A1 tcb=009100 ppa=0B1000 crt=0B2000 grt=0B3000",
        "EXP3 BLOCK who=A1 addr=0B9000 mark=A1",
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
        self.assertEqual(r["missing"], ["END A1 (found 0)", "END A2 (found 0)", "END B (found 0)"])
        r = an.exp3([l.replace("role=B cc=000000 sys=000", "role=B cc=0C4000 sys=0C4") for l in full])
        self.assertEqual(r["abended"], ["B"])
        self.assertTrue(r["h3b"].startswith("incomplete: abended"))
        r = an.exp3([l.replace("grt=0B3000", "grt=") for l in full])     # corrupt field
        self.assertIn("RUNTIME A1 ['grt']", r["missing"])
        self.assertTrue(an.exp3([])["h3a"].startswith("incomplete"))

    def test_relations_never_an_outcome(self):
        """R201-5: each of these was complete, accepted and H-3b 'confirmed' before."""
        full = exp3_lines()
        cases = {"reader not B": ("CROSSREAD who=B", "CROSSREAD who=A2"),
                 "writer not B": ("CROSSWRITE who=B", "CROSSWRITE who=A1"),
                 "readback not A1": ("READBACK who=A1", "READBACK who=B"),
                 "block not A1": ("BLOCK who=A1", "BLOCK who=B"),
                 "write address differs": ("CROSSWRITE who=B addr=0B9000", "CROSSWRITE who=B addr=0BA000"),
                 "read address not the block": ("CROSSREAD who=B addr=0B9000", "CROSSREAD who=B addr=0BA000"),
                 "both marks in readback": ("mark_a=0 mark_b=4096", "mark_a=4096 mark_b=4096"),
                 "cc disagrees with sys/user": ("role=B cc=000000", "role=B cc=FFFFFF"),
                 "no BLOCK": ("EXP3 BLOCK", "EXP3 XBLOCK")}
        for name, (old, new) in cases.items():
            lines = [l.replace(old, new) for l in full]
            self.assertNotEqual(lines, full, name)
            r = an.exp3(lines)
            with self.subTest(name):
                self.assertFalse(r["complete"], r["missing"])
                self.assertTrue(r["h3b"].startswith("incomplete"), r["h3b"])
                self.assertFalse(an.accepted("3", "0000", r))
        # a consistent abend code is an abend, not a disagreement
        r = an.exp3([l.replace("role=B cc=000000 sys=000", "role=B cc=0C4000 sys=0C4") for l in full])
        self.assertEqual((r["missing"], r["abended"]), ([], ["B"]))
        # a readback that is not decisive (A1's mark partly left) is inconclusive, not confirmed
        r = an.exp3([l.replace("mark_a=0 mark_b=4096", "mark_a=96 mark_b=4000") for l in full])
        self.assertEqual(r["h3b"], "inconclusive")
        self.assertTrue(an.accepted("3", "0000", r))

    def test_corrupt_fields_never_an_outcome(self):
        """R201-4: present records with absent or malformed outcome fields
        (e.g. CROSSREAD without try= gave H-3b 'refused', accepted)."""
        full = exp3_lines()
        cases = {"CROSSREAD no try": ("try=00000000 mark_a", "mark_a"),
                 "CROSSREAD try garbage": ("addr=0B9000 try=00000000 mark_a", "addr=0B9000 try=GARBAGE mark_a"),
                 "CROSSREAD mark_a garbage": ("mark_a=4096 of", "mark_a=x of"),
                 "CROSSREAD mark_a out of range": ("mark_a=4096 of", "mark_a=5000 of"),
                 "CROSSWRITE no try": ("CROSSWRITE who=B addr=0B9000 try=00000000", "CROSSWRITE who=B addr=0B9000"),
                 "READBACK no mark_b": (" mark_b=4096", ""),
                 "STATIC value garbage": ("main=0A7000 value=1", "main=0A7000 value=one"),
                 "STATIC address short": ("static=0A8000", "static=A8000"),
                 "END user garbage": ("role=B cc=000000 sys=000 user=0", "role=B cc=000000 sys=000 user=x"),
                 "END not attached": ("role=A2 cc=000000 sys=000 user=0", "role=A2 not attached")}
        for name, (old, new) in cases.items():
            r = an.exp3([l.replace(old, new) for l in full])
            with self.subTest(name):
                self.assertFalse(r["complete"], r["missing"])
                self.assertTrue(all(r[h].startswith("incomplete") for h in ("h3a", "h3b", "h3c")), r["h3b"])
                self.assertFalse(an.accepted("3", "0000", r))
        r = an.exp3(full + [full[7]])                        # CROSSREAD twice
        self.assertIn("CROSSREAD (found 2)", r["missing"])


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
        self.assertIn("ACEE (found 0)", r["TSO"]["missing"])
        r = an.exp5([l for l in self.lines(0) if "ASXBUSER" not in l])
        self.assertIn("ASXBUSER (found 0)", r["BATCH"]["missing"])

    def test_corrupt_fields_never_an_outcome(self):
        """R201-4: each of these was complete and accepted before."""
        cases = {"no ASXBUSER user": (" user=MVSCE02", ""), "ASXBUSER try non-hex": ("ASXBUSER try=00000000",
                                                                                     "ASXBUSER try=XYZ"),
                 "eye bad": ("eye=ok", "eye=bad"), "PSWD try garbage": ("PSWD try=00000000", "PSWD try=GARBAGE"),
                 "count above 8": ("count=0", "count=99"), "ACEE not readable": ("ACEE try=00000000 addr=0F0000",
                                                                                "ACEE try=000C4000 addr=0F0000"),
                 "sp out of range": ("sp=255", "sp=300"), "no usri": ("usri=MVSCE02 ", ""),
                 "readable without try 0": ("PSWD try=00000000 readable=1", "PSWD try=000C4000 readable=1")}
        for name, (old, new) in cases.items():
            r = an.exp5([l.replace(old, new) for l in self.lines(0)], user="MVSCE02")
            with self.subTest(name):
                self.assertFalse(r["BATCH"]["complete"], r["BATCH"])
                self.assertTrue(r["BATCH"]["pswd"].startswith("incomplete"))
                self.assertTrue(r["BATCH"]["acee"].startswith("incomplete"))
                self.assertFalse(an.accepted("5", "0000", r))
        dup = self.lines(0)
        r = an.exp5(dup[:4] + [dup[3]] + dup[4:])                # PSWD twice in BATCH
        self.assertIn("PSWD (found 2)", r["BATCH"]["missing"])
        self.assertFalse(an.exp5(["EXP5 PSWD try=00000000 readable=1 count=0"] + dup)["BATCH"]["complete"])

    def test_acee_hypothesis(self):
        self.assertEqual(an.exp5(self.lines(0), user="MVSCE02")["TSO"]["acee"], "confirmed")
        self.assertTrue(an.exp5(self.lines(0), user="OTHER")["TSO"]["acee"].startswith("refuted"))
        self.assertTrue(an.exp5([l.replace("sp=255", "sp=254") for l in self.lines(0)])["TSO"]["acee"]
                        .startswith("refuted"))
        no_acee = [l if "ACEE" not in l else "EXP5 ACEE try=00000000 addr=000000" for l in self.lines(0)]
        r = an.exp5(no_acee)
        self.assertEqual(r["BATCH"]["acee"], "refuted: no ACEE")
        self.assertTrue(r["BATCH"]["complete"])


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


ROWS = ["HHC00891W   0 00 80 Y-01* 000_N3_INSTR               *N3 Instructions are installed",
        "HHC00891I   6 00 02 --00  006_ASN_LX_REUSE            ASN-and-LX-Reuse Facility",
        "HHC00891W  45 05 04 Y-01* 045_INTERLOCKED_ACCESS_1   *Interlocked-Access Facility 1",
        "HHC00891I  75 09 10 --00  075_ACC_EX_FS_INDIC         Access-Exception-Fetch/Store-Indication Facility"]
LEGEND = "HHC00891I           SRDC* = Supported, Required, Default, Current, Modified."


def herc(rows=ROWS, tail=True):
    """A `facility query all` table framed as in the saved run (hercules.log:307-318, 579-582)."""
    return (["HHC00811I Processor CP00: architecture mode S/370", "HHC00891I",
             "HHC00891I                             S/370 Facility Table", "HHC00891I", LEGEND, "HHC00891I",
             "HHC00891I Bit By Bi SRDC* Facility                    Description",
             "HHC00891I --- -- -- ----- --------------------------- " + "-" * 57, "HHC00891I"]
            + list(rows) + (["HHC00891I", LEGEND, "HHC00891I"] if tail else []))


HERC = herc()
DAL = ["IEE102I 09.00.07 26.339 ACTIVITY 280"]


class TestExp6(unittest.TestCase):
    def test_outcomes(self):
        r = an.exp6(HERC, DAL, [])
        self.assertEqual(r["outcome"], "none found in the inspected structures")
        self.assertEqual(r["facility_rows"], 4)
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
                self.assertEqual(an.exp6(herc(ROWS + [row]), DAL, [])["outcome"], "contrary evidence")
        # an inactive one (status --00, I message) is reported, not contrary
        row = "HHC00891I  99 0C 10 --00  XXX_PC                      Program-Call Facility"
        r = an.exp6(herc(ROWS + [row]), DAL, [])
        self.assertEqual(r["outcome"], "none found in the inspected structures")
        self.assertEqual(len(r["relevant_inactive"]), 2)

    def test_modified_rows_parsed(self):
        rows = an.facility_rows(HERC)
        self.assertEqual(rows[2]["status"], "Y-01*")
        self.assertTrue(rows[2]["current"] and rows[2]["modified"])
        self.assertEqual(rows[2]["description"], "Interlocked-Access Facility 1")
        self.assertFalse(any(an.XM_FACILITY.search(r["name"] + " " + r["description"]) for r in rows[2:]))

    def test_incomplete(self):
        self.assertTrue(an.exp6(HERC[:1], DAL, [])["outcome"].startswith("incomplete"))   # no table
        self.assertTrue(an.exp6(HERC, [], [])["outcome"].startswith("incomplete"))        # no D A,L
        self.assertTrue(an.exp6(HERC, ["D A,L"], [])["outcome"].startswith("incomplete"))  # no display
        self.assertTrue(an.exp6(HERC[1:], DAL, [])["outcome"].startswith("incomplete"))   # no HHC00811I
        self.assertFalse(an.accepted("6", None, an.exp6([], DAL, [])))
        self.assertTrue(an.accepted("6", None, an.exp6(HERC, DAL, [])))

    def test_truncated_or_corrupt_table_never_complete(self):
        """R201-4: one row with an architecture line and D A,L was a complete
        'none found' table; a log cut off before a later active row was silent."""
        self.assertFalse(an.exp6(["HHC00811I Processor CP00: architecture mode S/370", ROWS[1]], DAL, [])["complete"])
        for k in range(len(HERC) - 2):                  # every prefix that loses the closing legend
            with self.subTest(prefix=k):
                self.assertFalse(an.accepted("6", None, an.exp6(HERC[:k], DAL, [])))
        cases = {"row not parsable": ROWS[:2] + ["HHC00891I  45 05 04 Y-0"] + ROWS[3:],
                 "out of order": [ROWS[0], ROWS[2], ROWS[1], ROWS[3]],
                 "byte/mask wrong": [ROWS[0], ROWS[1].replace("6 00 02", "6 00 04")] + ROWS[2:],
                 "duplicate name": ROWS + [ROWS[3]],
                 "does not start at bit 0": ROWS[1:]}
        for name, rows in cases.items():
            with self.subTest(name):
                r = an.exp6(herc(rows), DAL, [])
                self.assertFalse(r["complete"], r["missing"])
                self.assertFalse(an.accepted("6", None, r))
        # several named rows for one bit (bit 41 has five in the saved run) are fine
        two = ["HHC00891W  41 05 40 Y-01* 041_DFP_ROUNDING           *Decimal-Floating-Point-Rounding Facility",
               "HHC00891W  41 05 40 Y-01* 041_FPR_GR_TRANSFER        *FPR-GR-Transfer Facility"]
        self.assertTrue(an.exp6(herc(ROWS[:2] + two + ROWS[2:]), DAL, [])["complete"])
        # only the last table counts
        self.assertFalse(an.exp6(HERC + herc(ROWS, tail=False)[1:], DAL, [])["complete"])

    def test_non_s370_architecture_is_contrary(self):
        lines = HERC + ["HHC00811I Processor CP01: architecture mode z/Arch"]
        self.assertEqual(an.exp6(lines, DAL, [])["outcome"], "contrary evidence")

    def test_macro_scan(self):
        hits = an.macro_scan({"X": "A DS F\nB DS A   ADDRESS OF ENTRY TABLE\n"})
        self.assertEqual(hits, ["X:2: B DS A   ADDRESS OF ENTRY TABLE"])

if __name__ == "__main__":
    unittest.main()
