"""Host tests for the OSE-006 UFSD test harness (tests/guest/ufsd/ufsdtest.py)."""
import hashlib
import importlib.util
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("ufsdtest", ROOT / "tests" / "guest" / "ufsd" / "ufsdtest.py")
ut = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ut)


class Patterns(unittest.TestCase):
    def test_byte_pattern_has_every_value_and_nuls(self):
        b = ut.pattern("B", 0, 512)
        self.assertEqual(set(b), set(range(256)))
        self.assertEqual(b[0], 0)
        self.assertEqual(b[256:], b[:256])

    def test_zero_and_empty(self):
        self.assertEqual(ut.pattern("Z", 0, 3), b"\0\0\0")
        self.assertEqual(ut.sha("R", 9, 0), hashlib.sha256(b"").hexdigest())

    def test_xorshift_matches_the_c_client(self):
        # values from src/utils/ufstest/ufstest.c pat_fill compiled with host gcc (OSE-006 build check)
        self.assertEqual(ut.sha("B", 0, 4096), "c8f5d0341d54d951a71b136e6e2afcb14d11ed8489a7ae126a8fee0df6ecf193")
        self.assertEqual(ut.sha("R", 7, 100000), "6580548b77c59253bf5e02913757bcf12bf9ed0b504bfe8679ae40283deeb559")
        self.assertEqual(ut.sha("Z", 0, 1000), "541b3e9daa09b20bf85fa273e5cbd3e80185aa4ec298e765db87742b70138a53")
        self.assertEqual(ut.pattern("R", 0, 8), ut.pattern("R", 1, 8))   # seed 0 counts as 1

    def test_unknown_pattern(self):
        with self.assertRaises(ValueError):
            ut.pattern("Q", 0, 1)


class Deck(unittest.TestCase):
    def test_job_shape(self):
        j = ut.ufstest_job("OSEU001A", "U", "P", "U.LIB", ["STAT /tmp"])
        lines = j.splitlines()
        self.assertTrue(lines[0].startswith("//OSEU001A JOB "))
        self.assertIn("//UFSTEST  EXEC PGM=UFSTEST,PARM='OSEU001A'", lines)
        self.assertEqual(lines[lines.index("//SYSIN    DD  *") + 1], "STAT /tmp")
        self.assertEqual(lines[-2:], ["/*", "//"])

    def test_rejects_long_or_jcl_like_commands(self):
        with self.assertRaises(ValueError):
            ut.ufstest_job("J", "U", "P", "L", ["X" * 73])
        with self.assertRaises(ValueError):
            ut.ufstest_job("J", "U", "P", "L", ["/* end"])


SPOOL = """
 IEF142I OSEU001A UFSTEST - STEP WAS EXECUTED - COND CODE 0000
 UFST RUN OSEU001A
 UFST AUTH rc=0 isauth=1
 UFST SESSION open=ok
 UFST WRITE rc=0 req=10 wr=10 calls=1 short=0 ferr=0 path=/tmp/a
 UFST SHA256 abc
 UFST READ rc=0 bytes=10 calls=2 eof=1 ferr=0 path=/tmp/a
 UFST SHA256 def
 UFST END bad=0
1UFST RUN OSEU008A
 UFST AUTH rc=0 isauth=1
 UFST SESSION open=ok
 UFST HOLD rc=0 written=100 abend=U0999 path=/tmp/h
 UFST RUN OSEU001N
 UFST AUTH rc=4 isauth=0
"""


class Parse(unittest.TestCase):
    def setUp(self):
        self.runs = ut.segments(SPOOL)

    def test_runs_keyed_by_label(self):
        self.assertEqual(sorted(self.runs), ["OSEU001A", "OSEU001N", "OSEU008A"])
        self.assertTrue(self.runs["OSEU001A"]["ended"])
        self.assertFalse(self.runs["OSEU008A"]["ended"])      # ABENDed: no END line

    def test_sha_attached_to_previous_record(self):
        w = ut.one(self.runs["OSEU001A"], "WRITE", path="/tmp/a")
        r = ut.one(self.runs["OSEU001A"], "READ")
        self.assertEqual((w["sha256"], w["wr"]), ("abc", "10"))
        self.assertEqual((r["sha256"], r["eof"]), ("def", "1"))

    def test_failed_authorization_is_still_found(self):
        a = ut.one(self.runs["OSEU001N"], "AUTH")
        self.assertEqual(a["rc"], "4")
        self.assertIsNone(ut.one(self.runs["OSEU001N"], "SESSION"))

    def test_find_filters_and_missing_run(self):
        self.assertEqual(ut.find(self.runs["OSEU001A"], "WRITE", path="/nope"), [])
        self.assertIsNone(ut.one(None, "WRITE"))



