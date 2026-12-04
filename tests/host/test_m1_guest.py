"""OSE-105 host tests for the M1 guest driver's oracle (no guest, no Docker).

Review R105-1: the no-UFSD-ABEND check must not drop a UFSD symptom dump
because a deliberate U0042 appears nearby. Fixture lines marked "run 2" are
copied from the console of run 20261203T144044Z-1071 (phase 1 mvslog.txt);
the others are the ABEND forms named by OSE-006 (UFSD098E observed there)
or built in the MVS message formats.
"""
import hashlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("m1_guest", ROOT / "tests" / "guest" / "m1" / "m1_guest.py")
m1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m1)

# run 2: UFSD start, a session count, P UFSD (normal shutdown)
NORMAL = [
    "FFFF  9.41.20 STC  149  UFSD000I UFSD 1.5.2 (1A63BF5) STARTING",
    "FFFF  9.41.20 STC  149  UFSD007I AUTHORIZED BY SVC (MODULE KEY 8)",
    "FFFF  9.41.20 STC  149  UFSD060I MOUNTED UFSD.SCRATCH ON /tmp (RW)",
    "FFFF  9.41.20 STC  149  UFSD001I UFSD 1.5.2 READY -- 6 DISKS, 78K CSA, 64 SESSIONS, 256 FILES",
    "FFFF  9.42.27 STC  149  UFSD050I ACTIVE SESSIONS: 0",
    "FFFF  9.45.01 STC  149  UFSD070I FREE BLOCK SCAN: FOUND 51 BLOCKS (CACHE REFILLED TO 51)",
    "FFFF  9.45.49 STC  149  UFSD098I UFSD SHUTTING DOWN",
    "FFFF  9.45.49 STC  149  UFSD131I SUPERBLOCK WRITTEN FOR DSN=UFSD.SCRATCH",
    "FFFF  9.45.49 STC  149  UFSD046I SESSION TABLE FREED",
    "FFFF  9.45.49 STC  149  UFSD099I UFSD SHUTDOWN COMPLETE",
]
UFSD_DUMP = "0000  9.43.10           IEA995I SYMPTOM DUMP OUTPUT"
UFSD_SYSTEM = "0000  9.43.10           SYSTEM COMPLETION CODE=0C4"
UFSD_JOB = "0000  9.43.10           IEF450I UFSD UFSD - ABEND S0C4 U0000"
UFSD_INTERCEPT = "FFFF  9.43.10 STC  149  UFSD098E ABEND INTERCEPTED -- EMERGENCY SHUTDOWN"
ABENDT_U0042 = "0000  9.43.12           USER COMPLETION CODE=0042"


class TestUfsdAbends(unittest.TestCase):
    def test_normal_run_has_none(self):
        self.assertEqual(m1.ufsd_abends(NORMAL), [])

    def test_near_collision_is_not_hidden(self):
        # the reviewer's replay: a UFSD dump, other lines, then a U0042
        window = NORMAL[:4] + [UFSD_DUMP, UFSD_SYSTEM, NORMAL[4], ABENDT_U0042,
                               "ABENDT ENDED BY ABEND U0042"]
        self.assertEqual(m1.ufsd_abends(window), [UFSD_DUMP])

    def test_dump_right_before_u0042_still_counts(self):
        # fail closed: no exemption even when the next line is the U0042
        self.assertEqual(m1.ufsd_abends([UFSD_DUMP, ABENDT_U0042]), [UFSD_DUMP])

    def test_ufsd_abend_forms_count(self):
        for line in (UFSD_JOB, UFSD_INTERCEPT, UFSD_DUMP):
            with self.subTest(line=line):
                self.assertEqual(m1.ufsd_abends(NORMAL + [line]), [line])

    def test_u0042_alone_is_not_a_ufsd_abend(self):
        self.assertEqual(m1.ufsd_abends(NORMAL + [ABENDT_U0042]), [])


# hardcopy lines from run 4 (20261204T092010Z-40) phase 1 mvslog.txt
ECHO_PRT1 = "0000  4.21.06           $S PRT1"
ECHO_START = "0000  4.21.08           S UFSD"
TAKEN = "0200  4.21.08 STC  149  $HASP100 UFSD     ON STCINRDR"
READY = "FFFF  4.21.09 STC  149  UFSD001I UFSD 1.5.2 READY -- 6 DISKS, 78K CSA, 64 SESSIONS, 256 FILES"


class FakeClock:
    """Replaces omvs_guest's time module so console_new's waits take no real time."""
    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


class FakeHerc:
    """h.console grows by script: {command: [(seconds after it is sent, line)]}.
    A command with no entry is lost (run 3: MVS never logged it)."""
    def __init__(self, clock, script):
        self.clock, self.script = clock, script
        self.console, self.sent, self.pending = [], [], []

    def send(self, cmd):
        self.sent.append(cmd)
        for dt, line in self.script.get(cmd, []):
            self.pending.append((self.clock.now + dt, line))

    def _poll(self):
        due = sorted(x for x in self.pending if x[0] <= self.clock.now)
        self.pending = [x for x in self.pending if x[0] > self.clock.now]
        self.console += [line for _t, line in due]


class TestEcho(unittest.TestCase):
    def test_mvs_echo_matches(self):
        self.assertRegex(ECHO_START, m1.echo_rx("S UFSD"))
        self.assertRegex(ECHO_PRT1, m1.echo_rx("$S PRT1"))

    def test_other_lines_do_not(self):
        for line in (TAKEN, READY, "0000  4.14.27           $HASP000 OK",
                     "0000  4.21.08           S UFSDX", ECHO_PRT1):
            with self.subTest(line=line):
                self.assertNotRegex(line, m1.echo_rx("S UFSD"))


