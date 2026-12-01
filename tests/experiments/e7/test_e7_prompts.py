"""Host-only tests for EXP-007 operator-prompt handling (review R08-E7-1).

Run: python -I -m unittest discover -s tests/experiments/e7 -p "test_*.py"
"""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("prompts", Path(__file__).resolve().parent / "prompts.py")
prompts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prompts)

P00 = "8000 13.54.44 JOB   14 *00 IEF166D REPLY Y/N TO EXECUTE/SUPPRESS COMMAND"
P01 = "8000 13.55.53 JOB   17 *01 IEF166D REPLY Y/N TO EXECUTE/SUPPRESS COMMAND"
P00_AGAIN = "8000 14.10.00 JOB   21 *00 IEF166D REPLY Y/N TO EXECUTE/SUPPRESS COMMAND"


class NewPrompts(unittest.TestCase):
    def test_each_occurrence_once(self):
        console = ["x", P00, "0000 13.54.46           R 00,N", P01]
        got = prompts.new_prompts(console, 0, set())
        self.assertEqual([(i, r) for i, r, _ in got], [(1, "00"), (3, "01")])
        self.assertEqual(prompts.new_prompts(console, 0, {1, 3}), [])

    def test_reused_reply_id_is_answered_again(self):
        console = [P00, "0000 13.54.46           R 00,N", "y", P00_AGAIN]
        answered = {0}
        got = prompts.new_prompts(console, 0, answered)
        self.assertEqual([(i, r) for i, r, _ in got], [(3, "00")])

    def test_window_start_respected(self):
        console = [P00, "z", P01]
        got = prompts.new_prompts(console, 1, set())
        self.assertEqual([(i, r) for i, r, _ in got], [(2, "01")])

    def test_reply_echo_and_other_lines_ignored(self):
        console = ["0000 13.54.46           R 00,N", "IEF165I // S OSEXP7", "*02 IEE999I OTHER"]
        self.assertEqual(prompts.new_prompts(console, 0, set()), [])


if __name__ == "__main__":
    unittest.main()