# ------------------------------------------------------------------ T007/T008 criteria (review R06-1, R06-2)
def _con(*events):
    """Console lines in the shape MVS writes them."""
    return [f"FFFF 11.17.{i:02d} JOB   26  {e}" if e.startswith("UFST") else f"0000 11.17.{i:02d}           {e}"
            for i, e in enumerate(events)]


def _ck(path, nbytes, chunks, bad=0, misplaced=0, **tags):
    d = {"op": "CHECKLOOP", "rc": "0", "bytes": str(nbytes), "chunks": str(chunks), "bad": str(bad),
         "misplaced": str(misplaced), "path": path}
    d.update({f"tag_{k}": str(v) for k, v in tags.items()})
    return d


def _loop(tag, chunks, of, rc="0", ferror="0", path="/x"):
    return {"op": "LOOP", "rc": rc, "tag": tag, "chunks": str(chunks), "of": str(of),
            "bytes": str(chunks * 512), "ferror": ferror, "path": path}


OVERLAP = _con("UFST900I LOOP A STARTED", "UFST900I LOOP B STARTED",
               "UFST901I LOOP A ENDED RC=0 CHUNKS=150", "UFST901I LOOP B ENDED RC=0 CHUNKS=150")
SERIAL = _con("UFST900I LOOP A STARTED", "UFST901I LOOP A ENDED RC=0 CHUNKS=150",
              "UFST900I LOOP B STARTED", "UFST901I LOOP B ENDED RC=0 CHUNKS=150")


class Overlap(unittest.TestCase):
    def test_overlapping_writers(self):
        self.assertTrue(ut.overlap(OVERLAP, "A", "B")[0])
        self.assertTrue(ut.overlap(OVERLAP, "B", "A")[0])

    def test_serial_writers_fail(self):
        self.assertFalse(ut.overlap(SERIAL, "A", "B")[0])

    def test_missing_event_fails(self):
        for drop in range(4):
            lines = OVERLAP[:drop] + OVERLAP[drop + 1:]
            self.assertFalse(ut.overlap(lines, "A", "B")[0], drop)
        self.assertFalse(ut.overlap([], "A", "B")[0])


def _failed(crits):
    return [(n, c) for n, ok, _, c in crits if not ok]


class LoopFile(unittest.TestCase):
    def test_intact(self):
        self.assertEqual(_failed(ut.loop_file(_ck("/s", 76800, 150, B=150), 512, 150, ("A", "B"))), [])
        self.assertEqual(_failed(ut.loop_file(_ck("/s", 76800, 150, A=70, B=80), 512, 150, ("A", "B"))), [])

    def test_torn_misplaced_or_short_is_corruption(self):
        for ck in (_ck("/s", 76800, 150, bad=1, B=149), _ck("/s", 76800, 150, misplaced=2, B=150),
                   _ck("/s", 76288, 149, B=149), _ck("/s", 76800, 150, B=149, X=1)):
            bad = _failed(ut.loop_file(ck, 512, 150, ("A", "B")))
            self.assertTrue(bad and all(c for _, c in bad), (ck, bad))

    def test_missing_or_old_format_result_fails_without_certifying(self):
        old = _ck("/s", 76800, 150, B=150)
        del old["misplaced"]
        for ck in (None, {"op": "CHECKLOOP", "rc": "28", "open": "fail"}, old):
            self.assertEqual(_failed(ut.loop_file(ck, 512, 150, ("A",))),
                             [("read-back result present and valid", False)])

    def test_writer_complete(self):
        self.assertTrue(ut.loop_complete(_loop("A", 150, 150), 150, 512))
        self.assertFalse(ut.loop_complete(_loop("A", 149, 150), 150, 512))
        self.assertFalse(ut.loop_complete(_loop("A", 150, 150, rc="-1"), 150, 512))
        self.assertFalse(ut.loop_complete(None, 150, 512))


STOP = _con("UFST900I LOOP P STARTED", "P UFSD", "UFSD099I UFSD SHUTDOWN COMPLETE",
            "UFST901I LOOP P ENDED RC=-1 CHUNKS=44")


def _stat(size, rc="0"):
    return {"op": "STAT", "rc": rc, "size": str(size), "path": "/p"}


