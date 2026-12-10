# Process prototype design: spawn, wait and exit on PM-C (OSE-203 phase 1)

- **Task:** OSE-203 (milestone M2), phase 1: design only, no code. Proposed ADR: `docs/adr/0013-process-prototype-spawn-wait-exit.md`.
- **Scope:** ADR 0009 decision 1, PM-C: one user's TSO address space, a subtask per process. **Single-user lab only.** Every artefact of the prototype says so.
- **Inputs:** spec §3.1, §3.2, §5; ADRs 0009–0012; the execution-model audit; findings of OSE-201 (EXP-001, EXP-003), OSE-202 (EXP-004) and OSE-206 (EXP-008); `src/omvs/`, `src/libose/`.
- **Pins:** maclib370 `e85286a7`, libc370 `fcde4e88`, Hercules `ee86c4de`. IBM GC28-0628-3 (*SPL: Supervisor*, Release 3.8) and GC28-0683-3 (*Supervisor Services and Macro Instructions*), the same copies and sha256 as OSE-206's note. They are cited as printed page [PDF page].
- **Labels:** **documented** (a pinned source or manual says it), **observed** (an OSE run measured it), **hypothesis** (neither; the phase 2 test that settles it is named).

## Summary of the design

1. **Creation** (documented, with hypotheses gated in phase 2):
   - The shell verifies and loads the module exactly as OSE-103 does today, with `LOAD DE=,DCB=` and the CDE check.
   - It then runs that verified entry point on a **new subtask**, through libc370's thread driver: `cthread_create_ex` attaches `CTHREAD` by name, and the thread function calls the loaded entry point.
   - **Before every ATTACH** the shell proves that the name `CTHREAD` resolves to its own driver (review R203-1, §1). Its own `IDENTIFY` must return 4 ("entry name and address already exist"), and the job pack queue must hold exactly one `CTHREAD` CDE: a minor entry of the shell's module at the driver's address. Any other result, **RC 0 included**, refuses the spawn and closes spawn for the rest of the shell session (R203-7).
   - This check is the **only** binding gate (R203-8). A foreign driver would receive the thread function's address and arguments from `cthread_create_ex`, so nothing after the ATTACH can stop it.
2. **Authorization** (documented; **the decision for the human**): APF authorization belongs to the job step. While JSCBAUTH is set, **every** task of the TSO session is authorized, including a child running at the same time. The prototype's rule: **the shell opens no SVC 244 window while any child has not been reaped**. File built-ins are refused while a child is alive, and `exit` ends or waits for children before the UFSD session is closed. A child can still set JSCBAUTH itself, because the lab user holds the SVC 244 grant (ADR 0009 decision 2). The shell detects that at its existing checkpoints and ends fatally, as M1 does.
3. **Interface:**
   - `spawn(path, argv, envp, cwd, fds)` returns a pid, and `waitpid(pid, &status, WNOHANG)` reaps it. The child ends by its own `exit`, `_exit` or return from `main`.
   - The module's return code and any ABEND code travel through a per-slot request object, not through `try()`'s result (R203-2).
   - argv travels as an EXEC PARM that libc370's own tokenizer splits: at most 100 characters and at most 49 words (R203-3).
   - Each child's PARM, parameter list and environment block belong to its slot, and nothing changes them until the child is reaped (R203-5).
   - The descriptors are the terminal only. There is no fork.
   - `wait` cannot be interrupted by attention: it blocks until a child ends, as an M1 foreground command does (R203-4).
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

**ATTACH DE= does not give OSE-103's guarantee.** The design instead ATTACHes a driver by a name that must already resolve, in the job pack area, to the shell's own identified entry. That is checked before every ATTACH (below), and a phase 2 gate tests it.

### The design: ATTACH an in-storage driver, call the verified copy
- **libc370's thread driver.** `cthread_create_ex` issues `ATTACH EP=CTHREAD,ECB=termecb,DPMOD=-1`, with no DCB (`libc370 src/mvs/thread/@@ctcrtx.c:84-102`). `@@CRT0` has already issued `IDENTIFY EPLOC=CTHREAD,ENTRY=V(CTHREAD)` for the program's own linked driver, **and ignores its return code**. Its comment names RC 4 (already there) and RC 20, X'14' (another module identified its own copy) (`src/mvs/crt/@@crt0.asm:171-186`).
- **How ATTACH `EP=` resolves the name** (documented):
  - Without a DCB, "the job pack area is searched for an available copy" first, then the task libraries, the step or job library, the LPA and the link library (GC28-0683-3 p. 24 [36], Figure 17).
  - Modules in the job pack area "are available to any task in your job step" (p. 24 [36]).
  - IDENTIFY "assigns the identified entry point as reentrant", so an identified entry is always a usable copy (p. 151 [169]).
  - IDENTIFY returns **0** when it added the entry, **4** when the "entry name and address already exist", **8** when the name duplicates a module already in storage, and **X'14'** when the same name was identified with a different address. In the last three cases nothing is added (p. 152 [170]).
