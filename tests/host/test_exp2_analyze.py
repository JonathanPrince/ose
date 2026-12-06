"""OSE-202 host tests: the EXP-002 analysis (tests/experiments/exp2/analyze.py).
No guest; the lines and events are shaped like the driver's (saved run
20261205T170557Z-556 result.json `events`)."""
import copy
import re
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("exp2_analyze", ROOT / "tests" / "experiments" / "exp2" / "analyze.py")
an = importlib.util.module_from_spec(spec)
sys.modules["exp2_analyze"] = an
spec.loader.exec_module(an)

P = "FFFF 12.06.33 JOB   14  +EXP2 "


def probe_lines(tag, csafree, sqaleft, assigned, maxu=32):
    snaps = [P + f"SNAP i={i} try=00000000 cfree={csafree} cblk=1 cbig={csafree} csize=2109440 sqa={sqaleft} "
             f"maxu={maxu} asg={assigned}" for i in range(3)]
    return snaps + [P + f"PROBE tag={tag} csafree={csafree} sqaleft={sqaleft} assigned={assigned} maxu={maxu} good=3"]


def pev(tag, running, csafree, sqaleft, assigned, cycle=1):
    return {"tag": tag, "cycle": cycle, "running": running, "rc": "0000",
            "lines": probe_lines(tag, csafree, sqaleft, assigned)}


def events(n=3, leak=0, sqa_leak=0, asid_left=0, how="STOP", end_ok=True):
    starts = [{"k": i + 1, "cycle": 1, "cmd": f"S OSEXP2.X{i + 1:03d}", "t_sent": 100.0 + i, "t_up": 100.5 + i,
               "stc": 200 + i, "asid": f"{0x20 + i:04X}", "jobname": "OSEXP2", "failed": False,
               "line": f"FFFF 12.06.35 STC  {200 + i}  +EXP2 UP asid={0x20 + i:04X} tod=E3AF64C93AD05000"}
              for i in range(n)]
    starts.append({"k": n + 1, "cycle": 1, "cmd": f"S OSEXP2.X{n + 1:03d}", "t_sent": 200.0, "t_up": None,
                   "stc": None, "failed": True, "lines": [f"0000 12.06.44           S OSEXP2.X{n + 1:03d}",
                                                          "0000 12.06.44           IEE328I S        COMMAND ABORTED"]})
    stops = [{"stc": 200 + i, "cycle": 1, "cmd": f"P X{i + 1:03d}", "t_sent": 300.0 + i, "t_end": 300.2 + i,
              "t_ended": (301.0 + i) if end_ok else None, "how": how, "tried": [f"P X{i + 1:03d}"]}
             for i in range(n)]
    probes = [pev("BASE", 0, 1_000_000, 100_000, 20),
              pev(f"N{n}", n, 1_000_000 - 3000 * n, 100_000 - 2000 * n, 20 + n),
              pev("END0", 0, 1_000_000 - leak, 100_000 - sqa_leak, 20 + asid_left)]
    return {"probes": probes, "starts": starts, "stops": stops}


def console(e):
    """The console the driver would have saved for these events (R202-7)."""
    out = []
    asid = {s["stc"]: s.get("asid") for s in e["starts"] if not s.get("failed")}
    for c in sorted({s["cycle"] for s in e["starts"]}):
        for s in (s for s in e["starts"] if s["cycle"] == c):
            if s.get("failed"):
                out += s["lines"]
                continue
            out += [f"0000 12.06.35           {s['cmd']}", f"4000 12.06.35 STC  {s['stc']}  $HASP373 OSEXP2   STARTED",
                    s["line"]]
        for s in (s for s in e["stops"] if s["cycle"] == c):
            out += [f"0000 12.07.51           {t}" for t in s.get("tried") or [s["cmd"]]]
            if s.get("how"):
                out.append(f"FFFF 12.07.51 STC  {s['stc']}  +EXP2 END asid={asid.get(s['stc'])} how={s['how']}")
            if s.get("t_ended") is not None:
                out.append(f"4000 12.07.51 STC  {s['stc']}  $HASP395 OSEXP2   ENDED")
    return out


def _echo(cmd):
    return f"0000 12.07.51           {cmd}"


def _insert_before(con, before, cmd):
    """An extra echo of cmd just before the echo of `before`."""
    i = next(i for i, l in enumerate(con) if l.endswith(f"  {before}"))
    return con[:i] + [_echo(cmd)] + con[i:]


