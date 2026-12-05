"""OSE-202 host tests: the EXP-002 analysis (tests/experiments/exp2/analyze.py).
No guest; the lines and events are shaped like the driver's."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("exp2_analyze", ROOT / "tests" / "experiments" / "exp2" / "analyze.py")
an = importlib.util.module_from_spec(spec)
sys.modules["exp2_analyze"] = an
spec.loader.exec_module(an)


def pr(tag, csafree, sqaleft, assigned, maxu=32):
    line = (f"FFFF 10.00.00 JOB   12  +EXP2 PROBE tag={tag} csafree={csafree} sqaleft={sqaleft} "
            f"assigned={assigned} maxu={maxu} good=3")
    return an.probe(["FFFF 10.00.00 JOB   12  +EXP2 SNAP i=0 try=00000000 cfree=1", line])


def events(n=3, leak=0, fail=True, how="STOP", end_ok=True):
    starts = [{"k": i + 1, "cmd": f"S OSEXP2.X{i + 1:03d}", "t_sent": 100.0 + i, "t_up": 100.5 + i,
               "stc": 200 + i, "asid": f"{0x20 + i:04X}", "failed": False} for i in range(n)]
    if fail:
        starts.append({"k": n + 1, "cmd": f"S OSEXP2.X{n + 1:03d}", "t_sent": 200.0, "t_up": None,
                       "stc": None, "failed": True, "lines": ["IEA602I ADDRESS SPACE CREATE FAILED"]})
    stops = [{"stc": 200 + i, "cmd": f"P X{i + 1:03d}", "t_sent": 300.0 + i, "t_end": 300.2 + i,
              "t_ended": (301.0 + i) if end_ok else None, "how": how} for i in range(n)]
    probes = [{"tag": "BASE", "running": 0, "probe": pr("BASE", 1_000_000, 100_000, 20)},
              {"tag": f"N{n}", "running": n, "probe": pr(f"N{n}", 1_000_000 - 3000 * n, 100_000 - 2000 * n, 20 + n)},
              {"tag": "END0", "running": n, "probe": pr("END0", 1_000_000 - leak, 100_000, 20)}]
    return {"probes": probes, "starts": starts, "stops": stops}


class TestExp2(unittest.TestCase):
    def test_probe_parse(self):
        p = pr("BASE", 5, 6, 7)
        self.assertEqual((p["tag"], p["csafree"], p["sqaleft"], p["assigned"], p["maxu"]), ("BASE", 5, 6, 7, 32))
        self.assertIsNone(an.probe(["EXP2 SNAP i=0 try=000C4000"]))

    def test_valid_run(self):
        r = an.exp2(events())
        self.assertTrue(r["valid"], r["problems"])
        self.assertEqual(r["max_concurrent"], 3)
        self.assertEqual(r["latency_ms"]["median"], 500)
        self.assertEqual(r["release_ms"]["max"], 1000)
        self.assertEqual(r["steps"][0]["csa_per_as"], 3000)
        self.assertEqual(r["steps"][0]["sqa_per_as"], 2000)
        self.assertEqual(r["steps"][0]["asids_added"], 3)
        self.assertEqual(r["start_failure"]["lines"], ["IEA602I ADDRESS SPACE CREATE FAILED"])
        self.assertEqual(r["returned"], {"csa_not_returned": 0, "sqa_not_returned": 0, "asids_still_assigned": 0})
        self.assertIsNone(r["finding"])

    def test_within_4k_is_valid_beyond_is_finding(self):
        self.assertTrue(an.exp2(events(leak=4096))["valid"])
        r = an.exp2(events(leak=4097))
        self.assertFalse(r["valid"])
        self.assertTrue(r["finding"].startswith("common storage not returned"))

    def test_invalid_runs(self):
        self.assertFalse(an.exp2(events(how="TIMER"))["valid"])
        self.assertFalse(an.exp2(events(end_ok=False))["valid"])
        e = events()
        e["stops"].pop()
        self.assertIn("never stopped", " ".join(an.exp2(e)["problems"]))
        e = events()
        e["starts"][0]["t_up"] = None
        self.assertFalse(an.exp2(e)["valid"])
        self.assertFalse(an.exp2({"probes": [], "starts": [], "stops": []})["valid"])

    def test_diagnostic_cycles_do_not_change_the_rule(self):
        e = events()
        e["starts"] += [dict(s, cycle=2, stc=s["stc"] + 100) for s in e["starts"] if not s.get("failed")]
        e["stops"] += [dict(s, cycle=2, stc=s["stc"] + 100, how="TIMER") for s in e["stops"]]
        e["probes"] += [{"tag": "C2N3", "cycle": 2, "running": 3, "probe": pr("C2N3", 991000, 94000, 23)},
                        {"tag": "C2END0", "cycle": 2, "running": 0, "probe": pr("C2END0", 1_000_000, 91808, 20)}]
        r = an.exp2(e)
        self.assertTrue(r["valid"], r["problems"])          # cycle 2's TIMER end is not the design's
        self.assertEqual(r["max_concurrent"], 3)
        self.assertEqual(r["diagnostic_cycles"], [{"cycle": 2, "started": 3, "peak_running": 3,
                                                   "sqa_used_at_peak": 6000, "csa_not_returned": 0,
                                                   "sqa_not_returned": 8192, "asids_still_assigned": 0}])

    def test_listds_members(self):
        text = "\n".join(["./ ADD NAME=OSEXP2", "  OSEXP2", "  LISTDS 'SYS2.PROCLIB' MEMBERS", "SYS2.PROCLIB",
                          "--VOLUMES--", "  MVS000", "--MEMBERS--", "  ACEAUTH", "  ZTIMER", "END", "",
                          "  OSEXP2"])
        self.assertEqual(an.listds_members(text, "SYS2.PROCLIB"), ["ACEAUTH", "ZTIMER"])
        self.assertIsNone(an.listds_members(text, "SYS2.LINKLIB"))
        two = text + "\n  LISTDS 'SYS2.PROCLIB' MEMBERS\n--MEMBERS--\n  OSEXP2\nEND"
        self.assertEqual(an.listds_members(two, "SYS2.PROCLIB"), ["OSEXP2"])    # the last listing counts

    def test_percentile(self):
        self.assertEqual(an._pct([1, 2, 3, 4], 50), 2)
        self.assertEqual(an._pct(list(range(1, 101)), 95), 95)
        self.assertEqual(an._pct([7], 95), 7)


if __name__ == "__main__":
    unittest.main()
