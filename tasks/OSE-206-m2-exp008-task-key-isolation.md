# OSE-206 — M2 experiment EXP-008: can storage keys 9–15 isolate tasks of one address space?
Status: READY (2026-12-05: human approved EXP-008 in advance, including Phase B)
Milestone: M2
Dependencies: OSE-008 (MERGED, design `docs/research/experiments/EXP-008-task-key-isolation.md`, VERIFIED r9)
Owner:
Risk: high (Phase B writes and runs a test-only authorized program)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-206-m2-exp008-task-key-isolation
Guest resources: Phase A none; Phase B lease required, disposable volume restored from `h009-base-20261127t165549z-1614`, never `ose-sysgen-1`
Baseline commit:

## Human approval
**Recorded 2026-12-05:** the human approved EXP-008 in advance, including Phase B's test-only authorized program: writing it, placing it in an APF-authorized library on the **disposable image only**, and running it. No second approval from the human is needed (this replaces the design's "approves before written and again before it runs" for this card). Still required: independent review of the authorized program **before it runs** (AGENTS.md; spec §3.2), and every escalation trigger below.

## Goal and non-goals
Goal: run EXP-008 as designed.
- **Phase A (documentation and source only):** settle P8-1..P8-5 from the sources the design names. If P8-1 or P8-2 fails ("no supported mechanism found in the sources examined", never "proven absent"), record that, keep PM-A single-user, and **do not run Phase B**.
- **Phase B (only if Phase A allows it):** the authorized helper and the child tests exactly as the design specifies, including the calibration (P8-5), `LRA` + `ISK` per 2 KB block under `PGFIX`, never `ISKE`, and the "decisive / not decisive" rules.

Results: `docs/research/<date>-exp008-task-key-isolation.md`; they feed OSE-205.

Non-goals: any use of key isolation in OSE code; storing into `TCBPKF`; anything outside the disposable image.

## Inputs and primary references
EXP-008 design (merged text); OSE-008 card reviews r2–r9 (R08-7..R08-15); OSE-007 threat model P-4/P-5; pinned maclib370 `ATTACH`, `MODESET`, `GETMAIN`, `PGFIX`, `PGFREE`, `IHASDWA`, `AMDSADM2`, `IKJTCB`; pinned Hercules `control.c`, `skey.h`.

## Allowed files / interfaces
Phase A note under `docs/research/`; Phase B code and driver under `tests/experiments/exp8/` (never installed outside the disposable image); host tests for pure analysis; `docs/research/README.md`; the design (only "run: see …" and recorded deviations); `docs/status.md` (this card's row); this card; `tasks/usage.jsonl`.

## Reuse check
Full evaluation (authorized code): R0 OSE and pinned platform (the MODESET/LRA/ISK sequences in maclib370, any MVP package with key-reading code); authorized audit surface per ADR 0012 item 5. Register rows if a candidate is serious.

## Acceptance tests (commands and expected outcomes)
1. Phase A: each prerequisite P8-1..P8-5 settled with a pinned citation or recorded as "not found in the sources examined", and the go/no-go for Phase B stated.
2. Phase B (if run): independent review of the authorized program VERIFIED before the run; one leased disposable guest; calibration result recorded raw; each access reported as decisive permitted/refused or "not decisive" by the design's rules; the APF library and image discarded afterwards.
3. `python scripts/check_repo.py` RC 0; `git diff --check`; host suite.

## Escalation triggers
- The authorized program would need anything beyond the design (another SVC, a system-library change, a non-disposable image): stop and ask.
- The calibration fails: Phase B refusals are "not decisive"; report, do not reinterpret.
- Any result that would let unauthorized code change its own key or reach another key's storage: stop and report privately to the human.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
