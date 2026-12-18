# Project status

Updated: 2026-12-01 by the coordinator (OSE-007 IMPLEMENTED: identity audit, threat model draft, negative test plan; review next)
Milestone: **M2 declared, single-user lab** (declared by the human 2026-12-17; M1 closed 2026-12-05; M0a accepted 2026-11-28; M0b accepted 2026-12-02 by owner delegation; platform vendored from mvp-dev v1.0.1). M3 entry starts with OSE-017 (ADR 0015 decision 5).
Guest lease: use `make lease-status` / scripts/guest/guest.py; the tool registry is authoritative (OSE-009 merged 2026-11-27; tasks/README.md Guest resources). This line is a pointer, not a lock.

## Summary
Bootstrap (OSE-001) and the first inventory (OSE-002) are done. ADRs 0001–0005 are accepted; 0003 chose option A, a pinned Debian container.

Merged to main after independent review (2026-11-26):
- **OSE-013:** pin enforcement, host-verified.
- **OSE-005:** UFSD source audit.
- **OSE-012:** libc370 inventory and compile probes.
- **OSE-011:** terminal audit (source part) and the guest name-collision listing: no collision for the candidate names on the pinned image (research tso-terminal-audit N-4).
- **OSE-004:** reproducible host build, guest deploy/listing, batch RC/output and TSO invocation accepted and merged.

**The generic build/deploy baseline is accepted.** OSE-003/004 findings are closed in merged work. Next: OSE-009 isolation/recovery, then OSE-014 generic packaging/export and M0a acceptance. `src/` holds only the OSE-004 test program `src/utils/hello/hello.c`.

## M0a platform gate → owning tasks

| Gate criterion | Tasks | Evidence/state |
|---|---|---|
| Pinned host/guest builds; repeated IPL/JES/TSO; reproducible HELLO deploy and runtime | 002, 003, 004, 012, 013, 014 | independent cold export0.2.1 rebuild/runtime repeat completed; one documented Sysgen recovery required; K14-IO1 tracked |
| Generic leases, isolated ports/volumes, snapshot/restore and corruption rejection | 009 | met: 6f13967 VERIFIED; all six findings closed; independent 15-check recovery repeat passes |
| Package configuration and shared harness; real MVP package install/runtime/recovery | 014 | independent normal workflow passes; R14-1 negative verification gap closed at cd12962 |
| Second independent example through unchanged shared harness | 014 | independently built/installed/run/recovered HELLOC and TALLY through one standalone harness |
| Standalone export, dependency rights/provenance, version and OSE consumption plan | 014 | accepted; R14-1..8 closed; ADR-0007/0008 Accepted; published as mvp-dev v1.0.0 (MIT, `f26b91c`); cut-over steps 3–6 in OSE-016 |
| Independent review and human M0a acceptance | 014 | independent review accepted (1d1bd3f); human M0a acceptance 2026-11-28 |

## M0b OSE gate → owning tasks (after M0a)

| Gate criterion | Tasks | Evidence/state |
|---|---|---|
| UFSD read/write across two guest clients, persistence and failures | 005, 006 | source audit and OSE-006 VERIFIED at d062852; independent guest repeat retained, stricter criteria/new guest evidence reviewed; session leak and disclosed follow-ups tracked |
| Trusted identity, alternate access paths and OSE security feasibility | 005, 007 | met as feasibility, not security; M-5 chosen, P-4..P-6 and negative tests open |
| Execution mechanisms/runtime feasibility and actual OSE interfaces | 008, 011, 012 | met as documented feasibility; isolation measurements remain in M2 |
| Remaining M0 questions, UFSD/toolchain/process decisions and M1 decomposition | 010 | accepted 2026-12-02 by owner delegation after independent r2 review; ADRs 0009–0011 accepted; no security requirement waived |

## M1 gate (single-user lab only) → owning tasks

| Spec M1 row part | Tasks | Evidence/state |
|---|---|---|
| `OMVS` starts and exits cleanly | 101, 105 | OSE-101 merged; OSE-105 run `20261203T144044Z-1071` (`artifacts/evidence/ose-105/guest/runs/20261203T144044Z-1071/`): both phases pass, UFSD session count back at 0 |
| `hello` and basic commands work | 103, 104, 105 | OSE-103/104 merged; OSE-105 phase 1 in the production OMVS |
| Files survive an IPL | 102, 105 | OSE-105 phase 2: four files identical to phase 1 by sha256 |
| Binary data round-trips | 102, 104, 105 | OSE-105: 70 000 bytes of every byte value, `cp`, before and after the IPL |
| Failures reported: full disk, UFSD stopped, command ABEND | 104, 105 | OSE-105 phase 1: `No space left on device`, `I/O error`, `ended by ABEND U0042`; the shell goes on |
| Independent repeat and human M1 decision | 105 | OSE-105 merged (`96c4ff3`); OSE-020 merged (`ebd80c5`): G-6 and G-15 path (a) confirmed on the guest. **Human decision 2026-12-04: option (a)** for the single-user lab M1 — operator rules in a runbook (OSE-021) and upstream reports (the human sends the OSE-020 drafts); both gaps stay open defects to fix before any multi-user milestone. OSE-021 merged (`d44c141`, runbook `docs/runbooks/ufsd-operator-rules.md`, VERIFIED r3 `9cf36b6`). **M1 (single-user lab) CLOSED: declared by the human 2026-12-05.** |

## M2 gate (process/IPC feasibility and prototype; single-user lab) → owning tasks

Gate review by OSE-205 (2026-12-11): `docs/research/2026-12-11-m2-comparison-and-storage-budget.md` (every figure with its run id) and ADR 0015 (Accepted 2026-12-12). M2 is declared only by the human, after independent review. **M2 (single-user lab) DECLARED by the human 2026-12-17**, with EXP-001's and EXP-002's figures labelled invalid-run (no rerun) and the budget note §4 gaps open.

| Spec M2 row part | Tasks | Evidence/state |
|---|---|---|
| Compare TCB and address-space experiments | 201, 202, 206, 205 | **met, with labelled limits.** Comparison in the budget note §1: TCBs share storage freely (EXP-003 H-3b, run `20261205T135938Z-332`) and no supported per-task key exists (EXP-008 P8-1); an address space costs an ASID (25 more on this image); a minimal started task about 1 KiB CSA and 1.6 KiB SQA, a TSO logon not measured (EXP-002, run `20261205T170557Z-556`). EXP-001's and EXP-002's runs are invalid by their own storage rules; their figures are used only with that label |
| spawn/wait/exit | 203 | **met (lab).** OSE-203 merged `32a21a6`; process runs `20261210T105213Z-488` (34/34) and `20261211T155416Z-1019`; accepted deviation: an ABEND outside `try()` ends the shell |
| Two concurrent compiled programs transfer data through a bounded pipe | 204 | **met (lab).** OSE-204 merged `c73c113`; ipc run `20261211T152912Z-1141`: PIPEW to PIPER 64 KiB through the 4096-byte ring, sha256 equal, 0.899 MiB/s (0.62-1.14 over 7 runs) |
| EOF/backpressure/ABEND cleanup | 202 (EXP-004), 204 | **met (lab).** EXP-004 run `20261206T224507Z-1999` (pass as calibrated); ipc run `20261211T152912Z-1141`: EOF at the exact byte, `EPIPE`, writer WAITs without spinning (13.7 ms CPU over a 5 s stall), live pipes 0 after every case, 0 KiB residue after caught ABENDs, 524 KiB after forcing two children |
| Architecture ADR and measured storage budget | 205 | **accepted 2026-12-12.** ADR 0015 (PM-C for the lab and as the M3 base; PM-A rejected; PM-B not the base; M3 entry needs M-5, UFSD fixes, cross-address-space tests); budget note §3 (shell bookkeeping under 150 KiB of 7372 KiB, child footprint unmeasured, so which limit binds first is open; about 15 forced ends to the contiguous 512 KiB spawn floor, extrapolated from one two-child case). Independent high review r2 VERIFIED (`8dbd46a`); accepted by the human |
| Measure common/private storage, task creation time, concurrent capacity, resource recovery (spec §5 M0b/M2 paragraph) | 201, 202, 204, 205 | **met, with gaps listed** (budget note §4): no guest figure for a running child's module and runtime footprint, prototype spawn latency, more than 2 concurrent children or a TSO logon's CSA/SQA, so which lab limit binds first is open; EXP-001 figures labelled invalid-run |
| ADR 0014 tranche check (item 8) | 205 | **done:** stream-only utilities blocked on libose terminal descriptors (OSE-208) and production foreground pipelines (OSE-209), both proposed as BACKLOG; no utility card proposed |

## Task board

| Task | Title | Status | Tier | Owner |
|---|---|---|---|---|
| OSE-001 | Repository bootstrap | MERGED (in main since the initial commit; closed by the human 2026-12-17 without a separate independent review) | (coordinator) | coordinator |
| OSE-002 | Upstream inventory and pins (records pins; gate amended) | MERGED (VERIFIED) | economy, standard review | coordinator |
| OSE-003 | Build host doctor and sysgen | MERGED (VERIFIED at 85414c2; ADR-0006 accepted) | standard | coordinator |
| OSE-004 | CC/370 + MBT hello | MERGED (VERIFIED; host and guest parts) | standard | coordinator |
| OSE-005 | UFSD interface audit | MERGED (VERIFIED, source-audit scope; runtime gaps tracked) | standard → high | — |
| OSE-006 | UFSD cross-space tests | MERGED (fee70f1; VERIFIED d062852; known leak/follow-ups retained) | high focused re-review | coordinator |
| OSE-007 | RAKF/SSI identity audit | MERGED (ed18270; VERIFIED r9 0d42421; human security review accepted; M-5 chosen; partial-card case open until NEG-PL-05d) | high | coordinator |
| OSE-008 | Execution model and runtime audit | MERGED (1483b0c; VERIFIED r9; EXP-007 merged 96b641b, UD-5 upstream issue) | high | coordinator |
| OSE-009 | Generic guest lease, snapshot, recovery | MERGED (VERIFIED at 6f13967; lease protocol active) | high re-review | coordinator |
| OSE-010 | M0b OSE gate review | MERGED (2026-12-02, `4a062d4`; r2 VERIFIED; M0b accepted 2026-12-02 by owner delegation; ADRs 0009–0011 accepted) | high and human | coordinator |
| OSE-011 | TSO terminal and name audit | MERGED (VERIFIED; source part and guest listing: no name collision) | economy → standard | coordinator |
| OSE-012 | C subset and libc POSIX inventory | MERGED (VERIFIED, static inventory and compile probes) | economy, standard review | — |
| OSE-013 | Enforce MVP and RAKF pins | MERGED (VERIFIED; end-to-end OSE-003 test 7 passed and merged) | standard | — |
| OSE-014 | Reusable MVP platform and M0a export gate | MERGED (VERIFIED; M0a accepted 2026-11-28; mvp-dev v1.0.0 published; K14-IO1 deferred) | high rework + independent/human gate | coordinator |
| OSE-016 | Platform repository cut-over (ADR-0008 steps 3–6) | MERGED (VERIFIED; mvp-dev v1.0.1 vendored from GitHub) | high independent re-review | coordinator |
| OSE-017 | M-5 identity SVC design (no code) | REVIEW (rework r5 done 2026-12-18 for R17-14..R17-17 under the human's direction: task end never frees CLAIMED, generations retired instead of wrapping, orphan rule, liveness bound to the server's address space, job-step `REGISTER`; UFSD restarts excluded by site rule S-6 (option a), W-4 still open, upstream fix UP-1 documented in `upstream/ufsd/MANIFEST.md` (option b, not offered); awaiting re-review r6; ADR 0016 Proposed; implementation gate closed) | high and human | coordinator |
| OSE-018 | Strategy for reusing public software (ADR 0012) | MERGED (2026-12-03, `5b396a5`; ADR 0012 accepted; next: a card for controls 7(a), 7(c), 7(e)) | standard → high review | coordinator |
| OSE-019 | ADR 0012 controls: reuse-check template, check_repo rule, candidate register | MERGED (`cd463d4` 2026-12-04; VERIFIED r1 `0b4cdd7`) | standard, independent review | coordinator |
| OSE-020 | UFSD integrity: unmount with open handles (G-6), block double allocation after an I/O failure (G-15) | MERGED (`ebd80c5` 2026-12-04; VERIFIED r1 `3f9e006`) | standard → high, independent high review | coordinator |
| OSE-021 | UFSD operator runbook: unmount and I/O-error rules for the single-user lab (G-6/G-15, option (a)) | MERGED (`d44c141` 2026-12-05; VERIFIED r3 `9cf36b6`) | economy → standard, independent review | coordinator |
| OSE-101 | OMVS shell skeleton: start, prompt, exit (single-user lab) | MERGED (2026-12-02, `024859e`; r3 VERIFIED; human accepted authorized context and TAXESTAX lab risk, confirmed acceptance 1, 2026-12-02) | standard → high review | coordinator |
| OSE-102 | POSIX file layer over libufs (single-user lab) | MERGED (2026-12-02, `b363efc`; r2 VERIFIED; ENOSYS = 134 by human decision) | standard → high review | coordinator |
| OSE-103 | External commands: path-to-module registry and LOAD (single-user lab) | MERGED (2026-12-02, `916fdcf`; r3 VERIFIED; human cleared it to merge) | standard → high and human | coordinator |
| OSE-104 | Basic commands: echo, pwd, cd, ls, cat, cp, mkdir, rm (single-user lab) | MERGED (2026-12-03, `6df521c`; r2 VERIFIED; human review done) | standard → independent review and human | coordinator |
| OSE-105 | M1 acceptance suite: persistence across IPL, binary roundtrip, failures (single-user lab) | MERGED (`96c4ff3` 2026-12-04; VERIFIED r3 `c4c5052`; run `20261204T171447Z-930`) | standard → high and human (M1 gate) | coordinator |
| OSE-201 | M2 experiments without authorized code: EXP-001, 003, 005, 006 | MERGED (2026-12-07 as `30abf48`; review r4 `e6fe6f4`; rework r3 for review r3; run `20261205T135938Z-332`; EXP-001 invalid by its storage rule) | standard → high, high independent review | coordinator |
| OSE-202 | M2 experiments EXP-002 (START) and EXP-004 (recovery) | MERGED (2026-12-07 as `d268027`; review r9 `b7a0c53`; EXP-002 invalid by its rule, EXP-004 pass as calibrated, step 5 CSA finding; findings note `docs/research/2026-12-07-m2-experiments-start-and-recovery.md`) | high, high review and human | coordinator |
| OSE-203 | M2 process prototype: spawn, wait, exit (PM-C, single-user lab) | MERGED (2026-12-10 as `32a21a6`; phase 1 and phase 2 VERIFIED (r4, r7); guest run 20261210T105213Z-488 34/34; accepted limit: a child ABEND outside try() ends the shell; deferred: H-I1, SA03, H-R1, H-A1) | high, high review and human | coordinator |
| OSE-204 | M2 bounded pipe: EOF, backpressure, ABEND cleanup | MERGED (2026-12-11 as `c73c113`; phase 1 VERIFIED r4, phase 2 VERIFIED r6; R204-10..12 closed; guest run `20261211T152912Z-1141`, M1 `20261211T154333Z-802` and OSE-203 `20261211T155416Z-1019` pass) | high, high review and human | coordinator |
| OSE-205 | M2 architecture ADR, storage budget, gate review; proposes the ADR 0014 enabling cards | MERGED (2026-12-12 as `43ea3d5`; focused review r2 `8dbd46a` closed R205-1..4; ADR 0015 Accepted by the human; M2 not yet declared) | high, high review and human (M2 gate) | coordinator |
| OSE-206 | M2 experiment EXP-008: task key isolation in one address space | MERGED (2026-12-07 as `ab462ad`; review r2 `cdf73b9`; Phase A: P8-1 not met, Phase B not run, PM-A stays single-user; note `docs/research/2026-12-07-exp008-task-key-isolation.md`) | high, high review | coordinator |
| OSE-207 | Functionality-led utilities proposal (ADR 0014) | MERGED (2026-12-11 as `8284359`; ADR 0014 Accepted by the human, no separate independent review) | high and human | coordinator |
| OSE-208 | libose terminal descriptors: fds 0–1 to TGET/TPUT when not pipes (ADR 0014 enabling card 1) | MERGED (2026-12-13 as `9380717`; phase 1 VERIFIED r4 `2806f3b`, phase 2 VERIFIED r7 `6cc03cd`; guest run `20261213T115719Z-20462` 23/23; H-T3 false, finding 4) | high, high review | coordinator |
| OSE-209 | Production foreground pipelines in the native shell (ADR 0014 enabling card 2; after OSE-208) | MERGED (2026-12-13 as `400d229`; phase 1 VERIFIED r3 `e8af96b`, phase 2 VERIFIED r7 `c03196c`; guest run `20261213T185026Z-46648` 27/27; forced-end largest-block residue revised to 480 KiB) | high, high review | coordinator |
| OSE-210 | OMVS-style full-screen terminal: output area, input line at the bottom, PF keys (z/OS OMVS alignment; the terminal part of M4, early) | MERGED (2026-12-14 as `18e1f1e`; phase 1 VERIFIED r3 `d2fa9a7`, phase 2 VERIFIED r6 `0324445`; guest run `20261214T175644Z-25602` 21/21 plus required H-S6; known limitation H-S13 with recovery write, accepted by the human; OSE-209 forced-end bound 488 KiB) | high, high review | coordinator |
| OSE-211 | First stream-only utilities (ADR 0014 tranche 1: stdin/stdout filters such as `cat`, `wc`, `head`, `tail`, `tr`; no paths) | MERGED (2026-12-15 as `56be535`; phase 1 VERIFIED r4 `4ab739f`, phase 2 VERIFIED r6 `606f292`; guest utilities `20261215T121007Z-60170` 28/28, OSE-101 `20261215T122434Z-60658` 61/61; U2b authorized `cat -u` approved by the human) | high, high review | coordinator |
| OSE-212 | Output redirection `>` and `>>` for shell built-ins (ADR 0014 decision 1; externals wait for M-5) | MERGED (2026-12-17 as `2d520b1`; VERIFIED by independent high review r4 `45989eb`, privileged; R212-1..6 closed; guest redir `20261217T143907Z-18171` 24/24, eight regressions rc 0) | high, high review | coordinator |

## Decisions needed from the human
Resolved for delivery policy (2026-12-11, human):
- **ADR 0014 / OSE-207 Accepted** (merged as `8284359`). The native shell stays through 0.1; small external utilities, each on its own card, are the primary functionality track as interfaces mature; M-5, M2/M3, privileged-code and security-review gates are unchanged. Production foreground-pipeline syntax may land before M4 on its own reviewed card, superseding only the timing in OSE-204's human decision 3; OSE-204's pipe design is unchanged. Stream-only utilities wait for two enabling cards (libose terminal descriptors for fds 0–1; production foreground pipelines), which OSE-205 proposes. Spec §5's M4 row stays the integration and compatibility gate.

Resolved for M2 (2026-12-05, human):
- **OSE-202 A1, A3 approved in advance**, including writing and running the EXP-004 step 5 CSA helper; no second approval needed. Independent review of the helper before it runs still applies.
- **EXP-008 approved in advance**, including Phase B's test-only authorized program (written and run on a disposable image); no second approval needed. Card OSE-206.

Resolved for M2 (2026-12-12, human):
- **ADR 0015 Accepted** after independent high review r2 VERIFIED (`8dbd46a`): PM-C is the process model for the lab and the M3 base; PM-A rejected; PM-B not the base; the EXP-008 key-switching alternative not pursued; lab limits kept, with the first binding limit open. OSE-205 merge instructed.
- **OSE-208 released to READY; OSE-209 released**, READY once OSE-208 is VERIFIED or MERGED.

Resolved for M2 (2026-12-17, human):
- **M2 declared.** It closes with EXP-001's and EXP-002's figures labelled invalid-run (no rerun) and with the budget note §4 gaps open (a running child's footprint, spawn latency, more than 2 concurrent children, a TSO logon's CSA/SQA).
- **OSE-001 closed** (in main since the initial commit; no separate independent review recorded).
- **OSE-017 scheduled**: claimed by the coordinator for the M-5 design (M3 entry, ADR 0015 decision 5.1).

Resolved 2026-11-26:
- The OSE-002 gate was amended (recording only; enforcement in OSE-013).
- OSE-011, 012 and 013 were approved.
- maclib370 was approved for the lock (OSE-004, option a).
- OSE-004 (host part), 005, 011 (source part), 012 and 013 were merged on the human's instruction.

1. **Spec amendments to consider** (staleness, not contradictions):
   - §2 RAKF row: `MVS-sysgen/RAKF` redirects to `mvslovers/RAKF`, so there are no two variants to compare. Sysgen installs v2.1.0.
   - §3.3 lists `/home`, but pinned Sysgen provides `/u/<user>` home file systems (recon R-03).
   - §2 has no rows for SDL Hercules, hercules-helper or the MVP packages. All are M0 dependencies.
2. **Licensing questions 1–10** in `docs/research/2026-11-26-licensing.md`. Question 10 asks whether OSE may redistribute build outputs containing maclib370's IBM macro expansions, or maclib370 itself. These questions block redistribution only, not local M0 work.
3. **ADR "Deciders" lines** in 0001, 0002, 0004 and 0005 still say "(pending)" although their Status is Accepted. Only the human should edit them.
4. **Candidate OSE names** (OSE-011 N-1): TSO command `OMVS` or `OSH`, HLQ `OSE`, STC `OSE` or `OSED`, subsystem `OSE1` or `OSES`. The subsystem name must differ from the STC name. Confirm after the guest listing.
5. **Upstream reports** (OSE-005): UFSD unmount with open handles (U-7.5), orphaned requests after a client cancel (U-5.7), block double allocation after an I/O failure (U-7.6a), and the concept.md vs code mismatch on ACEE capture (U-3.5). Outreach needs your approval.

