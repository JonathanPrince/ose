# Reuse candidate register

ADR 0012 control 7(e). This register lists every reuse candidate that has been evaluated, so work is not repeated and no decision goes silently stale. Each row records:
- the capability needed;
- the candidate and its version;
- the evaluation date;
- the licence evidence;
- the outcome;
- the evidence path;
- what would make OSE reconsider it.

**Rules**
- **Append only.** Add a row when a card's `## Reuse check` evaluates a serious candidate. When a decision is revisited, add a new dated row and leave the old one.
- **Licence evidence** comes from the LICENSE file at the pinned commit (ADR 0004, ADR 0012 item 6). "Not verified" means desk review only, from what the project publishes; such a row cannot support selecting the candidate.
- **Outcome** is one of `selected`, `rejected`, `deferred` or `proposed`. `proposed` means it awaits the human, for example a new pin.

The register was seeded on 2026-12-04 (OSE-019) only from evaluations already in the repository: the OSE-018 retrospective sample and the OSE-105 retrospective (ADR 0012 item 8). OSE-019 made no new evaluations.

## sha256 for guest test oracles

Three copies exist in test code: `src/utils/ufstest/ufstest.c`, `tests/guest/posix/posixt.c`, `tests/guest/omvs/omvsth.c`.

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| One shared OSE test source for the three copies | R0 | 2026-12-02 (OSE-018), 2026-12-03 (OSE-105) | OSE's own code | deferred. It is the fallback if crypto370 is not pinned. | `tasks/OSE-018-reuse-strategy.md` (retrospective sample); `tasks/OSE-105-m1-guest-acceptance.md` (Reuse retrospective) | The human declines the crypto370 pin, or a fourth copy is proposed |
| RAKF `SRCLIB/RAKFHASH.hlasm`, RAKF v2.1.0 at `941b07dc` | R0 (pinned platform) | 2026-12-04 (OSE-105 rework r1) | `dependencies.lock.json` `rakf`: licence and redistribution `UNRESOLVED`, with a no-distribution clause | rejected. `RHMAXIN EQU 119`: a call over 119 bytes returns R15 = 8, and the tests hash 70 000–262 144 bytes. It also may not be redistributed. | `tasks/OSE-105-m1-guest-acceptance.md` (Reuse retrospective; review R105-2) | RAKF's licence is resolved **and** a call can take arbitrary length |
| `mvslovers/crypto370` v1.0.1, `f05595d7baa0cb2f44cbda535fee4a6639c032a5` | R1 | 2026-12-03 (OSE-105) | MIT per its `LICENSE`, as read for OSE-105; its sha256 sources say they are based on Brad Conte's public-domain crypto-algorithms. Not yet recorded in a lock. | proposed. A new pin is a dependency change, so the human decides. | `tasks/OSE-105-m1-guest-acceptance.md` (Reuse retrospective); declared by pinned httpd 4.5.1 `mbt.toml` | The human decides on the pin, or crypto370 changes its licence or API |
| Brad Conte crypto-algorithms (sha256) | R2 | 2026-12-02 (OSE-018) | Not verified (desk review) | deferred. crypto370 (R1) packages the same code for MVS. | `tasks/OSE-018-reuse-strategy.md` (retrospective sample) | crypto370 is rejected |
| A digest in libc370 `fcde4e8`, ufsd `1a63bf5` or MVP | R0/R1 | 2026-12-03 (OSE-105) | — | none exists in these (searched) | `tasks/OSE-105-m1-guest-acceptance.md` | A platform pin moves to a version with a digest |

