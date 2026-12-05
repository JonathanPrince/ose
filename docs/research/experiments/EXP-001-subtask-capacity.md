# EXP-001 — Subtask creation cost and capacity in one address space

Run: OSE-201, `docs/research/2026-12-05-m2-experiments-unprivileged.md` (run `20261205T135938Z-332`): **invalid by this design's storage rule** (largest free block 1008 KiB lower after cleanup); latency and capacity recorded; a diagnostic outside this design (total-free probe, repeats) is reported there. The rule here is unchanged.

Resolves: execution-model audit U-1 (PM-A, PM-C). Platform: MVS/CE guest at the Sysgen pin, disposable image, lease held. Identity: one ordinary TSO user (for example MVSCE02) in batch. Authorized code: none.

## Sketch
A C program built with the pinned toolchain (`cc370`, libc370 `fcde4e88`), linked without `--rent`:

1. Records the private-area high-water mark before start: `GETMAIN` free space is not exposed directly, so it probes with conditional `GETMAIN RC` of halving sizes in subpool 0 and frees at once (the largest obtainable block).
2. Loop `i = 1..N` (N = 1, 10, 50, 100, then doubling until failure): `cthread_create_ex(worker, …, stack)` for stacks of 4 KB and 64 KB. Each worker posts a "started" ECB and waits on a "stop" ECB.
3. Times each create with `STCK` before `ATTACH` and after the "started" post.
4. At each step: the largest obtainable block again (private storage left), and `ASXBTCBS` (`IHAASXB.macro:32`) read from the address space's own ASXB.
5. Posts "stop" to all, waits for every end-of-task ECB, DETACHes.

## Measurements
Create latency (median, p95) per stack size; private storage per subtask (difference of probes / N); the N at which `cthread_create_ex` first returns NULL or ATTACH fails, with the return code; total CPU from SMF type 30 or the job log.

## Pass/fail
- **Pass (measurement valid):** every created subtask reaches "started" and ends RC 0 after "stop"; the program ends RC 0 or with a recorded failure at the capacity limit; the private-storage probe after cleanup is within 4 KB of the first probe.
- **Fail (invalidates the run):** any unexpected ABEND, a subtask that never posts, or storage not returned after cleanup (then EXP-004 owns the leak).
- No performance threshold: the numbers feed the M2 storage budget (spec §5).

## Cleanup
The program DETACHes every subtask before it ends. The job uses no common storage and no ENQ outside `CLIBLOCK` STEP scope. Discard the disposable image afterwards.
