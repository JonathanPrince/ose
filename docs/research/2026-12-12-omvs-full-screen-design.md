# OMVS-style full-screen terminal (OSE-210 phase 1)

- **Task:** OSE-210, phase 1: design only, no code. Phase 2 (code, host and guest tests) starts only after an independent high review and the human's approval, and after OSE-208 and OSE-209 merge.
- **Scope:** the shell's own TSO session, PM-C as accepted in ADR 0015, **single-user lab only**. No authorized code, no change to the shell's STAX exit (`CVTBRET`), no terminal call inside an SVC 244 window. One session per TSO address space.
- **Inputs:** OSE-210 card; spec §3.3, §3.5, §5 (M4 row); ADRs 0012–0015; the OSE-208 note `docs/research/2026-12-12-libose-terminal-descriptors-design.md` ("OSE-208 §n") and its phase 2 code (`src/libose/osetfd.[ch]`, `osetfdw.c`, commit `d5cd15d` on `task/OSE-208-libose-terminal-descriptors`, not yet reviewed); the OSE-204 note `docs/research/2026-12-10-bounded-pipe-design.md` ("OSE-204 §n"); the OSE-205 budget `docs/research/2026-12-11-m2-comparison-and-storage-budget.md` ("budget §n"); the TSO terminal audit `docs/research/2026-11-26-tso-terminal-audit.md` ("audit A-n"); `src/omvs/omvs.c`, `omvsterm.c`.
- **Pins:** BREXX/370 `5aabe493` (`fss/fss.c`, `fss/fss.h`, `src/rxtso.c`; BSD-style licence, Tommy Sprinkle 2012–2013, `fss.c:1-5`); maclib370 `e85286a7` (`TGET.macro`, `TPUT.macro`, `STIMER.macro`, `WAIT.macro`); libc370 `fcde4e88`.
- **z/OS references (alignment rule of 2026-12-12: "align with posix and z/os Unix as closely as possible"):**
  - **ZOS-CMD:** z/OS 3.1.0 UNIX System Services Command Reference, "OMVS - Invoke the z/OS shell", https://www.ibm.com/docs/en/zos/3.1.0?topic=commands-omvs-invoke-zos-shell, live page read 2026-12-12 (HTTP 200). Its table of conversion tables did not survive text extraction.
  - **ZOS-UG:** z/OS 3.1 UNIX System Services User's Guide, SA23-2279 (`bpxa400_v3r1.pdf`, https://www.ibm.com/docs/en/SSLTBW_3.1.0/pdf/bpxa400_v3r1.pdf), chapter 2 "OMVS, a 3270 terminal interface to the z/OS shell" (printed pages 11–46) and appendix D (escape sequences), read 2026-12-12 with `pdftotext`. Pages cited are printed pages.
- **ZOS-CONV:** z/OS 3.2.0, "Using character conversion tables", https://www.ibm.com/docs/en/zos/3.2.0?topic=conversion-using-character-tables, read 2026-12-12 (R210-8; §11).
- **Labels:** **documented** (a pinned or cited source says it), **observed** (an OSE run measured it, with its run id), **hypothesis** (neither; the phase 2 test that settles it is named in §14). Nothing in this note is observed by OSE in full-screen mode yet.
- **Not available:** the IBM TSO/VTAM programming manual for MVS 3.8 (STFSMODE, STTMPMD, TPUT FULLSCR, TGET ASIS semantics) and the 3270 Data Stream Programmer's Reference. The full-screen calls are taken from the pinned macros and from BREXX FSS, a working unauthorized program on the same system (audit A-3 E-1, E-2).

## Summary of the design

1. **The shell owns the screen.** At start, if the terminal is a 3270 that supports it, the shell enters full-screen mode (GTTERM, STFSMODE ON, STTMPMD ON, as BREXX FSS does) and draws the z/OS OMVS screen: output area, the `===>` input line at the bottom, the status indicator, `ESC=¢` and the PF key lines (§2). Otherwise it stays in today's line mode (§9).
2. **Children never call TGET/TPUT under the screen.** A child's terminal fds reach the screen through a pseudo-terminal-like **terminal channel** (§7) with a new descriptor-map kind `TTY` (`isatty` 1): one **session object** per session (input slot with its own state word, hangup), read by at most one child at a time and reachable from every attachment (R210-6, R210-7), and one OSE-204 pipe object per child as its **output ring**, written only by that child and drained only by the shell, so the OSE-204 single-writer, single-reader protocol holds unchanged (R210-1). Input line discipline (escape conversion and OSE-208 D1 Ctrl-D) runs once, in the screen owner.
3. **RUNNING and INPUT as on z/OS.** TSO/VTAM cannot wait for the keyboard and for output at the same time (ZOS-UG p.14). So the shell alternates: while a foreground command runs it polls (drain the output rings, TGET ASIS NOWAIT, then `usleep`, a plain STIMER WAIT with no exit, R210-4) and shows output (RUNNING); when no command runs, or the foreground child reads its terminal, or output has been quiet for a while, it shows INPUT. **As built (R210-10, B-16):** the shell keeps polling with TGET ASIS NOWAIT in INPUT too, while a job runs or `wait` waits, so later output and a job's end are shown without a key (a divergence from z/OS, which holds output until a key); TGET ASIS WAIT is issued only at the shell's own prompt, where nothing runs in the foreground (§3).
4. **PF keys** follow the z/OS defaults PF1–PF12 repeated on PF13–PF24. Provided: SubCmd, Return, Top, Bottom, BackScr, Scroll, Refresh, FwdRetr, Retrieve, and as optional functions HalfScr, Control, Hide/NoHide, PFShow/NoPFShow, Alarm/NoAlarm, AutoScroll/NoAutoScroll, Quit. Not provided, with reasons: Help (phase 2 minimum is a one-panel summary or "not provided", decision F5), TSO (§10), NextSess, PrevSess, Open (one session), Echo/NoEcho (no termios) (§4).
5. **Escape character:** default `¢` (X'4A'), up to 8 escape characters, conversion of escape + letter to the control character per ZOS-UG appendix D; OSE-208 D1 (Ctrl-D, final escape) unchanged (§5).
6. **Interrupt without signals:** `¢c`, `¢v` and attention (PA1) set an interrupt flag in the channel attachment of every process of the current foreground job that has a `TTY` fd; each such process's next channel `read` or `write` is affected once: `-1`/`EINTR` if no byte was transferred, or a `write`'s short count if some bytes were (POSIX `write()`; human decision 2026-12-14, R210-11). Input and interrupt belong to a foreground job generation and are cleared when that job ends (R210-2). Forcing the job to end stays a separate, explicit act (decision F1, §6).
7. **Storage:** a session object of about 0.3 KiB, one 4144-byte ring and a 32-byte attachment per child with a `TTY` fd (at most 8, 33 KiB), a scrollback of `LINES` lines (default 4 screens, range 25–3000 as on z/OS) and two screen buffers of about 4 KiB each for a model 2. The default costs under 60 KiB with 8 children, against 7372 KiB free (§8).
8. **Code page:** not decided here (decision F2 stays open, R210-3). The pinned evidence does not establish which code pages cc370 and the harness terminal use; a guest byte/glyph probe (G-CP) comes first. Independent of F2, the screen owner substitutes a visible character for bytes that would be 3270 orders, on the screen only (§11).
9. **Entering and leaving full screen** follow BREXX's sequence, including STLINENO before STFSMODE OFF, with a defined unwind for every partial entry, every way out and every failed restoration call (§9a, R210-5).

## 1. What exists today

