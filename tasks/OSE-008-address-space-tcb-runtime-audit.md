# OSE-008 — Address-space/TCB mechanisms and C runtime audit
Status: IMPLEMENTED (r8 finding R08-15 addressed in EXP-008; focused re-review next; human: EXP-008 approval)
Milestone: M0b (after reusable platform gate)
Dependencies: OSE-014 (M0a independently accepted with human gate approval); OSE-002, OSE-004 (needs the toolchain facts)
Owner: coordinator
Risk: high
Model tier: high
Reviewer tier: high
Budget: local-only
Branch: task/OSE-008-execution-model-audit
Guest resources: none for the audit. The experiments are designed here and run in M2.
Baseline commit: b4e90f1

## Goal and non-goals
Goal: list the mechanisms that **actually exist on MVS 3.8j** for creating and supervising units of work (ATTACH and subtasks, started tasks and address spaces via START/MGCR, ESTAE/ESTAI/STAE, WAIT/POST/ECB, ENQ, storage keys and subpools, any cross-memory facility). Assess how reentrant and isolatable the CC/370 and LIBC/370 runtime is. Turn each candidate into a runnable experiment design for M2 (spec §3.1).
Non-goals: implementation, privileged code, fork, any claim that a mechanism works before the experiment runs.

## Inputs and primary references
MVS 3.8j macro sources (SYS1.MACLIB and SYS1.AMODGEN on the pinned guest, or upstream copies) and historical IBM manuals for MVS 3.8, cited by form number. **Availability of cross-memory services (PC/PT and similar) on 3.8j is a hypothesis to verify, not an assumption.** libc370 source for global and static state, the atexit, stdio and heap implementations, and the ESTAE use. The OSE-004 toolchain note.

## Allowed files / interfaces
`docs/research/YYYY-MM-DD-execution-model-audit.md`, `docs/research/experiments/EXP-NNN-*.md` (design only: purpose, JCL/C sketch, measurements, pass/fail criteria, cleanup), this card.

## Acceptance tests (commands and expected outcomes)
The reviewer checks that:
1. Each mechanism lists the macro or source evidence at a pinned location, platform `MVS 3.8j`, and confidence. Any modern z/OS-only facility is explicitly excluded.
2. The runtime audit lists every piece of global mutable state in libc370 (with file:line) and how it behaves under ATTACH and when two programs share an address space.
3. There are at least two competing process models (for example a TCB per process within one address space, and an address space per process via START), each with isolation properties, storage-key behavior, cleanup on ABEND and disconnect, and identity propagation.
4. Experiment designs measure what spec §5 M2 requires: common and private storage, task creation time, concurrent capacity and resource recovery. Each design has explicit pass/fail criteria and runs only on disposable images.
5. Unknowns are listed together with the experiment that resolves each one.

## Escalation triggers
Conflicting sources about 3.8j behavior → record both and ask for human review. A design that needs a new SVC or authorized code → mark it as needing human approval (spec §3.2).

## Handoff
- **Changed files / commits:**
  - `docs/research/2026-12-01-execution-model-audit.md`: X-1 mechanisms, X-2 runtime model, X-3 libc370 global state G-1..G-9, X-4 process models PM-A/B/C, X-5 address-space creation, X-6 conflicting sources, X-7 `ASXBPSWD`, X-8 unknowns, X-9 implications;
  - `docs/research/experiments/EXP-001` to `EXP-007` (designs only);
  - `docs/research/README.md` index row; this card; `docs/status.md`; `tasks/usage.jsonl`.
- **Commands run, RC, evidence paths:**
  - Source reading at the pins (maclib370 `e85286a7`, libc370 `fcde4e88`, cc370 `802dde1c`, Sysgen `4746195d`, RAKF `941b07dc`) with grep/awk over `artifacts/cache/src/`.
  - libc370 static-storage scan: `python -I artifacts/evidence/ose-008/libc370-static-scan.py .` run in `artifacts/cache/src/libc370`, RC 0, 183 items, 93 not `const`. Local evidence (not committed; `artifacts/` is ignored): `libc370-static-scan.py` sha256 `0cf67204…3a4cfd`, `libc370-static-scan.json` sha256 `28d3a627…b1fdbe`. Every non-`const` item was then checked by hand (X-3). *[Superseded 2026-12-01 (R08-2): scanner v1 missed nested initializers and `include/`, so its list was incomplete. Current: scanner v2, 62 non-`const` objects, X-3 G-1..G-10.]*
  - Dual-address-space opcode check: awk over all 1,035 maclib370 members, no hit.
  - `python scripts/check_repo.py` and `git diff --check`: see the commit.
- **Tests not run and why:** no guest run and no experiment: the card designs experiments for M2 on disposable images. The host suite was not rerun for a documents-only change.
- **Decisions / ADRs:** none taken. For the human:
  1. **X-6 conflicting sources** (card escalation trigger): Sysgen's setup notes say a TSO-SUBMITted job has no RAKF user; OSE-007 M-8 reads ZP60034 as supplying the submitter's identity. OSE-007 E-5 decides.
  2. **EXP-007** is a negative test (can an ordinary user START a procedure, which would run as STC/STCGROUP with SVC244). Design only; running it needs approval. A positive result meets OSE-007's escalation trigger.
  3. **PM-B and a multi-user PM-C need new authorized code** (a launcher that replaces the STC identity before user code runs), in addition to the M-5 SVC (spec §3.2).
  4. EXP-002 and EXP-004 step 5 change a disposable image (`SYS2.PROCLIB`, a cancelled address space) and need approval when scheduled.
