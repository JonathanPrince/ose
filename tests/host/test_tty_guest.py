"""OSE-208 host tests: the guest driver's oracles (tests/guest/tty/tty_guest.py).

The driver's D1 script must state the design note's D1 table (§2) in EBCDIC,
and its probe parser must accept exactly the closed and background results
the design gives (§5, §7). Nothing here touches a guest.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _driver():
    spec = importlib.util.spec_from_file_location("tty_guest", ROOT / "tests" / "guest" / "tty" / "tty_guest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class D1Script(unittest.TestCase):
    def test_ebcdic(self):
        g = _driver()
        self.assertEqual(g.ebc("abc"), "818283")
        self.assertEqual(g.ebc(g.CENT), "4A")           # cp037 cent sign, OTFD_ESC
        self.assertEqual(g.ebc("d"), "84")
        self.assertEqual(g.ebc("D"), "C4")

    def test_script_is_the_design_table(self):
        g = _driver()
        c, abc, n = g.CENT, g.ebc("abc"), g.ebc("n") + g.NL
        rows = {t: r for t, r in g.D1_SCRIPT}
        self.assertEqual(rows["abc"], [(1, 4, abc + "15")])
        self.assertEqual(rows[c + "d"], [(2, 0, ""), (3, 1, "15")])          # EOF, then the newline
        self.assertEqual(rows[c + "d" + c], [(4, 0, "")])                   # EOF alone
        self.assertEqual(rows["abc" + c + "d"], [(6, 3, abc), (7, 1, "15")])
        self.assertEqual(rows["abc" + c + "d" + c], [(8, 3, abc)])
        self.assertEqual(rows["abc" + c], [(10, 3, abc)])
        self.assertEqual(rows[c], [])                                       # nothing: next TGET
        # after each EOF-alone or newline-suppressed row, the next read needs a new line
        order = [t for t, _ in g.D1_SCRIPT]
        for t in (c + "d" + c, "abc" + c + "d" + c, "abc" + c):
            self.assertEqual(order[order.index(t) + 1], "n")
        reads = [i for _, r in g.D1_SCRIPT for i, _, _ in r] + [i for _, i in g.B1_SCRIPT]
        self.assertEqual(reads, list(range(1, g.D1_READS + 1)))


class Probe(unittest.TestCase):
    LINE = "TTYT PROBE R0={} E0={} W1={} E1={} TTY0={} ET0={} TTY1={} M0={}"

    def test_closed(self):
        g = _driver()
        p = g.probe_dict(self.LINE.format(-1, "EBADF", -1, "EBADF", 0, "EBADF", 0, 0))
        self.assertTrue(g.closed_probe(p))
        for bad in (self.LINE.format(0, "0", -1, "EBADF", 0, "EBADF", 0, 0),
                    self.LINE.format(-1, "EBADF", 6, "0", 0, "EBADF", 1, 0),
                    self.LINE.format(-1, "EBADF", -1, "EBADF", 0, "ENOTTY", 0, 0)):
            self.assertFalse(g.closed_probe(g.probe_dict(bad)), bad)
        self.assertIsNone(g.probe_dict("nothing"))
        self.assertFalse(g.closed_probe(None))

    def test_background_mode_is_s_ifchr(self):
        # 020000 | 0600, printed in octal by TTYT
        self.assertEqual(oct(0o20000 | 0o600)[2:], "20600")

    def test_required_names_hypotheses_apart(self):
        g = _driver()
        self.assertFalse(set(g.REQUIRED) & set(g.MEASURED))
        for h in ("h_t1", "h_t2", "h_t3", "h_t4", "h_t5", "h_t6", "h_t7"):
            self.assertIn(h, g.MEASURED)


class Oracle(unittest.TestCase):
    """Regressions from guest run 20261212T184011Z-1897 (driver bugs)."""
    SCREEN = "_fg 'ttyt mix'\n OMVST FG 8\n P1\n W1\n TTYT MIX DONE\n [8] exit status 0\n $"

    def test_field_anchors_are_per_line(self):
        g = _driver()
        self.assertEqual(g.field(self.SCREEN, r"^\s*\[8\] ([^\n]*)$"), "exit status 0")

    def test_drain_text_uses_text_shown_before_the_end(self):
        g = _driver()
        g._ENDED[0] = self.SCREEN

        class NoFlush:
            def flush(self, *a, **k):
                raise AssertionError("flush must not run when want is already shown")
        old, g.ig = g.ig, NoFlush()
        try:
            self.assertEqual(g.drain_text(None, "x", r"^\s*P1\s*$"), self.SCREEN)
        finally:
            g.ig = old

    def test_forced_pstatus_pattern(self):
        g = _driver()
        ps = (" OMVST PS1 CH=0 RUN=0 ABN=1 PID=12 DRC=0\n"
              " OMVST PS2 LATCH=0 WHY=0 IDRC=0 IDS=0 COMP=13E000\n")
        self.assertEqual(g.field(ps, g.FORCED_PS), ("0", "0", "13E000"))

    def test_ttyt_mode_is_case_insensitive(self):
        src = (ROOT / "tests" / "guest" / "tty" / "ttyt.c").read_text(encoding="utf-8")
        self.assertIn("tolower((unsigned char)a[i])", src)


if __name__ == "__main__":
    unittest.main()