| # | Fact | Evidence | Label |
|---|---|---|---|
| X-1 | The shell reads lines with TGET EDIT,WAIT and writes with TPUT EDIT,WAIT, 255-byte lines. Attention ends a shell TGET with RC 8 (STAX exit `CVTBRET`). | `src/omvs/omvsterm.c`; OSE-208 §1 E-5, E-7 (OSE-101 runs `20261209T224140Z-131`, `20261209T225632Z-987`) | observed |
| X-2 | OSE-208 phase 2 gives a `TERM` fd 0 TGET EDIT lines with the D1 Ctrl-D rule and fds 1–2 line-buffered TPUT EDIT,WAIT,HOLD, through an ops table `OTFD_ENV {tget, tput}`. A background child gets a `NULL` fd 0 (kind 3, eye `OSEFDM02`). | `src/libose/osetfd.h`, `osetfd.c`, `osetfdw.c` at `d5cd15d`; OSE-208 decisions D1, D2 | documented (host tests only; guest run pending) |
| X-3 | BREXX FSS opens full screen with GTTERM (SVC 94 code 17), then STFSMODE ON (SVC 94, R0 X'12000000', R1 X'C0000000') and STTMPMD ON (R0 X'14000000', R1 X'80000000'). `fssTerm` frees its buffers, then calls STLINENO(1) (R0 X'13000000', R1 1), STFSMODE OFF and STTMPMD OFF (R1 0), in that order, and checks no return code. | `brexx370:fss/fss.c:398-450, 526-545`; `src/rxtso.c:82-127, 209` | documented |
| X-4 | BREXX writes with TPUT FULLSCR (long parameter list, ASID 0, flags X'03' = CONTROL+ASIS), reads with TGET ASIS (R1 X'81'\|buffer) and TGET ASIS NOWAIT (R1 X'91'\|buffer). For NOWAIT, R15 4 with an untouched buffer means no input. | `brexx370:src/rxtso.c:130-200`; `TPUT.macro:95-104` (FULLSCR = CONTROL + ASIS) ; `TGET.macro:64, 75` | documented |
| X-5 | BREXX's screen: Write X'F1' or Erase/Write Alternate X'7E', WCC, SBA X'11', Start Field X'1D', Insert Cursor X'13'. Reshow AID X'6E' makes it rewrite the screen. For a timed read it polls TGET NOWAIT with a sleep between polls. | `brexx370:fss/fss.c:1196-1211, 1265-1304` | documented |
| X-6 | 3270 AIDs as BREXX defines them: Enter X'7D', PF1–9 X'F1'–X'F9', PF10–12 X'7A'–X'7C', PF13–21 X'C1'–X'C9', PF22–24 X'4A'–X'4C', Clear X'6D', reshow (PA2) X'6E'. PA1 and PA3 are not defined there. | `brexx370:fss/fss.h:59-85` | documented |
| X-7 | BREXX runs unauthorized and uses these calls. | audit A-3 E-2 (`brexx370:mbt.toml:60-62, 146`) | documented |
| X-8 | `ose_waitpid` waits with `WAIT ECBLIST=` through libc370 `ecb_waitlist`. libc370 `usleep(usec)` is `STIMER WAIT,TUINTVL=usec/26` (at least 1 unit): no exit routine and nothing left outstanding when it returns. | `src/process/prspawn.c:19-20, 40`; libc370 `fcde4e8` `src/unistd/usleep.c:3-15` | documented |
| X-11 | OSE-204 pipe: only the writer advances `wpos`, only the reader `rpos`; only the reader WAITs on `recb`, only the writer on `wecb`; `wake()` POSTs only when the peer's wait bit is set and never when the pipe is FORCED (H-P1). `osp_read` returns without WAIT when bytes are present (`osp_avail` > 0). | `src/ipc/osepipe.c:7-17, 72-88, 138-177`; `osepipe.h:45-54, 77-83` | documented (OSE-204 VERIFIED) |
| X-9 | z/OS OMVS: "TSO/VTAM provides no way to wait for keyboard input and TTY output at the same time under TSO". In INPUT state the shell "will not send any more output to the display screen" until Refresh, Clear, PA2 or PA3. | ZOS-UG p.14, p.20 | documented |
| X-10 | The `[` and `]` that cc370 compiled into a format string were displayed as `Ý` and `¨` on the harness 3270. Which code pages are involved is explicitly a hypothesis there. | `tasks/OSE-101-omvs-shell-skeleton.md:112-114` | observed (glyphs); hypothesis (code pages) |
| X-12 | cc370 maps narrow string literals to CP037 and `\n` to X'15'. | `docs/research/2026-11-26-toolchain.md:75-77` (cc370 repo notes; `hello.s`) | documented / observed |

## 2. Screen layout

Taken from ZOS-UG Figures 7 and 8 (p.13–14). For a screen of `R` rows and `C` columns from GTTERM (primary size; alternate size if larger, as BREXX does, `fss.c:430-439`):

| Rows | Content |
|---|---|
| 1 … R−4 | **Output area**, protected. The newest output at the bottom; a line longer than `C` wraps. Subcommand error messages appear at the top above a separator line (ZOS-UG p.14). |
| R−3 | `===>` then the **input field** (unprotected), running on through row R−2 up to the status field: about 2 × C − 20 bytes. Input longer than the 255-byte line limit of OSE-208 is refused with a message (NOT ACCEPTED is for an application that does not read; §3). |
| R−2, right | **Status indicator**: `RUNNING`, `INPUT`, `MORE...`, `NOT ACCEPTED`, `NOT ACCEPTED/MORE...`, `SUBCOMMAND`, and the `HIDDEN/…` forms (ZOS-UG p.20–21). No session number (one session). |
| R−1, R | **PF key lines** when PFSHOW: `ESC=¢ 1=Help 2=SubCmd 3=HlpRetrn 4=Top 5=Bottom 6=TSO 7=BackScr 8=Scroll 9=NextSess 10=Refresh 11=FwdRetr 12=Retrieve`, wrapped as z/OS does. Keys that OSE does not provide are shown with their z/OS name and do nothing but say so (§4), so the screen matches z/OS. With NOPFSHOW the output area takes these rows. |

On a 24 × 80 screen the output area is 20 rows; the input field 140 bytes. The cursor is placed at the start of the input field after every write (Insert Cursor, X-5). Blank lines between the areas follow Figure 7 if they fit; their exact placement is cosmetic and fixed in phase 2.

## 3. States and the concurrency model

The screen owner is the shell's own task, the one that holds the STAX exit. It is in one of two waits:

**INPUT** (z/OS: "ready for input and will not send any more output"). **As built (R210-10, B-16):** at the shell's own prompt, TGET ASIS,WAIT; while a foreground job runs or `wait` waits, the same loop as RUNNING below (TGET ASIS,NOWAIT, reap, drain, `usleep(T_poll)`), with the status INPUT. The shell enters INPUT when:
- no foreground command runs (the shell shows its prompt), or
- the foreground job's input reader is blocked reading its terminal (the session object's "reader waiting" flag, §7), or
- the foreground child has written nothing for `T_quiet` (proposed 2 s; z/OS says only "after a short time", ZOS-UG p.14; tunable in phase 2).

**RUNNING**: a loop of
1. move the bytes of every child's ring into the scrollback (`osp_avail`, then `osp_read` of at most that many, which never WAITs, X-11);
2. redraw if the visible area changed, at most once per `T_draw` (proposed 0.5 s) or at once when a screen of new output is pending;
3. TGET ASIS,NOWAIT: if a key arrived, handle it (§4); RC 8 (attention) is handled as in §6;
4. test, without WAIT, the end-of-task ECBs of the foreground job's processes (posted bit) and reap ended ones (OSE-203 paths);
5. `usleep(T_poll)` (X-8), proposed 100 ms, then repeat.

The shell WAITs on no ECB in RUNNING or, as built, in INPUT while a job runs (R210-4, R210-10): STIMER REAL with an exit was considered and dropped, because an early wake would leave a timer outstanding whose exit could POST a reused or freed ECB, and `TTIMER CANCEL` ordering would have to be proven. `usleep` is synchronous and leaves nothing behind, so early wakes, repeated loops and shell exit need no timer cleanup. The cost is up to `T_poll` of extra latency and the CPU time of polling, measured by S-6 (session h of `fs_guest.py`: 300 s of polling against 300 s of the idle shell, TSO TIME; R210-12). The rings never get a POST from the shell's polling (the shell never sets the read side's wait bit, X-11).

