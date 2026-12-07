# Process prototype design: spawn, wait and exit on PM-C (OSE-203 phase 1)

- **Task:** OSE-203 (milestone M2), phase 1: design only, no code. Proposed ADR: `docs/adr/0013-process-prototype-spawn-wait-exit.md`.
- **Scope:** ADR 0009 decision 1, PM-C: one user's TSO address space, a subtask per process. **Single-user lab only.** Every artefact of the prototype says so.
- **Inputs:** spec §3.1, §3.2, §5; ADRs 0009–0012; the execution-model audit; findings of OSE-201 (EXP-001, EXP-003), OSE-202 (EXP-004) and OSE-206 (EXP-008); `src/omvs/`, `src/libose/`.
- **Pins:** maclib370 `e85286a7`, libc370 `fcde4e88`, Hercules `ee86c4de`. IBM GC28-0628-3 (*SPL: Supervisor*, Release 3.8) and GC28-0683-3 (*Supervisor Services and Macro Instructions*), the same copies and sha256 as OSE-206's note. They are cited as printed page [PDF page].
- **Labels:** **documented** (a pinned source or manual says it), **observed** (an OSE run measured it), **hypothesis** (neither; the phase 2 test that settles it is named).

## Summary of the design

1. **Creation** (documented, with one hypothesis): the shell verifies and loads the module exactly as OSE-103 does today, with `LOAD DE=,DCB=` and the CDE check. It then runs that verified entry point on a **new subtask**, through libc370's thread driver: `cthread_create_ex` attaches the in-storage, IDENTIFYed `CTHREAD` entry of the shell's own module, and the thread function calls the loaded entry point inside `try()`. No ATTACH fetches a module by name or by directory entry, so OSE-103's guarantee holds unchanged: only the copy the shell fetched and checked runs.
2. **Authorization** (documented; **the decision for the human**): APF authorization belongs to the job step. While JSCBAUTH is set, **every** task of the TSO session is authorized, including a child running at the same time. The prototype's rule: **the shell opens no SVC 244 window while any child has not been reaped**. File built-ins are refused while a child is alive, and `exit` ends or waits for children before the UFSD session is closed. A child can still set JSCBAUTH itself, because the lab user holds the SVC 244 grant (ADR 0009 decision 2). The shell detects that at its existing checkpoints and ends fatally, as M1 does.
3. **Interface:** `spawn(path, argv, envp, cwd, fds)` → pid, `waitpid(pid, &status, WNOHANG?)`, and the child's own `exit`/`_exit`/return from `main`. argv travels as an EXEC PARM that libc370's own tokenizer splits (≤ 100 characters). The descriptors are the terminal only. There is no fork.
4. **Process table:** 8 slots; pids never reused in a shell session; states NEW, RUNNING, EXITED, REAPED. One running instance per module name.
5. **Cleanup:** reap = DETACH the ended task, `cthread_delete`, DELETE the module on the shell's task, then check JSCBAUTH. Ending a live child = DETACH without STAE, giving S13E (EXP-004). Abnormal-end residue in the shared subpool 0 (24–280 KiB per end, EXP-004) stays for the rest of the TSO session. The prototype counts and reports it, and phase 2 measures the `SZERO=NO` alternative.

## 1. Creation: keep OSE-103's binding to the OSE-library copy

### What OSE-103 does today (observed, M1)
`src/omvs/omvsexec.c:18-41, 241-287`, called from `omvs.c:236-262`:
1. Refuse if a CDE of that name is already on the shell's or the job step task's job pack queue.
2. BLDL in the library OMVS was CALLed from (TCBJLB). The member must be in that private library.
3. `LOAD DE=,DCB=` with that directory entry (`ext_load_de`, `omvsexec.c:172-193`).
4. The new CDE must be on the queue, marked JPA, not minor, not NIP/LPA, at the returned entry point.
5. Call it with BALR inside `try()` on the shell's own task.
6. DELETE it.