## File utilities `ls`, `cat`, `cp`, `mkdir`, `rm` (OSE-104 built-ins, `src/omvs/omvscmd.c`)

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| sbase (suckless) | R2/R3 | 2026-12-02 (OSE-018), confirmed 2026-12-03 (OSE-105) | Not verified (project publishes MIT) | deferred. An unauthorized external command cannot reach the OSE/UFSD path before M-5. As a built-in it would run in the SVC 244 window (ADR 0012 item 5). libose lacks `stat` fields, `lstat`, `chmod` and `utimes`. | `tasks/OSE-018-reuse-strategy.md`; `tasks/OSE-105-m1-guest-acceptance.md` | M-5 (an unauthorized client path to UFSD) lands, or libose gains those calls |
| toybox | R2/R3 | same | Not verified (project publishes 0BSD) | deferred, same reasons | same | same |
| BSD userland | R2/R3 | same | Not verified (project publishes BSD) | deferred, same reasons | same | same |
| BusyBox | R2/R3 | 2026-12-02 (OSE-018) | Not verified (project publishes GPL-2.0); copyleft, so the human decides (ADR 0012 item 6) | deferred, same reasons, plus copyleft | `tasks/OSE-018-reuse-strategy.md` | M-5 lands **and** the human decides on copyleft |
| Heirloom | R2/R3 | 2026-12-02 (OSE-018) | Not verified (mixed licences) | deferred, same reasons, plus mixed licences | `tasks/OSE-018-reuse-strategy.md` | M-5 lands **and** the licences are resolved per file |

## Shell word splitting (`src/omvs/omvsargs.c`, 46 lines) and the shell itself

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| dash lexer | R2/R3 | 2026-12-02 (OSE-018), confirmed 2026-12-03 (OSE-105) | Not verified (BSD-style) | rejected for word splitting. The lexer is bound into its parser and expands variables, globs and here-docs. R4 (46 lines) was kept. | `tasks/OSE-018-reuse-strategy.md`; `tasks/OSE-105-m1-guest-acceptance.md` | Planning a full shell grammar (pipes, redirection, `$`): that needs a full evaluation first (M2) |
| mksh lexer | R2/R3 | same | Not verified (MirOS) | rejected for word splitting, same reason | same | same |
| A full POSIX shell (bash, dash, mksh, a Thompson/V6 shell) | R2/R3 | 2026-12-02 (OSE-018) | Not verified (bash is GPL-3.0, copyleft, so the human decides) | rejected for now. These shells need fork and job control, which ADR 0009 and spec §63 rule out before the process model allows them. | `tasks/OSE-018-reuse-strategy.md`; ADR 0009 | The process-manager milestone, or a process-model change |

## Process creation in the lab shell (OSE-203 phase 1)

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| libc370 `cthread_create_ex` / `CTHREAD` driver / `cthread_detach` / `cthread_delete`, `fcde4e88` | R0 | 2026-12-07 (OSE-203) | BSD-style, `LICENSE` at the pin | selected, on condition (corrected in OSE-203 rework r1, R203-1): ATTACHes `CTHREAD` by name, which resolves to the shell's own driver only if no other `CTHREAD` was in the job pack area first; `@@CRT0` ignores the IDENTIFY return code, so OSE adds a pre-ATTACH binding check (the only gate, RC 4 required, OSE-203 rework r2); measured in EXP-001 | `docs/research/2026-12-07-process-prototype-design.md` §1, §6 | `SZERO=NO` is adopted (H-R1), which needs OSE's own ATTACH of `CTHREAD`; or libc370 changes the driver |
| MVP packages in the lock (NJE38, ISPF, ISPTHEME, OPNTERSE, REVIEW, DFSPC, DALCDS, DUCBD, CCOMPR, FINDSRCH, ISPOPT5, ULXL01, WRLDWTCH, MACLIB), `4c004a59` | R0 | 2026-12-07 (OSE-203) | — | rejected: none provides process management (by name and description) | same, §6 | a package adds task management |
| Public process libraries for MVS 3.8j | R1-R3 | 2026-12-07 (OSE-203) | — | deferred: none among the pins, none searched outside them | same, §6 | phase 2 hits a gap a library would fill |

## Bounded pipe ring (OSE-204 phase 1)