- **Known defects / blockers:** none blocking. Found by reading, upstream libc370 (no upstream contact from OSE): G-5 `inet_ntoa` buffer per process, G-6 socket `error` word and G-7 `@@IDCAMS` save areas are shared between threads without serialization; `signal()`/`raise()` store through NULL when there is no GRT. `ASXBPSWD` (X-7) is unknown until EXP-005; a readable, filled field would be reported privately first.
- **Next action:** independent high-tier review; then OSE-010 with PM-C as the proposed M2 starting point.
- **Usage/cost if available:** not measured.
## Independent review and gate result

### Round r9 — 2026-12-01, focused independent source review

Reviewed `363c4e9..39e7994` on `review/OSE-008-r9`: **VERIFIED**. R08-15 is closed. EXP-008 P8-5 now requires each SDWA copy's own two-byte code to be consistent across the two calibration faults; an inconsistent copy is invalid. The two valid copies may have different calibrated values. A later refusal is decisive only when every valid copy shows the accessing key and its own calibrated code, with the conditional cross-copy byte check applied only when established by calibration. The decisive and not-decisive lists use the same rule. The old EC-only r4 revision statement is explicitly marked superseded. Pinned `IHASDWA.macro:81-82,187-191` confirms the field layout. The author still needs the human gate before any EXP-008 authorized code or guest run.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 363c4e9..39e7994` RC 0. Pinned maclib370 at `e85286a7` was read. Documents only; no host suite, authorized code, guest run, negative test, profile change, merge, push, or upstream contact.

### Round r8 — 2026-12-01, focused independent source review

Reviewed `45cb120..2314b27` on `review/OSE-008-r8`: **changes requested**. The first part of R08-14 is closed: pinned `IHASDWA.macro:81-82,187-191` defines `SDWAINTA` as two bytes and `SDWAINC1` as the two-byte EC overlay containing `SDWAICD1`; EXP-008 now compares a refusal with its selected copy's own calibrated two-byte field. The low-byte cross-copy comparison is conditional on both calibration faults showing correspondence.

- **R08-15/P2 — the two-copy decisive rule contradicts the conditional comparison.** `docs/research/experiments/EXP-008-task-key-isolation.md:25,43-44` allows both copies to remain valid when their codes differ across copies, provided each field matches its own calibration and the low-byte correspondence was not established. The same P8-5 row then says “Both pairs must give the same code” and “the codes differ: the calibration has failed”; the decisive list requires “one consistent code.” Those statements can reject the allowed case or lead different implementers to count it differently. State consistency **within each copy across both calibration faults**, and say explicitly whether differing BC/EC calibrated values invalidate the two-copy case. Also mark the older EC-only statement in the EXP-008 revision at `:66` superseded, as r7 requested.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 45cb120..2314b27` RC 0. Pinned maclib370 at `e85286a7` was read. Documents only; no authorized code, guest run, negative test, profile change, merge, push, or upstream contact.

### Round r7 — 2026-12-01, focused independent source review

Reviewed `cd0abcd..1d73b29` on `review/OSE-008-r7`: **changes requested**. The active P8-5 calibration, step 3, step 5, and decisive store/fetch conditions now obtain the interruption code from the selected SDWA copy, and record both raw fields. The r4 audit statement has an explicit superseded marker. R08-13 is closed for a single valid copy.

- **R08-14/P2 — the two valid copies' codes have different widths.** `docs/research/experiments/EXP-008-task-key-isolation.md:25,43-44` requires `SDWAINTA` and `SDWAICD1` to be equal when both copies track the confirmed keys. Pinned `IHASDWA.macro:81-82` defines `SDWAINTA` as `CL2`; `:187-192` defines `SDWAICD1` as one byte. The design does not say which part of the BC field is the program-interruption code or how it is normalized before comparison. Define a source-backed comparison (including any flags) or treat the two-copy case as inconclusive. The historical r4 revision line in EXP-008 at `:66` also still says P8-5 calibrates only `SDWAICD1`; mark that statement superseded to keep every interruption-code reference aligned with the selected-copy rule.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check cd0abcd..1d73b29` RC 0. Pinned maclib370 at `e85286a7` was read. Documents only; no authorized code, guest run, negative test, profile change, merge, push, or upstream contact.

### Round r6 — 2026-12-01, focused independent source review

Reviewed `c330353..4716efa` on `review/OSE-008-r6`: **changes requested**. R08-12 is closed for the calibration key and differential cause: pinned `MODESET.macro:209-248` uses `SPKA` for `KEYADDR=`, and `:218-235` shows `IPK` in that path. The design now independently confirms two PSW keys, requires refused/permitted pairs at the same measured target, and handles one, both, or neither SDWA copy tracking those keys. Step 5's same-range permitted control and the decisive conditions appropriately keep unknown keys and failed calibration inconclusive.

