# OSE-201 — M2 experiments without authorized code or system changes: EXP-001, EXP-003, EXP-005, EXP-006
Status: IMPLEMENTED (2026-12-05: run of record `20261205T135938Z-332`; claimed by the coordinator; opened after M1 closed; first M2 card)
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
`tests/experiments/m2/` (new: one build, one deploy and one guest driver for the four experiments, which share a helper; changed at claim from four per-experiment directories, because one IPL runs all four; `tests/experiments/e5/` and `e7/` belong to OSE-007 E-5 and EXP-007 and are not changed), `tests/host/test_m2_analyze.py`, host tests for any pure analysis code under `tests/host/`, the findings note, `docs/research/README.md` (index row), the four experiment designs (only to record "run: see …" and any deviation, never to change a pass/fail rule after the run), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Anything else: ask.

## Reuse check
Lightweight note (ordinary test programs and harness; full form only if a serious candidate appears).
- **R0:** reuse the `tests/experiments/e5` and `e7` drivers, `scripts/guest/guest.py`, the OSE-105 console helpers (`echo_rx`, `console_cmd`) and `tests/guest/ufsd/ufsdtest.py` patterns rather than copying them.
- **Places and candidates searched:** pinned libc370 `fcde4e88` (`cthread_create_ex`, `cthread_wait`/`post`, `ecb_waitlist`, `try()`, `__ppaget`/`__crtget`/`__grtget`, `include/ibm/mvs/ihaacee.h`): used directly. Its ATTACH and DETACH sequences (`@@ctcrtx.c`, `@@ctdet.c`) are followed in EXPDRV, which must ATTACH load modules by name, which `cthread_create_ex` does not do. libc370 has no ASCB/ASXB header, so those offsets come from the pinned maclib370 macros. OSE: `src/omvs/osejscb.c`'s subpool 0 probe (re-implemented in `m2util.c`, not linked, because it is a program with its own `main`); `tests/guest/omvs` build and deploy method, `scripts/lib/guestjob.py`, OSE-105 `console_cmd`/`tso_session`, `omvs_guest` `Tso` and `console_new`: reused. MVP packages in the lock: none measure tasks or storage.
- **Why no full evaluation:** test programs and a harness for four fixed experiment designs; no candidate does what they measure.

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
- Changed files / commits: `tests/experiments/m2/` (new: `m2util.[ch]`, `exp1.c`, `exp3.h`, `exp3com.c`, `exp3drv.c`, `exp3a.c`, `exp3b.c`, `exp5.c`, `build.sh`, `deploy.jcl`, `m2_guest.py`, `analyze.py`, `run.sh`), `tests/host/test_m2_analyze.py` (10 tests), `docs/research/2026-12-05-m2-experiments-unprivileged.md` (findings), `docs/research/README.md` (index row), a "Run:" line at the top of EXP-001/003/005/006 (rules unchanged), `docs/status.md` (row), this card, `tasks/usage.jsonl`. Commits: claim `d56f147`; implementation on this branch.
- Commands run, RC, evidence paths:
  - `sh tests/experiments/m2/build.sh`: RC 0, no `-Wall` warning; `artifacts/evidence/ose-201/build/sha256.txt` (`M2LOAD.xmit` `403a588f…2278`).
  - `sh tests/experiments/m2/run.sh 6,5`: RC 0, run `20261205T135315Z-1283` (harness development).
  - `sh tests/experiments/m2/run.sh 3,1`: RC 0, run `20261205T135624Z-191` (before the EXP-001 diagnostic and the H-3c oracle fix).
  - `sh tests/experiments/m2/run.sh`: **RC 0, run of record `20261205T135938Z-332`**, all four, clean shutdown; `artifacts/evidence/ose-201/guest/runs/20261205T135938Z-332/` (hashes in the findings note). Its `result.json` holds the EXP-001 summary computed before the `RPROBE` parsing fix; the note's figures are the re-analysis of the same saved lines with the fixed `analyze.exp1`.
  - `python -m unittest discover -s tests/host -p test_m2_analyze.py`: 10 OK. `python -m unittest discover -s tests/host`: RC 0, `Ran 345 tests`, `OK`.
  - `python scripts/check_repo.py`, `git diff --check`: RC 0.
  - Redaction: MVSCE01 and MVSCE02 passwords 0 occurrences in all 54 OSE-201 evidence files; IBMUSER's 4-character default occurs 105 times, all ordinary system text (102 data set qualifiers, 3 `IEF196I … N1=` symbolics); counted without printing any value.
- Results (one design outcome each):
  - EXP-006: none found in the inspected structures.
  - EXP-005: ACEE hypothesis confirmed (MVSCE02, group USER, subpool 255, batch and TSO); `ASXBPSWD` readable, count 0 → no exposure; escalation trigger not met.
  - EXP-003: H-3a, H-3b, H-3c confirmed; H-3b is the expected PM-A result (no storage isolation between tasks); its escalation trigger (refused access) not met.
  - EXP-001: **invalid by the design's storage rule** (largest free block 1008 KiB lower after cleanup). Capacity 977 (4 KiB stacks) and 114 (64 KiB), about 1 ms per create, about 7.5 KiB per 4 KiB-stack subtask, from that invalid run. Diagnostic outside the design: total obtainable storage 8 KiB lower and stable over two repeats → fragmentation reused, not lost per cycle (inference).
- Tests not run and why: EXP-001 was not rerun with a changed rule; the rule is the design's. No per-create CPU figure.
- Decisions / ADRs: none. Deviations, all recorded in the note: one harness directory instead of four (card updated at claim); WTO output for EXP-003/005 (several tasks or TSO); H-3c compares only programs alive at the same time (oracle fixed after run `…135624Z-191`); EXP-001 SYSPRINT buffer allocated before the first probe; EXP-001 capped at 2048 per step (not reached); diagnostic repeats and total-free probe added after the design's steps.
- Known defects / blockers: EXP-001's storage rule cannot tell fragmentation from loss; a reviewed design change, or EXP-004 (OSE-202), has to settle it. Escalation for review: the run failed a design rule (card trigger "unexpected guest behaviour").
- Next action: independent high-tier review. OSE-202 may start (its probe is this card's `m2util.c`).
- Usage/cost if available: not available (see `tasks/usage.jsonl`).

## Independent review and gate result