class InterruptedWrite(unittest.TestCase):
    def run_case(self, loop=None, stat=None, ck=None, lines=STOP):
        loop = loop if loop is not None else _loop("P", 44, 600, rc="-1", ferror="-1")
        stat = stat if stat is not None else _stat(22528)
        ck = ck if ck is not None else _ck("/p", 22528, 44, P=44)
        return _failed(ut.interrupted_write(loop, stat, ck, lines, "P", "P UFSD", 512))

    def test_intact(self):
        self.assertEqual(self.run_case(), [])

    def test_one_unacknowledged_chunk_in_flight_is_allowed(self):
        self.assertEqual(self.run_case(stat=_stat(23040), ck=_ck("/p", 23040, 45, P=45)), [])

    def test_lost_acknowledged_data_is_corruption(self):
        for size, chunks in ((0, 0), (22016, 43)):
            bad = self.run_case(stat=_stat(size), ck=_ck("/p", size, chunks, P=chunks))
            self.assertIn(("every acknowledged byte retained", True), bad)

    def test_torn_or_misplaced_chunk_is_corruption(self):
        for ck in (_ck("/p", 22528, 44, bad=1, P=43), _ck("/p", 22528, 44, misplaced=1, P=44)):
            self.assertIn(("no torn or misplaced chunk", True), self.run_case(ck=ck))

    def test_stat_and_read_disagree(self):
        self.assertIn(("STAT size equals the bytes read", True), self.run_case(stat=_stat(30000)))

    def test_too_much_data(self):
        bad = self.run_case(stat=_stat(24064), ck=_ck("/p", 24064, 47, P=47))
        self.assertIn(("nothing beyond the one chunk in flight", True), bad)

    def test_missing_evidence_fails_but_is_not_corruption(self):
        for kw in ({"loop": {}}, {"ck": {"op": "CHECKLOOP", "rc": "28"}}, {"stat": _stat(0, rc="28")}):
            bad = self.run_case(**kw)
            self.assertTrue(bad and not any(c for _, c in bad), (kw, bad))

    def test_command_must_fall_inside_the_write(self):
        before = _con("P UFSD", "UFST900I LOOP P STARTED", "UFST901I LOOP P ENDED RC=0 CHUNKS=600")
        after = _con("UFST900I LOOP P STARTED", "UFST901I LOOP P ENDED RC=0 CHUNKS=600", "P UFSD")
        for lines in (before, after, [], STOP[1:]):
            self.assertIn(("P UFSD reached MVS while writer P was active", False), self.run_case(lines=lines))

    def test_drained_write_may_complete(self):
        """A server that finishes the work before stopping is not a failure."""
        full = _loop("P", 600, 600)
        self.assertEqual(self.run_case(loop=full, stat=_stat(307200), ck=_ck("/p", 307200, 600, P=600)), [])


