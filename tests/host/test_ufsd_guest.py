"""Host tests for the OSE-006 UFSD test harness (tests/guest/ufsd/ufsdtest.py)."""
import hashlib
import importlib.util
import unittest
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


if __name__ == "__main__":
    unittest.main()
