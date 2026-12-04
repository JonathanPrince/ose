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


class TestUfsdTaken(unittest.TestCase):
    # run 2 phase 2: the three lines a taken S UFSD produces
    def test_start_lines(self):
        for line in ("0200  9.47.39 STC  160  $HASP100 UFSD     ON STCINRDR",
                     "4000  9.47.39 STC  160  IEF403I UFSD - STARTED - TIME=09.47.39",
                     "FFFF  9.47.39 STC  160  UFSD000I UFSD 1.5.2 (1A63BF5) STARTING"):
            with self.subTest(line=line):
                self.assertRegex(line, m1.UFSD_TAKEN)

    def test_echo_alone_is_not_taken(self):
        # run 3 phase 2: only $HASP000 OK (for $S PRT1) followed the command
        for line in ("0000  4.14.27           S UFSD", "0000  4.14.27           $HASP000 OK"):
            with self.subTest(line=line):
                self.assertNotRegex(line, m1.UFSD_TAKEN)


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