The guest test `_swap` showed that LOAD DE= fetches what the entry points at (OSE-103, review R103-1). The only thing that changes for a process is step 5: the call must run on its own task.

### Why not ATTACH the module directly (documented)
- The pinned ATTACH has `DE=` and `DCB=` (`maclib370 maclib/ATTACH.macro:6, 45-46, 201-214`; GC28-0683-3 p. 92 [104]: "the address of the name field of a 60-byte list entry … constructed using the BLDL macro").
- But "the load module … is brought into virtual storage **if a usable copy is not available** in virtual storage" (GC28-0683-3 p. 91 [103]), so a copy already loaded would be reused. Worse: "**the program manager processing for ATTACH is performed under the new subtask, after control has been returned to the originating task**" (GC28-0683-3 p. 95 [107]). The shell could therefore not check the CDE (OSE-103 step 4) **before** the child's code runs: a check after the fact comes too late.
- ATTACH by name (`EP=`) has the same problem, and also searches by name, which OSE-103 ruled out (R103-1).

**ATTACH DE= does not give OSE-103's guarantee. The escalation trigger "no way to ATTACH only the OSE-library copy" is avoided by not making ATTACH fetch anything.**

### The design: ATTACH an in-storage driver, call the verified copy
- **libc370's thread driver.** `cthread_create_ex` issues `ATTACH EP=CTHREAD,ECB=termecb,DPMOD=-1` (`libc370 src/mvs/thread/@@ctcrtx.c:84-102`). `@@CRT0` has already `IDENTIFY`ed `CTHREAD` as an entry inside the program's own loaded module (`src/mvs/crt/@@crt0.asm:171-186`; `docs/startup.md:25-28`). The program manager therefore finds an in-storage copy and fetches nothing from a library. That copy is the shell's own module, so binding is not in question. **Documented** (source). That ATTACH by an identified name never searches a library is **observed** indirectly: EXP-001 created 977 subtasks this way (OSE-201) with no library involved beyond the program's own.
- **The driver** (`src/mvs/thread/@@cthrd.asm:22-72`) builds a C runtime area for the new task (`@@CRTSET`), calls the thread function (`BALR`, line 64) and ends the task with its return code (`@@CTEXIT`, `RETURN`, line 107).
- **The thread function** (new OSE code, unauthorized) does what OSE-103 step 5 does today, on the new task: `try(__call(epa, plist))`, where `epa` is the entry point from step 3. Its return value is the module's return code, or the completion code `try()` caught.
- **Order:** steps 1–4 run on the shell's task, **before** the ATTACH. The child's first instruction of module code is the verified entry point.
- **Hypothesis H-C1:** a libc370 module called with `__call` from a libc370 thread builds its own PPA/CRT/GRT and returns its exit code, as it does from the shell's main task (OSE-103) and under LINK (`docs/startup.md:29-33`). **Phase 2 test:** spawn HELLO and ENVT and compare their PPA/GRT with the shell's, as EXP-003 H-3c did.
- **Hypothesis H-C2:** a module loaded by the shell's task can be executed by its subtask. Both tasks are in the same address space, and the copy is on the shell's job pack queue, so its use count does not involve the child. **Phase 2 test:** the first spawn.

### Costs (observed, OSE-201 EXP-001; that run is invalid by its storage rule, so these figures are labelled)
- About 1 ms per create and dispatch.
- About 7.5 KiB of region per subtask with a 4 KiB driver stack. The module and its own runtime come on top.
- An 8 MiB region held 977 such subtasks. A table of 8 is far below that.

## 2. Authorization: what a concurrent child can reach during an SVC 244 window

