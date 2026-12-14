# Production foreground pipelines in the native shell (OSE-209 phase 1)

- **Task:** OSE-209, phase 1: design only, no code. Phase 2 (code, host and guest tests) starts only after an independent high review and the human's approval.
- **Scope:** ADR 0014 enabling card 2; PM-C as accepted in ADR 0015; **single-user lab only.** The pipe protocol, its limits and its safety decisions are OSE-204's, unchanged (ADR 0014 decision 1 moves this card before M4 as to timing only). No authorized code, no SVC or APF change, no change to the shell's STAX exit.
- **Inputs:** OSE-209 card; spec §3.1, §3.5; ADRs 0012–0015; the OSE-203 design note `docs/research/2026-12-07-process-prototype-design.md` ("OSE-203 §n"), the OSE-204 note `docs/research/2026-12-10-bounded-pipe-design.md` ("OSE-204 §n"), the OSE-208 note `docs/research/2026-12-12-libose-terminal-descriptors-design.md` ("OSE-208 §n"); the storage budget `docs/research/2026-12-11-m2-comparison-and-storage-budget.md` ("budget §n"); the shell at baseline `67233f5` (`src/omvs/omvs.c`, `omvsline.c`, `omvsargs.c`, `omvsexec.c`; `src/process/`). The consumer of this design is OSE-210 (phase 1 VERIFIED on `task/OSE-210-omvs-style-full-screen-terminal`, review r3 `d2fa9a7`, not merged): its note `2026-12-12-omvs-full-screen-design.md` ("OSE-210 §n") builds its RUNNING/INPUT state, generations and interrupt on the foreground job defined here.
- **Pinned source:** GC28-0683-3, *OS/VS2 MVS Supervisor Services and Macro Instructions*, Rel 3.7 (`artifacts/cache/ibm-docs/GC28-0683-3_…txt`, cited by text line, "txt:n", and the printed page where the extraction shows it).
- **z/OS and POSIX reference (alignment rule):** the human's direction of 2026-12-12: align with POSIX and z/OS UNIX as closely as possible. POSIX: The Open Group Base Specifications Issue 7, 2018 edition (IEEE Std 1003.1-2017), Shell Command Language, https://pubs.opengroup.org/onlinepubs/9699919799/utilities/V3_chap02.html, §2.9.2 "Pipelines" and §2.12 "Shell Execution Environment". The page was opened on 2026-12-13, but its §2.9.2 and §2.12 text could not be read verbatim (the fetch returned only a summary of that part). So this note relies on four rules, **labelled "POSIX (not quoted)"**: (1) the shell connects the standard output of each command but the last to the standard input of the next through a pipe; (2) for a pipeline not run in the background, the shell waits for the last command and may also wait for all; (3) the exit status is the last command's (the logical NOT with a leading `!`); this edition has no `pipefail`; (4) §2.12: each command of a multi-command pipeline is in a subshell environment, and as an extension any or all of them may run in the current environment. Phase 2 quotes the published text in `docs/compatibility.md` before relying on any finer point. The z/OS UNIX shell is a POSIX shell; no z/OS-specific pipeline rule is used.
- **Labels:** **documented** (a pinned source says it), **observed** (an OSE run measured it, with its run id), **hypothesis** (neither; the phase 2 test that settles it is named).

## Summary of the design