## Risks (hypotheses until tested on a guest)
- **UFSD identity is client-asserted** (`SESS_OPEN`/`SETUSER`, never verified), every client must be APF-authorized, and sessions are not bound to an ASID (OSE-005 U-1, U-3, U-5). A trusted broker is required. Owner: OSE-007, then OSE-010.
- UFSD integrity: an unmount with open handles redirects them to another file system (G-6), and an I/O failure in truncate or unlink can double-allocate blocks (G-15). Both are rated M1 and were observed on the guest by OSE-020 (G-15 path (a); (b)/(c) not injected). Human decision 2026-12-04: for the single-user lab M1, operator rules (OSE-021 runbook) and upstream reports (the human's); a real fix (upstream or an approved local patch) is required before any multi-user milestone.
- UFSD session leak, observed on the guest (OSE-006): a client that ABENDs keeps its session and open fd, and `F UFSD,SESSIONS PRUNE` releases none, probably (not measured) because a batch client's ASID is the initiator's (U-5.5 confirmed, U-5.6 supported). Repeated failures can exhaust the 64 sessions (G-4, G-14). Owner: OSE-010 / broker design; possible upstream report (human).
- SVC 244 sets JSCBAUTH (full system control) for FACILITY SVC244 READ holders: ADMIN, STARTED (FTPD, HTTPD), STCGROUP, UFSROOT (UFSD). It fails open while RAKF is not initialized; no window observed on the default IPL (OSE-007 UD-3). Upstream design, out of OSE scope (human, 2026-11-30).
- Upstream default access (OSE-007 UD-1, UD-2; documented, not observed): `DATASET * READ` lets every user read other users' data sets, and Sysgen gives universal READ on every `<USER>.UFSHOME`, so UFS homes are readable directly, bypassing UFSD OWNER checks. Human decision 2026-11-30: upstream default, not OSE's responsibility; the human handles upstream communication. OSE claims about file confidentiality hold only where a site restricts the UFS backing data sets.
- FTPD, HTTPD and mvsMF are installed (not started) and are alternate paths to UFS data. `mbt deploy` itself uses mvsMF over HTTP Basic (OSE-004 T-6). Owner: OSE-007.
- MVP package jobstreams carry `USER=IBMUSER,PASSWORD=SYS1`. Whether the default stays usable after sysgen is unchecked (sysgen-pins P-8). Owner: OSE-007.
- **Windows `core.autocrlf=true` silently corrupts MVP text packages** in a working tree (sysgen-pins P-9). Clones must use `core.autocrlf=false` and be validated before use (MANIFEST steps 2–3). Owner: OSE-003.
- The toolchain macros (maclib370) come from TK5, not MVS/CE. Whether libc370 built against them runs correctly on MVS/CE needs a guest run (OSE-004 T-1).
- **OMVS STAX parameter list may outlive the module (OSE-101, TAXESTAX).** TSO's TAXE keeps the address of OMVS's static 20-byte STAX list (`IKJTAXE.macro:52`). If a real STAX cancel failed, a later attention could in principle make TSO read freed storage. The exit routine is resident CVTBRET, so no freed code can run; one queued-exit test after U3904 was harmless; a real cancel failure was never induced. **Accepted by the human 2026-12-02 as an open single-user lab risk.** Revisit before any multi-user claim or if the STAX list gains buffers or a user parameter. Owner: coordinator (OSE-101 card, "Human decision").
- **UFSD creates names under a regular file (OSE-102, new gap, data integrity).** `do_mkdir` and `do_fopen`'s create path do not check that the parent is a directory; `ufsd_dir_add` then writes a directory entry into the file's data or appends a block to it. Observed: `mkdir("file/x")` succeeded (OSE-102 run 1); the damage to the file is read from source. The OSE layer checks the parent first. Lookups through a file read its data as directory entries (hypothesis; M3 once permissions exist). Upstream report: the human handles it (2026-12-02); write-up and draft issue in `docs/research/2026-12-02-ufsd-create-under-file.md`. Other libufs clients (FTPD, HTTPD, mvsMF, batch) are not protected.
- **JSCBAUTH after an ABEND the shell does not catch** (OSE-101 acceptance 2a): it read 0 at READY in every run, but the mechanism that clears it is unidentified. Open lab risk.

## Next actions
1. OSE-201 and OSE-202 merged 2026-12-07. OSE-206 (EXP-008) Phase A done 2026-12-07: P8-1 not met, so no Phase B and no guest run; merged as `ab462ad`. OSE-203 claimed next.
2. OSE-203 phase 2 (2026-12-09): the human approved phase 2, ADR 0013 (Accepted) and the authorization rule after review r4 VERIFIED phase 1. Next: `src/process/`, host tests, then guest tests under a lease; the H-C3 collision gate with the H-C5 oracle decides whether spawn opens.
   OSE-203 phase 2 merged 2026-12-10 as `32a21a6` after review r7 VERIFIED.
3. Next: OSE-204 (bounded pipe), then OSE-205 (ADR, storage budget, M2 gate).
   OSE-204 merged 2026-12-11 after phase 2 review r6 VERIFIED (R204-10..12 closed). Next: OSE-205.
   OSE-205 IMPLEMENTED 2026-12-11 on `task/OSE-205-m2-architecture-adr-and-gate`: ADR 0015 Proposed, budget note, M2 gate table, OSE-208/209 proposed. Next: independent high review, then the human's M2 decision.
   Review r2 VERIFIED (`8dbd46a`); ADR 0015 accepted and OSE-205 merged 2026-12-12 as `43ea3d5`; OSE-208 READY, OSE-209 released after OSE-208. M2 declaration still open.
   OSE-208 merged 2026-12-13 as `9380717` (phase 2 review r7 VERIFIED); OSE-209 READY. OSE-210 phase 2 approved by the human 2026-12-13 with F1, F3, F4, F5 as recommended.
   OSE-209 merged 2026-12-13 as `400d229` (phase 2 review r7 VERIFIED); OSE-210 phase 2 released by the human the same day.
   OSE-210 merged 2026-12-14 as `18e1f1e` (phase 2 review r6 VERIFIED).
   OSE-211 merged 2026-12-15 as `56be535` (phase 2 review r6 VERIFIED).
   OSE-212 merged 2026-12-17 as `2d520b1` (review r4 VERIFIED).
   2026-12-17: the human declared M2, closed OSE-001 and scheduled OSE-017 (M-5 design), the first M3-entry step of ADR 0015.
4. ADR 0014 accepted 2026-12-11 (OSE-207). After OSE-205, the planned order is: the libose terminal-descriptor card and the production foreground-pipeline card (each its own review), then the first stream-only utility cards under ADR 0012; path-aware utilities wait for M-5 and the unauthorized libose/UFSD client path. The human releases each card to READY.
   2026-12-12: the human set the rule "align with POSIX and z/OS UNIX as closely as possible" and asked for the z/OS OMVS screen (input line at the bottom, PF keys). OSE-210 (BACKLOG) holds it: phase 1 after OSE-208 phase 1 review, because a screen owner changes how children reach the terminal; phase 2 after OSE-208 and OSE-209.
4. Outside M2: the OSE-020 upstream drafts (G-6, G-15) are the human's to send; G-6 and G-15 must be fixed before any multi-user milestone (M3).

## Review log
Entries written by the independent reviewer, kept verbatim. The round-2 OSE-013 entry ("not VERIFIED; awaiting check") was superseded by the round-3 entry below.

OSE-013: VERIFIED (host-enforcement scope; independent re-review 2026-11-26). See the task card for tested scope and evidence.
OSE-005: VERIFIED (source-audit scope; independent re-review 2026-11-26). See the task card for tested scope and evidence.
OSE-012 VERIFIED: header/probe findings resolved, ten-entry source sample checked, and all eleven expected compile/assemble outcomes independently reproduced. Guest runtime behavior remains outside this task.
OSE-011: REVIEW (source part accepted; guest collision listing remains open). See the task card for tested scope and evidence.

## OSE-004 independent re-review — 2026-11-26

Host portion accepted at 0d13ac2: R04-1 closed by independent complete worktree build (RC 0), all five artifact hashes match and 11 host tests pass. Task remains REVIEW until guest acceptance 2-4. See the task card for evidence; human owns integration.

## OSE-003 independent review — 2026-11-27

Test 6 completed: fresh worktree/new volume; fetch/doctor/build/smoke RC 0; Hercules 293/293; Sysgen attempt 1 in 3181 s; cold IPLs 7 and 9 s; raw JES2 RCs 0000/0004; non-admin TIME/logoff; both shutdowns clean. Changes requested R03-1..R03-5 (resume source pin, doctor status, shutdown evidence, stale smoke handshake, s3270 pin). See task card and ignored review evidence. Lease released after containers exited; no author volume changed.

## OSE-003 re-review — 2026-11-27

Reviewed b5cbb7d: 44 host tests (35 pass, 9 skipped), healthy real-tree read-only admission and pins pass, doctor passes, two consecutive guest smoke cycles pass (four IPLs 9/9/8/9 s, JES2 0000/0004 and TSO twice, clean ordered shutdowns). Two additional missing/invalid expected-patch cases expose the remaining fail-open verifier (R03-1 P1): failed git apply is ignored and an unpatched tree is admitted. R03-2..5 technical fixes accepted. ADR-0006 is still proposed. Changes requested; lease released, author volumes untouched. See task card and review/OSE-003-r2 evidence.

## OSE-003 focused re-review — 2026-11-27

85414c2 VERIFIED: R03-1 fail-open path closed, independent missing/invalid patch cases now return 10, host suite 41 passed/9 skipped, and no new findings. R03-2..5 and runtime evidence remain accepted from prior reviews; ADR-0006 is recorded accepted by the human. No new guest run or lease. Human owns integration.

## Reusable development environment direction — 2026-11-27 (historical; superseded by platform-first amendment below)

The human requested a separate repository that reuses the M0 development foundation for other MVS/CE MVP package projects. Spec §§1.1/4.1/5.1 now define the boundary and export gate; OSE-014 is BACKLOG after the existing M0 gate, independent of M1–M5. Export acceptance requires clean independent reproduction, a real MVP package installation, a second example using shared harness code, recovery/evidence checks, license/provenance review and a versioned OSE consumption plan. Extraction and publication have not started; repository destination and release remain human decisions. Existing M0 security gates remain in force.

## OSE-004 independent guest review — 2026-11-27

Reviewed 9a57b02 on `review/OSE-004-guest-r1`: changes requested R04G-1 (RECV/CLEANUP execute when GONE bypasses STAGE, reproduced on MVS 3.8j) and R04G-2 (failed evidence export returns success, mocked reproduction). Independent deploy/list, batch 0000/0004 with exact output, TSO CALL7 and clean shutdowns passed. Host suite RC0: 54 passed, 9 skipped; repo check RC0. Author OSE-004 manifest 64/64 verified; OSE-003 exactly the 9 disclosed damaged entries, originals not repaired. See OSE-004 card for commands/evidence and rework. Lease released; no running review containers; disposable reviewer volume `ose-review-004-20261127` retained stopped. No merge/push.

## OSE-004 guest re-review — 2026-11-27

`c76f088` VERIFIED on `review/OSE-004-guest-r2`, high-tier independent re-review: R04G-1/R04G-2 (author R04-2/R04-3) closed, no new findings. Real stale-library test skips STAGE/RECV/CLEANUP with no second RECEIVE; normal deploy/list, batch 0000/0004 with exact output, TSO CALL7 and smoke IPL pass. Four clean IPL/shutdown cycles; verified exports. Host suite RC0: 59 passed/9 skipped (source caches absent); extra evidence failure mocks fail correctly and retain guest copies. Author's 26 rework hashes and previous review's 32 hashes unchanged. See card for exact commands/evidence and limits. Lease released; all containers stopped; disposable reviewer volume `ose-review-004-r2-20261127` retained stopped. Human merge pending.

## OSE-011 independent guest review — 2026-11-27

Reviewed 6880303 on `review/OSE-011-guest-r1`: positive guest acceptance independently reproduced (32 libraries, 3825 distinct names, no candidate collision; live configuration coverage, catalog and static subsystem table checked). One P2 finding R11G-1: unparsed member lines or missing subsystem dump still yield driver RC0/ok=true; deterministic altered-spool replays retained. Changes requested, source portion remains accepted. Host suite RC0: 69 passed/9 skipped; repo check RC0; author manifest 20/20 verified. See card for exact commands and limits. Lease released; all containers stopped; reviewer volume `ose-review-011-20261127` retained stopped. No merge or push.

## OSE-011 focused re-review — 2026-11-27

665604f closes R11G-1: independent intact guest-spool replay passes; four damaged evidence variants fail correctly. New P2 R11G-2: MainReplay's whole-environment clear/restore removes an inherited empty Git config variable from native Windows inheritance; clean git init RC0 before replay tests, RC128 after. Full host suite: 69 passed, 11 errors, 9 skipped (RC1). Changes requested, not VERIFIED. Author rework hashes 5/5 verified. No new guest run/lease or implementation changes; prior independent guest listing remains valid. See card/evidence on `review/OSE-011-guest-r2`. No merge/push.

## OSE-011 final focused re-review — 2026-11-27

5815701 VERIFIED on `review/OSE-011-guest-r3`: R11G-2 closed, no new findings. Full Windows host suite RC0: 81 passed/9 skipped, including all previously failing Git admission fixtures; independent native git-init probe RC0 before and after replay tests. Prior independent guest listing and R11G-1 closure remain accepted, evidence unchanged (25/25 prior reviewer hashes verified). No new guest work/lease, dependency change, merge or push. See task card for exact commands/evidence and scope. Human integration pending.

## Platform-first sequencing amendment — 2026-11-27

The human requested the generic MVP development platform before further OSE-specific tasks. This supersedes the earlier “OSE-014 after OSE-010” planning entry above: OSE-009 → OSE-014/M0a → OSE-006/007/008 → OSE-010/M0b → M1. Completed audits and review records remain evidence. Only documentation/task sequencing changed; no new gate acceptance, guest run, export or publication is claimed.

## OSE-009 independent review — 2026-11-27

Reviewed dc83bd5 on `review/OSE-009-r1`: changes requested R09-1..R09-6 (negative-pin target/source lease handling; restore rollback after users.conf failure; Docker busy-query failure admitted as stopped; exit cleanup releases a still-running guest; restore --create mutates before lease validation; whole-environment test patch breaks Git fixtures on Windows). Independent end-to-end recovery RC0/zero failures, including concurrent guests/ports, SIGKILL marker survival, restore/marker absence, JES/TSO and corruption refusal. Full host suite RC1: 89 passed, 11 errors, 9 skipped; author hashes31/31 match. Detailed reproduced fault evidence in OSE-009 card. Actual containers stopped and tool/manual review leases released; own reviewer volumes retained stopped. Keep manual lease protocol; no OSE-014 start, merge or push.

## OSE-009 independent re-review — 2026-11-27

6f13967 VERIFIED on `review/OSE-009-r2`: all six findings closed, no new findings. Full Windows host suite RC0 (117 passed/9 skipped), prior independent fault reproductions now pass, pinned-image restore cases return expected 0/7/7/8, and full real recovery repeat RC0 with all 15 checks passing. Live container labels matched own lease tokens. Author rework/recovery and prior reviewer manifests all match. No running containers or actual tool leases; manual review lease released; own reviewer guests retained stopped. Reviewed tool protocol replaces the manual ledger through human integration; tasks/README.md updated accordingly. OSE-014 next, M0a still open. No merge or push.

## OSE-014 standalone export validation — 2026-11-27

The first export (0.1.0, a7dcdd7) failed at sysgen. A host test had written an empty `.git` into the real source cache; fixed in 13bf9cc. The second export (0.1.1, 13bf9cc) was validated from scratch, inside the exported tree only, with RC 0 at every step: host tests, toolchain, libc, both packages, the Hercules image, doctor, a full sysgen, a leased snapshot, and the two-example e2e (10/10 results, 38/38 checks). Every package file is byte-identical to OSE's build. The export skipped 13 cache-dependent host tests; that is fixed in ce332cd (`make test-sources`), and in a 0.1.2 export 106 of 110 host tests now run and pass (the 4 skips are OSE-only audit tests). Evidence: `artifacts/evidence/ose-014/export-validation/`. Open: independent review, the licence and provenance review, and the human's M0a acceptance, plus the open decisions on ADR-0007 and on export destination and publication. No merge, push or publication.

## OSE-014 independent review — 2026-11-27

Reviewed bf08b98 on `review/OSE-014-r1`: changes requested R14-1..R14-5 (absence test accepts a failed DB read; export credential guard misses quoted/lowercase literals; toolchain apt uses live mirrors; generic build defaults to fixed HELLO; required version/OSE consumption plan absent). Independent positive standalone toolchain/libc/two-package builds and full MVP install/runtime/recovery pass (10/10 RESULT, 38/38 CHECK); all 12 package-file hashes match author output. OSE host169/169 pass; standalone106 pass/4 OSE-only skips. Export manifest52+7 hashes and author evidence40+12 hashes verified. New full Sysgen-from-export cold repeat not run; existing independent baseline used. All guest containers stopped, no actual tool leases, own reviewer volume retained stopped. M0a not accepted; ADR-0007 and human gate/publication decisions remain pending. See card for repros, evidence and scope. No merge/push/outreach.

## OSE-014 rework R14-1..R14-5 — 2026-11-27

`d6c6db9`: all five findings addressed with regression tests.
- R14-1: absence and every verification job now need a clean job (no JCL error or ABEND), with LIST and DB both 0000.
- R14-2: case- and quote-aware credential guard, also over generated files, with nothing written on refusal.
- R14-3: toolchain image apt reads only the locked snapshot; the rebuild gave identical versions and hashes.
- R14-4: the exported `make build DIR=…` builds the chosen package project; HELLO is `make hello`.
- R14-5: ADR-0008 (Proposed): semantic versioning; OSE canonical until cut-over, then the platform repository, with OSE vendoring pinned releases checked against the release manifest.

Results: OSE host 177/177 pass; guest e2e RC 0 (10/10 results, 48/48 checks); export 0.2.0 host tests 112 pass, 4 OSE-only skips. Evidence: `artifacts/evidence/ose-014/r14-rework/`. A cold bootstrap from the export was not rerun. Re-review and the human's M0a acceptance are open. No merge or push.

## OSE-014 focused independent re-review — 2026-11-28

Reviewed cd12962 (fixes d6c6db9) on `review/OSE-014-r2`: **changes requested, R14-2 remains open**. The four original credential probes now refuse, but a committed valid INI fixture `password = TESTPW` still exports its literal credential unchanged; unquoted whitespace handling is missing at export.py:42. R14-1/3/4/5 closed: failed DB reads fail absence; compiler apt uses the locked snapshot; generic build selects DIR; ADR-0008 supplies the version/canonical ownership/OSE consumption plan (Proposed).

Independent OSE host177/177 pass; standalone112 pass/4 deliberate OSE-only skips. Clean export0.2.0 hashes60/60 and author rework hashes27/27 match. Fresh standalone toolchain/libc/two-package builds pass; both package manifests and all12 hashed files match author output. Full standalone MVP install/batch/TSO/repeat-install/restore/absence passes, RC0, 10/10 RESULT and48/48 CHECK; all four guest result jobs independently audited. Own disposable reviewer volume retained stopped, no containers or actual tool leases, no actual passwords found in retained evidence. No new full Hercules/Sysgen cold bootstrap; that independent gate plus human M0a/ADR decisions remain open. See OSE-014 card and `artifacts/evidence/review-ose-014-r2/` for the remaining repro, commands and evidence. No implementation changes, merge, push or publication.

## OSE-014 R14-2 round 2 — 2026-11-28

`a6f6b12`: the credential guard now also refuses unquoted values with whitespace around `=` or `:` (the reviewer's INI fixture), and any unquoted non-placeholder value in configuration files. The smoke JCL comment was reworded, so prose needs no exception. OSE host suite 178/178 pass; export 0.2.1 host tests 112 pass with 4 OSE-only skips. Re-review, the cold-bootstrap check and M0a acceptance are open. No merge or push.

## OSE-014 R14-2 focused acceptance — 2026-11-28

`d0cd0eb` (fix a6f6b12) independently re-reviewed on `review/OSE-014-r3`: R14-2 closed, no new findings; all five R14 findings now closed. Exact prior committed INI bypass and four original credential probes refuse; 11 export tests and seven card-deck tests pass. Fresh export0.2.1 from d0cd0eb has all60 hashes verified; author evidence4/4 and retained prior reviewer evidence308/308 match. Smoke JCL changes only a comment. No new full host/build/guest runs; prior independent package/runtime/recovery evidence retained. OSE-014 stays REVIEW: independent cold-bootstrap and human M0a/ADR acceptance remain pending. No guest mutation, merge, push or publication. See task card and `artifacts/evidence/review-ose-014-r3/`.

## OSE-014 independent cold bootstrap — 2026-11-28

Fresh standalone export0.2.1 from d0cd0eb fully rebuilt, with empty caches/new volumes and three fresh Docker aliases built using --no-cache. Hercules293/293, SDK host112pass/4 OSE-only skips, compiler/libc/two packages pass; all12 package hashes reproduce. Sysgen first strict attempt failedRC20 after1960s at ZUM0008 APPLY0016 (IEBCOPY SMPPTS program-check I/O error). Failed state/evidence preserved under hashes. One documented restore of the pre-usermod backup and retry reapplied all63 usermods and completedRC0 in1854s; before/after pins identical. Cause of the original I/O failure unresolved, coordinator follow-up K14-IO1. This is not first-attempt success.

New build passed two cold IPLs7/8s, clean shutdowns, JES0000/0004, non-admin TSO, fresh baseline snapshot and wrong-pin rejection before install. The full MVP two-example build/install/batch/TSO/repeat-install/restore/absence workflow passedRC0,10/10 RESULT and48/48 CHECK; source/guest/job/hash evidence independently audited. No old guest/snapshot or compiled project layer was reused; pinned Debian base image/in-tree Hercules libraries are the declared inputs.

**Changes requested, new R14-6/R14-7:** Sysgen reruns overwrite prior default output/summary/checksums (manual reviewer preservation prevented loss), and upstream DEBUG logs containing actual default credentials are exported unredacted. Three raw log files are kept local and excluded from the shareable reviewer manifest; separately redacted copies and provenance hashes retained. No password values displayed or committed. Both findings must close before M0a; human gate/ADR decisions remain pending. Preserve the passing cold result for focused evidence-only rework. All containers stopped/leases released; own reference/test/forensic volumes retained. See OSE-014 card and `artifacts/evidence/review-ose-014-cold/`. No implementation changes, main merge, push or publication.

## OSE-014 R14-6/R14-7 rework — 2026-11-28

Fix `117aca1`: each Sysgen `run`/`negative-pin` has its own evidence directory (`artifacts/evidence/ose-003/sysgen-runs/<UTC>-<pid>[-negpin]/`, never overwritten, verified hashes, append-only index); `scripts/lib/redact_evidence.py` redacts the run's evidence on every exit path before `SHA256SUMS`, and withholds (RC 40) what it cannot clean. OSE host suite 187 OK; export 0.2.2 host suite 121 pass/4 deliberate skips; real-log copies: all 19 default-password occurrences removed, nothing else changed. No guest run. Pre-fix local evidence stays unredacted and must not be shared. K14-IO1 open. Focused re-review requested; human M0a/ADR decisions pending. See OSE-014 card and `artifacts/evidence/ose-014/r14-6-7/`.

## OSE-014 focused re-review of R14-6/R14-7 — 2026-11-28

`24972b1` (fix117aca1): R14-6 closed; **R14-7 remains open**. Real redactor write failure raises PermissionError/exit1, which the wrapper treats as already-withheld evidence. Synthetic reproduction returnsRC40 but retains the plaintext test-credential log in the exportable directory with valid hashes and no quarantine. Treat unexpected failures safely before hashing/export and add this exception regression. The normal redaction and per-run retention cases pass.

Independent OSE host187/187 pass; standalone121 pass/4 deliberate skips; export61/61 and author11/11 hashes verified. New helper cleans the three original cold-review logs identically to the prior sanitized copies; all206 prior cold evidence hashes unchanged. No real credentials in new evidence, no guest mutation/lease, no repeated full bootstrap, source fix, main merge or publication. Cold runtime result retained; K14-IO1 and human M0a/ADR decisions stay open. See task card and `artifacts/evidence/review-ose-014-r5/`.

## OSE-014 R14-7 round 2 — 2026-11-28

Fix `319ca7f`: redactor exit codes are distinct (0 clean, 3 withheld, 4 exception); the Sysgen wrapper withholds all of a run's evidence on any non-zero status, so a redactor I/O error can no longer leave a raw log exportable with valid checksums. Reviewer's reproduction added as a regression (fails on 24972b1). OSE host 190 OK; export 0.2.3 124 pass/4 deliberate skips. No guest run. Focused re-review requested; K14-IO1 open; human M0a/ADR decisions pending. See OSE-014 card and `artifacts/evidence/ose-014/r14-7-round2/`.

## OSE-014 focused re-review at fdf3646 — 2026-11-28

R14-7 closed: exact prior redactor write-failure probe now quarantines raw files, leaving only notice/checksum; all previous R14-1..7 findings closed. **New P2 R14-8:** actual `sysgen.sh export` copies an unsealed run to the host before checking its manifest. It returns1 but leaves the synthetic plaintext log under artifacts/sysgen/evidence/runs. After the source is redacted/sealed and verified, a retry still returns1 because the incomplete host cache is never refreshed. Validate before host publication and recover failed/unpublished staging; add both regressions. Real Docker/synthetic leased volumes used, no real credentials or guest data; both disposable volumes removed and leases released.

Independent OSE190/190 pass; standalone124pass/4 deliberate skips; export61/61 and author10/10 hashes verified. Three original cold logs clean identically; all206 cold-review hashes unchanged. No new bootstrap or emulator run, source fix, main merge or publication. Prior cold result and K14-IO1 follow-up retained. M0a/ADR/human decisions remain pending. See task card and `artifacts/evidence/review-ose-014-r6/`.

## OSE-014 R14-8 rework — 2026-11-28

Fix `4e094ce`: `scripts/lib/publish-runs.sh` copies Sysgen run evidence only after its seal verifies in the volume (hashes match, exactly the listed files), through staging, then renames it into place; unsealed runs are never copied, a retry succeeds once sealed, a valid published run is never replaced and a pre-fix partial copy is set aside. OSE host 197 OK; real-image check on a synthetic bind mount passes; export 0.2.4 131 pass/4 deliberate skips. No guest run. Focused re-review requested; K14-IO1 open; human M0a/ADR decisions pending. See OSE-014 card and `artifacts/evidence/ose-014/r14-8/`.


## OSE-014 independent technical acceptance — 2026-11-28

Reviewed af84a3c (fix4e094ce) on `review/OSE-014-r7`: **R14-8 closed, all eight review findings resolved, no new findings; independent technical review accepted.** Real Docker exporter now refuses an unsealed run before copying raw data, then succeeds once the source is sealed. All seven publication regressions pass. OSE197/197 pass; fresh standalone0.2.4 has131 passed/4 deliberate OSE-only skips; export62/62 and author13/13 hashes match. Three original cold logs redact identically and all206 prior cold-review hashes remain unchanged.

Disposable synthetic probe volumes removed, no containers or leases remain. No real guest run or full-bootstrap repetition was needed for this evidence-only fix; prior cold build/runtime/recovery acceptance and documented K14-IO1 coordinator follow-up retained. OSE-014 remains REVIEW solely for human M0a acceptance and pending ADR decisions; repository/licence/publication decisions remain separate. No source changes, main merge, push or publication, and no new OSE-specific work authorized. See task card and `artifacts/evidence/review-ose-014-r7/`.

## M0a accepted — 2026-11-28

The human accepted M0a, ADR-0007 and ADR-0008, deferred K14-IO1, and authorized publishing the platform to https://github.com/JonathanPrince/mvp-dev under MIT as 1.0.0 (ADR-0008). The ADR-0008 cut-over steps 3–6 are OSE-016; phase A applies until then. M0b work (OSE-006/007/008) may start on the accepted platform. The MVP upstream issue is with the human.


## OSE-014 post-acceptance publication review — 2026-11-29

Independent review of1d1bd3f..c1a79a7 on `review/OSE-014-r8`: **accepted, no actionable findings**. Fresh unedited1.0.0 export from708ff6a matches public mvp-dev v1.0.0 exactly except MANIFEST.json's `exported` timestamp. All63 payload hashes match; tag has exactly64 files including manifest; commit f26b91c and annotated tag fd6e781 verified directly from GitHub. No private content found; metadata uses GitHub noreply, content emails only reserved test fixtures.11 focused export tests and4 generated LICENSE/README credential-refusal probes pass. Human/ADR/publication records and OSE-016 steps3–6 agree; phase A applies until cut-over. Author full-suite evidence inspected, not rerun. No guest run, source change, merge or publication; K14-IO1 remains human-deferred. See OSE-014 card and `artifacts/evidence/review-ose-014-r8/`.

## OSE-016 platform cut-over — 2026-11-30

Human decisions: lock split by use (ADR-0008 clarification); platform side released as mvp-dev 1.0.1 after review. mvp-dev `release/1.0.1` (local, `f9ec8e8`, tag not pushed): repository canonical, `scripts/release/manifest.py`, lock without `mbt`/`ufs370`; 140 tests OK. OSE: `ose.lock.json` (platform pin + `mbt`, `ufs370`), `scripts/platform/vendor.py` with the vendoring check in `check_repo.py`, v1.0.1 vendored (53 files identical, lock and ADR-0008 updated), `scripts/export/` removed; host suite 196 OK. Review requested for both sides; then the maintainer pushes v1.0.1 and OSE re-imports from GitHub.


## OSE-016 independent review — 2026-11-30

Reviewed OSE267cf71 and local mvp-dev v1.0.1 f9ec8e8 on `review/OSE-016-r1`: **changes requested, R16-1..3 (P2) in the importer**. R16-1: an incomplete release manifest (or mismatched VERSION) is accepted; a still-tracked omitted file is deleted as dropped. R16-2: destination ancestors are not preflighted; a junction permits writes outside OSE, while a parent-file conflict leaves an import partially applied. R16-3: an unverified old kept manifest can claim an OSE-native file and cause its deletion on re-import, despite an initial pin/hash mismatch. All cases independently reproduced using disposable synthetic repositories; see OSE-016 card and `artifacts/evidence/review-ose-016-r1/`.

Current release/pin/lock checks pass:67 platform payload hashes,55 vendored files,53 unchanged from1.0.0; only lock and ADR differ. Moved mbt/ufs370 entries retain all values, LICENSE/manifest match the local tag, and a real local repeat import reports0 changed/0 removed. No guest code changed or guest gate rerun; prior M0a result retained. No product fixes, original release/tag mutation, main merge, push or publication; K14-IO1 and OSE-015 remain out of scope. Fix importer refusals before cut-over acceptance; human owns publication/integration.

Independent full suites: OSE196/196 pass (no skips); platform136 pass/4 deliberate skips (140 total). Existing manifest-write/check, vendor and duplicate-lock regressions pass; the three new refusal gaps remain open.

## OSE-016 R16 rework — 2026-11-30

Importer fixes in `scripts/platform/vendor.py`: whole release contract verified (exact tracked inventory, VERSION/tag/manifest agreement, unique safe paths, regular files); every destination preflighted (no links/junctions, no file where a directory is needed, inside OSE) with staged writes; kept manifest trusted only when it matches the pin. 7 refusal regressions (fail on the old importer, pass now); repeat import of v1.0.1: 0 changed; host suite 203 OK. Focused re-review requested.


## OSE-016 focused re-review at a99bf2b — 2026-11-30

On `review/OSE-016-r2`: R16-1/R16-3 closed; all seven original refusal replays now preserve file bytes. **Changes requested:** R16-2 remains open because predictable staging names are opened without exclusive creation: actual synthetic imports delete a pre-existing OSE-owned stage file or overwrite an external hard-link target while reporting success. New P2 R16-4: unconditional Path.is_junction crashes make check on documented Python3.9–3.11 hosts; independently reproduced with pinned Debian Python3.11.2/read-only mount. See OSE-016 card and `artifacts/evidence/review-ose-016-r2/`.

Current67 release hashes/55 vendored paths/lock split match; actual local repeat import gives0 changed/removed with pin unchanged, all47 prior reviewer hashes intact. Platform code/tag unchanged; prior platform acceptance retained. No guest run, source fix, original tag mutation, merge, push or publication. Final-rename nontransactionality is a recorded limit; it does not cover these stage-path writes or Python crash.


Additional P2 R16-5 in the same re-review: finalization publishes the new manifest/pin before removals. An actual Windows open-file deletion failure leaves the dropped file behind with version1.1.0 pinned and a clean vendor check, contrary to the recorded failure-detection limit. Publish completion metadata after removals or retain detectable incomplete state; full transaction rollback is not required. Reproduction retained in removal-results.json.

Focused re-review verification: independent Windows host203/203 pass (no skips); seven original refusal replays pass; native vendor/repo checks pass. Python3.11 check fails as recorded in R16-4; staging and removal probes reproduce the other open findings. R16-1/R16-3 closed; R16-2/R16-4/R16-5 require rework.

## OSE-016 R16-2/4/5 rework — 2026-11-30

Importer: staging files created exclusively with unique names; link/junction detection via `os.lstat` (Python 3.9+; verified on Linux 3.11 in the pinned image and Windows 3.10); completion pin/manifest published only after all renames and removals succeed. 5 new regressions; host suite 208 OK. Focused re-review requested.


## OSE-016 independent technical acceptance — 2026-11-30

Reviewed394769d on `review/OSE-016-r3`: **VERIFIED, R16-1..5 closed, no new actionable findings**. Independent208/208 Windows host tests pass, no skips. Exact stage-name/hard-link reproductions now preserve files; staging failure preserves the tree; actual open-file removal failure retains old metadata, fails the check, cleans stages and recovers on retry. Compatibility checks pass on native Windows Python3.10.2 (including junction regression) and pinned Debian Python3.11.2 with read-only/network-disabled helpers. Prior refusal,67 release hashes/55 vendored paths/lock checks pass, and91 prior evidence hashes remain intact. Real local repeat import returns0 changed/removed, pin unchanged.

mvp-dev remains unchanged at reviewed f9ec8e8/local v1.0.1; its prior platform/cold/guest acceptance is retained. No guest rerun, product source fix, original tag edit, merge, push or publication. Documented nontransactional payload renames remain a limit. Maintainer publication and the normal GitHub repeat import (require0 changed) remain pending before OSE integration. See OSE-016 card and `artifacts/evidence/review-ose-016-r3/`.

## Platform cut-over complete — 2026-11-30

mvp-dev v1.0.1 published (https://github.com/JonathanPrince/mvp-dev, tag `v1.0.1` → `f9ec8e8`) and vendored into OSE from GitHub with no change. ADR-0008 phase B: platform changes go to mvp-dev; OSE updates through `scripts/platform/vendor.py import` and `make check` fails on any local edit to a platform file. Next: M0b (OSE-006/007/008), OSE-015 when scheduled.

## OSE-006 implemented — 2026-11-30

UFSD cross-address-space tests T-UFSD-001..008 run on a disposable guest restored from the OSE-009 baseline and all pass (`make test-guest`; run `20261130T161317Z-6120`, both shutdowns clean, no unexpected UFSD ABEND). Two clients (MVSCE01 and IBMUSER batch jobs) read each other's data with matching sha256, data persists across an IPL, full-disk errors (NOSPACE 44, NOINODES 48) are reported without silent truncation, and UFSD survives `P` and `C` mid-write with whole-chunk data. Findings: `docs/research/2026-11-30-ufsd-guest-tests.md`. Recorded behaviour: of the default users only ADMIN-group members obtained SVC 244 authorization (RAKF also grants STARTED, STCGROUP, UFSROOT; untested); same-file writers silently overwrite each other; client-ABEND sessions are not pruned. Not covered: G-6, U-5.7, G-15 (follow-up proposed). Next: independent standard-tier review.


## OSE-006 independent review — 2026-11-30

Reviewed aec9683 (base fffa4da) on `review/OSE-006-r1`, standard tier: **changes requested**. R06-1/P2: T008 accepts an empty stop-file despite acknowledged writes and ignores torn cancellation read-back; altered-evidence replays still report PASS. R06-2/P2: T007 reports PASS for serialized event traces with overlap=false. R06-3/P3: qualify ADMIN-only wording to the tested identities/configured grants and correct inode limit to60 successful files plus the61st refused attempt. T006 criteria correctly reject read-back corruption/missing errors. See card and `artifacts/evidence/review-ose-006-r1/`.

Independent gmake test-guest RC0: T001–T008 PASS, both phase RC0/clean shutdowns, no actual corruption or taint; repeat volume ose-review-006-r1 restored under lease. Phase1 required one blank console reply to recover an enabled-wait IPL (691s total); phase2 unassisted138s. This is operator-assisted, not unattended first-attempt success. Full host218/218 pass; repo/vendor checks pass,55 platform files unchanged. Session/FD retained after client ABEND and PRUNE0 are observed; initiator explanation remains a hypothesis. Shareable evidence sanitized with raw-host-log provenance preserved privately. Reviewer guest retained stopped, no containers or leases. No source fix, upstream outreach, merge or push. Positive guest evidence retained for criteria rework.


## OSE-006 rework after review r1 — 2026-11-30

All three r1 findings are addressed:
- T008 now checks every acknowledged byte, and that no chunk is torn or misplaced, for both the `P` and the `C` file, with console proof that the command came while the writer was active. Corruption taints the run (escalate).
- T007 requires proven overlap and complete writer results.
- The ADMIN and inode-limit wording is corrected.

The rebuilt UFSTEST's CHECKLOOP also counts misplaced chunks. 23 new host regressions cover intact and damaged evidence. Guest run `20261130T175717Z-15258`: T001–T008 PASS, both phases rc 0, clean shutdowns, untainted, no operator assistance. Host suite: 241 tests OK (218 before + 23 new). Next: focused re-review of the criteria change.


## OSE-006 focused independent acceptance — 2026-11-30

Reviewed d062852 on `review/OSE-006-r2`: **VERIFIED, R06-1..3 closed, no new actionable findings.** Independent host241/241 pass (33 UFSD tests,23 new). Serial T007, lost stop data and torn/misplaced cancel data now fail; corruption reaches phase tainted=true/exit1, missing evidence fails without taint, and intact/drained writes pass. Exact C CHECKLOOP misplaced-counter logic passes host EBCDIC-buffer tests; rebuilt MVS module/XMIT match the new run.

Audited author run20261130T175717Z-15258:11 files hashed, job reports match spool, all criteria recomputed against console/results; both interrupted files retain44 chunks/22528 bytes, bad0/misplaced0. All eight outcomes pass, clean shutdowns, untainted; phases233/134s and IPLs9/8s. No fresh guest run by the reviewer this focused round; the prior independent repeat and its startup-assistance caveat remain retained. All64 prior evidence hashes intact;55 vendored files unchanged. Research qualifications/counts corrected; session leak remains observed and its initiator explanation a hypothesis. Disclosed follow-ups/security work are not waived. No containers/leases, source fixes, outreach, merge or push. See task card and artifacts/evidence/review-ose-006-r2/.

## OSE-006 merged; OSE-007 escalation resolved — 2026-11-30

The human merged OSE-006 to `main` (fee70f1) and pushed. OSE-007 was claimed from fee70f1 and immediately met its escalation trigger: pinned Sysgen and RAKF sources show that, by default, an ordinary user can read other users' data sets and every user's UFS home disk directly. The coordinator stopped and reported privately. The human decided to record the findings in the repository, to handle upstream communication personally, and to treat these defaults as outside OSE's responsibility. The audit continues with them as inputs. Findings UD-1..3 are in `docs/research/2026-11-30-identity-audit.md` (documented from source, plus one observed IPL order). No guest run, no profile change.

## OSE-007 implemented — 2026-12-01

The identity audit is written. It is based on reading source and configuration at the pins, with no guest run:
- **Identity.** MVS 3.8j with RAKF offers no unprivileged way for a server to learn its caller's identity unforgeably. The client-asserted UFSD identity, SSI and SRB pulls are infeasible. Password logins work only for remote sessions.
- **Feasible options.** Both read the ACEE that RACINIT builds at logon or job start (key-0 LSQA, anchored at ASXBSENV):
  - an OSE user SVC entry (M-5), the best candidate;
  - a trusted authorized broker (M-4).

  Both are new authorized code and **need the human's decision**.
- **SVC 244 and RACHECK.** SVC 244 is fully characterized (UD-3). UD-4: RAKF's RACHECK permits when no ACEE exists, so OSE must always pass an ACEE and deny when one is missing. No path for an ordinary user was found. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
- **Alternate paths A-1..A-9.** These cover FTPD, HTTPD, mvsMF, libufs, direct data sets, CSA in flight, batch PROD, volumes and host files. UFSD makes no read checks, so FTPD and mvsMF expose every UFS file to any user who signs on.
- **Threat model draft.** T-1..T-12 are in `docs/research/2026-12-01-threat-model-draft.md`.
- **Negative test plan.** It covers two ordinary users and an admin, in `tests/security/PLAN.md`.

Next: independent high-tier and human review, then the decisions listed on the card.

## OSE-007 independent review r1 — 2026-12-01

Reviewed `ec829b2` on `review/OSE-007-r1`: **changes requested**. R07-1/P2: pinned Sysgen applies ZP60034, so the plan's TSO SUBMIT job without an explicit `USER=` is not a reliable PROD baseline; correct the audit, E-5 interpretation, and test oracle. R07-2/P2: caller-key copying alone does not reject a readable foreign/key-0 source pointer; specify explicit pointer validation. R07-3/P3: cite HTTPD's actual route gate and `..` rejection for A-2. See the card for exact lines and evidence.

Repository and diff checks RC 0. Full host suite rerun outside the sandbox RC 0: 241 OK, 13 skips; the first sandboxed attempt failed on Git Bash DLL initialization. Eight pinned source trees and the original OSE-003 IPL/build logs were read. No guest or negative test ran, no RAKF profile changed, and no upstream contact, merge or push occurred. No concrete new ordinary-user/no-ACEE route was found. Human security review is still required after rework.

## OSE-007 rework after review r1 — 2026-12-01

r1 (9fd82f3) requested changes. All three are addressed, in documents only:
- **R07-1.** The pinned Sysgen applies the ZP60034 TSO SUBMIT exit (OSE-003 apply log, RC 0000). TSO-submitted jobs therefore run as the submitter; only jobs from a reader that bypasses the exit run as PROD. The audit, the test oracle (NEG-PL-05a/b/c) and E-5 are corrected. T-11 now covers the exit copying the clear-text logon password into job cards. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
- **R07-2.** The threat model gains an explicit pointer validation rule, P-1..P-7: range, common-area exclusion, private area, ISKE key match, residency, copy once, recovery. NEG-MR-02 requires rejection even where a read would succeed.
- **R07-3.** A-2 cites HTTPD's real `auth_gate` and its `..` rejection, and says that a `LOC=` route with `AUTH=` requires authentication.

Next: a focused re-review, then human security review.

## OSE-007 focused independent review r2 — 2026-12-01

Reviewed `4915585` on `review/OSE-007-r2`: **changes requested**. R07-3 is closed; the corrected ZP60034 build log, HTTPD routing and `finalize.jcl` hypothesis were checked against pinned sources. R07-4/P2: M-8 says any failed TSO SUBMIT exit condition means PROD, but an explicitly credentialed job is a counterexample; narrow the classification and the NEG-PL-05a preconditions. R07-5/P2: P-4's virtual-buffer `ISKE` check conflicts with pinned 2 KB `LRA`/`ISK` practice and the emulator's real 4 KB `ISKE`; P-5/P-6 do not yet establish stable residency through copy. See the card for exact lines and expected changes. No guest or negative test ran; no new ordinary-user/no-ACEE route was found. Human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. Host suite RC 0: 241 OK, 13 skips, with Git Bash on PATH. The changed-file scan found zero newly added password values; existing references to the published default remain. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r2 — 2026-12-01

r2 (3bb6c79) closed R07-3 and requested two changes. Both are addressed, in documents only:
- **R07-4.** A job's identity now follows the job card that reaches JES2. Explicit credentials run as the named user, an eligible TSO SUBMIT runs as the submitter, and only a card with no identity runs as PROD. NEG-PL-05a states the exit's eligibility preconditions. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
- **R07-5.** The pointer rule now checks keys on 2 KB real blocks: `LRA`, then `ISK`, never `ISKE`. It names `PGFIX` held through the copy as the residency candidate, and anchors the private-area bounds to `CVTGDA` → `PASTRT`/`PASIZE`. P-4..P-6 are marked unresolved, and the claim that the rule is sufficient is withheld until an ADR and a guest test.

Next: a focused re-review, then human security review.

## OSE-007 focused independent review r3 — 2026-12-01

Reviewed `c8c7d15` on `review/OSE-007-r3`: **changes requested**. R07-5 is closed for the design-only audit: the candidate uses pinned 2 KB `LRA`/`ISK`, identifies `PGFIX` as unverified, and withdraws the pointer-rule sufficiency claim. E-5 and NEG-PL-05a are limited to eligible TSO SUBMIT jobs. R07-6/P2 remains at M-8: a card containing only `PASSWORD=` causes ZP60034 to skip insertion but names no user, so the “either keyword means named user” statement is false. See the card for pinned RAKF lines and the required distinction. No guest or negative test ran, no new ordinary-user/no-ACEE route was found, and human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. Host suite RC 0: 241 OK, 13 skips, with Git Bash on PATH. The changed-file scan found zero newly added password values; pre-existing references to the published default remain. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r3 — 2026-12-01

r3 (4655009) closed R07-5 and requested R07-6. M-8 now classifies job cards by RAKF's actual RACINIT outcome:
- only a valid `USER=`/`PASSWORD=` pair runs as the named user;
- a `USER=` card with a wrong or missing password, or an unknown user, is rejected;
- a `PASSWORD=`-only card runs as PROD. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*

NEG-PL-05d covers the three partial cards. Documents only. Next: focused re-review, then human security review.

## OSE-007 focused independent review r4 — 2026-12-01

Reviewed `1cb83a5` on `review/OSE-007-r4`: **changes requested**. The R07-6 RAKF branches are accurately read, but R07-7/P2 remains: RAKF source shows what happens after receiving a RACINIT parameter list, while the mapping of partial JES2 JOB cards into that list has no cited primary evidence or guest observation. M-8 must label the partial-card outcomes hypotheses. NEG-PL-05d should state that its keyword-bearing cards make ZP60034 skip insertion, record predictions as such, and keep password values out of evidence. No guest or negative test ran; no new ordinary-user/no-ACEE route was found. Human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. Host suite RC 0: 241 OK, 13 skips, with Git Bash on PATH. The changed-file scan found zero newly added password values; pre-existing references to the published default remain. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r4 — 2026-12-01

r4 (5718584) requested R07-7:
- M-8's outcomes for partial job cards are now labelled hypotheses. The RAKF branches are proven, but how JES2 passes partial cards to RACINIT is not.
- NEG-PL-05d now states its own preconditions: the exit skips these cards. Its outcomes are predictions to check, and its no-password rule covers only the collected evidence.

Documents only. Next: focused re-review, then human security review.

## OSE-007 focused independent review r5 — 2026-12-01

Reviewed `3f2df3e` on `review/OSE-007-r5`: **changes requested**. NEG-PL-05d closes its part of R07-7: the exit-skip precondition, predicted outcomes, and evidence-only password constraint are clear. R07-8/P2 remains in M-8: line 210 includes a `PASSWORD=`-only card in an unqualified PROD conclusion, and line 214 calls the discussion documented despite the newly stated partial-card hypothesis. Qualify those two claims. No new ordinary-user/no-ACEE route found. No guest or negative test ran; human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. The changed-file scan found no added password value. Host suite with Git Bash on PATH: initial sandboxed run RC 1 because Bash/local clone fixture processes could not start; repeat outside the sandbox RC 0, 241 OK, 13 skips. Both attempts are recorded in the card. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r5 — 2026-12-01

r5 (446acfb): M-8 no longer states the `PASSWORD=`-only PROD outcome as settled, and its confidence label is now split per case (documented, hypothesis, not observed). Documents only. Next: focused re-review, then human security review.

## OSE-007 focused independent review r6 — 2026-12-01

Reviewed `8f29bb3` on `review/OSE-007-r6`: **changes requested**. The three edited M-8 statements now preserve the partial-card hypothesis. R07-9/P2 remains elsewhere: UD-4, M-4 and A-7 in the audit, the threat-model actor list, and the security plan's Batch default row call jobs “without `USER=`” PROD/PRDGROUP without excluding `PASSWORD=`-only cards. Narrow those claims or qualify the partial-card case. No new ordinary-user/no-ACEE route found. No guest or negative test ran; human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. The changed-file scan found no added password value. Host suite with Git Bash on PATH, outside the sandbox: RC 0, 241 OK, 13 skips. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r6 — 2026-12-01

r6 (20519dd) requested R07-9. Every "without `USER=` → PROD" statement in the audit, threat model and plan now says "a card that names neither `USER=` nor `PASSWORD=`": the five cited lines and four more found by a full sweep. UD-4 now names the open case: if job initiation skips RACINIT for a `PASSWORD=`-only card, that job would have no ACEE and pass SVC244. It is not excluded, NEG-PL-05d (i) settles it, and that outcome is a private escalation. Documents only.

## OSE-007 focused independent review r7 — 2026-12-01

Reviewed `99d91fc` on `review/OSE-007-r7`: **changes requested**. The current audit, threat model and security plan close R07-9, but the repository-wide tracked-file scan found R07-10/P2: older status and OSE-007 handoff entries still state the `PASSWORD=`-only PROD outcome as fact, and two broader summaries omit the exit-eligibility and credential qualifications. Preserve the dated history while clearly marking those conclusions superseded or qualifying them. No new concrete ordinary-user/no-ACEE route found. No guest or negative test ran; human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. The changed-file scan found no added password value. Host suite with Git Bash on PATH, outside the sandbox: RC 0, 241 OK, 13 skips. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r7 — 2026-12-01

r7 (d2bd645) requested R07-10. Nine dated status and card entries that stated a since-corrected PROD rule as fact now carry an inline "Superseded 2026-12-01" marker pointing to identity audit UD-4 and M-8: the two cited, plus seven found by a whole-repository sweep. Their original text is kept. Documents only.

## OSE-007 focused independent review r8 — 2026-12-01

Reviewed `6da5899` on `review/OSE-007-r8`: **changes requested**. The nine status/card author entries all carry superseded markers, and reviewer findings quoting old wording were excluded. R07-11/P3 remains in the whole-repository scan: coordinator usage notes for attempts 3 and 4 retain the old three-way classification and the `PASSWORD=`-only PROD outcome without correction. Mark those historical notes superseded or append keyed corrections while retaining both attempt records. No new concrete ordinary-user/no-ACEE route found. No guest or negative test ran; human security review remains required after rework.

`check_repo.py` and the author-range `git diff --check` RC 0. The changed-file scan found no added password value. Host suite with Git Bash on PATH, outside the sandbox: RC 0, 241 OK, 13 skips. No profile change, upstream contact, merge or push.

## OSE-007 rework after review r8 — 2026-12-01

r8 (5ac8bdb) requested R07-11. The two coordinator ledger notes (attempts 3 and 4) that stated a superseded identity classification now carry a superseded qualifier, with their metrics unchanged. A search of every tracked file found no other coordinator statement of a partial-card or PROD classification that is neither current and qualified nor marked superseded. Documents only.

## OSE-007 focused independent review r9 — 2026-12-01

Reviewed `83dc42f` on `review/OSE-007-r9`: **VERIFIED** at the documents-only technical-review scope. R07-11 is closed: coordinator ledger attempts 3 and 4 retain their original notes and metrics with one superseded qualifier each. The whole tracked repository has no remaining unqualified coordinator claim that the partial-card PROD outcome is settled. The current audit, threat model and plan leave it unresolved. No concrete ordinary-user/no-ACEE route found. No guest or negative test ran. Human security review and the authorized-code decision remain required before integration.

`check_repo.py` and the author-range `git diff --check` RC 0; changed-file scan found no added password value. Host suite with Git Bash on PATH, outside the sandbox: RC 0, 241 OK, 13 skips. No profile change, upstream contact, merge or push.

## Human decision: M-5 trusted entry — 2026-12-01

The human chose M-5, an OSE user SVC as the only way in, for unforgeable caller identity (identity audit M-5). This selects the mechanism only. Spec §3.2 still forbids a new SVC or authorized code until reviewed, so design, interface contract and threat model come first, with independent high-tier and human review. M-4 is not pursued. Still open: the authorized resource manager, experiments E-1 and E-5, the NEG-PL baseline (including NEG-PL-05d (i)), SVC number and guest installation, and scheduling against OSE-008 and OSE-010. Follow-up card OSE-017 is proposed. Documents only.

## OSE-007 merged — 2026-12-01

The human accepted the security review and instructed the merge. OSE-007 merged to `main` (ed18270). Documents only: identity audit, threat model draft, negative test plan. Open items stay with the human: the authorized resource manager, experiments E-1 and E-5, the NEG-PL baseline (including NEG-PL-05d (i)), and OSE-017 scheduling (branch `plan/OSE-017-identity-svc-design`, not merged). Not pushed. Next: OSE-008.

## OSE-007 experiment E-5 run — 2026-12-01

The human approved E-5 while the OSE-008 review was running. Two runs on new disposable volumes, restored from the verified baseline snapshot under leases; harness `tests/experiments/e5/`; branch `exp/OSE-007-E5-tso-submit`. Observed in both runs:
- A job whose card names neither `USER=` nor `PASSWORD=`, SUBMITted from interactive TSO by MVSCE02, runs as MVSCE02/USER, with the exit-inserted card in its JCL listing and the password blanked.
- The same card through the internal reader without TSO SUBMIT runs as PROD/PRDGROUP with `RAKF0011I`.
- No guest password appears in any exported output (counts only).

This resolves OSE-008 X-6 for this build: Sysgen's note does not hold here. Partial cards and `ASXBPSWD` were not tested. Run 1's TSO driver had a wrong message pattern and run 2 repeated the experiment cleanly. Note: `docs/research/2026-12-01-e5-tso-submit-identity.md`. Volumes kept for inspection. Needs independent review before merge.

## OSE-007: E-5 results carried into the audit — 2026-12-01

At the human's request, E-5's observations were added to the merged OSE-007 documents as inline update markers: identity audit, threat model T-11, and security plan. The audit also gets a dated results section. Observed now: the M-8 eligible case, internal-reader PROD, and a clean printed output. Unchanged and open: partial cards, card reader and RJE, E-1, and the spool data set. Same branch as the E-5 run; documents only.

## OSE-007: cross-memory row qualified — 2026-12-01

At the human's request, the identity audit's control-block row "Cross-memory services | absent" and M-7's evidence now carry a qualification marker, the same correction as OSE-008 R08-1. The macros are not in maclib370; OS-level absence on MVS/CE is a hypothesis; SRBs are the only cross-address-space mechanism found in the macros. Original wording kept. Same branch; documents only.

## OSE-007 E-5 independent review — 2026-12-01

Reviewed `61dd82a` on `review/OSE-007-E5`: **changes requested**. The saved spool and hardcopy evidence supports the two tested identities; the probe reads only its own ASCB/ASXB/ACEE and does not read `ASXBPSWD`. R07-E5-1/P2: raw output and console may remain in persistent evidence on a collection or analysis failure. R07-E5-2/P3: the summary includes printed REXX source as probe output. R07-E5-3/P3: two conclusions should be limited to the tested card paths. Six cited evidence hashes match. No guest or negative test ran in review. See the card for details.

## OSE-007 E-5 rework after review — 2026-12-01

The review (292f2ba) requested R07-E5-1..3; all are addressed. Raw guest output, the console included, is now removed on every exit by a trap chained to the lease cleanup, and the analysis never keeps partial output. Eight host-only tests with fake credentials cover success and failure paths; they found and fixed a trap that stopped before lease cleanup under `set -e`. Probe output excludes printed source lines. Two conclusions and their carry-over markers are narrowed to the tested jobs and route. The carry-over commits dc1033d and 7071f34 still need review. No guest run.

## OSE-007 E-5 independent review r2 — 2026-12-01

Reviewed `d909921` on `review/OSE-007-E5-r2`: **VERIFIED**. R07-E5-1..3 are closed. All E-5 update markers in the identity audit, threat model and security plan stay within the two observed job paths and printed evidence; other readers, partial cards, SVC 244, storage keys, the TSO ACEE and JES2 spool data set remain open. The cross-memory qualifiers distinguish absent macros from unproved OS-level absence. Six saved evidence hashes match. Focused host-only suite: 8 OK, RC 0 with Git Bash on PATH. No guest or negative test ran in review. See the card.

After review, the two exited E-5 containers and disposable volumes `ose-e5-20261201` and `ose-e5-20261201-2` were removed under separate leases. The final Docker listing found no matching volume and both leases were released. Redacted host evidence remains.

## OSE-007 E-5 merged — 2026-12-01

The human approved the merge of the verified E-5 work (review 3834ab9). It is merged to `main` as f2f4a22 and covers:
- the experiment note and harness `tests/experiments/e5/` with its host-only tests;
- the results carried into the identity audit, threat model and plan;
- the cross-memory qualification.

The disposable volumes were removed by the reviewer. Not pushed.

## OSE-008 EXP-007 run; escalation UD-5 recorded as an upstream issue — 2026-12-01

The human approved EXP-007. Two runs on disposable volumes; harness `tests/experiments/e7/`; branch `exp/OSE-008-EXP-007-unprivileged-start`.
- **Case 7e started the test procedure:** an ordinary user's job wrote a JES2 command card (`/*$VS,'S OSEXP7'`) to the internal reader. It ran as a started task under the default STC account, whose group holds SVC 244 and `DATASET * ALTER`.
- **The other cases did not:** SVC 34 from an unauthorized program, JCL command statements (they prompt the operator, answered N), and the card after the JOB statement.
- **Handling:** the escalation trigger was met, so the coordinator stopped and reported privately. The human decided to record it as an upstream issue: identity audit UD-5, threat model T-13, note `docs/research/2026-12-01-exp007-unprivileged-start.md`, with an issue summary for the human to send. Nothing was published outside the repository.
- **Not tested:** other commands, and code execution through a started procedure.
- **Hygiene:** no password appears in the exported output. The volumes are kept for inspection. Needs independent review before merge.
## EXP-007 independent review — 2026-12-01

Review `review/OSE-008-EXP-007` of `8e03533..d92ff65`: changes requested (R08-E7-1, reply-ID reuse; R08-E7-2, A-10 overstates observed access). Run 2 confirms START of the fixed test procedure under the default STC account; the two operator prompts were suppressed. Redacted evidence and hashes checked. The disposable volumes `ose-exp007-20261201` and `ose-exp007-20261201-2` were removed under leases after review, with no containers attached; leases were released. See the OSE-008 card for findings. No guest test, merge, push, profile change, or upstream contact.

## OSE-008 EXP-007 rework after review — 2026-12-01

Review da55681 requested R08-E7-1 and R08-E7-2; both are addressed. The operator-reply handler now answers each `IEF166D` occurrence once, identified by its console position rather than its reusable reply ID; four host-only tests cover it, and the E-5 tests still pass. Identity audit A-10 now separates the observed START of a fixed `IEFBR14` procedure under the STC account from the untested hypothesis of access of the user's choosing. No guest run.
## OSE-008 EXP-007 r2 independent review — 2026-12-01

Review `review/OSE-008-EXP-007-r2` of `da55681..70cedec`: changes requested. R08-E7-1 and the observed/hypothesis split in R08-E7-2 are closed. R08-E7-3 asks that the unverified JES2 site restriction be labelled a mitigation hypothesis; a non-default STC identity limits authority but does not prevent START. E-7: 4 tests OK; E-5 with Git Bash: 8 tests OK. Repo and diff checks RC 0. No guest run, merge, push, profile change, or upstream contact.

## OSE-008 EXP-007 rework after review r2 — 2026-12-01

Review c7e7ee1 requested R08-E7-3: the JES2 internal-reader and STC-identity site restriction in A-10 and T-13 is now labelled an untested hypothesis. Documents only.
## OSE-008 EXP-007 r3 independent review — 2026-12-01

Review `review/OSE-008-EXP-007-r3` of `c7e7ee1..de80c5b`: VERIFIED. A-10 and T-13 distinguish the observed START from untested user-chosen access and site mitigation; R08-E7-3 is closed. Repo and diff checks RC 0. Documents only; no guest run, merge, push, profile change, or upstream contact.

## OSE-008 implemented — 2026-12-01

Source audit at the pins, no guest run. MVS 3.8j at the pin has no cross-memory services and no address-space create service; new address spaces come only from START, TSO logon or a JES2 initiator. libc370 keeps per-thread state (errno, strtok, asctime) per TCB and per-process state per program invocation; three items are shared between threads without serialization (`inet_ntoa` buffer, socket error word, `@@IDCAMS` save areas). Process models: PM-A (TCB per process, shared address space) fails spec §3.1 for multiple users (no storage isolation, one identity per address space); PM-B (address space per process) isolates but needs an authorized launcher, because a started task runs as STC/STCGROUP with SVC244; PM-C (address space per user, TCBs per process) is proposed as the M2 starting point. Seven experiment designs (EXP-001..007), none run. For the human: a conflict between Sysgen's notes and OSE-007 M-8 on TSO SUBMIT identity (OSE-007 E-5 decides), and EXP-007, a negative test of whether an ordinary user can START a procedure. Documents only. *[Superseded 2026-12-01 (R08-1, R08-3, R08-4): the macros for cross-memory services and address-space creation are not in maclib370; OS-level absence and the exclusivity of the listed routes are hypotheses. Separate runtimes for two programs in one address space are a hypothesis for EXP-003. PM-B identity includes PROD and unresolved partial cards. PM-A's lack of storage isolation is expected, not shown (EXP-003). Current: execution-model audit X-1, X-2, X-4.]*

## OSE-008 independent review r1 — 2026-12-01

Reviewed `cbdb604` on `review/OSE-008-r1`: **changes requested**. The pinned sources support the named macros and much of the runtime description, but R08-1/P2 says absence from the TK5-derived macro tree is overextended to absence of OS services (including EXP-006's oracle). R08-2/P2 independently found six active `_HexFloat` globals and mutable pointer aliases absent from G-1..G-9. R08-3/P2 asks that separate module/runtime copies stay conditional on EXP-003. R08-4/P2 restores PROD and partial-card distinctions to PM-B identity. R08-5/P3 asks for an experiment or scope decision for U-8. R08-6/P3 removes an unsupported C99 thread requirement. See the card for pinned file:line evidence. No guest or negative test ran. Human decisions on authorized code and the X-6 source conflict remain open.

`check_repo.py` and the author-range `git diff --check` RC 0; scanner hashes match the card; changed-file scan found no password value. Host suite with Git Bash on PATH, outside the sandbox: RC 0, 241 OK, 13 skips. No profile change, upstream contact, merge or push.

## OSE-008 rework after review r1 — 2026-12-01

Review r1 (46567ab) requested R08-1..6, all addressed:
- macro absence is no longer stated as OS absence;
- the libc370 global-state list was re-derived with a better scanner: 62 writable objects, all listed, adding the float objects, dynalloc tables and exported pointers;
- separate module copies and runtimes for two programs are hypotheses for EXP-003;
- PM-B identity includes PROD and the unresolved partial-card cases;
- U-8 has a conditional design, EXP-008, which needs human approval before it is written and before it runs;
- the C99 claim is removed.

A sweep of all OSE-008 text made further corrections, including a superseded marker on the earlier status entry. The merged OSE-007 control-block table has the same macro-versus-OS overstatement; a follow-up there is the human's decision. Documents only.

## OSE-008 independent review r2 — 2026-12-01

Reviewed `5b1cdee` on `review/OSE-008-r2`: **changes requested**. R08-1..6 and the four-category wording sweep are closed. The 62 non-const source occurrences were reconciled against pinned libc370 declarations, including inactive branches; G-1..G-10 represent them. R08-7/P2 remains: EXP-008 assumes ATTACH plus an ECB lets the driver alter a child's TCBPKF before dispatch, and treats fetch/store success as a measurement of the allocated block's storage key. Neither follows from the cited macros. The experiment needs a sound synchronization and key measurement design before human approval of authorized code. No guest or negative test ran in review. See the card.

## OSE-008 rework after review r2 — 2026-12-01

r2 (ba9a486) closed R08-1..6 and requested R08-7. EXP-008 no longer assumes a pre-dispatch key change through ATTACH's ECB, or infers storage keys from access success. Phase A settles the prerequisites from documentation; phase B runs only if phase A documents a supported mechanism, reads keys with a gated privileged helper, and records accesses as permitted or refused. The PM-A wording and X-3's count definition are aligned. Documents only.

## OSE-008 independent review r3 — 2026-12-01

Reviewed `b17599c` on `review/OSE-008-r3`: **changes requested**. The unsupported ATTACH/ECB pre-dispatch assumption and `TCBPKF` patch are removed (R08-7 closed). R08-8/P2: the no-MODESET-key-operand claim overlooks `KEYADDR=`, which loads a byte and issues `SPKA` for the current PSW key. R08-9/P2: the proposed `ISK/ISKE` measurement needs `LRA` plus `ISK` per real 2 KB block and a separate way to observe each child's execution key; `ISKE` is not a suitable 2 KB oracle. No authorized code or guest run; see the card.

## OSE-008 rework after review r3 — 2026-12-01

r3 (4626ce7) closed R08-7 and requested R08-8 and R08-9, both in EXP-008. MODESET's `KEYADDR=` and `EXTKEY=` paths are now covered: they switch the current PSW key with `SPKA` but assign no task key. Storage keys are read per 2 KB block with `LRA` + `ISK` under `PGFIX`, never `ISKE`. The accessing PSW key is a separate prerequisite (SDWA PSW for refused accesses, `IPK` if available for permitted ones), and a result without it is marked not decisive. Documents only.

## OSE-008 independent review r4 — 2026-12-01

Reviewed `0483590` on `review/OSE-008-r4`: **changes requested**. The MODESET source inventory and per-2 KB `LRA`/`ISK` method close R08-8 and R08-9. R08-10/P2: EXP-008 releases `PGFIX` after measuring storage keys, before the child accesses the block, and assumes runtime alignment from GETMAIN's `BNDRY=PAGE` flag. R08-11/P2: a refused S0C4 is counted without checking the SDWA program-interruption code, and `SDWAEC1` is used without establishing EC mode versus the BC-mode PSW. These can make the proposed isolation result non-decisive. No authorized code or guest run; see the card.

## OSE-008 rework after review r4 — 2026-12-01

r4 (05c8f44) closed R08-8 and R08-9 and requested R08-10 and R08-11 in EXP-008.
- The page fix is now held through the tested accesses, and keys are measured again afterwards.
- The returned range is checked rather than assumed aligned.
- Which SDWA error PSW is valid, and the protection-exception interruption code, are calibrated before any refusal counts.
- Setup failures are kept apart from isolation results.

Documents only.
## OSE-008 r5 independent review — 2026-12-01

Review `review/OSE-008-r5` of `05c8f44..9c2c37b`: changes requested. R08-10 is closed; R08-11 now records both SDWA error-PSW copies and interruption code, but R08-12 remains: the calibration does not establish its PSW key or protection cause independently, and does not define ambiguous SDWA-copy handling. See the OSE-008 card. `check_repo.py` and range `diff --check` RC 0. Documents only; no guest run, authorized code, merge, push, profile change, or upstream contact.

## OSE-008 rework after review r5 — 2026-12-01

r5 (c330353) closed R08-10 and requested R08-12. EXP-008's calibration now:
- sets and confirms the PSW key without using the SDWA;
- proves key protection with refused/permitted pairs on a measured address;
- handles one, both or neither valid SDWA copy explicitly.

Each later refusal needs a permitted control access. Documents only.
## OSE-008 r6 independent review — 2026-12-01

Review `review/OSE-008-r6` of `c330353..4716efa`: changes requested. R08-12's independent PSW-key and differential-cause calibration is closed. R08-13: EXP-008 still reads EC-mode `SDWAICD1` even if the BC error PSW is selected; the pinned SDWA also defines BC `SDWAINTA`. Qualify the interruption-code field by mode before a BC refusal is decisive. Repo and diff checks RC 0. Documents only; no guest run, authorized code, merge, push, profile change, or upstream contact.

## OSE-008 rework after review r6 — 2026-12-01

r6 (cd0abcd) closed R08-12 and requested R08-13. EXP-008 now reads the program-interruption code from the selected SDWA copy's own field (`SDWAINTA` for BC, `SDWAICD1` for EC), records both, and requires agreement when both copies are valid. Documents only.
## OSE-008 r7 independent review — 2026-12-01

Review `review/OSE-008-r7` of `cd0abcd..1d73b29`: changes requested. R08-13 is closed for a single valid SDWA copy. R08-14: the two-copy path compares two-byte BC `SDWAINTA` with one-byte EC `SDWAICD1` without a source-backed normalization; one historical EXP-008 line still states the old EC-only rule. Repo and diff checks RC 0. Documents only; no guest run, authorized code, merge, push, profile change, or upstream contact.

## OSE-008 rework after review r7 — 2026-12-01

r7 (45cb120) requested R08-14. EXP-008 now compares each SDWA copy's whole 2-byte code field (`SDWAINTA` or `SDWAINC1`) with its own calibrated value. Across copies it compares only the low byte of `SDWAINTA` with `SDWAICD1`, and only when the calibration showed that they correspond. Documents only.
## OSE-008 r8 independent review — 2026-12-01

Review `review/OSE-008-r8` of `45cb120..2314b27`: changes requested. R08-14's field widths and within-copy comparison are corrected. R08-15: P8-5's conditional cross-copy rule conflicts with later “same code,” “codes differ” and “one consistent code” requirements; an older EC-only revision line remains unmarked. Repo and diff checks RC 0. Documents only; no guest run, authorized code, merge, push, profile change, or upstream contact.

## OSE-008 rework after review r8 — 2026-12-01

r8 (363c4e9) requested R08-15. EXP-008's two-copy rule is now unambiguous: codes must be consistent within each SDWA copy across both calibration faults, and different BC and EC values do not invalidate the two-copy case. The decisive lists follow that rule, and the older EC-only revision line is marked superseded. Documents only.
## OSE-008 r9 independent review — 2026-12-01

Review `review/OSE-008-r9` of `363c4e9..39e7994`: VERIFIED. R08-15 is closed: P8-5 and the decisive conditions now require consistency per SDWA copy across calibration faults, permit different BC/EC calibrated values, and condition the cross-copy comparison on calibration. The historical EC-only statement is marked superseded. Repo and diff checks RC 0. Documents only; EXP-008's human gate remains before authorized code or guest work. No merge or push.

## OSE-008 and EXP-007 merged — 2026-12-01

The human approved merging both verified branches. EXP-007 is merged to `main` as 96b641b: the note, identity audit UD-5 with A-10, threat model T-13, and harness `tests/experiments/e7/`. OSE-008 is merged as 1483b0c: the execution-model audit, EXP-001..008 and the card. The merge conflicts were all appended records on both sides; both sides were kept, and one duplicated card section was removed. Not pushed.

Follow-ups:
- **UD-5 cross-reference.** OSE-008's X-5 and PM-B predate EXP-007. They should cite UD-5, which shows that an ordinary user can START a procedure through a `/*$VS` card on the internal reader. That is a small documents change for a short review.
- **OSE-017.** The M-5 design card is still on `plan/OSE-017-identity-svc-design`, unreviewed.
- **Next gate.** OSE-010 (M0b gate): OSE-007 and OSE-008 are both merged now.

## OSE-017 proposed card independent review — 2026-12-01

Review `review/OSE-017-r1` of `b23912b..3cec711`: changes requested on the proposed M-5 design card, not on an SVC implementation. R17-1 adds merged UD-5/A-10/T-13 and untrusted START to the security inputs; R17-2 classifies E-2 as a negative write test; R17-3 bars implementation approval while pointer-validation P-4..P-6 remain unresolved. The plan branch predates completed E-5 and merged OSE-008/EXP-007 evidence. Repo and diff checks RC 0. Documents only; no guest run, authorized code, merge, push, profile change, or upstream contact.

## OSE-017 card rework after review r1 — 2026-12-01

Review 71a1ade requested R17-1..3, all addressed on `plan/OSE-017-identity-svc-design`, which is now reconciled with `main`:
- the design must assume untrusted START of any OSE procedure under the default STC identity (UD-5, T-13), with matching negative tests;
- E-2 / NEG-ID-02 is a negative test with its own approval;
- no SVC implementation approval while P-4..P-6 are unresolved.

Documents only.
## OSE-017 proposed card focused review r2 — 2026-12-01

Review `review/OSE-017-r2` of `71a1ade..ac37f2c`: VERIFIED for the proposed card. R17-1..3 are closed: UD-5/T-13 and untrusted START enter the design and tests, E-2 is a separately approved negative test, and unresolved P-4..P-6 block SVC implementation approval. The card was checked across the merge; this status file differs from `main` only in OSE-017 entries. Repo and diff checks RC 0. No SVC design or code was approved, and no guest run, merge or push occurred.

## OSE-008 UD-5 cross-reference — 2026-12-01

At the human's instruction ("accept the UD-5 reference"), the execution-model audit's X-1 START row, PM-B, X-5, U-7 and X-9 item 2 now carry update markers. They point to EXP-007, identity audit UD-5 and threat model T-13: ordinary users can START a procedure through a `/*$VS` card on the internal reader. The human accepted it without a separate review round; the referenced findings were independently verified. Documents only.

## OSE-010 implemented — 2026-12-01

The M0b gate review is drafted on `task/OSE-010-m0-gate` for independent review and the human's decision.
- **Re-run evidence:** host suite 241 OK on `main`; the UFSD guest suite T001–T008 PASS on a new disposable volume (run 20261201T205125Z-16780); the E-5 and EXP-007 guest runs from the same day.
- **Assessment:** UFSD row met; identity and execution rows met as **feasibility** results, with the open items listed in the card.
- **Spec §10 questions:** all seven answered with evidence.
- **Proposed ADRs:** 0009 (single-user PM-C lab first; the shell runs authorized through SVC 244 in the lab, because libufs requires it; multi-user gated by M2 and M3), 0010 (keep UFSD; never trust its client-asserted identity; M-5 in front), 0011 (M-5; fail closed; no implementation while P-4..P-6 are open).
- **M1 cards OSE-101..105:** shell skeleton, POSIX file layer, external-command registry, basic commands, M1 acceptance suite. All are single-user lab only and BACKLOG until the human accepts M0b.

No security gate is waived. Documents only, apart from the guest re-run.
## OSE-010 independent high-tier review r1 — 2026-12-01

Review `review/OSE-010-r1` of `632da32..e2a42ef`: changes requested. The saved UFSD rerun supports T001–T008 PASS with no taint; the identity and execution gate rows claim feasibility only, and the ADRs remain Proposed. R10-1 qualifies ADR 0009 PM-B isolation and ADR 0010's UD-5 access claim; R10-2 corrects the registry trust boundary for an ADMIN/SVC244 lab shell; R10-3 requires an explicit SVC244 authorization lifetime and recovery check; R10-4 qualifies the RAKF partial-card case in §10; R10-5 completes the exact Hercules pin and C-subset limits. See the OSE-010 card. Repo/diff checks RC 0. No optional guest repeat, security test, merge, or push.

## OSE-010 r1 rework — 2026-12-02

R10-1..R10-5 addressed on `task/OSE-010-m0-gate`; see the card's "Rework after r1" section. ADR 0009 qualifies PM-B isolation and states that nothing in the lab is protected from the ADMIN shell user; ADR 0010 separates UD-5 (observed START) from A-10 (untested); OSE-103's registry boundary is command text and unprivileged users only; OSE-101 defines the `JSCBAUTH` lifetime and tests it, with the post-ABEND state an open lab risk; §10 states the partial-card case, the exact Hercules pin and the measured C-subset limits. Documents only; no guest run.

### 2026-12-02 — OSE-010 r2 and M0b decision

`review/OSE-010-r2` of `d67c446..bb80178`: **VERIFIED**. R10-1..R10-5 closed, no new finding. The owner delegated the gate/ADR/spec/queue decisions to the independent reviewer. M0b passes as feasibility, completing M0; it does not establish multi-user security. ADRs 0009–0011 are Accepted, including the ADMIN/SVC244 single-user lab exposure. Spec §2 now names installed RAKF v2.1.0 (`941b07dc`). The M1 queue is released in dependency order: OSE-101 READY; OSE-102..105 BACKLOG until their listed predecessors are VERIFIED/MERGED. M2/M3, P-4..P-6, negative tests and known upstream defects remain open. No guest/host rerun, merge or push in this review.

After the review, `ose-g010-a` was removed under an OSE-010-REVIEW lease: `docker ps -a --filter volume=ose-g010-a` returned no containers, `docker volume rm ose-g010-a` RC 0, the lease was released, and follow-up volume and lease checks returned empty/no leases.

## OSE-010 merged — 2026-12-02

`task/OSE-010-m0-gate` (with reviews r1 and r2) merged to `main` as `4a062d4`. M0 is complete; ADRs 0009–0011 Accepted; OSE-101 READY. Not pushed.

## OSE-101 implemented — 2026-12-02

The OMVS shell skeleton is on `task/OSE-101-omvs-shell-skeleton`. It is single-user lab only, and invoked with `CALL '<hlq>.OSE.LOAD(OMVS)'`.

Guest run `20261202T054436Z-20021` on disposable volume `ose-g101-a`, under a lease: all 21 required checks passed and the shutdown was clean.
- **Attention:** TGET rc 8 observed; the shell exits with 130.
- **Recovered ABEND:** authorization is cleared and the shell exits with 134.
- **MVSCE02:** refused, gains no authority, no ABEND.
- **JSCBAUTH at READY:** 0 after every case, including one unrecovered ABEND. What cleared it there is not identified.
- **Code page:** `[` and `]` from cc370 show as `Ý` and `¨` on the 3270. This matters for spec §3.3.

The host suite gives 251 OK. Independent high-tier and human review is needed. Nothing is merged or pushed.

## OSE-101 independent review r1 — 2026-12-02

Review `review/OSE-101-r1` of `b9d75d7..087f112`: **changes requested**. The independent guest repeat on fresh leased `ose-review-101-r1` passed all 21 required checks and clean shutdown (run `20261202T064335Z-22574`, 228 s, `summary.txt` SHA-256 `d5e95b5a…ed130dcd84`); the author run's positive evidence also matches its handoff. R101-1/P1: `auth_end()` does not verify that RAKF SVC 244 cleared `JSCBAUTH` before returning to READY. R101-2/P2: a failed STAX cancellation is ignored before the exit's module returns. R101-3/P2: acceptance 1's task/ENQ/storage condition lacks direct evidence. R101-4/P2: acceptance 2a's external-command state check is unrun and needs an explicit transfer to OSE-103 or an equivalent test. See the card for pinned-source citations and details. Authorized execution still needs human review after rework; no merge or push.

`check_repo.py` and range `diff --check` RC 0. Full host suite rerun RC 0: 251 tests, 13 skipped (the first sandboxed attempt failed on temporary Git fixture access). After review, author volume `ose-g101-a` and reviewer volume `ose-review-101-r1` were removed under separate leases; both leases were released and verified absent. No profile, upstream or production change.

## OSE-101 r1 rework — 2026-12-02

All four r1 findings are addressed on `task/OSE-101-omvs-shell-skeleton` (`d8fa025` and the documentation commit after it).
- **R101-1 and R101-2:** the shell checks that JSCBAUTH is clear and that the STAX cancel worked. If either fails, it does not return normally: it prints a message, tells the user to LOGOFF, and ABENDs U3903 or U3904.
- **R101-3:** the probe measures the job step's task count and largest free block. The ENQ part of acceptance 1 is amended by human decision.
- **R101-4:** the external-command JSCBAUTH check moved to OSE-103 acceptance 6, with human approval.

Guest run `20261202T074729Z-25192` on the new disposable volume `ose-g101-b`, under a lease: all 27 required checks passed and the shutdown was clean.
- **Measurements:** TASKS 4 and FREEK 7924 KiB were constant across every probe.
- **Shared JSCB:** OMVS and the probes share one JSCB per logon.
- **Failure paths:** both test-build failure paths were caught. The bit read 0 at the next READY after both unrecovered ABENDs; the mechanism is not identified.
- **LOGOFF remedy:** a new logon reads 0.

Host suite: 255 OK. Re-review and human review are next. Nothing is merged or pushed.

## OSE-101 independent review r2 — 2026-12-02

Focused `84786c3..5f3e611` and authorized-code fix `edbf502..d8fa025` on `review/OSE-101-r2`: **changes requested**. R101-1's SVC 244 clear postcondition and R101-4's OSE-103 test transfer are closed. R101-2 remains: `_staxfail` cancels the real exit before faking a nonzero RC, while the actual failed-cancel path ABENDs without showing that a queued exit is gone. R101-5/P2: the resource verdict omits the pre-shell FREEK baseline and its largest-free-block measure cannot prove no retained storage. R101-6/P2: failed STAX installation prints a warning and continues into the prompt. See the card for source citations and the local criteria replay.

Independent guest run `20261202T101152Z-27867` on fresh leased `ose-review-101-r2`: all 27 checks True, clean shutdown, 264 s; TASKS 4 and FREEK 7924 KiB at every probe, rebuilt payload hashes matching the author, `summary.txt` SHA-256 `46f1eb46…807ac28cf`. Host suite RC 0: 255 OK, 13 skipped. `check_repo.py` and both range diff checks RC 0. No profile change, real RACHECK-denial or STAX-cancel-failure injection, merge or push. After review, `ose-g101-b` and `ose-review-101-r2` were removed under separate leases and verified absent. Human authorized-context review remains required after rework.

## OSE-101 r2 rework — 2026-12-02

All three open r2 findings are addressed on `task/OSE-101-omvs-shell-skeleton`.
- **R101-2:** the attention exit is now CVTBRET, the nucleus's permanent `BR 14`, so a stale exit can never run freed code. Attention is seen as TGET RC 8. A really-queued exit followed by U3904 and PA1 at READY did no harm.
- **R101-5:** the storage check compares against the true baseline and also measures total free subpool 0. Acceptance 1 is narrowed to this measure; the human must confirm the wording.
- **R101-6:** without an attention exit, the shell refuses to start.

Reading the TSB's STAX count was tried and dropped: the TSB is fetch-protected (S0C4).

Final guest run `20261202T104953Z-33073` on disposable volume `ose-g101-c`, under a lease: all 29 required checks passed and the shutdown was clean.

Host suite: 256 OK. Re-review and human review are next. Nothing is merged or pushed.

## OSE-101 independent review r3 — 2026-12-02

Focused `fa9b286..f25909c` on `review/OSE-101-r3`: **VERIFIED at the independent technical tier for the single-user lab scope; no new actionable findings.** R101-2 is closed for the executable STAX target: the exit now points to resident CVTBRET, and a deliberately queued exit followed by U3904 and PA1 at READY passed. R101-5 is closed at the amended measurement scope: the resource verdict compares task count, FREEK and TOTALK against the pre-shell baseline. R101-6 is closed: a simulated STAX installation failure refuses startup. The card records pinned-source checks, criteria replay, and the authorized-code review.

Human review remains for the ADMIN/SVC 244 authorized context and acceptance-1 wording. The residual STAX parameter-list lifetime question is explicit: a passed PA1 after U3904 does not prove that every real failed-cancel/ABEND timing avoids dereferencing the parameter list in the CALLed module. No security or multi-user approval is claimed.

`python scripts/check_repo.py` and `git diff --check fa9b286..f25909c` RC 0; host suite RC 0, 256 OK and 13 skipped. First independent guest attempt on fresh leased `ose-review-101-r3` failed at IPL startup without reaching OMVS checks; the sequential fresh-restore retry passed all 29 required checks, clean shutdown, 278 s. Evidence run `20261202T122934Z-38113`, `summary.txt` SHA-256 `9b5cef0c…5926c86f3`. The failed run `20261202T120601Z-35708` is retained. Author volume `ose-g101-c` and reviewer volume were removed under separate leases and verified absent. No profile change, merge or push.

## OSE-101 human decision — 2026-12-02

The human accepted the r3 result: the SVC 244 authorized context for the single-user lab, the TAXESTAX parameter-list residual as an open lab risk (now under Risks), and the narrowed wording of acceptance 1. Instruction: merge to `main` and push, then start OSE-102 and OSE-103.

## OSE-101 merged — 2026-12-02

`task/OSE-101-omvs-shell-skeleton` (with reviews r1, r2 and r3) merged to `main` as `024859e` and pushed on the human's instruction. OSE-102 and OSE-103 are unblocked.

## OSE-102 implementation — 2026-12-02

POSIX file layer over libufs on `task/OSE-102-posix-file-layer-libufs`: `src/libose` (15 calls, OSE headers), host tests (mapping logic in C with host gcc, oracle), guest tests T-PSX-001..007. Guest run `20261202T131059Z-38500` on disposable `ose-g102-a` under a lease: all 7 tests pass, clean shutdown; run 1 failed one check and found a UFSD defect (see Risks). `docs/compatibility.md`: 15 functions `limited` with test IDs.

For the human:
1. **ENOSYS:** libc370 (2.25.1 and 2.29.2) defines it only inside `#if 0`; OSE-012 L-2 said it exists as 38, which is wrong (38 is ENOTSOCK). OSE-102 defines ENOSYS = 88, in a gap libc370 leaves unused. This is a provisional ABI choice; the alternative is EOPNOTSUPP (45).
2. **Upstream report** of the create-under-a-file defect: the human handles it (2026-12-02); see `docs/research/2026-12-02-ufsd-create-under-file.md`.

Independent high-tier review next. Nothing merged or pushed.

## OSE-102 independent review r1 — 2026-12-02

Focused `8c7c459..aa3f1c6` on `review/OSE-102-r1`: **changes requested**. R102-1/P2: lexical `..` handling bypasses missing or non-directory components, and `open()` can create a regular file for a path ending in `/`. R102-2/P2: absent functions fail to compile/link although the card and compatibility matrix say unsupported calls return ENOSYS. R102-3/P3: the old libc370 inventory still asserts ENOSYS=38 without a correction marker. The pinned evidence otherwise supports the provisional ENOSYS=88 choice (still for the human), libufs assumptions, and the UFSD defect note's observed/source/hypothesis split. See the card for exact lines and remedies.

Independent rebuild matched the author's POSIXT and XMIT hashes. Fresh leased guest run `20261202T151139Z-637` on `ose-review-102-r1` passed T-PSX-001..007 without taint, with clean shutdown (RC 0, 105 s). Full host suite RC 0, 273 tests OK; repository and range diff checks RC 0. No upstream change, merge or push.
After the OSE-102 review, `ose-g102-a` and `ose-review-102-r1` were removed under separate leases and verified absent.

## OSE-102 r1 rework — 2026-12-02

All three r1 findings are addressed on `task/OSE-102-posix-file-layer-libufs`:
- **R102-1:** `a/..` now requires `a` to be an existing directory; a trailing `/` never creates a file. Also found and fixed: `rmdir("x/..")` could have removed the parent.
- **R102-2:** ENOSYS stubs for the 14 unsupported calls. `creat`, `fsync`, `isatty` and `umask` are implemented.
- **R102-3:** dated correction in the OSE-012 inventory.

Human decision: ENOSYS = 134 (z/OS value), replacing 88. Guest run `20261202T155530Z-326` on `ose-g102-b`: all 8 tests pass, clean shutdown. Host suite: 273 OK. Re-review next. Nothing merged or pushed.

## OSE-102 independent review r2 — 2026-12-02

Focused `47cac22..8366fa7` on `review/OSE-102-r2`: **VERIFIED**. R102-1..3 closed by checked `..` resolution and trailing-slash refusal, the declared ENOSYS stubs with limited additional calls, and a dated inventory correction. Human selected ENOSYS=134. Independent leased guest run `20261202T164423Z-268` on `ose-review-102-r2` passed T-PSX-001..008 without taint and shut down cleanly (RC 0, 99 s); POSIXT and XMIT hashes match the author. Host suite RC 0, 273 OK; repository and range diff checks RC 0. Exact hashes and limits are in the card. No merge or push.
The author and reviewer disposable volumes were removed under separate leases and verified absent.

## OSE-102 merged — 2026-12-02

`task/OSE-102-posix-file-layer-libufs` (with reviews r1 and r2) merged to `main` as `b363efc` and pushed on the human's instruction. Host suite on the merge: 273 OK. OSE-104 now needs only OSE-103. The UFSD create-under-file defect stays with the human for upstream (`docs/research/2026-12-02-ufsd-create-under-file.md`).

## OSE-103 implementation — 2026-12-02

External commands on `task/OSE-103-external-command-registry`:
- **The registry** is compiled into the shell, with `/bin/hello` only in OMVS.
- **Loading:** a registered member runs only after BLDL finds it in the library OMVS was CALLed from (TCBJLB). It is LINKed inside `try()`, never with JSCBAUTH set.
- **Guest run `20261202T135529Z-41574`** on disposable `ose-g103-a` under a lease: all 41 required checks passed (the OSE-101 scenario as regression, plus 12 OSE-103 checks), with a clean shutdown.
- **Finding:** a DCB alone does not confine LINK. Run 2 ran IEFBR14 that way, which is why the BLDL check was added. The job-pack-area residual is recorded.
- **RAKF:** it refused MVSCE02's attempts to replace OMVS and HELLO (S913) with no profile change.

For the human: the card's goal says "passes argv and environment". The shell has no environment to pass yet, and a LINKed C module reads its own from `SYSENV`. The proposal is to defer this to the card that adds shell variables. Review next. Nothing merged or pushed.

## OSE-103 independent review r1 — 2026-12-02

Focused `8c7c459..cbe49c9` on `review/OSE-103-r1`: **changes requested**. R103-1/P2: BLDL proves a member exists in the OSE library, but the separate LINK by name has no demonstrated guarantee that a same-named job-pack-area module cannot win. The card already discloses this untested residual while source comments still claim library-only execution. R103-2/P2: the card goal promises environment delivery, but the shell sends only an EXEC-style PARM. The human must decide any change to the goal and review the authorized-code context after rework. The card answers six security questions and records the pinned-source and binary checks.

Independent rebuild matched all author payload hashes. A byte scan of the built OMVS module found no test registry paths or hooks; OMVST contains them. Fresh leased guest run `20261202T151442Z-1749` on `ose-review-103-r1` passed 41/41 required checks, clean shutdown, 404 s. Full host suite RC 0, 263 tests OK; targeted host tests 22 OK; repository and range diff checks RC 0. Author `ose-g103-a` and reviewer volume were removed under separate leases and verified absent. No profile change, merge or push.

## OSE-103 r1 rework — 2026-12-02

- **R103-1:** the shell no longer LINKs. It refuses if a module of that name is already in the job pack area, checks with BLDL, LOADs with the OSE library's DCB, and checks that the new CDE is a job-pack-area CDE at the entry point LOAD returned. It then calls that copy inside `try()` and DELETEs it.
- **Guest:** a copy preloaded by a test hook made the shell refuse the command; after unloading, the command ran. The CDE was on the job step task's queue.
- **R103-2:** environment passing moved to OSE-104 acceptance 4 (human decision).
- **OSE-104:** the card now records an open design question for the human (external file commands need authorization; OSE-103 runs commands unauthorized).
- **Guest run `20261202T161313Z-626`** on `ose-g103-b`: 43/43 required checks, clean shutdown. Host suite: 265 OK.

Re-review, then human review. Nothing merged or pushed.

## OSE-103 independent review r2 — 2026-12-02

Focused `abcf0f1..4dde78e` and authorized-code review on `review/OSE-103-r2`: **changes requested**. R103-2 is closed by the human's argv-only scope decision. R103-1 remains open: the preflight JPA check and independent guest's preloaded HELLO refusal close the tested collision, but the post-LOAD CDE has no library provenance field and the pinned MVS macro does not establish target search precedence for the separate `LOAD EPLOC=,DCB=`. Establish that on MVS 3.8j or bind and prove the directory-entry load. Guest run `20261202T164814Z-1705` on leased `ose-review-103-r2` passed all 43 checks, RC 0, clean shutdown; rebuilt hashes match author. Host suite RC 0, 265 OK; repository and diff checks RC 0. No new SVC/profile/privileged service, merge or push. The card answers the six security questions and records exact evidence hashes. Human authorized-code gate remains pending technical closure.
The author and reviewer disposable volumes were removed under separate leases and verified absent.

## OSE-103 r2 rework — 2026-12-02

- **R103-1:** the shell now loads by the directory entry BLDL returned (`LOAD DE=,DCB=`), not by name. The encoding is the pinned MVS 3.8j LOAD macro's.
- **Guest proof:** the test hook `_swap HELLO OSEJSCB` gave HELLO's entry OSEJSCB's TTR and user data. `hello 63` then ran OSEJSCB's code (RC 0, no HELLO output); the next `hello 64` ran HELLO, and no copy stayed loaded.
- **Guest run `20261202T184026Z-974`** on `ose-g103-d`: 44/44 required checks, clean shutdown. Run 7 (`20261202T182348Z-81`) did not test anything: the harness missed `IEA101A` and timed out at IPL; cause not identified. Host suite: 266 OK, none skipped, 309 s.

Re-review, then human authorized-code review. Nothing merged or pushed.

## OSE-103 independent review r3 — 2026-12-02

Focused `90ee612..88f516f` on `review/OSE-103-r3`: **VERIFIED; R103-1 closed for the stated single-user lab boundary.** `ext_load_de` matches the pinned `LOAD.macro`; BLDL requests the full 76-byte entry and requires private-library Z=0. The swap implementation is guarded by `OMVS_TEST_HOOKS`, and the rebuilt production OMVS contains no swap command or message. Independent fresh leased guest run `20261202T192755Z-2063` passed all 44 checks, including `x_load_bound_to_entry`, and shut down cleanly in 447 s; rebuilt hashes match the author. Full host suite: 266 OK; focused host tests: 25 OK; repository/range checks and changed-file password-value scan passed. The ADMIN library-change and concurrent same-name-load limits remain explicit. No profile change, merge or push. Human authorized-code review remains pending; exact hashes are in the card.
The retained author volume and reviewer volume were removed under separate leases and verified absent.

## OSE-103 merged — 2026-12-02

`task/OSE-103-external-command-registry` (with reviews r1, r2 and r3, and the human's merge clearance) merged to `main` as `916fdcf`. The conflicts in this file and `tasks/usage.jsonl` were both sides' appended entries; both were kept, OSE-102's first. Host suite on the merge: 283 OK. The branch also carried the OSE-104 card's environment acceptance 4 and the design question about the file commands. The human's answer (built-ins; access by filesystem permissions on the objects) is on `task/OSE-104-basic-commands` (`1094970`) and reaches `main` with that card. OSE-104 is READY.

## OSE-104 implementation — 2026-12-02

Built-ins on `task/OSE-104-basic-commands`: `echo`, `pwd`, `cd`, `ls`, `cat`, `cp`, `mkdir`, `rm`, with `export` and `unset` for acceptance 4.
- **Files:** the file built-ins run inside the shell's SVC 244 window on the OSE-102 layer; no access check of their own (human decision). Without the grant: refused.
- **Environment:** a fresh block per external command, word 2 of the R1 list; `ose_envimport()` copies it into the command's environment. ENVT read it and could not change the shell's variables.
- **Guest run `20261202T205730Z-1773`** on `ose-g104-b`: 58/58 required checks, clean shutdown; `cp` of 70,000 bytes with every byte value: same sha256 both sides. Run 1 failed on harness errors only (fixed). Host suite: 297 OK, none skipped, 323 s.

For the human: confirm `export`/`unset` as the way the shell sets variables. Independent review next. Nothing merged or pushed.

## OSE-104 independent review r1 — 2026-12-02

Reviewed `2510846..d8160c3` on `review/OSE-104-r1`: **changes requested, R104-1/P2**. The built-in authorization window and environment ABI match the implementation claims, the production OMVS contains no test markers, and an independent fresh leased guest run (`20261202T215445Z-644`) passed all 58 required checks with a clean shutdown. Full host suite: 297 OK; repository/range checks passed. `fs_close()` nevertheless ignores failure to obtain authorization and an ABEND from `ose_fs_term()`, does not prove `ose_fs_active()==0`, and then permits normal return to READY. Make active-session termination fail closed and cover both failure paths. Author and reviewer volumes are stopped and retained for re-review. No merge or push; human review remains required after technical closure.

## OSE-104 r1 rework — 2026-12-02

R104-1 closed by the author, pending re-review. The shell returns to READY normally only if its UFSD session is proven closed: the close ran without ABEND under authorization the shell obtained, and the layer holds no session afterwards. Otherwise it reports why, clears authorization, cancels the attention exit, and ends with U3905, telling the user to LOGOFF.
- libufs 1.5.2 ignores UFSD's answer to the close, so the guest run checks UFSD's own session count (`F UFSD,SESSIONS`): back to 0 after a normal exit; one more session left after each failure case (refused authorization; ABEND in the close).
- Guest run `20261202T221330Z-467` on `ose-g104-c`: 61/61 required checks, clean shutdown. Host suite 299 OK.
- For the human: `export`/`unset` (still open); possibly an upstream request for a libufs close that reports UFSD's answer. Nothing merged or pushed.

## OSE-104 independent review r2 — 2026-12-03

Focused `9f3b629..ff98485` on `review/OSE-104-r2`: **VERIFIED; R104-1 closed for the single-user lab boundary.** The close now proves local inactivity or fails after clearing authorization and cancelling the attention exit; neither hostile path can return normally to READY. Independent fresh leased guest run `20261203T080837Z-787` on `ose-review-104-r2` passed 61/61 required checks and clean shutdown, with UFSD counts 0/0/1/2 and 0 after pruning the two intentional leaks. Rebuilt hashes match the author; focused host tests 41 OK, full host suite 299 OK, repository/range checks pass, and 0 of 256 run files contains either password value. All four stopped review/author volumes were retained. No merge or push; human authorization review remains required.

## OSE-018 reuse strategy proposed — 2026-12-02

The human asked whether a control stops OSE rebuilding what public software already provides (for example a shell like bash). None existed: spec §2 and ADR 0004/0010 cover named MVS components only, and spec §63's "evaluate V7/BSD/sbase utilities" was never tasked. The proposal is ADR 0012 (Proposed), on `task/OSE-018-reuse-strategy`:
- **Reuse check:** lightweight for small helpers; full for commands, dependencies, non-trivial algorithms, security/authorized code and maintained reproducibility/security tooling.
- **Candidate choice:** R0 existing OSE/platform code first; MVS and portable candidates compared by rights, target fit, trusted audit surface, evidence, patch/storage cost and maintenance rather than a fixed R1-before-R2 order.
- **Fit criteria** for the MVS 3.8j ABI, data model, runtime, security, reproducibility and maintenance.
- **Authorized code:** minimize the independently reviewable trusted surface; local code is not presumed safer merely because it is bespoke.
- **Licences:** obligations-based primary-source check, including bundled components, notices, source/relinking duties, patents and runtime terms; copyleft and unclear rights go to the human.
- **Controls:** template forms, substantive reviewer checklist, presence-only `check_repo` rule and a candidate register with evidence and reconsideration triggers.

The independent evaluation found eight changes; all are incorporated. The evidence now distinguishes the `2510846` baseline's two sha256 copies from the third added by OSE-104 `d8160c3`, and limits the authorization claim to the OSE/UFSD path. ADR 0012 remains Proposed and no control is in force until the human accepts it. The OSE-104 review is not affected. Nothing is merged or pushed.

## ADR 0012 accepted — 2026-12-03

The project owner accepted ADR 0012, "Reuse of public software before building", as revised after the OSE-018 evaluation (`task/OSE-018-reuse-strategy`).
- **In force from today:**
  - a reuse check on every new card that is in scope;
  - the reviewer checks its substance;
  - copyleft code and unclear licences go to the human.
- **Still to build:** the template section, the `check_repo` rule (with an exempt list of older cards) and the candidate register, on a follow-up card.
- **Not reopened:** OSE-101..104 predate acceptance. Their retrospective is due before M1 closes (OSE-105).
- The branch is not merged or pushed; merging is the human's.

## OSE-104 and OSE-018 merged — 2026-12-03

On the human's instruction ("all good, merge 104 and 018 and push"), after the r2 review and the human's own trial on a disposable guest:
- **OSE-104:** `task/OSE-104-basic-commands`, with reviews r1 and r2 and the clearance commit `715c90e`, merged to `main` as `6df521c`, with no conflicts. Clearance means the human reviewed the authorization-bearing code and confirmed `export`/`unset`.
- **OSE-018:** `task/OSE-018-reuse-strategy`, with ADR 0012 Accepted, merged as `5b396a5`. The conflicts in this file and `tasks/usage.jsonl` were both sides' appended entries; both were kept, OSE-104's first.

Host suite on the merge: 299 OK.

Next:
- **OSE-105 (M1 acceptance) is READY.**
- A follow-up card is still to be opened for ADR 0012 controls 7(a), 7(c) and 7(e).
- **Volumes:** `ose-g104-b`, `ose-g104-c`, `ose-review-104-r1`, `ose-review-104-r2` and `ose-try-104` are no longer needed for review and can be removed under a lease.

## OSE-105 implemented — 2026-12-03

- **M1 acceptance suite** (`tests/guest/m1/`; two phases around an IPL; single-user lab only).
  - Run 1 failed on a driver timing race (the deploy listing was read too early) and was fixed.
  - Run `20261203T144044Z-1071` passed both phases (17/17 and 9/9) with clean shutdowns. Host suite: 299 OK.
- **ADR 0012 retrospective** is on the card. Its sha256 follow-up (pin `mvslovers/crypto370`) is the human's decision.
- **Next:**
  - independent repeat on a fresh volume;
  - then the human's M1 decision, including whether UFSD G-6/G-15 must be covered first.

## OSE-105 independent review r1 — 2026-12-04

Reviewed `9af2eb8..26b0a81` on `review/OSE-105-r1`: **changes requested**. Independent fresh leased run `20261204T083933Z-1555` passed phase 1 17/17 and phase 2 9/9, with both shutdowns clean; build hashes match OSE-104 r2. Full host suite passed 299 tests; repository/range and redaction checks passed. R105-1/P2: the no-UFSD-ABEND oracle can hide an unrelated `IEA995I` whenever `0042` occurs within its six-line window; the exemption was never exercised by either real run and needs a safe rule plus host regressions. R105-2/P2: the mandatory reuse retrospective omitted pinned RAKF's problem-state-callable `RAKFHASH` R0 candidate; record and reject it for its 119-byte limit and unresolved redistribution. Recommendation for the human M1 gate: G-6/G-15 may be implemented on a follow-up card, but that card should remain prerequisite to M1 closure while both gaps are rated M1. The stopped review volume is retained; no merge or push.

## OSE-105 rework r1 — 2026-12-04

- **R105-1:** the IEA995I/U0042 exemption is removed (fails closed), and host regressions are added in `tests/host/test_m1_guest.py`.
- **R105-2:** RAKFHASH is recorded and rejected (119-byte limit; licence UNRESOLVED).
- **Run 3** failed on a UFSD start race in the driver, fixed by confirming the start was taken. **Run 4 `20261204T092010Z-40`** passed both phases.
- **Next:** a focused re-review, then the human's M1 decision, including G-6/G-15.

## OSE-105 focused review r2 — 2026-12-04

Reviewed `4e55122..64705ec` on `review/OSE-105-r2`: **changes requested**. R105-1 and R105-2 are closed; focused host tests passed 12/12, the full host suite passed 311 tests, and independent fresh leased run `20261204T100530Z-538` passed phase 1 17/17 and phase 2 9/9 with clean shutdowns and matching build hashes. R105-3/P2: `ufsd_start()` retries after an observation timeout without proving the first `S UFSD` was discarded, so a delayed first start can be followed by a second command; neither successful run exercised the resend path. Add an at-most-once start strategy and control-flow regression. The human's M1 decision, including G-6/G-15, remains pending. The stopped r2 volume is retained; no merge or push.

## OSE-105 rework r2 — 2026-12-04

- **R105-3:** `S UFSD` is now sent exactly once and never resent; no READY fails closed. Run 3's lost start was caused by two operator commands entered in the same second. `$S PRT1` is now confirmed by MVS's echo before `S UFSD` is sent. Control-flow host regressions show exactly one start in every case.
- **Run 5 `20261204T171447Z-930`** passed both phases (17/17, 9/9). Host suite: 320 tests OK.
- **Next:** a focused re-review, then the human's M1 decision, including G-6/G-15.

## OSE-105 focused review r3 — 2026-12-04

Reviewed `7a885c3..774542f` on `review/OSE-105-r3`: **VERIFIED; R105-3 closed.** `ufsd_start()` sends `S UFSD` exactly once and fails closed without a resend; the delayed-start and all failure-path host regressions assert one command. `$S PRT1` alone uses the bounded, echo-confirmed idempotent retry, and `main()` serializes it before the start. The old phase-2 logs confirm the cause: run 3 logged only `$S PRT1`, while run 4 logged only `S UFSD`. Focused host tests passed 21/21, the full host suite passed 320 tests, and repository/range checks passed. No guest repeat, merge or push. The human now decides M1, including G-6/G-15.

## OSE-105 merged; OSE-020 opened — 2026-12-04

- **OSE-105** merged to main as `96c4ff3` on the human's instruction (VERIFIED r3 `c4c5052`).
- **M1 stays open.** The human chose to follow up UFSD G-6 (unmount with open handles) and G-15 (block double allocation after an I/O failure) before closing it.
- **OSE-020** is READY. It proves or refutes both gaps on disposable guests, records the fault-injection method for G-15, and proposes a mitigation for each confirmed gap; the human decides. No UFSD change without the human.

## OSE-019 implemented — 2026-12-04

- ADR 0012 controls built: the `## Reuse check` template section (7(a)), the `check_repo` rule with the explicit exempt list of the 22 cards that existed at acceptance (7(c)), and `docs/research/reuse-candidates.md` (7(e)), seeded from the OSE-018 and OSE-105 retrospectives only.
- Host suite: 327 tests OK. Next: independent review.

## OSE-019 independent review r1 — 2026-12-04

Reviewed `4a75e65..1db088d` on `review/OSE-019-r1`: **VERIFIED**. The template and register satisfy ADR 0012 items 3 and 7(e). An independent creation-history audit confirms that the explicit 22-card exemption contains exactly the pre-acceptance cards and excludes OSE-019/OSE-020; no OSE-015 card exists. Full host suite: 327 tests OK (16 skipped); `check_repo.py` and range diff check returned 0. No findings, guest run, merge or push.

## OSE-020 implemented — 2026-12-04

- **G-6 confirmed** on the guest: after `F UFSD,UNMOUNT` of an earlier disk, a client's open handles and working directory addressed the next file system (reads, an overwrite and a create there, all RC 0). Only console mounts can be unmounted; the parmlib mounts' lowercase paths cannot be entered from the console.
- **G-15 path (a) confirmed**: an I/O error in truncate left 8 blocks shared between two files, persistent across a UFSD restart; `F UFSD,REBUILD` before reuse prevented it. Paths (b)/(c) not injected.
- Runs `20261204T200442Z-1612` and `20261204T201052Z-913` RC 0; host 328 OK. Findings, options and two upstream issue drafts (not sent): `docs/research/2026-12-04-ufsd-integrity.md`, OSE-020 card.
- **Next:** independent high review, then the human's M1 decision.

## OSE-020 independent review r1 — 2026-12-04

Reviewed `4a75e65..baa728c` on `review/OSE-020-r1`: **VERIFIED**. Independent fresh leased run `20261204T205718Z-1411` returned 0 with clean shutdown: G-6 was confirmed, and G-15 was cross-linked 8/16 before and after restart while REBUILD-before-reuse and controls stayed intact. The pinned UFSD citations and exact four-byte `addr[16]` fault mutations were independently checked. Focused host tests passed 8/8; full host suite passed 328 tests; repository/range checks and redaction passed. The lease was released and stopped review volume retained. No findings, merge, push or M1 mitigation decision.

## OSE-021 independent review r1 — 2026-12-05

Reviewed `38bed80..dc2e359` on `review/OSE-021-r1`: **changes requested**. R21-1/P2: the stale-session procedure omits OSE-006's observed batch case, where the program ended but its JES2 initiator ASID remained alive and PRUNE released zero sessions; the zero-session guard must remain fail-closed and the procedure must not imply that waiting for program termination resolves it. R21-2/P3: the orphaned inode retaining reallocated block pointers must be labelled as an inference, as it is in OSE-020. Other G-6/G-15 and pinned-manual claims check out; no invented repair was found. Host suite 335 OK (16 skipped), repository and range checks passed. No guest, merge or push.

## OSE-021 focused review r2 — 2026-12-05

Reviewed `acb6028..9b79857` on `review/OSE-021-r2`: **changes requested**. R21-2 is closed and R21-1 now fails closed on a nonzero session count. R21-3/P2: the new `P UFSD`/`S UFSD` fallback must stop every UFSD client, not only OSE programs, accurately describe `UFSD098W` as in-flight work, and refuse restart after `UFSD130W` superblock writeback failure. R21-4/P3: the JES2-initiator explanation for PRUNE releasing zero must remain labelled as an inference; the zero-release result itself was observed. Host suite 335 OK (16 skipped), repository and range checks passed. No guest, merge or push.

## OSE-021 focused review r3 — 2026-12-05

Reviewed `cc43a50..a51ce1c` on `review/OSE-021-r3`: **VERIFIED; R21-3 and R21-4 closed.** The fallback now stops every UFSD client, treats `UFSD098W` as incomplete in-flight work, permits restart only after a clean `UFSD099I` stop, and fails closed on `UFSD130W`; the preservation shutdown carries the same safeguards. The PRUNE-zero observation and inferred JES2-initiator explanation are clearly separated. Pinned-manual and OSE-006/OSE-020 evidence checks passed. Host suite 335 OK (16 skipped), repository and range checks passed. No guest, merge or push.

## OSE-019 and OSE-020 merged; M1 decision on G-6/G-15 — 2026-12-04

- **Merged** on the human's instruction: OSE-019 (`cd463d4`) and OSE-020 (`ebd80c5`). The `docs/status.md`/`usage.jsonl`/research-index conflicts were appends on both sides and kept both. Host suite on `ebd80c5`: 335 tests OK; `check_repo` OK.
- **Human decision (option (a))** for the single-user lab M1: G-6 and G-15 are handled by operator rules, written as a runbook on **OSE-021**, and by upstream reports, which the human sends from the OSE-020 drafts. Both remain open defects; a fix is required before any multi-user milestone.
- **M1** closes when OSE-021 merges and the human declares it.

## OSE-021 merged; M1 closed — 2026-12-05

- **Merged** on the human's instruction: OSE-021 (`d44c141`), the UFSD operator runbook for G-6 and G-15 (`docs/runbooks/ufsd-operator-rules.md`), VERIFIED in focused review r3 (`9cf36b6`) after findings R21-1 to R21-4 were fixed.
- **M1 (single-user lab only) is closed**, declared by the human on 2026-12-05. G-6 and G-15 remain open UFSD defects covered by operator rules; a fix (upstream or an approved local patch) is required before any multi-user milestone. The OSE-020 upstream drafts are the human's to send.
- **Volumes removed** on the human's instruction, each under a lease: `ose-g020-a`, `ose-review-020-r1`. The baseline volume `ose-sysgen-1` is unchanged; no leases are held.

## M2 cards opened — 2026-12-05

On the human's request after M1 closed, M2 (spec §5) was split into five cards: OSE-201 (READY: EXP-001, 003, 005, 006; no authorized code or system change), OSE-202 (EXP-002 and EXP-004; needs approvals A1 and A3), OSE-203 (spawn/wait/exit on PM-C; design first, code after review and human approval), OSE-204 (bounded pipe with EOF, backpressure and ABEND cleanup) and OSE-205 (architecture ADR, measured storage budget, M2 gate). EXP-008 has no card until the human decides it is wanted. An M2 gate table was added, and "Next actions" was replaced; its previous items (OSE-009, OSE-014, M0a/M0b) were all done.
- Later the same day the human approved OSE-202 A1 and A3 and EXP-008 (including its authorized Phase B helper) in advance, with no second approval needed; OSE-202 is READY and EXP-008 got card OSE-206 (READY). Independent review before any authorized helper runs still applies.

## OSE-201 independent review r1 — 2026-12-05

Reviewed `f1e9035..e623247` on `review/OSE-201-r1` at the high tier: **changes requested**. R201-1/P2: the analysis and driver fail open on incomplete EXP-005/EXP-003 records and nonzero experiment RCs, so a run can succeed without establishing its reported outcomes. R201-2/P2: EXP-006 misses the saved table's disabled `ASN-and-LX-Reuse Facility` entry and would also miss an active one; parse status and terminology, and correct the overstatement that no such facility is named. R201-3/P3: pinned `ASXBUSER` is CL7, not eight bytes. The saved run itself has RC 0000 jobs, complete records, clean shutdown and matching hashes; redaction replay is 0/0 for the two used passwords. Host suite 345 OK (16 skipped), repository and range checks passed. No guest repeat, mutation, lease, merge or push.
- Rework r1 (coordinator): R201-1 the M2 analysis fails closed (incomplete records and nonzero RCs are never an outcome or a passing run); R201-2 the facility table is parsed by status and cross-memory names, the inactive ASN-and-LX-Reuse row is documented; R201-3 `ASXBUSER` CL7. Replayed on the run of record: outcomes unchanged. Host suite 351 OK (16 skipped). Awaiting focused re-review.

## OSE-201 focused review r2 — 2026-12-05

Reviewed `496473b..8ea0ca8` on `review/OSE-201-r2` at the high tier: **changes requested**. R201-2 and R201-3 are closed. R201-4/P2 keeps R201-1 open: present-but-corrupt EXP-003/005 fields, missing EXP-001 measurement families and a one-row truncated facility table still pass the new completeness/acceptance oracle and can become settled outcomes. The saved complete evidence itself replays unchanged. The unchanged OSE-201 subpool-0 GETMAIN/FREEMAIN probe is accepted for its stated scope against pinned libc370 and the reviewed OSEJSCB implementation; OSE-202's generalized any-subpool extension and EXP-004 consumer are outside this range, and the CSA helper remains unreviewed. Focused 16/16 and full host 351/351 pass (16 full-suite skips); repository/range checks pass. No guest/EXP-004 run, mutation, lease, merge or push.
- Rework r2 (coordinator): R201-4 every outcome-bearing field validated (form, range, single records), EXP-001's whole series for both stack sizes required, the facility table accepted only when framed by its closing legend (truncation is incomplete); rows deleted inside an intact frame remain undetectable without a pinned facility list. Replayed on the run of record: outcomes unchanged, all four accepted. Focused 22 OK; host 341 passed, 16 skipped. Awaiting focused re-review.

## OSE-201 focused review r3 — 2026-12-05

Reviewed `cfdfcf7..6075b33` on `review/OSE-201-r3` at the high tier: **changes requested**. The cited R201-4 corrupt/missing/truncated cases are closed and the complete saved evidence replays unchanged. R201-5/P2 remains in H-3b: the oracle does not require B to perform the read/write, A1 to perform readback, equal read/write addresses, zero A markers after overwrite, or END `cc` consistency with `sys`/`user`; independent altered evidence still returns complete, accepted and confirmed. The previously accepted OSE-201 subpool-0 probe remains accepted; OSE-202's extension/consumer and the CSA helper remain outside scope. Focused 22/22 and full host 357/357 pass (16 full-suite skips); repository/range checks pass. No guest/EXP-004 run, mutation, lease, merge or push.
- Rework r3 (coordinator): R201-5 EXP-003 H-3b bound to its actors (BLOCK/READBACK A1, CROSSREAD/CROSSWRITE B), one block address, a decisive readback; END `cc` must agree with `sys`/`user`. Replay unchanged, all four accepted. Focused 23 OK; host 358 OK (16 skipped). Awaiting focused re-review.

## OSE-201 focused review r4 — 2026-12-05

Reviewed `911355e..1c09db0` on `review/OSE-201-r4` at the high tier: **VERIFIED; R201-5 closed.** The analyzer now binds H-3b to the exact A1/B actors, one reported block, a decisive marker transition, and internally consistent END completion fields. All six independent altered-evidence cases fail closed; the saved run replays unchanged with all four experiments accepted. The previously accepted OSE-201 subpool-0 probe remains accepted; OSE-202's generalized extension/consumer and the authorized CSA helper remain outside scope. Focused 23/23 and full host 358/358 pass (16 full-suite skips); repository/range checks pass. No guest/EXP-004 run, mutation, lease, merge or push.

## OSE-202 staged independent review r1 — 2026-12-05

Reviewed `62ae32d..c802ee3` on `review/OSE-202-r1` at the high tier: **changes requested on all three independent gates; none is open.** G1 R202-1/P2: EXP-004 can pass without establishing resource acquisition or complete, consistent evidence. G2 R202-2/P1: OSEX4H's public marker cannot prove that the CSA address still belongs to the canceled HOLD instance, so FREE can corrupt/release reallocated storage; R202-3/P2: `STEP5_REVIEW` accepts an invented review name paired with any existing commit. OSEX4H is not approved to run. G3 R202-4/P2: EXP-002 accepts zero instances, large negative storage deltas and unreturned ASIDs as valid; R202-5/P3 narrows the latency and three-cycle SQA inference.

The saved EXP-002 hashes and observations check out independently: 25 OSEXP2 starts/stops, the 26th refused, 8/60/60 KiB SQA deficits, CSA/ASIDs returned, real procedure deletion, clean shutdown, and zero occurrences of both password values. Its design outcome remains invalid, as reported. Focused 13 and JCL 2 tests pass; full host 373 OK (16 skipped); repository/range checks pass. No guest, OSEX4H, system-library change, lease, merge or push.

## OSE-202 focused review r2 — 2026-12-05

Reviewed `d58f127..3339aaf` on `review/OSE-202-r2` at the high tier: **G2 VERIFIED and open at `3339aaf`; G1 and G3 changes requested and closed.** R202-2/3 are closed: OSEX4H's address-driven FREE path is gone, the fixed HOLD procedure exposes no variable input, the disposable volume is removed under its lease, and the strengthened gate binds the real review record and unchanged G2 files. R202-6/P2: EXP-004 still passes a failed DETACH and inconsistent grandchild/held TCB evidence. R202-7/P2: EXP-002 still ignores events in unprobed cycles and accepts unbound step counts, final live counts, failure lines and stop commands. The saved EXP-002 run replays unchanged and the wording fix is correct. Focused analyzer 16, gate 4 and JCL 2 tests pass; full host suite 380 OK (16 skipped); repository/range checks pass. No guest, OSEX4H, mutation, lease, merge or push.
- Rework r1 (coordinator): R202-1 EXP-004 analysis fails closed (every record, acquisition, relations, completion codes, job RCs; the child reports ok=); R202-2 OSEX4H's FREE path and OSEXP4F removed, step 5 measures CSA after the cancel and 60 s later, the volume is removed after step 5; R202-3 `step5_gate.py` checks the review branch, ancestry, the review's approval line and unchanged G2 files (structure, not identity); R202-4 EXP-002 analysis fails closed (probes re-derived from SNAPs, series, one-to-one instance bindings, absolute differences, ASIDs); R202-5 wording. Saved run replays complete and invalid as before. Host suite 380 OK. Awaiting re-review of G1, G2, G3.
- Rework r2 (coordinator, 2026-12-06): R202-6 EXP-004 binds the grandchild (GRAND otc=, HELD gtcb= from cthread_get_tcb) and requires DETACH rc=0 and equal held TCB counts; R202-7 EXP-002 re-derives starts, the failure and every stop from the saved console and checks the cycle set, step and final counts and diagnostic start counts. Saved run replays unchanged (complete, invalid). No G2 file changed. Host suite 380 OK. Awaiting re-review of G1 and G3.

## OSE-202 focused review r3 — 2026-12-06

Reviewed `17c2e09..8c6f80d` on `review/OSE-202-r3` at the high tier: **G1 VERIFIED/open at `8c6f80d`; G3 changes requested and closed; G2 unchanged and still open at `3339aaf`.** R202-6 is closed: pinned-source grandchild/parent/handle bindings, equal held TCB counts and DETACH RC 0 are enforced; all r2 altered cases fail closed. Independent EXP4 rebuild is warning-free and all four hashes match the author. R202-8/P2: EXP-002 still returns valid with successful START echoes or all `$HASP373` records removed, and with a duplicated stop echo; the event's OSEXP2 identity is trusted and command echoes are not uniquely consumed. The saved run itself replays unchanged, complete and invalid. G2's five files have zero diff and its gate still opens. Focused analyzer 16, gate 4 and JCL 2 tests pass; full host suite 380 OK (16 skipped); repository/range checks pass. No guest, OSEX4H, mutation, lease, merge or push.
- Rework r3 (coordinator, 2026-12-06): R202-8 EXP-002 binds every sent command to one console echo in send order (no reuse, no unbound duplicates) and each successful START to its echo, its STC's single `$HASP373 OSEXP2 STARTED` and its UP, in order. Saved run replays unchanged (complete, invalid). G1 and G2 files unchanged. Host suite 380 OK. Awaiting re-review of G3.

## OSE-202 focused review r4 — 2026-12-06

Reviewed `9bd7db4..b6ab374` on `review/OSE-202-r4` at the high tier: **G3 changes requested and closed; G1/G2 unchanged and still open.** R202-8's named cases now fail closed, but R202-9/P2 remains: EXP-002 still returns valid for overlapping START spans, an echoed tried stop form omitted from events, and an unrecorded rejected START echo. `bind_echoes()` searches only event-listed texts and accepts missing `tried`, so the handoff's claimed rejection consequence does not hold. Preserve an exhaustive command ledger and consume non-overlapping complete actor spans. The saved run replays unchanged, complete and invalid. G1/G2 diffs are zero and the G2 gate remains open. Focused analyzer 16, gate 4 and JCL 2 tests pass; full host suite 380 OK (16 skipped); repository/range checks pass. No guest, OSEX4H, mutation, lease, merge or push.
- Rework r4 (coordinator, 2026-12-06): R202-9 EXP-002 binds the recorded commands one-to-one to a command ledger taken from the console (every echoed experiment command), requires `tried`, gives each command the non-overlapping span to the next echo and requires its evidence inside it; the driver keeps a rejected START and records every send. Saved run replays unchanged (complete, invalid). G1 and G2 files unchanged. Host suite 381 OK. Awaiting re-review of G3.

## OSE-202 focused review r5 — 2026-12-06

Reviewed `5b67e74..0854414` on `review/OSE-202-r5` at the high tier: **G3 VERIFIED/open at `0854414`; R202-9 is closed. All three gates are now open: G1 at `8c6f80d`, G2 at `3339aaf` through `review/OSE-202-r2`, and G3 at `0854414`.** The console-derived ledger contains exactly 151 experiment commands—76 STARTs and 75 stops—and matches the complete recorded series one-to-one in sending order. Independent adversarial replay makes extra or omitted commands, missing `tried`, overlapping START spans and completion evidence outside its command window incomplete. The saved run therefore needs no repeat merely to add the newer redundant driver ledger; it remains complete with the designed invalid outcome (8192 bytes of SQA unreturned after cycle 1). The repeated-failure escalation was handled by an independent complete-ledger audit without weakening the fail-closed rule. Focused analyzers 17, gate 4 and JCL 2 tests pass; full host suite 381 OK (16 skipped); repository/range checks pass. No guest, OSEX4H, mutation, lease, merge or push.
- EXP-004 ends 1-4 run `20261206T180534Z-990` (coordinator, 2026-12-06): complete; outcome fail on S A03 (end 1), S 13E (end 4) and a subpool 1 measure confounded by about 256 KiB of abnormal-end C runtime residue in subpool 0. Step 5 run `20261206T193429Z-642` (by the human): RC 0, finding: CSA not freed by the cancel (4096 bytes below the baseline after the cancel and 60 s later); volume discarded.
- Rework r5 (coordinator, 2026-12-06, human decision): A03 and 13E recorded as findings and calibrated as the expected codes (pinned libc370 `tstsubp.c`/`tstctwd.c`; maclib370 `DETACH.macro` without `STAE=YES`); end 5 JOIN expects 000; every end paired with a no-subpool-1 control in its own job, subpool 1 judged from the paired difference. G1 files changed: G1 closed pending re-review; G2 files unchanged. Host 383 OK; build RC 0.

## OSE-202 focused review r6 — 2026-12-06

Reviewed `c8733d0..436ed65` on `review/OSE-202-r6` at the high tier: **G1 VERIFIED/open at `436ed65`; the ten-case EXP-004 run may proceed.** The JOIN sequence is safe against pinned libc370: it waits for the ATTACH termination ECB before a checked detach, then deletes the now-detached handle; the oracle independently requires RC 0, exactly one fewer TCB, completion 000, other-resource release and data-set readback. The 48–80 KiB visibility and ±16 KiB released thresholds are conservative for the 4 KiB probe: two saved EXP-004 runs have identical totals and OSE-201 observed 8 KiB total variation; out-of-band results are inconclusive. Boundary replay passes. Independent build hashes match with no warnings; analyzer 10, JCL 2 and full host 383 tests pass (16 skipped); repository/range checks pass. G2 files are unchanged and its gate remains open; G3 is unchanged. No guest, OSEX4H, mutation, lease, merge or push.
- EXP-004 ten-case run `20261206T224507Z-1999` (coordinator, 2026-12-06, after G1 r6 at `436ed65`): RC 0, all ten cases complete, **pass**. Codes A03 / user 1 / 0C4 / 13E / 000; ENQ, DCB, grandchild released in all; subpool 1 released (seen 64 KiB, left 0 KiB against each control); subpool 0 residue 24 KiB after A03, 280 KiB after ABEND/S0C4/DETACH, 0 after JOIN; subpool 0 block kept by the driver (expected finding). Next: findings note and handoff.

## OSE-202 evidence review r7 — 2026-12-07

Reviewed `bd02e22..ef41785` on `review/OSE-202-r7` at the high tier: **VERIFIED; run `20261206T224507Z-1999` is accepted as EXP-004's ten-case run of record.** All six hashes match; RC 0, all ten cases and job steps are complete, shutdown clean, and independent replay returns pass. Raw paired totals establish the 64 KiB block while held and zero difference after every end; calibrated codes, resource release, JOIN, residue and readback claims match. Password values occur zero times. The stopped retained volume has no lease. Analyzer 10, JCL 2 and repository/range/identity checks pass; no full-suite repeat because this range is records only and r6 tested the identical implementation. No guest rerun, mutation, deletion, merge or push.
- Final handoff (coordinator, 2026-12-07): findings note `docs/research/2026-12-07-m2-experiments-start-and-recovery.md`, README row, design "Run:" lines, reuse check and authorized audit surface; status REVIEW. Redaction counted: 0 occurrences of either guest password in all four runs. Disposable volumes `ose-g202-a`/`-b`/`-c` left for the human to remove.
- Disposable volumes `ose-g202-a`/`-b`/`-c` removed (coordinator, 2026-12-07, at the human's request; RC 0, none left).

## OSE-202 final review r8 — 2026-12-07

Reviewed `9aa291e..fa84857` on `review/OSE-202-r8` at the high tier: **changes requested; prior G1–G3 approvals and accepted run records remain intact.** R202-10/P2: the findings note, README and card overstate observed resource state as a C-runtime/MVS cleanup mechanism, generalize one CSA cancel result, claim persistence until IPL, and misstate the inspection point. R202-11/P3: the note assigns libc370's `fcde4e88` pin to cc370 as well; cc370 is `802dde1c…`. Four run sets' hashes and outcomes recheck; password counts are zero; removed volumes are absent and the baseline remains. Focused 19/4/2 tests and repository/range checks pass. No guest, mutation, lease, merge or push.
- Rework r8 (coordinator, 2026-12-07): R202-10 note, README row, EXP-004 Run: line and card acceptance statement restated as measured facts at the inspection point, mechanisms labelled inference, CSA limited to the one allocation/cancel/60 s; R202-11 cc370 `802dde1c` and libc370 `fcde4e88` listed separately. Documents only; review request r9.

## OSE-202 focused review r9 — 2026-12-07

Reviewed `ad9c086..976300a` on `review/OSE-202-r9` at the high tier: **VERIFIED; R202-10 and R202-11 are closed.** Measurements, inspection points and inferences are now distinct; the CSA conclusion is limited to one allocation/cancel/run and 60 seconds, with longer retention and cleanup mechanisms unmeasured. README, design Run line and acceptance wording agree. cc370/libc370/maclib370 pins match the lock. Focused 19/4/2 tests and repository/range checks pass; no code, evidence, guest, mutation, lease, merge or push.
- OSE-202 status VERIFIED (coordinator, 2026-12-07, after review r9 at `b7a0c53`); awaiting the human's merge.
- Board (coordinator, 2026-12-07): OSE-201 merged to main as `30abf48` and OSE-202 as `d268027`, on the human's instruction; main pushed.

## OSE-206 Phase A — 2026-12-07

Coordinator, documents and source only (no guest, no code). EXP-008 P8-1 not met in the sources examined (maclib370 `e85286a7`, Hercules `ee86c4de`, IBM GC28-0628-3, GC28-0683-3, GC28-0984-1, GC28-0692-4): no supported interface gives a V=V task a key 9-15 before first dispatch. Phase B not run; PM-A stays single-user; U-8 recorded as "no supported mechanism found in the sources examined". Note `docs/research/2026-12-07-exp008-task-key-isolation.md`; review r1 requested.

## OSE-206 Phase A review r1 — 2026-12-07

Reviewed `efe46c9..19cadf2` on `review/OSE-206-r1` at the high tier: **changes requested; Phase A's no-go result is supported and Phase B remains closed.** R206-1/P3: the claimed complete key-interface inventory omits `ESTAE BRANCH=YES,KEY=`, another documented PSW-key switch that does not alter `TCBPKF`. R206-2/P3: ATTACH and MODESET printed/PDF page pairs are inaccurate, though their substance is correct. Pins, manual hashes and remaining claims check out; no unauthorized key-change route found. Full host 383 OK/16 skipped outside the sandbox after an invalid restricted run; repository/range checks pass. No guest, lease, authorized code, mutation, merge or push.
- Rework r1 (coordinator, 2026-12-07): R206-1 `ESTAE BRANCH=YES,KEY=` added to the P8-1 inventory and the code-region audit list (PSW key, not a task key; result unchanged); R206-2 ATTACH and MODESET page locators corrected. Review request r2.

## OSE-206 Phase A review r2 — 2026-12-07

Reviewed `c626be3..84f52ef` on `review/OSE-206-r2` at the high tier: **VERIFIED; R206-1 and R206-2 are closed.** The ESTAE branch-entry PSW-key path is accurately inventoried and included in the alternative design's audit surface without changing the P8-1 result. Rendered ATTACH, ESTAE and MODESET pages match all corrected printed/PDF locators. Phase A is accepted and Phase B remains closed. Repository/range checks pass; r1's identical-code host result (383 OK/16 skipped) retained. No guest, lease, authorized code, mutation, merge or push.
- OSE-206 status VERIFIED (coordinator, 2026-12-07, after review r2 at `cdf73b9`); awaiting the human's merge.
- Board (coordinator, 2026-12-07): OSE-206 merged to main as `ab462ad` on the human's instruction; main pushed. OSE-203 next.

## OSE-203 phase 1 — 2026-12-07

Coordinator, documents only. Design note `docs/research/2026-12-07-process-prototype-design.md` and ADR 0013 (Proposed).
- **Processes:** subtasks that run the OSE-103-verified copy through libc370's in-storage `CTHREAD` driver; ATTACH `DE=` rejected, because the copy is chosen under the child, after the ATTACH returns.
- **Authorization rule for the human:** no SVC 244 window while any child is unreaped, because APF is per job step.
- **Orphans:** ended (S13E) and reaped before the shell leaves.
- **Abnormal-end residue:** counted, and spawn is refused when free storage is low.

Review r1 requested.

## OSE-203 phase 1 review r1 — 2026-12-07

Reviewed `72907bd..7868dac` on `review/OSE-203-r1` at the high tier: **changes requested; phase 2 remains closed.** R203-1: the CTHREAD binding claim assumes an unchecked IDENTIFY succeeded and EXP-001 does not prove the selected CDE/address or absence of a library search. R203-2: direct `try(__call)` discards every normal return code and needs a separate per-slot RC/ABEND result. R203-3: libc370 silently stops after 49 supplied argv words. R203-4: the existing do-nothing STAX exit cannot wake a child wait. R203-5: concurrent PARM/plist/environment ownership is unspecified despite M1's shared buffers. The authorization-window analysis and ATTACH-DE rejection otherwise check out. Host 383 OK/16 skipped outside the sandbox after an invalid restricted run; repository/range/password checks pass. No guest, lease, authorized execution, mutation, merge or push.
- Rework r1 (coordinator, 2026-12-07): R203-1 pre-ATTACH CTHREAD binding check (IDENTIFY RC 4 plus a unique minor CDE at `V(CTHREAD)`; collision test gates spawn); R203-2 per-slot request object, ECB wins on abnormal task end; R203-3 at most 49 argv words; R203-4 `wait` blocks, attention absorbed; R203-5 per-slot PARM, plist and environment until reaped. Documents only; review request r2.

## OSE-203 phase 1 review r2 — 2026-12-07

Focused review `31914c4..c098d8d` on `review/OSE-203-r2` at the high tier: **changes requested; phase 2 remains closed and the second failed phase review is escalated to the human.** R203-2/3/4 are closed. R203-6: IDENTIFY printed p. 151 is PDF 169, not 168. R203-7: summary/ADR/handoff refuse IDENTIFY RC 0 while the detailed algorithm accepts it. R203-8: a foreign CTHREAD receives the CTHDTASK pointer containing the function and arguments, so H-C4 is not a fallback binding guarantee; the collision check must be the sole gate. R203-9: the API's explicit `envp`/`cwd` are not serialized by the proposed `sh_env_block` snapshot or given precedence/error rules. Repo/range/password checks pass; r1's identical-code host 383 OK/16 skipped retained. No guest, lease, authorized execution, mutation, merge or push.
- Escalation (2026-12-08): the human chose rework r2 with the coordinator's proposed rules. Rework r2 (coordinator): R203-6 IDENTIFY p. 151 cited as [169]; R203-7 only IDENTIFY RC 4 passes, any other code or CDE mismatch refuses with `EACCES` and latches spawn closed; R203-8 the thread-function "second line" removed, H-C4 diagnostic only, the pre-ATTACH check is the sole fail-closed gate; R203-9 `ose_spawn` serializes the caller's `envp`/`cwd` (`ose_envblk_build`; names as `sh_env_valid`, values <= 200, duplicates `EINVAL`, > 64 variables or > 8192 bytes `E2BIG`, absolute `cwd` replaces `PWD`), validated before any side effect. Documents only; review request r3.

## OSE-203 phase 1 review r3 — 2026-12-09

Focused review `a2d1055..f8c7ceb` on `review/OSE-203-r3` at the high tier: **changes requested; phase 2 remains closed.** R203-6 through R203-9 are corrected and R203-5 is closed. R203-10/P2: IDENTIFY RC 0 adds the shell's minor CDE, contradicting the design's general no-side-effect refusal claim; specify and test that mutation while retaining the latch. R203-11/P2: child PPA/GRT identifies the target runtime, not the selected CTHREAD driver, so it is not a valid positive H-C3 oracle; observe entry into the expected driver directly or record the normal-path saved-R15 diagnostic. Repository, range and password-value checks pass; r1's identical-code host result (383 OK/16 skipped) retained. No guest, lease, authorized execution, mutation, merge or push.
- Rework r3 (coordinator, 2026-12-09): R203-10 the binding refusal's side effects stated exactly (never LOAD, allocation or ATTACH; IDENTIFY RC 0 leaves the shell's own minor `CTHREAD` CDE until OMVS ends, unused because of the latch), with stubbed host tests asserting each transition; R203-11 positive H-C3 oracle is the child's PRB `RBCDE1` (H-C5), calibrated by a one-time gate bypass in the collision setup, PPA/GRT dropped as oracle, H-C4 kept separate. Documents only; review request r4.

## OSE-203 phase 1 review r4 — 2026-12-09

Focused review `ce3613a..e414c99` on `review/OSE-203-r4` at the high tier: **VERIFIED; R203-10 and R203-11 are closed, and phase 1 has independent high review. Phase 2 remains closed pending the human's explicit approval.** The RC 0 mutation and latch tests are exact. The positive oracle now reads the supervisor-built PRB's `RBCDE1`, supported by pinned TCB/RB layouts and libc370's own startup use, while H-C5 correctly leaves the ATTACH/minor-entry result to a discriminating normal/foreign calibration and fails closed if it is ambiguous. Repository, range and password-value checks pass; r1's identical-code host result (383 OK/16 skipped) retained. No guest, lease, authorized execution, mutation, merge or push.

## OSE-203 phase 2 approval — 2026-12-09

Review r4 VERIFIED phase 1 (`ce3613a..e414c99`, `c379235`). The human approved phase 2, ADR 0013 (now Accepted) and the authorization rule in writing ("Approve phase 2, merge and push"), recorded on the card. Phase 1 documents merged to main and pushed by the human's instruction. Phase 2 (code, host tests, then guest tests under a lease) starts on `task/OSE-203-m2-spawn-wait-exit`.

## OSE-203 phase 2 — 2026-12-09

Phase 2 code, host and guest tests on `task/OSE-203-m2-spawn-wait-exit`.
- **Guest:** run `20261209T231227Z-141`, `ok=True`, 29 required checks (corrected, R203-16). The H-C3 collision gate holds, so spawn is open; the H-C5 oracle and its calibration hold.
- **M1 suite:** run `20261209T232421Z-854`, `ok=True`.
- **Host suite:** 387 OK.
- **One deviation for the human:** a child ABEND outside `try()` ends the shell at its next input, and the TSO session then does not answer until LOGOFF. Accept it as a known limit, or redesign the ATTACH with an ESTAI. See the card handoff.
- **Attention during `wait`:** now absorbed at the first prompt after the wait.
- **Not yet tested:** H-I1, SA03, H-R1.
- **2026-12-10, the human's decision:** option (a). The limit is recorded in an ADR 0013 amendment, and the H-I1, SA03, H-R1 and H-A1 tests are deferred. The card moves to REVIEW, and independent high review of phase 2 is next.

## OSE-203 phase 2 review r5 — 2026-12-10

Independent high review of `806a20f..cf5704a` on `review/OSE-203-r5`: **changes requested; phase 2 is not verified.** R203-12/P1: the sole CTHREAD gate accepts a major by name alone, omitting the reviewed actual-shell-major and `CDJPA` checks, and silently truncates a 4096-entry walk. R203-13/P1: `ose_end_all` ignores DETACH RC, clears the handle, synthesizes S13E and frees the slot, so a failed force-end can be reported reaped before `fs_close` opens authorization. R203-14/P1: second-exit and recovery forced reaps omit the approved post-reap JSCBAUTH fatal check. R203-15/P2: the required attention oracle does not require its recorded “ignored” observation. R203-16/P2: the run has 29 required checks plus one deviation, not 58. Saved process and M1 runs otherwise support their observed successful-path claims. Host 387 OK/16 skipped; repository, range and password-value checks pass. No guest rerun, lease, authorized execution, mutation, merge or push.

## OSE-203 rework r5 — 2026-12-10

R203-12..16 addressed on `task/OSE-203-m2-spawn-wait-exit`.
- **R203-12:** the gate compares the CTHREAD minor's major with the shell's actual major CDE (`CDJPA`, its extent holding V(CTHREAD)), and refuses when a walk is incomplete.
- **R203-13:** a DETACH that does not return 0 keeps the child and ends the shell fatally without `fs_close`.
- **R203-14:** every forced reap checks JSCBAUTH and ends fatally if it is set.
- **R203-15:** the attention oracle requires the "ignored" line.
- **R203-16:** counts corrected and recorded in `result.json`.

Evidence:
- Guest run `20261210T085502Z-798`: `ok=True`, 34 of 34 required checks.
- M1 run `20261210T090833Z-1168`: `ok=True`.
- Host suite: 390 OK.

Review r6 requested.

## OSE-203 phase 2 review r6 — 2026-12-10

Focused high review of `6da7a3c..15d5126` on `review/OSE-203-r6`: **changes requested; phase 2 remains unverified and the second failed phase-2 review is escalated to the human.** R203-12 and R203-14..16 are closed; R203-13's production path is now fail-closed. R203-17/P2: the new failure hook and evidence call DETACH RC 4 “nothing done,” but pinned GC28-0683-3 p. 113/PDF 125 defines RC 4 as successful completion after an incomplete task was detached with `STAE=YES`; this code uses `STAE=NO`. Thus the guest run exercises a synthetic branch, not the documented SVC failure/recovery path it claims. Use an explicitly synthetic pre-SVC failure with narrow wording, or test an ABEND at the SVC seam after `forced` is set. Focused process 7 OK; full host 390 OK/16 skipped; repository, range and password-value checks pass. Saved guest/M1 evidence otherwise supports the corrected findings. No guest rerun, lease, authorized execution, mutation, merge or push.

## OSE-203 rework r6 — 2026-12-10

After review r6 escalated, the human chose to continue with rework, using an ABEND test at the DETACH seam (R203-17).
- Hook 5 now ABENDs U3907 where the forced end would DETACH, after the child is marked forced. RC 4 is no longer invented.
- The guest shows main's try() recovering, the child still recorded, and a fatal end before `fs_close`.

Evidence:
- Guest run `20261210T105213Z-488`: `ok=True`, 34 of 34 required checks.
- Host suite: 391 OK.

Review r7 requested.

## OSE-203 phase 2 review r7 — 2026-12-10

Focused high review of `b378b94..57e78c7` on `review/OSE-203-r7`: **VERIFIED; R203-17 is closed and phase 2 has independent high review.** Hook 5 now ABENDs U3907 after the slot is marked forced and before DETACH, with no invented return code. Saved run `20261210T105213Z-488` shows outer recovery, the still-recorded child, refusal to reissue DETACH, fatal end before `fs_close`, clear JSCBAUTH and 34/34 required checks with clean shutdown. Focused process 8 OK; full host 391 OK/16 skipped; repository, range and password-value checks pass. No guest rerun, lease, authorized execution, mutation, merge or push. Human merge/release ownership and the accepted/deferred limits remain unchanged.
- Board (coordinator, 2026-12-10): OSE-203 phase 2 merged to main as `32a21a6` on the human's instruction; main pushed. OSE-204 next.

## OSE-204 phase 1 — 2026-12-10

Design note `docs/research/2026-12-10-bounded-pipe-design.md` on `task/OSE-204-m2-bounded-pipe`:
- one CS/WAIT/POST ring per pipe in the address space;
- EOF, backpressure and EPIPE semantics;
- the cleanup of a child's ends by `pr_thread` after `try()`, or by the shell after DETACH RC 0;
- a descriptor map as the third parameter-list word;
- `pipe()` in libose.

No authorized code and no ENQ. One hypothesis (H-P1, POST of a DETACHed waiter's ECB) is avoided by design and measured in phase 2. Review r1 requested.

## OSE-204 phase 1 review r1 — 2026-12-11

Independent high review of `c76f964..84bf0e5` on `review/OSE-204-r1`: **changes requested; phase 2 remains closed.** R204-1/P1: an ABEND caught by the proposed second cleanup `try()` has no recorded failure or ordinary-reap fallback, so the peer can remain in WAIT instead of receiving EOF/EPIPE. R204-2/P2: the listed fields form a 40-byte header and 4136-byte object, not 48/4144. R204-3/P2: the mandatory ADR-0012 full public-candidate evaluation and register rows are absent. R204-4/P2: child-local `pipe()` objects are not reachable by `pr_thread`, so unclosed ends lack a process-termination cleanup contract and the abnormal-residue claim is too strong. WAIT/POST, CS and the three-word parameter-list basis otherwise match the pins. Host 391 OK; repository, range and password-value checks pass. No guest, lease, authorized execution, mutation, merge or push.

## OSE-204 phase 1 rework r1 — 2026-12-11

R204-1..4 addressed in the design note:
- the reap closes any inherited end still open after a failed `pr_thread` cleanup, with a fault-injection test;
- the header is 48 bytes and the object 4144, pinned by tests;
- the full ADR 0012 evaluation is done, with register rows;
- a libose terminator cleans up a child's own pipes, and the residue after a caught ABEND is measured, not claimed.

Review r2 requested.

## OSE-204 phase 1 review r2 — 2026-12-11

Focused high review of `7e2965a..5f19c72` on `review/OSE-204-r2`: **changes requested; phase 2 remains closed, and the second failed phase-1 review is escalated to the human.** R204-2 is closed; the substantive reuse search and child-local residue distinction are sound. R204-5/P1: if cleanup sets the closed flag then ABENDs before completing the wake, reap sees no open end and can still strand the peer; the proposed hook covers only the pre-flag case. R204-6/P2: libc370 `atexit` takes `lock()`/ENQ, contradicting the no-ENQ claim and source rule, and registration failure is unspecified. R204-7/P3: the full reuse records omit exact source URLs required by ADR 0012, although the named upstream technical rejection reasons were independently confirmed. Host 391 OK; repository, range and password-value checks pass. No guest, lease, authorized execution, mutation, merge or push.

## OSE-204 phase 1 rework r2 — 2026-12-11

Review r2 escalated (the second failed phase-1 review); the human chose rework. R204-5..7 addressed in the design note:
- the reap re-wakes the peer after a failed cleanup, even for an end already marked closed;
- libc370 `atexit`'s transient ENQ is stated and checked by the EXP-004 oracle, and a failed registration fails `pipe()` cleanly;
- exact candidate URLs are recorded.

Review r3 requested.

## OSE-204 phase 1 review r3 — 2026-12-11

Focused high review of `26c553a..7127fe2` on `review/OSE-204-r3`: **changes requested; phase 2 remains closed.** R204-5 is closed: the failed-cleanup reap now wakes an already-closed end and the proposed tests cover both pre-flag and post-flag seams in both directions. R204-6's transient-ENQ and registration-failure design is supported by pinned libc370, but R204-9/P3 corrects its count from one pair per child to one pair per registration attempt because failures retry. R204-8/P3: several purported exact URLs still contain ellipses (including the mvslovers second page and additional PortAudio/Concurrency Kit files), so R204-7 and ADR 0012 item 3 remain open. Host 391 OK/16 skipped; repository, range and password-value checks pass. No guest, lease, authorized execution, mutation, merge or push.

## OSE-204 phase 1 rework r3 — 2026-12-11

Documents only; no tests run. R204-8: every cited source URL is spelled out in full (second mvslovers page, PortAudio, Concurrency Kit files). R204-9: the ENQ count is one ENQ/DEQ pair per `atexit` registration attempt, normally one per child; the oracle is unchanged.

Review r4 requested.

## OSE-204 phase 1 review r4 — 2026-12-11

Focused high review of `35f4c08..2dbeadd` on `review/OSE-204-r4`: **VERIFIED.** R204-8 is closed: every cited source now has a complete, resolving URL and retains the not-pinned/desk-rejected qualification. R204-9 is closed: the ENQ count is consistently per `atexit` registration attempt and matches pinned libc370 plus the specified retry. No other meaning changed; only the five expected documents changed. Host 391 OK/16 skipped; repository, range and password-value checks pass. Phase 1 now has independent high review. Under the user's explicit instruction that phase 2 opens when r4 passes and the reviewer approves it, the reviewer approves phase 2 to proceed; human merge/release ownership and all lease/card limits remain. No guest, lease, authorized execution, mutation, merge or push.

## OSE-204 phase 2 review r5 — 2026-12-11

Independent high review of `e934af2..aa60069` on `review/OSE-204-r5`: **changes requested; phase 2 is not verified.** R204-10/P1: an inherited end explicitly closed by a child can ABEND after setting its closed flag and before waking its peer; process cleanup then records success and reap omits the fallback wake, so the peer can remain in WAIT. R204-11/P2: the return/exit local-pipe storage criteria check only FREEK despite claiming and recording TOTALK. R204-12/P2: the H-P1 criterion requires only a POST line, not S202 and continued shell operation. Saved run `20261211T125421Z-1940` does contain the claimed successful storage and H-P1 observations. Host 404 OK/16 skipped; repository, range and changed-added-line password-value checks pass. No guest rerun, lease, authorized execution, merge or push.

## OSE-204 phase 2 review r6 — 2026-12-11

Focused high review of `252de50..929431a` on `review/OSE-204-r6`: **VERIFIED.** R204-10 is closed: completed-close bits, live-peer validation and a `try()`-wrapped fallback POST cover the interrupted explicit-close seam without posting a known ended peer; symmetric saved guest seams reach exact-prefix EOF and `EPIPE`, with `PCL=1`, live pipes 0 and `RPA=0`. R204-11 is closed: both FREEK and TOTALK are enforced. R204-12 is closed: the H-P1 oracle requires the wait bit, matching ECB, RCLOSED|FORCED, S202, completed close and a live shell. Saved IPC run `20261211T152912Z-1141`, M1 run `20261211T154333Z-802` and process run `20261211T155416Z-1019` support the handoff and share the new build hashes. Host 409 OK/16 skipped; repository, range and changed-added-line password-value checks pass. No guest rerun, lease, authorized execution, merge or push.

## OSE-205 review r1 — 2026-12-11

Independent high review of `82c3225..6d136fc` on `review/OSE-205-r1`: **changes requested; ADR 0015 remains Proposed and M2 remains open.** R205-1/P2: the budget says storage is not binding for eight children despite leaving the module/C-runtime footprint unmeasured and exercising only two. R205-2/P2: the 15–24 forced-end range mixes the largest-block metric used by the contiguous 512 KiB spawn probe with EXP-004's total-free metric; 24 cannot predict that floor. R205-3/P2: EXP-002's STC CSA/SQA figures are applied to TSO users even though TSO cost was not measured. R205-4/P2: ADR 0015 says SQA cost grows with churn/per cycle, but cycle 3 showed no further decrease. The process-model direction, M3 entry sequence and OSE-208/209 tranche cards are otherwise sound. Host 409 OK/16 skipped; repository, range and password-value checks pass. No guest run, lease, authorized execution, merge or push.

## OSE-205 review r2 — 2026-12-11

Focused high review of `c76ef15..ed9d135` on `review/OSE-205-r2`: **VERIFIED.** R205-1 is closed by limiting the sub-150 KiB figure to static bookkeeping and leaving the child footprint/first binding limit open. R205-2 is closed: only largest-block loss informs the contiguous 512 KiB floor, with about 15 ends labelled an extrapolation from one two-child case; total-free residue gives no second estimate. R205-3 is closed: minimal-STC CSA/SQA stays a PM-B comparator and TSO common storage is unmeasured. R205-4 is closed: the record states 8/60/60 KiB and no further cycle-3 decrease, without a churn-growth claim. No unrelated meaning changed. Host 409 OK/16 skipped; repository, range and password-value checks pass. No guest run, lease, authorized execution, merge or push. ADR 0015 remains Proposed; the human's M2 decision is next.

## OSE-208 phase 1 review r1 — 2026-12-12

Independent high review of `764e81a..ff6332a` on `review/OSE-208-r1`: **changes requested; phase 2 remains closed.** R208-1/P2: HOLD/display completion and cross-layer ordering exceed the pinned macro/libc evidence and must remain hypotheses. R208-2/P2: `_pipe` has no stage with fds 0 and 1 both terminal, so T-E1's terminal path is not runnable as specified. R208-3/P2: the proposed `NULL` kind lacks a caller sentinel and complete consumer/cleanup contract; current `do_pclose` would treat it as a pipe. R208-4/P2: no map also occurs in batch, so it cannot by itself select TSO terminal services. R208-5/P2: delayed TPUT failures at pre-read, close and termination flush sites have no complete API result or tests. The overall terminal-descriptor direction is otherwise sound. Host 409 OK; repository, range, scope and changed-added-line password-value checks pass. No guest run, lease, authorized execution, code mutation, merge or push.

## OSE-208 phase 1 review r2 — 2026-12-12

Focused high review of `c1df4d8..65ccbe0` on `review/OSE-208-r2`: **changes requested; phase 2 remains closed.** R208-1..5 are closed. R208-6/P2: the unreviewed D1 carry-over says `¢d` suppresses the newline and makes `¢d¢` fall under the raw-final-escape rule, but IBM's current z/OS UNIX User's Guide says escape-character input `¢d` still gets a newline and uses `¢d¢` to enter only Ctrl-D. The state machine/tests must distinguish `¢d`, `¢d¢`, and their text-prefixed forms, or the divergence needs explicit human approval. OSE-210's future screen boundary is otherwise compatible. Host 409 OK; repository, both range checks, scope and changed-added-line password-value checks pass. No guest run, lease, authorized execution, code mutation, merge or push.

## OSE-208 phase 1 review r3 — 2026-12-12

Focused high review of `979ec8e..df1a8d7` on `review/OSE-208-r3`: **changes requested; phase 2 remains closed.** R208-6's outcome table and planned tests now match the cited z/OS Ctrl-D/newline forms. R208-7/P2: the prose algorithm appends newline before testing whether the result ends in `¢d`, so it cannot produce that table; make the suppression/translation/append order implementable and qualify the handoff's “exactly” claim against the note's three documented limits. Host 409 OK; repository, range, scope and changed-added-line password-value checks pass. No guest run, lease, authorized execution, code mutation, merge or push.

## OSE-208 phase 1 review r4 — 2026-12-12

Focused high review of `7a85f67..0f2cb89` on `review/OSE-208-r4`: **VERIFIED; R208-7 closed and phase 1 has independent high review.** The explicit suppression → Ctrl-D translation → newline order produces every tabled result, and the handoff limits exact z/OS agreement to those forms while retaining the documented divergences. The stale “after the two steps” table heading is editorial and non-blocking. Host 409 OK; repository, range, scope and changed-added-line password-value checks pass. No guest run, lease, authorized execution, code mutation, merge or push. Phase 2 awaits explicit human approval.

## OSE-208 phase 2 review r5 — 2026-12-12

Independent high review of `2ead642..58121cb` on `review/OSE-208-r5`: **changes requested; phase 2 is not VERIFIED.** R208-8/P2: T-B1's `b1_output` measurement passes on any long `k` run and does not require its claimed empty line, exact 300-byte/chunk result or X'25' case; both the author and independent results have `x25_line: null` while reporting true. R208-9/P3: three compatibility rows still say the guest suite was not run. The code/design, ABI, pinned TGET/TPUT use and handoff findings 1–4 otherwise check out. Independent guest run `20261212T220617Z-10241` passed 22/22 and clean shutdown; host 425, repository, range and password checks pass. Lease released; no authorized execution, shared guest mutation, merge or push.

## OSE-208 phase 2 review r6 — 2026-12-13

Focused high review of `2ef0835..a05043a` on `review/OSE-208-r6`: **changes requested.** R208-9 is closed, real X'25' now reaches one TPUT and displays as `A:B`, and the end-screen extraction fixes finding 6's timing race. R208-10/P2: the trace retains only length, sum and eight-byte prefix, so equal-sum corruption after byte 8 passes. R208-11/P2: H-T2 requires D1=255 and RC12 but ignores the claimed 46-byte continuation and status. R208-12/P3: the toolchain note is outside the card's allowed phase-2 files without recorded approval and generalizes from `\x25` to every string-literal spelling. Host 437 OK/16 skipped; repository, range and password checks pass. Saved 23/23 guest evidence inspected; no new guest run, lease, authorized execution, mutation, merge or push.

## OSE-208 phase 2 review r7 — 2026-12-13

Focused high review of `967dd4f..0e608d7` on `review/OSE-208-r7`: **VERIFIED; R208-10..12 closed.** The test seam and report preserve every TPUT byte and equal-sum/per-byte mutations fail; H-T2 requires the exact 255+46 bytes, no errors, RC12 and normal exit with negative regressions; the out-of-scope toolchain edit is reverted to the baseline and the remaining wording is limited to the observed escape. Host 449 OK/16 skipped; repository, range and password checks pass. Saved guest run `20261213T115719Z-20462` is 23/23, clean, with matching byte evidence. No new guest run, lease, authorized execution, mutation, merge or push.

## OSE-210 phase 1 review r1 — 2026-12-12

Independent high review of `3bcd418d..9a3b995` on `review/OSE-210-r1`: **changes requested; phase 2 remains closed.** R210-1/P1: a session-wide channel with foreground/background writers cannot reuse OSE-204's single-writer ring and two-ECB protocol unchanged. R210-2/P2: typeahead/interrupt state lacks foreground-job generation ownership and one interrupt flag cannot reach every pipeline stage. R210-3/P2: IBM-1047/no translation exceeds the pinned CP037 and bracket-only evidence. R210-4/P2: STIMER REAL lacks cancel/late-exit rules. R210-5/P2: teardown omits BREXX's STLINENO and complete partial-entry/failure unwind. The screen layout, PF map, IBM RUNNING/INPUT model, storage envelope, line fallback and reuse direction are otherwise sound. Host 409 OK; repository, range, scope and password-value checks pass. No guest, lease, authorized execution, code mutation, merge or push.

## OSE-210 phase 1 review r2 — 2026-12-12

Focused independent high review of `fd501b1..3d63c4a` on `review/OSE-210-r2`: **changes requested; phase 2 remains closed.** R210-1..5 are closed. R210-6/P1: the input slot uses `len == 0` for both empty and D1's valid zero-byte Ctrl-D result, so that record cannot be published. R210-7/P1: output-only attachments have no input-object/hangup reference, so a woken blocked writer cannot produce the promised `EIO` on session leave. R210-8/P2: BPXFX100 is the default IBM-037↔IBM-1047 table, not the null table (BPXFX111), so the F2 source statement and probe interpretation need correction. Host 409 OK; repository, range, scope and password-value checks pass. No guest, lease, authorized execution, code mutation, merge or push.

## OSE-210 phase 1 review r3 — 2026-12-12

Focused independent high review of `5768441..cb677fe` on `review/OSE-210-r3`: **VERIFIED; R210-6..8 are closed and phase 1 has independent high review.** The independent FULL/EMPTY word makes zero-byte Ctrl-D publishable with ordered copy/release and generation discard; every attachment reaches persistent session hangup across the clear–check–WAIT window and storage lives through reap; the code-page section correctly records IBM's terminology conflict and separates terminal, program and boundary bytes before F2 is chosen. Host 409 OK; repository, range, scope and password-value checks pass. No guest, lease, authorized execution, code mutation, merge or push. Phase 2 still requires human approval and the OSE-208/OSE-209 dependency gates.

## OSE-209 phase 1 review r1 — 2026-12-13

Independent high review of `67233f5..83b5912` on `review/OSE-209-r1`: **changes requested; phase 2 remains closed.** P1(a) is otherwise recommended. R209-1/P2: the splitter has no rule that rejects an internal unquoted `&`, so `a & | b` contradicts the syntax table. R209-2/P2: closing handles does not prove already-started arbitrary programs terminate after a later stage is refused; the shell can wait forever on its own partial-start failure. R209-3/P2: the card-required ADR-0012 full parser evaluation names candidates without primary-source/licence/fit evidence and omits the reuse-register entry. Host 449 OK/16 skipped; repository, range, scope and password checks pass. Pinned LOAD/DELETE text and the basic POSIX pipeline rules were independently checked. No guest run, lease, authorized execution, mutation, merge or push.

## OSE-209 phase 1 review r3 — 2026-12-13

Focused independent high review of `d85407e..2d364b6` on `review/OSE-209-r3`: **VERIFIED; R209-1..3 closed.** The quote-aware ampersand rule, bounded partial-start cleanup and full ADR-0012 parser evaluation are complete. Ruling: job-scoped `ose_end_set`/`spt_force_set` is an OSE-204 protocol extension because it replaces the accepted global force/end invariant with a checked ownership-set invariant. The replacement is technically sound and has reviewer approval, conditional on separate human approval; OSE-209 phase 2 remains closed until that approval, and OSE-210 phase 2 continues to wait. Host 449 OK/16 skipped; repository, range, scope and password-value checks pass. No guest run, lease, authorized execution, mutation, merge or push.

## OSE-209 phase 2 review r4 — 2026-12-13

Independent high review of `e8af96b..aa8e6da` on `review/OSE-209-r4`: **changes requested; phase 2 is not VERIFIED.** The shell/job lifecycle and approved OSE-204 extension satisfy the reviewed ownership-set invariant: complete preflight before mutation, all selected pipes forced before DETACH, fatal DETACH failure, and no unrelated background end or reap. R209-4/P2: the guest oracle labels 436 KiB as a largest-block bound but compares it only with TOTALK; both author and reviewer runs measured TOTALK 264 KiB and FREEK 480 KiB, so acceptance 3 passes despite exceeding the documented largest-block bound. Independent run `20261213T182511Z-43240` was otherwise 27/27, clean, RC 0 with matching hashes; host 460 OK/16 skipped, repository/range/password checks pass, and the lease was released. No merge, push or shared guest mutation.

## OSE-209 phase 2 review r5 — 2026-12-13

Focused high review of `d899d40..ccddbfc` on `review/OSE-209-r5`: **changes requested.** R209-4 is closed for the forced-end F-E path: TOTALK and FREEK are independently gated, the human-approved 480 KiB largest-block figure matches four runs, and the saved r4 run is 27/27 and clean. R209-5/P2 remains: the same `(280,480)` allowance is now applied to the three caught-ABEND F-A cases, although the budget says caught `try()` returns measured 0/0 and reserves 480 for forced ends and 280 for uncaught ends. This can hide a new caught-path fragmentation regression. Focused 10 and full host 462 tests pass (16 skipped); repository, range and password checks pass. No guest, lease, merge or push.

## OSE-209 phase 2 review r6 — 2026-12-13

Focused high review of `c45f1a7..3d73927` on `review/OSE-209-r6`: **changes requested.** R209-5 is closed in code and tests: F-E alone gets `(280,480)`, caught F-A gets 0/0, and independent boundary replay fails caught residue or fragmentation. R209-6/P3: design §9 still claims caught ABENDs may leave 0–280 KiB from EXP-004, although EXP-004 measured uncaught ends, the budget records caught 0/0, and the next line correctly gates caught cases at 0/0. Focused 11 and full host 463 tests pass (16 skipped); repository, range and password checks pass. No guest, lease, merge or push.

## OSE-209 phase 2 review r7 — 2026-12-13

Focused high review of `52d1939..e389e0c` on `review/OSE-209-r7`: **VERIFIED; R209-6 is closed and phase 2 has independent high review.** Design §9 now distinguishes caught stage ABENDs (observed and required 0/0), uncaught EXP-004 ends (280 KiB total only, not a stage path) and forced F-E (approved 280/480), matching the budget and oracle. Repository-wide wording scan found no remaining current contradictory claim; historical findings remain as records. Focused 11 tests, repository, range and password checks pass; r6's identical-code full-host result was 463 OK/16 skipped. No guest, lease, merge or push.

## OSE-210 phase 2 review r4 — 2026-12-14

Independent high review of `fe4f1df..7f3b7c7` on `review/OSE-210-r4`: **changes requested; phase 2 is not VERIFIED.** R210-9/P1: H-S13 remains an unexplained intermittent stale-screen failure and reaches the card's consistency escalation trigger despite six later passes. R210-10/P2: the primary INPUT design still says TGET WAIT/buffer-until-key while the implementation and compatibility contract poll NOWAIT. R210-11/P2: the shipped POSIX short-write outcome changes the human-approved “one EINTR” contract without reconciling the design and test claims. R210-12/P2: H-S6 records poll counts but not the CPU measurement that was to set `T_poll`; the design also retains two stale 480 KiB references after the approved 488 KiB bound. Independent build hashes match; production `OMVS` has no test-hook commands. Independent guest `20261214T173403Z-25327` passed 20/20, including H-S13 probes, and shut down cleanly. Host 473 OK/16 skipped; repository, range and password checks pass. No source mutation, merge, push or shared-guest mutation; disposable review volume retained.

## OSE-210 phase 2 review r5 — 2026-12-14

Focused independent high review of `2783bd2..d402ab0` on `review/OSE-210-r5`: **changes requested; R210-9..12 are closed, but phase 2 is not VERIFIED.** The approved recovery write preserves input state and succeeded independently; WAIT, interrupt and storage contracts are reconciled; saved H-S6 evidence supports 100 ms polling. R210-13/P2: `r9_settle` belongs to session g but defaults to owner a, and H-S6 is measured but never required, so focused/default runs can return RC 0 with either new gate missing or false. Independent `FS_SESSIONS=g` run `20261214T183254Z-30632` demonstrated the omission while directly showing the recovery worked. Independent build hashes match; host 473 OK/16 skipped; repository, range and password checks pass. No authorized execution, source mutation, merge, push or shared-guest mutation; disposable review volume retained.

## OSE-210 phase 2 review r6 — 2026-12-14

Focused independent high review of `0ab3079..bfacf49` on `review/OSE-210-r6`: **VERIFIED; R210-13 is closed and phase 2 has independent high review.** Every required check has an explicit valid owner; recovery is required for g, H-S6 for h, and missing/false/unmeasured results fail. New unowned checks raise. Saved focused guest `20261214T184013Z-30796` now requires deploy/recovery/shutdown and passes all three cleanly; the full r4 run stands because only oracle selection changed. Focused 8 and full 481 host tests pass (16 skipped); repository, range and password checks pass. No guest rerun, lease, authorized execution, source mutation, merge or push. Human owns the merge decision.

## OSE-211 phase 1 review r1 — 2026-12-14

Independent high review of `7469064..445f1c2` on `review/OSE-211-r1`: **changes requested; phase 1 is not VERIFIED and U1–U5 remain closed.** R211-1: the `cat` collision note overstates compatibility and misses the existing file-named-`-` behavior plus the built-in's non-byte-preserving display semantics. R211-2: 32-bit `wc` counters silently wrap. R211-3: the deferred z/OS pages expose status, option-order and option-set differences; `head -n 0` is a POSIX extension. R211-4: `ut_getopt` has no completed reuse check, its named OpenBSD path is wrong, and the reuse summary/register overstate evidence. R211-5: the ADR-0014 MVP/small-package boundary is absent. The first-set and broad R4 direction remain reasonable. Full host 481 OK/16 skipped; repository, range and password checks pass; exact pins/licences checked and the sbase compile probe independently reproduced. No guest, lease, authorized execution, code mutation, merge or push.

## OSE-211 phase 1 review r2 — 2026-12-14

Focused independent high review of `5e16360..ca22b32` on `review/OSE-211-r2`: **changes requested; phase 1 is not VERIFIED and U1–U5 remain closed.** R211-2, R211-3 and R211-5 are closed; R211-1 and most of R211-4 are substantively addressed. R211-6/P2: U2 simultaneously says built-in `cat -u FILE` stays invalid and is accepted. R211-7/P2: musl remains “not obtained”/“not read” despite ADR 0012's prohibition on “Not looked”, and two register rows still have no reconsideration trigger. Full host 481 OK/16 skipped; repository, range and password-value checks pass. No guest, lease, authorized execution, source mutation, merge or push.

## OSE-211 phase 1 review r3 — 2026-12-15

Focused independent high review of `a6dcef4..4366fd4` on `review/OSE-211-r3`, including `3037f46`: **changes requested; phase 1 is not VERIFIED and U1–U5 remain closed.** R211-6 and R211-7 are closed: U2b is coherent; IBM command-reference facts check; musl 1.2.5 provenance, source/licence, compile and link claims check; register triggers are present. R211-8/P2: the recommended parser is copied into OSE without the lock/cache/manifest/notice plan ADR 0004/0008 requires, and the proposed vendoring conflicts with ADR 0004 unless the human explicitly records an exception. R211-9/P2: U2b changes the authorized built-in parser despite the card saying no authorized code is expected; phase 2 must route it as privileged code or retain the existing refusal. Full host 481 OK/16 skipped; repository, range and password-value checks pass. No guest, lease, authorized execution, merge or push.

## OSE-211 phase 2 review r5 — 2026-12-15

Independent high review of `062820e..faaa3d6` on `review/OSE-211-r5`, including privileged-code review of `a79e159`: **changes requested; phase 2 is not VERIFIED.** The authorized `cat -u` change and the routing into or around the SVC 244 window are otherwise fail-closed and sound; no child can start authorized. R211-10/P2: simple stream-only `cat` is classified with the built-in 32-word split, so accepted external forms above that boundary incorrectly stay built-in and never reach the documented 49-argument process limit. Repository, range and password checks pass; host 514 OK; independent build hashes match; fresh leased guest `20261215T114044Z-57600` passed 27/27 with JSCBAUTH clear, zero storage loss and clean shutdown. No source mutation, merge or push; review volume retained.

## OSE-211 phase 2 review r6 — 2026-12-15

Focused independent high review of `95287c2..107cb79` on `review/OSE-211-r6`: **VERIFIED; R211-10 is closed and phase 2 passes independent review.** The routing split now matches the process limit; 33/50 words route externally, 51 is refused deterministically by the process encoder, and 52 remains fail-closed. The r5 privileged-code conclusions remain intact: no authorization window was widened and no child starts authorized. Repository, range and password checks pass; focused shell 16 OK/1 skip and process 10 OK. The full 514-test invocation had one transient TDM GCC `0xC0000005` compile crash; the exact test passed immediately before and after. Author guest utilities 28/28 and OSE-101 61/61 inspected; no independent guest rerun, source mutation, merge or push. Human owns merge.
