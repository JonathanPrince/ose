# Output redirection `>` and `>>` for shell built-ins — phase 1 design (OSE-212)

Date: 2026-12-15. Author: coordinator (high tier). Status: proposed, for independent high review and the human's decisions (§10). No code on this card's phase 1.

Scope set by the human (2026-12-15): **built-ins now**. External commands, pipeline stages and background commands keep their present behaviour until M-5 (OSE-017) gives an unauthorized program file access; ADR 0013 decision 2 forbids the shell's SVC 244 window while a child is not reaped, so the shell cannot write a file for a running child either.

## 1. Sources

| Source | What it settles |
|---|---|
| POSIX.1-2017 XCU ch. 2, https://pubs.opengroup.org/onlinepubs/9699919799/utilities/V3_chap02.html, read 2026-12-15 | §2.7: "If more than one redirection operator is specified with a command, the order of evaluation is from beginning to end." "A failure to open or create a file shall cause a redirection to fail." §2.7.2: "If the file does not exist, it shall be created; otherwise, it shall be truncated to be an empty file after being opened." §2.7.3: `>>` creates a missing file and opens it as if with `O_APPEND`. §2.7: a digit `n` must immediately precede the operator; quoted, it is not a descriptor. §2.8.2: "If a command fails during word expansion or redirection, its exit status shall be between 1 and 125 inclusive." §2.8.1 table: a redirection error does not end an interactive shell, for special built-ins or other utilities, and gives a diagnostic. §2.9.1: redirections are performed "from the beginning of the command text to the end"; with no command name the redirections are still performed (in a subshell environment) and the status is 0 |
| IBM z/OS 3.1 UNIX System Services Command Reference, `sh`, https://www.ibm.com/docs/en/zos/3.1.0?topic=descriptions-sh-invoke-shell, "File descriptors and redirection", read 2026-12-15 | `number>file`: "The shell creates the file if it does not already exist." `>>`: "output is appended to the current contents of the file (if any)." `>|` overrides noclobber. Exit status 1 covers "A redirection error." "You can redirect a file descriptor only once" in one command. "The order of redirection specifications is significant." Pipeline connections precede explicit redirections. File creation mode: not stated (umask applies) |
| UFSD 1.5.2 at `1a63bf52` (`artifacts/cache/ufsd`) | `src/ufsd#fil.c:784-801`: a write open of an existing file frees all its blocks and sets size 0 (truncate); creation at `:802-835`; `gfile->position = 0` at `:853`; `:17` "fseek deferred". `include/ufsd.h:474` defines `UFSD_FD_APPEND` but no source uses it. Audit `docs/research/2026-11-26-ufsd-audit.md:19, 130` (G-7): no seek, no append, `"a"` truncates, no rename |
| libose `src/libose/osefs.c:20-30`, `src/libose/osemap.h:44-56` | `open`: `O_APPEND` and `O_RDWR` give `ENOSYS`; `O_WRONLY` without `O_TRUNC` on a non-empty file gives `ENOSYS` ("no file is truncated silently"); the caller must be authorized (`:9-13`) |
| Shell `src/omvs/omvs.c:219-230` (`say`), `:485-518` (`run_builtin`), `:2160-2205` (`run_line`); `src/omvs/omvscmd.c:67-77` (`cmd_out`), `:111-300` (built-ins), `:344-395` (`cp_one`), `:549-560` (table); `src/omvs/omvsargs.c` (`sh_split`, `sh_haspipe`, `sh_stages`) | Present behaviour (§2) |

## 2. Present behaviour

- `>` is an ordinary character. `echo a > f` prints `a > f`; `hello 1 > f` passes `>` and `f` as argv words (OSE-104/OSE-209 splitting).
- Every built-in writes its output **and** its diagnostics through one function, `cmd_out` (`omvscmd.c:67-77`), a terminal line (`term_put`). There is no fd 1/fd 2 split inside the shell.
- Built-ins with `files` set (`cd`, `ls`, `cat`, `cp`, `mkdir`, `rm`, test hooks) run inside the SVC 244 window: `run_builtin` refuses them while a child exists, then `auth_begin`, the built-in inside `try()`, `auth_end` (`omvs.c:485-518`). `echo`, `pwd`, `export`, `unset` run outside the window.
- The built-in `cat FILE` is a display: bytes below X'40' and X'FF' become `.`, and lines are cut at 160 columns (`cat_file`, `omvscmd.c:254-297`; OSE-211 recorded this divergence).
- `cat` with no operand or only `-` operands runs `/bin/cat` (OSE-211 U2).

