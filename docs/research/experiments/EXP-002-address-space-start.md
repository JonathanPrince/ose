# EXP-002 — Address space by START: cost and capacity

Run: OSE-202, `docs/research/2026-12-07-m2-experiments-start-and-recovery.md` (run `20261205T170557Z-556`): **invalid by this design's rule: common storage not returned** (SQA 8192 bytes below the baseline after all 25 instances ended; CSA and ASIDs returned). 25 instances (the ASID limit, ASVTMAXU 32), about 1 KiB CSA and 1.6 KiB SQA each, start and stop below about 0.1 s. Deviation: instances started with identifiers and stopped with `P Xnnn` (see the note). The rule here is unchanged.

Resolves: execution-model audit U-2 (PM-B, PM-C with a launcher). Platform: MVS/CE guest, disposable image, lease held. Authorized action: operator START from the Hercules console (an operator action, not new code); **human approval needed** because it changes `SYS2.PROCLIB` on the disposable image.

## Setup
A procedure `OSEXP2` in `SYS2.PROCLIB` on the disposable image that runs a trivial C program: it posts nothing, writes one WTO with its ASID and start time (`STCK`), then waits for `F OSEXP2,STOP` (or ends after a fixed `STIMER` of 10 minutes).

## Sketch
1. Before: record common storage with a read-only, unauthorized probe program: SQA left from `SQASPLFT`, and free CSA by summing the free-block chain from `CSAPQEP` (`amodgen/IHAGDA.macro:28, 33`, reached through `CVTGDA`, `amodgen/CVT.macro:910`). The chain is read without a lock, so each value is an approximate snapshot; take three and keep the median. Record the maximum number of address spaces, `ASVTMAXU` (`amodgen/IHAASVT.macro:31`, through `CVTASVT`, `CVT.macro:908`).
2. Issue `S OSEXP2` from the console 1, 5, 10, then in steps of 10 until START fails or the system reports no ASIDs. Record the console time of the command and the WTO time.
3. After each step: the same common-storage snapshot; count of assigned ASIDs from the ASVT entries (`ASVTENTY`, `IHAASVT.macro:37`).
4. `P`/`F …,STOP` each instance; record time until the ASID is free again.

## Measurements
Command-to-WTO latency (median, p95); CSA and SQA per address space; maximum concurrent instances and the failure message; time to release.

## Pass/fail
- **Valid run:** every started instance writes its WTO; every stopped instance ends; common storage after the last stop is within 4 KB of the baseline.
- **Finding:** common storage not returned after all instances end (feeds EXP-004 and the resource-manager decision).
- Instances run as STC/STCGROUP (RAKF default). The program does nothing with that authority; no user code runs in them.

## Cleanup
Stop every instance, delete `OSEXP2` from `SYS2.PROCLIB`, discard the disposable image.