def _swap_after(con, first, second):
    """Move the EXP2 END and $HASP395 of `first`'s stop to after `second`'s echo."""
    i = con.index(_echo(first))
    j = con.index(_echo(second))
    return con[:i + 1] + con[i + 3:j + 1] + con[i + 1:i + 3] + con[j + 1:]


def run(e, con=None):
    return an.exp2(e, console(e) if con is None else con)


class TestProbe(unittest.TestCase):
    def test_checked_probe(self):
        p, why = an.checked_probe(probe_lines("BASE", 5, 6, 7), "0000", "BASE")
        self.assertEqual(why, [])
        self.assertEqual((p["csafree"], p["sqaleft"], p["assigned"], p["maxu"]), (5, 6, 7, 32))
        lines = probe_lines("BASE", 5, 6, 7)
        bad = {"RC 0008": (lines, "0008", "BASE"), "tag": (lines, "0000", "N1"),
               "two SNAPs": (lines[1:], "0000", "BASE"),
               "SNAP not read": ([lines[0].replace("try=00000000", "try=000C4000")] + lines[1:], "0000", "BASE"),
               "not the median": (lines[:3] + [lines[3].replace("csafree=5", "csafree=9")], "0000", "BASE"),
               "good=2": (lines[:3] + [lines[3].replace("good=3", "good=2")], "0000", "BASE"),
               "two PROBEs": (lines + lines[3:], "0000", "BASE"),
               "garbage field": (lines[:3] + [lines[3].replace("sqaleft=6", "sqaleft=x")], "0000", "BASE")}
        for name, args in bad.items():
            with self.subTest(name):
                self.assertIsNone(an.checked_probe(*args)[0])
        self.assertIsNone(an.probe(["EXP2 SNAP i=0 try=000C4000"]))


