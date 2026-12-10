# OSE-203 — M2 process prototype: spawn, wait and exit in the single-user lab (PM-C)
Status: MERGED (2026-12-10: phase 2 merged to main as `32a21a6` by the human's instruction; review r7 `7426027` VERIFIED phase 2 and closed R203-17; the ABEND-outside-try() limit is accepted (option a) and H-I1, SA03, H-R1 and H-A1 stay deferred. Was REVIEW (2026-12-10, coordinator: phase 2 implemented and guest-tested, deviation decided by the human (option a); independent high review of phase 2 requested. Was CLAIMED 2026-12-09: phase 1 VERIFIED in review r4 at `c379235`; the human approved phase 2, ADR 0013 and the authorization rule on 2026-12-09, and phase 1 is merged to main. Phase 2 (code and guest tests) next. Was REVIEW 2026-12-07, BACKLOG 2026-12-05))
Milestone: M2
Dependencies: OSE-201 (EXP-001, EXP-003 results); OSE-202 (EXP-004 results, before the cleanup part of phase 2); OSE-101..105 (MERGED: OMVS, libose, registry, external commands)
Owner: coordinator
Risk: high (task management inside an APF-authorized shell; changes how external commands run)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-203-m2-spawn-wait-exit
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`
Baseline commit: `72907bd` (main)

## Goal and non-goals
Goal: the spec §5 M2 items "spawn/wait/exit", on PM-C as ADR 0009 directs (one user's TSO address space, a subtask per process), labelled **single-user lab only**. Two phases, each reviewed:

**Phase 1 — design note and proposed ADR (no code).** `docs/research/<date>-process-prototype-design.md` and a Proposed ADR, settling with pinned-source citations:
- **Creation.** How the shell starts a registered module as a subtask while keeping OSE-103's guarantee that only the copy from the OSE load library runs (`src/omvs/omvsexec.c`: BLDL + `LOAD DE=,DCB=`, no LINK or LOAD by name, review R103-1). Whether ATTACH can be bound to that loaded copy, and how, from the pinned `ATTACH` macro; if no bound form exists, the alternative and its risk.
- **Authorization.** The shell runs APF-authorized through SVC 244 (ADR 0009 decision 2) and OSE-101 clears `JSCBAUTH` around external commands. With a child running **concurrently**, the shell's own SVC 244 windows for UFSD calls overlap the child's run, and `JSCBAUTH` is per job step. The design must state what a concurrent child can reach during those windows and how the prototype prevents it, or must restrict the prototype (for example: no shell UFSD call while any child runs). This item decides whether phase 2 may proceed; it goes to the human.
- **Interface.** `spawn` with explicit argv, environment, working directory and the three standard descriptors (spec §3.1); `wait`/`waitpid` with exit status and ABEND completion code; `_exit`. No fork (ADR 0009 decision 4).
- **Process table.** PID with a generation or non-reuse rule, parent PID, owner, state NEW/RUNNING/EXITED/REAPED, exit code, handle references; failure transitions; orphan policy when the shell ends (spec §3.1).
- **Runtime.** Separate libc370 runtimes per child (EXP-003 H-3c result), the libose UFSD session per program (OSE-102: one session per program), and what EXP-001 measured about per-subtask storage.
- **Cleanup.** What the shell must do on child exit, ABEND and DETACH, from EXP-004's measured results (phase 2 cleanup waits for OSE-202).

**Phase 2 — prototype**, only after the phase 1 review and the human's approval: the smallest implementation of the reviewed design in `src/process/` and the OMVS integration it requires, with guest tests.

Non-goals: pipes and IPC (OSE-204); multi-user, PM-B or an authorized launcher (gated by M2 results and M3); signals; job control; any new SVC or authorized module beyond what the human approves in phase 1.

## Inputs and primary references
- Spec §3.1, §3.2, §5; ADRs 0009, 0010, 0011, 0012.
- `docs/research/2026-12-01-execution-model-audit.md` (PM-C, G-1..G-10, X-4); OSE-201 and OSE-202 findings notes.
- `src/omvs/omvsexec.c`, `src/omvs/osejscb.c`, `src/omvs/omvsauth.c`, `src/libose/`; OSE-101, OSE-103 cards (authorization window, library binding and their reviews).
- Pinned maclib370 `ATTACH`, `DETACH`, `LOAD`, `ESTAE`, `WAIT`/`POST`; libc370 `fcde4e88` thread and exit support.

## Allowed files / interfaces
Phase 1: the design note, the Proposed ADR under `docs/adr/`, `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: `src/process/`, the OMVS files the reviewed design names, guest tests under `tests/guest/process/`, host tests, `docs/compatibility.md` rows for the new functions, the runbook if operator behaviour changes. Nothing else without asking.

## Reuse check
Full evaluation at phase 1 (process management is security-sensitive and runs in an authorized shell): R0 OSE and pinned platform (OMVS external-command path, libc370 `cthread_*`, MVP packages in the lock), public process libraries for MVS 3.8j if any; authorized audit surface per ADR 0012 item 5. Register rows in `docs/research/reuse-candidates.md`.

**Done 2026-12-07 (phase 1, design note §6):**
- R0 OSE: the OMVS external-command path is kept (OSE-103 steps 1-4 and 6), and only the call moves to a subtask.
- R0 pinned: libc370 `fcde4e88` `cthread_create_ex`/`CTHREAD`/`cthread_detach`/`cthread_delete`, licence BSD-style at the pin; **selected**.
- MVP packages in the lock: none provides process management.
- Public process libraries for MVS 3.8j: none among the pins and none searched outside them; **deferred**.
- Authorized audit surface: no new authorized code; the SVC 244 window is unchanged, and rule 1 keeps child code out of it.
- Register rows added.

## Acceptance tests (commands and expected outcomes)
Phase 1:
1. Every mechanism claim cites a pinned source file and line, or is labelled a hypothesis with the experiment that would settle it.
2. The authorization item states, with evidence, what a concurrent child can do during the shell's SVC 244 windows, and the prototype's rule.
3. Independent high review VERIFIED; the human approves phase 2 in writing on this card.

Phase 2 (defined in detail by the reviewed design; at least):
4. A guest test spawns a registered module with argv, environment and working directory, and `wait` returns its exit code; an ABENDing child is reaped with its completion code and the shell continues; a module not in the OSE library is refused as today.
5. Two children run at the same time and both are reaped; PIDs are not reused within the generation rule.
6. Existing M1 guest suites (OSE-105) still pass.
7. `python scripts/check_repo.py` RC 0; `git diff --check`; host suite.

## Escalation triggers
- No way to ATTACH only the OSE-library copy of a module: stop and report; do not weaken OSE-103's guarantee.
- A concurrent child can run during the shell's authorized window and no supported rule prevents it: stop; the human decides.
- Any new authorized code, SVC or APF change: human approval first.
- Two failed reviews on the same phase: escalate to the human.

## Human decision (acceptance 3)
- **2026-12-09, the human maintainer, in writing:** "Approve phase 2, merge and push". Recorded by the coordinator after independent high review r4 VERIFIED phase 1 (`ce3613a..e414c99`, `review/OSE-203-r4` at `c379235`).
  - Approved: phase 2 of this card; ADR 0013 as reviewed (now Accepted); the authorization rule of acceptance 2 as written in the design note §2 and ADR 0013 decision 2 (no SVC 244 window while any child is unreaped; file built-ins refused while children exist; UFSD closed only after every child is reaped; JSCBAUTH checked before spawn, after reap, at every prompt and before READY, with a fatal end if set).
  - Not changed by this approval: spawn opens only if the phase 2 binding gate (H-C3 collision test with the H-C5 oracle and its calibration) passes; otherwise the escalation trigger applies. Guest runs need a lease. Any new authorized code, SVC or APF change still needs separate human approval.

## Human decision (phase 2 deviation)
- **2026-12-10, the human maintainer, in writing:** "Let's go with option a. Neglect the tests for now."
  - Option (a): a child ABEND outside `try()` ending the shell is accepted as a known limit of the prototype and recorded in ADR 0013 (amendment of 2026-12-10). Option (b), OSE's own ATTACH with an ESTAI, is not pursued.
  - The phase 2 tests for H-I1, the SA03 row, H-R1 and H-A1 are deferred; they remain open hypotheses.

## Handoff
- **Rework r6 (2026-12-10, coordinator; review request r7).** After review r6's escalation (the second failed phase-2 review), the human chose on 2026-12-10 to continue with rework: hook 5 ABENDs at the DETACH seam. Range `b378b94..` this commit.
  - **R203-17:**
    - Hook 5 no longer invents DETACH RC 4. GC28-0683-3 p. 113 gives RC 4 only for `STAE=YES`; OSE uses the default `STAE=NO`, whose only documented return is RC 0.
    - The test-build hook now issues ABEND U3907 in `ose_end_all` where SVC 62 would be issued, after `m->forced = 1`. It is a test seam standing in for an ABEND of the DETACH, not an observed SVC 62 failure.
    - The production `rc != 0` branch stays as a defensive check, and its comment now says that a nonzero RC is not documented for this form.
    - Comments in `prspawn.c` and `omvs.c` are corrected: `ose_end_all`, `PR_MVS.forced`, `end_children` and the hook lists.
    - A new source rule, `test_detach_hook_abends_at_the_seam`, pins the order: `forced`, then the hook, the ABEND, then the DETACH. It also rejects any nonzero `detach_rc` assignment.
    - Guest check `f_detach_fail_fatal` is now `f_detach_abend_fatal`. It requires "omvs: recovered from ABEND S000 U3907", "a process could not be ended (DETACH failed)", the fatal end and "ENDED DUE TO ERROR", and neither "omvs: ended" nor "omvs: exit".
    - Path proven in run -488:
      - main's try() caught the ABEND that came from the second `exit`.
      - main's `end_children()` found the child still recorded. `ose_end_all` returned −1 because the slot was already forced, so no DETACH was reissued.
      - `proc_fatal` then ended the shell fatally at main level. `fs_close()` was never reached, and JSCBAUTH was 0 at FATAL and (0, 4) at READY.
  - **Evidence:**
    - Guest `sh tests/guest/process/run.sh`, run `20261210T105213Z-488`: RC 0, `ok=True`, `required_count` 34, `passed_count` 34, hercules rc 0, deviation `p_abend_outside` (accepted, option a).
    - Host `python -m unittest discover -s tests/host -p "test_*.py"`: RC 0, 391 OK.
    - M1 not rerun: the production build's code is unchanged, because hook 5 is under `OMVS_TEST_HOOKS` and the other changes are comments.
    - `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
  - **For the reviewer:** the message "a process could not be ended (DETACH failed)" appears twice: once from `end_children`, once from `fatal_end`'s own `ose_end_all`.
- **Rework r5 (2026-12-10, coordinator; review request r6).** Range `6da7a3c..` this commit.
  - **R203-12 (binding gate):**
    - The pure `pr_bshell()` decides which major CDE is the shell's own module: not minor, `CDJPA`, `CDXLE`, name OMVS or OMVST, exactly one extent, and that extent holds V(CTHREAD).
    - The walk records how many such majors it finds (`shells`) and the address (`shell`). `pr_bdecide` refuses `PR_BIND_MAJOR` unless there is exactly one and the CTHREAD minor's `CDXLMJP` equals it; a major matched by name alone no longer passes.
    - A queue not ended within `PR_WALK_MAX` (4096) sets `walk_done` 0, and the check refuses with the new `PR_BIND_WALK`.
    - Host tests: another major, a name-only major (no shell major), two shell majors, a zero major, an incomplete walk (also before the count check), and 14 `pr_bshell` cases, among them the extent boundaries and the masked X'80' length byte. Source rules pin the fail-closed walk.
    - Guest: `p_shell_major`, where the walk's shell major equals `_jpa OMVST`'s CDE (9CD018 in run -798).
  - **R203-13 (forced end):**
    - `ose_end_all` treats only DETACH RC 0 as proof (GC28-0683-3, DETACH return codes). On any other RC the child stays RUNNING with its `CTHDTASK`, stack, module and slot untouched; it is not DETACHed again, and the result is −1. A later reap of such a child DETACHes it through `cthread_detach`.
    - The shell's new `end_children()` turns −1, or a child left, into a fatal end. `proc_fatal()` sets `g_proc_fatal`, so main ends fatally at its own level and never reaches `fs_close()`. While a child may exist, JSCBAUTH is only read, not cleared through SVC 244.
    - Test hook 5 makes the next DETACH "fail" (RC 4, nothing done). `_pstatus` prints the last DETACH RC; `p_s13e` now requires it to be 0.
    - Guest: `f_detach_fail_fatal` (the fatal end, no "omvs: ended" and no normal exit) and `f_jscb_clear_after`. A source rule pins `end_children()` and the `g_proc_fatal` check before `fs_close()` in main.
  - **R203-14 (JSCBAUTH after forced reaps):**
    - Every forced reap goes through `end_children()`: second `exit`, `_endall` and main's cleanup. `end_children()` checks JSCBAUTH and ends fatally if it is set.
    - The normal reap's check and the prompt check also go through `proc_fatal()`. So inside `shell()` main's try() no longer turns them into a normal end with `fs_close()`.
    - `fatal_end()` also reads the bit after its own `ose_end_all`.
    - Guest: PROCT's new `AUTH` mode sets JSCBAUTH through SVC 244 with the lab user's own grant. This is ADR 0009's accepted exposure; PROCT links the existing `omvsauth.c`, and no authorized code is new.
    - `e_forced_reap_auth_fatal`: the child showed `JSCBAUTH=1`; the second exit gave "omvs: SECURITY: JSCBAUTH was set when the processes were ended.", a fatal end and no normal exit. `e_jscb_clear_after`: (0, 4) at READY.
  - **R203-15:** `p_attention` now requires the "omvs: attention during wait ignored" line.
  - **R203-16:** the run log prints each CHECK row twice, and the earlier "58" counted both copies. The card, status and design note now say 29 for run -141. `result.json` records `required_count` and `passed_count`.
  - **Evidence:**
    - Guest `sh tests/guest/process/run.sh`, run `20261210T085502Z-798`: RC 0, `ok=True`, `required_count` 34, `passed_count` 34, hercules rc 0. Deviation `p_abend_outside` reported as accepted (option a).
    - Run `20261210T084059Z-1668` before it failed only `e_forced_reap_auth_fatal`, on the oracle: the child's TPUT lines reached the screen only after the second `exit`, and the check read the earlier screen. The shell's behaviour in that run was the expected one, and the oracle now reads both screens.
    - M1 `sh tests/guest/omvs/run.sh`, run `20261210T090833Z-1168`: RC 0, `ok=True`.
    - Host `python -m unittest discover -s tests/host -p "test_*.py"`: RC 0, 390 OK.
    - `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
  - **For the reviewer:**
    - Messages on the fatal paths appear twice: once from the ABEND caught inside `shell()`, once at main level.
    - The prompt check now ends through `proc_fatal()`, which is stronger than before.
    - PROCT `AUTH` exercises the user's own grant from a test module.
- **Phase 2 (2026-12-09, coordinator; stopped for a human decision before review).** Range `806a20f..` this commit, on `task/OSE-203-m2-spawn-wait-exit`.
  - **Code:**
    - `src/process/`: the pure parts `prargv.c`, `prenv.c`, `prbind.c`, `prstat.c` and `prtab.c`, and the MVS part `prspawn.c`.
    - `src/omvs/`: `&`, `wait`, `$!`, the window rule, `exit` with children, and the absorbed attention after `wait`. `omvsexec.c` is split into `ext_prepare`/`ext_unload`; the test registry adds `proct`/`procu`.
    - Test modules `tests/guest/process/`: PROCT/PROCU, LDRCT, and the foreign CTHREAD.
    - No new authorized code, SVC or APF change.
  - **Guest:** run `20261209T231227Z-141` (`sh tests/guest/process/run.sh`), RC 0, `ok=True`, 29 required checks (corrected in rework r5, R203-16; the log printed each CHECK row twice), hercules rc 0. Evidence: `artifacts/evidence/ose-203/guest/runs/20261209T231227Z-141/run/`.
    - **H-C3 gate (collision, positive, address hook, latch): holds, so spawn is open.**
    - H-C5 oracle and its calibration: hold. H-C4 diagnostic: as designed.
    - Acceptance 4 and 5, the end-status rows (0/7, U0042, S0C4, `try()` failure, S13E), 49/50 argv, the literal `envp`/`cwd` test, a file built-in refused, the same module refused, `exit` refused once then ending the child, JSCBAUTH clear at READY, 20 distinct pids.
    - Results in the design note, "Phase 2 findings".
  - **Acceptance 6:** M1 suite `sh tests/guest/omvs/run.sh`, run `20261209T232421Z-854`, RC 0, `ok=True`.
  - **Acceptance 7:** `python -m unittest discover -s tests/host -p "test_*.py"`: RC 0, 387 tests OK, rerun on 2026-12-10 on the final code (`77ada32` code, unchanged since). `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
  - **Deviation (human decision): an ABEND in the child outside `try()` ends the shell.** Design §5 expected status from the ECB and the shell continuing. In three runs (`20261209T224140Z-131`, `-987`, `-141`, test hook 2), the shell's next terminal input ended it with "ENDED DUE TO ERROR+", and the TSO session did not answer a `CALL` until LOGOFF.
    - Probable mechanism (hypothesis): the TMP's ESTAI extends to the child (GC28-0683-3).
    - The window is libc370's driver code around the call: `@@CRTSET` (ABEND 801 when out of storage) and `@@CTEXIT`/`@@CRTRES`.
    - JSCBAUTH is clear whenever a child exists, so the step is not left authorized.
    - Options:
      - (a) accept it as a known limit of the prototype and record it in ADR 0013;
      - (b) a design change: OSE's own ATTACH of `CTHREAD` with an ESTAI. This needs a phase 1-style review, and it would also enable H-R1.
    - The guest driver reports this under DEVIATIONS, outside `ok`.
  - **Changed behaviour (R203-4):** an attention during `wait` stays pending in TSO, and the next TGET returns RC 8 at once. The shell now absorbs RC 8 from the first TGET after a `wait`. Cost: a PA1 at exactly that prompt needs a second press.
  - **Not yet tested:**
    - H-I1: concurrent TGET.
    - The SA03 row: a module returning with subtasks attached.
    - H-R1: needs OSE's own ATTACH.
    - H-A1: rule 1 opens no window while a child exists, and the refusal is tested; a test would need a hook that breaks rule 1.
  - **Next action:** independent high review of phase 2. Review is required because the shell is an APF-authorized, privileged context. The human decided the deviation on 2026-12-10 (option a; tests deferred; see above).
- **Rework r3 (2026-12-09, coordinator; review request r4).** Range `ce3613a..` this commit: documents only. The human's 2026-12-08 decision to continue rework stands; this is the third phase-1 review round, so the human again decides after r4.
  - **R203-10:** §1 step 4 now states the refusal's exact side effects: no LOAD, slot allocation or ATTACH ever; with IDENTIFY RC 0 the shell's own minor `CTHREAD` CDE has been added and stays until OMVS ends, unused by OSE because of the latch. The "has already done nothing" and "no side effect" wording is narrowed in the note (§1, §3) and ADR 0013. Host tests (step 5) assert each transition through stubs: latch, `_status`, zero LOAD/allocation/ATTACH calls, the added CDE for RC 0, and no second IDENTIFY.
  - **R203-11:** the positive H-C3 test's oracle is now the child's PRB `RBCDE1`, read by the test build's thread function from `TCBRBP` (`IKJRB.macro:154-155, 302-317`, `IKJTCB.macro:88`). The supervisor builds the PRB, so the value identifies the CDE ATTACH selected regardless of which driver code ran. Which CDE (minor or major) it holds is hypothesis H-C5. A calibration run in the collision setup, with the gate bypassed once by a test hook, must show the foreign CDE; if both runs match, there is no oracle and spawn stays closed. PPA/GRT are no longer the oracle. The H-C4 saved-R15 value is recorded but kept separate, and neither is a gate.
  - Checks: `python scripts/check_repo.py` and `git diff --check` (results in the commit's status entry). No code; host suite not rerun (documents only).
- **Rework r2 (2026-12-08, coordinator; review request r3).** After review r2's escalation the human chose, on 2026-12-08, to continue with rework r2 under the coordinator's proposed rules (RC 4 only; collision check the sole gate; explicit `envp`/`cwd` copied with `cwd` winning). Range `a2d1055..` this commit: documents only.
  - **R203-6:** IDENTIFY printed p. 151 is cited as PDF [169] in the design note, ADR 0013 and the r1 handoff below.
  - **R203-7:** only IDENTIFY RC 4 passes. RC 0, 8, X'14' or anything else, or any CDE mismatch, refuses with `EACCES` and latches spawn closed for the shell session. Summary, algorithm (§1 steps 1–4), ADR 0013, `_status` text and the tests (collision, positive, address, latch; host decision table for RC 0/4/8/X'14') now agree.
  - **R203-8:** the "second line" claim is removed. The note now states why a foreign driver cannot be stopped after the ATTACH (`CTHDTASK` carries the function and arguments, `thread.h:81-94`, `@@ctcrtx.c:46-52, 92-99`). H-C4 is a diagnostic only; the pre-ATTACH check is the sole gate and its tests fail closed.
  - **R203-9:** `ose_spawn` serializes the caller's `envp` and `cwd` with a new pure-C `ose_envblk_build` (same OSE-104 layout). Rules: split at the first `=`; names as `sh_env_valid`; values ≤ 200; missing `=` or duplicate name `EINVAL`; > 64 variables or > 8192 bytes `E2BIG`; `cwd` absolute, ≤ 200, always replaces `PWD` in place or is appended; null `envp` is empty, null `cwd` adds nothing. All inputs are validated before any side effect. The shell builds `envp` from its table; `sh_env_block` is not used for children. Host tests listed; the guest test passes literal `envp`/`cwd` arrays through `ose_spawn` for two concurrent children.
  - Checks: `python scripts/check_repo.py` and `git diff --check` (results in the commit's status entry). No code; host suite not rerun (documents only).
- **Rework r1 (2026-12-07, coordinator; review request r2).** Range `31914c4..` this commit: documents only.
  - **R203-1 (CTHREAD binding):**
    - New pre-ATTACH check (§1): the shell's own `IDENTIFY EP=CTHREAD,ENTRY=V(CTHREAD)` must return 4, and the job pack queues must hold exactly one `CTHREAD` CDE, minor, with `CDENTPT` = `V(CTHREAD)` and its major CDE being the shell's module. Otherwise spawn is refused with `EACCES` and nothing is attached.
    - Sources: GC28-0683-3 p. 24 [36] (JPA searched first for `EP=` without a DCB, available to every task of the job step); pp. 151-152 [169-170] (IDENTIFY makes the entry reentrant; RC 4, 8 and X'14'); `@@crt0.asm:171-186` (RC ignored).
    - The thread function also compares its driver's entry address with `V(CTHREAD)` (H-C4), and `epa` lives only in the shell's slot.
    - H-C3 and H-C4 are hypotheses, and **the collision test is a phase 2 gate**: failure applies the escalation trigger. The overclaims ("binding is not in question", "fetches nothing") are removed; the register row is now "selected, on condition".
  - **R203-2 (status channel):** a per-slot request object (`rc` from `__call`, `try_rc`, `done`), as M1's `CALLREQ`. The thread function always returns 0, so a nonzero ECB code means the task itself ended abnormally (it wins, e.g. SA03 after a normal return with grandchildren). Otherwise the result comes from the request object. Guest tests for exit 0 and 7, U0042, S0C4, `try()` failure, an ABEND outside `try()`, and S13E.
  - **R203-3 (argv count):** at most 49 words (`@@start.c:44, 215-235`), `E2BIG` beyond; host tests 49/50 and 50 one-letter words in 100 characters.
  - **R203-4 (attention):** `wait` blocks on `WAIT 1,ECBLIST=` until a child ends. Attention is absorbed (`omvsterm.c:16-29`), as for an M1 foreground command. No attention exit is proposed (R101-2). Guest test added.
  - **R203-5 (per-child storage):** each slot owns its PARM, plist, 8192-byte environment block (`sh_env_block`) and request object. All are filled before the ATTACH, untouched until REAPED, then freed; about 67 KiB for 8 slots. Guest test: two concurrent children with distinct argv and environments, across an `export` (test-only waiting module).
  - ADR 0013 updated to match. Checks: `python scripts/check_repo.py` RC 0, `git diff --check` RC 0. No code; host suite not rerun (documents only; r1 ran 383 OK).
- **Phase 1 handoff (2026-12-07, coordinator; review request r1).** Range `72907bd..` this commit: documents only, no code, no guest.
- Changed files / commits: new `docs/research/2026-12-07-process-prototype-design.md` (design note) and `docs/adr/0013-process-prototype-spawn-wait-exit.md` (Proposed); rows in `docs/research/README.md`, `docs/adr/README.md` and `docs/research/reuse-candidates.md`; this card; `docs/status.md`; `tasks/usage.jsonl`.
- **Design in brief:**
  - **Creation:** OSE-103 steps 1-4 on the shell's task, then libc370 `cthread_create_ex` (ATTACH of the in-storage IDENTIFYed `CTHREAD`), whose thread function calls the verified entry point in `try()`. ATTACH `DE=` was rejected: GC28-0683-3 pp. 91, 95 show the program manager chooses and fetches the copy under the new subtask, after ATTACH returns, so it cannot be checked first.
  - **Authorization (acceptance 2; for the human):** APF is per job step (GC28-0628-3 p. 23), so a concurrent child is authorized during any SVC 244 window, and its fetches risk S306. Rule: no window while any child is unreaped. File built-ins are refused while children exist, UFSD is closed only after all are reaped, and JSCBAUTH is checked before spawn, after reap, at prompt and before READY. A child setting JSCBAUTH with the user's own grant remains ADR 0009's accepted exposure.
  - **Interface:** spawn/waitpid/wait_info. argv as an EXEC PARM through libc370's tokenizer; terminal descriptors only.
  - **Table:** 8 slots, pids never reused, NEW/RUNNING/EXITED/REAPED, one instance per module.
  - **Orphans:** `exit` refused once, then children are ended (S13E) and reaped.
  - **Cleanup:** from EXP-004, with the 24-280 KiB abnormal-end residue counted and spawn refused below a free-storage threshold; `SZERO=NO` (H-R1) to be measured.
- Commands run, RC, evidence paths: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. Sources read: `src/omvs/`, `src/libose/`, libc370 `fcde4e88` (thread, crt), maclib370 `ATTACH`, GC28-0628-3 and GC28-0683-3 (the copies hashed in the OSE-206 note).
- Tests not run and why: no code changed. The host suite passed 383 on main at `efe46c9` today. Guest hypotheses H-C1, H-C2, H-A1, H-I1, H-R1 belong to phase 2.
- Decisions / ADRs: ADR 0013 Proposed. The human decides the authorization rule (acceptance 2) and approves phase 2 in writing on this card (acceptance 3).
- Known defects / blockers: none. Limits by design: one instance per module name, no child file access, PARM ≤ 100 characters, no argv[0].
- Next action: independent high review r1. For the reviewer: does every mechanism claim cite a pinned source or carry a hypothesis label with its test (acceptance 1)? Is the ATTACH `DE=` rejection right, and does the cthread route really fetch nothing from a library? Is the authorization analysis complete (anything a child can reach during a window that the rule misses)?
- Usage/cost if available: not recorded (`tasks/usage.jsonl`).

## Independent review and gate result

### Review r1 — 2026-12-07 (`review/OSE-203-r1`)

Reviewed `72907bd..7868dac` at the high tier. **Changes requested. Phase 2 must remain closed: the authorization-window rule is a reasonable lab restriction for the human to decide, but the creation binding, completion-status path and concurrent interface are not yet specified strongly enough to implement.**

- **R203-1 (P1/high), `docs/research/2026-12-07-process-prototype-design.md:11,37-43`: the design has not established that `ATTACH EP=CTHREAD` can run only the shell's own driver.** Pinned libc370 `@@crt0.asm:171-184` deliberately ignores `IDENTIFY`'s return code; its own comment names RC 4 (the name already exists) and RC 20 (another module in the task identified its copy). The IBM ATTACH page says an entry name may come from IDENTIFY, but also that a load module is brought in when no usable copy is available, and ATTACH's program-manager work occurs under the child. EXP-001's 977 successful attaches does not prove which CDE/address was selected or that no library search occurred. Therefore “binding is not in question”, “fetches nothing from a library” and ADR 0013's unconditional OSE-103 guarantee are too strong. Define and source a pre-ATTACH check that the CTHREAD CDE resolves to the expected linked entry (including collision/failure behavior), or label the binding as a hypothesis and make the negative collision/library test a phase-2 gate. If no pre-run binding can be demonstrated, the card's escalation trigger applies.
- **R203-2 (P1/high), `docs/research/2026-12-07-process-prototype-design.md:39-40,82-94,133-140`: direct `try(__call(epa, plist))` cannot produce the promised separate exit and ABEND statuses.** Pinned libc370 `@@@try.c:129-139` explicitly zeros R15 after a normal call, so `try()` returns 0 on every normal completion and an encoded completion code only on its recovery path. Current `omvsexec.c:235-283` preserves the module RC in a request object and uses a wrapper that returns 0 to `try()`. The proposed direct call loses a nonzero normal exit code, and the termecb then records only the thread function's normal end after a caught ABEND. Specify the equivalent per-slot side channel (normal RC, ABEND code and recovery failure) and tests that distinguish a nonzero normal return from S/U completion codes.
- **R203-3 (P2), `docs/research/2026-12-07-process-prototype-design.md:85-88,173`: argv can be silently truncated even when its encoded PARM is within 100 characters.** Pinned `@@start.c:215-235` stops when `x == MAXPARMS` (50), which permits only 49 supplied words after libc370 creates `argv[0]`; a 100-character PARM can contain more. Add an argument-count check and boundary tests (49 accepted, 50 rejected) instead of relying only on the byte limit.
- **R203-4 (P2), `docs/research/2026-12-07-process-prototype-design.md:81,97,121`: “attention during wait returns to the prompt” has no mechanism in the reviewed design.** Current `omvsterm.c:16-29,88-139` installs a do-nothing STAX exit and learns of attention only when a blocking TGET returns RC 8; attention while the shell is not in TGET is explicitly absorbed. A wait on child ECBs therefore cannot observe it. Specify a pinned/observed wait-any and attention-wakeup design, name any additional OMVS file it changes, and gate it with a guest test; otherwise document that `wait` remains blocked until a child ends.
- **R203-5 (P2), `docs/research/2026-12-07-process-prototype-design.md:78-91,101-117`: the lifetime and ownership of concurrent arguments are incomplete.** M1 uses shared `g_parm`, `g_plist` and `g_envblk`; the proposed table lists a PARM but no per-slot parameter list or environment block. After a background spawn returns, the next command/export can overwrite shared storage before or while the child startup reads it. Define immutable per-slot PARM/plist/environment storage, its size/validation and the point at which it may be freed, and test two concurrent children with distinct argv/environment values.

The authorization analysis itself checks out against the rendered IBM pages: JSCBAUTH is a job-step authorization bit, the default attached task uses the present JSCB, and MODESET is available to APF-authorized callers. The “no SVC 244 window while any child is unreaped” rule prevents the shell's deliberate window from overlapping a child, while correctly preserving ADR 0009's separate accepted exposure that the lab user can set JSCBAUTH. ATTACH `DE=` is also correctly rejected as a way to perform the OSE-103 check before child execution. The remaining process-table, cleanup, `SZERO` and single-user limitations are appropriately labelled observed, proposed or hypothetical.

Checks: `git diff --check 72907bd..7868dac`, `python scripts/check_repo.py` and the full host suite returned 0; the suite ran 383 tests, all OK (16 skipped). The first restricted-sandbox suite attempt was invalid because Windows denied MSYS named-object creation and is not counted; the outside-sandbox repeat is the reported result. The changed-file password-value scan found no value (one diff-context line names `ASXBPSWD`). No guest, lease, authorized execution, merge or push.

### Review r2 — 2026-12-07 (`review/OSE-203-r2`)

Focused re-review of `31914c4..c098d8d` at the high tier. **Changes requested. R203-2, R203-3 and R203-4 are closed; R203-1 and R203-5 remain open, so phase 2 remains closed. This is the second failed phase-1 review and is escalated to the human under the card's explicit rule.**

- **R203-6 (P3), `docs/research/2026-12-07-process-prototype-design.md:52` and this card's rework handoff: the IDENTIFY page locator is wrong.** Printed p. 151 is PDF page 169, not 168; PDF page 168 is printed p. 150 (the end of GETMAIN). Printed p. 152/PDF 170 is correct. Correct both occurrences.
- **R203-7 (P2), `docs/research/2026-12-07-process-prototype-design.md:14,54-56`, ADR 0013:25 and this card:70: the binding gate gives contradictory treatment to IDENTIFY RC 0.** The summary, Proposed ADR and handoff say the explicit IDENTIFY “must return 4” and otherwise spawn is refused. The detailed algorithm says RC 0 is accepted with a warning after adding the missing entry. The rendered manual supports both RC meanings, but the design must choose one rule and make the ADR, summary, algorithm, status/error result and collision tests agree. If RC 0 is accepted, the CDE validation must be stated as applying after that successful add as well.
- **R203-8 (P2), `docs/research/2026-12-07-process-prototype-design.md:15,61`: the claimed second binding line is not valid.** A foreign CTHREAD driver is not prevented from finding or calling the shell's thread function: pinned `cthread_create_ex` stores `func`, `arg1` and `arg2` in `CTHDTASK` (`thread.h:81-94`, `@@ctcrtx.c:46-52`), then ATTACH passes that task address in R1 (`@@ctcrtx.c:92-99`); the foreign entry selected by MVS receives it. In this single-address-space lab it can also read all slot storage, as the note itself acknowledges. H-C4 can diagnose the expected driver's saved R15 when the expected driver cooperates, but it is not a fallback guarantee against a foreign driver, which controls whether/how the thread function is called. Remove that guarantee and describe H-C4 as diagnostic defense only; the pre-ATTACH collision check must remain the sole gate and its negative test must fail closed.
- **R203-9 (P2), `docs/research/2026-12-07-process-prototype-design.md:102-122` and ADR 0013:29-34: the explicit `envp` and `cwd` inputs still have no defined serialization semantics.** The API accepts both, but the storage design says the slot is filled by `sh_env_block`, which serializes the shell's global environment and ignores the supplied `envp`; “cwd is passed as PWD” does not say whether it inserts or overrides PWD, or what happens if `envp` already contains it. Define validation, limits, duplicate/PWD precedence and error results for copying the supplied inputs into the immutable slot, or change the API to an explicit shell-environment snapshot. The phase-2 test must pass values through these API inputs, not prove only that two snapshots of shell globals differ.

R203-2 now correctly preserves normal RC, caught ABEND and recovery failure in a per-slot request object and lets a nonzero task-end ECB override it. R203-3 rejects more than 49 transmitted words and names boundary tests. R203-4 accurately adopts the existing M1 limitation: the do-nothing STAX exit absorbs attention outside TGET, so wait remains blocked. R203-5's allocation lifetime is now safe in outline, but its input contract remains open as R203-9. The IBM JPA search order and IDENTIFY RC meanings otherwise match the rendered pages, and the conditional collision gate is the right direction for R203-1.

Checks: `python scripts/check_repo.py`, `git diff --check 31914c4..c098d8d` and the changed-file password-value scan returned 0. The host suite was not repeated because this focused range changes documents only; r1 ran the identical code with 383 OK (16 skipped). No guest, lease, authorized execution, mutation, merge or push.

### Review r3 — 2026-12-09 (`review/OSE-203-r3`)

Focused re-review of `a2d1055..f8c7ceb` at the high tier. **Changes requested. R203-6 through R203-9 are corrected in the normative design, and R203-5 is closed, but the sole CTHREAD binding gate still has an inaccurate side-effect contract and an invalid positive-test oracle. Phase 2 remains closed pending the human's decision after rework.**

- **R203-10 (P2), `docs/research/2026-12-07-process-prototype-design.md:55-60,129` and ADR 0013:35: an IDENTIFY RC 0 refusal is not side-effect free.** The design correctly states at line 57 that RC 0 means this explicit IDENTIFY added the shell's minor CDE. It then says at line 60 that a refused spawn "has already done nothing", while line 129 and the ADR broadly say validation/refusal occurs before any side effect. The latch makes the added CDE harmless to later OSE spawns, but the binding state has changed and remains until the shell module is removed. State that RC 0 may add the CDE while still doing no LOAD, slot allocation or ATTACH; make the host/latch test assert that exact transition instead of relying on a no-mutation refusal contract.
- **R203-11 (P2), `docs/research/2026-12-07-process-prototype-design.md:62-69,226`: the positive H-C3 oracle does not establish which CTHREAD driver ATTACH selected.** The proposed child's PPA/GRT establishes the target module's runtime, not the identity of the driver that invoked the thread function. As R203-8 now correctly explains, a foreign driver receives the same `CTHDTASK` function and arguments and can produce the same child result. Bind the positive test directly to entry into the expected driver—for example, a test-build marker/counter in that driver—or require and record the saved-R15 H-C4 observation on the normal path. Keep that diagnostic distinct from the fail-closed pre-ATTACH gate. The collision, address and latch cases do not replace a valid positive oracle.

R203-6's printed/PDF page pair is now correct. R203-7 consistently requires RC 4 and latches every other result closed. R203-8 removes the false second guarantee and accurately limits H-C4 to diagnosis. R203-9 defines the caller-owned `envp`/`cwd` format, limits, precedence, lifetime and direct API tests sufficiently to close R203-5. The authorization rule, status channel, argv limit and attention behavior remain unchanged from the accepted portions of r2.

Checks: `python scripts/check_repo.py`, `git diff --check a2d1055..f8c7ceb` and the changed-file password-value scan returned 0. The host suite was not repeated because the focused range changes documents only; r1's identical-code result remains 383 OK (16 skipped). No guest, lease, authorized execution, mutation, merge or push.

### Review r4 — 2026-12-09 (`review/OSE-203-r4`)

Focused re-review of `ce3613a..e414c99` at the high tier. **VERIFIED. R203-10 and R203-11 are closed; phase 1 has the required independent high review. Phase 2 remains closed until the human explicitly approves the proposed ADR and authorization rule.**

- **R203-10 closed.** The design now distinguishes input-validation side effects from the binding operation and states the exact RC 0 mutation: IDENTIFY adds the shell's minor `CTHREAD` CDE, but no LOAD, slot allocation or ATTACH occurs, and the session latch prevents an OSE retry from using it. The proposed stubbed decision tests assert the latch, diagnostic, zero downstream calls, the RC 0 CDE addition and the no-second-IDENTIFY retry.
- **R203-11 closed.** The child's PPA/GRT is no longer treated as driver evidence. The test-only oracle reads the current PRB's `RBCDE1` through `TCBRBP`; pinned `IKJTCB.macro:88` names that pointer, `IKJRB.macro:154-155,302-317` defines the PRB type and CDE field, and pinned libc370 `@@crt0.asm:131-140` independently uses the same path to obtain the executing program name. The design does not overclaim the unresolved ATTACH/minor-entry case: H-C5 requires the normal and deliberately bypassed collision runs to produce discriminating shell/foreign CDE values, permits whichever minor-or-major form phase 2 observes, and leaves spawn closed if the oracle is zero, ambiguous or equal. H-C4 remains separately diagnostic, not a gate.

Checks: `python scripts/check_repo.py`, `git diff --check ce3613a..e414c99` and the changed-file password-value scan returned 0. The host suite was not repeated because this focused range changes documents only; r1's identical-code result remains 383 OK (16 skipped). No guest, lease, authorized execution, mutation, merge or push.

### Review r5 — 2026-12-10 (`review/OSE-203-r5`)

Independent high-tier review of phase 2, range `806a20f..cf5704a`: **changes requested. Phase 2 is not verified.** The successful guest path supports the observed H-C3/H-C5, process, attention and M1 results, but the sole binding gate implements less than the reviewed design and the forced-end path can publish completion and reopen authorization without proving the child ended.

- **R203-12 (P1/high), `src/process/prspawn.c:148-164`: the sole binding gate does not establish that the CTHREAD minor belongs to the shell's own job-pack module.** `walk_queue` accepts any major CDE whose eight-byte name is `OMVS` or `OMVST`; it neither requires the major's `CDJPA` bit nor binds that pointer to the shell's actual major CDE, although reviewed design §1 step 2 requires both. It also stops silently after 4096 links, so a truncated or cyclic walk can still report exactly one match. A same-named foreign/non-JPA major or an unseen later collision can therefore pass the only pre-ATTACH gate. Compare against the actual shell major CDE, require `CDJPA`, and fail closed on traversal exhaustion/cycles; extend the pure decision input and negative tests accordingly.
- **R203-13 (P1/high), `src/process/prspawn.c:459-489` and `src/omvs/omvs.c:776-779`: `ose_end_all` ignores whether raw DETACH succeeded, then fabricates S13E and reaps/frees the child unconditionally.** The pinned libc370 contract records DETACH return values 0/4/8 (`include/mvs/thread.h:102-105`), but this path stores `rc` only for diagnostics, clears `task->tcb`, synthesizes a posted X'13E000' ECB, and frees every resulting slot. A failed DETACH can therefore leave a live task using freed `CTHDTASK`/stack storage while `ose_children()` reports zero; main then proceeds to `fs_close()`, which can open the SVC 244 window. Keep the child accounted until DETACH and actual task termination are proven, and fail fatally without opening authorization if that cannot be established. Add a nonzero-DETACH regression seam; the saved `p_s13e` oracle does not assert DETACH RC and can pass on the synthesized completion.
- **R203-14 (P1/high), `src/omvs/omvs.c:262-276,706-716,771-779`: forced reaps omit the approved JSCBAUTH check.** Normal `wait` calls `report_end`, which checks `auth_jscb()` after the reap (`:425-441`). Both the second-`exit` path and main's recovery/attention cleanup call `ose_end_all()` directly and do not check the bit before continuing; normal main can next call `fs_close()`. This does not implement the approved rule “after every reap ... if it is set, the shell ends fatally,” and a child using the lab user's own SVC 244 grant can leave the state set on precisely these paths. Check immediately after every forced reap before any close/window, and add an authorized test hook that proves the shell takes the fatal path.
- **R203-15 (P2), `tests/guest/process/process_guest.py:290-305`: the required attention check does not require the behavior it names.** `p_attn_drained` records the explicit `omvs: attention during wait ignored` observation, but `p_attention` requires only that the child ended and the shell answered a later marker. The test therefore passes if PA1 is lost rather than pending and deliberately absorbed. Make the drained observation part of the required oracle. The saved run does contain the message, so the run-specific finding in the design note is supported.
- **R203-16 (P2), this card:81 and `docs/research/2026-12-07-process-prototype-design.md:251-252`: the evidence does not contain 58 required checks.** The run's `result.json` has 30 check keys: 29 entries in `REQUIRED` plus the one declared deviation, `p_abend_outside`; `summary.txt` prints those 29 required `CHECK` rows. Correct the count and record it directly in future result JSON rather than doubling or inferring it.

The remaining requested checks are satisfactory. The latch itself refuses retries without another IDENTIFY. Input validation, the registry/load boundary and the pre-spawn JSCBAUTH check precede allocation/ATTACH. File built-ins refuse while a child is recorded; normal reaps check JSCBAUTH; prompts and final `finish()` check/clear it. The code's post-wait pending-attention handling matches the observation in run `20261209T231227Z-141`. That run is `ok=True`, has no required failure, records distinct normal/foreign RBCDE values and clean shutdown; its declared outside-`try()` deviation is not hidden. M1 run `20261209T232421Z-854` is `ok=True` with clean shutdown.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 806a20f..cf5704a` RC 0; full host suite RC 0, 387 OK (16 skipped), run outside the Windows sandbox after a sandboxed focused attempt failed to launch the compiler with WinError 623 and was discarded; changed-range password-value scan found no value (one comment says that passwords are redacted). Saved guest evidence was inspected but no guest was rerun because the failure paths above are not exercised by the existing driver. No lease, guest mutation, authorized execution, merge or push.

### Review r6 — 2026-12-10 (`review/OSE-203-r6`)

Focused high-tier re-review of `6da7a3c..15d5126`: **changes requested. R203-12, R203-14, R203-15 and R203-16 are closed, and R203-13's production cleanup is now fail-closed, but its claimed DETACH-failure regression is not a documented MVS outcome. Phase 2 remains unverified.** This is the second failed phase-2 review and is escalated to the human under the card's rule.

- **R203-17 (P2/high), `src/process/prspawn.c:503-510`, `tests/guest/process/process_guest.py:451-470`, and this card's rework-r5 R203-13 handoff: hook 5 calls RC 4 a failed DETACH that did nothing, but the pinned DETACH manual says the opposite.** GC28-0683-3 printed p. 113/PDF 125 gives only RC 00, successful completion, and RC 04, an incomplete subtask detached with `STAE=YES` and DETACH processing successfully completed. OSE issues `DETACH` with the default `STAE=NO`, so RC 4 is not a documented outcome of this invocation; if it were returned after a future `STAE=YES` change, the task would already be gone. The r5 review relied on libc370's broader wrapper comment rather than this direct manual table; the manual resolves that ambiguity. The production sequence is conservative and now safe by inspection: it sets `forced` before SVC 62, publishes/reaps only after RC 0, and a caught SVC ABEND reaches main with the child still accounted and cannot reach `fs_close`. But run `20261210T085502Z-798` proves only the synthetic hook branch, not the actual SVC-failure/recovery path it claims. Replace the RC-4 fiction with an explicitly synthetic pre-SVC failure value and narrow the claim, or preferably make the test hook ABEND at the SVC seam after `forced` is set and prove the outer recovery also ends fatally before `fs_close`; correct the code, test and handoff wording.

R203-12 is closed: `pr_bshell` requires a non-minor OMVS/OMVST CDE with `CDJPA`, `CDXLE`, one extent containing `V(CTHREAD)`, the minor's major pointer must equal that unique CDE, and an incomplete bounded walk refuses first. Host boundary/negative cases and the guest's distinct shell-major value support it. R203-14 is closed: normal and forced reaps route a set JSCBAUTH bit to `proc_fatal`, `g_proc_fatal` keeps main from `fs_close`, and the saved AUTH-child run shows the fatal end and clear state at READY. R203-15 now requires `p_attn_drained`. R203-16 records 34/34 in the new result and correctly describes the old run as 29 required checks plus one deviation. The saved process run is otherwise internally consistent and clean; M1 run `20261210T090833Z-1168` is `ok=True`.

Checks: focused `python -I -m unittest discover -s tests/host -p test_process.py` RC 0, 7 OK; full host suite RC 0, 390 OK (16 skipped); `python scripts/check_repo.py` RC 0; `git diff --check 6da7a3c..15d5126` RC 0; changed-range password-value scan found no match. Pinned GC28-0683-3 PDF pages 124-125 and its extracted text were read directly. Saved guest evidence was inspected; no guest was rerun because the remaining issue is the calibration of the synthetic failure seam. No lease, guest mutation, authorized execution, merge or push.

### Review r7 — 2026-12-10 (`review/OSE-203-r7`)

Focused high-tier re-review of `b378b94..57e78c7`: **VERIFIED. R203-17 is closed; phase 2 now has the required independent high review.** Hook 5 no longer invents an MVS return code. It ABENDs U3907 after `m->forced` is set and immediately before the raw DETACH, accurately exercising the recovery state that matters without claiming an observed SVC 62 failure. The source-order regression pins `forced`, hook, ABEND and DETACH in that order and rejects a fabricated nonzero `detach_rc` assignment.

Saved guest run `20261210T105213Z-488` supports the complete path: the second `exit` drives U3907; main's `try(shell)` reports recovery; the child remains recorded because no DETACH ran; main's `end_children()` sees the already-forced slot, refuses to reissue DETACH and calls the fatal path; the shell reaches READY only as `ENDED DUE TO ERROR`, with no normal `omvs: ended` or `omvs: exit`, and JSCBAUTH is clear at FATAL and READY. The 34/34 result, accepted outside-`try()` deviation and clean shutdown are internally consistent. Production code outside `OMVS_TEST_HOOKS` is unchanged from the r6-reviewed fail-closed implementation, so the M1 repeat was not required.

Checks: focused `python -I -m unittest discover -s tests/host -p test_process.py` RC 0, 8 OK; full host suite RC 0, 391 OK (16 skipped); `python scripts/check_repo.py` RC 0; `git diff --check b378b94..57e78c7` RC 0; changed-range password-value scan found no match. Saved guest evidence was inspected; no guest was rerun. No lease, guest mutation, authorized execution, merge or push. The human retains merge/release ownership and the previously accepted/deferred H-I1, SA03, H-R1 and H-A1 limits remain unchanged.