### The facts
- **Documented:** MVS considers a program authorized when it runs "in supervisor state", "a system key", or "**as part of an APF-authorized job step task (bit JSCBAUTH in the JSCB is 1)**" (GC28-0628-3 p. 23 [37]). JSCBAUTH is in the job step's JSCB. Under TSO that job step is the whole session (`src/omvs/omvsauth.c:7-8`; identity audit UD-3).
- **Observed (OSE-101):** the shell and a program CALLed later in the session share one JSCB (`osejscb.c`, `OSEJSCB-ADDR`). A subtask attached with `JSTCB=NO` (the default) is in the same job step (GC28-0628-3 p. 128 [144]). So while the shell holds JSCBAUTH, `TESTAUTH FCTN=1` succeeds for a concurrent child too. **Phase 2 test H-A1:** a child probe reading `TESTAUTH` during a shell window, run once and only under the test build. It is the guest evidence for this item.
- **Documented, second hazard:** in an authorized job step "all subsequent modules … also come from authorized libraries; if they do not, a 306 abend results" (GC28-0628-3 p. 23 [37]). A child that loads a module from the (unauthorized) OSE library or a STEPLIB while the shell's window is open could ABEND S306.
- **Where the shell opens windows today** (`src/omvs/omvs.c`): file built-ins (`run_builtin`, `:329-341`), the start-up grant check (`:528-529`) and the UFSD session close (`fs_close`, `:415-422`). External commands run only with JSCBAUTH clear, checked before and after (`run_external`, `:254-255, 271-272`).

### What a concurrent child could do during a window (documented consequences)
- Everything an APF-authorized program can do: `MODESET` to supervisor state and key 0 (GC28-0628-3 p. 173 [189]), restricted SVCs and macro operands. In practice that means **the whole system**.
- This is not a new boundary loss in the lab. The lab user holds SVC 244 READ, so any program the shell runs can set JSCBAUTH itself (ADR 0009 decision 2: clearing it "limits accidents only"). Independently of authorization, a child can already read and write the shell's storage (EXP-003 H-3b, observed). What the window *would* lose is the M1 property "an external command never runs authorized" (OSE-103 acceptance 6), which protects against **accidents**, and it would add the S306 hazard.

### The prototype's rule (proposed; **decision for the human**)
1. **No SVC 244 window while any child is not reaped** (state NEW, RUNNING or EXITED). A file built-in issued while a child exists is refused with `omvs: <cmd>: file access refused while N processes run (wait for them first)`, exit status 1. The start-up grant check runs before any child can exist.
2. **No spawn inside a window.** Windows are synchronous inside one built-in, so this holds by construction. The spawn path also calls `auth_end()` and checks it first, as `run_external` does (`omvs.c:254-255`).
3. **Checkpoints** (as M1, plus two): JSCBAUTH must read 0 before every spawn, after every reap, at every prompt, and before the shell returns to READY. If it reads 1, the shell ends children (§5) and then calls `fatal_end` (`omvs.c:202-215`), as M1 does after a command.
4. **Exit and recovery:** `fs_close` (a window) runs only after every child has been reaped (§4, orphan policy).

**What the rule does not prevent:** a child that sets JSCBAUTH itself makes every task authorized until the shell's next checkpoint. That is the accepted lab exposure of ADR 0009 decision 2, unchanged. No supported mechanism found would stop the shell user's own program from using the user's own grant.

**Rejected alternatives:**
- Stopping children during a window: `STATUS STOP` is a restricted macro, and stopping a child that holds a lock or an ENQ the window needs could deadlock.
- No concurrency at all: fails acceptance 5.

## 3. Interface

Shell-internal C API in `src/process/` (phase 2). Only the shell spawns in the prototype, and children cannot spawn (non-goal).

