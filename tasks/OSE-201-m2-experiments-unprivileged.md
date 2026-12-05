# OSE-201 — M2 experiments without authorized code or system changes: EXP-001, EXP-003, EXP-005, EXP-006
Status: IMPLEMENTED (2026-12-05: rework r2 for review r2 `cfdfcf7`, after rework r1 for review r1 `496473b`; run of record `20261205T135938Z-332`, unchanged; claimed by the coordinator; opened after M1 closed; first M2 card)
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
- Next action: focused re-review of rework r1 (below). OSE-202 is claimed on a branch from this card's head (its probe is this card's `m2util.c`).
- **Rework r1 (2026-12-05, review r1 `496473b`; no guest run, the findings are analysis and wording defects):**
  - R201-1: `analyze.py` fails closed. EXP-003 needs STATIC A1/A2, RUNTIME DRV/A1/A2/B with PPA and GRT, CROSSREAD/CROSSWRITE/READBACK and END A1/A2/B; EXP-005 needs, per environment, ENV `asxb=ok`, ASXBUSER, the ACEE (try, eye, subpool, user, group) and a complete PSWD (try, readable 0/1, an integer count, not negative when readable); EXP-006 needs facility rows, `D A,L` and the architecture lines; EXP-001 needs START, END and steps. Anything missing gives `incomplete: missing [...]`, never an outcome. New `analyze.accepted()`: RC 0000 and complete records; the driver's `exp<n>_ran` checks and `ok` use it. Found while testing: EXP-003 read `sys=` as decimal, so an S0C4 end never counted as abended; now hex.
  - R201-2: `facility_rows()` parses the pinned row format (`facility.c:1628-1648`, SRDC and `*`), including the 31 `HHC00891W` rows the old filter skipped; `XM_FACILITY` matches ASN/LX, dual address space, program call, linkage stack/table/index, access registers, secondary space in names and descriptions. A current (enabled) one is contrary evidence; an inactive one is reported (`relevant_inactive`). Note corrected: the table names `006_ASN_LX_REUSE` with status `--00` (not enabled); EXP-006's Run line says so.
  - R201-3: note corrected: `ASXBUSER` is `CL7` (`IHAASXB.macro:68`).
  - Replay on the run of record: EXP-003 confirmed ×3, EXP-005 complete with no exposure (both), EXP-006 none found (only relevant row the inactive ASN/LX one), EXP-001 complete and invalid as before; all four accepted, all jobs RC 0000. Outcomes and verdicts unchanged.
  - `python -m unittest discover -s tests/host -p test_m2_analyze.py`: 16 OK (new negative tests for every omitted EXP-003 record, each corrupt or missing EXP-005 field, nonzero RCs, active ASN/LX, DAS, PC, linkage-stack rows, an inactive row, a missing table). `python -m unittest discover -s tests/host`: RC 0, `Ran 351 tests`, `OK (skipped=16)`. `python scripts/check_repo.py`, `git diff --check`: RC 0.
