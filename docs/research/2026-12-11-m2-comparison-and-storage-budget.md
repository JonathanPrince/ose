# M2 comparison of process models and measured storage budget (OSE-205)

- **Task:** OSE-205 (milestone M2 gate). Documentation only: no new experiment, code or guest run. Every number below is copied from a merged findings note, task card or saved guest `result.json`, and names its run id and evidence path. Nothing here was measured on a host mock.
- **Evidence roots (local, not committed):** `artifacts/evidence/ose-201/`, `ose-202/`, `ose-203/`, `ose-204/` (`guest/runs/<run>/`). Findings notes: `2026-12-05-m2-experiments-unprivileged.md` (OSE-201), `2026-12-07-m2-experiments-start-and-recovery.md` (OSE-202), `2026-12-07-exp008-task-key-isolation.md` (OSE-206), `2026-12-07-process-prototype-design.md` (OSE-203), `2026-12-10-bounded-pipe-design.md` (OSE-204).
- **Labels:** *observed* (a guest run measured it), *documented* (pinned source or manual), *by construction* (a compile-time constant of reviewed code, checked by the cc370 build), *inference* (not measured). A figure from a run that its design rule declared invalid carries the label **invalid-run**.
- **Platform:** MVS/CE from the OSE-009 baseline snapshot, one disposable volume per run, pins from `dependencies.lock.json` (libc370 `fcde4e88`, maclib370 `e85286a7`). All figures are for this image; none is a general MVS 3.8j bound.

## 1. The three models against the evidence