| Call | Meaning |
|---|---|
| `int ose_spawn(pid_t *pid, const char *path, char *const argv[], char *const envp[], const char *cwd, const int fds[3])` | `path` must resolve through the registry (`omvsreg.c`, as M1). Returns 0 or an errno value: `ENOENT` not registered; `EAGAIN` table full or the same module already running; `E2BIG` PARM too long; `EINVAL` an argv word that cannot be encoded; `ENOTSUP` a descriptor other than the terminal; `EACCES` refused by OSE-103 steps 1–4; `EPERM` JSCBAUTH set. |
| `pid_t ose_waitpid(pid_t pid, int *status, int options)` | `pid` > 0, or −1 for any child; `options` 0 or `WNOHANG`. Reaps one child. |
| `int ose_wait_info(pid_t pid, struct ose_exit *e)` | OSE extension, valid until reaped: return code, system and user completion code, raw ECB. |
| child `exit(n)` / `_exit(n)` / return from `main` | libc370 ends the module and returns to the caller with `n` (`docs/startup.md:29-33`), so the thread function returns `n` and the task ends with it. |

- **argv** (documented): the child receives an EXEC-style PARM, which libc370 `@@START` splits on blanks and on a double-quoted word (`src/mvs/crt/@@start.c:212-234`, at most `MAXPARMS` 50, `:44`).
  - `ose_spawn` joins `argv[1..]` with single blanks and double-quotes any word that contains a blank or is empty.
  - A word containing a double quote cannot be encoded (`EINVAL`). The total is at most 100 characters, the M1 limit (`EXT_PARM_MAX`).
  - `argv[0]` is not passed: libc370 sets it to the program name (`@@start.c:206-211`).
- **envp:** the OSE-104 environment block as PARM word 2 (`omvsexec.c:55-60`, `src/cmds/oseenv.h`).
- **cwd:** passed as `PWD` in the environment. A child has no file access (§5), so the working directory is information only.
- **fds:** 0, 1 and 2 are the TSO terminal, as for M1 external commands. Anything else is `ENOTSUP` until pipes (OSE-204) or child file access (M-5) exist.
  - **Terminal rule:** a foreground child (spawn and wait) owns the terminal. A background child must not read it. The shell cannot enforce that (TGET is open to any task).
  - **Hypothesis H-I1:** two tasks issuing TGET at once do not corrupt the session. **Phase 2 test:** a background child that reads while the shell prompts, test build only.
- **Status encoding:** POSIX macros as far as they fit. A normal end is `WIFEXITED`, with `WEXITSTATUS` = return code & 255. An ABEND is reported as terminated by signal `SIGABRT` (`WIFSIGNALED`). The completion code (for example S0C4, U0042, SA03, S13E) comes from `ose_wait_info`. The shell keeps its M1 exit statuses: 134 for an ABEND, 126 and 127 for refusals.
- **Shell syntax (prototype):**
  - `cmd args &` spawns in the background and prints `[pid]`; `$!` is the last background pid.
  - `wait [pid]` reaps one child, or all of them.
  - A command without `&` is spawn plus wait: the M1 behaviour, now on a subtask.
  - No job control, no signals (non-goals).

## 4. Process table

- **Slots:** 8 (a compile-time constant), in the shell's storage.
- **pid:** a 32-bit counter starting at 2 (1 names the shell, the parent of every child), incremented per successful or failed spawn. It is **never reused within a shell session**. At the counter's limit spawn returns `EAGAIN`. Generation = the shell session.
- **Fields:** pid, ppid (1), owner (the TSO user id, from the ACEE, as EXP-005 located it; information only), state, module name, PARM, CTHDTASK pointer, child TCB, termecb, exit code, completion code, start time (STCK), DELETE result.
- **States and transitions:**

| From | Event | To | Shell action |
|---|---|---|---|
| — | spawn accepted; steps 1–4 pass | NEW | slot taken, pid assigned |
| NEW | `cthread_create_ex` returns a task | RUNNING | — |
| NEW | create fails (NULL; EXP-001 saw it when storage ran out) | REAPED | DELETE the module, free the slot; spawn returns `EAGAIN` |
| RUNNING | termecb posted (X'40000000', `@@ctdet.c:18`) | EXITED | record the code from the ECB (low 24 bits = completion code, EXP-004 calibration) |
| EXITED | `waitpid` | REAPED | reap (§5), free the slot |
| RUNNING | shell ends it (exit or recovery) | EXITED | DETACH, then reap |