~~A child's output while the shell is in INPUT stays in that child's ring until Enter, Refresh, Clear, PA2 or PA3 (z/OS: output "storing it in a buffer", ZOS-UG p.14).~~ **Superseded as built (R210-10, B-16):** in INPUT the shell still drains the rings, redraws at most once per `T_draw`, and reaps, so output and the job's end appear without a key; a ring blocks its writer only while MORE... holds output (B-7). Reason: with TGET WAIT in INPUT a background child silent past `T_quiet` would have held `wait` until a key. Divergence recorded in `docs/compatibility.md`.

**MORE...:** when more than one output area of new output arrived since the user last pressed a key, the shell stops at a full screen and shows `MORE...`; Scroll, HalfScr, Bottom or Clear advance (ZOS-UG p.20). With AUTOSCROLL (default) the stop applies only to output newer than the last key; with NOAUTOSCROLL the output area does not move until a scroll key. The rings still fill meanwhile, so a fast writer is held back by back-pressure, not lost.

**NOT ACCEPTED:** input typed while the foreground job has an unread input line already in the session object's slot (one record, §7) is not accepted; the line stays in the input field and the status says `NOT ACCEPTED` (ZOS-UG p.21).

**Typeahead:** Enter during RUNNING passes the line to the input slot, tagged with the current foreground generation, if the slot is empty, as z/OS lets the user type to a running application; the shell's own command line is read only when no foreground command runs. A line the job did not read is not passed on when the job ends (§7, "Generations").

## 4. Keys

| Key | z/OS function (ZOS-CMD, ZOS-UG Table 1) | OSE | Reason / note |
|---|---|---|---|
| Enter | send the input line | provided | empty input line during MORE... scrolls, as Clear |
| PF1/13 | HELP | decision F5 | a one-panel key summary is cheap; full OMVS help is not |
| PF2/14 | SUBCOMMAND | provided | with text: run it as a subcommand; empty: SUBCOMMAND mode (§10) |
| PF3/15 | RETURN (HLPRETRN) | provided | leave help or subcommand mode |
| PF4/16 | TOP | provided | oldest scrollback screen |
| PF5/17 | BOTTOM | provided | newest output |
| PF6/18 | TSO | **not provided** | §10 |
| PF7/19 | BACKSCR | provided | one screen back |
| PF8/20 | SCROLL | provided | one screen forward |
| PF9/21 | NEXTSESS | **not provided** | one session per address space (card non-goal); the key says "one session" |
| PF10/22 | REFRESH | provided | ends INPUT wait and drains the channel (§3) |
| PF11/23 | FWDRETR | provided | retrieve stack, oldest first |
| PF12/24 | RETRIEVE | provided | retrieve stack, newest first; 20 lines kept (proposed) |
| (assignable) | HALFSCR, CONTROL, HIDE/NOHIDE, PFSHOW/NOPFSHOW, ALARM/NOALARM, AUTOSCROLL/NOAUTOSCROLL, QUIT, QUITALL | provided as subcommands; as keys through the start operand `PFn(...)` (§10) | QUITALL = QUIT with one session |
| (assignable) | OPEN, CLOSE, PREVSESS | **not provided** | one session; CLOSE = QUIT |
| (assignable) | ECHO/NOECHO | **not provided** | lets an application hide input; needs termios (card non-goal) |
| Clear | redraw, and scroll as Scroll when MORE... | provided | the screen is rewritten with Erase/Write |
| PA1 / ATTN | attention (TSO) | provided, §6 | TSO turns PA1 into attention (ZOS-CMD, ENDPASSTHROUGH) |
| PA2 | reshow (STFSMODE) | provided | redraw, as BREXX does (X-5); also ends INPUT as Refresh (ZOS-UG p.14) |
| PA3 | as Refresh (ZOS-UG p.14) | provided if its AID reaches TGET (H-S4) | |

`PFn(function)` at start sets a key, as ZOS-CMD; more than one key may have the same function. ENDPASSTHROUGH, DBCS, DEBUG, RUNOPTS, SHAREAS, SESSIONS (other than 1) and WRAPDEBUG are not provided: they concern z/OS facilities OSE does not have.

## 5. Escape character and conversion