- **So the binding is only as good as the job pack area at ATTACH time** (review R203-1). If a CDE named `CTHREAD` existed before the shell's `IDENTIFY`, for example a module of that name LOADed earlier in the TSO session, `@@CRT0` got RC 8 and said nothing, and `ATTACH EP=CTHREAD` would run that copy. **Pre-ATTACH binding check** (new; run on the shell's task before every `cthread_create_ex`; any failure refuses the spawn with `EACCES`, "thread driver not bound", and nothing is attached):
  1. `IDENTIFY EP=CTHREAD,ENTRY=` the shell's own `V(CTHREAD)` (`maclib370 maclib/IDENTIFY.macro:3-18`, SVC 41) must return **4**, meaning this name with this address is already identified. **Every other code refuses** (R203-7):
     - 8 or X'14': another copy owns the name.
     - **0**: the name was not in the job pack area, so `@@CRT0`'s own IDENTIFY did not hold, and the job pack area changed in a way the design does not explain. This IDENTIFY did add the shell's entry, so a later check would return 4 and pass. RC 0 is therefore refused like the others, and the CDE walk (step 2) is not used to rescue it.
     - Anything else (an ABEND of SVC 41 is caught by the shell's recovery as today): refused.
  2. Walk the shell's and the job step task's job pack queues, as `ext_jpa_find` does (`omvsexec.c:98-135`), with the CDE fields of `libc370 include/ibm/mvs/ihacde.h:16-55`. There must be **exactly one** CDE named `CTHREAD`. It must be **minor** (`CDMIN`); its `CDENTPT` must equal `V(CTHREAD)`; and its major CDE (`CDXLMJP`) must be the shell's own module (name OMVS or OMVST, `CDJPA`).
  3. **Latch.** The first failure of step 1 or 2 sets a session flag. Every later spawn is refused with the same `EACCES` without repeating the check, until OMVS ends. `_status` shows "thread driver not bound" with the IDENTIFY code, or "CDE check" and the failing field.
  4. **Side effects of a refusal** (review R203-10). Steps 1–2 run before OSE-103 steps 1–4, so a refused spawn does no LOAD, takes no slot or slot storage and issues no ATTACH. It is **not** free of side effects in one case: with **RC 0**, the shell's own IDENTIFY has added its minor `CTHREAD` CDE to the job pack area. That entry stays until the shell's module is deleted (at OMVS end). It names the shell's own driver, and the latch keeps every later spawn refused, so no OSE spawn uses it. Other tasks of the job step could then resolve `CTHREAD` to it, as they could after a normal start. RC 8, X'14', other codes and CDE mismatches change nothing.
  5. The decision (IDENTIFY code and the parsed CDE fields in; pass, or refuse and latch, out) is a pure C function. Host tests drive it through stubbed IDENTIFY, job pack walk, LOAD, slot allocation and ATTACH, for RC 0, 4, 8, X'14' and each CDE condition. Each refusal case asserts the exact transition: latch set, the `_status` text, and **zero** calls to LOAD, allocation and ATTACH; for RC 0 the stub's job pack area must also show the added minor CDE, and the next spawn must be refused without calling IDENTIFY again.
- **Why a later change cannot slip in** (hypothesis H-C3): once the shell's minor CDE exists, a later `LOAD`, `LINK` or `ATTACH` of `CTHREAD` by any task of the job step finds it first in the job pack area. A later `IDENTIFY` of the name with another address returns X'14' and adds nothing (documented above). What remains is a task deleting or changing the CDE between the check and the ATTACH. Children can write the shell's storage anyway (EXP-003 H-3b), so in this lab that is not a boundary. **Phase 2 gate tests:**
  - **collision:** a test-only module named `CTHREAD` is put into the session's job pack area before OMVS starts (LOADed by a CALLed test program that stays loaded, or by the test build's `_preload`); every spawn must then be refused;
  - **positive** (review R203-11): the check passes, and an **oracle that identifies the driver ATTACH selected** shows the shell's own (below). The child's PPA/GRT show only the target module's runtime, which a foreign driver given the same `CTHDTASK` could produce too, so they are not the oracle;
  - **address:** a test hook that makes the expected address differ must refuse.
  - **latch:** after a refused spawn, a later spawn is refused without a new IDENTIFY (test build counter).
  - All four must **fail closed**: if the collision test does not refuse, spawn stays closed (see "Not settled here").