- **R08-13/P2 — the interruption-code field is not qualified for BC mode.** `docs/research/experiments/EXP-008-task-key-isolation.md:25,32,34,43-48` permits `SDWACTL1`/`SDWAKEYA` to be the valid error PSW but always calibrates and compares `SDWAICD1`. Pinned `IHASDWA.macro:81-82` defines `SDWAINTA` with the BC error PSW as its interrupt code; `:182-192` places `SDWAICD1` in the additional EC-mode information. The cited source does not establish that `SDWAICD1` is populated for a BC-mode fault. Specify and validate the code field for the selected PSW mode, or make BC-mode refusals not decisive until its code is established.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check c330353..4716efa` RC 0. Pinned maclib370 at `e85286a7` was read. Documents only; no authorized code, guest run, negative test, profile change, merge, push, or upstream contact.

### Round r5 — 2026-12-01, focused independent source review

Reviewed `05c8f44..9c2c37b` on `review/OSE-008-r5`: **changes requested**. R08-10 is closed as a conditional experiment design: the revised steps hold `PGFIX` across both key readings and accesses, measure every intersecting 2 KB block, compare real addresses and keys afterward, and classify a mismatch as setup failure. Pinned `GETMAIN.macro:122-123` only sets the `BNDRY=PAGE` request bit, so checking the returned range is appropriate. R08-11 is partly closed: the design now records both SDWA error-PSW copies and `SDWAICD1` (`IHASDWA.macro:71-77,148-162,187-191`) and does not count an uncalibrated refusal as isolation.

- **R08-12/P2 — the calibration's independent key and cause are unspecified.** `docs/research/experiments/EXP-008-task-key-isolation.md:25,32,42-48` selects the valid SDWA copy by equality with a “known PSW key” and takes a differing-key store's `SDWAICD1` as the protection code. P8-4 says `TCBPKF` is not the PSW key and leaves child `IPK` unresolved. The design must say how the calibration key is established independently of the SDWA copies and what happens if both copies match or neither matches. It must also verify that the deliberate fault is a key-protection exception, rather than assigning that meaning to any code it happens to record. Otherwise a later refusal with the same unrelated code can be counted as isolation.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 05c8f44..9c2c37b` RC 0. The changed files are documents and records only. No authorized code, guest run, negative test, profile change, merge, push, or upstream contact. No password value was added.

### Round r2 — 2026-12-01, focused independent source review

Reviewed `46567ab..5b1cdee` on `review/OSE-008-r2`: **changes requested**. R08-1..6 are closed in the audit and associated notes: macro absence and exclusivity are conditional, the libc370 inventory includes the previously missing families, separate module copies remain conditional on EXP-003, PM-B includes PROD and partial-card cases, U-8 has a design, and the unsupported C99 wording is gone. The four-category sweep was read across the full execution-model note and changed experiment notes. The new design needs correction:

- **R08-7/P2 — EXP-008 assumes an unsupported pre-dispatch key change and cannot identify the allocated block's key.** `docs/research/experiments/EXP-008-task-key-isolation.md:13-17` says the driver ATTACHes a child, then sets `TCBPKF` before that child dispatches, because it supplies an ECB and the child begins with WAIT. The pinned `ATTACH.macro:6-8,217-222` places an ECB address in the ATTACH parameter list but gives no pre-dispatch barrier; the child must already have dispatched to execute WAIT. `IKJTCB.macro:158-161` identifies the TCBPKF field, but does not document changing it as a supported key-transition operation. Step 2's fetch/store success cannot report a block's storage key: it reports only that the attempted access was permitted. Redesign the synchronization and measurement or mark these as unresolved prerequisites and give an experiment that can actually decide U-8 under the human gates. Do not write or run authorized code during this rework.

The 62 figure was independently reconciled against source declarations as 62 non-const source occurrences after excluding the `include/signal.h:37` function prototype falsely identified by scanner v2. It includes declarations in inactive preprocessor branches, as the note says; it is not a count of distinct simultaneously live objects. Every source occurrence is represented by G-1..G-10, including the six float objects, seven dynalloc tables, `inuse`, the exported pointer aliases, and the branch-dependent `clibary` entries. The v2 evidence hashes match the card. No guest or negative test ran; no profile change, upstream contact, merge or push.

Checks: independent top-level declaration sweep `python artifacts/evidence/review-ose-008-r2/independent-decls.py` RC 0, 62 candidates across the same 38 source paths and path counts as the v2 output; script and output are ignored local evidence. `python scripts/check_repo.py` RC 0; `git diff --check 46567ab..5b1cdee` RC 0. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: RC 0, 241 tests OK, 13 skips (`artifacts/evidence/review-ose-008-r2/host-tests.txt`). Changed documents contain no password value.

### Round r1 — 2026-12-01, independent high-tier source review

