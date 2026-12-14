# Stream-only utilities: first set, built-in collision, runtime contract and reuse evaluation (OSE-211 phase 1)

- **Task:** `tasks/OSE-211-stream-only-utilities.md`, phase 1 (design note and full ADR 0012 reuse evaluation; no code).
- **Date:** 2026-12-14. **Baseline:** `main` `7469064` (OSE-210 merged).
- **Status:** proposal for independent high review and the human's decisions U1–U5 (below). Nothing here is built or run on the guest.
- **Pins read:**
  - libc370 `fcde4e8` (`src/stdio/@@isbuf.c`, `src/ctype/isspace.c`);
  - the installed cc370 1.6.3 (`802dde1`) headers in `artifacts/toolchain/cc370/include`;
  - the five candidate projects at the commits in §9.
- **Standards read (2026-12-14):**
  - POSIX.1-2017 (Issue 7, 2018 edition) utility pages `cat`, `wc`, `head`, `tail`, `tr`, `true`, `false`, `sleep` (`https://pubs.opengroup.org/onlinepubs/9699919799/utilities/<name>.html`).
  - IBM z/OS 3.1 UNIX System Services Command Reference, `tr` (`https://www.ibm.com/docs/en/zos/3.1.0?topic=descriptions-tr-translate-characters`).
  - **Not read:** the IBM pages for `cat`, `wc`, `head`, `tail` and `sleep`. The fetch failed: the response exceeded the fetcher's 10 MiB limit. The topic addresses were guessed from the `tr` page's pattern. Every z/OS statement below about those five is therefore marked *not verified*.

## Summary

1. **First set on this card (U1): `cat` (standard input only), `wc`, `head`.**
   - These three exercise every part of the contract: reading the terminal and pipes, X'15' line counting, CP037 white space, an option with an argument, and `EPIPE` upstream when `head` ends early.
   - `tail` and `tr` get one card of their own each.
     - `tail` needs a bounded buffer.
     - `tr` needs a decision on EBCDIC ranges that POSIX leaves to the locale.
   - `true`, `false` and `sleep` wait. They become useful once the shell has `$?`, `&&`, `||` or `;`, and it has none of these today (§2).
2. **Built-in collision (U2), recommendation (b), dispatch by operands.** POSIX defines one `cat` that reads files and standard input. OSE has two implementations of that one surface:
   - a `cat` command whose arguments name no file (only `-u`, `-` and `--`) runs `/bin/cat`, both alone and as a pipeline stage;
   - a `cat` with a file operand keeps the built-in as a simple command, and is refused with its own message in a pipeline.

   No command that works today changes its meaning. Two commands that fail today start to work: `cat` alone, and `… | cat`.
3. **Runtime contract (§4):**
   - All I/O goes through libose `read`/`write` on fds 0–2, never libc370 stdio.
   - Diagnostics go to fd 2 as `name: message`.
   - fd 1 is closed explicitly and the result checked.
   - Statuses: 0 success, 1 error (including usage errors), 130 after an interrupt, and 141 after `EPIPE` with no message (U3).
4. **Characters (§5):**
   - Data are bytes in CP037.
   - Newline is X'15'; X'25' is an ordinary byte.
   - White space for `wc -w` is the POSIX-locale set in CP037 (X'05' X'0B' X'0C' X'0D' X'15' X'40'). It equals libc370's `isspace` at the pin and is held in OSE's own table, so host tests see the same bytes.
   - No locale; `-m` counts bytes.
5. **Reuse (§9):**
   - Five candidates were evaluated at pins.
   - Two were compile-probed with cc370, and one of them compiles: sbase, with a one-line `regex.h` stub.
   - None is fit for use:
     - every candidate does its I/O through stdio (TPUT under libc370) or a UTF-8 rune layer;
     - sbase's `wc` would count CP037 words wrongly (X'40' and X'15' are not in its white-space table, and EBCDIC letters decode as invalid UTF-8);
     - toybox needs its generated build framework;
     - the OpenBSD sources need `getopt`, `err(3)`, `pledge`, `wctype.h` and `nanosleep`, none of which libc370 has;
     - BusyBox is copyleft;
     - Heirloom has mixed licences and is unmaintained.
   - **Outcome: R4 (new OSE code) for `cat`, `wc` and `head`.**
     - The loops come from OSE's own R0 code (the built-in `cat`'s read loop, `pipet.c`'s fd copy loop).
     - The POSIX pages are the specification.
     - No third-party code is copied, so no licence decision is needed (no copyleft, no R3).

## 1. Facts this design builds on