class TestExp2(unittest.TestCase):
    def test_valid_run(self):
        r = run(events())
        self.assertEqual(r["outcome"], "valid", r["missing"])
        self.assertTrue(r["valid"] and r["complete"])
        self.assertEqual(r["max_concurrent"], 3)
        self.assertEqual(r["latency_ms"]["median"], 500)
        self.assertEqual(r["release_ms"]["max"], 1000)
        self.assertEqual(r["steps"][0]["csa_per_as"], 3000)
        self.assertEqual(r["steps"][0]["sqa_per_as"], 2000)
        self.assertEqual(r["steps"][0]["asids_added"], 3)
        self.assertEqual(r["start_failure"]["lines"][1:], ["0000 12.06.44           IEE328I S        COMMAND ABORTED"])
        self.assertEqual(r["returned"], {"csa_not_returned": 0, "sqa_not_returned": 0, "asids_still_assigned": 0})
        self.assertIsNone(r["finding"])

    def test_within_4k_is_valid_beyond_is_finding(self):
        self.assertEqual(run(events(leak=4096))["outcome"], "valid")
        self.assertEqual(run(events(leak=-4096))["outcome"], "valid")
        for kw in ({"leak": 4097}, {"sqa_leak": 8192}, {"leak": -99_900}, {"sqa_leak": -99_900},
                   {"asid_left": 2}):
            r = run(events(**kw))
            with self.subTest(**kw):                     # R202-4: absolute differences, ASIDs
                self.assertEqual(r["outcome"], "invalid")
                self.assertTrue(r["finding"].startswith("common storage or ASIDs not returned"))

    def test_rejected_identifier_start_is_kept(self):
        """R202-9: the driver keeps the rejected identifier-form START."""
        e = events()
        e["starts"].insert(0, {"k": 0, "cycle": 1, "cmd": "S OSEXP2.X000", "t_sent": 50.0, "t_up": None,
                               "stc": None, "failed": True, "rejected": True, "lines": []})
        con = ["0000 12.06.30           S OSEXP2.X000", "0000 12.06.30           IEE305I S        COMMAND INVALID"]
        self.assertEqual(an.exp2(e, con + console(events()))["outcome"], "valid")
        r = an.exp2(e, con[:1] + console(events()))
        self.assertTrue(r["outcome"].startswith("incomplete"))
        self.assertEqual(an.exp2(events(), con + console(events()))["outcome"][:10], "incomplete")

    def test_invalid_runs(self):
        self.assertEqual(run(events(how="TIMER"))["outcome"], "invalid")
        self.assertEqual(run(events(end_ok=False))["outcome"], "invalid")

    def test_incomplete_never_an_outcome(self):
        """R202-4: each of these was 'valid' (or an outcome) before."""
        def mod(f):
            e = copy.deepcopy(events())
            f(e)
            return e

        cases = {
            "nothing at all": {"probes": [], "starts": [], "stops": []},
            "zero starts and stops": mod(lambda e: (e["starts"].clear(), e["stops"].clear())),
            "no failure point": mod(lambda e: e["starts"].pop()),
            "failure point not last": mod(lambda e: e["starts"].insert(0, e["starts"].pop())),
            "two failed starts": mod(lambda e: e["starts"].append(dict(e["starts"][-1], k=9))),
            "instance never stopped": mod(lambda e: e["stops"].pop()),
            "instance stopped twice": mod(lambda e: e["stops"].append(dict(e["stops"][0]))),
            "stop of a stranger": mod(lambda e: e["stops"].append(dict(e["stops"][0], stc=999))),
            "two instances share an ASID": mod(lambda e: e["starts"][1].update(
                asid=e["starts"][0]["asid"], line=e["starts"][1]["line"].replace("0021", "0020"))),
            "UP line of another STC": mod(lambda e: e["starts"][0].update(line=e["starts"][1]["line"])),
            "not OSEXP2": mod(lambda e: e["starts"][0].update(jobname="OTHER")),
            "no UP time": mod(lambda e: e["starts"][0].update(t_up=None)),
            "UP before the command": mod(lambda e: e["starts"][0].update(t_up=99.0)),
            "probe RC 8": mod(lambda e: e["probes"][0].update(rc="0008")),
            "probe good=2": mod(lambda e: e["probes"][1].update(lines=e["probes"][1]["lines"][:3] + [
                e["probes"][1]["lines"][3].replace("good=3", "good=2")])),
            "probe tag duplicated": mod(lambda e: e["probes"].append(copy.deepcopy(e["probes"][2]))),
            "no baseline": mod(lambda e: e["probes"].pop(0)),
            "no step probe": mod(lambda e: e["probes"].pop(1)),
            "no end probe": mod(lambda e: e["probes"].pop()),
            "series out of order": mod(lambda e: e["probes"].reverse()),
            "step probe disagrees with running": mod(lambda e: e["probes"][1].update(running=2)),
            "maxu changes": mod(lambda e: e["probes"][2].update(
                lines=[l.replace("maxu=32", "maxu=40") for l in e["probes"][2]["lines"]])),
            # review r2, R202-7: each of these was 'valid' under rework r1
            "start and stop in an unprobed cycle": mod(lambda e: (
                e["starts"].append(dict(e["starts"][0], cycle=5, stc=777)),
                e["stops"].append(dict(e["stops"][0], cycle=5, stc=777)))),
            "last step N2 with three started": mod(lambda e: e["probes"][1].update(
                tag="N2", running=2, lines=[l.replace("tag=N3", "tag=N2") for l in e["probes"][1]["lines"]])),
            "END0 says 99 running": mod(lambda e: e["probes"][2].update(running=99)),
            "failure evidence unrelated": mod(lambda e: e["starts"][-1].update(lines=["anything at all"])),
            "failure without IEE328I": mod(lambda e: e["starts"][-1].update(lines=e["starts"][-1]["lines"][:1])),
            "stop targets SOMEBODYELSE": mod(lambda e: e["stops"][0].update(cmd="P SOMEBODYELSE")),
            "stop targets another instance": mod(lambda e: e["stops"][0].update(cmd="P X002")),
            "stop how disagrees with the console": mod(lambda e: e["stops"][0].update(how="TIMER")),
            "stop ended, no $HASP395 on the console": "no-hasp",
            "stop not ended, $HASP395 on the console": mod(lambda e: e["stops"][0].update(t_ended=None)),
            "stop times out of order": mod(lambda e: e["stops"][0].update(t_end=e["stops"][0]["t_ended"] + 5)),
            "an event without a cycle": mod(lambda e: e["stops"][0].pop("cycle")),
            "UP line not on the console": mod(lambda e: e["starts"][0].update(
                line=e["starts"][0]["line"].replace("12.06.35", "12.06.36"))),
            "no console": "no-console",
            # review r3, R202-8: each of these was 'valid' under rework r2
            "no successful START echo": ("con", lambda c: [l for l in c if not re.search(r"\d\s+S OSEXP2\.X00[123]$", l)]),
            "no $HASP373": ("con", lambda c: [l for l in c if "$HASP373" not in l]),
            "stop echo duplicated": ("con", lambda c: c[:c.index("0000 12.07.51           P X001") + 1]
                                     + c[c.index("0000 12.07.51           P X001"):]),
            "START echo duplicated": ("con", lambda c: [c[0]] + c),
            "$HASP373 of another job": ("con", lambda c: [l.replace("$HASP373 OSEXP2", "$HASP373 OTHER ")
                                                          if "STC  201" in l else l for l in c]),
            "$HASP373 after UP": ("con", lambda c: [c[0], c[2], c[1]] + c[3:]),
            "echoes out of send order": mod(lambda e: e["starts"][0].update(t_sent=150.0, t_up=150.5)),
            "stop form tried but not echoed": mod(lambda e: e["stops"][0].update(tried=["P OSEXP2.X001", "P X001"])),
            # review r4, R202-9: each of these was 'valid' under rework r3
            "START spans overlap": ("con", lambda c: [c[0], c[3], c[1], c[2]] + c[4:]),
            "tried form echoed, tried absent": "tried-absent",
            "tried form echoed, not in tried": ("con", lambda c: _insert_before(c, "P X001", "P OSEXP2.X001")),
            "unrecorded rejected START": ("con", lambda c: _insert_before(c, "S OSEXP2.X002", "S OSEXP2.X999")),
            # and the rest of the ledger/span rules
            "tried absent": mod(lambda e: e["stops"][0].pop("tried")),
            "END after the next stop's echo": ("con", lambda c: _swap_after(c, "P X001", "P X002")),
            "driver send ledger differs": mod(lambda e: e.update(commands=[{"cmd": "S OSEXP2.X001", "echoed": True}])),
            "rejected START not first": mod(lambda e: e["starts"].insert(1, dict(e["starts"][0], rejected=True))),
        }
        con = console(events())
        for name, ev in cases.items():
            c = con
            if ev == "no-hasp":
                ev, c = events(), [l for l in con if "STC  200  $HASP395" not in l]
            elif ev == "no-console":
                ev, c = events(), []
            elif ev == "tried-absent":
                ev = events()
                ev["stops"][0].pop("tried")
                c = _insert_before(con, "P X001", "P OSEXP2.X001")
            elif isinstance(ev, tuple):
                ev, c = events(), ev[1](list(con))
            r = an.exp2(ev, c)
            with self.subTest(name):
                self.assertFalse(r["complete"], r["outcome"])
                self.assertTrue(r["outcome"].startswith("incomplete"))
                self.assertIsNone(r["valid"])

    def test_diagnostic_cycles_do_not_change_the_rule(self):
        e = events()
        # cycle 2 is sent after cycle 1 (the echoes bind in send order, R202-8)
        e["starts"] += [dict(s, cycle=2, stc=s["stc"] + 100, t_sent=s["t_sent"] + 1000, t_up=s["t_up"] + 1000,
                             line=s["line"].replace(f"STC  {s['stc']}", f"STC  {s['stc'] + 100}"))
                        for s in e["starts"] if not s.get("failed")]
        e["stops"] += [dict(s, cycle=2, stc=s["stc"] + 100, how="TIMER", t_sent=s["t_sent"] + 1000,
                            t_end=s["t_end"] + 1000, t_ended=s["t_ended"] + 1000) for s in e["stops"]]
        e["probes"] += [pev("C2N3", 3, 991000, 94000, 23, cycle=2), pev("C2END0", 0, 1_000_000, 91808, 20, cycle=2)]
        r = run(e)
        self.assertEqual(r["outcome"], "valid", r["missing"])          # cycle 2's TIMER end is not the design's
        self.assertEqual(r["max_concurrent"], 3)
        self.assertEqual(r["diagnostic_cycles"], [{"cycle": 2, "started": 3, "complete": True, "peak_running": 3,
                                                   "sqa_used_at_peak": 6000, "csa_not_returned": 0,
                                                   "sqa_not_returned": 8192, "asids_still_assigned": 0}])
        f = copy.deepcopy(e)
        e["probes"].pop()                                                # no end probe in cycle 2
        r = run(e)
        self.assertEqual(r["outcome"], "valid")
        self.assertFalse(r["diagnostic_cycles"][0]["complete"])
        self.assertTrue(r["diagnostic_missing"])
        # R202-7: a diagnostic cycle that started fewer than cycle 1 is not complete
        f["starts"].pop()
        f["stops"].pop()
        f["probes"][-2:] = [pev("C2N2", 2, 991000, 94000, 22, cycle=2), pev("C2END0", 0, 1_000_000, 91808, 20, cycle=2)]
        r = run(f)
        self.assertEqual(r["outcome"], "valid")
        self.assertFalse(r["diagnostic_cycles"][0]["complete"])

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
