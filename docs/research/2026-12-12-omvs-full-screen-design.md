# OMVS-style full-screen terminal (OSE-210 phase 1)

- **Task:** OSE-210, phase 1: design only, no code. Phase 2 (code, host and guest tests) starts only after an independent high review and the human's approval, and after OSE-208 and OSE-209 merge.
- **Scope:** the shell's own TSO session, PM-C as accepted in ADR 0015, **single-user lab only**. No authorized code, no change to the shell's STAX exit (`CVTBRET`), no terminal call inside an SVC 244 window. One session per TSO address space.
- **Inputs:** OSE-210 card; spec §3.3, §3.5, §5 (M4 row); ADRs 0012–0015; the OSE-208 note `docs/research/2026-12-12-libose-terminal-descriptors-design.md` ("OSE-208 §n") and its phase 2 code (`src/libose/osetfd.[ch]`, `osetfdw.c`, commit `d5cd15d` on `task/OSE-208-libose-terminal-descriptors`, not yet reviewed); the OSE-204 note `docs/research/2026-12-10-bounded-pipe-design.md` ("OSE-204 §n"); the OSE-205 budget `docs/research/2026-12-11-m2-comparison-and-storage-budget.md` ("budget §n"); the TSO terminal audit `docs/research/2026-11-26-tso-terminal-audit.md` ("audit A-n"); `src/omvs/omvs.c`, `omvsterm.c`.
- **Pins:** BREXX/370 `5aabe493` (`fss/fss.c`, `fss/fss.h`, `src/rxtso.c`; BSD-style licence, Tommy Sprinkle 2012–2013, `fss.c:1-5`); maclib370 `e85286a7` (`TGET.macro`, `TPUT.macro`, `STIMER.macro`, `WAIT.macro`); libc370 `fcde4e88`.
- **z/OS references (alignment rule of 2026-12-12: "align with posix and z/os Unix as closely as possible"):**
  - **ZOS-CMD:** z/OS 3.1.0 UNIX System Services Command Reference, "OMVS - Invoke the z/OS shell", https://www.ibm.com/docs/en/zos/3.1.0?topic=commands-omvs-invoke-zos-shell, live page read 2026-12-12 (HTTP 200). Its table of conversion tables did not survive text extraction.
  - **ZOS-UG:** z/OS 3.1 UNIX System Services User's Guide, SA23-2279 (`bpxa400_v3r1.pdf`, https://www.ibm.com/docs/en/SSLTBW_3.1.0/pdf/bpxa400_v3r1.pdf), chapter 2 "OMVS, a 3270 terminal interface to the z/OS shell" (printed pages 11–46) and appendix D (escape sequences), read 2026-12-12 with `pdftotext`. Pages cited are printed pages.
- **Labels:** **documented** (a pinned or cited source says it), **observed** (an OSE run measured it, with its run id), **hypothesis** (neither; the phase 2 test that settles it is named in §14). Nothing in this note is observed by OSE in full-screen mode yet.
- **Not available:** the IBM TSO/VTAM programming manual for MVS 3.8 (STFSMODE, STTMPMD, TPUT FULLSCR, TGET ASIS semantics) and the 3270 Data Stream Programmer's Reference. The full-screen calls are taken from the pinned macros and from BREXX FSS, a working unauthorized program on the same system (audit A-3 E-1, E-2).

## Summary of the design