- **Default:** `¢` (X'4A' in IBM-037 and IBM-1047), the default escape character z/OS users see with the default table (ZOS-UG p.29: "if you do not use the default ¢"; ZOS-CMD: the default "depends on the character conversion table"). The default table is BPXFX100 (ZOS-CONV, §11).
- **ESCAPE('…'):** up to 8 escape characters at start (ZOS-CMD), printable EBCDIC only, single-byte. Each one starts a two-character sequence. `ESC=` on the PF line shows them.
- **Conversion (ZOS-UG appendix D):** escape + a letter `a`–`z` or `A`–`Z` → Ctrl-A … Ctrl-Z as the EBCDIC control character of the 1047 table (for example `¢c` ETX X'03', `¢i` HT X'05', `¢j` the newline X'15'); `¢@` and `¢0` → NUL X'00'; `¢(` → `[`, `¢)` → `]` in 1047; the remaining appendix D forms (`¢[`, `¢\`, `¢]`, `¢^`, `¢_` and so on) are tabled in phase 2 from appendix D. An escape character followed by a character not in the table is passed through unchanged (z/OS: hypothesis; ZOS-UG does not say; H-S8 is a z/OS-free host test of OSE's rule only).
- **Two escape characters** (`¢¢`) give one literal escape character.
- **Ctrl-D and the final escape:** OSE-208 D1 unchanged: (1) a final escape character is removed and means "no newline"; (2) a remaining final escape + `d`/`D` is removed and means Ctrl-D; (3) X'15' is appended unless (1) applied. Conversion of escape sequences elsewhere in the line runs after these three steps on what remains.
- **CONTROL key:** the whole input field is taken as escaped characters and no newline is appended (ZOS-UG Table 1; ZOS-CMD).
- **Where:** in the screen owner, once per input line, before the line goes into the channel. The line-mode path (§9) keeps OSE-208's D1-only rule until a later card widens it; the difference is stated in the user help.

## 6. Interrupt and attention without signals

z/OS: `¢c` (Ctrl-C) or `¢v` "interrupt a command" (ZOS-UG p.19, p.28); the z/OS shell then sends SIGINT. OSE has no signals (card non-goal) and keeps the STAX exit `CVTBRET`.

**Proposal (decision F1, recommended option a):**
- (a) **Interrupt flag per process.** `¢c` or `¢v` alone on an input line, or attention (PA1) seen by the shell (TGET RC 8, X-1; H-S3 for NOWAIT), sets the interrupt flag in the attachment (§7) of **every process of the current foreground generation** and wakes each one where it may wait: its own ring's `wecb` (through `osp_peer`, X-11) and, for the input reader, the session object's `iecb`. Each process's next `TTY` `read` or `write` is affected once and clears its own flag (CS): `-1`/`EINTR` if no byte was transferred, or a `write`'s short count if some bytes had been copied when the interrupt came (POSIX `write()`; human decision 2026-12-14, R210-11), as OSE-208 does for attention in TGET (OSE-208 §4). So every stage of a foreground pipeline that has a `TTY` fd gets its own interrupt. **Narrower promise:** a stage whose fds 0–2 are all pipes has no attachment and sees no interrupt; it sees end of file or `EPIPE` as its neighbours end. Background processes have generation 0 and never get one. The status line says `INTERRUPT SENT`. A program that does no terminal I/O does not see it.
- A **second** interrupt within 5 s while the same generation still runs asks "end the foreground job (pids …)? (y)" on the input line; `y` ends the job's live processes with OSE-209's job-scoped `ose_endset` (S13E; §15), never `ose_end_all`, so background children are untouched. This is the only forced end; it costs the measured residue (budget §2/§3: up to 488 KiB of the largest block and 280 KiB total per forced end; 480 by OSE-209 R209-4, 488 with this shell by human decision 2026-12-14), so it is never automatic.
- (b) Alternative: `¢c` forces the child at once. Rejected as default: each forced end loses storage until LOGOFF (budget §3, about 14 forced ends to the spawn floor since OSE-209 R209-4).
- (c) Alternative: interrupt not provided in phase 2; `¢c` is passed to the child as the byte X'03'. Simplest, least z/OS-like.

Attention while the shell is in RUNNING (no TGET outstanding): attention stays pending and the next TGET NOWAIT returns RC 8 (X-1 shows this for TGET WAIT; for NOWAIT it is hypothesis H-S3). **Revised in phase 2 (§17 B-1):** under `STTMPMD ON,KEYS=ALL` attention arrives as the PA1 AID record X'6C' in both TGET ASIS WAIT and NOWAIT (H-S12, run `20261214T105026Z-1922`).

## 7. How processes reach the screen: the terminal channel

The channel has three kinds of parts, each with one writer and one waiter per word or ECB (R210-1). All live in the shell's subpool 0, as OSE-204 pipe objects do.

**Session object** (`OSETTYS1`, one per session, about 0.3 KiB). It holds the input slot and the session state that **every** attachment can see (R210-7):

| Field | Written by | Meaning |
|---|---|---|
| `gen` | shell only | current foreground generation; 0 when no foreground job runs |
| `hangup` | shell only (CS 0 → 1, once) | the shell is leaving full screen |
| `sstate` | shell CS EMPTY 0 → FULL 1; the reader CS FULL → EMPTY; the shell's discard CS FULL → EMPTY | whether the slot holds a record. Independent of `len`, so a zero-byte record is a valid FULL slot (R210-6) |
| `slotgen`, `len` (0–256), `sflags` (CTRLD, NONL), `bytes[256]` | shell only, and only while `sstate` is EMPTY | the record: the converted line, the generation it was typed for and the D1 outcome |
| `iecb` | waiter: the input reader only; poster: the shell only | record published, interrupt, hangup |
| `rwait` | the reader sets before WAIT, clears after; the shell reads | "reader waiting", which moves the shell to INPUT (§3) |

At most one process is the input reader: only a foreground job gets `TTY` as fd 0 (OSE-208 D2: a background child gets `NULL`), and in a foreground pipeline only the first stage has fd 0 from the terminal (the others read pipes). So the single-waiter rule for `iecb` holds by construction; a second `TTY` fd 0 in one generation is refused by the spawn code (host test).

**Slot protocol** (R210-6). The D1 result of an input line (OSE-208 §2) is one record: the bytes before the Ctrl-D (possibly none), `CTRLD` if a Ctrl-D was entered, and `NONL` if the newline was suppressed. So `¢d` is `len` 0, `CTRLD`; `¢d¢` is `len` 0, `CTRLD|NONL`; `abc¢d` is `len` 3, `CTRLD`; a plain line `abc` is `len` 4 with its X'15' and no flag.
- **Publish** (shell): only if `sstate` is EMPTY (loaded through CS, as `osp_load`); otherwise the line is NOT ACCEPTED and stays in the input field (§3). Write `slotgen`, `len`, `sflags` and the bytes; then CS `sstate` EMPTY → FULL (the serializing store that publishes them); then wake the reader (the OSE-204 `wake()` rule: POST only if its wait bit is set).
- **Consume** (reader, in `read`): load `sstate` through CS. If FULL and `slotgen` equals its attachment's generation: copy `len`, `sflags` and the bytes into the process's own libose state, then CS `sstate` FULL → EMPTY. The copy happens before the release, so the shell cannot overwrite a record being read.
- **Deliver** (libose, per process, no shared state): the copied bytes are returned across as many `read` calls as needed, as OSE-208 does. If `CTRLD` is set, the `read` that reaches the end of the bytes returns them without a newline, or returns **0** if there were none (end of file, not sticky); then, unless `NONL` is set, a **pending newline** is kept in the process's libose state and returned by the next `read` without touching the slot. This is OSE-208's D1 delivery, with the slot in place of TGET.
- **Discard** (shell): only in generation step 4 (below), after every process of that generation has been reaped. No reader of that generation is alive, so the shell's CS FULL → EMPTY cannot race a consume.
- A FULL slot whose `slotgen` is not the reader's generation cannot occur (discard comes before a new generation is set); the reader treats it as EMPTY and the host test asserts it is never seen.

**Output ring** (one OSE-204 pipe object per child that has a `TTY` fd 1 or 2, 4144 bytes): the child is its only writer and the shell its only reader, so OSE-204's protocol applies unchanged (X-11): the child WAITs on `wecb` when full and the shell's drain POSTs it; the shell never WAITs on `recb` (it calls `osp_read` only after `osp_avail` > 0), so `recb` is never POSTed. fds 1 and 2 of one child share its ring: they are used by one task, which can be in only one `write` at a time, so there is still one writer; libose counts the child's `TTY` output fds and closes the write end when the last one closes. This keeps a child's stdout and stderr in program order, as one terminal does. The shell's pipe table limit (4 pipes, OSE-204) does not apply: rings are kept in their own table of 8, one per process slot.

**Attachment** (`OSETTYA1`, 32 bytes, one per child with any `TTY` fd): pid, generation (the foreground generation it was spawned in, or 0 for background), interrupt flag (shell sets with CS, the child clears with CS), the address of its ring (0 if it has no `TTY` output fd), the address of the **session object** (every attachment, R210-7), and an input-reader bit (set only for the process with `TTY` fd 0). Every `TTY` map entry of the child points at its attachment.

**Descriptor map.** A new kind `TTY` (4) with the attachment's address, valid only under a new eye `OSEFDM03` (the OSE-208 pattern: older readers refuse a map with a kind they do not know). `NULL` (fd 0 of a background child, D2) and pipes are unchanged. Background children get `TTY` for fds 1–2, as background jobs on z/OS write to the terminal.

**libose.** `TTY` fds:
- **The abort check** reads, through CS, the attachment's interrupt flag and the session object's `hangup` (reached through the attachment, so output-only and background processes see it too, R210-7). Interrupt set: clear it (CS) and report `EINTR`; `hangup` set: report `EIO` (hangup is never cleared). For `read`, `gen` no longer equal to the attachment's generation also reports `EIO`.
- **`read`** (fd 0, input reader only): held bytes or a pending newline first (no check needed, no shared state); then the abort check; then the slot (consume, above); if EMPTY: set `rwait`, clear `iecb`, check the slot **and** the abort check again, and WAIT (the OSE-204 clear–check–wait order); after every wake, the abort check, then the slot again.
- **`write`**: the abort check **before copying any byte**; then `osp_write` into the child's ring with one added, optional abort test (the attachment's address), which runs after `clear_ecb(wecb)` and before the WAIT (with the room check), and after every wake. With a null pointer `osp_write` is exactly OSE-204's (reviewed with phase 2). If the call had already copied some bytes when the abort test fires, it returns that count; an interrupt is then delivered with it and its flag cleared (POSIX `write()`; human decision 2026-12-14, R210-11; run `20261214T133100Z-7747` gave two errors for one interrupt before this), while hangup stays set and is reported by the next call; otherwise it returns `-1` with `EINTR` or `EIO`. `isatty` 1, `fstat` `S_IFCHR`, `lseek` `ESPIPE`. D1 is not applied again: the owner already applied it. This replaces, under a screen owner, the TGET/TPUT ops of OSE-208 (OSE-208 "Forward compatibility"); the `TERM` kind and its TGET/TPUT path remain for line mode (§9).

**Generations** (R210-2). The shell:
1. **before spawning a foreground job** sets `gen` to a new number (a counter, never 0, never reused within the session) and spawns every stage with that generation in its attachment; a FULL slot from an earlier generation has already been discarded (step 4);
2. **background spawns** get generation 0: no input, no interrupt;
3. **during the job** fills the slot only with `slotgen = gen`;
4. **when the last process of the generation has been reaped** (normal end, caught ABEND, uncaught ABEND or forced end, all through the OSE-203 reap paths), sets `gen` to 0, then, if `sstate` is FULL and `slotgen` is the ended generation, discards it (CS FULL → EMPTY) and writes "omvs: input not read by the command was discarded (RETRIEVE recalls it)" to the output area. The line stays in the retrieve stack. POSIX would leave it in the terminal queue for the shell to read as a command; OSE does not run a line typed for a program as a command. This is a stated divergence;
5. **interrupt flags** live in attachments, so they end with the process: a later job cannot inherit one.

**Shell's own output.** Built-ins, prompts and messages go straight into the scrollback; ordering against children's output is the order in which the shell drains the rings (each child's own output stays in order).

**Cleanup per path** (each ring and attachment freed only after its process is reaped and the ring drained):

| Path | Ring | Attachment, input |
|---|---|---|
| normal end, caught ABEND | the child's cleanup closes the write end (`osp_close`/`osp_finish`, OSE-204 R204-10); the shell drains the rest, closes the read end, frees | freed at reap; generation step 4 |
| uncaught ABEND, forced end (S13E) | OSE-204 force path sets FORCED before DETACH; the shell drains without any POST (X-11), frees | freed at reap; generation step 4 |
| shell leaves full screen with children alive | L1 (§9a): CS `hangup` 0 → 1 **first**; then, once each, the shell wakes every ring's writer (`osp_peer(ring, OSP_READ)`: POST only if its wait bit is set, never a FORCED ring) and the input reader (`iecb`, same rule). A writer or reader in WAIT wakes, runs the abort check and gets `EIO`; one between its clear and its WAIT sees `hangup` in its re-check (set before the wake), so none sleeps on. The shell posts nothing more to these ECBs; then the existing exit path ends and reaps the children | rings and attachments freed only after reap, so no POST can reach freed storage |

## 8. Storage

| Item | Size | Note |
|---|---|---|
| Session object | 0.3 KiB | one per session |
| Rings and attachments | 4176 bytes per child with a `TTY` fd; at most 8 = 33 KiB | allocated at spawn, freed at reap |
| Two screen buffers (out, in) | 2 × (R × C × 2) for 3270 orders: about 7.5 KiB for 24 × 80, about 13 KiB for 43 × 80 | as BREXX sizes them, `fss.c:439` |
| Scrollback | `LINES` × average line length; default 4 output areas = 80 lines on 24 × 80, at most 80 × 80 = 6.4 KiB; at 3000 lines up to 3000 × C | ZOS-CMD: 25–3000, default "roughly four screens"; lines stored as length + bytes in one block |
| Retrieve stack | 20 × 256 = 5 KiB | |

Default total under **25 KiB** with no children and under **60 KiB** with 8; with `LINES(3000)` on 80 columns about **290 KiB**. Against the budget (7372 KiB free at shell start; spawn needs a contiguous 512 KiB, budget §3), the default is negligible; the maximum is not, so phase 2 allocates the scrollback once at start and refuses a `LINES` value whose block does not leave the 512 KiB spawn floor plus 1 MiB free (proposed margin; the escalation trigger "storage exceeds the budget" is not reached by the default).

## 9. Line mode stays

The shell stays in today's line mode (OSE-208 terminal descriptors, `TERM` kind) when:
- GTTERM returns RC ≠ 0 or a screen smaller than 24 × 80 (hypothesis H-S1 settles what a non-3270 terminal returns);
- STFSMODE or the first full-screen TPUT fails;
- the shell is CALLed with the parameter `LINEMODE` (for tests and for users who want it);
- in batch (no terminal; unchanged from OSE-208).

The existing s3270 guest harness keeps working in line mode; the new full-screen tests drive s3270 in full screen (`String`, `Enter`, `PF(n)`, `PA(n)`, `Clear`, `Ascii`).

## 9a. Entering and leaving full screen (R210-5)

The shell keeps one done-bit per step; leaving undoes only what is done and clears each bit as it goes, so it can be called again (recovery after an ABEND, then `finish()`) without repeating a call.

**Entry**, in order; a failure runs the unwind shown and continues in line mode with a one-line TPUT EDIT message naming the step and RC:

| Step | Call | On failure |
|---|---|---|
| E1 | GTTERM; screen at least 24 × 80 | nothing to undo |
| E2 | allocate screen buffers, scrollback, session object, ring table | free what was allocated |
| E3 | STFSMODE ON (as X-3) | free E2 |
| E4 | STTMPMD ON | STLINENO(1), STFSMODE OFF, free E2 |
| E5 | first TPUT FULLSCR (Erase/Write) | the full leave sequence |

**Leave**, the same sequence on every way out: `exit`/QUIT, fallback after a later TPUT or TGET failure, the shell's recovery after a caught ABEND, and `finish()`:

| Step | Action |
|---|---|
| L1 | CS `hangup` 0 → 1, then wake every ring writer and the input reader once (§7 cleanup); no wait for them here |
| L2 | STLINENO(1), if E3 is done (BREXX order, X-3) |
| L3 | STFSMODE OFF, if E3 is done |
| L4 | STTMPMD OFF, if E4 is done |
| L5 | free screen buffers and scrollback (rings, attachments and the session object are freed when the last child is reaped) |
| L6 | if any of L2–L4 returned RC ≠ 0: TPUT EDIT "omvs: terminal mode not fully restored (STLINENO/STFSMODE/STTMPMD rc=…); press CLEAR; LOGOFF if the screen stays unusable" |

A failed L2–L4 does not stop the later steps. In `finish()` the leave sequence runs **first**, before the JSCBAUTH and STAX checks, so their messages are written in line mode. After the leave sequence, children are ended and reaped by the existing exit paths, which now write only to the line-mode terminal.

An **unrecovered ABEND** (the test build's `_abendx`, or a failure in recovery itself) skips the leave sequence. What TSO/VTAM restores when the command ends abnormally in full-screen mode is not documented in the pinned sources (hypothesis H-S10).

## 10. TSO key and subcommand mode

- **TSO (PF6): not provided** in phase 2. On z/OS it suspends the shell for TSO/E command mode. OSE runs as a CALLed program; to run TSO commands it would have to attach a command processor with a CPPL and give it the terminal in line mode. That is a design of its own (a later card if wanted). The key says "TSO: not provided; exit the shell to use TSO".
- **SUBCOMMAND mode: provided** with these subcommands, the z/OS names: `RETURN`, `QUIT` (= `exit`), `QUITALL` (= `QUIT`), `HIDE`, `NOHIDE`, `PFSHOW`/`PF`, `NOPFSHOW`/`NOPF`, `ALARM`, `NOALARM`, `AUTOSCROLL`, `NOAUTOSCROLL`, `TOP`, `BOTTOM`, `SCROLL`, `BACKSCR`, `HALFSCR`, `REFRESH`, `RETRIEVE`, `FWDRETR`, `HELP` (per F5). The status shows `SUBCOMMAND`. Unknown subcommands give an error at the top of the output area with a separator line (ZOS-UG p.14).
- **Start operands** in the CALL parameter, z/OS spelling: `ESCAPE('…')`, `LINES(n)`, `PFn(function)`, `PFSHOW`/`NOPFSHOW`, `ALARM`/`NOALARM`, `AUTOSCROLL`/`NOAUTOSCROLL`, plus OSE's `LINEMODE`. The existing test parameters (`_nostax`) keep working.

## 11. Code page (decision F2 open, R210-3)

**Decided 2026-12-14 after probe G-CP: (b)**, CP037 program and terminal bytes, no conversion; the OSE guest drivers run s3270 with `-codepage cp037`. Results, escape forms and runs: card `tasks/OSE-210-omvs-style-full-screen-terminal.md`, Step 3. The text below is the pre-decision analysis.

**What is known.**
- cc370 maps narrow literals to CP037 (X-12), yet its `[` `]` were shown as `Ý` `¨` (X-10). In CP037, `Ý` and `¨` are X'AD' and X'BD', which are `[` and `]` in IBM-1047 and in the "bracket" variant of 037, while CP037's own brackets are X'BA' and X'BB'. So either cc370's table is not plain CP037 for these characters, or the harness terminal is not CP037, or both. The pinned evidence settles neither; OSE-101 labels the code pages a hypothesis.
- z/OS OMVS does not assume the terminal and the shell share a code page: it converts at the screen with a character conversion table (`CONVERT`). **ZOS-CONV** (z/OS 3.2.0, "Using character conversion tables", https://www.ibm.com/docs/en/zos/3.2.0?topic=conversion-using-character-tables, read 2026-12-12): BPXFX100 converts "code page 00037 to and from 01047 for non-APL 3270", BPXFX111 is "null conversion", "for the OMVS command, BPXFX100 is the default conversion table", and "As shipped, FSUMQ000 is an alias for BPXFX100". ZOS-CMD (3.1.0) calls BPXFX100 "the default null character conversion table"; the two IBM pages disagree on the word "null", and this note follows ZOS-CONV, which names the code pages (R210-8). So **by default z/OS OMVS converts between an IBM-037 terminal and the IBM-1047 shell** at the screen boundary: that is option (c) below.
- Spec §3.3 asks for a defined guest code page and byte-exact data.

**What this note fixes regardless of F2.**
- No translation of bytes in the rings, the session object or the scrollback: a program's bytes stay exact.
- On the screen only: bytes below X'40' and X'FF' are shown as a substitute character, because they would otherwise be 3270 orders (SBA X'11', SF X'1D', IC X'13' and others, X-5) and break the screen. Exceptions: X'15' ends the line, X'05' (tab) expands to the next multiple of 8 columns, X'2F' (BEL) rings the alarm if ALARM is set (ZOS-CMD default ALARM). These code points are the same in CP037 and IBM-1047.

**Three byte layers**, which G-CP measures separately and every option names (R210-8):
- **T, terminal bytes:** what TGET returns for a typed key and what a TPUT byte shows as; set by the emulator's host code page.
- **P, program bytes:** what cc370 puts into a load module for a source character (X-12, X-10), and what programs read and write through libose.
- **B, the boundary:** whether the screen owner converts between T and P (a table, as OMVS `CONVERT`) or passes bytes through.

**Options for F2**, chosen only after probe G-CP:
- (a) P is IBM-1047; T set to IBM-1047 (emulator `cp1047`); B passes through;
- (b) P is CP037; T is CP037; B passes through; cc370's bracket code points reconciled if G-CP shows they are not CP037's;
- (c) P is IBM-1047 (the z/OS UNIX code page); T stays CP037; B converts with a 037 ↔ 1047 table, as z/OS OMVS does by default (BPXFX100). Line mode (§9), which has no screen owner, would need the same table in OSE-208's TERM path or stay unconverted.

**Probe G-CP** (guest, under a lease; a phase 2 precondition for any code-page-dependent part). For each test character it records three columns, one per layer: **P** the byte cc370 compiled for the literal (the program prints its own literal's hex); **T-in** the byte TGET returns when the character is typed; **T-out** the glyph s3270 shows for each byte X'40'–X'FE' sent by TPUT. Method: a probe mode of the OSE-208 test program writes X'40'–X'FE' as a grid, and the cc370 literals `[ ] { } \ | ! ^ ~ ¬ ¢ # @ $`, in line mode and in full screen; s3270 runs once each with its code pages `cp037`, `bracket` and `cp1047`; the screen is captured with `Ascii` and the bytes with the hex mode. The same characters are typed and their TGET bytes recorded. Each run also checks that TSO's own messages (READY, IKJ messages), the shell banner and the existing guest tests' text read the same. The note's recommendation is made from that table.