- **Positive-test oracle: the child's program request block** (test build only; hypothesis H-C5). A PRB's `RBCDE1` holds "ADDRESS OF CDE" of the program it runs (`maclib370 amodgen/IKJRB.macro:154-155, 302-317`). The driver calls the thread function with `BALR` inside that same PRB (`@@cthrd.asm:64`). The test build's thread function therefore reads its own TCB's current RB (`TCBRBP`, `IKJTCB.macro:88`), requires the PRB type (`RBFTP` = `RBFTPRB`), and records `RBCDE1`. The supervisor, not the driver, builds that PRB, so the value does not depend on which driver's code ran.
  - **Positive test:** `RBCDE1` must equal the address of the minor `CTHREAD` CDE that the pre-ATTACH walk found (or, if H-C5 shows that MVS records the major CDE for an entry of a minor CDE, the shell's own major CDE, OMVS or OMVST). The test records both CDE addresses and the H-C4 saved-R15 value, and passes only if `RBCDE1` matches.
  - **Calibration, so the oracle is shown to discriminate:** in the collision setup, a test-build hook bypasses the gate for one spawn only. `RBCDE1` must then name the foreign `CTHREAD` CDE, not the shell's. If the two cases give the same value, the oracle is invalid, the positive test has no oracle, and spawn stays closed.
  - **Hypothesis H-C5:** that the RB current when the thread function runs is the PRB ATTACH built for the driver (no SVRB or other RB above it), and which CDE (minor or major) MVS 3.8j records in its `RBCDE1` for an ATTACH that resolves to an IDENTIFYed entry. The pinned macro names the field, not this case. Phase 2 settles it with the two runs above.
  - The oracle is a test instrument. It is not a gate and not a production diagnostic, and it is kept apart from H-C4. Whether to keep it as a diagnostic is decided after phase 2.
- **No second binding line** (review R203-8). The first rework claimed the thread function as a second guard. It is not one. `cthread_create_ex` stores the thread function's address and its arguments in the `CTHDTASK` it passes in R1 to whatever entry MVS selects (`thread.h:81-94`, `@@ctcrtx.c:46-52, 92-99`). A foreign driver therefore receives everything it needs to call the verified copy, or to do anything else, and in this single address space it can read all slot storage too (H-3b).
- **Diagnostic only, hypothesis H-C4:** before calling `epa`, the thread function compares the entry address its driver received from MVS, word +16 of the driver's caller save area (`@@cthrd.asm:24-35`: `SAVE (14,12)`, then the chain through `CTHDSTK`), with `V(CTHREAD)`. On a mismatch it does not call the module and records "driver mismatch" (status 126). This helps only when the expected driver called it, so it catches a check or chain bug, not a foreign driver. It is not a gate. Phase 2 test: the address hook above, run past the pre-ATTACH check in the test build.
- **The driver** (`src/mvs/thread/@@cthrd.asm:22-72`) builds a C runtime area for the new task (`@@CRTSET`), calls the thread function (`BALR`, line 64) and ends the task with its return code (`@@CTEXIT`, `RETURN`, line 107).
- **The thread function** (new OSE code, unauthorized) does what OSE-103 step 5 does today, on the new task, with M1's request-object pattern (`omvsexec.c:235-239, 278-283`). **`try()`'s own result is not the exit code** (review R203-2): pinned `@@@try.c:129-139` sets R15 to zero after a normal call, so `try()` returns 0 for every normal completion. It returns the encoded completion code only on its recovery path, and a negative value if it could not set its ESTAE, in which case the function is not called (`:120-127`). The slot's request object therefore carries every result:
  - `do_call(req)` sets `req->rc = __call(epa, plist)` and returns 0;
  - the thread function sets `req->try_rc = try(do_call, req)`, then `req->done = 1`, and returns 0;
  - the shell reads the result when termecb is posted (table in §5).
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
| `int ose_spawn(pid_t *pid, const char *path, char *const argv[], char *const envp[], const char *cwd, const int fds[3])` | `path` must resolve through the registry (`omvsreg.c`, as M1). Returns 0 or an errno value: `ENOENT` not registered; `EAGAIN` table full or the same module already running; `E2BIG` PARM, environment block or `cwd` too long, or too many words or variables; `EINVAL` an argv word that cannot be encoded, or an invalid `envp` entry or `cwd` (below); `ENOTSUP` a descriptor other than the terminal; `EACCES` refused by OSE-103 steps 1–4 or by the binding check (§1); `EPERM` JSCBAUTH set. |
| `pid_t ose_waitpid(pid_t pid, int *status, int options)` | `pid` > 0, or −1 for any child; `options` 0 or `WNOHANG`. Reaps one child. |
| `int ose_wait_info(pid_t pid, struct ose_exit *e)` | OSE extension, valid until reaped: return code, system and user completion code, raw ECB. |
| child `exit(n)` / `_exit(n)` / return from `main` | libc370 ends the module and returns to the caller with `n` (`docs/startup.md:29-33`), so the thread function returns `n` and the task ends with it. |

- **argv** (documented): the child receives an EXEC-style PARM, which libc370 `@@START` splits on blanks and on a double-quoted word (`src/mvs/crt/@@start.c:212-234`, at most `MAXPARMS` 50, `:44`).
  - `ose_spawn` joins `argv[1..]` with single blanks and double-quotes any word that contains a blank or is empty.
  - A word containing a double quote cannot be encoded (`EINVAL`). The total is at most 100 characters, the M1 limit (`EXT_PARM_MAX`).
  - **Word count** (review R203-3): the tokenizer stops at `x == MAXPARMS` (50) with `argv[0]` already set (`@@start.c:44, 215-235`), so at most **49** words after `argv[0]` arrive. More would be dropped silently. `ose_spawn` refuses more than 49 words with `E2BIG`, even when the PARM fits in 100 characters. Host tests: 49 words accepted, 50 refused, and a 100-character PARM of 50 one-letter words refused.
  - `argv[0]` is not passed: libc370 sets it to the program name (`@@start.c:206-211`).
- **envp and cwd** (review R203-9). `ose_spawn` serializes the **caller's** `envp` and `cwd`, not the shell's table. The result is the OSE-104 environment block, passed as PARM word 2 (`omvsexec.c:55-60`, `src/cmds/oseenv.h`).
  - **The shell as caller** builds `envp` from its own table (`sh_env_count`, `sh_env_entry`, `omvsenv.c:98-111`) and passes its working directory as `cwd`. `sh_env_block` is not used for children.
  - **envp** is a null-terminated array of `NAME=value` strings, or a null pointer for an empty environment. Each entry is split at its **first** `=`. The name must pass the shell's own rule (`sh_env_valid`, `omvsenv.c:36-46`: a letter or `_`, then letters, digits or `_`, at most `OSE_ENV_NAME_MAX` 32). The value is at most `SH_ENV_VALUE_MAX` (200, `omvs.h:81`) characters and may contain `=`. An entry without `=`, with an invalid name, or with a name that appears twice is `EINVAL`. A value over 200 is `E2BIG`.
  - **cwd** is a null pointer (no `PWD` is added) or an absolute path: it starts with `/`, is at most 200 characters (`E2BIG` beyond) and contains no X'00' inside its length (`EINVAL` otherwise, also for a relative path). A non-null `cwd` **always wins**: it replaces a `PWD` entry of `envp` at that entry's position, or is added after the last entry.
  - **Limits:** at most `OSE_ENVBLK_COUNT` (64) variables after the `PWD` rule, and at most `OSE_ENVBLK_MAX` (8192) bytes in the block. Beyond either: `E2BIG`.
  - **Order of checks:** argv, envp, cwd and fds are all validated **before** the registry lookup, the binding check, OSE-103 steps 1–4 and any allocation, so a spawn refused for its inputs has no side effect. (A binding-check refusal with IDENTIFY RC 0 leaves one CDE, §1 step 4.) The block is written once, into the slot's own buffer, and checked with `ose_envwalk` before the ATTACH. After `ose_spawn` returns, the caller's arrays are not referenced again.
  - **Code:** a new pure-C builder `ose_envblk_build(buf, size, envp, cwd)` in `src/process/`, beside `sh_env_block` and with the same layout. Host tests: each `EINVAL` and `E2BIG` case, 64 and 65 variables, 8192 and 8193 bytes, a value containing `=`, `PWD` replaced in place, `PWD` added at the end, a null `cwd` keeping `envp`'s `PWD`, a null `envp`, and a round trip through `ose_envwalk`.
- **Per-child storage** (review R203-5). M1 keeps one static PARM, one parameter list (`omvsexec.c:83-84`) and one environment block (`omvs.c:100`, `OSE_ENVBLK_MAX` 8192 bytes, `oseenv.h:27`). With a background child, the next command or `export` would overwrite them while the child's `@@START` or `getenv` still reads them.
  - Each slot therefore owns its own PARM (2 + 100 bytes), its two-word parameter list, its environment block (built by `ose_envblk_build` from the call's `envp` and `cwd` into the slot's own 8192-byte buffer, above) and its request object.
  - All of it is allocated at spawn, in the shell's subpool 0 (shared with the child, `SZERO=YES`), filled **before** the ATTACH, and never written by the shell again until the slot is **REAPED**, that is after the DETACH that follows the child's end. Only then is it freed.
  - About 8.4 KiB per slot, about 67 KiB for 8 slots.
  - **Guest test:** two concurrent children spawned with **different explicit `envp` and `cwd` arguments** (a test-build built-in that calls `ose_spawn` with literal arrays, one of them containing its own `PWD` that `cwd` must replace), and with an `export`, another command and a reuse of the caller's arrays between their spawn and their reads. This needs a test-only module that waits (STIMER) before printing its argv and its `getenv` values, `PWD` included. Each child must print exactly the values passed to its own `ose_spawn`.
- **cwd:** information only, as `PWD` (rules above). A child has no file access (§5).
- **fds:** 0, 1 and 2 are the TSO terminal, as for M1 external commands. Anything else is `ENOTSUP` until pipes (OSE-204) or child file access (M-5) exist.
  - **Terminal rule:** a foreground child (spawn and wait) owns the terminal. A background child must not read it. The shell cannot enforce that (TGET is open to any task).
  - **Hypothesis H-I1:** two tasks issuing TGET at once do not corrupt the session. **Phase 2 test:** a background child that reads while the shell prompts, test build only.
- **Status encoding:** POSIX macros as far as they fit. A normal end is `WIFEXITED`, with `WEXITSTATUS` = return code & 255. An ABEND is reported as terminated by signal `SIGABRT` (`WIFSIGNALED`). The completion code (for example S0C4, U0042, SA03, S13E) comes from `ose_wait_info`. The shell keeps its M1 exit statuses: 134 for an ABEND, 126 and 127 for refusals.
- **Shell syntax (prototype):**
  - `cmd args &` spawns in the background and prints `[pid]`; `$!` is the last background pid.
  - `wait [pid]` reaps one child, or all of them. It blocks on the children's termecbs (`WAIT 1,ECBLIST=`, `maclib370 maclib/WAIT.macro:3`).
  - **No attention wake-up** (review R203-4). The shell's STAX exit is the do-nothing `CVTBRET`, and the shell learns of attention only from a TGET that ends with RC 8. Attention while it is not in TGET is absorbed (`omvsterm.c:16-29, 88-139`). So `wait`, like an M1 foreground command running on the shell's task, **blocks until a child ends**, and attention during it is absorbed. A child that never ends keeps the shell waiting until the TSO session is cancelled or logged off, as in M1.
  - An exit routine that posts an ECB would put shell code into the attention exit, the path review R101-2 reduced to `CVTBRET`. It is not proposed for the prototype; any later proposal would change `omvsterm.c` and need its own review.
  - **Guest test:** attention during `wait` is absorbed; `wait` returns when the child ends; the shell then prompts normally.
  - A command without `&` is spawn plus wait: the M1 behaviour, now on a subtask.
  - No job control, no signals (non-goals).

## 4. Process table

- **Slots:** 8 (a compile-time constant), in the shell's storage.
- **pid:** a 32-bit counter starting at 2 (1 names the shell, the parent of every child), incremented per successful or failed spawn. It is **never reused within a shell session**. At the counter's limit spawn returns `EAGAIN`. Generation = the shell session.
- **Fields:** pid, ppid (1), owner (the TSO user id, from the ACEE, as EXP-005 located it; information only), state, module name, the slot's own PARM, parameter list and environment block (§3), the request object (`epa`, `rc`, `try_rc`, `done`), CTHDTASK pointer, child TCB, termecb, start time (STCK), DELETE result.
- **States and transitions:**

| From | Event | To | Shell action |
|---|---|---|---|
| — | inputs valid, binding check (§1) passes, steps 1–4 pass | NEW | slot taken, pid assigned (a binding refusal never reaches this row: §1 step 4) |
| NEW | `cthread_create_ex` returns a task | RUNNING | — |
| NEW | create fails (NULL; EXP-001 saw it when storage ran out) | REAPED | DELETE the module, free the slot; spawn returns `EAGAIN` |
| RUNNING | termecb posted (X'40000000', `@@ctdet.c:18`) | EXITED | record the ECB's code if nonzero, else the request object's result (§5) |
| EXITED | `waitpid` | REAPED | reap (§5), free the slot |
| RUNNING | shell ends it (exit or recovery) | EXITED | DETACH, then reap |

- **One instance per module name:** OSE-103 step 1 refuses a name already on the job pack queue. A second `hello &` while the first runs is therefore refused (`EAGAIN`, "already running"). Two different modules can run together (acceptance 5). Allowing several copies would mean loading by a different route, which is not proposed.
- **Orphan policy (spec §3.1):** a subtask cannot outlive the shell's task. Each subtask "must be removed from the system before the originating task terminates", or the originating task and all its subtasks end abnormally (GC28-0683-3 p. 111 [123]). The shell's own return with a live subtask gives S A03 (EXP-004 end 1, observed).
  - **`exit`** with children alive is refused once: `omvs: N processes are running; wait for them, or exit again to end them`. A second `exit` ends them: DETACH without `STAE=YES` gives S13E (EXP-004 end 4, observed), then each is reaped. Only then do `fs_close` and `finish()` run.
  - **Shell recovery** (`try(shell)` caught an ABEND) and the fatal JSCBAUTH path: every live child is ended and reaped the same way before `fs_close`/`finish`.
  - **Attention** during `wait` is absorbed; `wait` keeps waiting (§3).
  - EXITED, unreaped children are reaped silently at exit.

## 5. Runtime and cleanup

### Runtime per child (observed and documented)
- **Own module copy** (EXP-003 H-3a) and **own C runtime** (EXP-003 H-3c, for ATTACH by name; H-C1 above for this path).
- The thread driver and thread function run briefly on the shell's runtime, through libc370's thread support, which keeps per-thread `CLIBCRT` (`@@cthrd.asm:46-58`). The execution-model audit's shared library objects G-4..G-10 then belong to the shell's copy and are touched only by the short wrapper (`try`, `__call`), not by the module.
- **No storage isolation** between children, or between a child and the shell (EXP-003 H-3b, observed). A child can corrupt the process table. Accepted, single-user lab (ADR 0009 decision 1).
- **No UFSD for children:** a child runs unauthorized, and libose refuses an unauthorized caller (`src/libose/osefs.c:87`; OSE-005 U-1.4). The shell keeps its one UFSD session (OSE-102: one session per program), used only inside its windows, and so (§2 rule 1) only while no child exists. Child file access waits for the M-5 trusted entry (ADR 0010, 0011).
- **Pinned-code exposure (ADR 0012 item 5):** under rule 1 no child exists during a window, so neither libc370's thread code nor any module code runs authorized because of the shell. The code inside the SVC 244 window is unchanged from M1.

### Cleanup on each end (EXP-004, observed at the parent's inspection point, before the parent ended)
The thread function always returns 0, so a task that ended normally posts a zero code in termecb. **A nonzero code in the low 24 bits means the task itself ended abnormally** (EXP-004 calibration), and that code is the status. Only when the ECB shows a normal end does the shell take the result from the slot's request object (review R203-2):

| End | Request object | termecb | Status |
|---|---|---|---|
| return / `exit(n)` | `done` 1, `try_rc` 0, `rc` n | normal end, 0 | `WIFEXITED`, `WEXITSTATUS` n & 255 |
| ABEND in the module, caught by `try()` | `done` 1, `try_rc` > 0 (encoded completion code) | normal end, 0 | `WIFSIGNALED` (`SIGABRT`); code from `try_rc` |
| `try()` could not set its ESTAE | `done` 1, `try_rc` < 0, module not called | normal end | not run: shell status 126 |
| driver mismatch (§1) | `done` 1, module not called | normal end | not run: shell status 126 |
| task ended abnormally outside `try()` (recovery failed, or ended by the shell: S13E, EXP-004 end 4) | `done` 0 | completion code in the low 24 bits (EXP-004 calibration) | `WIFSIGNALED`; code from the ECB |
| module returned with its own subtasks still attached | `done` 1, `rc` n: the module returned normally | S A03 when the child task ends with those subtasks attached (EXP-004 end 1) | `WIFSIGNALED`; SA03 (the ECB wins) |

**Guest tests** separate every row:
- a module returning 0, and one returning 7 (a nonzero normal exit must not read as an ABEND or as 0);
- U0042 and S0C4, both caught;
- a test hook that makes `try()` fail, and one that ABENDs outside `try()`;
- a child ended by `exit` (S13E).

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
- **R0, pinned platform:** libc370 `fcde4e88` `cthread_create_ex`, `CTHREAD`, `cthread_detach`, `cthread_delete`. Licence BSD-style (`LICENSE` at the pin; already a pinned dependency). **Selected, on condition.** It is measured (EXP-001, 977 subtasks). Its binding to the shell's own driver holds only with OSE's pre-ATTACH check (§1), because `@@CRT0` ignores the IDENTIFY return code.
- **R0, MVP packages in the lock** (NJE38, ISPF, ISPTHEME, OPNTERSE, REVIEW, DFSPC, DALCDS, DUCBD, CCOMPR, FINDSRCH, ISPOPT5, ULXL01, WRLDWTCH, MACLIB): none provides process management (by name and description). Not selected.
- **Public process libraries for MVS 3.8j:** none is among the pins, and none was searched for outside them. Recorded as *deferred*, to revisit if phase 2 hits a gap that a library would fill.
- **Authorized audit surface (ADR 0012 item 5):** no new authorized code, SVC or APF change. The SVC 244 window's contents are unchanged, and rule 1 keeps child code out of it.

## 7. Phase 2 (only after review and the human's approval)
- **Code:** `src/process/` (table, spawn, wait, reap, the thread function); OMVS changes in `omvs.c` (`&`, `wait`, `$!`, the window rule, exit and recovery) and `omvsexec.c` (split steps 1–4 and 6 from the call).
- **Guest tests** (`tests/guest/process/`):
  - acceptance 4–6;
  - H-A1 (child sees TESTAUTH during a window: test build only);
  - H-C1 and H-C2 (runtime and execution of the shell-loaded copy);
  - H-C3: the binding gate of §1 (collision, positive, address hook, latch), all fail-closed; H-C5: the `RBCDE1` oracle for the positive test, with its calibration run; H-C4: the diagnostic driver-address check;
  - the end-status rows of §5;
  - the 49/50 argv boundary;
  - two concurrent children with distinct argv and explicit `envp`/`cwd` arguments (R203-5, R203-9);
  - attention during `wait`;
  - H-I1 (concurrent TGET);
  - H-R1 (`SZERO` residue comparison);
  - refusal of a file built-in while a child runs;
  - `exit` with children alive;
  - a second spawn of a running module refused;
  - pid not reused across 20 spawns.
- **Host tests:** argv encoding (quoting, `EINVAL`, `E2BIG` by length and by word count); the environment builder (§3); the binding decision for IDENTIFY RC 0, 4, 8, X'14' and each CDE condition (§1); status decoding from the request object and the ECB; table transitions.

## Not settled here
- H-C1, H-C2, H-C3, H-C4, H-C5, H-A1, H-I1 and H-R1 (above): hypotheses with their phase 2 tests. **H-C3 and its collision test are the only binding gate; H-C4 is diagnostic.** If phase 2 cannot show that a pre-existing `CTHREAD` makes every spawn refuse, the card's escalation trigger applies (no way to ATTACH only the shell's own driver), and spawn stays closed.
- An attention wake-up for `wait` (not proposed; §3).
- Whether the prototype should switch to `SZERO=NO` (after H-R1).
- The free-storage threshold for refusing spawn (proposed 512 KiB; to confirm from the phase 2 probe).
- Concurrent spawns of one module (refused in this design).

