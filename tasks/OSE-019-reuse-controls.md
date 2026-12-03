# OSE-019 — ADR 0012 controls: reuse-check template, check_repo rule, candidate register
Status: READY (2026-12-03: opened on the human's instruction after ADR 0012 was accepted and OSE-018 merged)
Milestone: process (cross-milestone)
Dependencies: OSE-018 (MERGED, `5b396a5`)
Owner:
Risk: low
Model tier: standard
Reviewer tier: standard (independent)
Budget: local-only
Branch: task/OSE-019-reuse-controls
Guest resources: none
Baseline commit:

## Goal and non-goals
Goal: build the three ADR 0012 controls that acceptance left unbuilt (ADR 0012 item 7):
- **(a)** `tasks/TEMPLATE.md` gains a `## Reuse check` section. It gives the lightweight form and the full form from ADR 0012 item 3, and the target-only-glue exemption from item 1.
- **(c)** `scripts/check_repo.py` requires that section on every card created after acceptance (2026-12-03) whose Status is IMPLEMENTED, REVIEW, VERIFIED or MERGED. Older cards are exempt by an explicit list in the script, not by date guessing. The check proves presence only.
- **(e)** `docs/research/reuse-candidates.md` exists with the columns ADR 0012 7(e) names: capability, candidate and version, evaluation date, licence evidence, outcome, evidence path, reconsideration trigger. It is seeded only with evaluations already recorded in the repository (for example the OSE-018 evaluation and the OSE-105 retrospective once it lands). No new candidate evaluations are made here.

Non-goals:
- No change to ADR 0012 itself, to control (b) (review practice) or (d) (licence escalation).
- No retrospective; that is OSE-105's (ADR 0012 item 8).
- No new dependency, pin or third-party code.

## Inputs and primary references
- `docs/adr/0012-reuse-of-public-software.md` items 1, 3 and 7.
- `tasks/README.md` (lifecycle), `tasks/TEMPLATE.md`, `scripts/check_repo.py` (`check_tasks`), `tests/host/` tests for `check_repo`.
- `tasks/OSE-018-reuse-strategy.md` (evaluation record).

## Allowed files / interfaces
`tasks/TEMPLATE.md`, `scripts/check_repo.py`, its host tests under `tests/host/`, `docs/research/reuse-candidates.md`, `docs/research/README.md` (index row), `tasks/README.md` (one paragraph pointing to the section), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`.

## Reuse check
Lightweight note (ADR 0012 item 1: ordinary repository/test tooling).
- **R0:** `check_repo.py` already parses card fields and sections (`_field`, `TASK_SECTIONS`); extend it rather than adding a second checker.
- **Public candidates:** generic markdown linters and front-matter validators were not considered worth a dependency. The rule is one section-presence test on a known file layout. A new dependency would need a pin and review (ADR 0004) for less than twenty lines of code.

## Acceptance tests (commands and expected outcomes)
1. `python scripts/check_repo.py` returns 0 on the branch.
2. Host tests show the rule works. They are new tests in `tests/host/test_check_repo.py`.
   - A post-acceptance card at IMPLEMENTED or later without `## Reuse check` fails.
   - The same card at BACKLOG, READY or CLAIMED passes.
   - An exempt older card passes.
   - A card that is not on the exempt list and has no section fails, even though its number is lower.
3. The full host suite passes: `python -I -m unittest discover -s tests/host`.
4. `tasks/TEMPLATE.md` and `docs/research/reuse-candidates.md` contain the forms and columns named above. The reviewer checks them against ADR 0012 items 3 and 7(e).
5. `git diff --check` is clean.

## Escalation triggers
- The exempt list would have to include a card created after 2026-12-03 → ask the human.
- The rule would fail a card already MERGED → stop and ask the human; do not edit merged cards to pass it.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
