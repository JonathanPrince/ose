# 0013 — Process prototype: spawn, wait and exit as subtasks of the lab shell (PM-C)
Status: Accepted (2026-12-09, the human maintainer, after independent high review r4 VERIFIED at `c379235`)
Date: 2026-12-07
Deciders: the human maintainer (phase 2 approval, OSE-203); independent high review first
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- ADR 0009 directs M2 to PM-C: one user's TSO address space, a subtask per process, **single-user lab only**. Spec §5 asks for spawn, wait and exit. Design note: `docs/research/2026-12-07-process-prototype-design.md` (OSE-203 phase 1).
- **OSE-103 guarantee:** the shell runs only the copy it fetched from the OSE library, bound by `LOAD DE=,DCB=` and a CDE check before the call (`src/omvs/omvsexec.c`; observed, guest test `_swap`).
- **ATTACH cannot keep that guarantee by itself** (documented): ATTACH `DE=` exists (`maclib370 ATTACH.macro:6, 45-46`), but it reuses any "usable copy" in storage, and its program manager processing runs "under the new subtask, after control has been returned to the originating task" (GC28-0683-3 pp. 91, 95). The shell could only check the copy after the child had started.
- **libc370's thread driver** `CTHREAD` is IDENTIFYed inside each program's own module, with the return code ignored, and ATTACHed by that name without a DCB (`@@crt0.asm:171-186`, `@@ctcrtx.c:84-102`; documented). It ran 977 subtasks in EXP-001 (observed, OSE-201; that run is invalid by its storage rule).
- **ATTACH `EP=` without a DCB** searches the job pack area first, and an identified entry is reentrant, so usable. IDENTIFY returns 4 when that name and address already exist, and 8 or X'14' when another copy holds the name (GC28-0683-3 p. 24 [36], pp. 151-152 [169-170]; documented). A `CTHREAD` already in the job pack area before the shell started would therefore be run instead of the shell's driver.
- **`try()` returns 0 on every normal completion** (`@@@try.c:129-139`; documented), so a module's return code needs its own channel.
- **APF authorization is per job step** (GC28-0628-3 p. 23: "as part of an APF-authorized job step task (bit JSCBAUTH in the JSCB is 1)"; documented). Under TSO the job step is the session (UD-3). A child running while the shell holds SVC 244 is therefore authorized, and its module fetches risk S306 (same page).
- **EXP-004** (observed, OSE-202):
  - a task that returns with a subtask attached ends S A03, and DETACH of a live task without `STAE=YES` gives S13E;
  - subpool 1, ENQs, DCBs and subtasks were no longer held at the parent's inspection;
  - 24–280 KiB of the shared subpool 0 stayed after each abnormal end.
- **EXP-003** (observed, OSE-201): no storage isolation between tasks (H-3b); a separate module copy and C runtime per program (H-3a, H-3c).
- **EXP-008 Phase A** (documented, OSE-206): no supported per-task key, so PM-A stays single-user.

## Decision
1. **Creation.** A process is a subtask that runs the verified OSE-library copy.
   - The shell performs OSE-103 steps 1–4 on its own task: refuse an existing copy, BLDL, `LOAD DE=,DCB=`, CDE check.
   - **Before every ATTACH** it proves that `CTHREAD` resolves to its own driver: its own `IDENTIFY` must return 4, and the job pack queues must hold exactly one `CTHREAD` CDE, a minor entry of the shell's module at `V(CTHREAD)`. Any other IDENTIFY code, **RC 0 included**, or any CDE mismatch refuses the spawn with `EACCES` and closes spawn for the rest of the shell session. A refusal does no LOAD, slot allocation or ATTACH. Only with RC 0 does it change state: the shell's IDENTIFY has added its own minor `CTHREAD` CDE, which stays until OMVS ends and which no later OSE spawn uses (latched).
   - This check is the **only** binding gate. A foreign driver would receive the thread function and its arguments in R1 (`@@ctcrtx.c:46-52, 92-99`), so nothing after the ATTACH can stop it.
   - It then creates the subtask with libc370 `cthread_create_ex`. The thread function calls the loaded entry point through a per-slot request object inside `try()`. Its driver-address comparison (H-C4) is a diagnostic, not a guarantee.
   - The binding rests on hypothesis H-C3, and **the collision test is a phase 2 gate** that must fail closed. The positive test's oracle is the child's PRB `RBCDE1` (the CDE the supervisor ran, hypothesis H-C5), calibrated against the collision module; the child's PPA/GRT are not an oracle. If a pre-existing `CTHREAD` cannot be shown to make every spawn refuse, spawn stays closed (the card's escalation trigger).
