# M2 experiments that start or end address spaces: EXP-002 and EXP-004 (OSE-202)

- **Task:** OSE-202 (milestone M2). Designs (OSE-008): `docs/research/experiments/EXP-002-address-space-start.md` and `EXP-004-termination-recovery.md`. EXP-004's design gained one section, "Calibration and controls", by the human's decision of 2026-12-06; its pass rule is otherwise unchanged. EXP-002's design is unchanged.
- **Platform:** MVS/CE restored from the OSE-009 baseline snapshot `h009-base-20261127t165549z-1614` into a disposable volume for every run (`ose-g202-a`, `-b`, `-c`), under the guest lease. Toolchain pins from `dependencies.lock.json`: cc370 `802dde1c`, libc370 `fcde4e88`, maclib370 `e85286a7`.
- **Approvals:** the human approved A1 (EXP-002: `OSEXP2` in `SYS2.PROCLIB` and operator STARTs), A2 (EXP-004 ends, unauthorized) and A3 (EXP-004 step 5: an authorized CSA helper) on 2026-12-05, before the work. Independent reviews: three gates (G1 EXP-004 ends, G2 the step 5 helper, G3 EXP-002 and its run), reviews r1–r7 on `review/OSE-202-r1`…`r7`, recorded on the task card.
- **Harness:** `tests/experiments/exp2/` and `tests/experiments/exp4/` (programs, `build.sh`, JCL, guest driver, `analyze.py`, `run.sh`); host tests `tests/host/test_exp2_analyze.py`, `test_exp4_analyze.py`, `test_step5_gate.py`, `test_ose202_jcl.py`. Both analyses fail closed, to the standard OSE-201 was held to: missing, malformed, duplicated or contradictory evidence gives "incomplete", never an outcome.
- **Redaction:** both guest passwords (MVSCE01, MVSCE02) occur 0 times in the evidence of every run cited here (6 files each; counted, never printed).

## Runs of record