1. **The shell owns the screen.** At start, if the terminal is a 3270 that supports it, the shell enters full-screen mode (GTTERM, STFSMODE ON, STTMPMD ON, as BREXX FSS does) and draws the z/OS OMVS screen: output area, the `===>` input line at the bottom, the status indicator, `ESC=¢` and the PF key lines (§2). Otherwise it stays in today's line mode (§9).
2. **Children never call TGET/TPUT under the screen.** A child's terminal fds reach the screen through one **terminal channel** object per session, a pseudo-terminal-like pair (§7) with a new descriptor-map kind `TTY` (`isatty` 1). Input line discipline (escape conversion and OSE-208 D1 Ctrl-D) runs once, in the screen owner.
3. **RUNNING and INPUT as on z/OS.** TSO/VTAM cannot wait for the keyboard and for output at the same time (ZOS-UG p.14). So the shell alternates: while a foreground command runs it polls (TGET ASIS NOWAIT plus a short timed wait on the channel) and shows output (RUNNING); when no command runs, or the foreground child reads its terminal, or output has been quiet for a while, it issues TGET ASIS WAIT (INPUT) and later output waits in the channel until Enter or Refresh (§3).
4. **PF keys** follow the z/OS defaults PF1–PF12 repeated on PF13–PF24. Provided: SubCmd, Return, Top, Bottom, BackScr, Scroll, Refresh, FwdRetr, Retrieve, and as optional functions HalfScr, Control, Hide/NoHide, PFShow/NoPFShow, Alarm/NoAlarm, AutoScroll/NoAutoScroll, Quit. Not provided, with reasons: Help (phase 2 minimum is a one-panel summary or "not provided", decision F5), TSO (§10), NextSess, PrevSess, Open (one session), Echo/NoEcho (no termios) (§4).
5. **Escape character:** default `¢` (X'4A'), up to 8 escape characters, conversion of escape + letter to the control character per ZOS-UG appendix D; OSE-208 D1 (Ctrl-D, final escape) unchanged (§5).
6. **Interrupt without signals:** `¢c`, `¢v` and attention (PA1) set an interrupt flag on the channel; the foreground child's next channel `read` or `write` returns `EINTR` once. Forcing the child to end stays a separate, explicit act (decision F1, §6).
7. **Storage:** one channel object of about 4.4 KiB, a scrollback of `LINES` lines (default 4 screens, range 25–3000 as on z/OS) at most about 240 KiB at 3000 × 80, and two screen buffers of about 4 KiB each for a model 2. The default costs under 20 KiB, against 7372 KiB free (§8).
8. **Code page:** OSE uses IBM-1047 as z/OS UNIX does; the screen owner does not translate bytes; it substitutes a visible character for bytes that would be 3270 orders on the screen, and only on the screen (decision F2, §11).

## 1. What exists today

| # | Fact | Evidence | Label |
|---|---|---|---|
| X-1 | The shell reads lines with TGET EDIT,WAIT and writes with TPUT EDIT,WAIT, 255-byte lines. Attention ends a shell TGET with RC 8 (STAX exit `CVTBRET`). | `src/omvs/omvsterm.c`; OSE-208 §1 E-5, E-7 (OSE-101 runs `20261209T224140Z-131`, `20261209T225632Z-987`) | observed |
| X-2 | OSE-208 phase 2 gives a `TERM` fd 0 TGET EDIT lines with the D1 Ctrl-D rule and fds 1–2 line-buffered TPUT EDIT,WAIT,HOLD, through an ops table `OTFD_ENV {tget, tput}`. A background child gets a `NULL` fd 0 (kind 3, eye `OSEFDM02`). | `src/libose/osetfd.h`, `osetfd.c`, `osetfdw.c` at `d5cd15d`; OSE-208 decisions D1, D2 | documented (host tests only; guest run pending) |
| X-3 | BREXX FSS opens full screen with GTTERM (SVC 94 code 17), then STFSMODE ON (SVC 94, R0 X'12000000', R1 X'C0000000') and STTMPMD ON (R0 X'14000000', R1 X'80000000'); closes with both OFF (R1 0). | `brexx370:fss/fss.c:398-450, 526`; `src/rxtso.c:82-111, 209` | documented |
| X-4 | BREXX writes with TPUT FULLSCR (long parameter list, ASID 0, flags X'03' = CONTROL+ASIS), reads with TGET ASIS (R1 X'81'\|buffer) and TGET ASIS NOWAIT (R1 X'91'\|buffer). For NOWAIT, R15 4 with an untouched buffer means no input. | `brexx370:src/rxtso.c:130-200`; `TPUT.macro:95-104` (FULLSCR = CONTROL + ASIS) ; `TGET.macro:64, 75` | documented |
| X-5 | BREXX's screen: Write X'F1' or Erase/Write Alternate X'7E', WCC, SBA X'11', Start Field X'1D', Insert Cursor X'13'. Reshow AID X'6E' makes it rewrite the screen. For a timed read it polls TGET NOWAIT with a sleep between polls. | `brexx370:fss/fss.c:1196-1211, 1265-1304` | documented |
| X-6 | 3270 AIDs as BREXX defines them: Enter X'7D', PF1–9 X'F1'–X'F9', PF10–12 X'7A'–X'7C', PF13–21 X'C1'–X'C9', PF22–24 X'4A'–X'4C', Clear X'6D', reshow (PA2) X'6E'. PA1 and PA3 are not defined there. | `brexx370:fss/fss.h:59-85` | documented |
| X-7 | BREXX runs unauthorized and uses these calls. | audit A-3 E-2 (`brexx370:mbt.toml:60-62, 146`) | documented |
| X-8 | `ose_waitpid` waits with `WAIT ECBLIST=` through libc370 `ecb_waitlist`; libc370 declares `usleep`. | `src/process/prspawn.c:19-20, 40`; `src/libose/include/unistd.h:4` | documented |
| X-9 | z/OS OMVS: "TSO/VTAM provides no way to wait for keyboard input and TTY output at the same time under TSO". In INPUT state the shell "will not send any more output to the display screen" until Refresh, Clear, PA2 or PA3. | ZOS-UG p.14, p.20 | documented |
| X-10 | cc370 compiles `[` `]` to code points that a cp037 3270 shows as `Ý` `¨`. | `tasks/OSE-101-omvs-shell-skeleton.md:112` | observed |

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

