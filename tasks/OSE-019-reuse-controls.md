# OSE-019 — ADR 0012 controls: reuse-check template, check_repo rule, candidate register
Status: MERGED (2026-12-04 to main `cd463d4` on the human's instruction; VERIFIED r1 `0b4cdd7`)
Milestone: process (cross-milestone)
Dependencies: OSE-018 (MERGED, `5b396a5`)
Owner: coordinator
Risk: low
Model tier: standard
Reviewer tier: standard (independent)
Budget: local-only
Branch: task/OSE-019-reuse-controls
Guest resources: none
Baseline commit: 4a75e65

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
- **Changed files** (all allowed by this card):
  - **(a)** `tasks/TEMPLATE.md` has a `## Reuse check` section, placed before the acceptance tests. It gives the lightweight form and the full form (ADR 0012 item 3), the item-4 fit list, the item-5 authorized-surface line, and the item-1 exemption for target-only glue.
  - **(c)** `scripts/check_repo.py`:
    - `REUSE_SECTION` matches the heading only, `^## Reuse check` on its own line.
    - `REUSE_STATUSES` = IMPLEMENTED, REVIEW, VERIFIED, MERGED.
    - `REUSE_EXEMPT` is the explicit list of the 22 cards that existed at acceptance: 001–014, 016–018, 101–105. There is no OSE-015.
    - The error names the card and ADR 0012.
  - **Creation dates:** checked with `git log --diff-filter=A`. Every exempt card was added on or before 2026-12-02 (OSE-018 `c40d615`). OSE-019 (`9af2eb8`, 2026-12-03) and OSE-020 (`4a75e65`, 2026-12-04) are not exempt, and both have the section. No exempt card was created after acceptance, so the first escalation trigger did not fire. No MERGED card fails, so the second did not either.
  - `tests/host/test_check_repo.py` has 7 new tests:
    - a missing section at IMPLEMENTED, REVIEW, VERIFIED and `MERGED (…)` fails;
    - a missing section at BACKLOG, READY, CLAIMED and BLOCKED passes;
    - a card that has the section passes;
    - exempt OSE-002 passes without it;
    - non-exempt OSE-015, numbered below 019, fails;
    - the heading text inside a sentence does not count;
    - the exempt list contains only real cards, and not 019 or 020.
  - **(e)** `docs/research/reuse-candidates.md` (new) has the ADR 0012 7(e) columns: capability (as section headings), candidate/version, class, evaluation date, licence evidence, outcome, evidence path, and "reconsider when". It is seeded only from the OSE-018 retrospective sample and the OSE-105 retrospective:
    - sha256: R0 shared source, RAKFHASH, crypto370, Brad Conte, and "no digest in the platform";
    - file utilities: sbase, toybox, BSD, BusyBox, Heirloom;
    - word splitting and the shell: dash, mksh, full POSIX shells.
    - Licences that were only desk-reviewed are marked "Not verified".
  - `docs/research/README.md` has an index row. The register keeps the name ADR 0012 gives it rather than a date name, because it is a running register; the row says so.
  - `tasks/README.md` has one paragraph pointing to the section and the register.
- **Commands run:**
  - `python scripts/check_repo.py`: RC 0, OK.
  - `python -I -m unittest discover -s tests/host -p test_check_repo.py`: 20 tests OK. With `scripts/check_repo.py` stashed back to `4a75e65`, the 7 new tests give 5 failures and 3 errors, so they detect a missing rule.
  - `python -I -m unittest discover -s tests/host`: 327 tests OK, RC 0 (320 before, plus 7).
  - `git diff --check`: clean.
- **Tests not run:** none. No guest is needed.
- **Decisions:** no new evaluations; no change to ADR 0012.
- **Known limits:** the rule proves the section exists, not its substance (control 7(b) is review). A card at BLOCKED is not checked.
- **Next action:** independent review (standard tier), then the human.
- **Usage/cost:** not measured.
## Independent review and gate result

**VERIFIED (independent standard review, 2026-12-04).** Reviewed `4a75e65..1db088d` on `review/OSE-019-r1`.

- The template implements ADR 0012 item 3's lightweight and full forms, including the target-only-glue exemption, named search places for a no-candidate result, licence and source/pin evidence, fit, patch/binary policy, authorization surface and decision.
- The capability-oriented, append-only register contains every field required by ADR 0012 item 7(e), and its initial entries are traceable to the OSE-018 and OSE-105 records.
- An independent `git log --diff-filter=A --follow` audit found that all 22 exempt cards were created by 2026-12-02: OSE-001..014, OSE-016..018 and OSE-101..105. OSE-019 (2026-12-03) and OSE-020 (2026-12-04) are correctly not exempt; no OSE-015 card exists.
- `python -I -m unittest discover -s tests/host`: RC 0, 327 tests OK (16 skipped).
- `python scripts/check_repo.py`: RC 0. `git diff --check 4a75e65..1db088d`: RC 0.
- No findings. No guest run was required. No merge or push.