## 12. Where it goes (phase 2, if approved)

| File | Change |
|---|---|
| `src/omvs/omvsscr.[ch]` (new) | screen model: layout, scrollback, retrieve stack, status, PF dispatch, escape conversion, 3270 data stream build and inbound parse. Pure C, host-testable with no SVC. |
| `src/omvs/omvsfs.c` (new) | GTTERM, STFSMODE, STTMPMD, STLINENO, TPUT FULLSCR, TGET ASIS (WAIT/NOWAIT) behind an ops table with a failure seam per call, as `osetfdw.c` does for OSE-208. |
| `src/omvs/omvs.c` | start operands, full-screen/line-mode choice, entry/leave sequence (§9a), RUNNING/INPUT loop, generations, interrupt (F1), cleanup. |
| `src/ipc/osetty.[ch]` (new) | session object (slot protocol), attachments, ring table (rings are OSE-204 pipe objects). |
| `src/ipc/osepipe.c` | optional abort test in `osp_write` (null pointer: unchanged). |
| `src/ipc/osepipe.[ch]`, `src/process/prspawn.c` | kind `TTY` 4 and eye `OSEFDM03`. |
| `src/libose/osefs.c`, new `osettyf.c` | `TTY` fds. |
| tests | host: screen model, escape table, PF dispatch, data stream bytes, channel protocol (below), entry/leave with each seam; guest: §14. |