The models are those of OSE-008 X-4 and ADR 0009: **PM-A** a TCB per process for many users in one address space; **PM-B** an address space per process; **PM-C** an address space per user (the user's TSO session) with a TCB per process.

| Question (spec §5) | TCB in one address space (PM-A; also PM-C inside one user) | Address space (PM-B; also PM-C between users) |
|---|---|---|
| Isolation between units | **None.** Unauthorized EXPB read all 4096 bytes of A1's `malloc` block and overwrote them without error (EXP-003 H-3b, observed, run `20261205T135938Z-332`). No supported way gives tasks of one V=V address space different keys 9–15 (EXP-008 Phase A, P8-1 not met, documented). | Separate private areas (documented, ADR 0009). No cross-memory facility found in the inspected structures, and none enabled in the emulator's S/370 facility table (EXP-006, observed, run `20261205T135938Z-332`; not proof of absence). Common storage (CSA/SQA) stays shared. Not tested as a security boundary: that is M3. |
| Own program copy and C runtime | Yes: separate module copies and PPA/CRT/GRT per program (EXP-003 H-3a, H-3c, observed). | Yes, by construction of separate address spaces. |
| Creation time | **About 1 ms** per create and dispatch: median 868–1320 µs, p95 1033–1761 µs over n = 1…1600 (EXP-001, **invalid-run** `20261205T135938Z-332`). | **Under about 0.1 s** from START to the instance's first WTO: median 50 ms, p95 and max 101 ms, n = 25, at the driver's 50 ms polling resolution (EXP-002, run `20261205T170557Z-556`, design verdict invalid on its storage rule). |
| Concurrent capacity | **977** subtasks with 4 KiB stacks, **114** with 64 KiB stacks, in an 8 MiB batch region; the create failed when private storage ran out, not at a TCB limit (EXP-001, **invalid-run**). The OSE prototype is limited first by its own constants: 8 process slots, one running instance per module name (ADR 0013; by construction). | **25** more address spaces: the 26th START was refused (`IEE328I`) because ASVTMAXU is 32 and 7 ASIDs were in use at the baseline (EXP-002, observed). Whether ASVTMAXU can be raised on this image was not examined. |
| Private storage per unit | About **7.5 KiB** of region per subtask with a 4 KiB stack (7.14–8.0 KiB across the series; EXP-001, **invalid-run**). The module and its own C runtime come on top and were not measured separately. | Not measured (each address space has its own region). |
| Common storage per unit | None measured (subtasks take no CSA unless authorized; EXP-004 step 5 is the authorized case). | About **1 KiB CSA and 1.6 KiB SQA** per started address space (24 KiB CSA and 40 KiB SQA for 25; EXP-002, observed, 4 KiB page granularity). |
| Recovery when a unit ends | Within one job step, on return, user ABEND, S0C4, DETACH and join: the child's subpool 1 block, ENQ, open DCB and grandchild were no longer held at the parent's inspection (EXP-004, run `20261206T224507Z-1999`, observed). **Not recovered:** the child's subpool 0 blocks shared with the parent (`SZERO=YES`), and a further **24 KiB** (S A03) or **280 KiB** (user ABEND, S0C4, S13E) of subpool 0 after an end that bypasses the C runtime's exit; **0 KiB** after a clean join (same run). | CSA returned after 25 START/stop instances, **SQA 8192 bytes short** after one cycle and **61440 bytes short** after cycles 2 and 3 (EXP-002 and its diagnostic, observed; level after more cycles not measured). **4096 bytes of subpool 241 CSA** taken by an authorized helper were still missing after `C OSEXP4` and 60 s later (EXP-004 step 5, run `20261206T193429Z-642`, observed, one allocation). |
| Identity | Per address space: an ACEE in subpool 255 through `ASXBSENV`, user and group correct, in batch and TSO (EXP-005, observed). Tasks of one address space share it. | Per address space. A STARTed address space runs as STC/STCGROUP (ADR 0009, documented), so PM-B needs an authorized launcher to give a process its user's identity. |

**Reading (input to ADR 0015, not a decision):**
- A TCB took about 1 ms to create; an address space took up to about 0.1 s, measured only at 50 ms resolution, so the factor between them is not established. Far more TCBs fit; but tasks of one address space are one trust domain (H-3b, P8-1). PM-A for several users is ruled out by observation, as ADR 0009 expected.
- PM-B buys isolation per process at the price of an ASID per process. On this image that is 25 concurrent processes for the whole system, shared with every TSO user and started task, plus an authorized launcher for identity, and SQA that was not fully returned after address spaces ended (8 KiB short after one cycle, 60 KiB after cycles 2 and 3, no further decrease in cycle 3; later behaviour not measured).
- PM-C puts the address-space boundary where identity already is (the TSO logon, EXP-005) and uses TCBs only inside one user's trust domain. It is what OSE-203 and OSE-204 built and tested.

## 2. What M2 measured in the PM-C prototype (OSE-203, OSE-204)

All in one TSO session of the lab user, children as subtasks of the OMVS shell.

| Item | Figure | Label and evidence |
|---|---|---|
| Free private area (subpool 0) at shell start, largest block and total | **7372 KiB** both (7376 KiB in the five earlier runs) | observed; `result.json` `data.a_freek_0`, ipc runs `20261211T152912Z-1141` (run of record), `20261211T125421Z-1940`, and the six other OSE-204 runs under `artifacts/evidence/ose-204/guest/runs/` |
| Process slots | **8**, pids never reused within a session | by construction (`PR_SLOTS`, `src/process/process.h:22`); 20 spawns gave 20 distinct increasing pids (observed, process run `20261209T231227Z-141`) |
| Concurrent children exercised | **2** (acceptance 5 of OSE-203; every OSE-204 pipe case) | observed, process runs `20261209T231227Z-141`, `20261211T155416Z-1019` (`data.p_pstatus_two`: 2 running); ipc run `20261211T152912Z-1141`. More than 2 at once was not exercised. |
| Storage per process slot (PARM, plist, 8192-byte environment block, request object) | about **8.4 KiB**, about **67 KiB** for 8 slots | design estimate, not measured (OSE-203 design note §3 "Per-child storage") |
| Spawn refusal threshold | spawn refused with `EAGAIN` unless a **512 KiB** GETMAIN of subpool 0 succeeds | by construction (`PR_ROOM`, `src/process/prspawn.c:50, 320-336, 416-417`); proposed in the OSE-203 design, not yet reached in a guest run |
| Pipe object | **4144 bytes** (48-byte header, 4096-byte ring) | by construction; the cc370 build fails if the layout differs (`src/ipc/osepipe.h` `osp_hdr_check`, `osp_obj_check`); built in every OSE-204 guest run |
| Pipes per shell | **4** (8 slots, two ends each) | by construction; approved by the human 2026-12-11 (OSE-204 card, "Human decision") |
| Throughput, 64 KiB through the 4 KiB ring (16 laps), STCK in the writer | **0.62–1.14 MiB/s** over 7 runs (54 612–100 605 µs); **0.899 MiB/s** in the run of record | observed; `data.throughput`, ipc runs `20261211T121725Z-628` … `20261211T152912Z-1141`. One writer, one reader, each run once per IPL; the spread is between runs of an emulated machine, not a load test. |
| Backpressure cost: the writer blocked while the reader slept 5 s | **5799–13 677 µs** of address-space CPU (ASCBEJST) over the 5 s (bound 1 s) | observed; `data.a_backpressure_cpu_us`, six of those runs (`20261211T122352Z-83` onward). The writer WAITs, it does not spin. |
| Residue after a **caught** ABEND (`try()` returns into the shell's thread function) | **0 KiB** largest block and total, with or without an open child `pipe()`; also 0 after every caught-ABEND, EPIPE and close-seam case | observed; `data.freek_loss`, run `20261211T152912Z-1141`; R204-4 measurement in run `20261211T125421Z-1940` (total 8 KiB lower after the first ABEND only, then unchanged) |
| Residue after the shell **forces** two blocked children (`_endall`, S13E) | total **524 KiB** lower, largest block **872 KiB** lower (6500 / 6848 KiB after, from 7372 / 7372) | observed; `data.a_forced_freek`, runs `20261211T122352Z-83` to `20261211T152912Z-1141`, the same each time. Within EXP-004's 280 KiB per abnormal end. |
| Residue after the shell **forces one** child that ignored EOF (OSE-209 F-E, `ose_endset`, S13E) | total **264 KiB** lower, largest block **480 KiB** lower (7024 / 6808 KiB after, from 7288 / 7288): the 264 KiB residue split off a further 216 KiB fragment | observed; OSE-209 `data.totalk_loss`/`freek_loss` key `fe`, runs `20261213T161935Z-38034`, `20261213T163729Z-38248` (author) and `20261213T182511Z-43240` (independent review r4), the same each time. Added 2026-12-13 with the human's approval (OSE-209 R209-4). |
| Pipes and pipe bytes left after each case | **0** and **0** | observed; `data.no_pipe_left`, run `20261211T152912Z-1141` |
| Reap POSTs that ABENDed (`RPA`) | **0** for the session | observed; run `20261211T152912Z-1141` |

**Caught versus uncaught ends.** EXP-004 measured 280 KiB per abnormal end for a child **without** `try()`. In the prototype every module runs inside `try()`, and a caught ABEND left nothing: the C runtime of the child is abandoned, but no storage was lost in these runs. Why the abandoned runtime leaves nothing on the caught path was not traced. The residue appears only when the task itself ends abnormally: forced (S13E), or an ABEND outside `try()`, which ends the shell (OSE-203 deviation `p_abend_outside`, accepted by the human).

## 3. Storage budget (single-user lab, PM-C)

The budget is for one TSO session as configured on the pinned image: **7372 KiB** of subpool 0 free at shell start (§2). Region size is the logon procedure's; it was not varied.

| Consumer | Per unit | Units | Worst case | Basis |
|---|---|---|---|---|
| Process slots | about 8.4 KiB | 8 | about 67 KiB | design estimate (§2) |
| Subtask and stack (libc370 `CTHREAD`) | about 7.5 KiB | 8 | about 60 KiB | EXP-001, **invalid-run** |
| Shell pipes | 4144 bytes | 4 | about 16.2 KiB | by construction |
| A child's own `pipe()` | 4144 bytes each, in its own heap | per child | freed at normal end; 0 KiB extra residue after a caught ABEND (one run) | observed (§2) |
| Child module and C runtime while running | not measured | 8 | not measured; the 280 KiB residue of an uncaught end is the only figure for what a child's runtime had obtained | EXP-004 (inference) |
| Spawn floor | 512 KiB contiguous | — | spawn refused below it | by construction |
| Residue per forced or uncaught end | largest block: **480 KiB** for one forced end (OSE-209 F-E); 436 KiB per child on average when two were forced together (§2). The 480 KiB is the bound the spawn floor depends on: the largest-block loss is not proportional to the number of children, because it depends on where the residue splits the block. Total free: 262–264 KiB per child in both cases; up to 280 KiB in EXP-004 (total only, no largest-block figure) | per end | stays until LOGOFF | observed |

**What the budget supports:**
- **Shell bookkeeping:** the shell's own tables (slots, stacks, pipes) are below **150 KiB** for the full 8 processes and 4 pipes, about 2% of the session. This is bookkeeping only: it combines a design estimate, an invalid-run figure and a constant, and leaves out each running child's module and C runtime, which no run measured. **It does not establish which limit binds first.** With 8 children running, their unmeasured footprints could bring the largest free block under the 512 KiB spawn floor before the 8 slots or the one-instance-per-module rule are reached. No run had more than 2 children at once (§2), so this stays open until an 8-child steady state or the per-child footprint is measured (§4).
- **Exhaustion path:** only uncaught or forced ends consume the session for good. The spawn floor is a single contiguous 512 KiB GETMAIN (`room()`, `src/process/prspawn.c:320-338`), so the largest free block is the figure that matters. At the 480 KiB of largest block lost by one forced end (OSE-209 F-E; 436 KiB per child in the two-child case), about **14** forced ends ((7372 − 512) / 480, rounded down) would bring the session to the floor, with no children running (revised 2026-12-13 from 15, OSE-209 R209-4). This is an extrapolation from those cases, not a run to exhaustion; how the largest block falls over repeated single ends was not measured. EXP-004's 280 KiB is a total-free residue and does not predict when the largest block crosses the floor, so it gives no second estimate. Past the floor, spawn fails with `EAGAIN` until LOGOFF.
- **Ring size and pipe limit:** 4096 bytes and 4 pipes cost about 16 KiB in all, so storage gives no reason to shrink them. A larger ring would raise throughput per wake (not measured); the human's 2026-12-11 decision stands, and OSE-205 proposes no change.
- **Spawn threshold:** 512 KiB is above the largest-block loss of every forced end measured (480 KiB for one forced end, OSE-209 F-E; 436 KiB per child when two were forced). Whether it leaves room for the admitted child's own module and runtime is not known (footprint not measured). Recommendation: keep 512 KiB until that footprint is measured; it fails safe (`EAGAIN`).
- **Common storage:** the prototype takes no CSA or SQA. Each further TSO user (PM-C) uses an address space and so one of the 25 free ASIDs on this image (EXP-002's limit applies to every address space). Its CSA and SQA cost was **not measured**: EXP-002's about 1 KiB CSA and 1.6 KiB SQA are for a minimal started task (`OSEXP2`) and stand only as the PM-B comparator, not as a TSO-user cost.

## 4. Gaps in the evidence (not closed by this note)
- EXP-001's figures come from a run its design declares invalid (the largest-block probe cannot tell fragmentation from loss; OSE-201). They are used here only with that label.
- EXP-002's run is invalid by its own common-storage rule (SQA not returned). That is the finding, not a defect of the run.
- No guest run measured a child's module and C runtime footprint while it runs, spawn latency of the prototype, more than 2 concurrent children, or the spawn floor being reached. Until one does, which limit binds first (8 slots, module names or the 512 KiB floor) is open (R205-1).
- The CSA and SQA cost of a TSO logon was not measured (R205-3).
- H-R1 (`SZERO=NO` to remove the residue) needs OSE's own ATTACH and is deferred (OSE-203).
- SQA after more than three START/stop cycles, CSA after more than 60 s, and the ASVTMAXU setting's source were not measured or examined.
- Cross-address-space isolation of unauthorized code is a hypothesis (OSE-008 X-1); M3 must test it.

## 5. ADR 0014 tranche check (item 8)
- **Capability gained in M2:** spawn, wait and exit (OSE-203) and bounded inherited byte streams (OSE-204), in the single-user lab.
- **No stream-only utility can be planned yet.** Two interfaces block it:
  1. **libose terminal descriptors.** A `TERM` entry leaves fds 0–2 `EBADF` in libose (OSE-204 design §5), so a utility's `read(0)`/`write(1)` works only when the shell gave it a pipe end. Needs: the process contract of ADR 0013 decision 3 with OSE-204's `fds` extension, the descriptor map `OSEFDM01` (word 3) and libose's `osepfd` interface, all unchanged. Proposed card: [OSE-208](../../tasks/OSE-208-libose-terminal-descriptors.md).
  2. **Production foreground pipelines.** Users can connect two programs only through the test-build `_pipe` built-in. Needs: `ose_spawn` with pipe handles, `ose_pipnew`/`ose_pipcls` (4 live pipes), `ose_waitpid(-1)`, the `OSEPIPE1` object and `OSEFDM01`, all unchanged, plus OSE-208 for stages that use the terminal. Proposed card: [OSE-209](../../tasks/OSE-209-native-shell-foreground-pipelines.md), after OSE-208.
- **Constraint to carry:** ADR 0013's one running instance per module name refuses `cat | cat`; OSE-209 phase 1 must keep and document it or propose the loading change.
- No utility card is proposed here. Utility cards follow only after OSE-208 and OSE-209 pass their gates, and the human releases every card to READY (ADR 0014 item 8).