Licence evidence below was read from each file's header or the project's `LICENSE` at its default branch on 2026-12-11, not at a pinned commit. Each candidate was rejected at desk review (ADR 0012 item 3), so none is pinned and none can be selected on this evidence.

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| libc370 `__cas`, `fcde4e88` (`src/s370/@@cas.c`), with the `WAIT`/`POST` macros (maclib370 `e85286a7`) | R0 | 2026-12-11 (OSE-204) | BSD-style, `LICENSE` at the pin | selected: the serialization and blocking of the OSE ring | `docs/research/2026-12-10-bounded-pipe-design.md` §2, §7 | libc370 changes `__cas` |
| libc370 `lock()`, `fcde4e88` | R0 | 2026-12-11 (OSE-204) | same | rejected for the pipe protocol: an ENQ (EXP-004), which one reader and one writer do not need. Used indirectly by libc370 `atexit`, one ENQ/DEQ pair per registration attempt (normally one per child) (`src/stdlib/atexit.c:14, 21`; OSE-204 rework r2, R204-6) | same, §7 | a pipe gets several readers or writers |
| mvslovers organisation `https://github.com/orgs/mvslovers/repositories` and `https://github.com/orgs/mvslovers/repositories?page=2`, 58 repositories (`rohr370` concept stage; `mqtt370` network) | R1 | 2026-12-11 (OSE-204) | — | none provides an inter-task pipe or ring (searched by name and description); `rohr370` deferred | same, §7 | `rohr370` publishes code for an inter-task byte pipe |
| PortAudio `https://raw.githubusercontent.com/PortAudio/portaudio/master/src/common/pa_ringbuffer.c` and `https://raw.githubusercontent.com/PortAudio/portaudio/master/src/common/pa_memorybarrier.h`; not pinned: rejected at desk review | R2/R3 | 2026-12-11 (OSE-204) | MIT-style header ("Permission is hereby granted, free of charge"); not pinned | rejected: `#error` for barriers on an unknown compiler (or unsafe empty barriers with `ALLOW_SMP_DANGERS`); exported names not unique in 8 characters; no blocking, close, EOF or EPIPE | same, §7 | an S/370 barrier branch exists upstream and OSE needs a lock-free ring beyond the pipe |
| Concurrency Kit `https://raw.githubusercontent.com/concurrencykit/ck/master/include/ck_ring.h`, `https://raw.githubusercontent.com/concurrencykit/ck/master/include/ck_pr.h`, `https://raw.githubusercontent.com/concurrencykit/ck/master/LICENSE`, `https://raw.githubusercontent.com/concurrencykit/ck/master/src/ck_hp.c`; not pinned: rejected at desk review | R2/R3 | 2026-12-11 (OSE-204) | BSD-2-Clause-style `LICENSE`; `src/ck_hp.c` adds an Apache-2.0 notice; not pinned | rejected: no S/370 `ck_pr` port (`#error Your platform is unsupported`); a port would exceed the OSE ring | same, §7 | an S/370 `ck_pr` port exists |
| JACK2 `https://raw.githubusercontent.com/jackaudio/jack2/develop/common/ringbuffer.c`; not pinned: rejected at desk review | R2/R3 | 2026-12-11 (OSE-204) | LGPL-2.1-or-later (header); copyleft, so the human decides; not pinned | rejected: copyleft for a few dozen lines; fences silently empty on other compilers | same, §7 | — |
| Linux `https://raw.githubusercontent.com/torvalds/linux/master/include/linux/kfifo.h`; not pinned: rejected at desk review | R2/R3 | 2026-12-11 (OSE-204) | `SPDX-License-Identifier: GPL-2.0-or-later`; not pinned | rejected: copyleft and bound to kernel headers | same, §7 | — |
| FreeRTOS-Kernel `https://raw.githubusercontent.com/FreeRTOS/FreeRTOS-Kernel/main/stream_buffer.c`; not pinned: rejected at desk review | R2/R3 | 2026-12-11 (OSE-204) | `SPDX-License-Identifier: MIT`; not pinned | rejected: needs the FreeRTOS kernel (`task.h`, task notifications), which is exactly the blocking part OSE builds on WAIT/POST | same, §7 | — |
| New OSE SPSC ring (`src/ipc/`) | R4 | 2026-12-11 (OSE-204) | OSE's own code | proposed with the design; built in phase 2 after review and the human's approval | same, §1, §2 | a candidate above gains an S/370 port and a compatible licence |

## Shell pipeline syntax (OSE-209 phase 1)