## 13. Reuse check (ADR 0012, full evaluation)

| Candidate | Outcome | Reason |
|---|---|---|
| R0: `omvsterm.c`, OSE-208 `osetfd*` | reused | line mode and the ops-table pattern |
| BREXX/370 FSS (`fss.c`, `rxtso.c`, BSD-style) | **reuse as reference; copy the SVC parameter forms** with attribution if phase 2 copies code | proven unauthorized full screen on this system (X-3..X-7). Its field-oriented API (`fssFld`, static fields) is more than OSE needs and its timed read is a sleep loop; OSE needs a scrolling line model. The licence allows reuse with the notice kept. |
| ISPF (MVP package) | rejected | no readable source at the pin (audit A-3 E-5); a dialog manager, not a terminal |
| Other public 3270 code (x3270 client side, Hercules) | rejected | host (client) side, not an MVS application |

## 14. Hypotheses and phase 2 tests

| Id | Hypothesis | Guest test (under a lease, s3270) |
|---|---|---|
| H-S1 | GTTERM, STFSMODE ON, STTMPMD ON, TPUT FULLSCR and TGET ASIS work from the shell's task unauthorized, as in BREXX; GTTERM reports 24 × 80 for the harness's model 2 | S-1: start, read GTTERM sizes, draw, read the screen back with `Ascii` |
| H-S2 | TGET ASIS,NOWAIT returns R15 4 with no input (X-4) | S-2: poll with no key, then after `Enter` |
| H-S3 | attention during RUNNING (no TGET outstanding) makes the next TGET NOWAIT return RC 8; **revised (§17 B-1):** under KEYS=ALL it is the AID X'6C' record | S-3: PA1 while a child loops writing (`fs_guest.py` s9) |
| H-S4 | the AIDs of X-6 arrive as the first inbound byte; PA3 arrives as X'6B'; PA1 arrives as attention, not as an AID | S-4: every PF key, Enter, Clear, PA2, PA3 |
| H-S5 | after Clear or PA2 the screen is blank and the shell's Erase/Write restores it | S-5 |
| H-S6 | `usleep(T_poll)` in the RUNNING loop keeps the CPU time of 60 s of polling small (proposed target: under 2 % of one engine) and attention during it stays pending for the next TGET NOWAIT | S-6: CPU time of a 60 s RUNNING period (measurement method fixed in phase 2); PA1 during a poll. **As built (R210-12):** session h, 300 s of polling (a reader waiting, INPUT) against 300 s of the idle shell at its prompt, TSO TIME CPU (1 s resolution) and SERVICE; bound 2 % of the window; PA1 during polls is S-9 |
| H-S7 | a child's output reaches the screen in RUNNING within `T_draw`, and is held (not lost) in INPUT until Refresh | S-7 |
| H-S8 | escape conversion and D1 give the tabled bytes | host test, then S-8 with `ttyt hex` |
| H-S9 | interrupt (F1) affects one terminal call of each foreground process with a `TTY` fd (`EINTR`, or a short count after a partial write; R210-11), and no background process's | S-9: one child; a two-stage `_pipe` with both stages on `TTY` fd 2; a background writer alongside |
| H-S10 | after an unrecovered ABEND in full-screen mode TSO returns to a usable line-mode screen (READY, `TIME` answers) | S-15: `_abendx` in full screen |

