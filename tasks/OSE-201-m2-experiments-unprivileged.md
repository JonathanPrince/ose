# OSE-201 — M2 experiments without authorized code or system changes: EXP-001, EXP-003, EXP-005, EXP-006
Status: CLAIMED (2026-12-05: claimed by the coordinator; opened after M1 closed; first M2 card)
Milestone: M2
Dependencies: OSE-008 (MERGED, designs), M1 (closed 2026-12-05)
Owner: coordinator (Claude Opus 5.5)
Risk: medium (guest experiments; EXP-005 can expose a credential-related finding)
Model tier: standard → high (escalate on any unexpected ABEND or on an EXP-005 finding)
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-201-m2-experiments-unprivileged
Guest resources: lease required; disposable volumes restored from the baseline snapshot `h009-base-20261127t165549z-1614`, one per run
Baseline commit: f1e9035

## Goal and non-goals
Goal: run the four M2 experiments that need **no authorized code, no operator START and no change to system libraries**, exactly as OSE-008 designed them, and record measurements with evidence:
- **EXP-001** subtask creation cost and capacity in one address space (`docs/research/experiments/EXP-001-subtask-capacity.md`): create latency (median, p95) for 4 KB and 64 KB stacks, private storage per subtask, the capacity limit and its failure code.
- **EXP-003** module copies and storage sharing in one address space (`EXP-003-shared-address-space-isolation.md`): hypotheses H-3a, H-3b, H-3c.
- **EXP-005** ACEE location and `ASXBPSWD` readability (`EXP-005-acee-and-asxb-probe.md`), in TSO and in batch.
- **EXP-006** what the guest reports about cross-memory facilities (`EXP-006-cross-memory-facilities.md`): read-only.

Each result is one of the outcomes its design defines, never more. Results go into one findings note, `docs/research/<date>-m2-experiments-unprivileged.md`, which also feeds the storage budget of OSE-205.

Non-goals:
- EXP-002, EXP-004 (OSE-202) and EXP-008 (conditional, human-gated; no card yet).
- No change to OSE's shell, libose or UFSD. No authorized code, no SVC, no APF library change, no `SYS2.PROCLIB` change.
- No performance thresholds: the numbers are inputs to OSE-205.

## Inputs and primary references
- Spec §3.1, §5 (M2 row and the M0b/M2 measurement paragraph).
- ADR 0009 (PM-C single-user lab first; what would make us revisit).
- `docs/research/2026-12-01-execution-model-audit.md` (OSE-008): U-1, U-3, U-5, U-6, X-1, X-4, runtime global state G-1..G-10.
- The four experiment designs above, at their merged text.
- Pinned toolchain: cc370 and libc370 `fcde4e88` (`cthread_create_ex`, `__grtget`), maclib370 macros named in the designs.
- Precedent harnesses: `tests/experiments/e5/`, `tests/experiments/e7/` (driver, evidence export, redaction).

## Allowed files / interfaces
`tests/experiments/exp1/`, `exp3/`, `exp5/`, `exp6/` (new; `tests/experiments/e5/` and `e7/` belong to OSE-007 E-5 and EXP-007 and are not changed), a shared helper under `tests/experiments/` if two drivers need it, host tests for any pure analysis code under `tests/host/`, the findings note, `docs/research/README.md` (index row), the four experiment designs (only to record "run: see …" and any deviation, never to change a pass/fail rule after the run), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Anything else: ask.

## Reuse check
Lightweight note (ordinary test programs and harness; full form only if a serious candidate appears).
- **R0:** reuse the `tests/experiments/e5` and `e7` drivers, `scripts/guest/guest.py`, the OSE-105 console helpers (`echo_rx`, `console_cmd`) and `tests/guest/ufsd/ufsdtest.py` patterns rather than copying them.
- **Places and candidates searched:** to be filled at claim (pinned libc370 thread and timing support; MVP packages in the lock).
- **Why no full evaluation:** to be filled at claim.

## Acceptance tests (commands and expected outcomes)
1. One leased, restored disposable guest per run; each run's command, RC, run id and evidence path recorded. Guest ends with a clean shutdown.
2. Each experiment reports exactly one of the outcomes its design defines, with the raw records that support it. A run that meets a design's "fail (invalidates the run)" rule is reported as invalid, not as a result.
3. EXP-005: `ASXBPSWD` is reported only as readable/not readable and a count of non-blank bytes. **No byte value is printed, stored or exported.** A redaction check over all exported evidence for the three default users returns 0 occurrences.
4. `python scripts/check_repo.py` RC 0; `git diff --check` clean; host suite passes.

## Escalation triggers
- **EXP-005 count > 0 (password readable):** stop, report privately to the human first, publish nothing outside the repository, do not extend the test (design and OSE-007 rule).
- **EXP-003 H-3b refused (S0C4 on the cross-task access):** contradicts X-4 PM-A; stop and ask for human review.
- **EXP-006 contrary evidence** of a cross-memory structure: record both sources and ask for human review.
- Any need for authorized code, START or a system-library change: stop; that is OSE-202 or a human decision.
- Two failed attempts on the same experiment, or unexpected guest behaviour: escalate one tier.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
