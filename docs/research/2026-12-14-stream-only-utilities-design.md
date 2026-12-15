# Stream-only utilities: first set, built-in collision, runtime contract and reuse evaluation (OSE-211 phase 1)

- **Task:** `tasks/OSE-211-stream-only-utilities.md`, phase 1 (design note and full ADR 0012 reuse evaluation; no code).
- **Date:** 2026-12-14. **Baseline:** `main` `7469064` (OSE-210 merged). **Revision:** rework r3, 2026-12-15 (reviews `review/OSE-211-r1` `5e16360`, R211-1..5; `review/OSE-211-r2` `a6dcef4`, R211-6..7; `review/OSE-211-r3` `ef3bdd7`, R211-8..9; changes listed at the end).
- **Status:** proposal for independent high review and the human's decisions U1–U5 (below). Nothing here is built or run on the guest.
- **Pins read:**
  - libc370 `fcde4e8` (`src/stdio/@@isbuf.c`, `src/ctype/isspace.c`);
  - the installed cc370 1.6.3 (`802dde1`) headers in `artifacts/toolchain/cc370/include` and its `lib/libcc370rt.a`;
  - the candidate projects at the commits in §9.
- **Standards read (2026-12-14):**
  - POSIX.1-2017 (Issue 7, 2018 edition) utility pages `cat`, `wc`, `head`, `tail`, `tr`, `true`, `false`, `sleep` (`https://pubs.opengroup.org/onlinepubs/9699919799/utilities/<name>.html`).
  - IBM z/OS 3.1 UNIX System Services Command Reference, `tr` (`https://www.ibm.com/docs/en/zos/3.1.0?topic=descriptions-tr-translate-characters`).
  - IBM z/OS UNIX System Services Command Reference (`bpxa500`), read through the IBM content API on 2026-12-14 after the human approved the fetch: `cat` z/OS 3.1 (`https://www.ibm.com/docs/api/v1/content/SSLTBW_3.1.0/com.ibm.zos.v3r1.bpxa500/cat.htm`); `wc`, `head`, `tail`, `sleep` z/OS 2.5 (`https://www.ibm.com/docs/api/v1/content/SSLTBW_2.5.0/com.ibm.zos.v2r5.bpxa500/<name>.htm`). POSIX `head` re-read for the `-n` wording.
  - Earlier attempts: the topic URLs exceeded the fetcher's 10 MiB limit; a first content-API attempt in rework r1 was denied by tool permissions until the human approved it.
  - The z/OS facts are in §1 (U-Z rows), quoted from these pages; they confirm what review r1 reported.

## Summary

1. **First set on this card (U1): `cat` (standard input only), `wc`, `head`.**
   - These three exercise every part of the contract: reading the terminal and pipes, X'15' line counting, CP037 white space, an option with an argument, and `EPIPE` upstream when `head` ends early.
   - `tail` and `tr` get one card of their own each.
     - `tail` needs a bounded buffer.
     - `tr` needs a decision on EBCDIC ranges that POSIX leaves to the locale.
   - `true`, `false` and `sleep` wait. They become useful once the shell has `$?`, `&&`, `||` or `;`, and it has none of these today (§2).
2. **Built-in collision (U2), recommendation (b), dispatch by operands (§3).**
   - A `cat` whose operands are all `-` (or that has none) runs `/bin/cat`, alone or in a pipeline.
   - A `cat` with any other operand keeps the built-in as a simple command, and is refused in a pipeline.
   - This **changes the meaning of four command forms**, listed in §3.3. Three of them fail today. The fourth, `cat -` (and `cat -- -`), reads a file named `-` today and would read standard input, as POSIX says.
   - The built-in's `cat FILE` stays what it is: a display command that substitutes control bytes and cuts long lines, not a byte-preserving POSIX `cat`. That divergence is existing and documented, and U2 does not remove it.
3. **Runtime contract (§4):**
   - All I/O goes through libose `read`/`write` on fds 0–2, never libc370 stdio.
   - Diagnostics go to fd 2 as `name: message`.
   - fd 1 is closed explicitly and the result checked.
   - Statuses:
     - 0: success;
     - 1: an I/O error or an operand error;
     - 2: a command-line (usage) error, as z/OS `cat`, `wc` and `head` document (U-Z1, U-Z2);
     - 130: after an interrupt;
     - 141: after `EPIPE`, with no message (U3).
   - `wc` counts in signed 64-bit and reports an overflow as an error instead of wrapping.
4. **Characters (§5):**
   - Data are bytes in CP037.
   - Newline is X'15'; X'25' is an ordinary byte.
   - White space for `wc -w` is the POSIX-locale set in CP037 (X'05' X'0B' X'0C' X'0D' X'15' X'40'). It equals libc370's `isspace` at the pin and is held in OSE's own table.
   - No locale; `-m` counts bytes.
5. **Reuse (§9):**
   - Five userlands evaluated at pins, two compile-probed with cc370. None is fit as is:
     - sbase `cat` is fd-based and close, but its other utilities read through FILE streams and decode UTF-8;
     - OpenBSD needs `err(3)`, `getopt`, `pledge` and wide characters;
     - toybox needs its generated framework;
     - BusyBox is copyleft;
     - Heirloom has mixed licences and is unmaintained.
   - Utilities: **R4 (new OSE code) on R0 loops.**
   - **Option parser**, evaluated separately (§9.3): musl 1.2.5 `getopt.c` (MIT, 106 lines, the standard POSIX `getopt()` API) is the recommended **R2**. Under ADR 0004 it is **not vendored**. It is pinned in `ose.lock.json` (commit `0784374d…`, release asset and sha256, file hash), fetched into the cache outside Git with hash checks, and compiled unchanged from there with two OSE-owned stub headers (§4.5.1). sbase `arg.h` (MIT, 64 lines of macros) is the alternative, consumed the same way. Either is a new pin, so the human decides (U4). Copying the file into the repository instead would need an ADR exception (U4b, not recommended). The R4 fallback is `ut_getopt`. OpenBSD `getopt_long.c`, toybox `lib/args.c` and BusyBox `getopt32.c` are rejected.
6. **Package boundary (U5, §7):**
   - The MVP install job deletes and recreates its target library (`scripts/pkg/install.jcl` step 1), while the shell runs members only from its own `<hlq>.OSE.LOAD` (`src/omvs/omvsexec.c` steps 2–3). So an MVP package cannot deliver a runnable utility today without a reviewed change to one of the two.
   - Recommendation: on this card the three utilities are a **clearly separable small utility package, `OSEUTIL`**, with its own metadata file, sources, member list, licence notices, reproducible XMIT of just its members and sha256 manifest. It is deployed as members of the OSE library through the existing path.
   - The MVP install route is a **later packaging gate**: its own card, before any utility is called `supported`. Until then the compatibility rows say `limited`.

## 1. Facts this design builds on