**Host tests of the slot and hangup (R210-6, R210-7, phase 2, required):** a zero-byte Ctrl-D record (`¢d`) published and read as 0, then the pending newline read without the slot; `¢d¢` read as 0 with no newline after; `abc¢d` read as `abc` then the newline; a second line refused (NOT ACCEPTED) while a zero-byte record is FULL, so it is never overwritten; a FULL zero-byte record discarded at its generation's end and never read by the next generation; foreground and background output-only writers blocked on a full ring when `hangup` is set: each wakes once, gets `EIO` (or its partial count, then `EIO`), and no ECB is POSTed after the reap; a writer stopped between its clear and its WAIT sees `hangup` and does not WAIT.

**Host tests of the channel (phase 2, required):** concurrent foreground and background writers into their own rings with the owner draining; fd 1 and fd 2 of one child in program order; a full ring blocking its writer until a drain; one affected call per process per interrupt (`EINTR`, or a short count after a partial write), cleared by its own I/O; a stale typeahead line discarded when its generation ends and not read by the next job; a background reader refused (`NULL` fd 0); a second `TTY` fd 0 in one generation refused; hangup giving `EIO` to a blocked reader and a blocked writer; drain of a FORCED ring with no POST; every ECB POSTed only by its documented poster (counted in the seam).

**Guest tests of entry and leave (R210-5):** S-10 `exit` from full screen, then a TSO command (`TIME`) answers in line mode; S-11 QUIT; S-12 a seam fails each entry step E1–E5 in turn: line-mode prompt, and TSO usable after `exit`; S-13 a caught ABEND (`_abend`) in full screen: line mode, usable; S-14 a seam fails L2, L3 or L4: the message of L6 appears and the later steps still run; S-15 as H-S10.

Acceptance (card): probe G-CP recorded and F2 decided before code-page-dependent code; input line at the bottom runs commands; every provided PF key; RUNNING/INPUT follows a foreground child; a child's `read(0)`/`write(1)` reach the screen; attention as designed; line-mode fallback (`LINEMODE`); OSE-203, OSE-204, OSE-208 and M1 suites still pass.

## Decisions for the human

- **F1 interrupt:** (a) interrupt flag per foreground process with a `TTY` fd → one `EINTR` each (refined by the human 2026-12-14, R210-11: one affected call, `EINTR` or a short count after a partial write), a second interrupt offers a forced end of the foreground job (recommended); (b) force at once; (c) not provided, byte passed through.
- **F2 code page:** open until probe G-CP (§11): (a) IBM-1047, no conversion; (b) CP037, no conversion; (c) a conversion table at the screen boundary as OMVS `CONVERT`. No recommendation before the probe.
- **F3 TSO key:** not provided in phase 2 (recommended); or a separate card for running TSO commands from the shell.
- **F4 LINES:** default 4 output areas, range 25–3000, refused if it would leave less than the spawn floor plus 1 MiB (recommended).
- **F5 HELP:** (a) a one-panel key and subcommand summary (recommended); (b) not provided.

## Not settled here

- The exact placement of blank lines around the input line (cosmetic, phase 2).
- `T_quiet`, `T_draw` and `T_poll`: proposed values, set by S-6/S-7 measurements. As built: 2 s, 0.5 s, 100 ms; `T_poll` checked against H-S6 (R210-12, §17 B-16).
- The full appendix D table: copied into the phase 2 host test from ZOS-UG appendix D.
- Interaction with OSE-209 pipelines: settled in §15 (phase 2, 2026-12-13).

## 15. OSE-209 as merged (phase 2 reconciliation, 2026-12-13)

OSE-209 merged as `400d229` (phase 2 VERIFIED r7 `c03196c`). This section checks §3, §6 and §7 against its code and its design note (`docs/research/2026-12-13-foreground-pipelines-design.md`, "OSE-209 §n"); it is the "Not settled here" item for OSE-209. Line numbers are at `400d229`.

| # | OSE-209 fact | Evidence | Consequence here |
|---|---|---|---|
| J-1 | Every typed external command without `&` is a foreground job; a simple command is a one-stage job spawned with fds 0–2 from the shell (P1 (a)). M1's on-task `ext_run` is no longer used by the shell. | `src/omvs/omvs.c` `run_line`, `run_job`; OSE-209 card "Human decision" | Every foreground command reaches the screen through the channel (§7); no typed command calls TGET/TPUT on the shell's task under the screen. The P-7 gap OSE-209 found is closed. |
| J-2 | Stage *k* of *n* gets fds `{k>0 ? pipe : 0, k==n−1 ? 1 : pipe, 2}`: **every stage has the terminal as fd 2**; only stage 0 has fd 0 from the terminal, only the last has fd 1. | `omvs.c:918-920` | Every foreground stage gets an attachment (fd 2 is `TTY`), so F1's interrupt reaches **every** stage of a shell-formed job. The narrower promise of §6 (all-pipe stages get none) applies only to programs that a future caller spawns with three pipe fds; no shell path does. At most one `TTY` fd 0 per generation holds by construction (stage 0 only). |
| J-3 | A job is the list of its pids (`g_job.pid[]`, at most 5); the shell waits with `ose_wset(pids, n, …)`, which reaps only those pids, with `PR_WNOHANG` available; background children are left for `wait`. | `omvs.c:946-947, 986`; `src/process/process.h` `ose_wset` | One OSE-209 job = one generation (§7 step 1). The RUNNING loop's step 4 (§3) is `ose_wset(job, n, …, PR_WNOHANG)`: it never WAITs, as R210-4 requires. Generation step 4 runs when `ose_wset` has reaped the job's last pid. |
| J-4 | After a refused stage, the shell polls the started stages for `T_end` = 5 s, then ends only them with `ose_endset` (checked ownership set; approved OSE-204 extension). | `omvs.c:946-968`; OSE-209 §4 | F1's second-interrupt forced end uses the same `ose_endset(job pids)`, never `ose_end_all` (§6 updated). In full screen the `T_end` poll becomes iterations of the RUNNING loop (same 100 ms tick, `T_poll`), so the screen keeps draining rings during it. |
| J-5 | In line mode, attention during a job is absorbed (`omvs: attention during wait ignored`); a stage in a terminal `read` gets `EINTR` through OSE-208. OSE-209 recorded that stage lines written after the attention may be lost before the next prompt (run `20261213T161935Z-38034`). | `omvs.c:1159`; `docs/compatibility.md` Attention row | Unchanged in line mode (§9). In full screen, attention is TGET RC 8 in the RUNNING loop (H-S3) and becomes F1; output is never lost there, because it stays in the rings until drained. |
| J-6 | Pipes: 4 shell pipes, the room check before each spawn (512 KiB), the job's limit of 5 stages; residue per forced end 280 KiB total / 488 KiB largest block (budget, revised R209-4; 488 by human decision 2026-12-14). | `run_job` checks; budget §2/§3 | Rings are a separate table of 8 (one per process slot, §7), not counted against the 4 pipes. A five-stage job uses 5 rings and 5 attachments, about 21 KiB, within §8's 33 KiB for 8. |
| J-7 | Background `cmd &` gets fds `{NULL, 1, 2}`. | `omvs.c:573` | Generation 0, `TTY` fds 1–2 with a ring, no input, no interrupt (§7 step 2), as designed. |

No change to OSE-209's job rules is needed, and OSE-210 does not widen its interrupt beyond §6. One consequence is stated for review: while the shell is in INPUT because the job was quiet for `T_quiet`, the end of that job is noticed only when the TGET returns (a key, Refresh, Clear, PA2 or PA3), as z/OS OMVS behaves in INPUT state (ZOS-UG p.14, X-9).

## 16. Line-mode output of children under the screen (phase 2, 2026-12-14)