class TestStartControlFlow(unittest.TestCase):
    """Review R105-3: S UFSD is sent at most once, whatever the console does."""
    def setUp(self):
        self.clock = FakeClock()
        self._time = m1.og.time
        m1.og.time = self.clock

    def tearDown(self):
        m1.og.time = self._time

    def start(self, script):
        h = FakeHerc(self.clock, script)
        checks, data = {}, {}
        m1.ufsd_start(h, checks, data, "ufsd_start")
        return h, checks, data

    def test_prompt_start(self):
        h, checks, data = self.start({"/S UFSD": [(0, ECHO_START), (0, TAKEN), (1, READY)]})
        self.assertEqual(h.sent, ["/S UFSD"])
        self.assertIs(checks["c_ufsd_up"], True)
        self.assertEqual(data["ufsd_start"], READY)

    def test_delayed_acknowledgement_and_ready(self):
        # the reviewer's case: nothing for 100 s (past the old 60 s probe), then taken
        h, checks, _ = self.start({"/S UFSD": [(100, ECHO_START), (100, TAKEN), (101, READY)]})
        self.assertEqual(h.sent, ["/S UFSD"])
        self.assertIs(checks["c_ufsd_up"], True)

    def test_lost_command_fails_closed_without_resend(self):
        # run 3: no echo, no start; the old code sent S UFSD a second time
        h, checks, data = self.start({})
        self.assertEqual(h.sent, ["/S UFSD"])
        self.assertIs(checks["c_ufsd_up"], False)
        self.assertIn("not seen", data["ufsd_start"])
        self.assertEqual(data["ufsd_start_sent"], 1)

    def test_echoed_but_no_ready_fails_closed_without_resend(self):
        h, checks, data = self.start({"/S UFSD": [(0, ECHO_START)]})
        self.assertEqual(h.sent, ["/S UFSD"])
        self.assertIs(checks["c_ufsd_up"], False)
        self.assertIn("echo of S UFSD seen", data["ufsd_start"])

    def test_ready_after_timeout_is_not_resent(self):
        h, checks, _ = self.start({"/S UFSD": [(0, ECHO_START), (300, READY)]})
        self.clock.sleep(400)
        h._poll()
        self.assertEqual(h.sent, ["/S UFSD"])
        self.assertIs(checks["c_ufsd_up"], False)

    def test_ufsd_error_is_not_up(self):
        err = "FFFF  4.21.09 STC  149  UFSD002E SOMETHING FAILED"
        h, checks, data = self.start({"/S UFSD": [(0, ECHO_START), (1, err)]})
        self.assertEqual(h.sent, ["/S UFSD"])
        self.assertIs(checks["c_ufsd_up"], False)
        self.assertEqual(data["ufsd_start"], err)


class TestConsoleCmd(unittest.TestCase):
    """$S PRT1 is idempotent, so it may be resent until MVS echoes it."""
    def setUp(self):
        self.clock = FakeClock()
        self._time = m1.og.time
        m1.og.time = self.clock

    def tearDown(self):
        m1.og.time = self._time

    def test_echoed_first_time(self):
        h = FakeHerc(self.clock, {"/$S PRT1": [(0, ECHO_PRT1)]})
        self.assertEqual(m1.console_cmd(h, "$S PRT1"), 1)
        self.assertEqual(h.sent, ["/$S PRT1"])

    def test_lost_then_echoed(self):
        class Once(FakeHerc):
            def send(self, cmd):
                super().send(cmd)
                if len(self.sent) == 1:
                    self.pending.clear()       # the first entry is lost
        h = Once(self.clock, {"/$S PRT1": [(0, ECHO_PRT1)]})
        self.assertEqual(m1.console_cmd(h, "$S PRT1"), 2)
        self.assertEqual(h.sent, ["/$S PRT1", "/$S PRT1"])

    def test_never_echoed_raises(self):
        h = FakeHerc(self.clock, {})
        with self.assertRaises(TimeoutError):
            m1.console_cmd(h, "$S PRT1")
        self.assertEqual(h.sent, ["/$S PRT1"] * 3)


class TestVerdict(unittest.TestCase):
    def test_all_true_passes(self):
        for phase in (1, 2):
            ok, missing, failed = m1.verdict(phase, {k: True for k in m1.REQUIRED[phase]})
            self.assertEqual((ok, missing, failed), (True, [], []))

    def test_missing_and_false_fail(self):
        checks = {k: True for k in m1.REQUIRED[1]}
        del checks["m1_disk_full_reported"]
        checks["m1_no_ufsd_abend"] = False
        ok, missing, failed = m1.verdict(1, checks)
        self.assertFalse(ok)
        self.assertEqual(missing, ["m1_disk_full_reported"])
        self.assertEqual(failed, ["m1_no_ufsd_abend"])

    def test_only_true_counts(self):
        checks = {k: True for k in m1.REQUIRED[2]}
        checks["m1_keep_bytes_equal"] = 1          # truthy but not True
        self.assertFalse(m1.verdict(2, checks)[0])

    def test_no_ufsd_abend_is_required_in_both_phases(self):
        for phase in (1, 2):
            self.assertIn("m1_no_ufsd_abend", m1.REQUIRED[phase])


class TestPattern(unittest.TestCase):
    def test_pattern_sha_matches_run(self):
        # the value both guest runs reported for the 70 000-byte file
        self.assertEqual(m1.pattern_sha(70000),
                         "0c6c96cc20d3f906e54f1f1296e8878c1ac39262fb587cd56235c3aa9103d837")
        self.assertEqual(m1.pattern_sha(3), hashlib.sha256(b"\x00\x01\x02").hexdigest())


if __name__ == "__main__":
    unittest.main()