| Id | Fact | Source | State |
|---|---|---|---|
| U-E1 | libc370 stdio is TSO line I/O: output is flushed at each newline and written with TPUT EDIT,WAIT,HOLD. It never reaches a pipe or the full-screen channel. | OSE-208 note E-9 (libc370 `@@fputc.c`, `@@fflush.c`); OSE-210 note §16 (H-S11) | documented |
| U-E2 | libose's `stdio.h` has no bridge between FILE streams and descriptors: `fdopen` and `fileno` fail with `ENOSYS`. | `src/libose/include/stdio.h:1-12` | by construction |
| U-E3 | libose `unistd.h` gives `read`, `write`, `close`, `isatty`, `pipe` and others. libc370's own `unistd.h` declares only `sleep()` and `usleep()`. | `src/libose/include/unistd.h:1-40`; `artifacts/toolchain/cc370/include/unistd.h:9-15` | by construction |
| U-E4 | The cc370 headers have no `getopt.h`, `err.h` or `wctype.h`, and no `getopt`, `optarg` or `optind` anywhere under `artifacts/toolchain/cc370` (`grep -rl getopt` empty). `locale.h` (`setlocale`), `wchar.h` (`mbrtowc`, …), `ctype.h` and `limits.h` exist. `limits.h` has no `LINE_MAX`. | the headers listed; grep 2026-12-14 | observed |
| U-E5 | libc370 `isspace` is true for exactly X'05' (HT), X'0B', X'0C', X'0D', X'15' (NL) and X'40' (space). `isalpha` is true for the 52 EBCDIC letters X'81'–X'89', X'91'–X'99', X'A2'–X'A9', X'C1'–X'C9', X'D1'–X'D9', X'E2'–X'E9'. | libc370 `fcde4e8` `src/stdio/@@isbuf.c` (table `__isbufR`, bit 0x0100 space, 0x0002 alpha), decoded 2026-12-14 | documented |
| U-E6 | A terminal fd 1 or 2 in line mode is line-buffered, 255 bytes per descriptor: X'15' ends a line, a full buffer is sent as a line, and X'25' is ordinary. A failed TPUT is reported by the call that caused it, or by the next `write` or `close`. | OSE-208 note decisions 3 and 9, §3 | documented, guest-tested in OSE-208 |
| U-E7 | Terminal end of file is `¢d` at the end of a line (D1): with nothing before it, `read` returns 0. | OSE-208 note decision 6, D1 table | guest-tested in OSE-208 and OSE-210 |
| U-E8 | Interrupt without signals (F1, R210-11): `¢c`, `¢v` or PA1 affects one `TTY` call of each foreground process. The call returns `-1`/`EINTR` if no byte was transferred, or a write's short count if some were. A stage whose fds 0–2 are all pipes sees no interrupt; it sees EOF or `EPIPE` as its neighbours end. | OSE-210 note decision 6, §6 (F1) | guest-tested in OSE-210 (H-S9) |
| U-E9 | Pipe `write` returns n, or the bytes already written once the reader end closes, else `-1`/`EPIPE`. There is no `SIGPIPE`. `read` returns 0 at EOF. | OSE-204 note decision 3, §2 | guest-tested in OSE-204/209 |
| U-E10 | The shell reports a stage's nonzero status as `omvs: x: exit status n` (in stage order, after the job is reaped). The job's status is the last stage's. | OSE-209 note §5 | guest-tested in OSE-209 |
| U-E11 | argv reaches a child as an EXEC PARM built by `pr_argv_parm`: at most 49 words after `argv[0]` and 100 characters. A word containing a blank or empty is quoted, a word containing `"` is `EINVAL`, and nothing is upper-cased. The child sees its arguments in the case typed, so TSO CALL's upper-casing of operands does not apply. Evidence: `pipet.c` matches lowercase keys such as `n=` and `chunk=` (`tests/guest/ipc/pipet.c:164-176`) in every OSE-204/209 guest run. | `src/process/process.h:23-36`; `tests/guest/ipc/pipet.c` | by construction, observed |
| U-E12 | A command word without `/` resolves to `/bin/<word>`, and the registry maps exact paths to 1–8 character member names. Built-ins win for a simple command (`omvs.c:2147`) and are refused in a pipeline (`omvs.c:1867`, `1952`). | `src/omvs/omvsreg.c`, `src/omvs/omvs.c` | by construction |
| U-E13 | Built-in `cat` reads only named files: with no operand it says `cat: reading the terminal is not supported; name a file` (status 1). It shows bytes below X'40' and X'FF' as `.`, and cuts lines at 160 characters. | `src/omvs/omvscmd.c:254-314`; `docs/compatibility.md:73` | by construction |
| U-E14 | One running instance per module name (ADR 0013 decision 4): `cat \| cat` is refused before anything starts. | OSE-209 note §6 | guest-tested in OSE-209 |
| U-E15 | A five-stage job of five distinct libose-linked modules (PIPEW, PIPEC1–3, PIPER) started under the 512 KiB spawn floor and moved 64 KiB intact. Module files: PIPEC1 144 765 bytes, TTYT 178 337 bytes, HELLO 84 813 bytes (last OSE-210 build). | OSE-209 card handoff (H-F1 holds); `artifacts/worktrees/OSE-210/artifacts/evidence/ose-101/build/` listing 2026-12-14 | observed |

## 2. The first set (decision U1)