**Changes requested** for `cbdb604` against `b4e90f1`. The reviewer checked the five acceptance points against the cached maclib370 `e85286a7`, libc370 `fcde4e88`, cc370 `802dde1c`, Sysgen `4746195d`, and the RAKF `941b07dc` Git object. The macro names, TCB/ASXB fields, START source conflict, libc thread creation, several shared-state hazards, and the seven disposable-image experiment designs have supporting source. The local libc scanner hashes match the card, but the list below was re-derived from declarations and uses in `src/` and `include/`, without accepting the scanner's inventory as complete.

- **R08-1/P2 — macro absence is treated as OS absence.** `docs/research/2026-12-01-execution-model-audit.md:28,31-35` establishes only that named cross-memory and address-space creation macros, opcodes and fields were not found in the TK5-derived maclib370 tree. It then concludes that MVS/CE has no such services, SRBs are the only cross-address-space execution, and new address spaces come only through three listed routes. The pinned source does not establish that exhaustive OS claim. `docs/research/experiments/EXP-006-cross-memory-facilities.md:11` would call absence confirmed after inspecting the same structures and read-only displays, without testing a service or reading a complete target-system interface inventory. State the macro-level observation, mark OS-level absence and exclusivity hypotheses, and make EXP-006's oracle match what it can establish. The card's X-6 source conflict remains for human review.
- **R08-2/P2 — libc370 global-state inventory is incomplete.** `docs/research/2026-12-01-execution-model-audit.md:55-71` says every non-`const` item was reviewed, but six active writable `_HexFloat` globals in `libc370/src/float/@{flt,dbl}{max,min,eps}.c:4` are absent from both G-1..G-9 and the scanner output; `include/float.h:86-91` exposes them. The independent declaration scan also found exported mutable aliases `__tolow`, `__toup`, `__isbuf`, `asc2ebc`, `ebc2asc`, `__75vect` and `__prtfx` (for example `src/ctype/@@tolow.c:265`, `src/net/dyn75/@@75vect.c:54`, `src/stdio/@@prtfx.c:712`), plus the socket vector's `inuse` object at `@@75vect.c:31`. Some target objects are already listed, but the aliases and their ATTACH/module-copy behavior are not. Reconcile these with G-6/G-9 or add rows; revise the scanner coverage and the completeness claim. The six float globals alone show that 183 items/93 non-`const` is not exhaustive.
- **R08-3/P2 — separate runtime and module copies are promoted from a hypothesis.** `docs/research/2026-12-01-execution-model-audit.md:49,59,75` says two programs in one address space each have their own non-reentrant module copy and no libc state is shared between them. The cited libc `docs/startup.md:29-35` describes a LINKed C module, and cc370 `ug-link.typ:302-312` describes the intended module attributes; the audit itself assigns actual simultaneous copies and runtime separation to EXP-003 (U-3). Make the two-program conclusions conditional until that experiment runs. At `:105`, describe shared memory between one user's TCBs as a limitation rather than a POSIX process-isolation property.
- **R08-4/P2 — PM-B drops the default batch identity.** At `docs/research/2026-12-01-execution-model-audit.md:98`, “A batch job carries an identity only through `USER=`/`PASSWORD=` or the TSO SUBMIT exit” excludes documented PROD/PRDGROUP for a card with neither keyword and no exit-supplied identity (`rakf/README.md:628-652` at `941b07dc`, OSE-007 UD-4/M-8). It also elides the unresolved partial-card cases. Restore those distinctions in PM-B's identity and launcher analysis.
- **R08-5/P3 — one listed unknown has no resolving experiment.** `docs/research/2026-12-01-execution-model-audit.md:138` lists U-8 (keys 9–15 task isolation) but says its experiment is “not designed.” Acceptance point 5 requires an experiment for each unknown. Either design the conditional experiment with its human gate or explicitly move U-8 outside this audit's unresolved set and justify the scope.
- **R08-6/P3 — C99 attribution exceeds the cited source.** At `docs/research/2026-12-01-execution-model-audit.md:75`, the per-CRT behavior of `errno`, `strtok` and `asctime` is supported by libc source, but calling it something “C99 requires” adds a normative claim not supplied by that source. State the implementation property without attributing it to a C99 thread requirement.

Acceptance 1 is partially supported but overstates OS absence; 2 is incomplete; 3 contains unverified isolation and identity claims; 4 has designs with measurement, pass/fail and disposable cleanup, but EXP-006's absence oracle is too strong; 5 lists U-8 without an experiment. No guest or negative test ran, no profile changed, and no upstream contact, merge or push occurred. No password value is recorded here. Human decisions on authorized code and the X-6 conflict remain open.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check b4e90f1..cbdb604` RC 0. Scanner SHA-256 values match the card prefixes/suffixes. Changed-file password scan found zero literal-credential candidates in 248 added lines. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: **RC 0, 241 OK, 13 skips**, 531.082 s (`artifacts/evidence/review-ose-008-r1/host-tests.txt`, ignored local evidence).

### Rework after review r8 — 2026-12-01 (coordinator)

- **R08-15.** EXP-008 P8-5 now has a single rule:
  - each copy's 2-byte code must be the same in both calibration faults, or that copy is not valid;
  - BC and EC values may differ without invalidating the two-copy case;
  - with two valid copies, a refusal counts only if both show k1, each code equals its own calibrated value, and any established cross-copy byte check holds.

  The removed phrases are "both pairs must give the same code", "the codes differ: the calibration has failed" and "one consistent code". The decisive and not-decisive lists are aligned. The r4 revision line (EC-only `SDWAICD1`) carries a superseded marker.
