# OSE-206 — M2 experiment EXP-008: can storage keys 9–15 isolate tasks of one address space?
Status: REVIEW (2026-12-07, coordinator: Phase A done; P8-1 not met, so Phase B is not run; review requested. READY since 2026-12-05: human approved EXP-008 in advance, including Phase B)
Milestone: M2
Dependencies: OSE-008 (MERGED, design `docs/research/experiments/EXP-008-task-key-isolation.md`, VERIFIED r9)
Owner: coordinator
Risk: high (Phase B writes and runs a test-only authorized program)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-206-m2-exp008-task-key-isolation
Guest resources: Phase A none; Phase B lease required, disposable volume restored from `h009-base-20261127t165549z-1614`, never `ose-sysgen-1`
Baseline commit: `efe46c9` (main)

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
- **Phase A handoff (2026-12-07, coordinator; review request r1).** Range `efe46c9..` this commit: documents only.
- Changed files / commits: new `docs/research/2026-12-07-exp008-task-key-isolation.md` (Phase A note); its row in `docs/research/README.md`; a "Run:" line in the EXP-008 design; this card; `docs/status.md`; `tasks/usage.jsonl`.
- Result: **P8-1 not met** (no supported mechanism found in the sources examined that gives a V=V task a key 9-15 before first dispatch: ATTACH has only `KEY=PROP`/`ZERO`; V=V users get key 8, keys 9-15 go to V=R users, one per region; MODESET and SYNCH `KEYADDR=` switch a PSW key, CHANGKEY and GETMAIN `KEY=` set storage keys, all authorized, none a task key). P8-2 storage half documented, PSW-key half not. P8-3 method documented, and GC28-0628-3 states PGFIX does not keep a constant real address across a swap (answers OSE-007 P-5 for swaps). P8-4 (b) not established (Hercules: problem-state IPK needs CR0 bit 4; MVS 3.8j's setting not readable from pinned sources). P8-5 not settled; moot. **Phase B not run; PM-A stays single-user; U-8 "no supported mechanism found in the sources examined".** The PSW-key-per-code-region alternative (SYNCH KEYADDR / MODESET + CHANGKEY) is recorded for OSE-205 and the human, not evaluated.
- Sources: maclib370 `e85286a7`, Hercules `ee86c4de` (both pinned); IBM GC28-0628-3, GC28-0683-3, GC28-0984-1, GC28-0692-4 from bitsavers (public, unpaid), sha256 in the note, kept under `artifacts/cache/ibm-docs/` (not committed). No guest, no lease, no code, no authorized program.
- Commands run, RC, evidence paths: `curl` downloads of the four manuals and `pdftotext -layout` RC 0; `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
- Tests not run and why: host suite not run: no code changed (documents only); it passed 383 on main at `efe46c9` the same day.
- Decisions / ADRs: none. Whether the code-region key design deserves a separate evaluation is for OSE-205 and the human.
- Known defects / blockers: MVS 3.8j supervisor source (ATTACH, dispatcher, NIP) not available among the pins; CR0/CR3 under MVS not read.
- Next action: independent review r1 of the Phase A note. For the reviewer: is every cited page and line right; is any key interface missing from the P8-1 table; are "not met" and "not established" worded as "not found in the sources examined", never as proof of absence?
- Usage/cost if available: not recorded (`tasks/usage.jsonl` attempt 1).

## Independent review and gate result