| Experiment | Run | Command | Result | Evidence sha256 (local, `artifacts/evidence/ose-202/guest/runs/<run>/`) |
|---|---|---|---|---|
| EXP-002 | `20261205T170557Z-556` (accepted, review r5) | `DASD_VOLUME=ose-g202-c sh tests/experiments/exp2/run.sh` | complete; **invalid** (the design's finding) | `summary.txt` `897c9c4e…4523`, `run/result.json` `7ed52ed4…0963` |
| EXP-004 ends 1–5 and controls | `20261206T224507Z-1999` (accepted, review r7) | `sh tests/experiments/exp4/run.sh 1,2,3,4,5,6,7,8,9,10` | complete; **pass** (as calibrated) | `summary.txt` `681a483c…cc68`, `run/result.json` `772a923a…32c5` |
| EXP-004 step 5 | `20261206T193429Z-642` (run by the human) | `STEP5_REVIEW=review/OSE-202-r2@3339aaf sh tests/experiments/exp4/run.sh` | complete; **finding: CSA not freed by the cancel** | `summary.txt` `cb9587ac…53da`, `run/result.json` `82f397df…add2` |

Other runs: `20261205T163237Z-1028` (EXP-002 development; not evidence) and `20261206T180534Z-990` (EXP-004 ends 1–4 under the first oracle; its results led to the calibration below and are repeated exactly by the ten-case run). All hashes of every run are on the task card.

## EXP-002 — address spaces by START

`S OSEXP2.Xnnn` started one instance per command (each with its own identifier, so that each can be stopped alone with `P Xnnn`), toward targets of 1, 5, 10, 20 and 30 running instances (the design's steps), probing at each, until a START failed. A read-only probe (EXP2P) took three snapshots of CSA free (the `CSAPQEP` free-block chain), SQA left (`SQASPLFT`) and assigned ASIDs (ASVT) and kept the median.

- **Capacity:** 25 instances (probed at 1, 5, 10, 20 and 25 running). The 26th START was refused: `IEE328I S COMMAND ABORTED`. ASVTMAXU is 32 and 7 ASIDs were assigned at the baseline, so the limit reached is the ASID count (7 + 25 = 32), not storage.
- **Every instance** wrote its WTO (`EXP2 UP`) and ended by `P Xnnn`.
- **Common storage per address space:** CSA and SQA move in 4 KiB pages. 25 instances used 24 KiB of CSA and 40 KiB of SQA: about 1 KiB and 1.6 KiB each.
- **Latency:** send of the START to the instance's WTO: median 50 ms, p95 and max 101 ms (n = 25). `P` to `$HASP395`: 50–51 ms. Both are at the driver's 50 ms polling resolution: below about 0.1 s, not measured more finely.
- **After all instances ended** (ASIDs back to 7): CSA back to the baseline; **SQA 8192 bytes below the baseline**. By the design's 4 KB rule the run is **invalid: common storage not returned** (the design's finding, feeding EXP-004 and the resource-manager decision).
- **Diagnostic outside the design** (two more cycles of 25, approved by the human after the escalation on SQA): SQA after cycles 2 and 3 was 61440 bytes below the baseline each time; CSA and ASIDs returned fully. No further decrease was seen in cycle 3, so SQA was not lost on every cycle of these three. Whether the level then holds, and which MVS component keeps those pages, was not measured.
- **Evidence binding:** every recorded command is bound one-to-one, in send order, to the console's own echo of it (151 experiment commands: 76 STARTs, 75 stops), and its evidence ($HASP373, WTO, END, $HASP395) lies in its own span (reviews R202-7, -8, -9).
- **Cleanup:** `OSEXP2` deleted from `SYS2.PROCLIB` (`IDC0549I`), checked from the cleanup job's own listing; the image was discarded.
- **Deviation:** the design stops instances with `F OSEXP2,STOP`; with 25 instances of one procedure the run used identifiers (`S OSEXP2.Xnnn`, `P Xnnn`) so that each stop names one instance.

## EXP-004 — resource recovery on return, ABEND, S0C4 and DETACH

A driver (EXP4D) ATTACHes a C child (EXP4C) that takes 64 KiB in subpool 0 (shared with the driver) and 64 KiB in subpool 1, an ENQ through libc370 `lock()`, an open output DCB with 3 records written and never closed, and a libc370 thread of its own (the grandchild). Each case is one job, so one job-step address space.

**Calibration (human decision 2026-12-06, after run `20261206T180534Z-990`; reviewed in r6).** The first run gave two codes the first oracle did not expect. Both are findings, and the oracle now expects them for this harness:
- **End 1, return with the grandchild still attached: S A03**, not 000. MVS ends a task that returns with a subtask still attached with SA03; pinned libc370 regressions observe the same (`test/mvs/tstsubp.c:225`, `test/mvs/tstctwd.c`). The design's "normal return" is therefore not a clean task end in this harness.
- **End 4, DETACH of the waiting child without `STAE=YES`: S 13E**, not 33E. Pinned maclib370 `DETACH.macro` sends an omitted or `NO` `STAE` straight to SVC 62; only `STAE=YES` sets the X'80' flag, and 33E (IKJTCB `TCB33E`) belongs to that path.
- **End 5 (added): a true normal return.** The child ends its grandchild first (posts it, waits for its end-of-task ECB, `cthread_detach`, `cthread_delete`: the join of `tstsubp.c`), then returns 0. Expected: 000.
- **Subpool 1 by paired controls (added).** In the first run, subpool 0's total was 24 KiB short after end 1 but 280 KiB short after ends 2–4. The extra 256 KiB is private storage missing from the shared subpool 0 after an abnormal end (we infer, without having measured it, that it is the child's C runtime storage), and a total alone cannot tell that from a 64 KiB subpool 1 block. So every end also runs as a control without the subpool 1 block (cases 6–10), and subpool 1 is judged from the difference between end and control: it must show the block while held (48–80 KiB) and is released if the difference after the end is within 16 KiB of zero.

**Results (run `20261206T224507Z-1999`; every case complete; outcome pass):**

| | End 1 RETURN | End 2 ABEND | End 3 S0C4 | End 4 DETACH | End 5 JOIN |
|---|---|---|---|---|---|
| Completion code seen by the driver (control the same) | S A03 | user 1 | S 0C4 | S 13E | 000 |
| ENQ (`testlock` 4 → 0) | released | released | released | released | released |
| DCB (open flag) | released | released | released | released | released |
| Grandchild (TCBs 5 → 7 → 5) | released | released | released | released | released |
| Subpool 1 against the control: held / after the end | 64 / 0 KiB: **released** | 64 / 0 KiB: **released** | 64 / 0 KiB: **released** | 64 / 0 KiB: **released** | 64 / 0 KiB: **released** |
| Subpool 0 total still missing after the driver freed the child's block (same in the control) | 24 KiB | 280 KiB | 280 KiB | 280 KiB | 0 KiB |
| Child's subpool 0 block | kept by the driver | kept | kept | kept | kept |
| Records read back from the unclosed data set | 3 | 0 | 0 | 0 | 3 |

