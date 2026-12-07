"""OSE-202 host tests: the step 5 gate (tests/experiments/exp4/step5_gate.py,
review R202-3). A throwaway git repository; no guest."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("step5_gate", ROOT / "tests" / "experiments" / "exp4" / "step5_gate.py")
gate = importlib.util.module_from_spec(spec)
sys.modules["step5_gate"] = gate
spec.loader.exec_module(gate)


def git(repo, *args):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return out.stdout.strip()


class TestGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.repo = Path(self.tmp.name)
        git(r, "init", "-q", "-b", "task")
        git(r, "config", "user.email", "t@example.invalid")
        git(r, "config", "user.name", "t")
        git(r, "config", "commit.gpgsign", "false")
        for f in gate.G2_FILES + (gate.CARD,):
            p = r / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"{f}\n", encoding="utf-8")
        git(r, "add", "-A")
        git(r, "commit", "-qm", "task")
        self.commit = git(r, "rev-parse", "--short=7", "HEAD")
        git(r, "checkout", "-qb", "review/OSE-202-r2")
        self.approve(self.commit)
        git(r, "checkout", "-q", "task")

    def approve(self, commit, branch=None):
        card = self.repo / gate.CARD
        card.write_text(card.read_text(encoding="utf-8") + gate.approval_line(commit) + "\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "review")

    def tearDown(self):
        self.tmp.cleanup()

    def test_open(self):
        ok, why = gate.check(self.repo, f"review/OSE-202-r2@{self.commit}")
        self.assertTrue(ok, why)

    def test_closed(self):
        r, c = self.repo, self.commit
        self.assertFalse(gate.check(r, "review/OSE-202-fake@" + c)[0])          # R202-3's bypass
        self.assertFalse(gate.check(r, "review/OSE-202-r9@" + c)[0])            # no such branch
        self.assertFalse(gate.check(r, "review/OSE-202-r2@0000000")[0])          # not a commit
        self.assertFalse(gate.check(r, "review/OSE-202-r2")[0])
        tip = git(r, "rev-parse", "--short=7", "review/OSE-202-r2")
        self.assertFalse(gate.check(r, f"review/OSE-202-r2@{tip}")[0])           # the tip: no review after it
        # a commit not on the review branch
        (r / gate.G2_FILES[0]).write_text("changed\n", encoding="utf-8")
        git(r, "commit", "-qam", "later")
        later = git(r, "rev-parse", "--short=7", "HEAD")
        self.assertFalse(gate.check(r, f"review/OSE-202-r2@{later}")[0])
        # G2 files changed after the approved commit (committed, above), and uncommitted
        self.assertFalse(gate.check(r, f"review/OSE-202-r2@{c}")[0])
        git(r, "checkout", "-q", c)
        self.assertTrue(gate.check(r, f"review/OSE-202-r2@{c}")[0])
        (r / gate.G2_FILES[1]).write_text("edited\n", encoding="utf-8")
        self.assertFalse(gate.check(r, f"review/OSE-202-r2@{c}")[0])

    def test_approval_already_in_the_approved_commit_is_refused(self):
        r = self.repo
        card = r / gate.CARD
        head = git(r, "rev-parse", "--short=7", "HEAD")
        card.write_text(card.read_text(encoding="utf-8") + gate.approval_line(head) + "\n", encoding="utf-8")
        git(r, "commit", "-qam", "approval line written on the task branch")
        git(r, "branch", "review/OSE-202-r3")
        git(r, "checkout", "-q", "-b", "x")
        (r / "other").write_text("x\n", encoding="utf-8")
        git(r, "add", "other")
        git(r, "commit", "-qm", "x")
        git(r, "branch", "-f", "review/OSE-202-r3", "HEAD")
        later = git(r, "rev-parse", "--short=7", "HEAD~1")
        self.assertFalse(gate.check(r, f"review/OSE-202-r3@{later}")[0])

    def test_limit_identity_not_proven(self):
        """Documented limit: the gate checks structure, not who wrote the
        review commit (every commit here has the same git identity). A branch
        named review/... with a correct approval line after the commit opens
        it; the review's independence rests on the process (AGENTS.md)."""
        r = self.repo
        git(r, "checkout", "-q", "task")
        c = git(r, "rev-parse", "--short=7", "HEAD")
        git(r, "checkout", "-qb", "review/OSE-202-r4")
        self.approve(c)
        git(r, "checkout", "-q", "task")
        self.assertTrue(gate.check(r, f"review/OSE-202-r4@{c}")[0])


if __name__ == "__main__":
    unittest.main()
