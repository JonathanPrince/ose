# EXP-004 — Resource recovery on exit, ABEND, DETACH and memory termination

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

## Measurements
Per end type: freed or still held, for each resource; completion code observed by the driver.

## Pass/fail
- **Pass:** subpool 1, ENQ, DCB and grandchild are released for ends 1–4, and the driver sees the right completion code.
- **Finding (expected, documents behaviour):** subpool 0 storage obtained by the child stays with the driver (shared subpool); CSA from step 5 is not freed. Both feed the process-manager and resource-manager designs.
- **Fail:** driver ABENDs, or a resource stays held after the driver ends (then report as a defect with the job log).

## Cleanup
Delete the temporary data set; release any CSA through the helper; discard the image.
