# OSE-202 — M2 experiments that change the system or end an address space: EXP-002 and EXP-004
Status: CLAIMED (2026-12-05, coordinator; human approved A1, A2 and A3 in advance. Rework r1 for review r1 `d58f127` awaits re-review of gates G1, G2, G3; no EXP-004 guest run until G1 (ends 1-4) and G2 (step 5) pass)
Milestone: M2
Dependencies: OSE-008 (MERGED, designs); OSE-201 (shares harness and the storage probe; may run in parallel once its probe is reviewed)
Owner: coordinator (Claude Opus 5.5)
Risk: high (operator START, a `SYS2.PROCLIB` change on a disposable image, and in EXP-004 step 5 a cancelled address space holding CSA through a test helper)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-202-m2-experiments-start-and-recovery
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`, one per run; never `ose-sysgen-1`
Baseline commit: `62ae32d` (OSE-201 VERIFIED, review r4 `e6fe6f4`; rebased 2026-12-05 from `8ea0ca8`; head of `task/OSE-201-m2-experiments-unprivileged`, not yet merged: this card reuses its harness `tests/experiments/m2/` and storage probe; main `f1e9035`)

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

## Progress (2026-12-05)
- **EXP-002 development run `20261205T163237Z-1028`** (`sh tests/experiments/exp2/run.sh`, RC 1, volume `ose-g202-a`, clean shutdown; evidence `artifacts/evidence/ose-202/guest/runs/20261205T163237Z-1028/`). Not a run of record: built before the final `m2util.c` change (the summary lists later hashes), latencies at the 0.25 s poll resolution (all 250 ms), and the cleanup job was a JCL error (21-character programmer name; fixed, `tests/host/test_ose202_jcl.py` added), so `SYS2.PROCLIB(OSEXP2)` was not deleted on that volume (it is restored from the baseline before any reuse).
  - `S OSEXP2.Xnnn` and `P Xnnn` work. 25 instances started (ASVTMAXU 32, 7 assigned at baseline); the 26th: `IEE328I S COMMAND ABORTED`. Every instance wrote its WTO and ended by `P`.
  - CSA and SQA move in 4 KiB pages: 25 instances used 24 KiB CSA (about 1 KiB each) and 40 KiB SQA (about 1.6 KiB each).
  - After all ended and the ASIDs were free again: CSA back to the baseline; **SQA left 8 KiB below the baseline** (1540096 → 1531904 bytes). Beyond the design's 4 KB: the design's finding, and this card's escalation trigger. **Stopped; asking the human before continuing EXP-002** (a repeat would show whether it is lost per cycle or kept once).
  - **Human decision 2026-12-05:** continue EXP-002: rerun on a fresh disposable volume with repeated start/stop cycles (a diagnostic outside the design, `--cycles`, default 3; cycle 1 alone is the design's run) to tell SQA lost per cycle from SQA kept once.
- **EXP-002 run `20261205T170557Z-556`** (`DASD_VOLUME=ose-g202-c sh tests/experiments/exp2/run.sh`, commit `61f07f0`, RC 1, clean shutdown, 214 s; evidence `artifacts/evidence/ose-202/guest/runs/20261205T170557Z-556/`). Cycle 1 is the design's run; cycles 2-3 the approved diagnostic.
  - Same as the development run: 25 instances, the 26th `IEE328I S COMMAND ABORTED`, ASVTMAXU 32; every instance wrote its WTO and ended by `P Xnnn`; CSA 24 KiB and SQA 40 KiB for 25 (about 1 and 1.6 KiB each, 4 KiB page steps).
  - Latency: 23 of 25 `EXP2 UP` lines were first seen in the same 0.05 s poll as MVS's echo of the START, 2 in the next (send to UP: median 50 ms, max 101 ms); release (P to `$HASP395`): 50-51 ms. Both are **at the driver's resolution**: below about 0.1 s, not measured more finely.
  - **SQA after all instances ended (ASIDs back to 7): cycle 1 8 KiB below the baseline, cycle 2 60 KiB, cycle 3 60 KiB.** CSA back to the baseline every cycle. Peak SQA for 25 instances: 40 KiB (cycle 1), 88 KiB (cycle 2), 84 KiB (cycle 3). Reading (corrected by review R202-5): no further decrease was observed in cycle 3 (cycles 2 and 3 both end 60 KiB below the baseline), so SQA was not lost on every cycle of these three. That the level then holds, which pages stay out of `SQASPLFT` and which MVS component keeps them are open hypotheses beyond the three measured cycles. By the design's rule the run is **not valid: common storage not returned (the finding)**.
  - `proc_removed: False` in the run was a driver defect: it matched a bare `OSEXP2` line from the setup job's IEBUPDTE listing. The cleanup itself worked (`IDC0549I MEMBER OSEXP2 DELETED`, DELPROC and LIST RC 0000, OSEXP2 not among the 23 members listed). Fixed: `analyze.listds_members()` reads only the last LISTDS listing (host test); replayed on this run: removed.
- EXP-004 ends 1-4 and the step 5 helper are written and host-tested, not run: the ends wait for gate G1, step 5 for gate G2 (`tests/experiments/exp4/step5_gate.py`, called by `run.sh`).

## Handoff
- **Rework r1 (2026-12-05, review r1 `d58f127`; no guest run):**
  - **R202-1 (G1):** `exp4/analyze.py` fails closed. Every record of the end must be there once and well formed: the four PROBEs, ATTACH rc=0, READY posted=1, CHILD, GRAND, HELD, TCBCMP try=0, DETACH, DCB, SP0FREE, DATASET open=1, END last; ENDING and WAITED for ends 1-3, neither for end 4. Acquisition: the child's HELD now prints `ok=` (`exp4c.c`: 1 only if both blocks, the ENQ, the file, three records and the grandchild were obtained; it still posts ready so the driver never hangs) and needs `ok=1`, `lockrc=0`, `written=3`, nonzero fp/dcb/gtask, two distinct nonzero blocks; the held probe needs `lock=4` and `tcbs` = before + 2, the before probe `lock=0`. Relations: CHILD tcb = ATTACH tcb, CHILD/ENDING/END mode = the job's mode, DCB addr = HELD dcb, DCB open agrees with DCBOFLGS, SP0FREE addr = CHILD sp0. Completion: ends 1-3 need a posted ECB whose low 24 bits equal TCBCMP's (not ended with an end shown is contradictory); end 4 needs TCBCMP 0 before DETACH and a posted ECB after it. The job's RUN and CHECK steps must be RC 0000 (`step_rcs`). Otherwise `incomplete: ...`, never pass or fail; `exp4()` is `incomplete` unless all four ends are complete. Data set: end 1 must read back the 3 records (a fail otherwise); ends 2-4 report the count (records still in the C runtime buffer when the task is ended are lost: an observation, not a resource; a departure from the review's literal "three-record readback", stated here for the re-review). The driver's `end<n>_complete` checks gate `ok`. Found while doing this: the old analysis read end 4's code from TCBCMP before DETACH (0), so end 4 could never have passed.
  - **R202-2 (G2, P1):** the reviewer's first option. The address-driven FREE path is removed from OSEX4H, and the `OSEXP4F` procedure with it: the helper takes no address from outside and frees only the block it obtained itself (HOLD, if not cancelled within 10 minutes). Step 5 now measures CSA free at S5BASE, S5HELD, S5CANCEL and S5LATE (60 s later) with checked probes; outcome on complete evidence: "finding: CSA not freed by the cancel", "CSA freed by the cancel" or inconclusive. The block a cancel leaves stays until shutdown, and `run.sh` removes the volume after a step 5 run (each run restores a fresh one). **Design deviation:** EXP-004's cleanup says "release any CSA through the helper"; that release is dropped (R202-2), the image is discarded as the design also says.
  - **R202-3 (G2):** `tests/experiments/exp4/step5_gate.py`, called by `run.sh`: `review/OSE-202-rN@<commit>`; the local review branch must exist; the commit must be an ancestor of it and not its tip; the card on the branch must contain "G2: OSEX4H approved to run at `<commit>`" and the card at the commit must not; the G2 files (`step5-setup.jcl`, `step5-cleanup.jcl`, `exp4_guest.py`, `run.sh`, `step5_gate.py`) in the working tree must equal the commit. **Limit:** it checks structure, not identity: it cannot prove who wrote the review commit (one git identity for all commits); stated in the module and in a test.
  - **R202-4 (G3):** `exp2/analyze.py` fails closed. `checked_probe()` re-derives every probe from its own lines (RC 0000, SNAPs i=0,1,2 all read and in range, one PROBE with the job's tag, good=3, values = exp2p.c's median); probe tags unique, series BASE (running 0), steps (running = tag), END probes; ASVTMAXU the same in all; at least one instance; exactly one START without an instance, the last (the failure point), with its console lines; each instance a distinct STC, ASID and command, job OSEXP2, its own UP line, t_up after t_sent, exactly one stop of its STC; no stop of an instance the driver did not start. Common storage uses the absolute difference, and ASIDs not back to the baseline are part of the finding. `outcome`: valid / invalid / incomplete; the diagnostic cycles are checked the same way and reported with `complete` and `diagnostic_missing` (they never change the design's outcome). The driver's `evidence_complete` check gates `ok`. Replayed on run `20261205T170557Z-556`: complete, invalid (SQA 8192 bytes not returned after cycle 1; CSA 0; ASIDs 0), 25 instances, ASVTMAXU 32, latency 50/50/101 ms (min/median/max), release 50-51 ms; cycles 2 and 3 complete, SQA 61440 bytes below the baseline each.
  - **R202-5:** Progress wording narrowed (no further decrease observed in cycle 3; the plateau is an open hypothesis); the review request's latency claim corrected in place.
  - Commands: `python -m unittest discover -s tests/host -p "test_exp*_analyze.py"`, `-p test_step5_gate.py`, `-p test_ose202_jcl.py`, the full host suite, `python scripts/check_repo.py`, `git diff --check`: EXP-002/EXP-004 analysis 16 tests OK, gate 4 OK, JCL 2 OK, full host suite `Ran 380 tests`, OK, check_repo and diff RC 0; `sh tests/experiments/exp4/build.sh`: RC 0, no warnings (EXP4C changed). Not run: any guest run (gates closed); the assembly of the changed OSEX4H (it assembles only in the guest, in step 5's setup job).
- Usage/cost if available: not available (see `tasks/usage.jsonl`).

## Independent review and gate result

### Review request r1 — 2026-12-05 (pre-run, staged; coordinator)

**Range:** `62ae32d..c802ee3` on `task/OSE-202-m2-experiments-start-and-recovery`. `62ae32d` is OSE-201 VERIFIED (review r4 `e6fe6f4`); everything after it is OSE-202. Record the review on `review/OSE-202-r1` (card section, `docs/status.md`, `tasks/usage.jsonl`, as for OSE-201). Tier: high. Read first: this card (approvals A1–A3, escalation triggers, Progress), `docs/research/experiments/EXP-002-address-space-start.md`, `docs/research/experiments/EXP-004-termination-recovery.md`, AGENTS.md.

**Three separate verdicts, one per gate.** Each gate opens one action; a finding in one gate does not block the others.

| Gate | Opens | Files |
|---|---|---|
| G1 | running EXP-004 ends 1–4 (unauthorized) | `tests/experiments/m2/m2util.[ch]` (the change only), `tests/experiments/exp4/` except `step5-*.jcl` and the `--step5` path, `tests/host/test_exp4_analyze.py`, `tests/host/test_ose202_jcl.py` |
| G2 | running EXP-004 step 5 (**authorized code**: AGENTS.md requires this review) | `tests/experiments/exp4/step5-setup.jcl` (procedures and the OSEX4H source), `step5-cleanup.jcl`, the `--step5` path in `exp4_guest.py`, the `STEP5_REVIEW` gate in `exp4/run.sh` |
| G3 | accepting EXP-002 run `20261205T170557Z-556` as its run of record | `tests/experiments/exp2/`, `tests/host/test_exp2_analyze.py`, the run's evidence |

**Standard for every analysis (`exp2/analyze.py`, `exp4/analyze.py`):** the one OSE-201 was held to in reviews r1–r4 (R201-1, -4, -5). Missing, malformed, duplicated or mutually inconsistent evidence must give "incomplete", never an outcome; records must be bound to the actor and object the hypothesis names. **Author's note:** both analyses were written before R201-4/R201-5 and have not been brought up to that standard; expect findings of that class.

**G1: the any-subpool probe and EXP-004 ends 1–4**
- `m2util.c:74-160`: `sp_get`/`sp_free` generalise OSE-201's subpool-0 conditional GETMAIN/FREEMAIN to any subpool. Check the register sequence and where the subpool number goes against pinned libc370 `fcde4e88` `getmain.c` and the GETMAIN/FREEMAIN macro expansions in maclib370 `e85286a7`. Check that `m2_largest_free_k()`/`m2_total_free_k()` (subpool 0) behave exactly as the version accepted in OSE-201 review r2 (a refactor, not a change), and that `m2_freemain` returns its failure.
- `exp4c.c` (child): 64 KiB each in subpools 0 and 1, `lock()`, an unclosed `fopen` with 3 records, a grandchild that waits forever, then RETURN, `ABEND 1`, S0C4 (`SR 1,1; ST 1,0(,1)`) or DETACH by the parent. Does each end really do what EXP-004 ends 1–4 specify?
- `exp4d.c` (driver): ATTACH via EPLOC, 60 s timed wait, TCBCMP (TCB+X'10') read under `try`, DETACH; the DCB open flag (DCBOFLGS X'30', X'10'); FREEMAIN of the child's subpool-0 block by the driver. Is it right on MVS 3.8j that subpool 0 stays with the job-step task and subpool 1 goes with the child (the analysis assumes this: `SP1_SLACK_K=60`)? Is the read-back of the unclosed data set a valid test?
- `exp4/analyze.py`: expected completion codes (000/0, user 1, 0C4, 33E for DETACH of a running task: check 33E against the pinned sources), the slack, fail-closed behaviour.
- `exp4/jobs.py`, `deploy.jcl`: the data sets are only under the ordinary user's HLQ; the `CHECK` step (`COND=EVEN`) lists, prints and deletes the child's data set. Ends 1–4 must touch no system library.

**G2: OSEX4H, the authorized helper (step 5)**
- Source: `step5-setup.jcl:41-230`. IFOX00 assembly with SYS1.MACLIB + SYS1.AMODGEN; link with `SETCODE AC(1)` into SYS2.LINKLIB. Two procedures in SYS2.PROCLIB: `OSEXP4` (`PARM='HOLD'`, fixed) and `OSEXP4F` (`PARM='FREE=&A'`, only the address is variable).
- HOLD: `MODESET KEY=ZERO,MODE=SUP` only around `GETMAIN RC,LV=4096,SP=241`, the mark (`C'OSEX4H01'` + STCK) and the self-FREEMAIN after `STIMER WAIT` (10 min). Verify the key-0 window: nothing else stored in key 0, problem state restored on every path.
- FREE: parses hex, requires doubleword alignment, the whole 4096 bytes inside CSA (CVT+X'230' CVTGDA → GDA+8 CSAPQEP → PQEREGN +X'18', PQESIZE +X'14'), and the mark, before a conditional FREEMAIN. Questions: can it be made to free or write any storage it did not obtain? Is one PQE the whole of CSA on this system, or can CSA have several PQEs (a block in another one would be refused, which is safe; anything accepted wrongly would not be)? Can it ABEND in key 0 / supervisor state, and what is left then (there is no ESTAE)?
- Exposure: an AC(1) module in SYS2.LINKLIB (check whether SYS2.LINKLIB is APF-authorized on the pinned MVS/CE image), startable from the operator console. It exists only between `OSE4XS5S` and `OSE4XS5C`. Cleanup runs in `finally` and is checked from the cleanup job's own `LISTDS` output (`exp2/analyze.py listds_members`). Disposable volume only, under a lease.
- WTO list form: the `ORG` offsets of ACT/CSA/RC (`MSG+4+16`, `+25`, `+37`) against the text.
- Gate: `exp4/run.sh` runs step 5 only when `STEP5_REVIEW=review/OSE-202-...@<commit>` names an existing commit. **If G2 passes, state in the review: "G2: OSEX4H approved to run at `<task commit>`"**, so the run can cite it. Any later change to the G2 files needs a new review.

**G3: EXP-002 and its run**
- `osexp2.c` (the fixed START program), `exp2p.c` (the probe: CVT+X'22C' CVTASVT, ASVT X'200'/X'204'/X'210', GDA CSAPQEP and SQASPLFT +X'1C', FBQE chain; check the offsets against pinned AMODGEN), `setup.jcl` and `cleanup.jcl` (OSEXP2 added to and deleted from SYS2.PROCLIB), `exp2_guest.py` (escalation check: each started task's `$HASP373` names OSEXP2; command echo and resend; 0.05 s poll), `exp2/analyze.py` (validity rule uses cycle 1 only; cycles 2–3 are a diagnostic outside the design, approved by the human after the SQA escalation).
- Evidence (local, not in git): `artifacts/evidence/ose-202/guest/runs/20261205T170557Z-556/`. sha256: `summary.txt` `897c9c4e…4523`, `run/result.json` `7ed52ed4…0963`, `run/mvslog.txt` `371ea7b1…74d3`, `run/prt00e.txt` `acdf8d25…bb8b`, `run/hercules.log` `327e95ff…7ba7d`. The earlier run `20261205T163237Z-1028` is development only (exp2 rebuilt during it); it is not evidence.
- Claims to check against the evidence: 25 instances before `IEE328I`, ASVTMAXU 32; about 1 KiB CSA and 1.6 KiB SQA per address space; SQA 8 / 60 / 60 KiB below baseline after cycles 1–3 while CSA and ASIDs return fully; the run is invalid by the design's 4 KB rule; start and stop latency below the 0.05 s poll resolution [corrected by review R202-5: below about 0.1 s; send to UP 50–101 ms, stop to ended 50–51 ms at a 50 ms poll]; OSEXP2 deleted (`IDC0549I`). Is "SQA kept up to a level, not lost every cycle" a fair reading of three cycles, or more than they support? Note the RC 1 of the run came from the old `proc_removed` check (fixed at `c5af6af`, replayed).
- Redaction: no guest password value in any saved file (count occurrences only; never print a value).

**Commands (expected RC 0):** `python -m unittest discover -s tests/host -p "test_exp*_analyze.py"`, `python -m unittest discover -s tests/host -p test_ose202_jcl.py`, `python -m unittest discover -s tests/host` (author: 358 run, 16 skipped at `62ae32d`; plus the OSE-202 tests), `python scripts/check_repo.py`, `git diff --check 62ae32d..c802ee3`. Optional: the compile check of `exp2/build.sh` and `exp4/build.sh` in the pinned tools image.

**Not for the reviewer:** no step 5 run, no OSEX4H in any guest, no shared-guest change, no merge or push. A guest repeat of G1 or G3 only on a fresh disposable volume under a lease.

### Review r1 — 2026-12-05 (`review/OSE-202-r1`)

Reviewed `62ae32d..c802ee3` independently at the high tier. **Changes requested on G1, G2 and G3; none of the three gates is open.** A finding in one gate does not block re-review or correction of either other gate.

#### G1 — changes requested

- **R202-1 (P2), `tests/experiments/exp4/analyze.py:65-103`, `tests/experiments/exp4/exp4c.c:69-85`: EXP-004 ends 1–4 can pass without proving that the named resources were acquired or that complete, consistent evidence was produced.** The child posts READY even if either GETMAIN, the ENQ, `fopen` or grandchild creation failed. The analyzer does not require the ATTACH, CHILD, HELD, READY, DCB, SP0FREE or DATASET records; it ignores the required “held” preconditions (`lock=4`, two extra TCBs), does not bind END/CHILD mode to the requested mode, and treats a missing/malformed DCB `try` as released. Independent synthetic replay still returned `pass` after removing all acquisition records, the DCB, SP0FREE or DATASET record, after making the ENQ never held or the grandchild never appear, and after changing `END mode=1` to mode 4. Require successful acquisition and one well-formed record for every named resource, exact mode/TCB/address relations, internally consistent completion records, the CHECK step and three-record readback, and make missing, malformed, duplicated or contradictory evidence `incomplete`, never pass/fail.

The generalized GETMAIN/FREEMAIN register sequence matches pinned libc370 `getmain.c:59-64,154-158` and the pinned macro expansions; `m2_freemain` propagates R15. The subpool-0 refactor is unchanged in behaviour from OSE-201, ATTACH defaults `SZERO=YES`, and the pinned libc370 `tstsubp.c` establishes the intended subpool-0/shared and subpool-1/task-owned distinction. Pinned `IKJTCB.macro`/libc370 sources support S33E for force-DETACH of a live subtask. Ends 1–4 use only the ordinary user's data set plus the private experiment load library and do not modify a system library. These source checks do not overcome R202-1's fail-open oracle.

#### G2 — changes requested; OSEX4H is not approved to run

- **R202-2 (P1), `tests/experiments/exp4/step5-setup.jcl:121-147`: FREE can clear and FREEMAIN storage that it cannot prove is still the canceled HOLD instance's allocation.** The only ownership token checked is the public eight-byte `OSEX4H01` marker; the stored STCK is not checked, and neither value proves current allocation ownership. SP241 storage is reused without being zeroed (also documented in the pinned UFSD implementation), so if CANCEL returned the block and another owner received it before OSEXP4F, the old marker could remain and OSEX4H would clear eight bytes and issue FREEMAIN against the new owner's block. This is exactly the state the experiment is trying to distinguish. FREEMAIN can also fail or ABEND after the marker is cleared; there is no recovery path, so cleanup can leave an unmarked block. Remove the address-driven FREE path and discard the disposable volume, or provide a source-backed ownership mechanism that cannot accept reallocated/unowned CSA and a reviewed recovery path. A marker alone is not such a mechanism.
- **R202-3 (P2), `tests/experiments/exp4/run.sh:31-36`: the independent-review gate is trivially bypassable.** Any existing commit passes when paired with a syntactically plausible invented string such as `review/OSE-202-fake@<task-commit>`; the named review ref need not exist or contain the commit, and no G2 approval record is checked. Validate the actual review ref/commit relationship and the exact recorded G2 approval before enabling `--step5`.

SYS2.LINKLIB is APF-authorized in the pinned image, the WTO list-form offsets (ACT +16, CSA +25, RC +37) match the text, and checking only the first CSA PQE is a safe false-negative for a block in another PQE. The HOLD paths restore problem state/key on their explicit branches. Those points do not make FREE safe. No G2 approval sentence is issued by this review.

#### G3 — changes requested

- **R202-4 (P2), `tests/experiments/exp2/analyze.py:50-143`: EXP-002's analyzer does not meet the required fail-closed evidence contract.** It accepts the first PROBE without requiring three valid SNAPs, `good=3`, probe RC 0000, unique tags or complete/ranged fields; it does not require any instance, a START failure, one-to-one distinct START/UP/STOP/END bindings, or returned ASIDs. It checks only positive common-storage deficits, although “within 4 KB” is an absolute difference. Independent synthetic replay classified as valid: zero starts and stops; final CSA/SQA 99,900 bytes above baseline; and two ASIDs still assigned. Require the complete designed series and actor bindings, validate every field and relationship, use absolute common-storage differences, and classify incomplete/corrupt/duplicate evidence as incomplete rather than a valid outcome. Replay the saved run after the fix.
- **R202-5 (P3), `tasks/OSE-202-m2-experiments-start-and-recovery.md:64-65,112`: narrow two evidence claims.** The saved send-to-UP values are 50–101 ms and stop-to-ended values 50–51 ms at a 50 ms polling interval; the Progress wording “below about 0.1 s, not measured more finely” is fair, but the review-request claim “below the 0.05 s poll resolution” is false. Cycles 2 and 3 both end 60 KiB below baseline, which supports “no further decrease was observed in cycle 3,” not that particular pages stayed out or that a plateau “then stays.” Keep the latter as an open hypothesis beyond the three measured cycles.

The saved run's five hashes match the request. Independent evidence reading confirms 25 distinct OSEXP2 instances, `$HASP373 OSEXP2`, UP and STOP/END records, the 26th `IEE328I`, ASVTMAXU 32, cycle-end SQA deficits 8/60/60 KiB, full CSA/ASID return, and `IDC0549I MEMBER OSEXP2 DELETED`; the old `proc_removed` result is a parser defect, not failed cleanup. The design outcome is invalid because cycle 1 leaves 8 KiB SQA, as reported. Both guest password values occur zero times in the saved evidence. “Not lost every cycle” is supported specifically by no additional deficit from cycle 2 to 3; longer-term behavior and ownership are not established.

Checks: focused EXP-002/EXP-004 analyzer suite 13 tests OK; OSE-202 JCL suite 2 tests OK; full host suite 373 tests OK (16 skipped); `python scripts/check_repo.py` and `git diff --check 62ae32d..c802ee3` returned 0. No guest, EXP-004 end, OSEX4H, system-library change, lease, merge or push. The optional compile repeat was not run; the isolated review worktree has no private toolchain/cache, and the findings do not depend on compilation.

### Review r2 — 2026-12-05 (`review/OSE-202-r2`)

Focused re-review of `d58f127..3339aaf` at the high tier. **G2 is VERIFIED and open at the reviewed task commit. G1 and G3 still require changes and remain closed.**

G2: OSEX4H approved to run at `3339aaf`

#### G1 — changes requested

- **R202-6 (P2), `tests/experiments/exp4/analyze.py:139-184,217-237`: the rewritten EXP-004 oracle still accepts mutually inconsistent or unsuccessful termination evidence as `pass`.** Independent altered-evidence replay accepted `DETACH rc=8`; accepted `HELD tcbs=99` and `GRAND tcbs=99` while the held probe still reported 7; and does not bind the GRAND TCB to the `CTHDTASK` returned in `HELD gtask`. The last relation cannot be checked from the current records: pinned libc370 defines `gtask` as a `CTHDTASK *`, not its TCB, so the child must record `cthread_get_tcb(gtask)` or an equivalent common identifier. Require successful DETACH and internally consistent child/grandchild/held/probe identities and counts; add altered-evidence regressions. Under the card's fail-closed rule these cases are incomplete, not pass. R202-1 is therefore only partly closed and G1 does not open.

The acquisition `ok=1`, required records, mode/address/completion relations, job step RCs and normal-return data-set readback added by this rework otherwise close the r1 examples. The generalized storage source conclusions from r1 are unchanged.

#### G2 — VERIFIED

R202-2 and R202-3 are closed. OSEX4H has no address input and no FREE function or procedure. Its only accepted parameter is the fixed `HOLD`; if it survives the wait it FREEMAINs only the address it obtained and retained in R5. The key-0/supervisor windows cover GETMAIN plus the mark and the self-FREEMAIN, with explicit restoration on the GETMAIN-RC and normal paths. A cancelled allocation is never touched again: the result is measured, the authorized module/procedure are removed, the guest shuts down, and `run.sh` removes the disposable volume before its exit trap releases the lease. The fixed procedure, AC(1) link, APF premise and WTO offsets remain as checked in r1.

`step5_gate.py` now requires a real local `review/OSE-202-rN` branch, an approved ancestor commit followed by a review commit, this exact approval line absent from the task commit and present on the review tip, and byte identity of every G2 file in the working tree to the approved commit. Focused tests cover the former invented-ref bypass, missing/non-ancestor/tip commits, prewritten approval and committed/uncommitted G2 changes. Its documented identity limit is acceptable within the repository's independent-review process. Any G2-file change after `3339aaf` revokes this approval.

#### G3 — changes requested

- **R202-7 (P2), `tests/experiments/exp2/analyze.py:127-201`: the rewritten EXP-002 oracle still does not bind the complete event series or each stop/failure to its evidence.** Independent altered-evidence replay still returned `valid` with: an extra start and stop assigned to a cycle that has no probes (silently ignored); three started instances but a final step labelled/running `N2`; the final `END0` event saying 99 instances were running; an arbitrary unrelated line as the sole evidence of the failed START; and a stop whose command targets `SOMEBODYELSE`. The analyzer trusts the stop event's `stc`, `how` and times without a saved/matched `EXP2 END` and `$HASP395` line. Require all event cycle numbers to belong to the exact expected cycle set, bind the last step count to the started/live set and the final probe to zero live instances, validate the failure message, and retain/re-derive each stop from its command echo, matching `EXP2 END` and `$HASP395` records. Diagnostic cycles must also have the same started count as cycle 1 before their claims are complete. Add altered-evidence regressions. R202-4 is therefore only partly closed and G3 does not open.

The unchanged saved run and all five hashes replay as the author reports: complete under the current oracle, 25 instances, ASVTMAXU 32, latency 50/50/101 ms, release 50–51 ms, cycle-1 outcome invalid from 8192 bytes of SQA not returned, and cycles 2 and 3 each 61440 bytes below baseline. The R202-5 wording corrections are accurate. These observations do not waive R202-7's fail-closed requirement.

Checks: focused analyzers 16 tests OK; step-5 gate 4 OK; JCL 2 OK; full host suite 380 OK (16 skipped); `python scripts/check_repo.py` and `git diff --check d58f127..3339aaf` returned 0. The first full-suite attempt was invalid because the Windows sandbox denied Git Bash/MSYS named-object creation; the clean result is the outside-sandbox rerun. No guest, EXP-004 end, OSEX4H, system-library mutation, lease, merge or push.