| Id | Fact | Source | State |
|---|---|---|---|
| U-E1 | libc370 stdio is TSO line I/O: output is flushed at each newline and written with TPUT EDIT,WAIT,HOLD. It never reaches a pipe or the full-screen channel. | OSE-208 note E-9 (libc370 `@@fputc.c`, `@@fflush.c`); OSE-210 note §16 (H-S11) | documented |
| U-E2 | libose's `stdio.h` has no bridge between FILE streams and descriptors: `fdopen` and `fileno` fail with `ENOSYS`. | `src/libose/include/stdio.h:1-12` | by construction |
| U-E3 | libose `unistd.h` gives `read`, `write`, `close`, `isatty`, `pipe` and others. libc370's own `unistd.h` declares only `sleep()` and `usleep()`. | `src/libose/include/unistd.h:1-40`; `artifacts/toolchain/cc370/include/unistd.h:9-15` | by construction |
| U-E4 | The cc370 headers have no `getopt.h`, `err.h` or `wctype.h`, and no `getopt`, `optarg` or `optind` anywhere under `artifacts/toolchain/cc370` (`grep -rl getopt` empty). `locale.h`, `wchar.h`, `ctype.h` and `limits.h` exist. `limits.h` has no `LINE_MAX`. | the headers listed; grep 2026-12-14 | observed |
| U-E5 | libc370 `isspace` is true for exactly X'05', X'0B', X'0C', X'0D', X'15' and X'40'. `isalpha` is true for the 52 EBCDIC letters X'81'–X'89', X'91'–X'99', X'A2'–X'A9', X'C1'–X'C9', X'D1'–X'D9', X'E2'–X'E9'. | libc370 `fcde4e8` `src/stdio/@@isbuf.c` (table `__isbufR`, bit 0x0100 space, 0x0002 alpha), decoded 2026-12-14 | documented |
| U-E6 | A terminal fd 1 or 2 in line mode is line-buffered, 255 bytes per descriptor: X'15' ends a line, a full buffer is sent as a line, and X'25' is ordinary. A failed TPUT is reported by the call that caused it, or by the next `write` or `close`. | OSE-208 note decisions 3 and 9, §3 | documented, guest-tested in OSE-208 |
| U-E7 | Terminal end of file is `¢d` at the end of a line (D1): with nothing before it, `read` returns 0. | OSE-208 note decision 6, D1 table | guest-tested in OSE-208 and OSE-210 |
| U-E8 | Interrupt without signals (F1, R210-11): `¢c`, `¢v` or PA1 affects one `TTY` call of each foreground process. The call returns `-1`/`EINTR` if no byte was transferred, or a write's short count if some were. A stage whose fds 0–2 are all pipes sees no interrupt; it sees EOF or `EPIPE` as its neighbours end. | OSE-210 note decision 6, §6 (F1) | guest-tested in OSE-210 (H-S9) |
| U-E9 | Pipe `write` returns n, or the bytes already written once the reader end closes, else `-1`/`EPIPE`. There is no `SIGPIPE`. `read` returns 0 at EOF. | OSE-204 note decision 3, §2 | guest-tested in OSE-204/209 |
| U-E10 | The shell reports a stage's nonzero status as `omvs: x: exit status n` (in stage order, after the job is reaped). The job's status is the last stage's. | OSE-209 note §5 | guest-tested in OSE-209 |
| U-E11 | argv reaches a child as an EXEC PARM built by `pr_argv_parm`: at most 49 words after `argv[0]` and 100 characters. A word containing a blank or empty is quoted, a word containing `"` is `EINVAL`, and nothing is upper-cased. The child sees its arguments in the case typed, so TSO CALL's upper-casing of operands does not apply. Evidence: `pipet.c` matches lowercase keys (`tests/guest/ipc/pipet.c:164-176`) in every OSE-204/209 guest run. | `src/process/process.h:23-36`; `tests/guest/ipc/pipet.c` | by construction, observed |
| U-E12 | A command word without `/` resolves to `/bin/<word>`, and the registry maps exact paths to 1–8 character member names. Built-ins win for a simple command (`omvs.c:2147`) and are refused in a pipeline (`omvs.c:1867`, `1952`). | `src/omvs/omvsreg.c`, `src/omvs/omvs.c` | by construction |
| U-E13 | **Built-in `cat`:** options are scanned by `options()` with no letters allowed. So `-u` is `invalid option -- 'u'` (status 1), `--` ends the options, and `-` alone is an **operand**, which the built-in opens as a file named `-`. With no operand it says `cat: reading the terminal is not supported; name a file` (status 1). It is not byte-preserving: bytes below X'40' and X'FF' are shown as `.`, every X'15' ends a terminal line, and lines are cut at 160 characters (`OMVS_OUT_MAX`). | `src/omvs/omvscmd.c:84-107, 254-314`; `docs/compatibility.md:73` | by construction |
| U-E14 | One running instance per module name (ADR 0013 decision 4): `cat \| cat` is refused before anything starts. | OSE-209 note §6 | guest-tested in OSE-209 |
| U-E15 | A five-stage job of five distinct libose-linked modules (PIPEW, PIPEC1–3, PIPER) started under the 512 KiB spawn floor and moved 64 KiB intact. Module files: PIPEC1 144 765 bytes, TTYT 178 337 bytes, HELLO 84 813 bytes (last OSE-210 build). | OSE-209 card handoff (H-F1 holds); OSE-210 worktree build listing 2026-12-14 | observed |
| U-E16 | `libcc370rt.a` holds `@@DIVDI3`, `@@MODDI3` and `@@MULDI3` (signed 64-bit) and no unsigned 64-bit division helper. A probe source with `int64_t` counters, an overflow test against `INT64_MAX` and a decimal formatter compiles with `cc370 -O1 -Wall` (RC 0, no warnings) and calls `@@MODDI3`/`@@DIVDI3`. Compiled only; not linked or run. | `strings artifacts/toolchain/cc370/lib/libcc370rt.a`; probe 2026-12-14 (§9.5) | observed (compile) |
| U-E17 | The shell runs a member only if BLDL finds it in **its own library's DCB** (`<hlq>.OSE.LOAD`) and LOADs it by that directory entry. The registry is compiled into OMVS. A registered path whose member is absent is refused (`EXT_NOT_IN_LIBRARY`), with no LOAD. | `src/omvs/omvsexec.c:18-30, 137-155, 242-256`; `src/omvs/omvsreg.c:1-23` | by construction, guest-tested (OSE-103 IEFBR14 case) |
| U-E18 | The MVP package platform builds **one** module per package from `sources` (no include paths, no second module): `scripts/pkg/pkg.py:69, 133-145`. The generated install job **deletes the target library** (`DELETE {LIBRARY} NONVSAM SCRATCH PURGE`) and recreates it from the package's XMIT (`scripts/pkg/install.jcl` steps 1–2). | the files named | by construction |