2. **Authorization rule.** The shell opens no SVC 244 window while any child is not reaped. File built-ins are refused while children exist, and the UFSD session is closed only after every child is reaped. JSCBAUTH is checked before every spawn, after every reap, at every prompt and before READY; if it is set, the shell ends its children and ends fatally (M1's `fatal_end`). A child that sets JSCBAUTH itself, with the lab user's own grant, remains the accepted lab exposure of ADR 0009 decision 2.
3. **Interface.** A shell-internal `ose_spawn(pid, path, argv, envp, cwd, fds)`, `ose_waitpid(pid, status, WNOHANG)` and `ose_wait_info`. The child ends by `exit`, `_exit` or a return from `main`.
   - argv is an EXEC PARM split by libc370's own tokenizer, with double quotes and without escapes: at most 100 characters and at most 49 words.
   - Each slot owns its PARM, parameter list, environment block and request object from spawn until it is reaped.
   - Status comes from the ECB when the child task ended abnormally, and otherwise from the request object (return code, caught ABEND, or not run).
   - `wait` blocks until a child ends. Attention is absorbed, as for an M1 foreground command.
   - The environment is the OSE-104 block, serialized from the **caller's** `envp` and `cwd`, not from the shell's table. Names follow the shell's rule, values are at most 200 characters, a missing `=` or a duplicate name is `EINVAL`, and more than 64 variables or 8192 bytes is `E2BIG`. A non-null `cwd` must be absolute and always replaces any `PWD` in `envp`. All inputs are validated before any side effect.
   - Descriptors 0, 1 and 2 are the terminal only.
   - An ABEND appears as `WIFSIGNALED`/`SIGABRT`, with the completion code in `ose_wait_info`.
   - No fork (ADR 0009 decision 4). Only the shell spawns.
4. **Process table.** 8 slots, pids never reused within a shell session, states NEW, RUNNING, EXITED and REAPED. One running instance per module name.
   - **Orphans:** children cannot outlive the shell's task. `exit` with live children is refused once, and a second `exit` ends them (S13E) and reaps them. Shell recovery and the fatal path do the same before closing UFSD and returning to READY.
5. **Cleanup.** Reap = DETACH the ended task, `cthread_delete`, DELETE the module on the shell's task, then check JSCBAUTH. The shell counts abnormal ends and the free private area, reports both, and refuses spawn below a threshold. `ATTACH SZERO=NO` (hypothesis H-R1) is measured in phase 2 before any adoption.
6. **Children have no file access** (libose refuses unauthorized callers). It waits for the M-5 trusted entry (ADRs 0010, 0011).

## Alternatives considered
- **ATTACH `DE=,DCB=` of the module:** rejected. The copy is chosen and fetched under the child, after the ATTACH returns, so it cannot be checked before it runs.
- **Relying on `@@CRT0`'s IDENTIFY alone:** rejected. Its return code is ignored, so a pre-existing `CTHREAD` would be run silently.
- **An attention exit that posts an ECB to interrupt `wait`:** not proposed. It would put shell code into the exit that review R101-2 reduced to `CVTBRET`.
- **ATTACH by name with a task library (`TASKLIB=`):** rejected. It is a search by name, ruled out by OSE-103 review R103-1.
- **Stopping children during an SVC 244 window:** rejected. `STATUS STOP` is restricted, and it risks deadlock on resources the window needs.
- **No concurrency (spawn always waits):** rejected. It does not meet spec §5 or OSE-203 acceptance 5.
- **Giving children UFSD through the shell's authorization:** rejected. It would put child code inside the SVC 244 window (ADR 0012 item 5).

## Consequences (incl. what would make us revisit)
- The M1 property "an external command never runs authorized" carries over to concurrent processes, at the cost of file built-ins being unavailable while children run.
- Single-user lab only: children can read and write the shell's storage and each other's (H-3b), and any child can set JSCBAUTH with the user's grant.
- Each abnormal child end may leave up to 280 KiB of private storage until LOGOFF, unless H-R1 holds.
- Phase 2 must settle hypotheses H-C1–H-C5, H-A1, H-I1 and H-R1 (design note) by guest tests before the prototype is accepted. H-C3's collision test is the only binding gate; H-C4 is diagnostic.
- A runaway child keeps `wait` blocked until the TSO session ends, as in M1.
- Revisit when:
  - the M-5 trusted entry exists (children could get file access without authorization);
  - OSE-204 adds pipes (descriptors other than the terminal);
  - H-R1 or H-C1 fails;
  - PM-B or a launcher is chosen for multi-user (OSE-205, M3).

## Amendment (2026-12-10, the human maintainer, after phase 2 guest runs)
- **Known limit, accepted (option a):** an ABEND in a child outside `try()` ends the shell.
  - Where it can happen: libc370's driver code around the call (`@@CRTSET`, which ABENDs 801 when out of storage, and `@@CTEXIT`/`@@CRTRES`).
  - Observed in guest runs `20261209T224140Z-131`, `20261209T225632Z-987` and `20261209T231227Z-141`: the shell's next terminal input ended it ("ENDED DUE TO ERROR+"), and the TSO session did not answer a `CALL` until LOGOFF.
  - JSCBAUTH is clear whenever a child exists (decision 2), so the step is not left authorized.
  - Decision 3's status-from-the-ECB row holds for S13E; it does not hold for this case.
  - Not chosen: OSE's own ATTACH of `CTHREAD` with an ESTAI (option b). Revisit if this end occurs outside a test hook, or when H-R1 needs OSE's own ATTACH anyway.
- **Attention during `wait`:** TSO keeps the attention pending, and the next TGET returns RC 8. The shell absorbs RC 8 from the first TGET after a `wait`. A PA1 at exactly that prompt needs a second press.
- **Deferred by the human:** the phase 2 tests for H-A1, H-I1, H-R1 and the SA03 row ("neglect the tests for now"). They stay open hypotheses (design note, "Phase 2 findings"), and the consequence above that phase 2 settles them is relaxed accordingly. H-C1–H-C5 were settled in the guest.
