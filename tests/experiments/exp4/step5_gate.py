"""OSE-202 EXP-004 step 5 gate (review R202-3): step 5 runs the authorized
helper OSEX4H, so it may run only when an independent review has approved
exactly the code that is about to run.

  python step5_gate.py REPO review/OSE-202-rN@<commit>

Exit 0 only if all of these hold:
- the argument has that form (N digits, commit 7-40 hex digits);
- the local branch review/OSE-202-rN exists;
- <commit> is a commit and an ancestor of that branch, and not its tip
  (the review added its record after it);
- the card on the review branch contains the exact line written by the
  review, "G2: OSEX4H approved to run at `<commit>`", and the card at
  <commit> itself does not (the author cannot pre-write it);
- every G2 file in the working tree is identical to <commit>, staged or
  not (any change after the approval needs a new review).
Otherwise exit 1 with the reason. Pure git; no guest access.
Limit: the gate checks structure, not identity. It cannot prove who wrote
the review commit (all commits here carry the same git identity); the
independence of the review rests on the process (AGENTS.md: reviews are
recorded by the reviewer on review/* branches; the human runs step 5).
"""
import re
import subprocess
import sys

CARD = "tasks/OSE-202-m2-experiments-start-and-recovery.md"
G2_FILES = ("tests/experiments/exp4/step5-setup.jcl", "tests/experiments/exp4/step5-cleanup.jcl",
            "tests/experiments/exp4/exp4_guest.py", "tests/experiments/exp4/run.sh",
            "tests/experiments/exp4/step5_gate.py")
SPEC = re.compile(r"(review/OSE-202-r\d+)@([0-9a-f]{7,40})$")


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def approval_line(commit):
    return f"G2: OSEX4H approved to run at `{commit}`"


def check(repo, spec):
    """(ok, reason)"""
    m = SPEC.fullmatch(spec or "")
    if not m:
        return False, "STEP5_REVIEW must be review/OSE-202-rN@<commit> (7-40 lowercase hex)"
    branch, commit = m.groups()
    ref = f"refs/heads/{branch}"
    tip = _git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    if tip.returncode:
        return False, f"no local branch {branch}"
    full = _git(repo, "rev-parse", "--verify", "--quiet", commit + "^{commit}")
    if full.returncode:
        return False, f"{commit} is not a commit"
    tip, full = tip.stdout.strip(), full.stdout.strip()
    if _git(repo, "merge-base", "--is-ancestor", full, tip).returncode:
        return False, f"{commit} is not an ancestor of {branch}"
    if full == tip:
        return False, f"{branch} has no review commit after {commit}"
    line = approval_line(commit)
    reviewed = _git(repo, "show", f"{tip}:{CARD}")
    if reviewed.returncode or line not in reviewed.stdout:
        return False, f"the card on {branch} has no line '{line}'"
    authored = _git(repo, "show", f"{full}:{CARD}")
    if authored.returncode == 0 and line in authored.stdout:
        return False, f"the approval line is already in the card at {commit}: not written by the review"
    diff = _git(repo, "diff", "--quiet", full, "--", *G2_FILES)
    if diff.returncode:
        return False, f"the G2 files differ from {commit}: a change after the approval needs a new review"
    return True, f"G2 approved at {commit} by {branch}"


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    ok, why = check(argv[1], argv[2])
    print(f"step 5 gate: {'open' if ok else 'closed'}: {why}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