- **Sweep.** Every "same code", "agree", "consistent", "differ" and `SDWAICD1` mention in EXP-008 was checked against the rule.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r7 — 2026-12-01 (coordinator)

- **R08-14.** EXP-008 P8-5 now states a comparison rule:
  - **Recorded:** both 2-byte code fields, raw: `SDWAINTA` (BC, `CL2`, `IHASDWA.macro:81-82`) and `SDWAINC1` (EC, `0CL2`, `:187-191`; reserved byte plus `SDWAICD1`).
  - **Within one copy:** a refusal must equal that copy's own calibrated 2-byte value.
  - **Across copies:** only the low byte of `SDWAINTA` is compared with `SDWAICD1`, and only if that held in both calibration faults; the pinned macro does not say which BC byte carries the program code.

  The decisive conditions are updated.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r6 — 2026-12-01 (coordinator)

- **R08-13.** EXP-008 P8-5, step 3, step 5 and the outcomes now read the interruption code from the selected copy's own field: `SDWAINTA` (`IHASDWA.macro:81-82`) with the BC-mode `SDWACTL1`, and `SDWAICD1` (`:187-191`) with the EC-mode `SDWAEC1`. Both fields are recorded for every fault, and when both copies are valid their codes must agree. The r4 rework lines here and in the audit carry superseded markers.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r5 — 2026-12-01 (coordinator)