- **Rework r2 (2026-12-05, review r2 `cfdfcf7`; no guest run, the finding is an analysis defect):**
  - R201-4: every outcome-bearing field is validated, not only the record's presence (`_bad_fields`: hex width, integer range, allowed values), and a record expected once that appears twice is incomplete.
    - EXP-003: STATIC (6-hex addresses, integer value), RUNTIME (6-hex TCB/PPA/CRT/GRT), CROSSREAD (8-hex `try`, `mark_a` 0–4096), CROSSWRITE (8-hex `try`), READBACK (`bytes=4096`, `mark_a`/`mark_b` 0–4096), END (6-hex `cc`, 3-hex `sys`, `user` 0–4095; `not attached` is incomplete).
    - EXP-005: exactly one ENV/ASXBUSER/ACEE/PSWD per environment, only BATCH and TSO. ASXBUSER: 8-hex `try` and a user exactly when `try` is 0. ACEE: 8-hex `try`, 6-hex `addr`; unreadable is incomplete; with an ACEE, `eye=ok` (`eye=bad`: the pointer is not an ACEE and its fields say nothing, so incomplete), `sp` 0–255, user and group. PSWD: `readable=1` exactly when `try` is 0, count 0–8 when readable (design), −1 when not. New explicit ACEE hypothesis outcome (`acee`: confirmed / refuted), against the job's user (`exp5(lines, user=)`, the driver passes it).
    - EXP-001: the design's whole measurement: well-formed START and END; both stack sizes (4 KiB, 64 KiB); each the series 1, 10, 50, 100, doubling (`exp1_series(cap)`) up to the first failed step, or to the cap and then `CAPPED last_n=` the last step; per step one STEP (`created` 0..n, `fail` agreeing with `created < n`), the three PROBEs, LATSUM when anything was created, exactly `created` LAT values, and LATSUM equal to exp1.c's own summary of them; no records for other stacks or steps. Missing latencies are now incomplete, not "invalid". New `outcome`: valid / invalid / incomplete; `valid` is None when incomplete.
    - EXP-006: `facility_table()` takes the last `facility query all` table only if it is framed as Hercules prints it (title, column header, rule, rows, then the closing `SRDC* = ...` legend, saved `hercules.log:307-318, 579-582`), every HHC00891 line inside is a row or blank, it starts at bit 0, bits never decrease (bit 41 has five named rows), names are unique and each row's byte and mask agree with its bit. A log cut off before the legend is incomplete. Not detectable: rows deleted inside an intact frame (that needs a pinned facility list; not a hard-coded count, as the review asked). `D A,L` needs its `IEE102I`/`IEE104I ... ACTIVITY` line; the architecture needs `HHC00811I` lines, and a processor not in S/370 mode is contrary evidence.
  - Replay on the run of record: EXP-001 complete and invalid (1008 KiB, as before; capacity 977 and 114), EXP-003 confirmed ×3, EXP-005 ACEE confirmed and no exposure in both, EXP-006 none found (234 framed rows, ASN/LX inactive, both processors S/370); all four accepted. Replay of the review's cases against the saved records: CROSSREAD without or with garbage `try`, READBACK without `mark_b`, ASXBUSER without user or with non-hex `try`, `eye=bad`, PSWD `try=GARBAGE`, `count=99`, no STEP, one missing full probe, no 64 KiB series, no LAT: all incomplete and not accepted; every prefix of the saved log cut between the table title (line 307) and the closing legend (580): not accepted.
  - `python -m unittest discover -s tests/host -p test_m2_analyze.py`: `Ran 22 tests`, OK (new: corrupt EXP-003 and EXP-005 fields, duplicates, the ACEE hypothesis, 18 EXP-001 incompleteness cases, truncated, unordered, inconsistent and duplicated facility tables, non-S/370 mode). `python -m pytest -q tests/host`: 341 passed, 16 skipped. `python scripts/check_repo.py`, `git diff --check`: RC 0.
- Usage/cost if available: not available (see `tasks/usage.jsonl`).

## Independent review and gate result

### Review r1 — 2026-12-05 (`review/OSE-201-r1`)

**Changes requested.** Reviewed `f1e9035..e623247` independently at the high tier. The saved run-of-record evidence supports the reported EXP-003 observations, EXP-005 count-zero observation and EXP-001 invalid verdict, but two fail-open analysis paths and one source-description error must be corrected before OSE-201 is VERIFIED.

- **R201-1 (P2), `tests/experiments/m2/analyze.py:102-175`, `tests/experiments/m2/m2_guest.py:192-217,234-238`: incomplete or failed experiment output can still produce a successful run and settled outcomes.** `exp5()` reports `no exposure` when `readable=1` but `count` is absent, because a missing count is coerced to zero. The driver requires only BATCH and TSO `ENV` records, not the ACEE identity/subpool and a complete `PSWD` record. `exp3()` can report all three hypotheses confirmed with no `END` records, and `abended=[]`; the driver accepts any parsed step RC, including nonzero, as `exp3_ran`/`exp1_ran`. Finally, top-level `ok` checks only that each experiment “ran,” not that its required records and design outcome are complete. Independent synthetic replays produced `no exposure` from a readable password record with no count, and `confirmed/confirmed/confirmed` from EXP-003 records with every `END` removed. Make each experiment's acceptance oracle fail closed: require RC 0000 where the design expects completion, all required records and identities, both complete EXP-005 observations, and all EXP-003 completion records; distinguish incomplete evidence from a defined outcome. Add negative host tests for each omitted/corrupt record and nonzero RC path.
- **R201-2 (P2), `tests/experiments/m2/analyze.py:181-200`, `docs/research/2026-12-05-m2-experiments-unprivileged.md:16`: EXP-006 does not recognize the cross-memory facility terminology present in its own saved display.** The run-of-record `hercules.log:322` contains `006_ASN_LX_REUSE — ASN-and-LX-Reuse Facility`. Hercules' pinned `featchk.h:876-877` says that facility requires the Dual Address-Space feature. The table status is `--00`, so it is unsupported/inactive in this S/370 configuration and does not by itself overturn the intended “none found active” conclusion; however, the note's statement that the table *names no* dual-address-space or cross-memory facility is false. More importantly, `XM_WORDS` recognizes neither ASN nor LX: a synthetic active `Y-01*` ASN/LX line still returns `none found`. Parse the table status and relevant facility names explicitly, document the disabled ASN/LX row, and add tests proving that an active/relevant cross-memory facility becomes contrary evidence while an unsupported/inactive row is reported accurately.
- **R201-3 (P3), `docs/research/2026-12-05-m2-experiments-unprivileged.md:30`: `ASXBUSER` is seven bytes, not eight.** Pinned maclib370 `IHAASXB.macro:68` declares `ASXBUSER DS CL7`; the probe correctly reads seven bytes and the table above correctly says seven. Correct the explanatory sentence. This does not change the observed identity or password result.