**z/OS facts** (quoted from the IBM pages named in the header, read 2026-12-14; they confirm review r1's report):

| Id | Fact (quotes from the IBM page unless marked POSIX) | Consequence here |
|---|---|---|
| U-Z1 | `wc` exit 2: "Failure because of an incorrect command-line option." `head` exit 2: unknown command-line option, or "Missing or incorrect num in an -n option." `head` exit 1: cannot open an input file, read error on stdin, write error on stdout, invalid code set or failed conversion. `wc` exit 1: "Inability to open the input file.", invalid code set, conversion failures. | §4.2: usage errors exit 2, I/O and operand errors exit 1, in all three utilities. |
| U-Z2 | `cat` (z/OS 3.1) exit 1 covers code set and conversion failures, "An incorrect command-line argument.", "Inability to open the input file.", "End of the file detected on stdout.", "The input file is the same as the output file."; exit 2: "An incorrect command-line argument". The page lists an incorrect argument under both values. | §4.2: OSE uses 2 for every command-line error (unknown option) and 1 for I/O and operand errors. Where z/OS's own page is ambiguous, 2 matches `wc` and `head`. |
| U-Z3 | `wc`: "The order of options can dictate the order in which wc displays counts. For example, wc -cwl displays the number of bytes, then the number of words, then the number of <newline>s." Default "wc -lwc". The page states no padding and nothing about a name for stdin. POSIX: "%d %d %d %s\n", <newlines>, <words>, <bytes>, and no name or blanks for stdin. | §4.6, decision U3c (POSIX order recommended). |
| U-Z4 | Formats: `cat [-Bsu] [-v[et]] [-W option[,option]...] [file ... file ...]`; `wc [-Blw] [-c\|-m] [-W option[,option] …] [file ... file ...]`; `head [-B] [-W option[,option] ... ] [-b\|-c\|-k\|-l\|-m\|-n num] [file ... file ...]` and `head [-B] [-W option[,option] ... ] [-num] [file ... file ...]`. `-B` disables automatic conversion of tagged files; `-W filecodeset=`/`pgmcodeset=` convert code sets ("The only supported values for pgmcodeset are IBM-1047 and 1047"); `cat -s` suppresses the message for an unreadable file, `-v`/`-e`/`-t` show unprintable characters, `$` and tabs; `head -b/-k/-m` count 512-byte blocks, KiB, MiB; `head -c` bytes; `head -l` lines. | §4.6: not provided on this card, each a usage error (status 2), each listed by name in `docs/compatibility.md`. Code-set options have no meaning without file tagging and with CP037 programs (OSE-210 F2 (b); z/OS's program code set is IBM-1047). `head -c` is a candidate for a later card. |
| U-Z5 | POSIX `head`: "The application shall ensure that the number option-argument is a positive decimal integer." z/OS states nothing about 0. POSIX removed `-number` ("The obsolescent -number form is removed", Issue 6); z/OS still lists `-num`. | §4.6: `-n 0` is a usage error (status 2), as OpenBSD; `-number` not provided (POSIX), a listed divergence from z/OS. |
| U-Z6 | `tail` (z/OS 2.5): `+number`/`-number` forms with units b, c, k, l/n, m; no buffer limit stated; `-f` polls "Every two seconds". `sleep`: "sleep seconds"; exit 2 for no or incorrect seconds. | Input for the `tail` and `sleep` cards; nothing on this card. |

## 2. The first set (decision U1)

| Utility | This card? | Why |
|---|---|---|
| `cat` (stdin, `-u`, `-`) | **yes** | The most common pipeline stage. It resolves the built-in collision (U2) and exercises terminal reads, `¢d`, interrupt and `EPIPE`. R0 loops exist. |
| `wc` (`-c`, `-l`, `-w`, `-m`) | **yes** | Exercises X'15' line counting and CP037 white space (§5). It is the natural count oracle for guest tests (`… \| wc -c`). Bounded state (three 64-bit counters). |
| `head -n N` | **yes** | The first utility that ends before its input does, so it makes the upstream stage see `EPIPE` (U3). It is the first option with an argument (the parser of §4.5). |
| `tail -n N` | own card | Needs a bounded ring buffer and a policy for longer input. POSIX allows a buffer "no smaller than {LINE_MAX}\*10 bytes", and libc370 has no `LINE_MAX` (U-E4). It also has `+N`/`-N`/`-c` forms. |
| `tr` | own card | POSIX defines ranges by the collation sequence and leaves other locales unspecified. z/OS applies `c1-c2` "only in POSIX locale", and an inverted range is an error. In CP037, byte order `a-z` includes 15 non-letters (X'8A'–X'90', X'9A'–X'A1'). It also needs `[:class:]`, `-c`/`-C`, `-d`, `-s` and the short-`string2` rule (z/OS does not pad). Words containing `"` cannot be passed (U-E11). |
| `true`, `false` | later | The shell has no `$?`, `&&`, `\|\|`, `;` or `if`, so their only observable effect is the `omvs: false: exit status 1` line. |
| `sleep N` | later | Useful with `&` and `wait`. It does no terminal I/O, so F1 does not reach it and only the forced end does (U-E8); that needs a decision of its own. |

**Recommendation:** this card's phase 2 delivers `cat`, `wc` and `head`. Next come one card for `tail` and one for `tr`. `true`, `false` and `sleep` wait for the shell's control operators, or for the human's call.

## 3. The built-in `cat` collision (decision U2)

### 3.1 The problem
- The built-in `cat` (OSE-104) reads named files inside the shell's SVC 244 window and displays them (U-E13).
- An external `cat` must read fd 0, and before M-5 it cannot open files (ADR 0014 tranche 2).
- Built-ins win for a simple command and are refused in a pipeline (U-E12), so today `cat` alone fails and so does `x | cat` (`docs/compatibility.md:102`).

POSIX `cat` is one utility: "If no file operands are specified, the standard input shall be used", and "If a file is '-', the cat utility shall read from the standard input at that point in the sequence". Its output is "the sequence of bytes read".

| Option | Rule | Effect |
|---|---|---|
| (a) status quo | built-in first; external `cat` unreachable by that word | `x \| cat` stays refused |
| **(b) dispatch by operands (recommended)** | §3.2 | `cat`, `cat -`, `cat -u`, `x \| cat`, `cat \| wc` run the external, byte-preserving `cat`. `cat FILE` runs the built-in as today. `cat FILE \| wc` is refused with a message naming the reason. |
| (c) stages resolve built-in names to `/bin/` | in a pipeline, a word that names a built-in runs `/bin/<word>` if registered | `x \| cat` works; `cat` alone still fails; the same words behave differently alone and in a pipeline |
| (d) retire the built-in | only the external `cat` | `cat FILE` stops working until M-5 |
| (e) rename the built-in | e.g. built-in `catf` | `cat FILE` changes name; a non-POSIX name |

### 3.2 The rule (b), exactly
The shell applies a pure predicate `cmd_cat_external(argc, argv)` to a stage or simple command whose first word is `cat`. It scans as XBD 12.2 guidelines 4–10 do:
1. Words from `argv[1]` onwards are options while they begin with `-` and are not exactly `-`.
   - The word `--` ends the options and is consumed.
   - Option letters are not judged here: any letter, valid or not, is left to whichever `cat` runs.
2. The remaining words are operands.
3. **External** if every operand is exactly `-`, or there are no operands. Otherwise **built-in**.

| Command | Today | Under (b) |
|---|---|---|
| `cat` | built-in: "reading the terminal is not supported", status 1 | external: reads fd 0 |
| `cat -u` | built-in: `invalid option -- 'u'`, status 1 | external: reads fd 0 |
| `cat -` | built-in: **opens the file named `-`** | external: reads fd 0 (**meaning changes**) |
| `cat -- -` | built-in: opens the file named `-` | external: reads fd 0 (**meaning changes**) |
| `cat -- --` | built-in: opens the file named `--` | built-in, unchanged (operand `--` is a file) |
| `cat ./-` | built-in: opens the file named `-` | built-in, unchanged: the way to name that file |
| `cat FILE`, `cat -- FILE` | built-in | built-in, unchanged |
| `cat -x` | built-in: `invalid option -- 'x'`, status 1 | external: usage error, status 2 |
| `cat -x FILE` | built-in: invalid option, status 1 | built-in, unchanged |
| `cat -u FILE` | built-in: `invalid option -- 'u'`, status 1 | built-in; the result is decision **U2b** (§3.4): accepted (U2b yes, recommended) or `invalid option -- 'u'`, status 1, unchanged (U2b no) |
| `x \| cat`, `cat \| x`, `x \| cat - \| y` | refused: a built-in cannot run in a pipeline, status 2 | external stage |
| `x \| cat FILE` | refused (built-in in a pipeline), status 2 | refused before anything starts: `omvs: cat: a file operand needs the built-in cat, which cannot run in a pipeline`, status 2 |

### 3.3 What changes meaning, and why that is accepted
- **`cat` and `cat -u`** fail today; they start to work.
- **`cat -x`** fails today with status 1; it fails with status 2 (z/OS usage status, U-Z1/U-Z2).
- **`cat -` and `cat -- -`** read a file named `-` today. Under (b) they read standard input, as POSIX requires. A file named `-` remains reachable as `cat ./-`.
  - This is the one form whose working behaviour changes.
  - It is accepted because the built-in's reading is the non-POSIX one (POSIX names `-` as standard input), and because the alternative leaves the POSIX spelling `cat -` meaning something else forever.
  - Recorded in `docs/compatibility.md` (changed row) and in the decision U2 text.

### 3.4 What (b) does not fix
- **The built-in `cat FILE` is not a POSIX `cat`.** It substitutes `.` for bytes below X'40' and X'FF', and cuts terminal lines at 160 characters (U-E13). So `cat FILE` (built-in, display) and a byte-preserving `cat` differ for any file with control bytes or long lines.
  - This is the existing, documented OSE-104 divergence, unchanged by this card. The note and the compatibility row say so explicitly instead of claiming POSIX behaviour.
  - Its end is M-5: an external `cat` with file access, after which the built-in retires or stays only for the SVC 244 recovery window.
- **`cat FILE` in a pipeline** stays refused until M-5.
- **Built-in `-u` (decision U2b, separate from the dispatch choice):** dispatch (b) sends `cat -u FILE` to the built-in, which today refuses `-u`. U2b decides the built-in's contract, independently of which U2 option is chosen:
  - **U2b yes (recommended):** the built-in accepts `-u` and ignores it, as POSIX `-u` is valid with file operands and the built-in writes each line at once anyway. A one-letter change to `omvscmd.c` (`options(…, "u", …)`). Compatibility row: `-u` accepted. Tests: `cat -u FILE` gives the same output as `cat FILE`.
    - **This is an authorized-code change (R211-9).** The built-in `cat` is a file built-in. `run_builtin` (`omvs.c:478-511`) calls `auth_begin()` before `cmd_call()`, so the built-in's option parsing in `omvscmd.c` runs with SVC 244 authorization set.
    - It therefore needs two things beyond the U2b decision itself:
      1. the human's separate approval of an authorized-code change (standing rule);
      2. an independent privileged-code review of the phase-2 diff to `omvscmd.c` (AGENTS.md).
    - See §3.6.
  - **U2b no:** `cat -u FILE` stays `invalid option -- 'u'`, status 1, and the code that runs in the window is unchanged. Compatibility row: divergence, `-u` refused with a file operand. Tests: that message and status.

### 3.5 Where it goes (phase 2, `src/omvs/` only)
- `cmd_cat_external` sits next to `cmd_find` (pure, host-tested with every row of the §3.2 table).
- The simple-command path (`omvs.c:2147`) consults it before `cmd_find`.
- The pipeline check (`job_builtin`, `omvs.c:1861-1872`) must see the stage's words, not only the first. `sh_jobchk` passes one word per stage today, so phase 2 passes the split words to the predicate.
- The registry's trust rule is unchanged: `/bin/cat` is a registry row like `/bin/hello`.
- Escalation note: this changes how the shell resolves one existing word (card trigger); hence decision U2.

### 3.6 Authorized surface in phase 2 (R211-9)
The utilities themselves run unauthorized (§6). The shell changes do not all stay outside the authorized path.

| Change | Runs authorized? | Why it is security-relevant | Routing |
|---|---|---|---|
| Built-in `-u` (U2b yes), `omvscmd.c` `cat` option set | **Yes**: inside the SVC 244 window (`run_builtin`, `omvs.c:489-501`) | Changes code executed with JSCBAUTH set | Human authorized-code approval before phase 2 writes it, and an independent privileged-code review of the diff |
| `cmd_cat_external` predicate, `omvscmd.c` | No: called before `run_builtin` | Decides whether a `cat` command opens the window (built-in) or starts an unauthorized child. A wrong answer sends an operand form into the window. | Independent privileged-code review of the diff (it guards the window entry). Host tests over every row of §3.2. |
| Simple-command path and pipeline check, `omvs.c` | No | The same routing decision, and the rule that a file built-in never runs in a pipeline (no window while a child exists, `omvs.c:484`) | As above |
| U3b, `omvs.c` status report | No | None beyond the message | Normal review |

- If the human chooses **U2b no**, no code that runs inside the window changes. The privileged-code review still covers the routing rows, because they decide entry to the window.
- The card's Risk line is corrected accordingly: the earlier "no authorized code expected" was wrong for U2b yes.

## 4. Runtime contract of a utility

### 4.1 I/O
- **Only** `read(0, …)`, `write(1, …)`, `write(2, …)` and `close(1)` from libose. No libc370 FILE stream, and no `printf` to stdout or stderr (U-E1, U-E2). Numbers are formatted by OSE's own decimal routine into a local buffer.
- Reads of at most 4096 bytes. A terminal `read` returns one line.
- **Write-all:** loop until all bytes are written, and stop on the cases of §4.3.
- **End:**
  - `close(1)`, checked (U-E6); a failure gives `name: write error: <text>` on fd 2 and status 1;
  - return from `main`;
  - the only `exit()` is the usage path (§4.5), taken before anything is written to fd 1.

### 4.2 Diagnostics and status
- Diagnostics go to fd 2 as `<utility>: <message>`, one line, using `ose_strerror` texts. A failed write to fd 2 is ignored.

| Status | When | Alignment |
|---|---|---|
| 0 | success | POSIX, z/OS |
| 1 | read or write error on fd 0/1; an operand the external program cannot serve (`/bin/cat x`: `cat: x: file operands are not supported yet`); `wc` count overflow | POSIX (>0); z/OS split (U-Z2) |
| 2 | command-line error: unknown option, missing or invalid option argument, `wc -c` with `-m`, an option z/OS has and OSE does not (U-Z4) | z/OS `wc`/`head` (U-Z1), `cat` split (U-Z2); POSIX (>0) |
| 130 | interrupt (§4.3) | POSIX shell convention for SIGINT (128 + 2) |
| 141 | `EPIPE` (§4.3) | POSIX shell convention for SIGPIPE (128 + 13) |

- Usage message, then status 2: `usage: cat [-u] [-]...`, `usage: wc [-c|-m] [-lw]`, `usage: head [-n number]`.

### 4.3 Interrupt and broken pipe (decision U3)
**Interrupt** (`EINTR` from `read` or `write`, or a short count from a write to a descriptor for which `isatty` returns 1, U-E8):
- The utility stops at once: no further I/O except `close(1)`, and no message.
- Status 130. With no signals the utility must end itself; otherwise the shell's second interrupt has to force-end it, which costs storage (OSE-209 §9).

**Broken pipe** (`EPIPE` from `write(1)`, or a short count on a pipe, which the next write turns into `EPIPE`, U-E9):
- The utility stops: no message, status 141. A POSIX shell reports a SIGPIPE death the same way and prints nothing.
- Options considered:
  - **(a) recommended:** 141, no message;
  - (b) status 1 with `write error: broken pipe`: noisy for the normal `… | head` case;
  - (c) status 0: hides a real failure.
- **Sub-decision U3b:** whether the shell also omits its `omvs: cat: exit status 141` line (OSE-209 §5) for a non-last stage. That changes only `src/omvs/omvs.c`'s report function.
  - Recommended: yes, as POSIX shells print nothing.
  - If not approved, the line stays and is a documented divergence.

### 4.4 Arguments
- argv arrives with case preserved, at most 49 words and 100 characters (U-E11).
- No utility on this card needs more: `head -n 2147483647` is 4 words.

### 4.5 Option parsing (decision U4; evaluation §9.3)
- **Recommended (R2):** musl 1.2.5 `src/misc/getopt.c`, compiled unchanged from the pinned, hash-checked cache copy (§4.5.1). It is not copied into the repository.
  - Two OSE-owned stub headers satisfy its musl-internal includes: `locale_impl.h` (`#define __lctrans_cur(x) (x)`) and `stdio_impl.h` (`FLOCK`/`FUNLOCK` as no-ops, `weak_alias` empty).
  - It follows the XBD 12.2 guidelines:
    - grouped flags;
    - an option argument attached or separate;
    - `--` ends options and is consumed;
    - `-` alone is an operand;
    - options stop at the first operand (no permutation).
  - Utilities call it with a leading `:` in the option string and `opterr = 0`. musl's own message routine (stdio, so TPUT) is then never reached. A `?` return (unknown letter) or `:` return (missing argument) makes the utility write `cat: invalid option -- 'x'` or `head: option requires an argument -- 'n'` to fd 2, then the usage line, and exit 2.
  - `mbtowc` reads one byte (`MB_LEN_MAX` is 1 in libc370), so option letters are single CP037 bytes.
  - External names (8 characters, upper-cased by cc370): `GETOPT`, `OPTARG`, `OPTIND`, `OPTERR`, `OPTOPT`, `__OPTPOS`, `__OPTRES` (from `__optreset`), `__GETOPT` (from `__getopt_msg`). They are distinct from one another, and libc370 defines none of them (U-E4). Phase 2 checks the link map.
  - **Why over `arg.h`:** `getopt()` is the interface POSIX defines and every later ported utility expects (OpenBSD failed partly on its absence, §9.2). It is plain C rather than control-flow macros, and it has no `abort()` path.
- **Alternative (R2):** sbase `arg.h` (64 lines of `ARGBEGIN`/`EARGF` macros, MIT, compiles with cc370). Its `EARGF(x)` calls `abort()` if `x` returns, so each utility's `usage()` must exit; a host test would cover it.
- **Fallback (R4):** `ut_getopt`, about 50 lines with the same behaviour, if the human declines both new pins.

### 4.5.1 How the parser source is consumed (ADR 0004; R211-8)
ADR 0004 decision 4 says upstream source is not vendored. Decision 5 sends fetched sources to a cache outside Git, checked against the lock. ADR 0012 R2 says "Pin it under ADR 0004". The parser follows that route. Copying it into `src/` is not proposed.

- **Lock entry (`ose.lock.json`, OSE's own lock; `dependencies.lock.json` is the vendored platform lock and is never edited in OSE):**

  | Key | Value |
  |---|---|
  | `name` | `musl` |
  | `role` | `getopt() for OSE utilities (src/misc/getopt.c only)` |
  | `source_url` | `https://git.musl-libc.org/git/musl` |
  | `commit` | `0784374d561435f7c787a555aeab8ede699ed298`: tag `v1.2.5`, a lightweight tag (`git ls-remote`, 2026-12-15). Commit subject "release 1.2.5", 2024-02-29 |
  | `version` / `tag` | `1.2.5` / `v1.2.5` |
  | `artifacts` | `https://musl.libc.org/releases/musl-1.2.5.tar.gz`, sha256 `a9a118bbe84d8764da0ea0d28b3ab3fae8477fc7e4085d90102b8596fc7c75e4` |
  | `files` (new optional key) | `src/misc/getopt.c` sha256 `6b027d4054958f58e8b626b28f84562c3616cc40eb196960c4d11f624cd4f2e2`; `COPYRIGHT` sha256 `f9bc4423732350eb0b3f7ed7e91d530298476f8fec0c6c427a1c04ade22655af` |
  | `license_spdx` | `MIT`, read from `COPYRIGHT` at the pin (ADR 0004 decision 6) |
  | `redistribution` | `permitted (MIT; notice must accompany copies)` |
  | `patches` | `[]` (R2: unchanged) |
  | `pinned_by` | `ADR-0012 R2; OSE-211 U4` |

  - **Hashing rule (upstream README):** the file hashes are over upstream bytes, not over a working tree.
  - **Rework r3 evidence:** a shallow `git fetch` of the commit gave `git cat-file blob` hashes for `src/misc/getopt.c`, `COPYRIGHT` and `VERSION` that are byte-identical to the same files in the release tarball.
  - **Second source for the tarball hash:** review r3 matched it independently against Debian and Buildroot records. The tag commit and the tarball therefore agree.
  - **Signature:** the detached `.asc` signature has not been verified by OSE. Phase 2 records either a verification against a key fingerprint taken from a second source, or the human's acceptance of the hash and commit agreement above in its place.
- **Manifest:** `upstream/musl/MANIFEST.md` (the ADR 0004 layout). It states:
  - what is used (one file) and why (§9.3);
  - the two stub headers and that they are OSE's;
  - the build note (§4.5);
  - the reconsider-when trigger of the register row.

  There is no `patches/` directory, because R2 allows no patch.
- **Notice:** `upstream/musl/COPYRIGHT`, a copy of the licence text at the pin. This follows the precedent of `upstream/platform/LICENSE`; it is licence text, not source.
  - `OSEUTIL.manifest.json` carries the notice text, because the member XMIT contains object code derived from the file.
  - A release-level notice is new for OSE: OSE has no `THIRD-PARTY.md` (the platform's one is not vendored, `ose.lock.json` `not_vendored`). Phase 2 adds `THIRD-PARTY.md` at the root, listing musl `getopt.c` (MIT) and pointing to `upstream/musl/COPYRIGHT`.
- **Fetch and hash enforcement:** a new `scripts/upstream/fetch.py <component>` reads the lock entry. It then:
  1. downloads the release asset to `artifacts/cache/<component>/` (already ignored by Git, `.gitignore:2`), unless the cached copy has the lock's sha256;
  2. refuses an asset whose sha256 differs from the lock;
  3. extracts only the files named in `files`. Each must be a regular tar member under the expected top directory: no links, absolute paths or `..`;
  4. refuses any extracted file whose sha256 differs.

  - The build never downloads. `tests/guest/omvs/build.sh` takes `getopt.c` only from the cache, and re-checks its sha256 against the lock before compiling. It fails with a message naming `fetch.py` if the copy is absent or differs.
  - The build is offline once the cache is warm (ADR 0004 consequences).
  - The fetch treats the download as untrusted: it is not run, it is opened only by the extractor, and the extractor runs with `-I`.
- **Repository check:** `scripts/check_repo.py` already checks the lock's required keys, commit SHA and artifact sha256 format. Phase 2 extends it to check the new optional `files` key: 64-hex sha256 values and relative paths without `..`.
  - Phase 2 also adds a check that no `getopt.c` exists under `src/`, so the file cannot be vendored by accident.
  - `upstream/README.md` documents the new `files` key in the schema.
- **Host tests (`tests/host/test_upstream_fetch.py`, no network):** run `fetch.py` against a local fake tarball and a fake lock. They check:
  - an accepted asset;
  - an asset hash mismatch is refused;
  - a file hash mismatch is refused;
  - a symlink member is refused;
  - a `..` member is refused;
  - only the named files are extracted.
- **`arg.h`, if U4 picks the alternative:** the same route. sbase has no release asset at `c546c3a5`, so `fetch.py` fetches that commit with `git fetch --depth 1` instead. It checks the blob sha256 of `arg.h` and `LICENSE` against `files`, then copies them to the cache. The lock entry uses `artifacts: []`, plus `files` and `license_spdx` `MIT` from `LICENSE` at the pin.
- **The other way, not recommended (U4b):** copy the file into `src/utils/lib/`. That conflicts with ADR 0004 decision 4, and accepted ADRs are not edited. It would need a new ADR, approved by the human, recording a narrow exception (single unchanged files under a set size, with the lock entry and a check that the copy matches the pinned blob). The pinned route above needs no exception and costs one script and its tests.

### 4.6 Per utility
- **`cat [-u] [-]...`**
  - Copies fd 0 to fd 1 byte for byte. No translation, no substitution and no line cutting (POSIX: "the sequence of bytes read").
  - `-u` is accepted and changes nothing: every read is written at once.
  - Each `-` operand reads fd 0 again until EOF.
  - Any other operand gives status 1 (§4.2); U2 routes such commands to the built-in, so only `/bin/cat x` reaches this.
  - Options beyond `-u` (z/OS has more, U-Z4): status 2.
- **`wc [-c|-m] [-lw]`**
  - Counts X'15' bytes (lines), words (§5) and bytes. `-m` counts bytes (CP037 is single-byte).
  - `-c` and `-m` together are a usage error (POSIX synopsis `[-c|-m]`).
  - No option means `-lwc`.
  - **Order (decision U3c):** lines, words, bytes, whatever the option order (POSIX: "%d %d %d %s\n", <newlines>, <words>, <bytes>). z/OS uses option order (U-Z3); following POSIX is recommended because the POSIX order is what portable scripts parse, and the divergence is listed.
  - Output: the selected counts separated by one blank, then X'15'. No name and no leading or trailing blank, as POSIX specifies for no file operand.
  - **Counters** are `int64_t` (U-E16). Before each addition the counter is compared with `INT64_MAX - n`. On overflow, `wc` stops reading, writes `wc: count too large` to fd 2, writes no counts, and exits 1. A count is never wrapped (ADR 0014 decision 5: no silent approximation).
  - 2^63 bytes cannot be reached in a lab session. The path is host-tested by starting the counter state near `INT64_MAX` through the pure counting function (§8.1), not with a large fixture.
- **`head [-n number]`**
  - Copies up to `number` X'15'-ended lines (default 10, "as if -n 10"). A final line without X'15' counts as a line.
  - `number` is a positive decimal integer, 1 to 2147483647, as POSIX requires (U-Z5).
  - `0`, a sign, non-digits, or a value over 2147483647 is a usage error (status 2).
  - The line counter is bounded by `number`, so it cannot overflow.
  - It stops reading after the last line it needs and does **not** drain its input, so the upstream stage gets `EPIPE` (§4.3).
  - Lines are not limited in length.
  - The obsolescent `-number` form and z/OS's further options (U-Z4) are not provided (status 2).

## 5. Character model
- Data are bytes. The code page is CP037 for terminal input and output (OSE-210 decision F2 (b), decided 2026-12-14 after probe G-CP; note §11), and utilities do not translate.
- **Newline** is X'15'. The utilities use a named constant `UT_NL 0x15`, so the same source counts the same bytes when host-compiled (where `'\n'` is X'0A'). X'25' is an ordinary byte.
- **White space** for `wc -w` is the POSIX locale's `space` class in CP037: X'05' X'0B' X'0C' X'0D' X'15' X'40'. This is exactly libc370's `isspace` at the pin (U-E5).
  - It is held in a 256-bit table in the utility library, so host tests check the same bytes.
  - A host test reads the pinned `@@isbuf.c` and checks that the table matches.
- A **word** is a maximal non-empty run of bytes that are not white space. Bytes that are not characters in CP037, such as X'00', count as word bytes.
- **No locale:** `LANG`/`LC_*` are ignored, and utilities behave as in the POSIX locale over CP037. Listed in `docs/compatibility.md`.

## 6. Process and loading limits
- **One instance per module** (U-E14): `cat | cat`, `head | head` and `wc | wc` are refused at check 4 with OSE-209's message.
  - Kept. The loading change that would lift it (OSE-209 §6, H-L1) stays a card of its own.
  - Linking `cat` under a second name is rejected: users would see two names for one utility.
- **Module names:** `CAT`, `WC`, `HEAD`.
  - OSE-103 step 1 refuses a name already on the job pack queue. A phase 2 guest run of each name proves none is taken.
  - An OSE prefix (`OSECAT`) is the fallback.
- **Registry rows:** `{"/bin/cat", "CAT"}`, `{"/bin/wc", "WC"}`, `{"/bin/head", "HEAD"}`, in the production part of `src/omvs/omvsreg.c`.
  - The rows ship with the shell. The members ship with `OSEUTIL` (§7).
  - With the rows but without the members, the commands are refused before LOAD (`EXT_NOT_IN_LIBRARY`, U-E17). The shell does not depend on the package being present.
- **Storage:** each utility links libose and the libc370 runtime, like PIPEC1 (144 765-byte module file). Its own data is a 4096-byte buffer or three 64-bit counters. A five-stage job is the shape OSE-209 measured under the 512 KiB floor (U-E15). Phase 2 measures the five-stage case again with the new modules.
- **Authorization:** none for the utilities. They are unauthorized programs started by the shell like HELLO: no SVC 244, no APF, no files. The shell-side changes are classified in §3.6.

## 7. Package boundary, build and deployment (decision U5)

**Constraint:**
- ADR 0014 decision 2 asks for "an MVP package or a clearly separable member of a small utility package".
- Today an MVP package cannot deliver a utility the shell can run:
  - the shell runs members only from its own `<hlq>.OSE.LOAD` (U-E17);
  - the MVP install job deletes and recreates its target library (U-E18), so targeting `OSE.LOAD` would delete the shell;
  - targeting a library of its own makes the members invisible to the shell.
- Either change touches a reviewed boundary:
  - the shell's single trusted library (R103-1);
  - or the platform's install job writing into the trusted OSE library.

| Option | What | Cost and risk |
|---|---|---|
| **(a) separable small package `OSEUTIL` now, MVP install route on a later card (recommended)** | Phase 2 builds `OSEUTIL` as a unit (below), deployed as members of `<hlq>.OSE.LOAD` by the existing deploy path. A later card decides the MVP route: an install mode that merges named members into the OSE library (IEBCOPY `SELECT MEMBER=`, no delete), or a second, utilities-only library the shell trusts. That card is a gate before any utility is `supported`. | No change to the trusted-library rule or the install template on this card. Compatibility rows say `limited` until the gate. |
| (b) MVP merge-install now | Extend `pkg.py` (several modules, include paths, libose sources) and add a merge-install template writing to `<hlq>.OSE.LOAD` | Writes to the trusted library from a package install job: a security boundary (AGENTS escalation), its own review. Widens this card. |
| (c) second trusted library now | The shell gets a utilities library DCB | Changes `omvsexec.c`'s reviewed R103-1 path. Widens this card. |
| (d) omnibus only | Build into `OSELOAD` with no package unit | Rejected by review r1 (R211-5): no package boundary. |

**`OSEUTIL` as a separable unit (option (a), phase 2):**
- **Metadata:** `src/utils/oseutil.ini`, in the `package.ini` format of `examples/*/package.ini`: `[package]` name `OSEUTIL`, version `0.1.0`, summary, description. It is extended with:
  - `[members]`: `CAT = cat/cat.c`, `WC = wc/wc.c`, `HEAD = head/head.c`, plus the shared `lib/utlib.c` and libose sources;
  - `[notices]`: musl `getopt.c` with `upstream/musl/COPYRIGHT` (or sbase `arg.h` with `upstream/sbase/LICENSE`), as U4 decides. The source itself comes from the cache (§4.5.1).
- **Sources:** only under `src/utils/{cat,wc,head,lib}/`. `src/utils/hello` is untouched.
- **Build:** a function in `tests/guest/omvs/build.sh` reads `oseutil.ini` and builds the three members in the pinned image with the stamps the other modules use. It writes:
  - `OSEUTIL.xmit`, a load library of only those members, reproducible as the other XMITs;
  - `OSEUTIL.manifest.json`, with name, version, members, the sha256 of each member and of the XMIT, the source commit and the notices.
  - The members are also packed into `OSELOAD` for the existing deploy.
  - A host test builds nothing but checks the `.ini` (names 1–8 characters, files exist, every member has a registry row and every utility registry row has a member).
- **Removal:** delete the three members; the rows then refuse the commands (U-E17). No other component changes.
- **Reproducibility check (phase 2 acceptance):** two builds give identical sha256 for each member and for `OSEUTIL.xmit`.

**Docs:** `docs/compatibility.md` rows for `cat`, `wc` and `head` (`limited`: the package gate, no file operands), and the changed built-in `cat` row (§3.3, §3.4). Divergences:
- file operands (M-5);
- `cat FILE` in a pipeline;
- the built-in's display semantics;
- `cat -` now standard input;
- statuses 130/141 without signals;
- `wc` order (U3c); the z/OS extra options by name (U-Z4: `cat -B -s -v -e -t -W`, `wc -B -W`, `head -B -W -b -c -k -l -m -num`); POSIX's removed `head -number`;
- one instance per module;
- no locale, `-m` = bytes.

## 8. Test plan (phase 2)

### 8.1 Host
Run with `python -I -m unittest discover -s tests/host -p "test_*.py"`, with a new `tests/host/c-utils/` C harness compiled by the host compiler as `c-omvs` is.

**Byte behaviour (EBCDIC input built from bytes, not from host characters):**
- `wc`:
  - empty input;
  - one X'15';
  - text without a final X'15';
  - runs of each of the six space bytes;
  - X'25' and X'00' as word bytes;
  - a word split across two reads;
  - **overflow:** counter state at `INT64_MAX - 3` plus 3 bytes is accepted, plus 4 gives `count too large` and status 1 with nothing on fd 1, for each of the three counters;
  - the decimal formatter at 0, 9, 10, 2^31, 2^32 and `INT64_MAX`.
- `head`:
  - 1, 2 and N lines, and more lines than N;
  - stops after line N and does not read further (the stub counts reads);
  - final line without X'15'.
- `cat`:
  - identical bytes for all 256 values;
  - several `-` operands.

**I/O policy (stub `write` scripted per call):**
- `EINTR` before any byte gives 130 and no more calls;
- a short count on a tty fd gives 130;
- a short count on a pipe, then `EPIPE`, gives 141 with nothing on fd 2;
- a failed `close(1)` gives status 1 and a message.

**Options (status 2 unless noted):**
- accepted: `-lw`, `-n5`, `-n 5`, `--`, `-`;
- unknown option (message names the letter);
- missing argument (`head -n`: the `:` return; message `option requires an argument -- 'n'`, status 2);
- `cat -u FILE` routed to the built-in, as U2b decides (§3.4);
- `wc -c -m`;
- `head -n 0`, `-n -1`, `-n +1`, `-n 1x`, `-n 2147483648`;
- `/bin/cat x` gives status 1.

**Other:**
- U2 predicate `cmd_cat_external`: every row of the §3.2 table, plus `cat -u -`, `cat -uu`, `cat - -`, `cat -- -- -`.
- CP037 space table against the pinned libc370 `@@isbuf.c`.
- `oseutil.ini` consistency with the registry (§7).

### 8.2 Guest
Under a lease. New suite `tests/guest/utils/`, OMVST registry plus the production rows. Line mode and full screen each.
- **U-1, alone on the terminal:**
  - `cat`: two typed lines, then `¢d`; output equals input;
  - `wc`: typed lines then `¢d`; counts as computed host-side;
  - `head -n 2`: ends after two typed lines without `¢d`.
- **U-2, two stages:**
  - `pipew w n=65536 | wc -c` prints `65536`;
  - `pipew w n=65536 | wc -l` prints the X'15' count of the seeded pattern (computed host-side);
  - `pipew w n=65536 | cat | piper r` gives the same sha256 at both ends.
- **U-5, five stages:**
  - `pipew w n=65536 | cat | head -n 1000000 | pipec1 c | wc -c` prints `65536`, and pipec1's SHA equals pipew's;
  - storage back to its level.
- **U-P, `EPIPE`:**
  - `pipew w n=65536 | cat | head -n 1`: `head` prints one line; `cat` ends with 141 and no fd 2 line; the shell's report as U3b decides.
- **U-I, interrupt:**
  - PA1 (line mode) or `¢c` (full screen) while `cat` waits for a terminal line: status 130;
  - in full screen, the interrupt while `cat`'s fd 1 writes are blocked (OSE-210 S-9 method): exactly one affected call, status 130.
- **U-B, collision and errors:**
  - `cat x` keeps the built-in's output;
  - `cat -` reads the terminal;
  - `cat ./-` opens the file `-` (created with `_mkfile`);
  - `cat x | wc` refused with the U2 message, status 2;
  - `cat | cat` refused;
  - `head -n 0` usage, status 2;
  - `wc -q` usage, status 2.
- **U-M, missing members:** with the rows present and one member deleted from the test library, the command is refused before LOAD, and the shell continues.
- **After every case:** `_pstatus` shows children 0, live pipes 0, pipe bytes 0, and storage back to its level (both figures).
- **Regression:** OSE-101, 203, 204, 208, 209, 210 and M1 suites.
- **Recorded, not a gate:** bytes below X'40' sent to a line-mode terminal through TPUT EDIT (one line with X'05' and X'2F' in U-1). Full screen substitutes them (OSE-210 note §11).

### 8.3 Phase 2 preconditions
- The IBM z/OS pages are read and quoted (done 2026-12-14, U-Z1..U-Z6); a later revision of them is rechecked before the compatibility rows are written.
- U1–U5 decided by the human.

## 9. Reuse evaluation (ADR 0012, full)

### 9.1 R0, OSE's own code
| Code | Use |
|---|---|
| Built-in `cat`'s `cat_file` read loop (`src/omvs/omvscmd.c:254-297`) | The read loop shape. Not the output path: it writes through the shell's `cmd_out` and substitutes bytes. |
| `pipet.c` mode `c` (`tests/guest/ipc/pipet.c`, fd 0 → fd 1 copy with error reporting by op) | The fd copy and its error classification, re-expressed in `utlib.c`. Not linked from the test source. |
| `ttyt.c` (`tests/guest/tty/ttyt.c`) | The terminal-fd behaviour it tests is the contract of §4.3. No code is taken. |
| Built-ins' `options()` (`omvscmd.c:84-107`) | Too small: no option arguments. |

### 9.2 Utility candidates (cloned read-only 2026-12-14; only the compile probe of §9.5 was run)
| Candidate | Pin | Licence evidence | Size (lines) of cat / wc / head / tail / tr / sleep / true / false | Fit (ADR 0012 item 4) | Outcome |
|---|---|---|---|---|---|
| toybox `https://github.com/landley/toybox.git` | `6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb` (2026-10-05) | `LICENSE`: "Copyright (C) 2006, 2019 by Rob Landley … Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted." (0BSD) | 68 / 129 / 74 / 309 / 239 (`toys/pending`) / 33 / 24 / 23 | `toys.h` and `lib/portability.h` name 70 system headers (some conditional), and 40 are absent from cc370 + libose. Each command needs `generated/config.h` and `generated/flags.h` from toybox's own build, `main.c` (364) and `lib/*.c` (6 408). Output mixes `printf`, `xputc` and `xwrite`. `cat -v` is ASCII-specific. `wc` uses `wcwidth` and `iswspace`. | **rejected at desk review:** framework the size of the job, ASCII-bound. |
| sbase `https://git.suckless.org/sbase` | `c546c3a5724c81cee9a11d816a38ccdf17472129` (2026-05-25) | `LICENSE` (63 lines): MIT, "© 2011 Connor Lane Smith …", including "© 2012 Christoph Lohmann <20h@r-36.net>" (the author of `arg.h`) | 52 / 122 / 77 / 229 / 318 / 30 / 6 / 6; plus `libutil` (38 files, 2 473) and `libutf` (2 087) | Compiles with cc370 given a one-line `regex.h` (§9.5). **`cat` is fd-based** (`libutil/concat.c`: `read` and `writeall`), apart from `eprintf`/`weprintf` diagnostics through stdio. `head`, `wc`, `tail` and `tr` read through FILE streams (`getline`, `fgetrune`) and write with `printf`/`putchar`: stdio is TPUT and there is no FILE↔fd bridge (U-E2). `wc` and `tr` decode input as UTF-8: EBCDIC letters X'81'–X'A9' are continuation bytes and become `Runeerror`, and X'F0'–X'F7' are 4-byte lead bytes. `isspacerune` knows U+0009–000D and U+001C–0020 but not X'40' or X'15'. | **utilities rejected after compile probe:** `cat` would keep about 20 lines (`concat`) once its diagnostics move to fd 2, no more than R0 already has. The others need their I/O and character layer replaced, leaving less of sbase than R4 writes. **`arg.h` evaluated separately (§9.3).** |
| OpenBSD `https://github.com/openbsd/src` (sparse: `bin/cat`, `bin/sleep`, `usr.bin/{wc,head,tail,tr,true,false}`) | `d2e424d00fbb4f8ee22bca88b99d99999f4a9ed9` (2026-12-14) | BSD (Regents of the University of California) headers in each file | 236 / 300 / 160 / 1 240 (5 files) / 579 (2 files) / 125 / – / – | Compile probe (§9.5): every file fails (`err.h`, `optind`/`optarg`, `STDIN_FILENO`, `u_char`, `sys/time.h`, `SIGALRM`, `struct timespec`, `util.h`, `wctype.h`, `int64_t`, `FMT_SCALED_STRSIZE`). Also `pledge`, `setlocale`/`wctype`, `kqueue` and stdio throughout. | **rejected after compile probe:** a shim layer larger than the utilities. Used as a semantic reference only (e.g. `head`'s `strtonum(…, 1, …)` agrees with POSIX's positive number). |
| BusyBox `https://git.busybox.net/busybox` | `394f1002438211793dd23e2dba2ecb36c987eef6` (2026-12-14) | `LICENSE`: "BusyBox is distributed under version 2 of the General Public License"; files say "Licensed under GPLv2 or later". Copyleft. | 217 / 257 / 272 / 421 / 364 / 103 / 38 / 38 (`coreutils/`), plus `libbb` | Needs `libbb` and the applet framework. stdio-based. | **rejected at desk review:** copyleft for code OSE would rewrite anyway; no BusyBox code proposed, so no copyleft decision is requested. |
| Heirloom Toolchest `https://github.com/eunuchs/heirloom-project` (unofficial mirror) | `2be457cd6b889105d5a550c473238e6922e4bd51` (2013-12-27) | `LICENSE/` holds COPYING, COPYING.LGPL, LICENSE, LUCENT, OPENSOLARIS.LICENSE. `cat.c`, `wc.c`, `head.c`, `sleep.c`: "Copyright (c) 2003 Gunnar Ritter". `tail.c`, `tr.c`: "Copyright(C) Caldera International Inc. 2001-2002" (BSD-style). | 280 / 381 / 161 / 525 / 491 / 73 / – / – | `tr.c` includes `locale.h`, `wchar.h`, `wctype.h` and `libcommon` (`iblok.h`). Mixed licences per file. Last activity 2013. Read with `git show` (the tree cannot be checked out on Windows). | **rejected at desk review.** |

**Reconsider when:**
- toybox: OSE gains a stdio-to-fd bridge and wants a multicall framework.
- sbase utilities: path utilities after M-5, if libose gains a FILE↔fd bridge. Byte-only commands such as `cmp` are the first to recheck.
- OpenBSD: libose gains `err(3)` and `getopt` equivalents **and** a FILE↔fd bridge. Recheck single utilities then, starting with `head`.
- BusyBox: the human wants copyleft code **and** a framework port.
- Heirloom: an upstream with resolved per-file licences appears.

### 9.3 Option parser candidates (R211-4)
| Candidate | Pin | Licence evidence | Size | Fit | Outcome |
|---|---|---|---|---|---|
| libc370 | `fcde4e8` | – | – | No `getopt` (U-E4). | none exists |
| sbase `arg.h` (alternative) | `c546c3a5724c81cee9a11d816a38ccdf17472129` | file: "Copy me if you can. by 20h"; repository `LICENSE` (MIT) lists "© 2012 Christoph Lohmann <20h@r-36.net>" | 64 lines, macros only | **Compiles with cc370:** all six sbase utilities that use `ARGBEGIN`/`EARGF` compiled RC 0 (§9.5). XBD 12.2 behaviour (§4.5). No stdio, no globals except `argv0` (5 characters, unique within 8). Hazard: `EARGF(x)` calls `abort()` if `x` returns; OSE's `usage()` exits, and a host test covers it. Macro-style control flow is unusual, but it is the whole design. | **alternative (R2)**, if U4 prefers it to musl `getopt` |
| OpenBSD `lib/libc/stdlib/getopt_long.c` (OpenBSD has no separate `getopt.c`; `getopt()` is in this file) | `d2e424d00fbb4f8ee22bca88b99d99999f4a9ed9` (`$OpenBSD: getopt_long.c,v 1.32 2020/05/27`) | ISC (Todd C. Miller 2002) plus BSD-2-Clause (NetBSD Foundation 2000), file header at the pin | 513 lines | Needs `err.h`/`warnx` (stdio, so diagnostics would go to TPUT, not fd 2) and `getopt.h`. Reads `POSIXLY_CORRECT` with `getenv`. Permutes arguments GNU-style unless `+` leads the option string or that variable is set. Long options and `optreset` are unused here. | **rejected:** an R3 patch (replace `warnx`, force POSIX mode) on 513 lines for a 50-line need |
| toybox `lib/args.c` | `6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb` | 0BSD (`LICENSE`); file: "Copyright 2006 Rob Landley" | 536 lines | Includes `toys.h` (the framework of §9.2); option strings generated at build time. | **rejected:** framework-bound |
| BusyBox `libbb/getopt32.c` | `394f1002438211793dd23e2dba2ecb36c987eef6` | file: "Licensed under GPLv2 or later"; copyleft | 629 lines | Needs `libbb`; copyleft. | **rejected at desk review** |
| musl `src/misc/getopt.c` | release 1.2.5, `https://musl.libc.org/releases/musl-1.2.5.tar.gz`, sha256 `a9a118bbe84d8764da0ea0d28b3ab3fae8477fc7e4085d90102b8596fc7c75e4`. Tag `v1.2.5` = commit `0784374d561435f7c787a555aeab8ede699ed298` (rework r3; its `getopt.c`, `COPYRIGHT` and `VERSION` blobs are byte-identical to the tarball's). Review r3 matched the tarball hash against Debian and Buildroot. The `.asc` signature is not verified by OSE (§4.5.1). | `COPYRIGHT`: "musl as a whole is licensed under the following standard MIT license", "Copyright © 2005-2020 Rich Felker, et al." | 106 lines | Plain C, standard POSIX `getopt()`. Includes `locale_impl.h` and `stdio_impl.h` (musl-internal) for `__lctrans_cur`, `FLOCK`/`FUNLOCK` and `weak_alias`, which are satisfied by OSE stubs without editing the file (§9.5: RC 0). Uses `mbtowc` (`MB_LEN_MAX` 1). Its messages go through stdio, so they are suppressed with `:` and `opterr = 0` (§4.5). | **proposed (R2, recommended)**, consumed from the pinned cache, not vendored (§4.5.1); the human decides on the new pin (U4) |
| `ut_getopt` | – | OSE's own code | ~50 lines | Same behaviour as §4.5. | **fallback (R4)** if U4 declines both vendored parsers |

### 9.4 Outcome per utility
| Utility | Outcome | Reason |
|---|---|---|
| `cat` | R4 on R0 loops; parser R2 musl `getopt` (U4) | sbase `cat`'s fd loop equals R0. Every other candidate is stdio-based. |
| `wc` | R4; parser R2 | Candidates count white space and characters by Unicode, `wctype` or a locale. CP037 needs OSE's table (§5), and 64-bit overflow handling is OSE's (§4.6). |
| `head` | R4; parser R2 | Candidates use FILE streams. |
| `tail`, `tr`, `true`, `false`, `sleep` | deferred to their cards | The findings above carry over. |

### 9.5 Probes (compile only; no link, no run)
- **Image:** `ose-toolchain:ose004-6ed1c08956ec` (cc370 1.6.3 `802dde1`). Inputs were copied read-only into a scratch directory outside the repository.
- **sbase:** `cc370 -O1 -I src/libose/include -I <dir> -c -o x.o <file>`.
  - `true.c` and `false.c` RC 0.
  - `cat.c`, `head.c`, `sleep.c`, `tail.c`, `tr.c` and `wc.c` RC 1, each only from `util.h:4` `regex.h: No such file or directory`.
  - With a stub `regex.h` (`typedef int regex_t;`), all six RC 0. Review r1 replayed this probe and confirmed it.
- **OpenBSD:** every file RC 1.
  - `cat.c` 6 errors, `head.c` 4, `sleep.c` 5, `tr/str.c` 5, `tr/tr.c` 3, `wc.c` 19.
  - Missing names as in §9.2.
- **musl `getopt.c` (rework r2):** `cc370 -O1 -Wall -I stub -c -o g.o getopt.c` with the unchanged file and the two stub headers of §4.5. RC 0, no diagnostics.
- **64-bit counters (OSE probe source, not a candidate):** `cc370 -O1 -Wall -S` and `-c` of a 15-line file with an `int64_t` add-with-overflow-check and a `%`/`/` 10 formatter. RC 0, no warnings; the assembler calls `@@MODDI3` and `@@DIVDI3` (U-E16).

## 10. Phase 2 files (after review and the human's approval)
- **New:**
  - `src/utils/lib/utlib.c`, `src/utils/lib/utlib.h`;
  - `src/utils/lib/musl/{locale_impl,stdio_impl}.h` (OSE stubs, if U4 chooses musl). `getopt.c` (or `arg.h`) is **not** added under `src/`; it comes from the cache (§4.5.1);
  - `upstream/musl/MANIFEST.md`, `upstream/musl/COPYRIGHT` (or `upstream/sbase/MANIFEST.md`, `upstream/sbase/LICENSE`);
  - `THIRD-PARTY.md` (release-level notice);
  - `scripts/upstream/fetch.py`, `tests/host/test_upstream_fetch.py`;
  - `src/utils/cat/cat.c`, `src/utils/wc/wc.c`, `src/utils/head/head.c`;
  - `src/utils/oseutil.ini`;
  - `tests/host/c-utils/`, `tests/host/test_utils.py`;
  - `tests/guest/utils/`, `tests/host/test_utils_guest.py`.
- **Changed:**
  - `src/omvs/omvsreg.c`: three production rows;
  - `src/omvs/omvs.c`: U2 dispatch, and U3b if approved;
  - `src/omvs/omvscmd.c`: `cmd_cat_external`, and built-in `-u` if approved;
  - `tests/guest/omvs/build.sh`: `OSEUTIL` members, XMIT and manifest, and `OSELOAD`;
  - `docs/compatibility.md`: rows of §7;
  - `docs/status.md`, this card, `tasks/usage.jsonl`.
- **Not changed:** libc370; libose; `src/utils/hello`; `scripts/pkg/` (the MVP route is the later gate); ADR 0013's one-instance rule; OSE-204's protocol.

## Decisions for the human
- **U1:** the first set on this card: `cat`, `wc`, `head` (recommended). `tail` and `tr` get their own cards. `true`, `false` and `sleep` wait for shell control operators.
- **U2:** the built-in collision rule: (b) dispatch by operands (recommended; §3.2), including the change of `cat -` from "the file named `-`" to standard input (§3.3). Or (a), (c), (d) or (e).
  - **U2b:** the built-in `cat` accepts and ignores `-u` (recommended), or keeps refusing it (§3.4). Independent of the U2 option. **U2b yes is an authorized-code change:** the built-in parses options inside the SVC 244 window. It needs your separate authorized-code approval, and an independent privileged-code review in phase 2 (§3.6). U2b no leaves the window's code unchanged.
- **U3:** `EPIPE` gives status 141 with no message, and an interrupt gives 130 with no message (recommended).
  - **U3b:** the shell omits `exit status 141` for a non-last stage (recommended).
  - **U3c:** `wc` writes counts in POSIX order regardless of option order (recommended), diverging from z/OS (U-Z3).
- **U4:** reuse:
  - R4 for the utilities, with no copyleft and no R3;
  - for the option parser, one of:
    - musl 1.2.5 `getopt.c` unchanged, with two OSE stub headers (R2, recommended). It is a new pin in `ose.lock.json`, consumed under ADR 0004 from the hash-checked cache, not vendored. It brings a manifest, a notice, `THIRD-PARTY.md`, `scripts/upstream/fetch.py` and a lock-schema `files` key (§4.5.1). The signature is still to be verified, or the hash and commit agreement accepted in its place.
    - sbase `arg.h` (R2), by the same route.
    - The R4 `ut_getopt`.
  - **U4b:** for a chosen R2 parser, the pinned-cache route of §4.5.1 (recommended, no ADR change), or a copy in `src/` under a new ADR exception to ADR 0004 decision 4 that you approve (not recommended).
- **U5:** the package boundary: (a) `OSEUTIL` as a separable small package deployed in the OSE library, with the MVP install route as a later gating card (recommended). Or (b) or (c) on this card.

## Not settled here
- `tr` ranges over CP037, class mapping and the short-`string2` rule: the `tr` card.
- `tail`'s buffer bound: the `tail` card.
- What TSO shows for control bytes sent through TPUT EDIT in line mode (§8.2, recorded not gated).
- The MVP install route for `OSEUTIL` (merge-install or second trusted library): its own card before `supported`.

## Rework r1 (review `review/OSE-211-r1`, `5e16360`)
| Finding | Change |
|---|---|
| R211-1 `cat` compatibility overclaimed; rule incomplete | §3.2 defines the predicate exactly, with a table of every form (including `cat -- --`, `cat ./-`, `cat -x`). §3.3 lists the changed meanings, with `cat -` reading a file named `-` today. §3.4 states the built-in's non-byte-preserving display semantics. The Summary no longer claims "no command changes meaning". Host and guest tests cover the table. |
| R211-2 `wc` counters wrap | `int64_t` counters with a pre-add overflow check, an error (`count too large`, status 1) instead of wrapping, and no counts written (§4.6). The helpers exist and a probe compiles (U-E16, §9.5). Boundary host tests start near `INT64_MAX` (§8.1). |
| R211-3 z/OS comparison deferred | The z/OS facts reported by the review are recorded as U-Z1..U-Z5 and the contract follows them: usage status 2 (§4.2); `head -n 0` an error; extra options rejected with status 2 and listed. The order conflict is decision U3c. After the human approved the fetch, the IBM `cat` (3.1), `wc`, `head`, `tail` and `sleep` (2.5) pages were read and quoted (U-Z1..U-Z6); they confirm the review's report, and the extra z/OS options are named. |
| R211-4 parser not evaluated; overstatements | §9.3 evaluates six parser candidates. The real OpenBSD file is `getopt_long.c`, read at the pin; musl could not be obtained. The Summary and §9.2 now say sbase `cat` is fd-based. The OpenBSD register row has a concrete reconsider-when. |
| R211-5 package boundary absent | §7: the MVP install deletes its target library and the shell trusts only `OSE.LOAD` (U-E17, U-E18). `OSEUTIL` is defined as a separable unit with metadata, a member XMIT, a manifest, removal and reproducibility checks. The MVP route is a later gate before `supported`. Decision U5 is restated. |

## Rework r2 (review `review/OSE-211-r2`, `a6dcef4`)
| Finding | Change |
|---|---|
| R211-6 two contracts for built-in `cat -u FILE` | Split into its own decision U2b, independent of the U2 option (§3.4, Decisions). The §3.2 table, the compatibility entry and the tests (§8.1) state both outcomes. |
| R211-7 musl not read; register rows without triggers | musl 1.2.5 obtained as a release tarball (sha256 recorded; signature not verified, download timed out). `getopt.c` read and compile-probed unchanged with two stub headers (RC 0). It is now the recommended parser, with `arg.h` the alternative (§4.5, §9.3, §9.5). The R0 and sbase-`cat` register rows now have real reconsideration triggers. |

## Rework r3 (review `review/OSE-211-r3`, `ef3bdd7`)
| Finding | Change |
|---|---|
| R211-8 parser copied without an ADR 0004 plan | The parser is no longer vendored. §4.5.1 defines the conforming route:

- the `ose.lock.json` entry (commit `0784374d…`, now obtained with `git ls-remote`; release asset sha256; per-file blob sha256, with the git blobs checked identical to the tarball);
- `upstream/musl/MANIFEST.md` and `COPYRIGHT`;
- a root `THIRD-PARTY.md`;
- `scripts/upstream/fetch.py`, with asset and file hash enforcement and a safe extractor;
- a build that takes the file only from the cache and re-checks its hash;
- `check_repo.py` extensions and host tests.

`arg.h` follows the same route. A vendored copy is now the separate, not-recommended decision U4b (needs a new ADR). §4.5, §7, §9.3, §10 and the Decisions section were updated. |
| R211-9 U2b changes authorized code | §3.6 classifies every shell change. The built-in's option parsing runs inside the SVC 244 window (`omvs.c:489-501`), so U2b yes needs the human's authorized-code approval and an independent privileged-code review. The `cmd_cat_external` and pipeline routing guard entry to the window and get the same review. U2b no leaves the window's code unchanged. The card's Risk and phase-2 scope are corrected. |