## 3. Grammar (proposal G)

A redirection is recognised in a stage's text before `sh_split`, by a scan under the existing quote rule (`'...'` and `"..."`, no escapes), as `sh_stages` does:

| Text | Meaning |
|---|---|
| unquoted `>` then a word | truncate-or-create the word's file, standard output of a built-in goes there |
| unquoted `>>` then a word | append (§5) |
| blanks between the operator and the word | allowed (`> f`, `>f`, `>>f`, `>> f`) |
| the word quoted (`> 'a b'`) | allowed; quotes removed as for any word |
| `'>'`, `">"`, `a'>'b` | literal, as today |

Refused with status 2 and a message, before anything runs (G1):
- an unquoted `<`, `>|`, `>&`, `<>`, `>>>` or a word of digits immediately before `>` (`2>f`, `1>f`): "omvs: redirection 'X' is not supported";
- more than one redirection in a command (G2): "omvs: only one output redirection is supported";
- no word after the operator, or the next character is `|` or `&`: "omvs: syntax error: no file name after '>'".

G2 differs from POSIX (all redirections, in order) and matches IBM's "redirect a file descriptor only once" only for the same descriptor. One redirection keeps the authorized code small; a second one is a later change if wanted.

G1 changes the meaning of an unquoted `<` and of `2>` from "a character in a word" to "refused". That is deliberate: once `>` is an operator, letting `<` and `2>` pass silently as text would look like a working redirection that did nothing. Quote them to pass them as text.

## 4. Where a redirection is accepted (proposal W)

| Command | With `>` or `>>` |
|---|---|
| a built-in from the table (`echo`, `pwd`, `cd`, `ls`, `cat FILE...`, `cp`, `mkdir`, `rm`, `export`, `unset`, the test build's file hooks `_mkfile`, `_mkbin`, `_sha`) | runs with its standard output in the file (§6; the hooks' own lines stay on the terminal) |
| no command word (`> f`, `>> f`) | `>` creates or truncates `f`, `>>` creates `f` if missing; status 0 (POSIX §2.9.1) |
| an external command, a routed stream-only `cat` (`cat > f`, `cat - > f`), a pipeline, a background command | refused, status 2: "omvs: output redirection is only for built-ins until M-5"; nothing starts |
| shell words handled before the table (`exit`, `wait`, `_job` and the other test words) | refused, status 2, same message |

A refused line starts no process and opens no window. The check happens on the parsed line in `run_line`, before routing. `exit` and the test words that are not table built-ins (`_job`, `_pipe`, `_pstatus`, ...) never reach `run_line`: `shell()` hands them to their own code after `line_classify`. Rework r1 (R212-2): `shell()` first runs `line_redir_pre` (`src/omvs/omvsline.c`) on those lines (`LINE_EXIT`, `LINE_BADEXIT`, and `LINE_HOOK` unless the hook is a table built-in) and refuses any redirection with the same messages and status 2 before that code runs; so `exit > f` neither exits nor checks its operand, and `_job > f` shows nothing. `exit>f` is one word, not `exit`; `run_line` refuses it as a command that is not a table built-in.

## 5. Append without an append in UFSD (decision A)

UFSD can only write a file from offset 0 after truncating it (§1). `>>` therefore has to rewrite the file. Three ways:

| | How | Old content if something fails | Cost |
|---|---|---|---|
| **A1 backup file** | copy `f` to a new file `f.oseN` (N 0-9) in the same directory; open `f` with truncate; copy the backup back into `f`; remove the backup; run the built-in into `f`; close | always in `f` or in the backup: if the rewrite fails, the backup is kept and the message names it; status 1; the built-in does not run | twice the file's size in I/O and temporarily on disk; a create and an unlink per `>>` |
| A2 memory | read `f` into shell storage (bounded, e.g. 64 KiB), truncate, write it back, run the built-in | lost if the rewrite fails after the truncate | bounded by the 24-bit budget (OSE-205: shell bookkeeping under 150 KiB); a larger file is refused |
| A3 none | `>` only; `>>` refused: "omvs: '>>' is not available: the file system cannot append" | n/a | none; `>>` waits for an append in UFSD (an upstream change needs the human's approval, OSE-005 route) |

**Recommendation: A1.** It never leaves the old content only in memory, it is not bounded by shell storage, and it uses only calls the file layer already has (`open` read and write-truncate, `read`, `write`, `unlink`). Its weak points, recorded:
- the backup name could exist already: `O_CREAT|O_EXCL` on it, and on `EEXIST` the next N (`.ose0` to `.ose9`, then refuse, status 1). The shell has no process id of its own to put in the name (phase 2 change from `f.ose-<pid>-<n>`);
- an ABEND anywhere in this sequence is cleaned up by §7 step 6 (rework r1);
- the backup is removed as soon as the old content is back in `f`, before the built-in runs (phase 2: equally safe, since `f` then holds the old content, and it keeps the backup's life short); a failed removal is reported and the built-in still runs;
- the directory must allow a new file; `>>` into a full file system fails before `f` is touched (the backup is written first);
- every truncate is on UFSD's G-15 path (blocks handed out twice after a failed truncate, `docs/runbooks/ufsd-operator-rules.md`); A1 truncates `f` once, as `>` does, and only after the backup is complete;
- `>>` to a file that is not a regular file (a directory) is refused before any copy (`EISDIR`).

## 6. Built-in output and diagnostics (proposal O)

Split `cmd_out` into two functions (phase 2 names: `cmd_put` and `cmd_out`; the open and close are `cmd_rdbegin`/`cmd_rdend`, the A1 sequence `rd_open` in `src/omvs/omvsredir.c` over a table of file calls, so that the host test can fail each call):
- `cmd_put(line)`: standard output. Without redirection, the terminal as now. With redirection, the line's bytes and X'15' (CP037 newline, OSE-211) written to the target fd.
- `cmd_err(line)`: diagnostics, always the terminal (fd 2 behaviour).

Per built-in (every other line is a diagnostic):

| Built-in | Standard output |
|---|---|
| `echo` | the line |
| `pwd` | the directory |
| `ls` | names, the `dir:` headers and the blank line between directories |
| `cat FILE` | the file (see below) |
| `export` (no operand) | the `export NAME='value'` lines |
| `cd`, `cp`, `mkdir`, `rm`, `unset` | nothing (they write diagnostics only) |
| test hooks `_mkfile`, `_mkbin`, `_sha` (`tests/guest/omvs/omvsth.c`) | nothing: their lines are the guest oracle's markers and stay on the terminal (phase 2 change) |

**`cat FILE > f`.** With redirection, the built-in `cat` copies bytes unchanged (the `cp_one` loop: `read` into a 4 KiB buffer, `write` the same count), so `cat a > b` gives `b` byte-identical to `a` (sha256 oracle in the guest test). Without redirection it stays the display it is today. This makes the built-in agree with POSIX `cat` whenever the output is a file.

**Input is the output.** `cat f > f`: the target is truncated before `cat` reads (POSIX order), so `f` ends empty, as on POSIX systems; no special case. `cat f >> f` with A1: `cat` would read `f` while it is being rewritten; refused before anything is touched: "cat: f: input file is output file", status 1 (the same path test as `cp`'s `same_path`).

**Write errors.** A short or failed `write` to the target ends the built-in: "omvs: f: write error: <strerror>" on the terminal, status 1. For A1, the backup is kept if the error came before the old content was fully copied back.

## 7. Authorization window (proposal S)

Every redirection needs the window (the target is a UFSD file), also for built-ins that do not need it today. The order in `run_builtin`, all of it inside one window:

1. If a child exists: refuse as today ("file access is not available while processes exist"), status 1. Nothing is opened.
2. `auth_begin`; refused → as today.
3. In `try()`: open the target (`>`: `O_WRONLY|O_CREAT|O_TRUNC`; `>>`: A1's sequence). On failure: "omvs: f: <strerror>", status 1, the built-in does not run (POSIX §2.8.2: 1..125; IBM: 1).
4. In the same `try()`: the built-in, with `cmd_put` bound to the target fd.
5. Close the target fd (A1 removed its backup in step 3, before the built-in).
6. After `try()` (rework r1, r2 and r3; R212-1, R212-3, R212-4, R212-5, R212-6): the redirection is *active* from before the first file call of `rd_open` (`src/omvs/omvsredir.c`) until the target's close has returned (`rd_end`) or a cleanup has proven every descriptor closed; `cmd_rdactive` is exactly that flag (`rd_active`). So an ABEND anywhere in between — in the A1 sequence (also in an open that created or truncated a file without returning a descriptor), in the built-in, or in the target's close — leaves the redirection active. While it is, `cmd_rdabort` runs in its own `try()`, at most 4 times. What it relies on: `rd_open` records every descriptor in an `RD_STATE` (`fd` target, `b` backup, `in` input) as the open returns it, and clears the slot only after the close has returned; the target stays recorded while the built-in writes to it; the state also records the stage (`BACKUP`: the backup exists and the target is untouched; `REWRITE`: the target may be truncated, the backup is the old content; `UNLINK`) and the backup's name, set before the backup's exclusive open. `rd_abort` moves each held descriptor to a check list before closing it, closes again any listed descriptor the layer does not show closed, removes the backup in stage `BACKUP`, keeps a backup name (stages `NONE`, `UNLINK`) only if that file exists, and then asks the layer about each listed descriptor. The layer's answer comes from libose's own descriptor table through `isatty` (`ENOTTY`: held; `EBADF`: not held; anything else: unknown), not from `fstat`, whose path lookup fails for a live descriptor whose path was removed. Only when every listed descriptor is proven closed does the redirection end and the report appear: `omvs: f: the previous content is in f.oseN` (stage `REWRITE`), or `the backup copy f.oseN may have been left`. An open that has not returned is a descriptor nobody can account for (R212-6): libose's `open` fills its table entry before it returns the number, and an ABEND inside `ufs_fopen` may leave a UFSD handle that no table shows. `rd_open` marks every open as in progress (`opening`) until it returns; while that mark is set, `rd_abort` still closes what is recorded and handles the backup, but never ends the redirection, so every ABEND in an open ends the shell. Neither a table scan nor a guess replaces the unknown descriptor; the shell's end releases the UFSD session. If 4 passes do not get there (a close that ABENDs every time, an answer that stays unknown, or an interrupted open), the shell does not go on with a descriptor it cannot account for: it reports what is held, keeps the state, and ends through the same fatal path as a child it cannot end (`proc_fatal`: authorization cleared, no further file call, "LOGOFF now"). All of it is inside the window. Host test: `test_omvsredir.c` `test_abend` runs the whole redirection (open, writes, close) with an ABEND at every file call, before and after the call's effect, with and without a second ABEND in the cleanup, and checks the shell's test (`rd_active`), that nothing stays open, and where the old content is; `test_unknown` keeps the redirection active while the layer cannot say. Rework r3: the fake's open ABENDs in three ways (before its effect; after it with the descriptor in the table, the reviewer's case; after it with no descriptor), and every one of them must keep the redirection active through the 4 passes with every recorded descriptor closed and the old content's place reported.
7. `auth_end`; JSCBAUTH still set → `fatal_end` as today.

New code in the window: the target open and close, `cmd_put`'s file path, `cat`'s byte copy, A1's copy/rewrite/unlink, and `echo`/`pwd`/`export`/`unset` themselves when redirected. No new SVC, no new APF use, no change to who may enter the window (the user's RAKF SVC 244 grant, unchanged). Every part of it is single-user lab code under ADR 0009. **The human must approve this authorized-code change before phase 2** (as for OSE-211 U2b).

## 8. Interaction with the screen and the shell

- Full screen (OSE-210) and line mode: no difference; the output that goes to the file is not shown, diagnostics are.
- `$?`/status reporting: unchanged; the built-in's status, or 1 for an open or write failure, or 2 for a grammar refusal.
- Created files: mode 0644 (UFSD's default for every file, `fil.c:820`; the layer has no umask).
- Paths: resolved by the file layer against the shell's cwd, as every file built-in does.

## 9. Reuse check (ADR 0012)

- **R0 (selected):** the quote scan of `sh_stages`/`sh_haspipe` for recognising operators; `cp_one`'s copy loop for `cat`'s byte path and A1; `same_path` for the input-is-output check; `run_builtin`'s window and `try()` for the order in §7. New code (R4) on top: the redirection scan (estimated under 80 lines plus its host table), `cmd_put`/`cmd_err`, A1 (estimated under 60 lines).
- **R1:** no MVS-ecosystem shell grammar among the pins (OSE-209 §11 searched libc370, ufsd, maclib370, MVP packages, brexx370).
- **R2/R3:** mrsh `4c81598721bc5eeb28f9faa818b3102d0471b7f6` (MIT) has a separable parser with redirections, but OSE-209 §11 rejected it for this shell (103 external names colliding at 8 characters, C99, a full grammar OSE cannot execute); adopting it would also put it in the SVC 244 window (ADR 0012 item 5). dash, BusyBox `ash`, OpenBSD `ksh`: parser bound to the runtime (OSE-209 §11). Nothing in the redirection part changes those findings. Register row added under "Shell output redirection (OSE-212 phase 1)".

## 10. Decisions for the human

| # | Question | Recommendation |
|---|---|---|
| A | How `>>` works on a file system without append (§5) | **A1** backup file |
| G | Grammar (§3): one redirection per command; `<`, `2>`, `>|`, `>&` refused instead of passed as text | as proposed |
| W | Where accepted (§4): built-ins and the empty command; externals, routed `cat`, pipelines, background and shell words refused until M-5 | as proposed |
| O | Output/diagnostic split and `cat`'s byte copy when redirected (§6) | as proposed |
| S | The authorized-code change of §7 (window for every redirected built-in, the new code listed there) | approve |

## 11. Test plan (phase 2)

Host (`tests/host`, C and Python as for OSE-104/209/211):
- the scan: every row of §3, quotes, blanks, `>>` vs `> >`, refusals and their texts, an operator inside quotes, the target word removed from argv;
- A1 against a fake file layer: success, the backup name taken, a failure at each step leaves the old content in `f` or in the backup;
- `cmd_put`/`cmd_err` routing per built-in (§6 table);
- source assertions that `run_builtin` opens the target only after the child check and `auth_begin`, and closes it before `auth_end`.

Guest (under a lease, line mode and full screen; `tests/guest/redir/`):
- `echo a > f`, `echo b >> f`, then `_sha f` equals sha256 of `a`X'15'`b`X'15';
- `pwd > f`, `ls > f`, `export > f` contents;
- `cat a > b` byte-exact for a binary file (`_mkbin`) and a file without a final X'15';
- `> f` truncates, `>> g` creates;
- failures: `echo x > /`, `echo x > /no/such/f`, `cat f >> f` — status and message, the old file unchanged;
- refusals: `hello > f`, `cat > f`, `echo a | cat > f`, `echo a > f &`, `wait > f`, `exit > f`, `_job > f` (rework r1), `echo a < b`, `echo a 2> f`, `echo a > f > g` — status 2, no process started (`_pstatus` unchanged), no file created;
- while a child is running (`ttyt` held in the background): `echo a > f` refused, status 1, window not opened;
- JSCBAUTH clear at every prompt, UFSD session count unchanged, no storage loss;
- the OSE-101, 203, 204, 208, 209, 210, 211 and M1 suites still pass.

## 12. Compatibility rows (phase 2)

`docs/compatibility.md`: the "Shell command lines" paragraph (no redirection → `>`/`>>` for built-ins); new rows for `>`, `>>`, the refusals (G1, G2, W), `cat`'s byte copy when redirected, and `>>`'s rewrite (A1: not atomic append; two copies on disk for a moment).
