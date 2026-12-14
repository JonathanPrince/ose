"""OSE-210 host tests: the full-screen guest driver's oracle
(tests/guest/tty/fs_guest.py), review r5 R210-13.

Every required check belongs to one session (or to the run itself), so a
run of some sessions enforces exactly that session's checks, and a missing,
false or unmeasured result fails it. Nothing here touches a guest.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _driver():
    spec = importlib.util.spec_from_file_location("fs_guest", ROOT / "tests" / "guest" / "tty" / "fs_guest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = _driver()

    def all_true(self, sessions):
        wanted, _ = self.g.judge({}, sessions)
        return {k: True for k in wanted}

    def test_every_required_check_has_an_owner(self):
        self.assertEqual(set(self.g.REQUIRED) - set(self.g._OWNER), set())
        self.assertEqual(set(self.g._OWNER) - set(self.g.REQUIRED), set())
        sessions = {name for name, _fn in self.g.SESSIONS}
        for k, owner in self.g._OWNER.items():
            self.assertTrue(owner == "" or owner in sessions, f"{k}: owner {owner!r} is not a session")

    def test_new_checks_bound_to_their_sessions(self):
        self.assertEqual(self.g._OWNER["r9_settle"], "g")
        self.assertEqual(self.g._OWNER["h_s6"], "h")
        self.assertIn("h_s6", self.g.REQUIRED)

    def test_focused_g_run_enforces_r9_settle(self):
        wanted, failed = self.g.judge({"deploy": True, "shutdown_clean": True}, "g")
        self.assertIn("r9_settle", wanted)
        self.assertEqual(failed, ["r9_settle"])                     # missing
        checks = self.all_true("g")
        self.assertEqual(self.g.judge(checks, "g")[1], [])
        checks["r9_settle"] = False
        self.assertEqual(self.g.judge(checks, "g")[1], ["r9_settle"])
        self.assertNotIn("s1_layout", wanted)                       # a's checks not wanted

    def test_h_s6_fails_the_run_when_missing_false_or_unmeasured(self):
        for value in (None, False, "absent"):
            checks = self.all_true("h")
            if value == "absent":
                del checks["h_s6"]
            else:
                checks["h_s6"] = value
            self.assertEqual(self.g.judge(checks, "h")[1], ["h_s6"], value)

    def test_default_run_wants_g_and_h(self):
        default = "gabcdefh"
        wanted, _ = self.g.judge({}, default)
        self.assertEqual(set(wanted), set(self.g.REQUIRED))
        checks = self.all_true(default)
        self.assertEqual(self.g.judge(checks, default)[1], [])
        for k in ("r9_settle", "h_s6"):
            c = dict(checks)
            c[k] = False
            self.assertEqual(self.g.judge(c, default)[1], [k])

    def test_partial_run_without_h_does_not_want_h_s6(self):
        wanted, _ = self.g.judge({}, "a")
        self.assertNotIn("h_s6", wanted)
        self.assertNotIn("r9_settle", wanted)
        self.assertIn("s9_intr", wanted)

    def test_measured_record_kept(self):
        self.assertIn("h_s6_pct", self.g.MEASURED)
        self.assertNotIn("h_s6", self.g.MEASURED)

    def test_default_sessions_in_driver_and_wrapper(self):
        src = (ROOT / "tests" / "guest" / "tty" / "fs_guest.py").read_text(encoding="utf-8")
        self.assertIn('default="gabcdefh"', src)
        run = (ROOT / "tests" / "guest" / "tty" / "fs_run.sh").read_text(encoding="utf-8")
        self.assertIn("FS_SESSIONS=${FS_SESSIONS:-gabcdefh}", run)


if __name__ == "__main__":
    unittest.main()