Read from shallow clones of each primary repository on 2026-12-13 (text only, nothing built or run); licence text at the commit named. Full evaluation: `docs/research/2026-12-13-foreground-pipelines-design.md` §11.

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| OSE-104 `sh_split` plus a new `sh_stages` scan (unquoted `\|` and `&`) | R0 + R4 | 2026-12-13 (OSE-209) | OSE's own code | selected: the capability is a split under OSE-104's existing quote rule | design note §2, §11 | M4 plans the full grammar |
| mrsh `4c81598721bc5eeb28f9faa818b3102d0471b7f6` (https://github.com/emersion/mrsh) | R3 | 2026-12-13 (OSE-209) | MIT (`LICENSE` at the pin) | rejected for this card: the parser is separable (`parser/`, no fork), but 103 external `mrsh_` names collide at 8 characters (groups up to 20), C99, a full grammar OSE cannot execute, backslash and `$` semantics unlike OSE-104's; "work in progress" | design note §11 | M4 plans the full shell grammar: first candidate (ADR 0014 decision 7) |
| dash `0a896bfccbefdd5e79ae8ef6061f7e17e20c03f4` | R3 | 2026-12-13 (OSE-209) | BSD-style `COPYING`; GPL-2-or-later notice for `mksignames.c` (its output is linked) | rejected: `parser.c` includes 20 shell headers (exec, jobs, var, expand, …); generated node sources | design note §11 | a process model with fork |
| BusyBox `ash` `cbd1f58e998261938eea291f8eb8bcc1353c0821` | R3 | 2026-12-13 (OSE-209) | GPL-2.0 (`LICENSE`); `ash.c`: "GPLv2 or later": copyleft, the human decides | rejected: one 15 370-line file, parser and executor together, `depends on !NOMMU` | design note §11 | a process model with fork **and** the human decides on copyleft |
| OpenBSD `ksh` (pdksh), `openbsd/src` `8ce620f9e359f8702902e57890743ae87de338a4` | R3 | 2026-12-13 (OSE-209) | `bin/ksh/LEGAL`: "the vast majority … is in the public domain", exceptions "[REMOVED]" | rejected: `syn.c` depends on `sh.h` globals; ksh grammar; fork-based executor | design note §11 | a process model with fork |

## Shell output redirection (OSE-212 phase 1)

No new clone: the OSE-209 rows above stand (pins and licence evidence there). Evaluation: `docs/research/2026-12-15-builtin-output-redirection-design.md` §9.

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| `sh_stages` quote scan, `cp_one` copy loop, `same_path`, `run_builtin` window order (`src/omvs/`) plus a new redirection scan, `cmd_put`/`cmd_err` and the `>>` backup rewrite | R0 + R4 | 2026-12-15 (OSE-212) | OSE's own code | proposed: one output redirection per built-in under the existing quote rule; small enough for the SVC 244 window audit | design note §3, §5, §9 | M4 plans the full grammar, or M-5 brings redirection for programs |
| mrsh `4c81598721bc5eeb28f9faa818b3102d0471b7f6` (redirection parts of `parser/`) | R3 | 2026-12-15 (OSE-212, desk only) | MIT (OSE-209 row) | rejected for this card: OSE-209's reasons, and it would run in the SVC 244 window (ADR 0012 item 5) | design note §9 | as the OSE-209 row |

## Stream-only utilities `cat`, `wc`, `head` (OSE-211 phase 1; `tail`, `tr`, `true`, `false`, `sleep` desk-reviewed for their later cards)

The deferred rows of "File utilities" above stay as they are: they concern path access, which is still missing. These rows are the stream-only evaluation. Pins and licence quotes are in the design note §9.

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| Built-in `cat` read loop (`src/omvs/omvscmd.c` `cat_file`), `tests/guest/ipc/pipet.c` mode `c`, `tests/guest/tty/ttyt.c` | R0 | 2026-12-14 (OSE-211) | OSE's own code | selected as the loop shape for R4 `src/utils/lib/utlib.c`; re-expressed, not linked from the test sources | `docs/research/2026-12-14-stream-only-utilities-design.md` §9.1 | a later card needs a loop the R0 shape cannot express (non-blocking or multiplexed fd I/O), or a candidate offers a tested fd-based copy loop with CP037-neutral diagnostics |
| toybox `6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb` (https://github.com/landley/toybox.git) | R2/R3 | 2026-12-14 (OSE-211) | 0BSD (`LICENSE` at the pin) | rejected at desk review: needs its generated build framework (`generated/config.h`, `flags.h`, `lib/` 6 408 lines); 40 of 70 headers named in `toys.h`/`portability.h` absent from cc370 + libose; stdio output (TPUT under libc370); `cat -v` ASCII-specific | design note §9.2 | OSE gains a stdio-to-fd bridge and wants a multicall framework |
| sbase `c546c3a5724c81cee9a11d816a38ccdf17472129` (https://git.suckless.org/sbase) | R2/R3 | 2026-12-14 (OSE-211) | MIT (`LICENSE` at the pin) | rejected after compile probe: compiles with cc370 given a one-line `regex.h` stub, but `head`/`wc`/`tail`/`tr` use FILE streams (no FILE↔fd bridge in libose) and `libutf` decodes CP037 as UTF-8 (letters become `Runeerror`; X'40' and X'15' are not white space to `isspacerune`) | design note §9.2, §9.3 | path utilities after M-5 with a FILE↔fd bridge (byte-only commands such as `cmp`) |
| OpenBSD `src` `d2e424d00fbb4f8ee22bca88b99d99999f4a9ed9` (`bin/cat`, `bin/sleep`, `usr.bin/{wc,head,tail,tr,true,false}`) | R2/R3 | 2026-12-14 (OSE-211) | BSD (Regents of the University of California, file headers at the pin) | rejected after compile probe: every file fails (`err.h`, `getopt`, `STDIN_FILENO`, `u_char`, `wctype.h`, `sys/time.h`, …); also `pledge`, `setlocale`/`wctype`, `kqueue`, stdio | design note §9.2, §9.3 | semantic reference only |
| BusyBox `394f1002438211793dd23e2dba2ecb36c987eef6` (https://git.busybox.net/busybox) `coreutils/` | R2/R3 | 2026-12-14 (OSE-211) | GPL-2.0 (`LICENSE`; files "GPLv2 or later"): copyleft, the human decides | rejected at desk review: `libbb` and the applet framework; stdio; copyleft for code OSE rewrites anyway. No human decision requested (no BusyBox code proposed) | design note §9.2 | the human wants copyleft code **and** a framework port |
| Heirloom Toolchest, mirror `eunuchs/heirloom-project` `2be457cd6b889105d5a550c473238e6922e4bd51` (2013) | R2/R3 | 2026-12-14 (OSE-211) | mixed per file: Gunnar Ritter 2003 (`cat`, `wc`, `head`, `sleep`), Caldera 2001-2002 BSD-style (`tail`, `tr`); `LICENSE/` holds GPL, LGPL, Lucent, OpenSolaris texts | rejected at desk review: mixed licences, `libcommon` and wide-character dependencies, unmaintained | design note §9.2 | an upstream with resolved per-file licences |
| musl / OpenBSD libc `getopt.c` (for `ut_getopt`) | R1/R2 | 2026-12-14 (OSE-211) | not read | deferred: under 50 lines of R4; reviewers decide whether ADR 0012 item 1 applies | design note §4.5, §9.2 | the parser grows (long options, `getopt_long`) |
| New OSE utilities `src/utils/{cat,wc,head}` and `src/utils/lib/utlib.c` | R4 | 2026-12-14 (OSE-211) | OSE's own code | proposed with the design; built in phase 2 after review and the human's approval | design note §4, §9.4 | a candidate gains fd-based I/O and a byte (non-UTF-8) character layer |
| sbase `c546c3a5724c81cee9a11d816a38ccdf17472129` `cat` (correction to the sbase row above) | R2/R3 | 2026-12-14 (OSE-211 rework r1, R211-4) | MIT (`LICENSE` at the pin) | rejected: unlike the other sbase utilities, `cat` is fd-based (`libutil/concat.c`: `read`/`writeall`; only its diagnostics use stdio). Its loop equals OSE's R0 loop, so reuse adds nothing | design note §9.2 | sbase `cat` gains behaviour beyond the R0 loop that OSE needs (`-u` is a no-op in both); or path `cat` after M-5, with the sbase row above |
| OpenBSD `src` `d2e424d00fbb4f8ee22bca88b99d99999f4a9ed9` utilities (replaces the "semantic reference only" trigger above) | R2/R3 | 2026-12-14 (OSE-211 rework r1, R211-4) | BSD (file headers at the pin) | rejected, as above | design note §9.2 | libose gains `err(3)` and `getopt` equivalents **and** a FILE↔fd bridge: recheck single utilities, starting with `head` |
| sbase `arg.h` (`ARGBEGIN`/`EARGF` option macros), `c546c3a5724c81cee9a11d816a38ccdf17472129` | R2 | 2026-12-14 (OSE-211 rework r1) | file "Copy me if you can. by 20h"; repository `LICENSE` MIT lists "© 2012 Christoph Lohmann <20h@r-36.net>" | proposed as the alternative (musl `getopt`, row below, is recommended since rework r2): 64 lines, compiles with cc370 (six sbase utilities using it compiled RC 0), XBD 12.2 behaviour, no stdio; consumed unchanged from the pinned, hash-checked cache under ADR 0004 (fetched at the commit, blob sha256 in `ose.lock.json`), not vendored (rework r3, R211-8). A new pin, so the human decides (U4) | design note §4.5, §9.3, §9.5 | the human declines it (then `ut_getopt`, R4) |
| OpenBSD `lib/libc/stdlib/getopt_long.c` (holds `getopt()`; there is no `getopt.c`), `d2e424d00fbb4f8ee22bca88b99d99999f4a9ed9` | R3 | 2026-12-14 (OSE-211 rework r1) | ISC (Todd C. Miller 2002) and BSD-2-Clause (NetBSD Foundation 2000), file header at the pin | rejected: 513 lines; `err.h`/`warnx` diagnostics through stdio (TPUT, not fd 2); `getenv("POSIXLY_CORRECT")`; GNU argument permutation by default. An R3 patch for a 50-line need | design note §9.3 | OSE needs long options (`getopt_long`) |
| toybox `lib/args.c`, `6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb` | R3 | 2026-12-14 (OSE-211 rework r1) | 0BSD (`LICENSE` at the pin) | rejected: 536 lines bound to `toys.h` and build-time option strings | design note §9.3 | as the toybox row above |
| BusyBox `libbb/getopt32.c`, `394f1002438211793dd23e2dba2ecb36c987eef6` | R3 | 2026-12-14 (OSE-211 rework r1) | "Licensed under GPLv2 or later" (file header); copyleft | rejected at desk review: 629 lines, `libbb`, copyleft | design note §9.3 | as the BusyBox row above |
| musl `src/misc/getopt.c`, release 1.2.5 (`https://musl.libc.org/releases/musl-1.2.5.tar.gz`, sha256 `a9a118bbe84d8764da0ea0d28b3ab3fae8477fc7e4085d90102b8596fc7c75e4`; tag `v1.2.5` = commit `0784374d561435f7c787a555aeab8ede699ed298`, whose `getopt.c`/`COPYRIGHT`/`VERSION` blobs equal the tarball's (rework r3); tarball hash matched against Debian and Buildroot by review r3; `.asc` signature not verified by OSE) | R2 | 2026-12-14 (OSE-211 rework r2, R211-7, updated rework r3; supersedes the musl rows above) | `COPYRIGHT` in the tarball: "musl as a whole is licensed under the following standard MIT license", "Copyright © 2005-2020 Rich Felker, et al." | proposed (recommended over sbase `arg.h`): 106 lines, the standard POSIX `getopt()` API; compiles with cc370 1.6.3 unchanged given two OSE-owned stub headers (`locale_impl.h`: `__lctrans_cur(x)`; `stdio_impl.h`: `FLOCK`/`FUNLOCK`/`weak_alias`), RC 0 with `-Wall`; used with a leading `:` and `opterr = 0` so its stdio messages are never printed and OSE writes diagnostics to fd 2; `MB_LEN_MAX` is 1 in libc370. Consumed under ADR 0004: pinned in `ose.lock.json`, fetched to `artifacts/cache/` with asset and file hash checks, never vendored (rework r3, R211-8; design note §4.5.1). A new pin: the human decides (U4, U4b) | design note §4.5, §9.3, §9.5 | the signature check fails or the human does not accept the hash/commit agreement in its place, or the human declines the pin (then sbase `arg.h`, or R4) |