1. **Syntax.** An unquoted `|` splits a command line into stages, using the OSE-104 quoting rules unchanged (`'…'` and `"…"`, no backslash). `a|b` is a pipeline. An empty stage (leading, trailing or `||`), **any unquoted `&` other than one at the very end of a line without `|`** (R209-1), and any built-in in a stage are refused with a syntax message and status 2, before anything is started.
2. **Every external command line is a foreground job** (decision P1, recommended (a)): a simple command is a one-stage job, spawned with fds 0–2 the terminal and waited for, as OSE-203 §3 already said ("a command without `&` is spawn plus wait") and as OSE-210's RUNNING state requires. M1's on-task `ext_run` path is no longer used for commands typed at the prompt.
3. **Spawn order: right to left.** The last stage first (fd 1 the terminal), each earlier stage with the write end of the pipe its right neighbour reads; at most one pipe is created per spawn. A refused stage closes the handles the shell still holds, so every stage already started sees end of file on its input; stages to the left of the refused one are not started (one documented divergence). Because a started stage need not end on EOF, the shell waits for them at most `T_end` (5 s) and then ends **only this job's** stages (`ose_end_set`, R209-2), so a failure of the shell's own start-up never leaves it waiting without bound.
4. **Waiting: only on the job's own pids.** A new `ose_waitset(pids, n, …)` blocks on the end ECBs of the job's live stages and reaps each **as it ends** (OSE-204 §4's fallback needs this). It never reaps a background child, so `wait $!` keeps working.
5. **Status:** the last stage's, as POSIX (rule 3); 134 for a stage that ABENDed, 126/127 for one that was not run. The shell prints M1's messages for each stage that ended abnormally or with a nonzero status, and nothing for a clean end.
6. **Attention** during a foreground job is absorbed by the shell as for `wait` (OSE-203 §3); a stage in a terminal `read` gets `EINTR` (OSE-208 H-T1, observed). Apart from the start-up failure case, there is no forced end in line mode: a stage that ignores EOF or `EPIPE` keeps the job waiting, as any command that never ends does today; OSE-210 F1 adds a forced end, which uses the same job-scoped `ose_end_set`.
7. **One instance per module name** (ADR 0013 decision 4) is **kept**: `cat | cat` is refused before anything starts, with a message naming the rule. The loading change that would lift it is described (§6) and proposed as its own card, not done here.
8. **Limits:** a job needs one slot per stage and one live pipe per `|`; 8 slots and 4 pipes give **at most 5 stages**. The shell checks the free slots and pipes first and refuses a job that cannot fit, with the numbers.
9. **`_pipe` and `_fg` stay** as test-build hooks for the OSE-204 and OSE-208 suites.

## 1. Facts this design builds on

| Id | Fact | Source | Label |
|---|---|---|---|
| P-1 | Every child is a subtask spawned by `ose_spawn(pid, path, argv, envp, cwd, fds)`; `fds[0]` may be a pipe read-end handle, the terminal (0) or `OSE_SPAWN_NULL`; `fds[1]` a write-end handle or the terminal (1); `fds[2]` must be 2. A successful spawn consumes the handles; a refused one leaves them with the shell. | `src/process/process.h:186-199`; OSE-204 §5; OSE-208 D2 | documented (code) |
| P-2 | The process table has 8 slots (`PR_SLOTS`); at most 4 shell pipes are live (`ose_pipnew` returns `EMFILE` beyond). | `process.h:22`, `:197-201`; OSE-204 human decision 2026-12-11 | documented (code) |
| P-3 | `prt_alloc` refuses a module name that is already live in the table (`EAGAIN`, "already running"); OSE-103 step 1 refuses a name already on the job pack queue (`EACCES`, "a module of that name is already loaded"). | `src/process/prtab.c:32-33`; `src/omvs/omvsexec.c:252-253`; `prspawn.c:443` | documented (code) |
| P-4 | Each spawn first needs a contiguous 512 KiB conditional GETMAIN (`room()`), else `EAGAIN`, "less than 512 KiB of private storage free". | `prspawn.c:50, 323-338, 427` | documented (code) |
| P-5 | `ose_waitpid(-1, …)` reaps **any** child, background ones included; it blocks on `WAIT 1,ECBLIST=` over the end ECBs of the RUNNING slots that match. | `prspawn.c:601-635` | documented (code) |
| P-6 | `_pipe` spawns the reader first, closes both handles if the reader is refused and the write end if the writer is refused, and reaps with `ose_waitpid(-1)` as each ends. | `src/omvs/omvs.c:691-749` | documented (code) |
| P-7 | A command line typed at the prompt without `&` runs today through M1's `run_external`: `ext_run` on the **shell's own task**, PARM = the rest of the line unsplit, no descriptor map; so libose's fds 0–2 are `EBADF` in it (OSE-208 §7, R208-4). OSE-203 §3 had said "a command without `&` is spawn plus wait"; phase 2 of OSE-203 kept M1's path. | `omvs.c:384-461, 837-877`; OSE-203 §3; OSE-208 §7 | documented (code, note) |
| P-8 | `run_line` strips a trailing `&` before anything else; `line_classify` treats a line starting with `exit` as the `exit` built-in (`exit \| x` is LINE_BADEXIT today) and a line starting with `_` as a test hook. | `omvs.c:822-849`; `omvsline.c:22-49` | documented (code) |
| P-9 | `sh_split` splits words in place at blanks/tabs, `'…'` and `"…"` quote, adjacent parts join; no backslash, no `$` expansion. | `omvsargs.c:1-46` | documented (code) |
| P-10 | Attention while the shell is not in TGET is absorbed; `g_after_wait` takes RC 8 from the first prompt TGET after a wait as that attention. A child in a terminal `read` gets −1 `EINTR` on attention (H-T1). | `omvs.c:544-590, 961-967`; OSE-208 run `20261213T115719Z-20462` | documented; observed |
| P-11 | "If the load module is not reusable, a LOAD macro instruction will always bring in a new copy of the load module." cc370's link default since cc370#100 is neither RENT nor REUS. | GC28-0683-3 txt:1851-1852 (Program Management, the page footed "Program Management 27"); `docs/research/2026-11-26-toolchain.md` (AMODE/RMODE row) | documented |
| P-12 | DELETE lowers the responsibility count "for the copy"; the text does not say which copy a DELETE by name affects when the task has LOADed two copies of one name. | GC28-0683-3 txt:1870-1877 | documented (silence) |
| P-13 | OSE-210 polls the end ECBs of "the foreground job's processes" in RUNNING and tags input and interrupts with a foreground generation set "before spawning a foreground job"; it promises an interrupt to every foreground process with a `TTY` fd and asks OSE-209 to confirm how a job is formed. | OSE-210 §3, §6, §7 "Generations", "Not settled here" | documented (verified note) |

## 2. Syntax

### Where pipeline parsing sits
`shell()` keeps its order: `line_classify` first (empty line, `exit`, `_` hook), then `run_line`. Two changes (P-8):
- `line_classify` returns a new `LINE_PIPE` for any line that holds an **unquoted** `|` and does not start with `_`, **before** the `exit` test. So `exit | cat` is a pipeline with a built-in in it (refused below), not a bad `exit` operand. A `_` hook line is unchanged (hooks keep their own quoting, e.g. `_pipe '…' '…'`).
- **The `&` rule (R209-1)** replaces M1's `strip_amp` test, for every line that is not a `_` hook: the line is scanned once with the quote rule (below); an unquoted `&` is accepted only as the last non-blank character of a line that holds no unquoted `|`, where it makes a background simple command, as today. Every other unquoted `&` is a syntax error, status 2, nothing started. A quoted `&` is a word character.

### The splitter (pure C, host-tested)
`sh_stages(char *line, char **stage, int max, int *bg)` scans with `sh_split`'s quote rule. It cuts at each unquoted `|`, in place, and recognises each unquoted `&`. It returns the number of stages, or one of: `SH_PIPE_EMPTY` (a stage with no word: leading `|`, trailing `|`, `| |`, or `||`), `SH_PIPE_QUOTE` (an unclosed quote), `SH_PIPE_TOOMANY` (more than `max`), `SH_PIPE_AMP` (an unquoted `&` anywhere but the end of a one-stage line: leading, in the middle, adjacent to a word inside the line, doubled, or anywhere in a line with `|`), `SH_PIPE_BGPIPE` (a trailing `&` on a line with `|`). A trailing `&` on a one-stage line is removed and sets `*bg`. Each stage is then split by `sh_split` as a command's words. Every line except a `_` hook goes through it, built-in lines included, so `&` means the same everywhere.

| Input | Result | POSIX |
|---|---|---|
| `a \| b`, `a\|b`, `a \|b` | 2 stages | same |
| `echo 'x\|y' \| b`, `a "\|" \| b` | quoted `\|` is a word character: 2 stages | same |
| `\| a`, `a \|`, `a \| \| b` | syntax error, status 2 | `\| a` error; interactive `a \|` asks for more input (PS2); OSE has no continuation line: **divergence** |
| `a \|\| b` | syntax error: `\|\|` (an AND-OR list) is not supported | `\|\|` is OR: **not provided** (non-goal) |
| `a \| b &` | `SH_PIPE_BGPIPE`: "background pipelines are not supported" (card non-goal) | a background pipeline |
| `a & \| b`, `a \| & b`, `a&\|b` | `SH_PIPE_AMP`: syntax error | same (an `&` before `\|` ends a list; `\| &` is an error) |
| `a &`, `a&` | background simple command (as today) | same |
| `& a` | `SH_PIPE_AMP`: syntax error | same |
| `a & b`, `a&b`, `a && b` | `SH_PIPE_AMP`: syntax error | `a & b`: two commands, `a` in the background; `&&`: AND list. **Not provided** (lists are non-goals) |
| `echo 'a&b'`, `x "&"`, `a '&' \| b` | quoted `&` is a word character | same |
| `echo a&b` (a built-in) | `SH_PIPE_AMP`: syntax error; M1 printed `a&b` | `echo a` in the background, then `b`: **divergence** (refused, not run as two commands) |
| more than 5 stages | refused before any spawn (§5) | no such limit |

The host tests take every row of this table, plus leading, middle, trailing, adjacent (`a&|b`, `a|&b`) and quoted (`'&'`, `"a&b"`, `'|&'`) ampersands, for one-stage and multi-stage lines. The guest suites type `&` only at the end of a line (`line &`), so their oracles do not change.

### Built-ins in a pipeline
POSIX (not quoted, rule 4) runs each stage of a multi-command pipeline in a subshell environment, or, as an extension, in the current one; with a subshell, `cd /x | cat` changes nothing and `exit | cat` exits only the subshell. OSE has no subshell and the shell cannot hold a pipe end itself (OSE-204 "Not settled here": M4). **Proposed:** any stage whose first word is a built-in (`cmd_find`), `wait` or `exit` is refused before anything starts: "omvs: cd: a built-in cannot run in a pipeline", status 2. This is the rule `&` already applies (`omvs.c:627-632`). Divergence: `echo x | b` is refused, where POSIX runs it; an `echo` module would lift it (ADR 0014 utilities).

### Words of a stage
Each stage's words go to `ose_spawn` as `argv` (encoded by `pr_argv_parm`: words joined by blanks, a word with a blank or an empty word double-quoted, a word with a double quote `EINVAL`; at most 49 words and 100 characters, OSE-203 §3). For a simple command this replaces M1's unsplit PARM (P-7); the difference is in §7, decision P1.

## 3. The foreground job

**Definition.** A foreground job is the set of processes started from one command line typed without `&`: one per stage. The shell starts them (§4), waits for them (§5), and is back at the prompt only when every one of them has been reaped. This is the unit OSE-210 tags with a generation (P-13): OSE-210 step 1 ("before spawning a foreground job sets `gen`") is the start of §4 below, and its step 4 ("when the last process of the generation has been reaped") is the end of §5. Nothing in this card stores a generation; OSE-210 adds it to the job record.

**Job record** (shell-internal, `src/omvs/`): the stage count, for each stage its pid (0 if not started), command word and end (`PR_EXIT`), and the job's status. At most 5 stages. It lives on the shell's stack for the duration of the job.

**Descriptors per stage** (OSE-208 D2 and §7):

| Stage | fd 0 | fd 1 | fd 2 |
|---|---|---|---|
| first (and only, for a simple command) | the terminal | the write end of pipe 1, or the terminal if it is also the last | the terminal |
| middle stage k | the read end of pipe k−1 | the write end of pipe k | the terminal |
| last | the read end of the last pipe | the terminal | the terminal |

So a job has at most one terminal reader (the first stage), which keeps OSE-210's single-waiter rule for its input slot by construction (OSE-210 §7). Every stage's fd 2 is the terminal, so error lines of all stages interleave by line, as on POSIX.

**Environment:** `build_env()` once per job; every stage gets the same envp and cwd (as each POSIX stage inherits the shell's environment).

## 4. Starting a job

### Checks before anything is started (no side effect)
In this order, each refusal with status 2 unless stated:
1. syntax (§2);
2. no stage names a built-in, `wait` or `exit` (§2);
3. every stage's command word resolves in the registry (`reg_resolve`); else "omvs: x: command not found", **status 127, nothing started** (see divergence below);
4. no two stages resolve to the same module: "omvs: cat: one module cannot run twice at the same time (ADR 0013); not started", status 126 (§6);
5. free slots ≥ stages and free pipes ≥ stages − 1, from `ose_proc_status` (`children`, `pipes`): else "omvs: a pipeline of N stages needs N processes and N−1 pipes; F processes and P pipes are free", status 126;
6. `auth_end()` clear (never start a child authorized), as every spawn path does (`omvs.c:633-634`).

**Divergence (check 3):** POSIX starts the other stages of `nosuch | cat`; `cat` then reads end of file and the pipeline's status is `cat`'s (0). OSE refuses the whole line with 127 before starting anything. Reason: a registry miss is known before any spawn, and starting the rest only to have them read EOF or fail with `EPIPE` costs slots, storage floors and residue risk for no output. The status differs (127, not 0); the message is the same as POSIX's. Phase 2 lists this in `docs/compatibility.md`.

### Spawn order (generalises `_pipe`, P-6; OSE-204 §5)
Right to left, so that no writer ever starts without its reader:
1. If the job has more than one stage, `ose_pipnew(&rd, &wr)` for the last pipe; spawn the **last** stage with `{rd, 1, 2}`. The shell now holds `wr`.
2. For each earlier stage k, from right to left: if k is not the first stage, `ose_pipnew` for pipe k−1; spawn stage k with `{rd(k−1) or 0, wr(k), 2}`. Its `wr(k)` is consumed; the shell holds `wr(k−1)` (if any).
3. After the first stage starts, the shell holds no handle.

At most one pipe exists that no started child holds (the one just made), so the 4-pipe limit is reached only by the job's own `|`s (check 5 guarantees they fit).

### A refused spawn (generalises OSE-204 §5)
A stage can still be refused after the checks: `EAGAIN` (its module already running in the background, P-3; storage floor, P-4; table full because a background spawn raced, which cannot happen while the shell runs one job), `EACCES` (OSE-103 steps 1–4, the binding check), `E2BIG`/`EINVAL` (its words), `EPERM` (JSCBAUTH). Then:
- the shell closes every handle it still holds (`ose_pipcls`): the write end its right neighbour reads, and the pipe it made for this stage, if any. The right neighbour sees end of file at once (OSE-204 §3). A **cooperative** stage then ends, closes its own write end, and the EOF passes down the line;
- stages to the left of the refused one are **not started**;
- the shell prints `omvs: x: not started: <reason>` (as `_pipe` does, `omvs.c:684-686`);
- **bounded end (R209-2).** EOF does not make a stage end: a registered program may ignore its input, keep running after EOF, or loop after `EPIPE`. A failure in the shell's own start-up must not leave the shell waiting for ever. So, after a refused spawn, the shell polls the started stages with `ose_waitset(…, PR_WNOHANG)` and `usleep` (a plain STIMER WAIT with no exit, as OSE-210 §3 uses) for at most **`T_end` = 5 s**, reaping each that ends. If any is still running then, it prints `omvs: ending the started commands of this pipeline (pids …)` and ends them with **`ose_end_set`** (below), then reaps them (S13E, OSE-203 §4). The job's status is then 126 or 127 for the refusal (the started stages did not finish their work), whatever the last stage would have returned.

**`ose_end_set(const int *pids, int n)`** (new, `src/process/prspawn.c`): the job-scoped form of `ose_end_all` (`prspawn.c:669-712`). It ends **only the listed live children**; background children are neither ended nor reaped.
- **Pipes first:** before its first DETACH it sets `FORCED` on every shell pipe an end of which was given to a listed child (a new `spt_force_set`, the subset form of `spt_force`). It first checks that **no end of those pipes is held by a child outside the list**; if one is, it ends nothing and returns −1 `EBUSY` (the shell then keeps waiting, and says so). By construction (§4 spawn order) a job's pipes connect only that job's stages, so the check cannot fail unless the table is corrupt.
- **Why this keeps OSE-204's force rule:** `FORCED` exists so that nobody POSTs the ECB of a task DETACHed in WAIT (H-P1, S202 observed). `ose_end_all` relies on ending **every** child; `ose_end_set` relies on ending **every holder of the forced pipes**, which the check proves. After it, no live task holds an end of a forced pipe, so no waiter of those pipes remains and no POST is needed. The protocol (flags, CS, wake) is unchanged; only the set of pipes forced is narrower. Raised for the reviewer under the card's escalation trigger "OSE-204's protocol"; this design does not consider it a protocol change.
- Then, for each listed RUNNING child, DETACH and the same bookkeeping as `ose_end_all` (`forced`, `detach_rc`, `spt_detached`, S13E recorded); a DETACH that does not return 0 ends the shell fatally as today (R203-13).
- Cost: the forced-end residue, up to 480 KiB of the largest block per stage ended (budget §2/§3, revised 2026-12-13 after phase 2 measured 480 KiB for one forced end; review r4 R209-4; 488 KiB since OSE-210, 2026-12-14). It is paid only after a start-up failure **and** a stage that ignored EOF for `T_end`.

**Divergence:** POSIX would start the stages left of a refused one; their writes would fail (`EPIPE`, with `SIGPIPE` ending them). OSE has no `SIGPIPE`, so they would run to their end with failing writes; not starting them is observably close and costs nothing.

### Status of a job with a refused stage
- The **last** stage refused (it is spawned first): nothing is running; status 127 if `ENOENT`, else 126.
- An earlier stage refused: if every started stage ended within `T_end`, the status is the last stage's (POSIX: the last command's); if the shell had to end them, 126/127 for the refusal.

## 5. Waiting for a job

### `ose_waitset` (new, `src/process/prspawn.c`)
`int ose_waitset(const int *pids, int n, int *status, int options, PR_EXIT *info)`: as `ose_waitpid` (P-5), but over the listed pids only: reap one of them that has ended, else (without `PR_WNOHANG`) `WAIT 1,ECBLIST=` on the end ECBs of the listed RUNNING slots. Returns the reaped pid, 0 (`PR_WNOHANG`, none ended), or −1 `ECHILD` if none of them is a child. It never reaps a pid not in the list.

**Why not `ose_waitpid(-1)`** as `_pipe` does: it would reap a background child that ends during the job and print its `[pid]` line; a later `wait $!` would then find no such child and report 127 (`omvs.c:584-588`). POSIX keeps a background job's status for `wait`. `ose_waitset` keeps background children for `wait`, with one more ECB-list builder and no new state. OSE-210's RUNNING loop uses the same call with `PR_WNOHANG` (it polls instead of WAITing, OSE-210 §3 step 4).

### The wait loop
The shell calls `ose_waitset` over the job's started pids until all are reaped, **reaping each as it ends**: OSE-204 §4's fallback (a failed `pr_thread` cleanup is repaired at the reap, waking a stranded peer) needs the reap as soon as the failed child's task has ended. For each reaped stage it records the end in the job record and checks JSCBAUTH (`report_end` does it today, `omvs.c:540-541`; it moves to a shared helper). Then `g_after_wait = 1` (P-10).

### What the shell prints and the job's status
- For a stage that **ABENDed**: `omvs: x: ended by ABEND Sxxx` / `Unnnn` (M1's text, `omvs.c:444-447`).
- For a stage that was **not run** after its spawn (`PR_END_NOTRUN`, OSE-203 §5): `omvs: x: not run`.
- For a stage that ended with a **nonzero status**: `omvs: x: exit status n` (M1's text, `omvs.c:448-449`).
- A clean end (status 0): nothing. No `[pid]` lines for a foreground job (POSIX prints none; `[pid]` stays for `&` and `wait`).
- In stage order (left to right), after the job is reaped, so the lines of concurrent stages do not interleave with the shell's.
- **Job status** (`g_status`): the last stage's: its exit status & 255, 134 if it ABENDed, 126 if not run. POSIX (rule 3): the last command's status. The shell waits for every stage, which rule 2 allows. A leading `!` is not provided: it is read as a command word, which is not registered, so check 3 refuses the line (127). Divergence, listed in `docs/compatibility.md`.

For a one-stage job this prints exactly what M1 prints today for the same ends, so M1's guest oracles for those lines keep their text (§7).

### Attention during a job
- The shell is in `ose_waitset` (a WAIT on ECBs), not in TGET: attention is absorbed as for `wait` (OSE-203 §3, R203-4; P-10).
- A stage in a terminal `read(0)` (only the first stage has one) gets −1 `EINTR` (OSE-208 H-T1, observed). A stage writing to the terminal may see one write fail with `EIO` (OSE-208 finding 4, H-T3 false, observed). Stages that only use pipes see nothing.
- After the job, the first prompt TGET's RC 8 is taken as that attention (`g_after_wait`).
- **No forced end in line mode, except after a start-up failure (§4).** Once every stage has started, a job whose stages never end keeps the shell waiting until LOGOFF, exactly as `wait` and an M1 foreground command do today (OSE-203 §3). This includes **the peers of a stage that ended**, normally or by an ABEND: the reader of an ended writer sees EOF and the writer to an ended reader gets `EPIPE` (OSE-204 §4), but neither is made to end; without `SIGPIPE` (non-goal) a writer that ignores `EPIPE` runs on. Stated as a limit in `docs/compatibility.md`.
- **OSE-210 F1** (accepted 2026-12-13) adds the per-process interrupt flag and the second-interrupt forced end; its forced end should use **`ose_end_set` over the job's pids**, not the `exit`-twice path (`ose_end_all`), which would also end background children. Recorded for OSE-210 phase 2.
- **Interrupt scope for OSE-210 (P-13, its "Not settled here"):** this design forms a job exactly as OSE-210 §6–§7 assume: all stages share the job's generation; stages with a `TTY` fd are the first (fd 0, fd 2), the last (fd 1, fd 2) and every middle stage (fd 2). So **every stage has a `TTY` fd (fd 2)** and gets OSE-210's interrupt; "none to all-pipe stages" does not arise, because no stage is all-pipe. Recorded for OSE-210 phase 2; no wider interrupt is asked for.

### `exit` and `wait` with a job running
- In line mode the shell reads no command while a job runs, so `exit` and `wait` cannot be typed during it. `exit` with **background** children keeps OSE-203's refuse-once rule.
- `wait` (no pid) waits for background children only; a foreground job's stages are never in its scope, because the job is fully reaped before the prompt.
- Every way out of the shell (recovery, the fatal end) ends and reaps all children through `ose_end_all`, as today; a job interrupted that way is ended with them (OSE-203 §4).

## 6. One instance per module name

### Keep (proposed for this card)
`cat | cat` is refused at check 4 (§4) before anything starts. A module running in the background makes the same name refused at its spawn (P-3), through the refused-spawn path. Documented in `docs/compatibility.md` and in the message. Utility authors can link one source under two names (as PIPEW/PIPER and TTYT/TTYR do) where a self-pipe matters.

### The loading change that would lift it (proposal for its own card, not done here)
- **What MVS does** (P-11, documented): a module linked neither RENT nor REUS (cc370's default) gets **a new copy for every LOAD**. So MVS itself allows two copies; OSE's own checks refuse them: OSE-103 step 1 refuses a name already on the job pack queue, step 4 identifies "the" new CDE by name (`ext_jpa_find(member)`, `omvsexec.c:262`), and `prt_alloc` refuses a live name (P-3).
- **What a change would need:**
  1. step 1 relaxed to "refuse only a copy not loaded by this shell" (a CDE the shell's own table does not account for), keeping R103-1's guarantee that the copy run is the one fetched from the OSE library;
  2. step 4 identifying the new copy by the **entry point LOAD returned** among several CDEs of one name, not by name;
  3. the reap's DELETE releasing **that** copy: DELETE is by name, and the manual does not say which copy's count it lowers when one task has loaded two copies (P-12). **Hypothesis H-L1:** DELETE by name with two copies loaded by the same task lowers the count of the copy most recently loaded (or of the first one found on the queue); either answer must be observed before design;
  4. `prt_alloc` allowing a live name.
- **Risk:** this touches the R103-1 guarantee (the copy run is the one OSE fetched) and the reap's storage accounting, both reviewed security-relevant paths. It needs its own phase 1 note, a guest probe of H-L1, and independent high review (ADR 0013 escalation: "change ADR 0013's binding or one-instance rule"). **Not proposed for OSE-209.**

## 7. Simple commands as one-stage jobs (decision P1)

P-7 shows that a simple command typed at the prompt still runs through M1's on-task path, with no descriptor map, so a utility's `read(0)`/`write(1)` are `EBADF` there; only `_fg` (test build) gives a child the terminal on fds 0 and 1. OSE-210's RUNNING state polls "the foreground job's processes" (P-13), which an on-task call cannot provide: the shell is inside the module until it returns.

**Decision P1** (human):

| Option | What | Cost |
|---|---|---|
| (a) (recommended) | Every external command line without `&` is a foreground job (§3–§5); a simple command is a one-stage job: spawn with `{0, 1, 2}`, wait, report. `run_external`/`ext_run` stay for nothing typed at the prompt; kept only if a test hook needs them. | A slot and the 512 KiB floor per command (P-4): with 8 background children, a simple command is refused (`EAGAIN`, message). Arguments are encoded from words (§2): a word with a double quote is refused (`EINVAL`), where M1 passed the raw text. M1 guest oracles that read `_status` (`RUNS`, `RC`, `LOADCODE`, `REFUSED`, P-7) and the refusal texts of `EXT_*` change; phase 2 updates those oracles and keeps every M1 behaviour check (refusal of a preloaded module, `_swap`, never authorized) on the spawn path, which runs the same OSE-103 steps 1–4 (`prspawn.c:443`). |
| (b) | Keep M1's path for simple commands; only lines with `\|` are jobs. | A program behaves differently alone and in a pipeline (`EBADF` on fds 0–1 alone). OSE-210 phase 2 would have to make this change itself. |

POSIX and z/OS run every command as a process; (a) aligns with that and with OSE-203 §3's own statement.

## 8. Limits

| Limit | Value | Source | When exceeded |
|---|---|---|---|
| stages per job | 5 (8 slots, 4 pipes: min(8, 4 + 1)) | P-2 | check 5, before any spawn |
| free slots / pipes | 8 − children, 4 − live pipes (background children and their `_pipe -b` pipes count) | `ose_proc_status` | check 5, with the numbers |
| words per stage | 49 after `argv[0]`, 100 characters of PARM | OSE-203 §3 | that stage refused (`E2BIG`) at its spawn, refused-spawn path |
| line | 255 bytes (TGET) | OSE-208 | unchanged |
| storage | 512 KiB contiguous free before each spawn | P-4 | that stage refused (`EAGAIN`), refused-spawn path |

**Hypothesis H-F1:** a 5-stage job (5 concurrent children, 4 pipes) starts under the 512 KiB floor in a fresh session and moves a 64 KiB pattern intact. Budget §2 records no run with more than 2 concurrent children (R205-1), so this is unmeasured. **Test F-5** (acceptance 3).
**Hypothesis H-F2:** the time from Enter to the first stage's first output for a one-stage job (spawn + IDENTIFY check + LOAD + ATTACH) is under 1 s on the lab guest. Measured, reported; not a gate. **Test F-T.**

## 9. Storage and residue

- Per job: the job record (under 200 bytes, shell stack), one OSE-203 slot per stage (about 8.4 KiB each, OSE-203 §3), one 4144-byte pipe object per `|` (OSE-204 §1). All freed at the reaps; nothing outlives the job.
- A stage whose ABEND is caught by `try()` (every OSE module runs inside it) left **0 KiB** on both figures in every measured run (budget §2), and acceptance 3 requires 0/0 for it. EXP-004's 280 KiB of total free storage is for an **uncaught** end, which in the prototype is only an ABEND outside `try()` and ends the shell (budget §2, OSE-203 `p_abend_outside`); it does not apply to a stage. A forced end (only through OSE-210 F1 or the shell's own end) costs up to 480 KiB of the largest block and 280 KiB of total free storage (budget §2/§3; 480 revised 2026-12-13, R209-4). No new residue source. **Revised 2026-12-14 (OSE-210, human decision): 488 KiB of the largest block.** With the OSE-210 shell (screen model, full-screen calls and channel linked into OMVS/OMVST), case `fe` left 488 KiB of the largest block and 264 KiB of total free storage in both runs `20261214T150744Z-14208` and `20261214T160904Z-15195`; in line mode no terminal ring or attachment is allocated per child, so the difference is attributed to the larger shell module (not isolated).
- Acceptance 3 checks `_pstatus` after every case: live pipes 0, pipe bytes 0, children 0, and the free private area back to its level apart from documented abnormal-end residue, checked on both figures (R209-4): after a forced end (F-E) total free (TOTALK) at most 280 KiB and largest block (FREEK) at most 480 KiB lower (488 KiB since OSE-210, see above); after a caught ABEND (F-A, `try()` returns) and every other case, 0 and 0, as every caught ABEND measured (budget §2; R209-5).

## 10. Authorization (unchanged rule)

No SVC 244 window while any child exists (ADR 0013 decision 2): a job's stages are children, so file built-ins are refused while a job runs, which cannot be typed during it anyway (§5), and the job is fully reaped before the prompt. Every spawn is preceded by `auth_end()` and every reap by the JSCBAUTH check. No authorized code. Escalation triggers: the design changes neither ADR 0013's binding or one-instance rule nor the authorization rule, and no stage can run while the shell holds JSCBAUTH. `ose_end_set` forces a subset of pipes (§4); this design argues it keeps OSE-204's protocol unchanged and raises it for the reviewer.

## 11. Reuse check (ADR 0012)

**Level: full evaluation** (ADR 0012 decision 1: a parser beyond a trivial helper, user-facing syntax). Candidate order R0 first (decision 2).

- **R0 (selected):** `sh_split` (OSE-104, `omvsargs.c`, 46 lines) for quoting; `_pipe` (OSE-204) for spawn and cleanup order; `ose_waitpid` and `ose_end_all` for the wait and the end (generalised to `ose_waitset`, `ose_end_set`); M1's messages. The new parsing is `sh_stages` (§2), a scan of one line for unquoted `|` and `&` under the existing quote rule: R4 on top of R0, estimated under 80 lines plus its host tests' table.
- **R1:** no MVS-ecosystem shell parser among the pins (`dependencies.lock.json`: libc370, ufsd, maclib370, MVP packages, brexx370); the register's earlier searches (OSE-018, OSE-105, OSE-203) found none. BREXX is a REXX interpreter, not a shell grammar.
- **R2/R3 public shells**, each read from a shallow clone of its primary repository on 2026-12-13 (clones kept outside the repository; only text was read, nothing built or run). Licence text was read at the pinned commit.

| Candidate | Source, pin | Licence evidence (at the pin) | Parser separability | Fit (ADR 0012 decision 4) | Decision |
|---|---|---|---|---|---|
| mrsh | https://github.com/emersion/mrsh, `4c81598721bc5eeb28f9faa818b3102d0471b7f6` (2024-03-10) | `LICENSE`: "MIT License / Copyright (c) 2018 emersion" | **Separable**: `parser/` (`parser.c` 370, `program.c` 1364, `word.c` 917, `arithm.c` 534 lines) builds an AST (`ast.c` 1292) and includes only `ast.h`, `parser.h`, `<mrsh/buffer.h>`, `<mrsh/arithm.h>` and the C library; `fork()` appears only in `shell/` and `builtin/` (`shell/task/pipeline.c:62`, `simple_command.c:55`, `redir.c:71`). | **Names:** 103 external `mrsh_` functions in the parser, AST and buffer code; truncated to 8 characters they collide in groups of up to 20 (`MRSH_WOR` 20, `MRSH_COM` 16, `MRSH_PAR` 13), so every one needs renaming (an R3 patch over about 4 500 lines). **Dialect:** `c_std=c99` (`meson.build:8`), `-std=c99 -pedantic` (`configure:198`); cc370's coverage of its C99 use is untested. **Semantics:** a full POSIX grammar (AND-OR lists, `;`, redirections, here-documents, `$` expansion, backslash quoting: `word.c:96, 485`), most of which OSE cannot execute; its quoting differs from OSE-104's (no backslash there), so typed lines would change meaning. README: "This project is a work in progress". Storage: a heap AST per line (24-bit; not measured). | **Rejected for this card at desk review**: the needed capability (split at unquoted `\|` and `&` under OSE-104 quoting) is a small fraction of it, and the rename patch alone is many times the R4 code. **First candidate** when M4 needs the grammar (ADR 0014 decision 7 already names it). |
| dash | https://git.kernel.org/pub/scm/utils/dash/dash.git, `0a896bfccbefdd5e79ae8ef6061f7e17e20c03f4` (2026-11-11) | `COPYING`: BSD-style (the Regents of the University of California; Christos Zoulas; Herbert Xu), plus a GPL-2-or-later notice for `mksignames.c` ("This file is not directly linked with dash. However, its output is.") | **Not separable**: `src/parser.c` (1816 lines) includes 20 shell headers, among them `exec.h` (`find_builtin`), `jobs.h`, `var.h`, `expand.h`, `input.h`, `alias.h`, `myhistedit.h` (`parser.c:45-72`); its node types are generated by `mknodes.c` from `nodetypes`. | A full shell with fork and job control (ADR 0009); generated sources; GPL-covered generator output to resolve (ADR 0012 decision 6). | **Rejected at desk review**: the parser is bound to the shell's runtime (as the register already found for its lexer, OSE-018, OSE-105). |
| BusyBox `ash` | https://git.busybox.net/busybox, `cbd1f58e998261938eea291f8eb8bcc1353c0821` (2026-12-13) | `LICENSE`: "BusyBox is distributed under version 2 of the General Public License"; `shell/ash.c` header: "Licensed under GPLv2 or later" | **Not separable**: one file, `shell/ash.c`, 15 370 lines, parser and executor together; `//config: depends on !NOMMU` (fork required). | Copyleft (a human decision, ADR 0012 decisions 6 and 7(d)); needs fork. | **Rejected at desk review.** |
| OpenBSD `ksh` (pdksh) | https://github.com/openbsd/src (mirror), `bin/ksh` at `8ce620f9e359f8702902e57890743ae87de338a4` (2026-12-13) | `bin/ksh/LEGAL`: "The vast majority of the code that makes pdksh is in the public domain"; the exceptions it lists are "[REMOVED]"; `syn.c` has no licence header. | **Not separable**: `syn.c` (903 lines) includes `sh.h` and `c_test.h` and uses the shell's globals (`source`, `yylval`, `genv`, `herep`); lexer `lex.c` 1694 and `tree.c` 687 lines; `jobs.c` and `exec.c` alongside. | ksh grammar beyond POSIX; shell globals; fork-based executor. | **Rejected at desk review.** |

- **Register:** `docs/research/reuse-candidates.md` gains a section "Shell pipeline syntax (OSE-209)" with these rows (ADR 0012 decision 7(e)).
- **Reconsider when** M4 plans the full shell grammar (lists, redirections, expansions): start with mrsh's `parser/`, measuring the rename patch, cc370's C99 coverage and the AST's storage.

## 12. Phase 2 (only after review and the human's approval)

| File | Change |
|---|---|
| `src/omvs/omvsargs.c`, `omvs.h` | `sh_stages` and its codes (§2); pure C. |
| `src/omvs/omvsline.c` | `LINE_PIPE` before the `exit` test (§2). |
| `src/omvs/omvs.c` | `run_job`: checks (§4), right-to-left spawn, refused-spawn cleanup, wait loop and messages (§5); P1 (a): simple commands through `run_job`; `&` with `\|` refused. `_pipe` and `_fg` unchanged. |
| `src/process/prspawn.c`, `process.h` | `ose_waitset` (§5); `ose_end_set` (§4). |
| `src/ipc/osepipe.c`, `osepipe.h` | `spt_force_set`: `FORCED` on the pipes given to a set of slots, after checking that no end is held outside the set (§4). |
| `tests/guest/ipc/pipet.c`, `build.sh`, `omvsreg.c` (test registry) | a filter mode `pipew c` (copy fd 0 → fd 1, SHA of what passed) linked under three more names, so a 5-stage job has 5 distinct modules (§6). |
| `tests/host/` | splitter table (§2): quoted `\|`, empty stages, `\|\|`, every `&` row (leading, middle, trailing, adjacent, doubled, quoted; with and without `\|`), 5 and 6 stages; the check order (§4) with a fake process status; `ose_waitset` over a fake table (never reaps an unlisted pid); `spt_force_set` forces only the set's pipes and refuses when an end is held outside the set. |
| `tests/guest/pipe/` (new) | the guest suite below. |
| `docs/compatibility.md` | pipelines, the divergences (§2 continuation line, `\|\|`, built-ins in a pipeline; §4 `nosuch \| cat` status, unstarted left stages; §6 one instance). |

**Guest tests** (under a lease, disposable volume; acceptance 3):
- **F-2:** `pipew w n=65536 | piper r`: SHA equal at both ends; status 0.
- **F-5 (H-F1):** `pipew w | pipec1 c | pipec2 c | pipec3 c | piper r`: every SHA equal; status 0; `_pstatus` 0 pipes, 0 children after.
- **F-R:** a refused stage in each position (a module already running in the background; a word with a double quote): cooperative started stages end with EOF within `T_end`, the left ones are not started, no live pipe after; the job status as §4.
- **F-E (R209-2):** a refused left stage while the started right stage **does not read its pipe** (`piper r sleep=600`): after `T_end` the shell ends only that stage (`ose_end_set`), reaps it, prints the message and returns to the prompt with 126/127; a background child running at the same time is neither ended nor reaped (`_pstatus`, then `wait $!`); no live pipe after; residue reported.
- **F-P:** `cat | cat`-style duplicate refused before any spawn; a 6-stage line refused before any spawn; a pipeline with a built-in refused; `a | b &` refused.
- **F-A:** an ABENDing stage (first, middle, last) with cooperative peers: its message, the peers end (EOF or `EPIPE`), status 134 only when it is the last. A peer that ignores EOF or `EPIPE` after an ABEND is the documented limit (§5); it is not a guest case, since it would hold the shell until LOGOFF.
- **F-I:** attention during a job whose first stage reads the terminal: that stage's `read` `EINTR`, the shell's next prompt works; attention during a pipe-only job: absorbed.
- **F-B:** a background child running during a foreground job and ending during it: not reported by the job; `wait $!` then reaps it with its status.
- **F-S (P1 a):** a simple command is a one-stage job: `ttyt echo` reads and writes the terminal through libose (no `_fg`); M1 behaviour checks (refused preload, `_swap`, never authorized) through the spawn path.
- **F-T (H-F2):** the time from Enter to first output for a one-stage job, reported.
- The OSE-203, OSE-204, OSE-208 and M1 suites rerun (acceptance 4); oracles changed by P1 (a) listed in the handoff with the reason.

## Decisions for the human

- **P1:** simple commands as one-stage jobs. **Decided (a)** by the human on 2026-12-13 (§7).

## Not settled here

- H-F1 (5 concurrent children under the floor) and H-F2 (latency): phase 2 measures.
- `T_end` (5 s) is a proposed value: long enough for a cooperative stage to see EOF and end, short enough not to hold the prompt; phase 2 reports the time the cooperative F-R stages took.
- H-L1 (DELETE with two copies of one name): only for the separate loading card (§6).
- The POSIX rules above are not quoted (the fetch of 2026-12-13 returned a summary for §2.9.2 and §2.12); phase 2's `docs/compatibility.md` entry quotes the published text.