- **R08-12.** EXP-008 P8-5 calibration, in the authorized helper and without using the SDWA:
  - **Key.** Set with `MODESET KEYADDR=` (`SPKA`, `MODESET.macro:209-248`) and confirmed with `IPK` (`:111-115`), for two keys.
  - **Cause.** A refused/permitted pair (PSW key kc against the target's measured key kt) on the same fullword-aligned, fixed, `LRA`/`ISK`-measured address, at least 4 KB into private storage.
  - **SDWA copies.** Exactly one valid copy is used; if both are valid they must agree; if neither is, the calibration has failed and every refusal is not decisive.
  - **Later refusals.** Each also needs child 2's own permitted control access to the range.

  Steps 3 and 5 and the decisive conditions are updated.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r4 — 2026-12-01 (coordinator)

- **R08-10.**
  - EXP-008 Phase B now holds `PGFIX` from the first `LRA`/`ISK` reading through the last access, and releases it with `PGFREE` only after a second reading. The real addresses and keys must be identical; P-5 residency stays open.
  - The returned `GETMAIN` range is checked (the `BNDRY=PAGE` request flag at `GETMAIN.macro:122-123` is no proof of alignment), and every intersecting 2 KB block is measured.
  - A wrong allocation key, an incomplete measurement or a change between readings is a setup failure, not an isolation result.
- **R08-11.**
  - The new P8-5 calibrates which error PSW is valid: `SDWACTL1`/`SDWAKEYA` (BC-mode) or `SDWAEC1`/`SDWAKEY1` (EC-mode).
  - It also calibrates the protection-exception value of `SDWAICD1` (`IHASDWA.macro:71-77, 148-162, 188-191`), using a store of known PSW key into a page whose key was measured to differ. *[Superseded 2026-12-01 (R08-13): the code field belongs to the selected copy, `SDWAINTA` (BC) or `SDWAICD1` (EC).]*
  - A refusal is decisive only with the calibrated copy and code; otherwise it is "refused, cause unknown".
- **Sweep.** EXP-008's steps, outcomes and revisions, and U-8, were re-read. No other OSE-008 text cites SDWA fields, `PGFIX` timing or `BNDRY`.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r3 — 2026-12-01 (coordinator)

- **R08-8.** EXP-008's source facts, phase A's P8-1 inventory, PM-A's isolation bullet and U-8 now include MODESET `KEYADDR=` (`MODESET.macro:209-248, 341-342`) and `EXTKEY=` (`:117-159`). Both switch the current PSW key with `SPKA`; neither gives a new task its key before first dispatch. Superseded markers are on the r2 rework lines here and in the audit that said no MODESET operand could set such a key.
- **R08-9.**
  - P8-3 now reads storage keys per 2 KB block with `LRA` then `ISK` under `PGFIX`, as `AMDSADM2.macro:2411-2423` does, never with `ISKE`.
  - The new P8-4 covers the accessing PSW key: `SDWAEC1` for a refused access; `IPK` for a permitted one, if a problem-state child may issue it (unknown; the macros use it only in their own paths, `MODESET.macro:111-115`, `ESTAE.macro:332`); `TCBPKF` as context only.
  - Phase B pages use `BNDRY=PAGE`, so both 2 KB halves are measured.
  - Outcomes now distinguish decisive from not-decisive results.
- **Sweep.** Every MODESET, ISK, ISKE, IPK and SPKA mention in the audit, the experiments, this card and the status file was checked. The 2026-11 status lines about OSE-007's pointer rule already say `LRA`/`ISK`, never `ISKE`.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r2 — 2026-12-01 (coordinator)

- **R08-7.** EXP-008 is redesigned:
  - **Phase A** (documentation only, no code, no guest) settles three prerequisites: P8-1, a supported interface that gives a task key 9–15 before its first dispatch; P8-2, key validity for V=V storage; P8-3, a way to read keys.
  - **Phase B** runs only if phase A documents a mechanism, and with both human approvals. It uses only that mechanism and never patches `TCBPKF` or any other control block. It reads keys with ISK/ISKE in the gated helper, and records cross-key accesses only as permitted or refused.
  - The design states what the macros establish: ATTACH `KEY=PROP|ZERO` (`:78-79`), its ECB is only stored in the parameter list (`:217-222`), and MODESET `KEY=ZERO|NZERO` (`:30`). *[Superseded 2026-12-01 (R08-8): MODESET also has `KEYADDR=`/`EXTKEY=`, which switch the current PSW key with `SPKA`; see the r3 rework.]*
- **Sweep.** PM-A's isolation bullet no longer implies that authorized ATTACH operands can set keys 9–15. X-8 U-8 describes the two phases. X-3 now says that 62 counts declaration occurrences, including inactive branches, not distinct live objects, as r2 noted.
- **Checks.** See the commit. No authorized code was written; no guest ran.

### Rework after review r1 — 2026-12-01 (coordinator)

Every finding is fixed in the audit note. Its new final section, "Rework after review r1", lists each change.
- **R08-1.** Macro absence is now separate from OS absence everywhere:
  - X-1: the intro, the SRB, cross-memory, address-space-create and z/OS-only rows, and the closing paragraph;
  - PM-B: creation and isolation;
  - X-8 U-6.

  EXP-006 now reports "none found in the inspected structures" or contrary evidence, never "confirmed absent".
- **R08-2.** X-3 was re-derived with scanner v2. v2 tokenizes `src/` and `include/`, skips nested initializers, and sees both branches of each `#if`. It finds 62 non-`const` named objects, and every one is in a G-row:
  - the six float objects, the dynalloc tables and strftime's `aday` join G-9;
  - `inuse` joins G-6;
  - the exported pointers form the new row G-10;
  - the `clibary` entry is corrected.

  The method's limits are stated: unlabelled assembler storage, and objects defined through macros.
- **R08-3.** Separate module copies and runtimes for two programs are now conditional on EXP-003 (X-2, the X-3 method and last column, the Assessment). PM-C's shared storage is stated as a limitation, not as POSIX behaviour. EXP-003 step 4 no longer states the key-8 hypothesis as fact.
- **R08-4.** PM-B identity now lists three cases: a valid pair or the exit gives the user; neither keyword gives PROD/PRDGROUP; partial cards are unresolved. A launcher that submits without the user's password gets PROD or an unresolved outcome, not the user.
- **R08-5.** U-8 now has EXP-008, a conditional design. It is gated twice by the human: before the test-only authorized program is written, and before it runs. ATTACH offers only `KEY=PROP` and `KEY=ZERO` (`ATTACH.macro:78-79`).
- **R08-6.** "C99 requires" is gone. The Assessment states only what this implementation does.
- **Sweep.** The whole note, EXP-001..008, this card and the status entry were re-read for four kinds of claim: absence or exclusivity as fact; separate copies assumed; identity without the PROD and partial-card cases; normative claims beyond the source. Extra changes:
  - X-5's "the route" became "the documented macro route";
  - the ATTACH operand effects, MODESET's authorization, the ENQ STEP scope, PM-A storage sharing, the storage keys (PM-A, PM-B, X-7) and PM-B cleanup are now labelled as hypotheses or untested;
  - PM-C identity now separates a TSO address space from a launcher-started one;
  - EXP-003 step 4 was qualified;
  - superseded markers were added to the 2026-12-01 status entry and to this card's first handoff (the scanner-v1 completeness claim).
- **Outside the allowed files.** The merged OSE-007 audit's control-block table says "Cross-memory services | **absent** … Only SRBs reach another address space". That has the same R08-1 problem. Correcting it is for the human to schedule.
- **Evidence.** Scanner v2: `artifacts/evidence/ose-008/libc370-static-scan-v2.py`, sha256 `6c8966bf…ed4d`; output `libc370-static-scan-v2.json`, sha256 `ae0ecedf…c99b`; RC 0, 350 items, 163 named objects, 62 not `const`. Local evidence only; `artifacts/` is ignored.
- **Checks.** See the commit.

### Scheduling amendment — 2026-11-27
Human direction: prioritize the reusable MVP development platform. This task remains BACKLOG until M0a acceptance recorded in OSE-014. Existing technical acceptance criteria and security requirements are unchanged; reuse the accepted platform when work starts.

### Round r4 — 2026-12-01, focused independent source review

Reviewed `4626ce7..0483590` on `review/OSE-008-r4`: **changes requested**. R08-8 is closed: MODESET `KEYADDR=` and `EXTKEY=` issue `SPKA` for the current PSW key; they do not assign a new child's `TCBPKF` before dispatch (`maclib370/maclib/MODESET.macro:117-159,209-248`). R08-9 is closed as to separating PSW from storage keys and using `LRA` then `ISK` per real 2 KB block, never `ISKE` (`AMDSADM2.macro:2411-2423`). The proposed decisive oracle still has two gaps:

- **R08-10/P2 — storage-key measurement is detached from the access.** `docs/research/experiments/EXP-008-task-key-isolation.md:30-34,39-43` fixes the page for `LRA`/`ISK`, then frees the fix **before** the child accesses the block. The measured real frame/key can cease to describe the accessed virtual range. The existing OSE-007 threat model P-5 leaves `PGFIX` residency and reuse semantics unresolved and holds a candidate fix through the copy, not merely through the check. Also, pinned `GETMAIN.macro:3,27-28,122-123` accepts `BNDRY=PAGE` and sets a parameter-list bit; those lines alone do not prove the returned address is aligned. Verify the returned range and measure every intersecting 2 KB block, and keep the measurement valid through each access (or document an equivalent invariant). A wrong allocation key or alignment is a setup result, not evidence that key isolation itself is impossible.
- **R08-11/P2 — a refused S0C4 does not yet identify a key-protection failure or always supply the cited PSW key.** `EXP-008-task-key-isolation.md:24,34-43` takes a refused attempt's key from `SDWAEC1` and counts the refusal toward isolation. Pinned `IHASDWA.macro:71-77` has a **BC-mode** error PSW/key (`SDWACTL1`/`SDWAKEYA`), while `:148-162` has the **EC-mode** error PSW/key (`SDWAEC1`/`SDWAKEY1`). Its `SDWAICD1` at `:188-191` carries the program-interruption code. Phase A or the measurement must establish which error PSW is valid on this guest and record the interruption code, so an unrelated S0C4 is not counted as a cross-key protection result. If the key or cause is unavailable, the attempt is not decisive.

The changed files are documents only. No authorized code, guest run or negative test was performed. Checks: `python scripts/check_repo.py` RC 0; `git diff --check 4626ce7..0483590` RC 0. No host suite was run for this focused document review. The cached maclib370 tree is at `e85286a7`; no password value was added, and there was no upstream contact, merge or push.

### Round r3 — 2026-12-01, focused independent source review

Reviewed `ba9a486..b17599c` on `review/OSE-008-r3`: **changes requested**. R08-7 is closed as to the unsupported ATTACH/ECB pre-dispatch assumption and the direct `TCBPKF` patch: EXP-008 now makes those open prerequisites, forbids control-block patching, and gates any authorized Phase B. Two new source and measurement errors remain.

- **R08-8/P2 — MODESET's `KEYADDR=` path is omitted.** `docs/research/experiments/EXP-008-task-key-isolation.md:8` and `docs/research/2026-12-01-execution-model-audit.md:85,182` say no MODESET operand can assign a key from 9 to 15, citing only its `KEY=ZERO|NZERO` check. The pinned `maclib370/maclib/MODESET.macro:209-248,341-342` also accepts `KEYADDR=`, loads a key byte from work storage and issues `SPKA`; `EXTKEY=TCB` likewise obtains `TCBPKF` and issues `SPKA` (`:117-159`). This changes the **current PSW key**, not a new child's `TCBPKF` before first dispatch, so it does not by itself satisfy P8-1. State that distinction, include `KEYADDR` in Phase A's source inventory, and correct the blanket macro-absence claim.
- **R08-9/P2 — Phase B's proposed key measurement does not follow from the source.** `EXP-008-task-key-isolation.md:20,27` offers `ISK or ISKE` to read each allocated block's storage key **and** the key each child ran with. The pinned MVS dump macro uses `LRA` then `ISK` on real 2 KB blocks (`maclib370/maclib/AMDSADM2.macro:2411-2423`). Pinned Hercules implements `ISKE` on a 4 KB frame, which can hide a different key in its second 2 KB half (`hyperion/control.c:1373-1405,1522-1543`; `skey.h:122-133`); the OSE-007 threat model P-4 therefore explicitly says never use `ISKE`. Neither instruction reads a child's PSW key. `MODESET.macro:111-115,217-248` uses `IPK` to read the **current** PSW key. Specify how the child's execution key is observed at the access point, and how each virtual 2 KB block is translated and read, before treating Phase B as a decisive measurement.

The rework is documents only. No authorized code, guest run or negative test was performed. Checks: `python scripts/check_repo.py` RC 0; `git diff --check ba9a486..b17599c` RC 0. No host suite was run for this documents-only focused review; no password value was added, and there was no upstream contact, merge or push.

### EXP-007 round r3 — 2026-12-01, independent security review

Reviewed `c7e7ee1..de80c5b` on `review/OSE-008-EXP-007-r3`: **VERIFIED**. R08-E7-3 is closed. Identity audit A-10 calls START of the fixed `IEFBR14` procedure observed, leaves user-chosen UFS/data-set access a hypothesis, and now labels JES2 command-authority and STC-identity mitigation as untested. Threat model T-13 uses “might” and carries the same qualification. The EXP-007 note continues to say the active JES2 parameters were not read and other commands or code execution were not tested. No new claim exceeds run 2.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check c7e7ee1..de80c5b` RC 0. Documents only; no guest run, negative test, profile change, merge, push, or upstream contact. The two disposable volumes were already removed after r1.

### EXP-007 round r2 — 2026-12-01, independent security review

Reviewed `da55681..70cedec` on `review/OSE-008-EXP-007-r2`: **changes requested**. R08-E7-1 is closed: `prompts.new_prompts` uses absolute console positions, so a reused reply ID is answered as a new occurrence; the driver still sends N only. The four E-7 host tests pass. R08-E7-2 is closed as to the tested access: A-10 now calls START of the fixed `IEFBR14` procedure observed and user-chosen UFS/data-set access a hypothesis. The saved run 2 supports that split; no guest test was repeated.

- **R08-E7-3/P2 — the proposed site restriction is stated as established.** `docs/research/2026-11-30-identity-audit.md:306` says a site *can restrict* A-10 through JES2 internal-reader command authority and a non-default STC identity. The EXP-007 note says the active JES2 authority was not read, while the pinned setup's `AUTH=0` statement did not predict run 2's accepted command. No alternative setting or resulting denial was tested. Treat command-authority restriction as a mitigation hypothesis pending verification; a less privileged STC identity limits the consequence but does not itself stop an ordinary user from issuing START.

Checks: E-7 `python -I -m unittest discover -s tests/experiments/e7 -p "test_*.py"` RC 0, 4 OK; E-5 `python -I -m unittest discover -s tests/experiments/e5 -p "test_*.py"` with Git Bash on PATH outside the sandbox RC 0, 8 OK. The first sandboxed E-5 run skipped 3 shell tests; an attempt to enable Git Bash inside the sandbox failed with DLL initialization error, so the suite was rerun outside it. Evidence: ignored `artifacts/evidence/review-ose-008-exp007-r2/{e7,e5}-tests.txt`. `python scripts/check_repo.py` RC 0; `git diff --check da55681..70cedec` RC 0. No guest run, volume mutation, profile change, merge, push, or upstream contact.

### EXP-007 rework after review r2 — 2026-12-01 (coordinator)

- **R08-E7-3.** The JES2 and STC site restriction is now labelled "hypothesis, not tested" in identity audit A-10 and threat model T-13, with the reason (not tried; active JES2 parameters not read). The note records the revision. A sweep of the EXP-007 note, UD-5, T-13 and the status entries found no other untested mitigation stated as fact; the issue summary's "Suggested checks" are already framed as suggestions.
- **Checks.** See the commit. No guest run.

### EXP-007 rework after review — 2026-12-01 (coordinator)

- **R08-E7-1.** `tests/experiments/e7/prompts.py` identifies each `IEF166D` by its console index. `e7-driver.py` answers each occurrence once, always with N. `test_e7_prompts.py` has 4 tests (a reused reply ID, the window start, non-prompt lines, each occurrence once); they pass, and the 8 E-5 tests still pass.
- **R08-E7-2.** Identity audit A-10 separates the observed part (START of the fixed `IEFBR14` procedure `OSEXP7` under STCGROUP, which accessed nothing) from the hypothesis (user-chosen access through a procedure that accepts a program, library, exec or target). The note and T-13 already stated it this way; the note records the revision.
- **Checks.** See the commit. No guest run.

### EXP-007 independent security review — 2026-12-01

Reviewed `8e03533..d92ff65` on `review/OSE-008-EXP-007`: **changes requested**. The second run's saved result and console support the central observation: the internal-reader `/*$VS` card issued `S OSEXP7`, and the procedure started under the default STC account. The stop rule ran no further case or positive control after 7e. The driver answered the two observed `IEF166D` prompts with N. The exported evidence's password counts are zero, its raw-output trap and analyzer remove host raw output, and the five harness hashes and four cited evidence hashes match the note. No guest or negative test was run for this review.

- **R08-E7-1/P2 — reply IDs are remembered for the whole IPL.** `tests/experiments/e7/e7-driver.py:75-84` uses `replied` keyed only by the two-digit reply ID. If MVS reuses an ID for a later `IEF166D`, `answer_prompts` skips it, leaving the job pending, as happened for a different reason in run 1. Track prompt occurrences or their console positions and answer each prompt once, while retaining the N-only rule.
- **R08-E7-2/P2 — A-10 states a reachability result that was not tested.** `docs/research/2026-11-30-identity-audit.md:302` says *any* UFS or data-set access a started procedure can perform is reachable by an ordinary user and calls the path open. Run 2 established that MVSCE02 could start the fixed `IEFBR14` procedure `OSEXP7`; it did not establish that a shipped procedure accepts a user-selected program, library, exec, or access target. Label this broader reachability as a hypothesis and distinguish it from the observed START path. The note's and T-13's explicit code-execution caveats are appropriately limited.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 8e03533..d92ff65` RC 0; `python -I -m py_compile` on the three new Python files RC 0. No literal guest password was added. The two requested disposable volumes were inspected with no attached containers or active leases, removed under leases, and the leases released; Docker now lists neither volume. No merge, push, profile change, or upstream contact.
