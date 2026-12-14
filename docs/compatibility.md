# Compatibility matrix

Status values: `absent` | `prototype` | `supported` | `limited`. A row may claim `supported` or `limited` only if it lists a passing test ID. Unsupported calls return ENOSYS (spec §1).

## Platform

| Item | Value | Evidence |
|---|---|---|
| Guest OS | MVS 3.8j via MVS/CE Sysgen, commit TBD (OSE-002/003) | |
| Emulator | SDL Hercules >= 4.5, exact version TBD (OSE-003) | |
| Guest C toolchain | CC/370 + LIBC/370, commit TBD (OSE-004/012) | |
| Build host | see ADR-0003 | |

## POSIX functions

Seeded by OSE-012 from libc370 2.25.1 (`fcde4e88`). Per-function source locations are in `docs/research/data/libc370-functions.json`, and the analysis is in `docs/research/2026-11-26-libc370-inventory.md`. The upstream column is a static read: nothing was compiled or tested.

**OSE file layer (OSE-102, `src/libose`, single-user lab only, ADR 0009).** The rows marked `limited` below are OSE's own functions over UFSD's libufs (ADR 0010), with OSE headers `fcntl.h`, `unistd.h` (adds to libc370's), `sys/stat.h`, `sys/types.h`, `dirent.h`, `errno.h` (adds ENOSYS) and `ose/fs.h`. Limits common to every row:
- The caller must be APF-authorized while it calls in (libufs; OSE-005 U-1.4): the OSE shell sets JSCBAUTH through RAKF SVC 244 around the calls. Unauthorized, every call fails with EPERM and no session is opened (T-PSX-007).
- One UFSD session per program, opened on first use and closed by `ose_fs_term()` (also at `atexit`). A program that ABENDs leaves its session in UFSD (OSE-006 T008).
- Paths are resolved by the layer against its own cwd (UFSD does not interpret `.` or `..`): at most 251 characters resolved, 59 per component (ENAMETOOLONG). No symbolic links exist on UFSD. `a/..` is resolved only if `a` exists and is a directory (ENOENT, ENOTDIR otherwise); a trailing `/` never creates a file; `rmdir` of a path ending in `.` or `..` is EINVAL.
- Before anything that creates a name, the layer checks that the parent is a directory: UFSD itself adds a directory entry to a regular file when asked to create `file/x` (OSE-102 guest run 1).
- Errors use libc370's errno names. Not thread-safe.
- UFSD 1.5.2 can redirect open files after an unmount (G-6) and give blocks out twice after an I/O error (G-15) (OSE-020). The lab works around both with operator rules: [runbooks/ufsd-operator-rules.md](runbooks/ufsd-operator-rules.md). Both stay open defects to fix before any multi-user milestone.

Test IDs: guest tests `T-PSX-001`..`008` (`tests/guest/posix/`; first run `20261202T131059Z-38500`, r1 rework run in the OSE-102 card); host test `tests/host/test_libose.py` for the mapping logic.

| Function | Header | OSE status | Upstream libc370 status | Test IDs | Notes |
|---|---|---|---|---|---|
| rename | stdio.h | absent | implemented | — | ISO C |
| getenv, setenv, unsetenv | stdlib.h | absent | implemented | — | `getenv` is also declared in mvs/env.h:19 (corrected after review round 1) |
| time | time.h | absent | implemented | — | ISO C |
| sleep, usleep | unistd.h | absent | implemented | — | timed ECB / STIMER |
| select | sys/select.h | absent | implemented (sockets) | — | dyn75 socket layer, not general fds |
| signal | signal.h | absent | implemented (C89 table only) | — | no async delivery; no sigaction |
| open | fcntl.h | limited | absent | T-PSX-002, 004, 005, 007 | O_RDONLY; O_WRONLY with O_CREAT, O_EXCL, O_TRUNC. O_RDWR and O_APPEND give ENOSYS (libufs opens read or write-from-0; its "a" truncates). O_WRONLY without O_TRUNC on a non-empty file gives ENOSYS, so nothing is truncated silently. `mode` is not used (UFSD creates 0644). Directories: EISDIR (use opendir). At most 32 open descriptors (EMFILE); numbers from 3 |
| close | unistd.h | limited | absent | T-PSX-002, 005 | EBADF for 0-2 and unknown descriptors. OSE-204: on a pipe end, closes it (the peer sees EOF or EPIPE); idempotent on the pipe. OSE-208 (host test_libose; guest tests/guest/tty: runs 20261212T190137Z-4664 and review repeat 20261212T220617Z-10241 22/22, rework run 20261212T224123Z-15477 23/23): on a terminal fd 1-2, sends a held partial line; -1/EIO if that TPUT or an earlier delayed one failed (the descriptor is freed either way); on fd 0 drops held input |
| read | unistd.h | limited | absent | T-PSX-002, 003 | read descriptors only (EBADF otherwise); 0 at end of file. OSE-204: on a pipe read end, blocks while the pipe is empty and a writer is open; 0 (EOF) after the last byte once the write end is closed. OSE-208 (host test_libose; guest tests/guest/tty: runs 20261212T190137Z-4664 and review repeat 20261212T220617Z-10241 22/22, rework run 20261212T224123Z-15477 23/23): on a terminal fd 0 (a child the shell gave the terminal), one TGET EDIT line per line, returned with X'15' over as many reads as needed; `¢d` at the end of a line is Ctrl-D (0 with nothing before it; the newline still follows unless the line ends `¢d¢`, as z/OS OMVS); a final `¢` suppresses the newline; attention: -1/EINTR (H-T1); held output on fds 1-2 is sent first. A background child's fd 0 reads 0 at once |
| write | unistd.h | limited | absent | T-PSX-002, 006 | write descriptors only; synchronous (libufs sends each write). On a full disk a short count, then -1/ENOSPC; data written stays readable. OSE-204: on a pipe write end, blocks while the 4096-byte ring is full; -1/EPIPE once the read end is closed (no SIGPIPE), or the count already written. OSE-208 (host test_libose; guest tests/guest/tty: runs 20261212T190137Z-4664 and review repeat 20261212T220617Z-10241 22/22, rework run 20261212T224123Z-15477 23/23): on a terminal fd 1-2, line-buffered: each X'15' ends a line sent by one TPUT EDIT,WAIT,HOLD; 255 bytes without a newline are sent as a line; a partial line is sent before a terminal read, on close and at normal program end (atexit), lost on an ABEND. A failed TPUT: -1/EIO, or the bytes before the failed line; a failure at a later flush is reported by the next write or close |
| lseek | unistd.h | limited | absent | T-PSX-003 | UFSD has no seek. Read descriptors: emulated by reading forward, or reopening and reading when moving back (cost grows with the offset); past the end allowed, reads then give 0. Write descriptors: only a seek to the current position; else ENOSYS. OSE-204: ESPIPE on a pipe end. OSE-208: ESPIPE on a terminal or NULL fd |
| stat, fstat | sys/stat.h | limited | absent | T-PSX-001, 002, 005 | S_IFDIR/S_IFREG and 9 permission bits as UFSD keeps them; st_uid/st_gid 0 (UFSD keeps 8-character names), st_dev 0, one time for atime/mtime/ctime (seconds). OSE-204: fstat on a pipe end gives S_IFIFO and st_size = the bytes in the pipe. OSE-208: S_IFCHR on a terminal fd and on a background child's fd 0 |
| mkdir | sys/stat.h | limited | absent | T-PSX-001, 005 | `mode` not used (UFSD creates 0755) |
| rmdir, unlink | unistd.h | limited | absent | T-PSX-001, 005 | rmdir("/") EBUSY; unlink of a directory EISDIR |
| opendir, readdir, closedir | dirent.h | limited | absent | T-PSX-001, 002 | the directory is read whole at opendir; "." and ".." first, then names sorted |
| getcwd, chdir | unistd.h | limited | absent | T-PSX-001, 005 | the cwd is the layer's own (starts at "/"); getcwd needs a buffer (no allocation), ERANGE if too small |
| creat | fcntl.h | limited | absent | T-PSX-008 | `open(path, O_WRONLY\|O_CREAT\|O_TRUNC)`, with open's limits |
| fsync | unistd.h | limited | absent | T-PSX-008 | 0 on a layer descriptor: writes are already synchronous; EBADF otherwise |
| isatty | unistd.h | limited | absent | T-PSX-008 | 0 with ENOTTY on a layer descriptor; 0 with EBADF on any other number, 0-2 included. OSE-204: 0 with ENOTTY on a pipe end, also 0-2 when they are inherited pipe ends. OSE-208: 1 on a terminal fd 0-2 of a child the shell started; 0 with ENOTTY on a background child's fd 0; a program with no descriptor map (batch, a direct TSO CALL) keeps 0-2 closed (EBADF) |
| umask | sys/stat.h | limited | absent | T-PSX-008 | keeps and returns the mask (initially 022); the mask changes nothing, because UFSD ignores the creation mode |
| pipe | unistd.h | limited | absent | OSE-204 guest (tests/guest/ipc), host test_ipc | a 4096-byte single-reader single-writer pipe in the address space (src/ipc, src/libose/osepfd.c); within one program, or fds 0-1 of a child the shell started with pipe ends (test build `_pipe`; OSE-209: `a | b` typed at the prompt, see "Shell command lines" below). No ENQ; the first pipe use registers a terminator with atexit (EMFILE when the table is full, ENOMEM when the object or the registration fails). No authorization needed |
| dup, dup2, ftruncate, access, chown, link, symlink, readlink (unistd.h); chmod, fchmod (sys/stat.h); utime (utime.h); fdopen, fileno (stdio.h) | see Function | absent (declared; -1/NULL with ENOSYS) | absent | T-PSX-008 | stubs in `src/libose/osestub.c` (review R102-2): UFSD has no rename, link, chmod, chown, utime, truncate or access (OSE-005 U-8); the layer has no descriptor sharing and no bridge to libc370 FILE streams (pipe left this row in OSE-204) |
| fork, vfork, exec*, posix_spawn, spawn, wait, waitpid, kill, sigaction | — | absent | absent | — | spec: spawn-first; fork deferred (§1) |
| getpid, getppid, getuid, geteuid, getgid, getegid | — | absent | absent | — | depends on the OSE-007 identity model |
| errno / ENOSYS | errno.h | limited | present without ENOSYS | T-PSX-004, 008 | non-Linux numbering; `errno` is `*(__errno())`. *Corrected 2026-12-02 (OSE-102):* libc370 2.25.1 defines ENOSYS only inside `#if 0` (`include/errno.h:46-53`; 38 is ENOTSOCK), also in 2.29.2. OSE's `errno.h` defines **ENOSYS = 134** (X'86', z/OS UNIX's value; unused in libc370): human decision 2026-12-02. `ose_strerror()` gives its text |