# ------------------------------------------------------------------ the driver's t007/t008 on a fake guest
def _driver():
    spec = importlib.util.spec_from_file_location("ufsd_guest", ROOT / "tests" / "guest" / "ufsd" / "ufsd_guest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _job(name, *records):
    return {"job": name, "ended": "ENDED", "step_rcs": [("UFSTEST", "0000")], "failures": [], "console": [],
            "run": {"records": list(records), "ended": True}}


class FakeGuest:
    """Answers t007/t008 with canned job results and console lines."""
    def __init__(self, jobs, console):
        self.jobs, self.lines, self.cancelled = jobs, console, []

    def command(self, *a, **k):
        return []

    def job(self, name, user, cmds, wait=True, timeout=900):
        return name if not wait else self.jobs.get(name, _job(name))

    def collect(self, name, mark, timeout=900):
        return self.jobs[name]

    def console_since(self, mark, pattern=None):
        import re
        return [l for l in self.lines if re.search(pattern, l)] if pattern else list(self.lines)

    def wait_from(self, *a):
        return ""

    def start_ufsd(self):
        return "UFSD001I UFSD 1.5.2 READY", []

    def stop_ufsd(self):
        return "UFSD099I UFSD SHUTDOWN COMPLETE", []

    def send(self, cmd):
        return 0

    def mark(self):
        return 0


class Drivers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = _driver()

    def t007(self, console, s_dat=None):
        D = self.d.D
        jobs = {j: _job(j, _loop(tag, 150, 150, path=p)) for j, tag, p in (
            ("OSEU007A", "A", f"{D}/t007/s.dat"), ("OSEU007B", "B", f"{D}/t007/s.dat"),
            ("OSEU007C", "C", f"{D}/t007/a.dat"), ("OSEU007D", "D", f"{D}/t007/b.dat"))}
        jobs["OSEU007R"] = _job("OSEU007R", s_dat or _ck(f"{D}/t007/s.dat", 76800, 150, B=150),
                                _ck(f"{D}/t007/a.dat", 76800, 150, C=150), _ck(f"{D}/t007/b.dat", 76800, 150, D=150))
        t = self.d.Test("T007", "t")
        with unittest.mock.patch.object(self.d.time, "sleep", lambda _: None):
            self.d.t007(FakeGuest(jobs, console), t)
        return t

    def test_t007_intact_passes(self):
        cd = [l.replace("LOOP A", "LOOP C").replace("LOOP B", "LOOP D") for l in OVERLAP]
        t = self.t007(OVERLAP + cd)
        self.assertEqual((t.outcome(), t.corrupt), ("PASS", []), [c for c in t.checks if not c["ok"]])

    def test_t007_serial_fails(self):
        cd = [l.replace("LOOP A", "LOOP C").replace("LOOP B", "LOOP D") for l in SERIAL]
        self.assertEqual(self.t007(SERIAL + cd).outcome(), "FAIL")

    def test_t007_torn_same_file_fails_and_taints(self):
        cd = [l.replace("LOOP A", "LOOP C").replace("LOOP B", "LOOP D") for l in OVERLAP]
        t = self.t007(OVERLAP + cd, s_dat=_ck(f"{self.d.D}/t007/s.dat", 76800, 150, bad=1, B=149))
        self.assertEqual(t.outcome(), "FAIL")
        self.assertTrue(t.corrupt)

    def t008(self, stop_ck=None, cancel_ck=None, console=None):
        D = self.d.D
        sha = self.d.HOLD_SHA256
        jobs = {
            "OSEU008A": dict(_job("OSEU008A"), failures=["IEF450I OSEU008A UFSTEST - ABEND S000 U0999"],
                             console=["UFST902I HOLD RC=0 WRITTEN=100 ABENDING WITH FILE OPEN"]),
            "OSEU008B": _job("OSEU008B", {"op": "STAT", "rc": "0", "size": "100"},
                             {"op": "READ", "rc": "0", "bytes": "100", "sha256": sha},
                             {"op": "WRITE", "rc": "0", "wr": "3000", "path": f"{D}/t008/hold.dat",
                              "sha256": ut.sha("R", 8008, 3000)},
                             {"op": "READ", "rc": "0", "bytes": "3000"}),
            "OSEU008C": _job("OSEU008C", _loop("P", 44, 600, rc="-1", ferror="-1")),
            "OSEU008D": _job("OSEU008D", _stat(22528), stop_ck or _ck(f"{D}/t008/stop.dat", 22528, 44, P=44)),
            "OSEU008E": _job("OSEU008E", _loop("Q", 43, 600, rc="-1", ferror="-1")),
            "OSEU008F": _job("OSEU008F", _stat(22016), cancel_ck or _ck(f"{D}/t008/cancel.dat", 22016, 43, Q=43),
                             {"op": "READ", "rc": "0", "bytes": "150000", "path": f"{D}/t003/p1.dat",
                              "sha256": ut.sha("R", 3003, 150000)}),
        }
        if console is None:
            console = STOP + _con("UFST900I LOOP Q STARTED", "C UFSD", "UFSD098E ABEND INTERCEPTED",
                                  "UFST901I LOOP Q ENDED RC=-1 CHUNKS=43")
        t = self.d.Test("T008", "t")
        with unittest.mock.patch.object(self.d.time, "sleep", lambda _: None):
            self.d.t008(FakeGuest(jobs, console), t)
        return t

    def test_t008_intact_passes(self):
        t = self.t008()
        self.assertEqual((t.outcome(), t.corrupt), ("PASS", []), [c for c in t.checks if not c["ok"]])

    def test_t008_empty_stop_file_fails_and_taints(self):
        t = self.t008(stop_ck=_ck(f"{self.d.D}/t008/stop.dat", 0, 0))
        self.assertEqual(t.outcome(), "FAIL")
        self.assertTrue(any("P UFSD" in c for c in t.corrupt), t.corrupt)

    def test_t008_torn_cancel_file_fails_and_taints(self):
        t = self.t008(cancel_ck=_ck(f"{self.d.D}/t008/cancel.dat", 22016, 43, bad=1, Q=42))
        self.assertEqual(t.outcome(), "FAIL")
        self.assertTrue(any("C UFSD" in c for c in t.corrupt), t.corrupt)

    def test_t008_without_console_evidence_fails(self):
        self.assertEqual(self.t008(console=[]).outcome(), "FAIL")


if __name__ == "__main__":
    unittest.main()