**Finding.** Two paths write to the terminal without libose and so bypass the channel of §7:
- libc370 stdio: in TSO foreground, `stdout` is a dynamically allocated TERM DD (`@@fpstar.c:35-48, 109-112`), and its flush issues `TPUT` with WAIT,HOLD for each line itself (`@@fflush.c:76-87, 271-301`, `tso_putline`; libc370 `fcde4e88`). No hook lets libose take that stream over without changing libc370 (a dependency change).
- A program's own TPUT (OSE's test programs ABENDT, ENVT, PROCT, PIPET through `omvsterm.c` `term_put`).

**Decision (the human, 2026-12-14): channel and reshow limit.**
- The channel of §7 carries libose fds 0–2 (`read`, `write`) of every child, as designed.
- A line-mode TPUT from a child while the shell is in full-screen mode is a **documented limit**: TSO shows it outside the shell's screen. **Hypothesis H-S11:** TSO breaks into the full screen to show the line and, at the next keyboard input, the shell's TGET receives the reshow AID (X'6E', as BREXX handles it, X-5); the shell then redraws with Erase/Write (§4, PA2). Those lines are not in the scrollback. Guest test S-16: a child that writes one line with `write(1)` and one with libc370 `printf`, in full screen; the transcript shows where each appears, and that the screen is whole after the reshow.
- OSE's own test programs that the full-screen tests use write their output with `write(1)`/`write(2)` (libose); line-mode tests keep their current output. `src/utils/hello` is not changed without asking.
- `docs/compatibility.md` states the limit: under the full-screen shell, a program's terminal output reaches the screen in order only through `write(1)`/`write(2)`; libc370 stdio output appears as TSO line-mode output.
- A later change (an upstream libc370 hook for terminal `stdout`) would remove the limit; it is not part of OSE-210.

## 17. Phase 2 step 4 as built (2026-12-14)

`src/omvs/omvs.c` (the block after `tod_us()`) implements §2–§10 on the screen model (`omvsscr.c`), the full-screen calls (`omvsfs.c`) and the channel (`osetty.c`, `prspawn.c` `ose_t*`). Each point below where the build differs from or settles the text above is listed for review.

| # | Point | As built | Reason |
|---|---|---|---|
| B-1 | Attention (§6, H-S3) | Under `STTMPMD ON,KEYS=ALL` (R1 X'C0000000', H-S12) PA1 arrives as a 1-byte TGET ASIS record with the AID X'6C' (run `20261214T105026Z-1922`), not as TGET RC 8. F1 is driven by that record and by escape + `c`/`v` alone. RC 8 is still treated as attention if it ever comes. | H-S12 measured; KEYS=NO kept Clear from the program (card, step 3) |
| B-2 | The shell's own output (§7 "Shell's own output") | `omvsterm.c` gets `term_hook`: while the screen is on, `term_put` (and so `say()` and every built-in's `cmd_out`) puts the line into the scrollback; `term_tput` is the raw TPUT. **`omvsterm.c` is not in §12's file list**: a deviation, needed because the built-ins write through `term_put`. | one hook instead of changing every built-in |
| B-3 | Entry order (§9a) | Full screen is entered before any line-mode output; the banner and start-operand warnings go to the scrollback. With `_nostax` the shell ends before entry, in line mode. | a line-mode TPUT before full screen left TSO's `***` hold (run `20261214T053513Z-64123`) |
| B-4 | The shell's own command line (§5) | Taken as typed, as in line mode; escape conversion and D1 apply to lines given to a job. Escape + `c`/`v` alone or PA1 at the prompt gives a new prompt (line mode: PA1 at the prompt leaves the shell). | the shell has no use for control bytes; at the prompt nothing runs to interrupt (z/OS `sh` ignores SIGINT there) |
| B-5 | Empty Enter while a job runs (§4) | Published as an empty line only when the job's reader waits; otherwise it is Refresh. | an unread empty line would make the next typed line NOT ACCEPTED |
| B-6 | INPUT because the reader waits (§3) | Taken only 200 ms (`FS_T_READER`) after the last key or output, so that a record just published is consumed before the shell decides. | the reader clears `rwait` only after its wake |
| B-7 | MORE... (§3) | While rows are below the view (MORE..., or the user scrolled back) the shell does not drain the rings; writers wait on their full ring until a scroll key. A reap still drains the ended child's ring. | §3: "held back by back-pressure, not lost" |
| B-8 | Second interrupt (§6) | The question is the top message ("end the foreground command (pids …)? Type y and press Enter"); `y` alone in the input line ends the job with `ose_endset`; any other line cancels the question and is handled as usual. Status after a confirmed end: 130. | §6 says "on the input line"; the input field is where the answer is typed |
| B-9 | `wait` (§3) | Runs the same RUNNING/INPUT loop over `ose_waitpid(…, PR_WNOHANG)`; PA1 or escape + `c` ends the wait (`omvs: wait: interrupted`, status 130); a line typed during `wait` is NOT ACCEPTED (no job reads). | no generation during `wait` (background children have generation 0) |
| B-10 | QUIT (§10) | At the prompt as `exit` (the running-processes warning included); while a job runs: a message, nothing else. | z/OS QUIT would end the processes; OSE's forced end is F1's explicit second step |
| B-11 | HELP (F5 (a)) | PF1 writes a one-panel key and subcommand summary into the output area. | the screen model has one output area |
| B-12 | Echo | Lines entered (shell commands and lines given to a job) are echoed into the output area, unless HIDE. | z/OS OMVS shows the input in the output area |
| B-13 | Test hooks | `_FSFAIL(k)` operand (entry seams; 9 = E2), `_fsfail K`, `_fsstat`, `_tput text`, `_fsabendx` (S-15: ABEND U3909 with the screen on and no recovery). | S-12, S-14, S-15, S-16 |
| B-14 | Test programs (§16) | TTYT/TTYR write their reports to fd 2 with `write` when fd 2 is a TTY descriptor (`ottf_is`); line-mode tests are unchanged. `src/utils/hello` is not changed. | §16 |
| B-15 | Existing guest suites (§9) | The shared driver `tests/guest/omvs/omvs_guest.py` `call()` starts OMVS and OMVST with the operand `LINEMODE`. | they drive a line-mode shell |
| B-16 | Waiting for children (§3, R210-4); H-S13 | (1) `fs_wait` never issues TGET WAIT, in INPUT too: TGET NOWAIT, `PR_WNOHANG` and `usleep(100 ms)` throughout; INPUT changes only the status. With TGET WAIT in INPUT, `wait` for a background child silent past 2 s would have blocked until a key (found by reading the code; not isolated on the guest). (2) The RUNNING draw is made only once a reap finds something still running, so a child that has already ended costs no draw. (3) TPUT FULLSCR uses X'07' (CONTROL+ASIS+BREAKIN). | **Open (H-S13):** twice, after `wait`, several full-screen writes within about 3 ms followed by the prompt's TGET WAIT showed only the first: runs `20261214T122955Z-2297` (NOBREAK) and `20261214T133100Z-7747` (BREAKIN). The shell was at its prompt (the next typed line ran). Back-to-back writes 0–1000 ms apart all arrived in `_drawtest` (run `20261214T131757Z-7444`), and the cause is not identified. (2) removes two of the three writes in that path; runs `20261214T135301Z-12892`, `20261214T140027Z-13038`, `20261214T141001Z-13255` did not show it. A silent, timed step log (`_wlog`, test build) is kept for the next occurrence. NOBREAK was not measured again. **Recovery (R210-9, human decision 2026-12-14):** when a draw follows the previous one within 50 ms (`FS_T_BURST`), one recovery write follows 0.5 s (`FS_T_SETTLE`) after the last draw: `osc_settle`, a 3270 Write with WCC X'C2' (no MDT reset, no cursor order) that rewrites every output row and the status field from the model and does not address the input field, so text being typed is kept; at its prompt the shell polls (TGET NOWAIT) until it is sent, then waits. Host test `test_settle`; guest check `r9_settle` (session g). The cause stays unknown; the model never loses data, and PF10, Clear, PA2 or Enter also redraw. |