## Utilities

**OMVS shell built-ins (OSE-104, `src/omvs/omvscmd.c`, single-user lab only, ADR 0009).** Common to every row:
- Built-ins run in the shell. Those that use files (cd, ls, cat, cp, mkdir, rm) run inside the shell's SVC 244 window on the OSE-102 layer, so the layer's limits above apply. A user without the SVC 244 grant gets `cmd: file access refused: this user has no SVC 244 grant`, exit status 1.
- Access to a file is what UFSD allows on that object (human decision 2026-12-02). UFSD 1.5.2 checks only that a mount is writable (OSE-005 G-3), so in the lab the ADMIN user reaches every file. The built-ins add no access check of their own.
- Words are split at blanks; `'...'` and `"..."` quote, with no escapes. There is no `$` expansion, globbing, redirection or `;`. OSE-209: `|` makes a foreground pipeline of external commands ("Shell command lines" below); a built-in cannot be a stage.
- Messages follow GNU coreutils (`cmd: 'path': reason`, libc370's strerror words). Exit status 1 on failure, 2 for `ls` when an operand cannot be read and for any invalid `ls` option. Options: only `ls -a`; any other is `invalid option`. `--` ends options.
- Exit status of an external command: its return code; 127 not found; 126 not run; 134 ABEND.
- Guest checks: `omvscheck.REQUIRED` items `104-1`, `104-2`, `104-4` (session G of `tests/guest/omvs/omvs_guest.py`). Host: `tests/host/test_omvscmd.py`.

| Utility | Built-in / external | Status | Test IDs | Notes |
|---|---|---|---|---|
| exit | built-in | limited | OSE-101 checks | `exit [n]`, n 0-255 |
| echo | built-in | limited | c_echo | the words, one blank between them; no `-n`, no escapes. A terminal write failure: `echo: write error (TPUT rc=n)`, status 1 |
| pwd | built-in | limited | c_pwd, c_cd | the layer's cwd (starts at `/`); no `-L`/`-P`; operands: `pwd: too many arguments` |
| cd | built-in | limited | c_cd | `cd [dir]`; no operand: `$HOME` if exported, else `/`; no `cd -`, no `CDPATH`, `PWD` not set |
| ls | built-in | limited | c_ls, c_cp, c_rm | names one per line, sorted by byte value (EBCDIC order); `-a` shows names starting with `.`; a file operand prints its name; at most 512 names per directory (more: a message and status 1); no `-l`, no columns |
| cat | built-in | limited | c_cat, c_cp | files only (reading the terminal is not supported); each `\n`-ended line is one terminal line, cut at 160 characters; bytes below X'40' and X'FF' are shown as `.` |
| cp | built-in | limited | c_cp, c_cp_binary | `cp src dst`, `cp src... dir`; every byte copied (sha256 checked with all 256 byte values); the target is created or truncated; same file (same resolved path) refused; no `-r`, `-p`, `-i` |
| mkdir | built-in | limited | c_mkdir | no `-p`, no `-m` (UFSD creates 0755) |
| rm | built-in | limited | c_rm | files only (a directory: `Is a directory`); no `-r`, `-f`, `-i`; there is no rmdir built-in yet |
| export, unset | built-in | limited | c_env_visible, c_env_not_changed | `export NAME=value` (every variable is exported); `export` lists `export NAME='value'`; `unset NAME`. At most 32 variables, names up to 32 characters, values up to 200 |
| hello | external (OSE-103 registry) | limited | OSE-103 checks | `/bin/hello` |

**Environment of an external command (OSE-104 acceptance 4).** The shell passes all its variables as an environment block, the second word of the parameter list (`src/cmds/oseenv.h`). A libc370 C command calls `ose_envimport()` (`src/cmds/oseenv.c`) to copy them into its own environment with `setenv()`; then `getenv()` sees them. OSE-209: `ose_spawn` also adds `PWD` (the shell's working directory) after the shell's variables, so a command imports one variable more than `export` lists (OSE-101 guest oracle `envt`). Each command gets a fresh copy, so `setenv()` in the command, or a store into the block, does not change the shell's variables (check c_env_not_changed). A command that does not call `ose_envimport()` sees only its own `SYSENV` DD, as before.

## Shell command lines and pipelines

**OSE-209 (single-user lab only; design `docs/research/2026-12-13-foreground-pipelines-design.md`; human decision P1 (a)).** Source: `src/omvs/omvs.c` (`run_line`, `run_job`), `omvsargs.c` (`sh_stages`, `sh_jobchk`), `src/process/prspawn.c` (`ose_wset`, `ose_endset`), `src/ipc/osepipe.c` (`spt_fset`). Host: `tests/host/test_omvscmd.py`, `test_process.py`, `test_ipc.py`. Guest: `tests/guest/pipe` (session J), OSE-101/203/204/208 and M1 suites rerun.

POSIX reference, quoted from The Open Group Base Specifications Issue 7, 2018 edition, Shell Command Language (https://pubs.opengroup.org/onlinepubs/9699919799/utilities/V3_chap02.html, read 2026-12-13):
- §2.9.2: "For each command but the last, the shell shall connect the standard output of the command to the standard input of the next command as if by creating a pipe, passing the write end of the pipe as the standard output of the command and the read end of the pipe as the standard input of the next command."
- §2.9.2: "If the pipeline is not in the background, the shell shall wait for the last command specified in the pipeline to complete, and may also wait for all commands to complete."
- §2.9.2 Exit Status: "If the pipeline does not begin with the ! reserved word, the exit status shall be the exit status of the last command specified in the pipeline. Otherwise, the exit status shall be the logical NOT of the exit status of the last command."
- §2.12: "Additionally, each command of a multi-command pipeline is in a subshell environment; as an extension, however, any or all commands in a pipeline may be executed in the current environment."
- §2.9.3: "If job control is disabled (see set, -m), the standard input for an asynchronous list, before any explicit redirections are performed, shall be considered to be assigned to a file that has the same properties as /dev/null."

| Item | OSE behaviour | POSIX / z/OS UNIX | Test IDs |
|---|---|---|---|
| Simple command | every external command typed without `&` is a one-stage foreground job: spawned with fds 0-2 the terminal (libose), waited for, its end reported; no longer run on the shell's task | each command is a process | F-S; OSE-101 `x_*` |
| `a \| b \| ...` | an unquoted `\|` cuts the line into stages (OSE-104 quoting); stage k's fd 1 is the write end of a pipe whose read end is stage k+1's fd 0; fd 0 of the first and fd 1 of the last are the terminal; fd 2 is always the terminal | §2.9.2 (quoted above) | F-2, F-5 |
| Waiting and status | the shell waits for every stage and reaps each as it ends, only the job's own pids (`ose_wset`): a background child that ends meanwhile stays for `wait`; the status is the last stage's (134 ABEND, 126 not run) | §2.9.2: same (waiting for all is allowed) | F-2, F-A, F-B |
| Messages | after the job, in stage order: `omvs: x: ended by ABEND Sxxx/Unnnn`, `omvs: x: not run`, `omvs: x: exit status n`; nothing for status 0; no `[pid]` lines | shells print signal ends only | F-A |
| Limits | at most 5 stages (8 processes, 4 pipes); a job that needs more processes or pipes than are free is refused before anything starts, with the numbers; at most 49 words and 100 characters per stage (E2BIG for that stage) | no such limits | F-P, F-R |
| One module per name | two stages naming one module (`pipew w \| pipew w`) are refused before anything starts, status 126 (ADR 0013 decision 4); a module already running in the background refuses that stage at its spawn | no such limit: **divergence** | F-P, F-R |
| Refused stage | stages are spawned right to left; if one is refused, the shell closes the pipe ends it holds (the started stages to its right read end of file), stages to its left are **not started** (**divergence**: POSIX starts them, and without SIGPIPE they would run on with failing writes). The shell then waits at most 5 s (T_end) for the started stages and ends those still running (S13E), only those (`ose_endset`, the approved OSE-204 extension); status 126 (127 for ENOENT) if it had to end them or the last stage was refused, else the last stage's | §2.9.2 | F-R, F-E |
| `nosuch \| cat` | refused before anything starts: `omvs: nosuch: command not found`, status 127 (**divergence**: POSIX runs `cat`, status 0) | | F-P |
| Built-in in a pipeline | `cd`, `echo`, any built-in, `wait` or `exit` as a stage: `omvs: x: a built-in cannot run in a pipeline`, status 2 (**divergence**: POSIX runs it in a subshell) | §2.12 | F-P |
| `&` | only a trailing `&` on a line without `\|` (a background command, fd 0 reads end of file, §2.9.3); a trailing `&` after a `\|`: `background pipelines are not supported`; any other unquoted `&` (`a & b`, `a&b`, `&&`, `echo a&b`): syntax error, status 2 (**divergence**: lists are not provided; M1 printed `a&b` for `echo a&b`); a quoted `&` is a word character | §2.9.3 | F-P; host table |
| Empty stage, `\|\|` | `\| a`, `a \|`, `a \| \| b`, `a \|\| b`: syntax error, status 2 (**divergence**: an interactive POSIX shell asks for more input after `a \|`; `\|\|` is an OR list, not provided) | | F-P; host table |
| `!` | not provided: `!` is read as a command word, not registered, status 127 | §2.9.2 | — |
| Attention | absorbed while the shell waits (as for `wait`); a stage in a terminal read gets -1/EINTR; the next prompt's attention is taken as that one. **Observed limit:** lines the stages write to the terminal after the attention, until the shell's next prompt, may be lost (TSO; cf. OSE-208 finding 4): lost in run 20261213T161935Z-38034, shown in run 20261213T163729Z-38248; the job itself runs to its end in both | no signals: **divergence** (no SIGINT) | F-I |
| No forced end | apart from a refused start, a job whose stages never end (a reader of an ended writer that ignores EOF, a writer that ignores EPIPE) keeps the shell waiting until LOGOFF; there is no SIGPIPE | **limit** | — |
| Words of an external command | split as for a built-in (quotes removed) and passed as argv; a word containing a double quote cannot be passed (EINVAL), M1 passed the raw text | words are argv | OSE-101 `x_args_do_not_redirect` |
| Refusal texts | `omvs: x: not started: <reason>` (the spawn path's, as for `&`); `_status` REFUSED is the spawn's errno | | OSE-101 `x_no_linklist_fallback`, `x_loaded_copy_refused` |

Guest evidence: see the OSE-209 card's handoff (run ids and results).

## Full-screen terminal (OSE-210)

Design: `docs/research/2026-12-12-omvs-full-screen-design.md` (§2–§10, §16, §17). z/OS reference: z/OS UNIX System Services Command Reference, "OMVS - Invoke the z/OS shell", and User's Guide SA23-2279 chapter 2 and appendix D (cited in the note).

| Item | OSE behaviour | z/OS OMVS | Test IDs |
|---|---|---|---|
| Start | `CALL 'hlq.OSE.LOAD(OMVS)'` enters a 3270 full screen (GTTERM, STFSMODE, STTMPMD KEYS=ALL, unauthorized) with the OMVS layout: output area, `===>` input line, status (`INPUT`, `RUNNING`, `MORE...`, `NOT ACCEPTED`, `SUBCOMMAND`, `INTERRUPT SENT`, HIDDEN forms), PF lines with `ESC=`. Operands `LINEMODE`, `ESCAPE('…')`, `LINES(n)` (25–3000; refused if less than 1.5 MiB would stay free), `PFn(function)`, `PFSHOW`/`NOPFSHOW`, `ALARM`/`NOALARM`, `AUTOSCROLL`/`NOAUTOSCROLL`; unknown operands are named and ignored. If any entry step fails, or `LINEMODE` is given, the shell runs in TSO line mode as before | same layout and operand names; ENDPASSTHROUGH, DBCS, DEBUG, RUNOPTS, SHAREAS, SESSIONS, WRAPDEBUG not provided | S-1, S-12; `fs_guest.py` |
| Code page | the terminal and programs are CP037 (decision F2 (b)); bytes pass the screen unconverted; bytes below X'40' and X'FF' in output show as `.` (X'4B') on the screen only | **divergence**: z/OS converts an IBM-037 terminal to the IBM-1047 shell by default (BPXFX100) | G-CP (step 3) |
| Keys | PF1 Help (one panel), PF2 SubCmd, PF3 Return, PF4 Top, PF5 Bottom, PF7 BackScr, PF8 Scroll, PF10 Refresh, PF11 FwdRetr, PF12 Retrieve (20 lines), PF13–24 the same; Clear and PA2 redraw, PA3 refresh. PF6 TSO and PF9 NextSess say "not provided" | PF6 TSO and NextSess/Open/PrevSess provided | S-4 |
| Escape | default `¢` (X'4A'); escape + letter is Ctrl-letter, `@`/`0` NUL, ZOS-UG Tables 13, 14 and 16 (null table) in CP037; two escapes give one; a final escape suppresses the newline; escape + `d` at the end is end of file (OSE-208 D1). Applied to lines given to a program, not to the shell's own command line | same tables (Table 15 applies only with BPXFX100) | S-8; host `test_omvsscr` |
| Program output | `write(1)`/`write(2)` through libose reach the scrollback in program order via the child's own ring; while MORE... is shown the shell stops draining and the writer waits. **Limit (H-S11):** libc370 stdio (`printf`) and a program's own TPUT are TSO line-mode output outside the shell's screen; they are not in the scrollback, and the shell redraws when TSO hands the screen back | z/OS: all output of the shell's processes goes through the terminal device | S-16 |
| RUNNING / INPUT | while a job runs the shell polls every 100 ms (TGET NOWAIT); it shows INPUT when the job's reader waits or after 2 s without output, and keeps polling (TGET NOWAIT), so later output and the job's end are shown without a key | **divergence**: z/OS holds output arriving in INPUT until a key ("TSO/VTAM provides no way to wait for keyboard input and TTY output at the same time"); OSE polls instead (design §17 B-16); measured cost under 1 s of CPU per 300 s (H-S6, run `20261214T175644Z-25602`) | S-7 |
| Typeahead | a line typed while a job runs goes to that job's input slot (one line); a second line is NOT ACCEPTED and stays in the input field; a line the job did not read is discarded at the job's end with a message (RETRIEVE recalls it) | **divergence**: POSIX leaves unread input for the shell | §3 test in `fs_guest.py` |
| Interrupt | PA1, or escape + `c`/`v` alone: every process of the foreground job that has a terminal descriptor gets one -1/EINTR at its next terminal read or write (a write already part-copied returns its short count instead, as POSIX `write()`); status `INTERRUPT SENT`. A second interrupt within 5 s asks whether to end the job; `y` ends it (S13E, status 130). During `wait`: the wait ends, status 130. At the prompt: a new prompt | **divergence**: no signals (z/OS sends SIGINT) | S-9 |
| QUIT | subcommand (PF2): as `exit` at the prompt; refused with a message while a job runs | ends the session and its processes | S-11 |
| Leaving | `exit`, QUIT, a later TPUT/TGET failure (then line mode), a caught ABEND: hangup to the children's terminal descriptors (EIO), STLINENO, STFSMODE OFF, STTMPMD OFF; a failed restoration is reported with the advice to press CLEAR or LOGOFF | | S-10, S-13, S-14 |

Evidence: full-screen guest runs `20261214T141001Z-13255` and `20261214T175644Z-25602` (sessions a–h, all required checks); probe G-CP runs `20261214T105026Z-1922` (H-S12, AIDs) and earlier (design §17, card OSE-210). Known limitation H-S13 (design §17 B-16, human decision 2026-12-14): screen writes in quick succession were twice not all shown; cause unknown. The shell follows such a burst with one recovery write of the output and status rows that keeps typed input; PF10, Clear, PA2 or Enter also redraw, and no output is lost from the scrollback.