| Utility | This card? | Why |
|---|---|---|
| `cat` (stdin, `-u`, `-`) | **yes** | The most common pipeline stage. It resolves the built-in collision (U2) and exercises terminal reads, `¢d`, interrupt and `EPIPE`. R0 loops exist. |
| `wc` (`-c`, `-l`, `-w`, `-m`) | **yes** | Exercises X'15' line counting and CP037 white space (§5). It is the natural count oracle for guest tests (`… \| wc -c`). Bounded state (three counters). |
| `head -n N` | **yes** | The first utility that ends before its input does, so it makes the upstream stage see `EPIPE` (U3). It is the first option with an argument (the parser of §4.5). |
| `tail -n N` | own card | Needs a bounded ring buffer and a policy for longer input. POSIX allows a buffer "no smaller than {LINE_MAX}\*10 bytes", and libc370 has no `LINE_MAX` (U-E4), so OSE must choose one. It also has `+N`/`-N`/`-c` forms. Its design is independent of the three above. |
| `tr` | own card | POSIX defines ranges by the collation sequence and leaves other locales unspecified. z/OS applies `c1-c2` "only in POSIX locale", and an inverted range is an error. In CP037, byte order `a-z` includes 15 non-letters (X'8A'–X'90', X'9A'–X'A1'), so OSE must decide between byte order and letter order with evidence. It also needs `[:class:]` mapping, `-c`/`-C`, `-d`, `-s` and the short-`string2` rule (z/OS does not pad). Words containing `"` cannot be passed (U-E11). |
| `true`, `false` | later | The shell has no `$?`, `&&`, `\|\|`, `;` or `if` (none in `omvs.c`), so their only observable effect is the `omvs: false: exit status 1` line. They are trivial once a control-operator card exists. |
| `sleep N` | later | Useful with `&` and `wait`. libc370 `sleep()` exists (U-E3). It does no terminal I/O, so F1 does not reach it and only the forced end does (U-E8). That needs a decision of its own (a poll of the interrupt flag, or accept). |

**Recommendation:** this card's phase 2 delivers `cat`, `wc` and `head`. Next come one card for `tail` and one for `tr`. `true`, `false` and `sleep` wait for the shell's control operators, or for the human's call.

## 3. The built-in `cat` collision (decision U2)

**The problem:**
- The built-in `cat` (OSE-104) reads named files inside the shell's SVC 244 window.
- An external `cat` must read fd 0, and before M-5 it cannot open files at all (ADR 0014 tranche 2).
- Built-ins win for a simple command and are refused in a pipeline (U-E12). So today `cat` alone fails (U-E13), and so does `x | cat` (`docs/compatibility.md:102`).

**Standards:**
- POSIX `cat` is one utility: "If no file operands are specified, the standard input shall be used", and "If a file is '-', the cat utility shall read from the standard input at that point in the sequence".
- z/OS UNIX ships `cat` as an external utility *(not verified: IBM `cat` page not read)*.

The user sees one `cat`. How OSE implements it underneath is free, as long as the surface matches.

| Option | Rule | Effect | POSIX/z/OS surface |
|---|---|---|---|
| (a) status quo | built-in first; external `cat` unreachable by that word | `x \| cat` stays refused | diverges for the most common filter |
| **(b) dispatch by operands (recommended)** | Look at the stage's words after `cat`. If every word is `-u`, `-` or `--` (and there are none or only those), run `/bin/cat`, alone or in a pipeline. If any word names a file: as a simple command, run the built-in (unchanged); in a pipeline, refuse before anything starts with `omvs: cat: a file operand needs the built-in cat, which cannot run in a pipeline`, status 2. | `cat`, `cat -`, `x \| cat`, `cat \| wc` work. `cat FILE` as today. `cat FILE \| wc` refused, with a message that names the reason. | matches POSIX except `cat FILE` in a pipeline (until M-5). Divergence row for `docs/compatibility.md`. |
| (c) stages resolve built-in names to `/bin/` | in a pipeline, a word that names a built-in runs `/bin/<word>` if registered | `x \| cat` works. `cat` alone still fails (built-in, no operand). | inconsistent: the same words behave differently alone and in a pipeline |
| (d) retire the built-in | only the external `cat` | `cat FILE` stops working until M-5 | regression |
| (e) rename the built-in | e.g. built-in `catf` | `cat FILE` changes name | invents a non-POSIX name |

**Why (b):**
- It is the only option where `cat`, `cat -`, `… | cat` and `cat FILE` all behave as POSIX says, except the documented pipeline-with-file case.
- No command that works today changes its meaning.
- When M-5 gives the external `cat` file access, the built-in can be retired (or kept for the SVC 244 window) without changing what users type.

**What (b) changes in the shell (phase 2, `src/omvs/omvs.c` only):**
- A small pure function `cmd_external(word, argc, argv)` that is true for `cat` with only `-u`/`-`/`--` words. It is host-tested.
- The simple-command path (`omvs.c:2147`) calls it before `cmd_find`.
- The pipeline check (`job_builtin`, `omvs.c:1861-1872`) must see the stage's words, not only the first. `sh_jobchk` passes one word per stage today, so phase 2 passes the stage's split words to the predicate, or splits there.
- Messages: the new refusal above. A bare `cat` no longer prints the "reading the terminal" line.
- Escalation note: this is "how the shell resolves" one existing word (card trigger). It is raised here for the human's decision. It does not touch the registry's trust rule: `/bin/cat` is a registry row like `/bin/hello`.

## 4. Runtime contract of a utility