- **The design's expected finding:** the child's subpool 0 block stays with the driver in every case; the driver's FREEMAIN of it returned 0.
- **Residue after an abnormal end (measured):** when the driver inspected, after the child's end and before the driver and job step ended, the subpool 0 total was still 24 KiB short after A03, 280 KiB after ABEND, S0C4 and DETACH, and 0 after JOIN. It is the same with and without the subpool 1 block, so it goes with the end, not with the block. **Inference, not measured:** it is storage the child's C runtime obtained and did not free because the task did not end through its normal return. Which allocations make it up, and whether it is returned when the job step ends, was not measured.
- **Records (measured):** after ends 1 and 5, 3 of 3 records were read back; after ends 2–4, 0 of 3. In every case the DCB's open flag was off when the driver inspected it. **Inference:** the records were still in the C runtime's buffer when the task ended without its normal return, and the system closed the DCB at task end. An observation, not a held resource.
- **JOIN:** both JOIN cases report `cthread_detach` rc 0 with one TCB fewer than while held.
- **Repeatability:** the earlier run `20261206T180534Z-990` and the ends 1–4 inside the step 5 run gave the same codes and the same totals (24 / 280 / 280 / 280 KiB), under the first oracle.

## EXP-004 step 5 — cancelling an address space that holds CSA

Run by the human after the G2 review approved the helper (`review/OSE-202-r2@3339aaf`; `tests/experiments/exp4/step5_gate.py` checked the approval and the byte identity of the reviewed files before the run).

- The authorized helper OSEX4H, started as `S OSEXP4`, obtained 4096 bytes of CSA (subpool 241) and waited. `C OSEXP4` ended its address space (`$HASP395`).
- CSA free: 4096 bytes below the baseline while held; **still 4096 bytes below after the cancel, and 60 s later**. Outcome: **finding: CSA not freed by the cancel**, the design's expected finding.
- **Deviation:** the design's cleanup releases the CSA through the helper. Review R202-2 removed the helper's FREE path (an address-driven free could not prove the block was still the helper's), so nothing was freed. The block went with the volume, which `run.sh` discarded after the run; the human confirmed it absent. The helper and its procedure were deleted from `SYS2.LINKLIB` and `SYS2.PROCLIB` before shutdown, checked from the cleanup job's own listing.

## What this means for M2 (input to OSE-203 and OSE-205; no decision here)
- **Per address space started by START:** about 1 KiB of CSA and 1.6 KiB of SQA, under about 0.1 s to the first WTO (at the 50 ms resolution), and an ASID: on this image 25 more address spaces is the limit (ASVTMAXU 32). SQA is not fully returned after they end (8 KiB after one cycle, 60 KiB after the second and third).
- **Measured, within one job step:** on every end tested, the child's subpool 1 block, ENQ, open DCB and grandchild were no longer held when the parent inspected, after the child's end and before the parent ended. This does not show which component released each: on a clean return (end 5) the child's own join and its C runtime's exit ran first, and on the abnormal ends we infer, without having traced it, that MVS end-of-task processing did. The child's 64 KiB subpool 0 block stayed and could be freed by the parent. After an abnormal end a further 24–280 KiB of subpool 0 stayed short, which the parent was not told about (its source is the inference above). What remains after the job step ends was not measured.
- **A clean return needs the program to end its own threads first;** otherwise MVS ends it with S A03. DETACH without `STAE=YES` gives S 13E.
- **Measured, one run:** the 4096 bytes of subpool 241 CSA that OSEX4H obtained were still missing after `C OSEXP4` ended its address space, and still 60 s later. That is one allocation, one cancel, one run. Whether other CSA allocations behave the same, and whether these bytes stay lost until IPL, was not measured. **Inference for design:** an OSE component that takes CSA should not count on a cancel to free it, and should plan its own recovery (a resource manager).

## Not done
- What makes up the subpool 0 residue after an abnormal end (C runtime heap, stack, file buffers) was not measured.
- SQA beyond three START/stop cycles, and which MVS component keeps those pages, was not measured.
- `DETACH ...,STAE=YES` of a live subtask (the 33E path) was not run.
- Which component (MVS end-of-task processing, the C runtime, the program) released each EXP-004 resource was not traced.
- The step 5 CSA after more than 60 s, other CSA subpools or sizes, and other ways of ending the address space were not measured.
- Start latency below the 50 ms poll resolution was not measured.