- **One instance per module name:** OSE-103 step 1 refuses a name already on the job pack queue. A second `hello &` while the first runs is therefore refused (`EAGAIN`, "already running"). Two different modules can run together (acceptance 5). Allowing several copies would mean loading by a different route, which is not proposed.
- **Orphan policy (spec §3.1):** a subtask cannot outlive the shell's task. Each subtask "must be removed from the system before the originating task terminates", or the originating task and all its subtasks end abnormally (GC28-0683-3 p. 111 [123]). The shell's own return with a live subtask gives S A03 (EXP-004 end 1, observed).
  - **`exit`** with children alive is refused once: `omvs: N processes are running; wait for them, or exit again to end them`. A second `exit` ends them: DETACH without `STAE=YES` gives S13E (EXP-004 end 4, observed), then each is reaped. Only then do `fs_close` and `finish()` run.
  - **Shell recovery** (`try(shell)` caught an ABEND) and the fatal JSCBAUTH path: every live child is ended and reaped the same way before `fs_close`/`finish`.
  - **Attention** during `wait` returns to the prompt. Children keep running.
  - EXITED, unreaped children are reaped silently at exit.

## 5. Runtime and cleanup

### Runtime per child (observed and documented)
- **Own module copy** (EXP-003 H-3a) and **own C runtime** (EXP-003 H-3c, for ATTACH by name; H-C1 above for this path).
- The thread driver and thread function run briefly on the shell's runtime, through libc370's thread support, which keeps per-thread `CLIBCRT` (`@@cthrd.asm:46-58`). The execution-model audit's shared library objects G-4..G-10 then belong to the shell's copy and are touched only by the short wrapper (`try`, `__call`), not by the module.
- **No storage isolation** between children, or between a child and the shell (EXP-003 H-3b, observed). A child can corrupt the process table. Accepted, single-user lab (ADR 0009 decision 1).
- **No UFSD for children:** a child runs unauthorized, and libose refuses an unauthorized caller (`src/libose/osefs.c:87`; OSE-005 U-1.4). The shell keeps its one UFSD session (OSE-102: one session per program), used only inside its windows, and so (§2 rule 1) only while no child exists. Child file access waits for the M-5 trusted entry (ADR 0010, 0011).
- **Pinned-code exposure (ADR 0012 item 5):** under rule 1 no child exists during a window, so neither libc370's thread code nor any module code runs authorized because of the shell. The code inside the SVC 244 window is unchanged from M1.

### Cleanup on each end (EXP-004, observed at the parent's inspection point, before the parent ended)
| End | What the shell sees | Shell action |
|---|---|---|
| return / `exit(n)` | termecb posted, code n | reap |
| ABEND caught by the thread's `try()` | thread returns the completion code; task ends normally | reap; status ABEND |
| ABEND not caught (the recovery itself fails) | termecb posted with the completion code | reap |
| module returns with its own subtasks still attached | S A03 (EXP-004 end 1) | reap; status ABEND SA03 |
| ended by the shell | S13E (EXP-004 end 4) | reap |

**Reap**, always on the shell's task:
1. `DETACH` the ended task (libc370 `cthread_detach`, which never DETACHes a live task: `@@ctdet.c:36-51`).
2. `cthread_delete`.
3. `DELETE` the module. The LOAD was the shell's, so the DELETE must be too. A copy left loaded makes the next spawn of that name refuse, as M1 does (`omvsexec.c:40-41, 284-285`).
4. Check JSCBAUTH.