**INPUT** (z/OS: "ready for input and will not send any more output"): TGET ASIS,WAIT. The shell enters INPUT when:
- no foreground command runs (the shell shows its prompt), or
- the foreground child is blocked reading its terminal (the channel's "reader waiting" flag, §7), or
- the foreground child has written nothing for `T_quiet` (proposed 2 s; z/OS says only "after a short time", ZOS-UG p.14; tunable in phase 2).

**RUNNING**: a loop of
1. move all bytes from the channel's output ring into the scrollback;
2. redraw if the visible area changed, at most once per `T_draw` (proposed 0.5 s) or at once when a screen of new output is pending;
3. TGET ASIS,NOWAIT: if a key arrived, handle it (§4); RC 8 (attention) is handled as in §6;
4. wait on `ECBLIST` {channel output ECB, foreground child end-of-task ECB} with a timeout. The timeout comes from a timer: STIMER REAL with an exit that POSTs a third ECB is the preferred form (hypothesis H-S6; `STIMER.macro` allows `REAL` with an exit); the fallback is `usleep` slices as BREXX does (X-5). Poll interval proposed 100 ms; its CPU cost is measured (§14).

A child's output while the shell is in INPUT stays in the channel ring; when the ring is full the child's `write` blocks, as a pipe writer does (OSE-204 §3). This is z/OS behaviour (output "storing it in a buffer", ZOS-UG p.14). Enter, Refresh, Clear, PA2 or PA3 ends the TGET, and the shell drains the ring and returns to RUNNING if a foreground command is still running.

**MORE...:** when more than one output area of new output arrived since the user last pressed a key, the shell stops at a full screen and shows `MORE...`; Scroll, HalfScr, Bottom or Clear advance (ZOS-UG p.20). With AUTOSCROLL (default) the stop applies only to output newer than the last key; with NOAUTOSCROLL the output area does not move until a scroll key. The channel still fills meanwhile, so a fast writer is held back by back-pressure, not lost.

**NOT ACCEPTED:** input typed while the foreground child has an unread input line already in the channel (one-line slot, §7) is not accepted; the line stays in the input field and the status says `NOT ACCEPTED` (ZOS-UG p.21).

**Typeahead:** Enter during RUNNING passes the line to the channel's input slot if it is empty, as z/OS lets the user type to a running application; the shell's own command line is read only when no foreground command runs.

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

- **Default:** `¢` (X'4A' in IBM-037 and IBM-1047), the z/OS default for the null conversion table (ZOS-UG p.29: "if you do not use the default ¢"; ZOS-CMD: the default "depends on the character conversion table").
- **ESCAPE('…'):** up to 8 escape characters at start (ZOS-CMD), printable EBCDIC only, single-byte. Each one starts a two-character sequence. `ESC=` on the PF line shows them.
- **Conversion (ZOS-UG appendix D):** escape + a letter `a`–`z` or `A`–`Z` → Ctrl-A … Ctrl-Z as the EBCDIC control character of the 1047 table (for example `¢c` ETX X'03', `¢i` HT X'05', `¢j` the newline X'15'); `¢@` and `¢0` → NUL X'00'; `¢(` → `[`, `¢)` → `]` in 1047; the remaining appendix D forms (`¢[`, `¢\`, `¢]`, `¢^`, `¢_` and so on) are tabled in phase 2 from appendix D. An escape character followed by a character not in the table is passed through unchanged (z/OS: hypothesis; ZOS-UG does not say; H-S8 is a z/OS-free host test of OSE's rule only).
- **Two escape characters** (`¢¢`) give one literal escape character.
- **Ctrl-D and the final escape:** OSE-208 D1 unchanged: (1) a final escape character is removed and means "no newline"; (2) a remaining final escape + `d`/`D` is removed and means Ctrl-D; (3) X'15' is appended unless (1) applied. Conversion of escape sequences elsewhere in the line runs after these three steps on what remains.
- **CONTROL key:** the whole input field is taken as escaped characters and no newline is appended (ZOS-UG Table 1; ZOS-CMD).
- **Where:** in the screen owner, once per input line, before the line goes into the channel. The line-mode path (§9) keeps OSE-208's D1-only rule until a later card widens it; the difference is stated in the user help.

## 6. Interrupt and attention without signals

z/OS: `¢c` (Ctrl-C) or `¢v` "interrupt a command" (ZOS-UG p.19, p.28); the z/OS shell then sends SIGINT. OSE has no signals (card non-goal) and keeps the STAX exit `CVTBRET`.

**Proposal (decision F1, recommended option a):**
- (a) **Interrupt flag.** `¢c` or `¢v` alone on an input line, or attention (PA1) while the shell is in TGET (RC 8, X-1), sets the channel's interrupt flag and wakes the foreground child if it waits on the channel. The child's next channel `read` or `write` returns `-1`/`EINTR` once and clears the flag, as OSE-208 does for attention in TGET (OSE-208 §4). The status line says `INTERRUPT SENT`. A program that does no terminal I/O does not see it.
- A **second** interrupt within 5 s while the same child still runs asks "end process N? (y)" on the input line; `y` ends it as the existing `exit`-twice path does (S13E, `src/omvs/omvs.c:345`). This is the only forced end; it costs the measured residue (budget §2: up to 436 KiB largest block per forced child), so it is never automatic.
- (b) Alternative: `¢c` forces the child at once. Rejected as default: each forced end loses storage until LOGOFF (budget §3, about 15 forced ends to the spawn floor).
- (c) Alternative: interrupt not provided in phase 2; `¢c` is passed to the child as the byte X'03'. Simplest, least z/OS-like.

Attention while the shell is in RUNNING (no TGET outstanding): attention stays pending and the next TGET NOWAIT returns RC 8 (X-1 shows this for TGET WAIT; for NOWAIT it is hypothesis H-S3).

## 7. How processes reach the screen: the terminal channel

**Object.** One per session, created by the shell when it enters full-screen mode, in the shell's subpool 0 as the OSE-204 pipe objects are:

| Part | Size | Content |
|---|---|---|
| Header | 64 bytes | eye `OSETTY01`, lock word (CS, as OSE-204 §2), output ECB (owner waits), input ECB (reader waits), flags: reader waiting, interrupt, hangup (shell leaving full screen), writer/reader reference counts |
| Input slot | 4 + 256 bytes | one converted line: length, flags (Ctrl-D mark, no-newline), bytes |
| Output ring | 4096 bytes | the OSE-204 ring code reused unchanged (OSE-204 §2) |

About **4.4 KiB**. One slot, not a queue: canonical input is one line at a time and the owner refuses further input (NOT ACCEPTED, §3) until the child has read it.

**Descriptor map.** A new kind `TTY` (4) with the channel's address, valid only under a new eye `OSEFDM03` (the OSE-208 pattern: older readers refuse a map with a kind they do not know). The shell writes `TTY` where it writes `TERM` today; `NULL` (fd 0 of a background child, D2) is unchanged; pipes are unchanged. Background children get `TTY` for fds 1–2, as on z/OS background jobs write to the terminal.

**libose.** `TTY` fds use a channel implementation beside OSE-208's: `read` takes the slot's bytes (the Ctrl-D mark gives the D1 result: 0 with nothing before it, then the pending newline), `write` appends to the ring (blocking when full), `isatty` 1, `fstat` `S_IFCHR`, `lseek` `ESPIPE`, `EINTR` as §6, and `EIO` after hangup. D1 is not applied again: the owner already applied it. This replaces, under a screen owner, the TGET/TPUT ops of OSE-208 (OSE-208 "Forward compatibility"); the `TERM` kind and its TGET/TPUT path remain for line mode (§9).

**Shell's own output.** Built-ins, prompts and messages go straight into the scrollback, not through the channel; ordering against children's output is by arrival in the owner, which is the order the owner drains the ring.

**Cleanup.** When the shell leaves full-screen mode (exit, QUIT, fallback after an error), it sets hangup and posts both ECBs; children then get `EIO` on the channel and are reaped by the existing paths (OSE-203). The object is freed only when no child holds a reference, as OSE-204 frees pipes.

## 8. Storage

| Item | Size | Note |
|---|---|---|
| Channel | 4.4 KiB | one per session |
| Two screen buffers (out, in) | 2 × (R × C × 2) for 3270 orders: about 7.5 KiB for 24 × 80, about 13 KiB for 43 × 80 | as BREXX sizes them, `fss.c:439` |
| Scrollback | `LINES` × average line length; default 4 output areas = 80 lines on 24 × 80, at most 80 × 80 = 6.4 KiB; at 3000 lines up to 3000 × C | ZOS-CMD: 25–3000, default "roughly four screens"; lines stored as length + bytes in one block |
| Retrieve stack | 20 × 256 = 5 KiB | |

Default total under **25 KiB**; with `LINES(3000)` on 80 columns about **260 KiB**. Against the budget (7372 KiB free at shell start; spawn needs a contiguous 512 KiB, budget §3), the default is negligible; the maximum is not, so phase 2 allocates the scrollback once at start and refuses a `LINES` value whose block does not leave the 512 KiB spawn floor plus 1 MiB free (proposed margin; the escalation trigger "storage exceeds the budget" is not reached by the default).

## 9. Line mode stays

The shell stays in today's line mode (OSE-208 terminal descriptors, `TERM` kind) when:
- GTTERM returns RC ≠ 0 or a screen smaller than 24 × 80 (hypothesis H-S1 settles what a non-3270 terminal returns);
- STFSMODE or the first full-screen TPUT fails;
- the shell is CALLed with the parameter `LINEMODE` (for tests and for users who want it);
- in batch (no terminal; unchanged from OSE-208).

The existing s3270 guest harness keeps working in line mode; the new full-screen tests drive s3270 in full screen (`String`, `Enter`, `PF(n)`, `PA(n)`, `Clear`, `Ascii`).

## 10. TSO key and subcommand mode

- **TSO (PF6): not provided** in phase 2. On z/OS it suspends the shell for TSO/E command mode. OSE runs as a CALLed program; to run TSO commands it would have to attach a command processor with a CPPL and give it the terminal in line mode. That is a design of its own (a later card if wanted). The key says "TSO: not provided; exit the shell to use TSO".
- **SUBCOMMAND mode: provided** with these subcommands, the z/OS names: `RETURN`, `QUIT` (= `exit`), `QUITALL` (= `QUIT`), `HIDE`, `NOHIDE`, `PFSHOW`/`PF`, `NOPFSHOW`/`NOPF`, `ALARM`, `NOALARM`, `AUTOSCROLL`, `NOAUTOSCROLL`, `TOP`, `BOTTOM`, `SCROLL`, `BACKSCR`, `HALFSCR`, `REFRESH`, `RETRIEVE`, `FWDRETR`, `HELP` (per F5). The status shows `SUBCOMMAND`. Unknown subcommands give an error at the top of the output area with a separator line (ZOS-UG p.14).
- **Start operands** in the CALL parameter, z/OS spelling: `ESCAPE('…')`, `LINES(n)`, `PFn(function)`, `PFSHOW`/`NOPFSHOW`, `ALARM`/`NOALARM`, `AUTOSCROLL`/`NOAUTOSCROLL`, plus OSE's `LINEMODE`. The existing test parameters (`_nostax`) keep working.

## 11. Code page

- **Decision F2 (recommended):** OSE's guest code page is **IBM-1047**, the z/OS UNIX code page, which is also what cc370 produces for `[` `]` (X-10 is consistent with this: X'AD'/X'BD' are `[`/`]` in 1047 and `Ý`/`¨` in 037). The 3270 emulator is set to 1047 (s3270 `-codepage 1047`; documented in the user setup). Spec §3.3 asks for a defined guest code page; this records it.
- **No translation** of bytes in the channel or the scrollback: a program's bytes stay exact (spec §3.3).
- **Display only:** before a TPUT FULLSCR, bytes below X'40' and X'FF' are shown as a substitute character (proposed `.`, X'4B'), because they would otherwise be 3270 orders (SBA X'11', SF X'1D', IC X'13' and others, X-5) and break the screen. Exceptions: X'15' ends the line, X'05' (tab) expands to the next multiple of 8 columns, X'2F' (BEL) rings the alarm if ALARM is set (ZOS-CMD default ALARM).
- If the human prefers 037 (F2 option b), the escape character and conversion table stay the same; only `[`/`]` and a few other points differ, and the cc370 output would need translation for display.

## 12. Where it goes (phase 2, if approved)

| File | Change |
|---|---|
| `src/omvs/omvsscr.[ch]` (new) | screen model: layout, scrollback, retrieve stack, status, PF dispatch, escape conversion, 3270 data stream build and inbound parse. Pure C, host-testable with no SVC. |
| `src/omvs/omvsfs.c` (new) | GTTERM, STFSMODE, STTMPMD, TPUT FULLSCR, TGET ASIS (WAIT/NOWAIT) behind an ops table, as `osetfdw.c` does for OSE-208. |
| `src/omvs/omvs.c` | start operands, full-screen/line-mode choice, RUNNING/INPUT loop, interrupt (F1), cleanup. |
| `src/ipc/osetty.[ch]` (new) | channel object (reusing the OSE-204 ring and lock). |
| `src/ipc/osepipe.[ch]`, `src/process/prspawn.c` | kind `TTY` 4 and eye `OSEFDM03`. |
| `src/libose/osefs.c`, new `osettyf.c` | `TTY` fds. |
| tests | host: screen model, escape table, PF dispatch, data stream bytes, channel; guest: §14. |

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
| H-S3 | attention during RUNNING (no TGET outstanding) makes the next TGET NOWAIT return RC 8 | S-3: PA1 while a child loops writing |
| H-S4 | the AIDs of X-6 arrive as the first inbound byte; PA3 arrives as X'6B'; PA1 arrives as attention, not as an AID | S-4: every PF key, Enter, Clear, PA2, PA3 |
| H-S5 | after Clear or PA2 the screen is blank and the shell's Erase/Write restores it | S-5 |
| H-S6 | STIMER REAL with an exit that POSTs an ECB works unauthorized from the shell's task (else the `usleep` fallback) | S-6, and CPU time of 60 s of RUNNING polling |
| H-S7 | a child's output reaches the screen in RUNNING within `T_draw`, and is held (not lost) in INPUT until Refresh | S-7 |
| H-S8 | escape conversion and D1 give the tabled bytes | host test, then S-8 with `ttyt hex` |
| H-S9 | interrupt (F1) gives the foreground child one `EINTR` | S-9 |

Acceptance (card): input line at the bottom runs commands; every provided PF key; RUNNING/INPUT follows a foreground child; a child's `read(0)`/`write(1)` reach the screen; attention as designed; line-mode fallback (`LINEMODE`); OSE-203, OSE-204, OSE-208 and M1 suites still pass.

## Decisions for the human

- **F1 interrupt:** (a) interrupt flag → one `EINTR`, a second interrupt offers a forced end (recommended); (b) force at once; (c) not provided, byte passed through.
- **F2 code page:** (a) IBM-1047, no translation, emulator set to 1047 (recommended); (b) IBM-037.
- **F3 TSO key:** not provided in phase 2 (recommended); or a separate card for running TSO commands from the shell.
- **F4 LINES:** default 4 output areas, range 25–3000, refused if it would leave less than the spawn floor plus 1 MiB (recommended).
- **F5 HELP:** (a) a one-panel key and subcommand summary (recommended); (b) not provided.

## Not settled here

- The exact placement of blank lines around the input line (cosmetic, phase 2).
- `T_quiet`, `T_draw` and the poll interval: proposed values, set by S-6/S-7 measurements.
- The full appendix D table: copied into the phase 2 host test from ZOS-UG appendix D.
- Interaction with OSE-209 pipelines: the foreground job is the last stage's process group in OSE-209's terms; the interrupt goes to every stage whose fd 0 or fd 1 is the channel. To be confirmed against OSE-209's reviewed design.
