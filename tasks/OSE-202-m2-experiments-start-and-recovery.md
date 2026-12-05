# OSE-202 — M2 experiments that change the system or end an address space: EXP-002 and EXP-004
Status: CLAIMED (2026-12-05, coordinator; human approved A1, A2 and A3 in advance. Guest runs of EXP-004 wait for the independent review of OSE-201's storage probe; the A3 helper runs only after its own independent review)
Milestone: M2
Dependencies: OSE-008 (MERGED, designs); OSE-201 (shares harness and the storage probe; may run in parallel once its probe is reviewed)
Owner: coordinator (Claude Opus 5.5)
Risk: high (operator START, a `SYS2.PROCLIB` change on a disposable image, and in EXP-004 step 5 a cancelled address space holding CSA through a test helper)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-202-m2-experiments-start-and-recovery
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`, one per run; never `ose-sysgen-1`
Baseline commit: `e623247` (head of `task/OSE-201-m2-experiments-unprivileged`, not yet merged: this card reuses its harness `tests/experiments/m2/` and storage probe; main `f1e9035`)

## Human approvals required (recorded here with date before the work they cover)
**Recorded 2026-12-05: the human approved A1, A2 and A3 in advance, including both A3 points (writing the helper and running it). No further approval from the human is needed for this card's scope.** Independent review is still required for the A3 helper before it runs (AGENTS.md: security and privileged changes), and every escalation trigger below still stops the work.
- **A1, EXP-002:** add the procedure `OSEXP2` to `SYS2.PROCLIB` on the disposable image and START it repeatedly from the console, up to the failure point (design: `docs/research/experiments/EXP-002-address-space-start.md`).
- **A2, EXP-004 steps 1–4:** none beyond this card (unauthorized driver and child).
- **A3, EXP-004 step 5:** a test helper obtains 4 KB of CSA in a separately started address space, which is then cancelled (`C jobname`). Obtaining CSA needs authorized code: **the human approves the helper before it is written and again before it runs** (spec §3.2). If A3 is not given, step 5 is recorded as not run.

## Goal and non-goals
Goal: run EXP-002 and EXP-004 as designed and record:
- EXP-002: command-to-WTO latency, CSA and SQA per address space, maximum concurrent instances and the failure message, time to release; whether common storage returns to within 4 KB of the baseline.
- EXP-004: for normal return, ABEND U0001, S0C4 and DETACH, whether subpool 1, ENQ, DCB and the grandchild TCB are released and which completion code the driver sees; subpool 0 behaviour; step 5 CSA before and after, if approved.

Results go into `docs/research/<date>-m2-experiments-start-and-recovery.md` and feed OSE-203 (cleanup design) and OSE-205 (storage budget, ADR).

Non-goals: EXP-008; any change to the production OSE configuration; any authorized code beyond the A3 helper.

## Inputs and primary references
- Spec §3.1 ("reclaim resources on normal exit, ABEND, disconnect and restart"), §3.2, §5.
- ADR 0009; `docs/research/2026-12-01-execution-model-audit.md` U-2, U-4, PM-B; EXP-007 findings (UD-5: an ordinary user can START a procedure) for the T-13 assumption.
- The two designs above; OSE-201's storage probe once reviewed.

## Allowed files / interfaces
`tests/experiments/exp2/`, `tests/experiments/exp4/` (new), shared helpers under `tests/experiments/`, host tests for pure analysis, the findings note, `docs/research/README.md`, the two designs (only "run: see …" and recorded deviations), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. The A3 helper, if approved, lives under `tests/experiments/exp4/` and is never installed outside the disposable image.

## Reuse check
Lightweight note (test programs and harness); the A3 helper is authorized code and needs the full form's "authorized audit surface" entry.
- **R0:** reuse OSE-201's probe and drivers, `scripts/guest/guest.py`, OSE-105 console helpers.
- **Places and candidates searched:** to be filled at claim.
- **Why no full evaluation:** to be filled at claim.

## Acceptance tests (commands and expected outcomes)
1. A1 (and A3 if step 5 runs) recorded on this card with date before the run.
2. One leased disposable guest per run; command, RC, run id, evidence path recorded; clean shutdown, or the recorded reason if a run ends the guest.
3. Each experiment reports one of the outcomes its design defines. A resource still held after the driver ends is reported as a defect with the job log.
4. `OSEXP2` deleted and the image discarded after the run (cleanup recorded).
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; host suite passes.

## Escalation triggers
- A START that runs anything other than the fixed `OSEXP2` program, or any sign that a user can choose what a started task runs: stop and report privately (OSE-007 rule).
- Common storage not returned after the last instance ends, beyond 4 KB: record as a finding, stop increasing the count, ask the human before continuing.
- The guest cannot be shut down cleanly after a run: stop; inspect under the lease; do not reuse the volume.
- Any authorized code without A3: stop.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