## Phase 2 findings (2026-12-09, guest)
Measured in the guest on disposable volume `ose-g203-a` under a lease. Evidence: `artifacts/evidence/ose-203/guest/runs/<run>/run/` (`result.json`, screens, `mvslog.txt`). The passing run is `20261209T231227Z-141`: 29 required checks, all passed, plus one reported deviation; hercules rc 0. (Corrected in rework r5, R203-16: the run log printed each CHECK row twice, and the earlier count of 58 counted both copies.) This section records results; the sections above are the reviewed design and are not rewritten.

- **H-C3 (binding gate): holds.**
  - Positive (session P): IDENTIFY RC 4, not latched, one IDENTIFY.
  - Collision (session Q, LDRCT LOADs a foreign `CTHREAD` first): IDENTIFY RC 8, spawn refused with "thread driver not bound", latched; the next spawn was refused as "spawn closed", with no second IDENTIFY.
  - Address hook (session R): refused and latched (why 4).
- **H-C5 (`RBCDE1` oracle): holds.**
  - Positive: `RBCDE1` equals the CDE the walk found, the shell's minor `CTHREAD` CDE (9CB868 in run -141).
  - Calibration (gate bypassed once in session Q): `RBCDE1` named the foreign CDE, the only `CTHREAD` CDE in that session (9D3498 in run -141). Its driver address was LDRCT's EPA of the foreign module (0E7248). The two values differ, so the oracle separates the cases.
  - Run `20261209T225632Z-987` gave the same address (9D56A0) in sessions P and Q. They are separate TSO address spaces with the same layout. The calibration is therefore checked within session Q, never against another session.