The four cited run-of-record hashes match the local files. Its three experiment jobs have RC 0000, shutdown is clean, EXP-003 includes all three clean `END` records, and EXP-005 includes complete BATCH/TSO count-zero records. The redaction replay counted 0 occurrences of each MVSCE01/MVSCE02 password and 105 occurrences of the IBMUSER default across the same 54 files, without displaying any value. The full host suite passed 345 tests (16 skipped); `python scripts/check_repo.py` and `git diff --check f1e9035..e623247` returned 0. No independent guest repeat was run because the findings are deterministic analysis/oracle defects and the retained successful run already supplies complete inputs. No guest volume was mutated, no lease was taken, and there was no merge or push.

### Focused review r2 — 2026-12-05 (`review/OSE-201-r2`)

**Changes requested.** Reviewed `496473b..8ea0ca8` independently at the high tier. R201-2 and R201-3 are closed. R201-1 is improved but not fully closed; one P2 finding remains in the new completeness contract.

- **R201-2 closed.** The parser reads both `HHC00891I` and modified-state `HHC00891W` rows using the pinned `facility.c` SRDC format. The saved table replays as 234 rows, with `006_ASN_LX_REUSE` recorded as the sole relevant row at inactive status `--00`; a synthetic active ASN/LX, dual-address-space, program-call or linkage-stack row becomes contrary evidence. The findings note now accurately distinguishes “named but unsupported/inactive” from “enabled.”
- **R201-3 closed.** The findings note now records pinned `ASXBUSER DS CL7`, `ASXBPSWD DS CL8` and the correct offsets, consistent with the C probe.
- **R201-4 (P2), `tests/experiments/m2/analyze.py:96-98,128-159,193-220,265-290`: present-but-incomplete records and a truncated facility table still pass `analyze.accepted()`.** The new checks mostly prove record presence, not the fields that determine the result. Independent replays against the saved records show: removing `try=` from `CROSSREAD`, or replacing it with `GARBAGE`, leaves EXP-003 `complete=True`, accepted, and reports H-3b `refused`; removing `mark_b=` leaves it accepted as `inconclusive`. EXP-005 remains complete/accepted when `ASXBUSER.user` is absent, its `try` is non-hex, ACEE `eye=bad`, or `PSWD.try=GARBAGE`; `count=99` is accepted although the design bounds it to 0–8. EXP-001 remains complete/accepted after removing every `STEP`, one required full probe, or the whole 64 KiB series; removing all LAT records merely changes the run to “invalid” instead of incomplete. EXP-006 accepts an architecture line, `D A,L` and only one of the 234 facility rows as a complete “none found” table, so truncation before a later active row would be silent. Validate every outcome-bearing field and the required EXP-001 series/records, and require an independently recognizable complete facility-table boundary (not a hard-coded row count alone). Add regressions for present-but-corrupt fields and prefix/truncated tables. Until then, R201-1's guarantee that missing or unparsable evidence never becomes an outcome is not established.

The unchanged OSE-201 subpool-0 storage probe in `m2util.c` is **accepted for its stated scope**. Its conditional GETMAIN/FREEMAIN register sequence matches pinned libc370 `getmain.c:59-64,154-158` and the independently reviewed OSEJSCB probe; the 4 KiB binary search frees each successful allocation and propagates a FREEMAIN failure as `-1`. The saved run's repeated probes and cleanup records are internally consistent. This narrow acceptance covers the OSE-201 subpool-0 implementation. OSE-202's later generalized any-subpool functions (`m2_splarge_k`, `m2_sptotal_k`, `m2_getmain`, `m2_freemain`) are not in `496473b..8ea0ca8` and are not approved by this review; nor is the EXP-004 consumer. The authorized CSA helper remains wholly unreviewed and must not run.

Run-of-record replay: EXP-001 complete/invalid, EXP-003 confirmed ×3, EXP-005 complete/count zero in both environments, and EXP-006 complete/none found; all four are accepted with the saved RC 0000 records. Focused host suite: 16 tests OK. Full host suite: 351 tests OK (16 skipped). `python scripts/check_repo.py` and `git diff --check 496473b..8ea0ca8` returned 0. No guest or EXP-004 run, guest mutation, lease, merge or push.
