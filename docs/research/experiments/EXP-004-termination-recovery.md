# EXP-004 — Resource recovery on exit, ABEND, DETACH and memory termination

Run: OSE-202, `docs/research/2026-12-07-m2-experiments-start-and-recovery.md` (ten-case run `20261206T224507Z-1999`): **pass** as calibrated below: subpool 1, ENQ, DCB and grandchild released in ends 1–5; codes A03, user 1, 0C4, 13E, 000. Findings: the child's subpool 0 block stays with the driver; after an abnormal end 24–280 KiB more of subpool 0 is short when the driver inspects (C runtime storage by inference, not measured); step 5 (run `20261206T193429Z-642`): the helper's 4096 bytes of CSA still missing after the cancel and 60 s later.

Resolves: execution-model audit U-4 (all process models; spec §3.1 "reclaim resources on normal exit, ABEND, disconnect and restart"). Platform: MVS/CE guest, disposable image, lease held. Identity: one ordinary user, except step 5.

## Sketch
A driver ATTACHes a C child subtask (with `ECB=`) that acquires, in order, and records each:
- 64 KB in subpool 0 (shared with the driver under `SZERO=YES`) and 64 KB in subpool 1 (task-owned);
- an `ENQ` (`CLIBLOCK`, STEP) through libc370 `lock()`;
- an open sequential output DCB (`fopen` on a temporary data set);
- a libc370 thread of its own (`cthread_create_ex`).

The child then ends in one of four ways, one run each:
1. normal return;
2. `abort()` / ABEND U0001;
3. a program check (S0C4 on address 0);
4. the driver DETACHes it while it waits (`DETACH` without `STAE=YES`).

After each run the driver checks: largest obtainable block in subpools 0 and 1; `ENQ … RET=TEST` on the same name; whether the data set is closed and catalogued; whether the grandchild TCB is gone (`ASXBTCBS`); the child's `TCBCMP`.

Step 5, **only with human approval** (it ends an address space): the same child in a separate address space (EXP-002 procedure) is cancelled with `C jobname` while holding a 4 KB CSA block obtained by a trusted test helper. Measure CSA before and after.

## Calibration and controls (2026-12-06, human decision after run `20261206T180534Z-990`)
- **End 1 expects S A03, end 4 S 13E.** Both are findings of that run. End 1 returns with the grandchild still attached, and MVS ends such a task with SA03. Pinned libc370 `test/mvs/tstsubp.c:225` and `test/mvs/tstctwd.c` observe the same. End 4's `DETACH` has no `STAE=YES`, and pinned maclib370 `DETACH.macro` sends it straight to SVC 62 without the X'80' flag. 33E (IKJTCB `TCB33E`) belongs to the `STAE=YES` path, so the original 33E expectation was wrong for this invocation.
- **End 5, a true normal return.** The child ends its grandchild first: it posts the grandchild's ECB, spins on the grandchild's ATTACH ECB, then calls `cthread_detach` and `cthread_delete` (the join of `tstsubp.c`). Then it returns 0. Expected: no completion code (000).
- **Subpool 1 by paired controls.** Every end runs twice, each in its own job (a fresh job-step address space): once as above, and once as a control without the subpool 1 block (driver PARM `/NOSP1`). A subpool 0 total alone could not tell a held 64 KiB subpool 1 block from the C runtime's residue in the shared subpool 0 after an abnormal end (24 KiB missing after end 1, 280 KiB after ends 2–4). The control carries the same residue without the block. Subpool 1 of end *n* is judged from the difference between end *n* and its control: at "held" it must show the block (48–80 KiB) or the pair is inconclusive. After the end, released if within 16 KiB of zero, held if 48–80 KiB, inconclusive otherwise (`tests/experiments/exp4/analyze.py`).

## Measurements
Per end type: freed or still held, for each resource; completion code observed by the driver.

## Pass/fail
- **Pass:** subpool 1, ENQ, DCB and grandchild are released for ends 1–5, and the driver sees the right completion code (as calibrated above).
- **Finding (expected, documents behaviour):** subpool 0 storage obtained by the child stays with the driver (shared subpool); CSA from step 5 is not freed. Both feed the process-manager and resource-manager designs.
- **Fail:** driver ABENDs, or a resource stays held after the driver ends (then report as a defect with the job log).

## Cleanup
Delete the temporary data set; release any CSA through the helper; discard the image.