**What MVS released at the child's end** (EXP-004, every end tested): subpool 1, ENQs, open DCBs and the child's own subtasks were no longer held when the parent inspected. **What stays:**
- **Subpool 0 residue after an abnormal end:** 24 KiB after A03, 280 KiB after ABEND, S0C4 or DETACH, none after a clean return. It is in the subpool 0 the child shares with its parent: libc370's ATTACH uses the default `SZERO=YES` (`@@ctcrtx.c:94`; GC28-0683-3 p. 94 [106]). It stays until the job step ends, which under TSO is LOGOFF. At 280 KiB per abnormal end, about 25 abnormal ends would use 7 MiB of an 8 MiB region.
- The prototype therefore counts abnormal ends and the free private area (the OSE-101 `FREEK`/`TOTALK` probes, `osejscb.c:116-154`). It reports both in `_status`, and refuses spawn with `EAGAIN` below a threshold (proposed: 512 KiB largest free block).
- **Hypothesis H-R1:** ATTACH with `SZERO=NO` makes the child's subpool 0 its own, freed at its end, as its subpool 1 was in EXP-004, and so removes the residue. It needs OSE's own ATTACH of `CTHREAD` (libc370's ATTACH is fixed at the default). **Phase 2 measurement before adoption:** the EXP-004 residue probe, run once with each setting. It is not adopted on this note's say-so.
- **CSA:** children are unauthorized and get no CSA unless they set JSCBAUTH themselves (§2). EXP-004 step 5 showed that CSA held by a cancelled address space was not freed in that run, so any future authorized component that takes CSA needs a resource manager. The prototype has none and takes none.

## 6. Reuse check (ADR 0012)
- **R0, OSE:** the OMVS external-command path (`omvsexec.c`, `omvs.c`) is kept and extended. Steps 1–4 and 6 are unchanged, and only step 5 moves to a subtask.
- **R0, pinned platform:** libc370 `fcde4e88` `cthread_create_ex`, `CTHREAD`, `cthread_detach`, `cthread_delete`. Licence BSD-style (`LICENSE` at the pin; already a pinned dependency). **Selected.** It is measured (EXP-001, 977 subtasks), and it binds to the shell's own module without a library fetch.
- **R0, MVP packages in the lock** (NJE38, ISPF, ISPTHEME, OPNTERSE, REVIEW, DFSPC, DALCDS, DUCBD, CCOMPR, FINDSRCH, ISPOPT5, ULXL01, WRLDWTCH, MACLIB): none provides process management (by name and description). Not selected.
- **Public process libraries for MVS 3.8j:** none is among the pins, and none was searched for outside them. Recorded as *deferred*, to revisit if phase 2 hits a gap that a library would fill.
- **Authorized audit surface (ADR 0012 item 5):** no new authorized code, SVC or APF change. The SVC 244 window's contents are unchanged, and rule 1 keeps child code out of it.

## 7. Phase 2 (only after review and the human's approval)
- **Code:** `src/process/` (table, spawn, wait, reap, the thread function); OMVS changes in `omvs.c` (`&`, `wait`, `$!`, the window rule, exit and recovery) and `omvsexec.c` (split steps 1–4 and 6 from the call).
- **Guest tests** (`tests/guest/process/`):
  - acceptance 4–6;
  - H-A1 (child sees TESTAUTH during a window: test build only);
  - H-C1 and H-C2 (runtime and execution of the shell-loaded copy);
  - H-I1 (concurrent TGET);
  - H-R1 (`SZERO` residue comparison);
  - refusal of a file built-in while a child runs;
  - `exit` with children alive;
  - a second spawn of a running module refused;
  - pid not reused across 20 spawns.
- **Host tests:** argv encoding (quoting, `EINVAL`, `E2BIG`); status encoding; table transitions.

## Not settled here
- H-C1, H-C2, H-A1, H-I1 and H-R1 (above): hypotheses with their phase 2 tests.
- Whether the prototype should switch to `SZERO=NO` (after H-R1).
- The free-storage threshold for refusing spawn (proposed 512 KiB; to confirm from the phase 2 probe).
- Concurrent spawns of one module (refused in this design).