### 4.1 I/O
- **Only** `read(0, …)`, `write(1, …)`, `write(2, …)` and `close(1)` from libose. No libc370 FILE stream, no `printf` to stdout or stderr (U-E1, U-E2). Formatting (`wc`'s numbers) goes into a local buffer with `sprintf`, then `write(1)`.
- Reads of at most 4096 bytes (the pipe ring's size, OSE-204). A terminal `read` returns one line (OSE-208).
- **Write-all:** loop until all bytes are written. Stop on the cases of §4.3.
- **End:**
  - `close(1)`, checked: in line mode a partial line still buffered is sent here, and a failed TPUT is reported here (U-E6);
  - a failure gives `name: write error: <text>` on fd 2 and status 1;
  - return from `main`. No `exit()` paths with buffered data.

### 4.2 Diagnostics and status
- Diagnostics go to fd 2 as `<utility>: <message>`, one line, using `ose_strerror` texts. A failed write to fd 2 is ignored.
- Statuses:
  - 0: success;
  - 1: any error, including usage (as z/OS `tr` documents: "1 Failure because of unknown command-line option, or too few arguments");
  - 130: interrupt (§4.3);
  - 141: `EPIPE` (U3).
- Usage message: `usage: cat [-u] [-]…`, `usage: wc [-c|-m] [-lw]`, `usage: head [-n number]`.

### 4.3 Interrupt and broken pipe (decision U3)

**Interrupt** (`EINTR` from `read` or `write`, or a short count from a write to a descriptor for which `isatty` returns 1, U-E8):
- The utility stops at once: no further I/O except `close(1)`, and no message.
- Status 130 (128 + SIGINT 2), the status a POSIX shell shows for a command ended by SIGINT.
- The user asked it to stop, and with no signals the utility must end itself. Otherwise the shell's second interrupt has to force-end it, which costs storage (OSE-209 §9).

**Broken pipe** (`EPIPE` from `write(1)`, or a short count on a pipe, which the next write turns into `EPIPE`, U-E9):
- The utility stops: no message, status 141 (128 + SIGPIPE 13). This is what a POSIX shell reports for a writer killed by SIGPIPE, which also prints nothing.
- Options considered:
  - **(a) recommended:** 141, no message;
  - (b) status 1 with `cat: write error: broken pipe`: honest but noisy for the normal `… | head` case;
  - (c) status 0: hides a real failure.
- Remaining divergence: under OSE-209 §5 the shell prints `omvs: cat: exit status 141` for a non-last stage that ended this way. POSIX shells print nothing.
  - **Sub-decision U3b:** whether phase 2 also makes the shell omit that one line, for status 141 of a non-last stage. That would change `src/omvs/omvs.c`'s report function only.
  - Recommended: yes. Without it, every `… | head` prints a line.
  - If not approved, the line stays and is a documented divergence.

### 4.4 Arguments
- argv arrives with case preserved, at most 49 words and 100 characters (U-E11).
- No utility on this card needs more: `head -n 2147483647` is 4 words.

### 4.5 Option parser (R4, shared)
- libc370 has no `getopt` (U-E4), and the shell built-ins' `options()` (`omvscmd.c:84-107`) takes no option arguments.
- Phase 2 adds `ut_getopt` in the shared utility source. It follows the XBD 12.2 Utility Syntax Guidelines:
  - grouped flags (`-lw`);
  - an option argument attached or separate (`-n5`, `-n 5`);
  - `--` ends options;
  - `-` alone is an operand;
  - unknown option or missing argument: message and status 1.
- About 50 lines. A reuse check for it (musl and OpenBSD libc `getopt.c`) is recorded in §9 as deferred: neither was read at a pin. The function is small enough that ADR 0012 item 1's threshold is not reached. Reviewers may require the check.

### 4.6 Per utility
- **`cat [-u] [-]…`**
  - Copies fd 0 to fd 1 byte for byte. No translation, no substitution for control bytes, no line cutting (POSIX STDOUT: "the sequence of bytes read").
  - `-u` is accepted and changes nothing: every read is written at once.
  - Each `-` operand reads fd 0 again until EOF. On a terminal, the user can give a second `¢d` section; on a pipe, the second read returns 0 at once.
  - A file operand reached in the external program (for example `/bin/cat x`, which U2 does not route) gives `cat: x: file operands are not supported yet`, status 1.
- **`wc [-c|-m] [-lw]`**
  - Counts X'15' bytes (lines), words (§5) and bytes. `-m` counts bytes (CP037 is single-byte).
  - `-c` and `-m` together are a usage error (POSIX synopsis `[-c|-m]`).
  - No option means `-lwc`.
  - Output: the selected counts in the order lines, words, bytes, separated by one blank, then X'15'. No name and no leading or trailing blank, as POSIX specifies for no file operand ("no name shall be written and no <blank> characters preceding the pathname shall be written").
  - Counters are `unsigned long` (32-bit), so more than 4 GiB of input wraps. This is documented and not reachable in a lab session.
- **`head [-n number]`**
  - Copies up to `number` X'15'-ended lines (default 10, "as if -n 10"). A final line without X'15' counts as a line.
  - `number` is a decimal integer from 0 to 2147483647. 0 reads nothing and writes nothing (as sbase, `estrtonum(…, 0, …)`; OpenBSD requires at least 1, `strtonum(…, 1, …)`). Whether POSIX allows 0 was not extracted from the page; phase 2 checks it and lists 0 as an extension if it is not allowed.
  - It stops reading after the last line it needs and does **not** drain its input. The upstream stage then gets `EPIPE` (§4.3).
  - Lines are not limited in length (POSIX: "the line length is not restricted to {LINE_MAX} bytes").
  - The obsolescent `-number` form is not provided.

## 5. Character model
- Data are bytes. The code page is CP037 for terminal input and output (OSE-210 decision F2 (b), decided 2026-12-14 after probe G-CP; note §11), and utilities do not translate.
- **Newline** is X'15' (NL). cc370 compiles `'\n'` as X'15', but the utilities use a named constant `UT_NL 0x15`, so the same source counts the same bytes when host-compiled (where `'\n'` is X'0A'). X'25' (LF) is an ordinary byte, as in OSE-208.
- **White space** for `wc -w` is the POSIX locale's `space` class in CP037: X'05' X'0B' X'0C' X'0D' X'15' X'40'. This is exactly libc370's `isspace` at the pin (U-E5), held in a 256-bit table in the utility library rather than through `isspace`, so host tests on an ASCII host check the same bytes. A host test reads the pinned `@@isbuf.c` and checks that the table matches (bit 0x0100).
- A **word** is a maximal non-empty run of bytes that are not white space (POSIX: "a non-zero-length string of characters delimited by white space"). Bytes that are not characters in CP037, such as X'00', count as word bytes.
- **No locale:** `setlocale` exists in libc370, but OSE defines no locales. Utilities behave as in the POSIX locale over CP037, and `LANG`/`LC_*` are ignored. This is listed in `docs/compatibility.md`.
- `tr` ranges and classes are left to the `tr` card (§2).

## 6. Process and loading limits
- **One instance per module** (U-E14): `cat | cat`, `head | head` and `wc | wc` are refused at check 4 with OSE-209's message. Kept. The loading change that would lift it (OSE-209 §6, H-L1) stays a card of its own. Linking `cat` under a second name (as PIPEW/PIPER) is rejected: users would see two names for one utility.
- **Module names:** `CAT`, `WC`, `HEAD`. All are 1–8 characters, upper case, the word itself, as `HELLO` for `/bin/hello`. OSE-103 step 1 refuses a name already on the job pack queue. None of the three is expected in a TSO session's JPQ, and a phase 2 guest run of each name proves it. An OSE prefix (`OSECAT`) is the fallback if one is taken.
- **Registry rows:** `{"/bin/cat", "CAT"}`, `{"/bin/wc", "WC"}`, `{"/bin/head", "HEAD"}`, in the production part of `src/omvs/omvsreg.c` (not under `OMVS_TEST_HOOKS`). Changing the registry is an administrator rebuild (registry header), unchanged.
- **Storage:** each utility links libose and the libc370 runtime, like PIPEC1 (144 765-byte module file). Its own data is a 4096-byte buffer (`cat`, `head`) or three counters (`wc`). A five-stage job of utilities and test modules is the shape OSE-209 measured under the 512 KiB floor (U-E15). Phase 2 measures the five-stage case with the new modules again (acceptance 3). No utility on this card needs a buffer that grows with input. The bounded buffer belongs to `tail` (own card).
- **Authorization:** none. The utilities are unauthorized programs started by the shell like HELLO. They make no SVC 244 call, need no APF and touch no files.

## 7. Packaging and build (phase 2)
- **Sources:**
  - `src/utils/cat/cat.c`, `src/utils/wc/wc.c` and `src/utils/head/head.c`, one load module per utility;
  - `src/utils/lib/utlib.c` and `utlib.h`: write-all with the §4.3 rules, the fd 2 diagnostics, `ut_getopt`, the CP037 space table, the `wc` counter and the `head` line scanner as pure functions, host-testable with a stub `read`/`write`.
  - `src/utils/hello` is not touched.
  - One module per utility, rather than one module under several names, because ADR 0013's one-instance rule is per module name: a shared module would make `cat | wc` refused.
- **Build:** added to `tests/guest/omvs/build.sh` next to HELLO, the existing production command (`-I src/libose/include`, linked with the libose objects as PIPEC1 is). Then `pack` into `OSELOAD` and the sha256 list, as the other modules. A separate production build script is not proposed: the human may ask for one, but nothing else is built that way yet.
- **Deployment:** the existing OSELOAD path (OSE-101 deploy), under a lease.
- **Docs:** `docs/compatibility.md` rows for `cat`, `wc` and `head`, and the changed `cat` built-in row (U2). Divergences:
  - file operands (M-5);
  - `cat FILE` in a pipeline;
  - status 141 / 130 without signals;
  - one instance per module;
  - no locale, `-m` = bytes;
  - `head -n 0` accepted (an extension if POSIX requires a positive number).

## 8. Test plan (phase 2)

### 8.1 Host
Run with `python -I -m unittest discover -s tests/host -p "test_*.py"`, with a new `tests/host/c-utils/` C harness compiled by the host compiler as `c-omvs` is.

**Byte behaviour (EBCDIC input built from bytes, not from host characters):**
- `wc` counts:
  - empty input;
  - one X'15';
  - text without a final X'15';
  - runs of each of the six space bytes;
  - X'25' and X'00' as word bytes;
  - a word split across two reads.
- `head` at 0, 1 and N lines, and with more lines than N:
  - stops after line N and does not read further (stub counts reads);
  - final line without X'15'.
- `cat`:
  - identical bytes for all 256 values;
  - several `-` operands.

**I/O policy (stub `write` scripted per call):**
- `EINTR` before any byte gives 130 and no more calls;
- a short count on a tty fd gives 130;
- a short count on a pipe, then `EPIPE`, gives 141 with nothing on fd 2;
- a failed `close(1)` gives status 1 and a message.

**Options:**
- `-lw`, `-n5`, `-n 5`, `--`, `-`;
- unknown option, missing argument, `-c -m`, a negative or non-decimal number, a number over 2147483647: a message on fd 2 and status 1.

**Other:**
- U2 predicate `cmd_external`: `cat`, `cat -u -`, `cat --`, `cat x`, `cat -u x`, `cat -- -u` (a file named `-u`: built-in).
- CP037 space table checked against the pinned libc370 `@@isbuf.c`.

### 8.2 Guest
Under a lease. New suite `tests/guest/utils/`, OMVST registry plus the production rows. Line mode and full screen each.
- **U-1, alone on the terminal:**
  - `cat`: two typed lines, then `¢d`; output equals input;
  - `wc`: typed lines then `¢d`; counts as computed host-side;
  - `head -n 2`: ends after two typed lines without `¢d`.
- **U-2, two stages:**
  - `pipew w n=65536 | wc -c` prints `65536`;
  - `pipew w n=65536 | wc -l` prints the X'15' count of the seeded pattern (computed host-side from pipet's generator);
  - `pipew w n=65536 | cat | piper r` gives the same sha256 at both ends.
- **U-5, five stages:**
  - `pipew w n=65536 | cat | head -n 1000000 | pipec1 c | wc -c` prints `65536`, and pipec1's SHA equals pipew's;
  - storage back to its level.
- **U-P, `EPIPE`:**
  - `pipew w n=65536 | cat | head -n 1`: `head` prints one line; `cat` ends with 141, no fd 2 line; the shell's report as U3b decides; pipew reports `W ERR=` with `EPIPE`.
- **U-I, interrupt:**
  - PA1 (line mode) or `¢c` (full screen) while `cat` waits for a terminal line: status 130, nothing more read;
  - in full screen, the interrupt while `cat`'s fd 1 writes are blocked (OSE-210 S-9 method): exactly one affected call, status 130.
- **U-B:**
  - `cat x` keeps the built-in's output;
  - `cat x | wc` refused with the U2 message, status 2;
  - `cat | cat` refused (one instance);
  - `head -n x` gives a usage message and status 1.
- **After every case:** `_pstatus` shows children 0, live pipes 0, pipe bytes 0, and storage back to its level (both figures). Forced-end residue applies only where a case forces.
- **Regression:** OSE-101, 203, 204, 208, 209, 210 and M1 suites (card acceptance 4).
- **Not tested:** bytes below X'40' sent to a line-mode terminal through TPUT EDIT. The external `cat` passes them unchanged, unlike the built-in (U-E13). Their effect on a line-mode TSO screen is not established. U-1 in line mode adds one line containing X'05' and X'2F' and records what TSO shows; this is not a gate. Full screen substitutes them (OSE-210 note §11).

## 9. Reuse evaluation (ADR 0012, full)

### 9.1 R0, OSE's own code
| Code | Use |
|---|---|
| Built-in `cat`'s `cat_file` read loop (`src/omvs/omvscmd.c:254-297`) | The read loop shape. Not the output path: it writes through the shell's `cmd_out` and substitutes bytes. |
| `pipet.c` mode `c` (`tests/guest/ipc/pipet.c`, fd 0 → fd 1 copy with error reporting by op) | The fd copy and its error classification. It is a test program and stays one; the loop is re-expressed in `utlib.c`, not linked from the test source. |
| `ttyt.c` (`tests/guest/tty/ttyt.c`) | The terminal-fd behaviour it tests (`EINTR`, D1, short counts) is the contract of §4.3. No code is taken. |
| Built-ins' `options()` (`omvscmd.c:84-107`) | Too small: no option arguments. `ut_getopt` replaces it for utilities. |

### 9.2 External candidates (cloned read-only 2026-12-14; nothing built or run except the compile-only probe of §9.3)
| Candidate | Pin | Licence evidence | Size (lines) of cat / wc / head / tail / tr / sleep / true / false | Fit (ADR 0012 item 4) | Outcome |
|---|---|---|---|---|---|
| toybox `https://github.com/landley/toybox.git` | `6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb` (2026-10-05) | `LICENSE`: "Copyright (C) 2006, 2019 by Rob Landley … Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted." (0BSD) | 68 / 129 / 74 / 309 / 239 (`toys/pending`, not production) / 33 / 24 / 23 | `toys.h` and `lib/portability.h` name 70 system headers (some conditional), and 40 of them are absent from cc370 + libose (`regex.h`, `termios.h`, `sys/mman.h`, `poll.h`, `pwd.h`, `wctype.h`, `sys/wait.h`, …). Each command needs `generated/config.h` and `generated/flags.h` from toybox's own build scripts, `main.c` (364) and `lib/*.c` (6 408). Output mixes `printf`, `xputc` and `xwrite` (stdio = TPUT, U-E1). `cat -v` is ASCII-specific (`c<32`, `c+'@'`, `c>127` "M-"). `wc` uses `wcwidth` and `iswspace`. | **rejected at desk review:** the framework is the size of the job and ASCII-bound. Reconsider if OSE ever gains a stdio-to-fd bridge and a full multicall framework is wanted. |
| sbase `https://git.suckless.org/sbase` | `c546c3a5724c81cee9a11d816a38ccdf17472129` (2026-05-25) | `LICENSE` (63 lines): MIT, "© 2011 Connor Lane Smith …" | 52 / 122 / 77 / 229 / 318 / 30 / 6 / 6; plus `libutil` (38 files, 2 473) and `libutf` (2 087) | Compiles with cc370 (§9.3) once a one-line `regex.h` is supplied. But head, wc, tail and tr read through FILE streams (`getline`, `fgetrune`) and write with `printf`/`putchar` (stdio = TPUT, and no FILE↔fd bridge, U-E2). Only `cat` uses fds (`libutil/concat.c`: `read`/`writeall`). `wc` and `tr` decode input as UTF-8 (`libutf/rune.c` `charntorune`): EBCDIC letters X'81'–X'A9' are UTF-8 continuation bytes and become `Runeerror`, and digits X'F0'–X'F7' are 4-byte lead bytes that swallow the following letters. `isspacerune` (`libutf/isspacerune.c`) knows U+0009–000D and U+001C–0020 but not X'40' or X'15', so `wc -w` on CP037 text counts wrong. | **rejected after compile probe:** adapting it (R3) would replace its I/O and its whole character layer, which leaves less of sbase than R4 writes. `cat` alone is close but is about 20 lines of R0-equivalent code plus `libutil`'s `eprintf`/ARGBEGIN. Reconsider for path utilities after M-5 if a FILE↔fd bridge exists (byte-only commands such as `cmp`). |
| OpenBSD `https://github.com/openbsd/src` (sparse: `bin/cat`, `bin/sleep`, `usr.bin/wc`, `head`, `tail`, `tr`, `true`, `false`) | `d2e424d00fbb4f8ee22bca88b99d99999f4a9ed9` (2026-12-14) | BSD (Regents of the University of California) headers in each file | 236 / 300 / 160 / 1 240 (5 files) / 579 (2 files) / 125 / – / – | Compile probe (§9.3): every file fails. Missing: `err.h`; `optind`/`optarg` (no `getopt`); `STDIN_FILENO`; `u_char`; `sys/time.h`, `SIGALRM` and `struct timespec` (`sleep`); `util.h`, `wctype.h`, `int64_t` and `FMT_SCALED_STRSIZE` (`wc`). They also use `pledge`, `setlocale`/`wctype` (`wc`), `kqueue` (`tail -f`) and stdio throughout. | **rejected after compile probe:** a shim layer (`err`, `getopt`, `pledge`, wide characters, stdio rewiring) larger than the utilities. Reconsider as a semantic reference only. |
| BusyBox `https://git.busybox.net/busybox` | `394f1002438211793dd23e2dba2ecb36c987eef6` (2026-12-14) | `LICENSE`: "BusyBox is distributed under version 2 of the General Public License"; files say "Licensed under GPLv2 or later". Copyleft (ADR 0012 item 6: the human decides). | 217 / 257 / 272 / 421 / 364 / 103 / 38 / 38 (`coreutils/`), plus `libbb` | Needs `libbb` and the BusyBox applet framework (`kbuild`). stdio-based. | **rejected at desk review:** copyleft for code OSE would rewrite anyway. No human decision is requested, because no BusyBox code is proposed. |
| Heirloom Toolchest `https://github.com/eunuchs/heirloom-project` (unofficial mirror) | `2be457cd6b889105d5a550c473238e6922e4bd51` (2013-12-27) | `LICENSE/` holds COPYING, COPYING.LGPL, LICENSE, LUCENT, OPENSOLARIS.LICENSE; README: new code zlib-style, each file keeps its author's terms. `cat.c`, `wc.c`, `head.c`, `sleep.c`: "Copyright (c) 2003 Gunnar Ritter". `tail.c`, `tr.c`: "Copyright(C) Caldera International Inc. 2001-2002" (BSD-style, from Unix). | 280 / 381 / 161 / 525 / 491 / 73 / – / – | `tr.c` includes `locale.h`, `wchar.h`, `wctype.h` and Heirloom's `libcommon` (`iblok.h`). Mixed licences per file. Last upstream activity 2013. The mirror's tree cannot be checked out on Windows (`nail/nail/aux.c`, a reserved name), so files were read with `git show`. | **rejected at desk review:** mixed licences, `libcommon` and wide-character dependencies, unmaintained. |
| A `getopt` for `ut_getopt` (musl `src/misc/getopt.c`, OpenBSD `lib/libc/stdlib/getopt.c`) | not pinned | not read | – | Not evaluated: under 50 lines of R4 (§4.5). | **deferred** to phase 2 review: reviewers decide whether ADR 0012 item 1 applies to it. |

### 9.3 Compile probe (compile only; no link, no run)
- **Command:** the pinned toolchain image (`ose-toolchain:ose004-6ed1c08956ec`, cc370 1.6.3 `802dde1`). Per file:

  ```
  cc370 -O1 -I src/libose/include -I <candidate dir> -c -o x.o <file>
  ```

  Inputs were copied read-only from the clones into a scratch directory outside the repository (sbase: the eight utility sources plus `util.h`, `arg.h`, `utf.h`, `text.h`, `compat.h`; OpenBSD: the sources named above).
- **sbase:**
  - `true.c` and `false.c` RC 0;
  - `cat.c`, `head.c`, `sleep.c`, `tail.c`, `tr.c` and `wc.c` RC 1, each with 2 errors, all from `util.h:4` `regex.h: No such file or directory`;
  - with a stub `regex.h` (`typedef int regex_t;`), all six RC 0.
  - Linking was not attempted: `libutil` and `libutf` were not compiled, and stdio would route output to TPUT anyway (§9.2).
- **OpenBSD:** every file RC 1.
  - `cat.c` 6 errors (`err.h`, `optind`, `STDIN_FILENO`);
  - `head.c` 4 (`err.h`, `optarg`, `optind`);
  - `sleep.c` 5 (`err.h`, `sys/time.h`, `SIGALRM`, `optind`);
  - `tr/str.c` 5 (`err.h`, `u_char`);
  - `tr/tr.c` 3 (`err.h`, `optind`);
  - `wc.c` 19 (`err.h`, `util.h`, `wctype.h`, `int64_t`, `FMT_SCALED_STRSIZE`, `optind`, …).
- toybox, BusyBox and Heirloom were not probed: they were rejected at desk review (framework, licence, dependencies).

### 9.4 Outcome per utility
| Utility | Outcome | Reason |
|---|---|---|
| `cat` | R4 on R0 loops | All candidates use stdio, or (sbase) are trivially equal to R0. |
| `wc` | R4 | Candidates count white space and characters by Unicode, `wctype` or a locale. CP037 needs OSE's table (§5). |
| `head` | R4 | Candidates use FILE streams (`getline`, `fgets`). |
| `tail`, `tr`, `true`, `false`, `sleep` | deferred to their cards | Findings above carry over: no candidate fits as is. `tr`'s range semantics are the open question. |

## 10. Phase 2 files (after review and the human's approval)
- **New:**
  - `src/utils/lib/utlib.c`, `src/utils/lib/utlib.h`;
  - `src/utils/cat/cat.c`, `src/utils/wc/wc.c`, `src/utils/head/head.c`;
  - `tests/host/c-utils/` (C tests) and `tests/host/test_utils.py`;
  - `tests/guest/utils/` (runner and oracle) and `tests/host/test_utils_guest.py` (oracle unit tests, as for the other guest suites).
- **Changed:**
  - `src/omvs/omvsreg.c`: three production rows;
  - `src/omvs/omvs.c`: U2 dispatch, and U3b if approved;
  - `tests/guest/omvs/build.sh`: three modules, pack, sha256 list;
  - `docs/compatibility.md`: rows of §7;
  - `docs/status.md`, this card, `tasks/usage.jsonl`.
- Not changed: libc370, libose (no new call is needed), `src/utils/hello`, ADR 0013's one-instance rule, OSE-204's protocol.

## Decisions for the human
- **U1:** the first set on this card: `cat`, `wc`, `head` (recommended). `tail` and `tr` get their own cards. `true`, `false` and `sleep` wait for shell control operators.
- **U2:** the built-in collision rule: (b) dispatch by operands (recommended), or (a), (c), (d) or (e) from §3.
- **U3:** `EPIPE` gives status 141 with no message, and an interrupt gives 130 with no message (recommended). **U3b:** the shell omits the `exit status 141` line for a non-last stage (recommended), or keeps it as a documented divergence.
- **U4:** no copyleft and no R3 code is proposed (BusyBox rejected; R4 throughout). Confirm.
- **U5:** build in `tests/guest/omvs/build.sh` next to HELLO (recommended), or a new production build script.

## Not settled here
- `tr` ranges over CP037 (byte order versus letter order), class mapping and the short-`string2` rule: the `tr` card. It needs the POSIX XBD locale and collation text read at a pin, and the IBM `tr` page's "collation sequence" checked against z/OS behaviour if a source can be found.
- `tail`'s buffer bound (POSIX minimum 10 × {LINE_MAX}; libc370 has no `LINE_MAX`): the `tail` card.
- What TSO shows for control bytes sent through TPUT EDIT in line mode (§8.2, recorded not gated).
- z/OS UNIX Command Reference pages for `cat`, `wc`, `head`, `tail` and `sleep`: not read (fetch failed). Phase 2 tries the IBM Command Reference PDF or exact topic URLs before writing the `docs/compatibility.md` rows.