- **H-C4 (diagnostic):** the driver address equals `V(CTHREAD)` for the shell's driver and differs for the foreign one (0E7248).
- **H-C1, H-C2:** shown in use. Children ran the shell-loaded copy, returned their codes (0, 7, 0–19), saw their argv, environment and `PWD`, and were reaped.
- **End-status rows (§5):** return, U0042, S0C4, `try()` failure (not run, 126) and S13E by the shell each gave the designed status.
- **Deviation: an ABEND in the child outside `try()`** (test hook 2).
  - Designed: status from the ECB, the shell continues.
  - Observed in runs `20261209T224140Z-131`, `20261209T225632Z-987` and `-141`: the shell kept its prompt, but its next terminal input of any kind (even `_echo`) ended it with "OMVST ENDED DUE TO ERROR+". The TSO session then did not answer a `CALL` for 90 s. The shell's own `try()` recovery reported "cleanup-only, retry suppressed" (`mvslog.txt`), apparently only at LOGOFF.
  - Probable mechanism (hypothesis, not verified): an ESTAI request extends to all subtasks of the task it was made for (GC28-0683-3, ESTAI section, `GC28-0683-3_*.txt:3018-3021`). The TMP's recovery for the command would then see the child's ABEND when no ESTAE of the child catches it. TSO's "?" gave no second-level message, so the completion code was not captured.
  - The window outside `try()` is libc370's driver (`@@cthrd.asm`: `@@CRTSET`, which ABENDs 801 when out of storage, and `@@CTEXIT`/`@@CRTRES`) and a few loads in the thread function. Closing it needs OSE's own ATTACH with an ESTAI, not libc370's `cthread_create_ex`. That is a design change: **human decision**.
  - JSCBAUTH is clear while any child exists (rule 1; checked at every prompt), so this end does not leave the step authorized. The JSCBAUTH probe after this end could not run (the CALL got no answer).
- **Attention during `wait` (R203-4): changed.**
  - TSO keeps a PA1 pressed during `wait` pending, and the next TGET returns RC 8 at once (runs -131, -987). A TGET NOWAIT right after the wait did not report it (run -987).
  - The shell now takes RC 8 from the first TGET after a blocking `wait` as that attention: it is absorbed, with "omvs: attention during wait ignored". Cost: PA1 at exactly that prompt needs a second press. Run -141: absorbed, and the shell answered the next command.
- **Acceptance 5:** two children ran at once with distinct environments and were both reaped; 20 spawns gave 20 distinct, increasing pids.
- **Not tested in phase 2 so far:**
  - H-A1: by rule 1, no window opens while a child exists, and the test of that refusal passes. A child seeing TESTAUTH during a window would need a hook that breaks rule 1.
  - H-I1: concurrent TGET.
  - H-R1: `SZERO=NO`; needs OSE's own ATTACH.
  - The SA03 row: a module returning with its own subtasks still attached.
