# OSE-210 — OMVS-style full-screen terminal: output area, input line at the bottom, PF keys
Status: CLAIMED (phase 2, 2026-12-13: phase 1 VERIFIED r3 `d2fa9a7`; phase 2 approved by the human with F1 (a), F3 not provided, F4 as recommended, F5 (a); F2 after probe G-CP; OSE-208 merged as `9380717`, OSE-209 merged as `400d229`; released by the human 2026-12-13)
Milestone: post-M2 functionality track (ADR 0014), delivering the "terminal" part of spec §5's M4 row early on its own card; single-user lab
Dependencies: OSE-208 (terminal descriptors: the `TERM` ops boundary this card replaces under a screen owner); OSE-209 (foreground pipelines: the shell's foreground/background distinction drives the INPUT/RUNNING state); ADR 0013, 0014, 0015 (Accepted)
Owner: coordinator
Risk: medium-high (owns the 3270 screen; attention, TSO interplay and every child's terminal I/O pass through it; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-210-omvs-style-full-screen-terminal
Guest resources: lease required (see tasks/README.md)
Baseline commit: 2ead642 (OSE-208 phase 1 VERIFIED; branch rebased onto it 2026-12-12)

## Why here
The human asked (2026-12-12) for the z/OS OMVS screen: a command line at the bottom of the screen and the function keys, defined "at the most logical point", with OSE aligned with POSIX and z/OS UNIX as closely as possible.
- **Not earlier.** It needs the child terminal channel of OSE-208. It also needs the foreground job of OSE-209 for the INPUT/RUNNING state and for the PF keys that act on the foreground job.
- **Not later than the stream utilities' wider use.** On z/OS, OMVS owns the screen and processes reach it through a terminal device. Once OSE has a screen owner, a child that issues TGET/TPUT itself would write over the screen. OSE-208 keeps TGET/TPUT behind an ops table for that reason (OSE-208 design note, "Forward compatibility").
- **Phase 1 (design)** can start once OSE-208 phase 1 is reviewed. Phase 2 (code) waits for OSE-208 and OSE-209 to merge.

## Goal and non-goals
Goal: the shell runs in a full-screen session that looks and behaves like z/OS OMVS as far as MVS 3.8j allows. Two phases, each reviewed:
- **Phase 1 (design note, no code):**
  - **screen layout:** scrollable output area, the input line (or lines) at the bottom, the status indicator (INPUT / RUNNING, as OMVS shows them) and the PF key lines (OMVS `PFSHOW`, two lines at most);
  - **PF keys:** the z/OS defaults PF1 HELP, PF2 SUBCOMMAND, PF3 RETURN, PF4 TOP, PF5 BOTTOM, PF6 TSO, PF7 BACKSCR, PF8 SCROLL, PF9 NEXTSESS, PF10 REFRESH, PF11 FWDRETR, PF12 RETRIEVE, with PF13–24 repeating them. Each function is either mapped to OSE or stated as not provided (for example NEXTSESS with one session), with the reason;
  - **attention and interrupt:** PA1/attention, and the escape sequences for control characters (`¢c` Ctrl-C and the others) in line with z/OS, given that OSE has no signals (non-goal) and the shell's STAX exit stays `CVTBRET` unless the design names a reviewed change;
  - **escape character:** general conversion of the escape character followed by a letter into the control character; the default escape character for OSE's code page; a settable escape character (OMVS `ESCAPE`); a literal escape character. Ctrl-D and the final escape follow OSE-208 D1 unchanged;
  - **how processes reach the screen:** a pseudo-terminal-like channel between the screen owner (the shell's task) and each child's `TERM` fds, likely on the OSE-204 pipe object; the descriptor map kind for it, with `isatty` 1; how output is collected while the user is typing; the line-mode fallback;
  - **storage:** scrollback in lines (OMVS `LINES`, default about four screens), against the 24-bit budget of the OSE-205 note;
  - **line mode** stays available: for terminals that cannot run full screen, and for the s3270 guest harness if it needs it;
  - **TSO key (PF6) and SUBCOMMAND mode:** what is possible under MVS 3.8j TSO while children run;
  - **code page:** the 3270 code page and spec §3.3, including the `[`/`]` finding of OSE-101.
- **Phase 2 (only after review and the human's approval):** the implementation in `src/omvs/` (and in `src/libose/`, `src/ipc/` and `src/process/` where the design names them), with host and guest tests.

Non-goals: multiple sessions beyond what one TSO address space allows (NEXTSESS and OPEN may be "not provided"); signals and job control; termios beyond what the design names; a VT100 or ASCII terminal; remote terminals (spec "future remote terminal"); any change inside the SVC 244 window.

## Inputs and primary references
- z/OS 3.1.0, "OMVS - Invoke the z/OS shell" (z/OS UNIX System Services Command Reference): https://www.ibm.com/docs/en/zos/3.1.0?topic=commands-omvs-invoke-zos-shell. It was read once on 2026-12-12 through a text extraction. Phase 1 must read the live page and the z/OS UNIX User's Guide chapter on the OMVS interface (screen layout, RUNNING/INPUT, escape defaults per conversion table, Ctrl-C), and record their URLs.
- `docs/research/2026-11-26-tso-terminal-audit.md` A-1, A-3, A-5: STFSMODE, STTMPMD, GTTERM, TPUT FULLSCR, TGET ASIS; BREXX/370 FSS as the working unauthorized reference.
- The OSE-208 design note (`docs/research/2026-12-12-libose-terminal-descriptors-design.md`), `src/omvs/omvsterm.c`, the OSE-204 pipe design.
- Pinned maclib370 `e85286a7`, BREXX/370 `5aabe493`, libc370 `fcde4e88`; spec §3.3, §3.5, §5 (M4 row).

## Allowed files / interfaces
- Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/status.md` (this card's row), this card and `tasks/usage.jsonl`.
- Phase 2: what the reviewed design names.
- Nothing else without asking.

## Reuse check
Full evaluation at phase 1: this is a user-facing terminal and a screen format. R0 is `omvsterm.c` and OSE-208's terminal layer. Serious candidates include:
- BREXX/370 FSS (`fss/fss.c`, pinned): the 3270 data stream and the STFSMODE/STTMPMD/GTTERM sequence, which OSE could reuse or factor;
- any public 3270 screen-management code that fits ADR 0012 item 4.

## Acceptance tests (commands and expected outcomes)
1. The phase 1 note is reviewed and the human approves phase 2.
2. Host tests of the screen model pass: layout, scrolling, retrieve stack, escape conversion, PF key dispatch. Command: `python -I -m unittest discover -s tests/host -p "test_*.py"`, RC 0.
3. Guest tests, under a lease, driven by s3270:
   - the input line at the bottom accepts and runs commands;
   - every provided PF key does what the design says;
   - RUNNING/INPUT follows a foreground child;
   - a child's `read(0)`/`write(1)` reach the screen through the channel;
   - attention behaves as designed;
   - the line-mode fallback works.
4. The OSE-203, OSE-204, OSE-208 and M1 guest suites still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED.

## Escalation triggers
- Full screen needs authorized code, a change to the STAX exit, or a terminal call inside an SVC 244 window.
- MVS 3.8j TSO cannot keep the screen consistent while children write, with no safe design.
- The 24-bit storage cost of scrollback or the channel exceeds what the OSE-205 budget allows.

## Handoff
### Phase 1 — 2026-12-12 (coordinator)
- **Changed files:** `docs/research/2026-12-12-omvs-full-screen-design.md` (new), `docs/research/README.md`, `docs/status.md`, this card, `tasks/usage.jsonl`.
- **Sources read:** ZOS-CMD (OMVS command reference, z/OS 3.1.0, live page, read 2026-12-12: https://www.ibm.com/docs/en/zos/3.1.0?topic=commands-omvs-invoke-zos-shell); ZOS-UG (SA23-2279, `bpxa400_v3r1.pdf`, chapter 2 printed pages 11–46 and appendix D, https://www.ibm.com/docs/en/SSLTBW_3.1.0/pdf/bpxa400_v3r1.pdf); BREXX/370 `5aabe493` `fss/fss.c`, `fss/fss.h`, `src/rxtso.c`; maclib370 `TGET`, `TPUT`, `STIMER`, `WAIT`; audit A-1/A-3/A-5; OSE-205 budget; OSE-208 note and its phase 2 code (`d5cd15d`, not yet reviewed).
- **Commands run:** `python scripts/check_repo.py` and `git diff --check` (results in the commit message). The note is documentation only; no host test was added or needed in phase 1.
- **Tests not run:** no guest run; every full-screen statement is documented (BREXX, macros, IBM) or hypothesis H-S1..H-S9 with its named guest test. Nothing is observed in full-screen mode by OSE.
- **Decisions for the human:** F1 interrupt without signals (recommended: flag → one `EINTR`, second interrupt offers a forced end); F2 code page (recommended IBM-1047, no translation); F3 TSO key (recommended not provided); F4 LINES default and limit; F5 HELP. No ADR proposed: the design stays within ADR 0013–0015.
- **Dependencies noted:** the design relies on OSE-208 phase 2 as committed in `d5cd15d` (not yet reviewed or guest-tested) and on OSE-209's foreground job, whose reviewed design does not exist yet ("Not settled here").
- **Escalation triggers:** none reached: no authorized code, no STAX change, no SVC 244 window; default storage under 25 KiB.
- **Next action:** independent high review of the note; the human's decisions F1–F5.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Human decisions — 2026-12-13
- **Phase 2 approved** ("210 phase 2 approved").
- **F1 interrupt: (a).** An interrupt flag per foreground process with a `TTY` fd gives one `EINTR` each; a second interrupt offers a forced end of the foreground job.
- **F3 TSO key:** not provided in phase 2.
- **F4 LINES:** default 4 output areas, range 25–3000, refused if it would leave less than the spawn floor plus 1 MiB.
- **F5 HELP: (a).** A one-panel key and subcommand summary.
- **F2 code page:** still open until probe G-CP (§11). Decided 2026-12-14 after G-CP: **(b) CP037, no conversion** (Step 3 below).
- **Dependencies at approval:** OSE-208 merged 2026-12-13 as `9380717`. OSE-209 is READY but not started. This card ("Not earlier", "Phase 2 … waits for OSE-208 and OSE-209 to merge") and the note ("Not settled here": the OSE-209 interaction is confirmed against OSE-209's reviewed design before phase 2) still name it. Asked the same day; **the human chose OSE-209 first**: OSE-210 phase 2 code starts once OSE-209 merges, as the card says. The G-CP probe for F2 may run meanwhile.

### Phase 2 start — 2026-12-13 (coordinator)
- `main` at `a1c3353` (OSE-209 merged as `400d229`) merged into the branch (`fe4f1df`); conflicts only in `docs/research/README.md`, `docs/status.md`, `tasks/usage.jsonl`, all resolved by keeping both sides.
- **OSE-209 reconciliation (the note's "Not settled here" item):** new note §15 checks §3, §6 and §7 against the merged code. Every stage of a shell-formed job has the terminal as fd 2, so F1's interrupt reaches every stage. One job is one generation. The RUNNING loop reaps with `ose_wset(…, PR_WNOHANG)`. The second-interrupt forced end uses `ose_endset` over the job, not `ose_end_all`; §6 now cites the R209-4 residue figures (480 KiB largest block, about 14 forced ends to the floor). No change to OSE-209's rules is needed.
- **Order of work** (each step host-tested before the next; guest steps under a lease):
  1. Channel: `src/ipc/osetty.[ch]` (session object, slot protocol, attachments, ring table), the optional abort test in `osp_write`, map kind `TTY` 4 / eye `OSEFDM03`, libose `TTY` fds; the host tests §14 lists for the slot, hangup and channel.
  2. Screen model `src/omvs/omvsscr.[ch]`: layout, scrollback, retrieve stack, status, PF dispatch, escape conversion, data stream build and inbound parse; host tests.
  3. `src/omvs/omvsfs.c` (GTTERM, STFSMODE, STTMPMD, STLINENO, TPUT FULLSCR, TGET ASIS behind an ops table with failure seams) and **probe G-CP** on the guest. Its table goes to the human for **F2** before any code-page-dependent part (default escape character, appendix D brackets, screen substitution).
  4. `omvs.c` integration: start operands, entry/leave (§9a), RUNNING/INPUT, generations, F1; guest tests S-1..S-15, then the OSE-203, OSE-204, OSE-208, OSE-209 and M1 suites.

### Escalation and human decision — 2026-12-14
- **Found at the start of step 1:** the note's premise "children never call TGET/TPUT under the screen" does not hold. A child's libc370 `printf`/`puts` goes to a TERM DD that libc370 flushes with TPUT EDIT,WAIT,HOLD itself (`@@fflush.c` `tso_putline`, libc370 `fcde4e88`); libc370 has no hook through which libose could route `stdout`. The test programs ABENDT, ENVT, PROCT and PIPET write their reports with their own TPUT (`omvsterm.c` `term_put`); `hello` uses `printf`. Raised under the card's trigger "TSO cannot keep the screen consistent while children write".
- **Human decision: "Channel + reshow limit".** The channel is built for libose fds 0–2 as designed. A line-mode TPUT from libc370 stdio or a direct TPUT is a documented limit: TSO breaks into the screen and the shell redraws when the reshow AID arrives (new hypothesis H-S11, guest-tested); the scrollback does not keep those lines. OSE's test programs that the full-screen tests need are converted to `write(1)`/`write(2)`; `src/utils/hello` is not touched without asking. Note §16.

### Step 2 — screen model (2026-12-14, coordinator)
- `src/omvs/omvsscr.[ch]`: pure C, no SVC. Layout per §2 (24 × 80: 20 output rows, `===>` on row 21, a 133-byte input field, the status right-aligned on row 22 ending at column 79, PF lines 23–24; NOPFSHOW gives 22 output rows); a scrollback of LINES fixed rows (wrap at C, X'15', tab to multiples of 8, BEL to the WCC alarm once, other bytes stored exactly); AUTOSCROLL/MORE... with a "first unseen row" mark set at every key; the z/OS status strings of ZOS-UG pp.20–21 including the HIDDEN/NOTACC forms; a retrieve stack of 20; the PF table with `PFn(function)` and the z/OS function names; a top message with a separator (§10); Erase/Write Alternate builds with one protected output field whose attribute is the last buffer position, and inbound parse of the input field (12- and 14-bit addresses).
- Escape conversion: ZOS-UG appendix D Tables 13 and 14 (printed pp.303–304, extracted from `bpxa400_v3r1.pdf` with `pdftotext` on 2026-12-14): escape + letter → Ctrl-letter (EBCDIC controls, the same in IBM-037 and IBM-1047), `@`/`0` NUL, `2` ESC, `3` IS4, `4` IS3, `5` IS2, `6`/`_` IS1; two escapes give one literal; anything else passes through. OSE-208 D1 runs first, unchanged. **Held for F2:** the default escape character (the caller sets it), `(` `)` `[` `]` `^` `\` and Table 15 (DEL, conversion-table specific). Escape + `c`/`v` alone is the F1 interrupt.
- On the screen only, bytes below X'40' and X'FF' in output rows become the substitute byte (a parameter, default X'4B').
- BREXX/370 FSS (`5aabe493`, BSD-style, Tommy Sprinkle) attributed in `omvsscr.c` for the data stream orders, the address table and the AIDs.
- Host test `tests/host/c-omvs/test_omvsscr.c` with a small 3270 model that renders the built stream: SUMMARY 383 0. Mutation checks (substitution, the unseen mark, D1 suppression, `¢v` interrupt, 12/14-bit address encode and decode) each produce failures. `test_omvscmd.py`: new class `ScreenModel`; 11 tests OK (1 skipped: libc370 cache absent in the worktree). cc370 build `sh tests/guest/omvs/build.sh` RC 0 with an empty `wall.log`.

### Step 3 — full-screen calls and probe G-CP (2026-12-14, coordinator)
- `src/omvs/omvsfs.c`: GTTERM, STFSMODE, STTMPMD, STLINENO (SVC 94), TPUT FULLSCR (SVC 93), TGET ASIS WAIT/NOWAIT behind `OSC_FSOPS` with a failure seam per call under `OMVS_TEST_HOOKS`; parameter forms from BREXX `rxtso.c` (attributed). Assembler listing `omvsfs.lst` checked by hand for register use.
- **Deviation:** the probe is a separate test module `tests/guest/tty/fsprobe.c` (FSPROBE, built by `tests/guest/omvs/build.sh`), not "a probe mode of ttyt" as §11 says, so that the OSE-208 test program stays unchanged. Driver `tests/guest/tty/gcp_guest.py`, wrapper `gcp_run.sh` (lease `ose-g210-a`, baseline `h009-base-20261127t165549z-1614`).
- Run `20261214T053513Z-64123` (`OSE_SNAPSHOT_DIR=…/artifacts/guest/snapshots sh tests/guest/tty/gcp_run.sh`, rc 1, 6882 s): line mode passed in all three code pages; full screen did not: the probe's line-mode GTTERM report before full screen left TSO's `***` hold, the driver's failure path left the probe in TGET WAIT and TSO ended each session with S522 after 30 minutes; the driver's TIME check expected IKJ56650I, which this system does not issue (`TIME-hh:mm:ss …`). Fixed in the probe (report after leaving) and the driver.
- Run `20261214T073331Z-64393` (same command, rc 1, 6992 s): full screen came up at 43 × 80 (GTTERM P=24X80 A=43X80) in all three code pages with the §2 layout; AIDs Enter X'7D' (19 bytes), PF1 X'F1', PF12 X'7C', PF13 X'C1', PF24 X'4C'. **Clear reached no TGET ASIS**: the keyboard stayed locked, PA2/PA3/PF3 did not arrive, and S522 ended each session. Typed `\` arrived in no code page (13 bytes for 14 characters, line mode and full screen); cause not isolated (s3270 `String` escaping suspected). H-S1 (TPUT/STFSMODE RCs), H-S2, H-S5 and the leave RCs are therefore unmeasured.
- **G-CP table** (`run/gcp_table.txt`): P (cc370) is CP037: `[` X'BA', `]` X'BB', `^` X'B0', `¬` X'5F'. s3270 `cp037` shows and types those bytes for those glyphs; `bracket` (the existing harness) and `cp1047` use X'AD'/X'BD' for `[`/`]` (so cc370's `[`/`]` show as `Ý`/`¨`), and `cp1047` swaps `^`/`¬` (X'5F'/X'B0'). `{ } \ | ! ~ ¢ # @ $` are the same byte in all three.
- **Human decision F2 (2026-12-14): (b)** — P and T are CP037, the boundary passes bytes through. Consequences: the escape conversion adds the forms for the null table BPXFX111 (ZOS-UG appendix D Table 16, printed p.306, read from the PDF with `pdftotext -table`): `?` `#` `7` → DEL X'07', `{` → `[` X'BA', `¬` → IS2 X'1E'; Table 13 `(` → X'BA', `)` → X'BB'; Table 14 `[` → ESC, `]` → IS3. Table 16's second bracket row reads "] ]" with no escape form and is not converted; `^` (X'B0') and `\` have no form in Tables 13, 14 or 16. Table 15 (BPXFX100) does not apply (no conversion). The default escape character is `¢` X'4A' (same byte in all three code pages). The substitute byte stays X'4B'. The driver now runs `cp037` by default (`GCP_PAGES`); other guest suites still run s3270's default `bracket`, which is a follow-up outside this card's files.
- Host: `test_omvsscr` SUMMARY 396 0; `test_omvscmd.py` 11 tests OK (1 skipped, as before).
- Run `20261214T095502Z-64779` (`036d93a`, cp037 only, rc 1, 2349 s): typed `\` sent as `Key(backslash)` arrives as X'E0' (TIN 14 bytes `BABBC0D0E04F5AB0A15F4A7B7C5B`): the earlier loss was the driver's `String` escaping. Full screen: Enter X'7D', PF1 X'F1', PF12 X'7C', PF13 X'C1', PF24 X'4C', **PA3 X'6B' (1 byte)**, "abc" + Enter X'7D'. **After Clear no further key reached TGET ASIS WAIT**: Clear, then (after `Reset()`) PA2 and PF3 gave no record and no screen output; TSO ended the session with S522 at its 30-minute limit. Run 1 had seen a 1-byte X'6E' (reshow) record after TSO's `***` hold, as BREXX `fss.c:1304` expects. H-S1 RCs, H-S2, H-S5 and the leave RCs remain unmeasured because the probe never reached PF3. **Escalated to the human (repeated failure):** Clear in full-screen mode on this TSO is not understood; no further guest run until decided.
- **Human direction (2026-12-14): all OSE guest drivers run s3270 `-codepage cp037`.** `tests/guest/omvs/omvs_guest.py` `CODE_PAGE`/`cp_s3270` (its `Tso` serves the omvs, ipc, m1, m2, pipe, process, tty and gcp drivers), `tests/guest/hello/hello_guest.py` `_cp037`. Not changed: the vendored `scripts/lib/tso-smoke.py` (OSE-003 smoke, TIME only), `scripts/guest/mvp_guest.py` and the historical experiments e5/e7. `process_guest.py norm()` keeps its Ý/¨ mapping for old evidence. Full host suite: 473 tests OK (16 skipped). No guest suite has yet run under cp037.

## Independent review and gate result

### Review r1 — 2026-12-12 (`review/OSE-210-r1`)

Independent high review of `3bcd418d..9a3b995`: **changes requested; phase 2 remains closed.** The z/OS layout, PF map, RUNNING/INPUT rationale, storage envelope, line-mode fallback and BREXX reuse direction are suitable. Five protocol and evidence gaps must be closed before the design is implementable.

- **R210-1 (P1), `docs/research/2026-12-12-omvs-full-screen-design.md:126-142,185`: the one-session output ring is advertised for multiple writers but is said to reuse the OSE-204 single-writer ring unchanged.** Foreground and background children all receive `TTY` for fds 1–2, so several tasks can copy and publish `wpos` concurrently and can block for space. OSE-204 relies on exactly one writer, one writer waiter and a distinct writer ECB (`osepipe.c:7-17`; `osepipe.h:45-54`); the proposed header has only an owner-output ECB and a reader-input ECB. Define either per-writer rings multiplexed by the owner or a reviewed multi-writer reservation/serialization and separate wait/wake protocol. Pin every ECB's sole waiter/poster, fd/reference ownership and normal/ABEND/forced cleanup, with concurrent foreground/background, fd 1/fd 2 and full-ring tests.
- **R210-2 (P2), `docs/research/2026-12-12-omvs-full-screen-design.md:71-73,116-118,126-138,228`: input and interrupt state are session-wide but are not bound to a foreground job generation.** A typeahead line or interrupt left when a child exits can reach the next child; a single interrupt bit cleared by the first channel I/O cannot also deliver the claimed interrupt to every OSE-209 pipeline stage. Specify ownership and clearing on spawn, foreground transition, normal/ABEND/forced end and pipeline completion, and define per-stage delivery (or a narrower promise) once OSE-209 is reviewed. Add stale-line/stale-interrupt, background-isolation and multi-stage tests.
- **R210-3 (P2), `docs/research/2026-12-12-omvs-full-screen-design.md:171-176,217-220`: F2 treats IBM-1047/no translation as established although the pinned OSE evidence says otherwise.** The toolchain note says cc370 narrow literals are CP037 (`docs/research/2026-11-26-toolchain.md:75-77`), while OSE-101 says only that two bracket glyphs differ and explicitly labels the participating code pages a hypothesis (`tasks/OSE-101-omvs-shell-skeleton.md:112-114`). IBM's OMVS documentation uses a conversion table between terminal and shell code pages; it does not establish that changing this MVS/CE terminal to 1047 without translation preserves TSO/system and existing OSE text. Keep F2 open, reconcile the compiler mapping, and require a guest byte/glyph probe (including variant characters, existing prompts and full-screen input/output) before selecting emulator 1047 or a screen-boundary conversion.
- **R210-4 (P2), `docs/research/2026-12-12-omvs-full-screen-design.md:61-65,199-211`: the preferred STIMER REAL timeout has no cancellation or late-exit lifecycle.** If the ECBLIST returns for channel output or child end before the timer expires, the exit can later POST a reused or freed timer ECB. Pinned `TTIMER.macro` provides `CANCEL`; the design must specify arm/cancel/drain/rearm ordering, exit linkage/storage lifetime and teardown, or use the bounded `usleep` fallback only. Test early non-timer wakes, repeated loops and shell exit with a timer outstanding.
- **R210-5 (P2), `docs/research/2026-12-12-omvs-full-screen-design.md:21-29,142,155-163,178-188`: full-screen teardown and failed-entry unwind omit part of the cited BREXX sequence.** Pinned BREXX `fssTerm()` executes `STLINENO(1)`, then `STFSMODE(0)` and `STTMPMD(0)` (`fss.c:526-545`); X-3 records only the last two, and §7 cleanup describes channel hangup rather than restoration of terminal modes. Define the exact normal, QUIT, partial-entry failure and shell-ABEND/fallback sequence, including what happens when a restoration call fails, and test that each path returns to a usable TSO/line-mode screen.

Checks: pinned BREXX/370 `5aabe493`, maclib370 `e85286a7`, OSE-204's verified ring protocol, the OSE toolchain/101 encoding records, and the current IBM OMVS command/User's Guide pages were checked. `python scripts/check_repo.py` RC 0; `git diff --check 3bcd418d..9a3b995` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK; changed-added-line password-value scan found 0 values; the five changed files match phase 1's allowed list. No guest run, lease, authorized execution, code mutation, merge or push.

### Rework r1 — 2026-12-12 (coordinator)
Review `fd501b1` fast-forwarded into the branch. Changed: the design note, `docs/research/README.md`, `docs/status.md`, this card, `tasks/usage.jsonl`.
- **R210-1:** the session-wide ring is gone. Each child with a `TTY` fd 1 or 2 has its own OSE-204 pipe object as output ring, written only by that child (fds 1 and 2 share it: one task, one writer, a libose count closes the write end) and drained only by the shell, which never WAITs on `recb` (`osp_avail` then `osp_read`). Input is a separate object with a single reader by construction (only a foreground job's first stage gets `TTY` fd 0). Every ECB has its sole waiter and poster tabled; cleanup per path (normal, caught ABEND, uncaught ABEND/forced with FORCED and no POST, hangup); the only change to OSE-204 is an optional abort test in `osp_write` (null: unchanged). Host tests listed in §14.
- **R210-2:** foreground job generations: the shell sets a new generation before a foreground spawn, background gets 0; the typeahead slot is tagged and discarded (with a message; RETRIEVE recalls it) when the generation's last process is reaped on any path; interrupt flags are per process in attachments, so every foreground stage with a `TTY` fd gets one `EINTR`, all-pipe stages get none (narrower promise, stated). Tests listed.
- **R210-3:** F2 reopened with no recommendation; X-10 relabelled (glyphs observed, code pages hypothesis) and X-12 added (cc370 CP037 per the toolchain note); the conflict is stated; options (a) 1047, (b) CP037, (c) a screen-boundary table as OMVS `CONVERT`; guest probe G-CP (byte grid, variant characters, typed input, three s3270 code pages, TSO and existing text) is a phase 2 precondition.
- **R210-4:** STIMER REAL dropped. RUNNING polls with libc370 `usleep` (`STIMER WAIT`, no exit, `usleep.c:3-15` at `fcde4e8`) and tests end-of-task ECBs without WAIT; nothing is left outstanding on an early wake or exit. H-S6 now measures polling CPU time.
- **R210-5:** new §9a: entry E1–E5 with the unwind for each failure; leave L1–L6 on every way out, BREXX order STLINENO(1), STFSMODE OFF, STTMPMD OFF (`fss.c:526-545`), done-bits so a repeat call is safe, failed restoration calls do not stop later steps and are reported in line mode; leave runs first in `finish()`. Unrecovered ABEND is H-S10. Guest tests S-10..S-15.
- **Commands:** `python scripts/check_repo.py`, `git diff --check` (results in the commit message). Documentation only; no guest run, no lease.
- **Next action:** focused independent high review of the rework.

### Review r2 — 2026-12-12 (`review/OSE-210-r2`)

Focused independent high review of `fd501b1..3d63c4a`: **changes requested; phase 2 remains closed.** R210-1..5 are closed: the per-child output rings preserve OSE-204's single-writer rule, generations and per-process interrupt flags remove the stale-job ambiguity, F2 is open behind a guest probe, synchronous `usleep` leaves no timer exit outstanding, and the entry/leave sequence includes `STLINENO` and complete unwind. Three new gaps remain.

- **R210-6 (P1), `docs/research/2026-12-12-omvs-full-screen-design.md:134-152`: a zero-byte Ctrl-D record cannot be published by the input-slot protocol.** `len == 0` is both the empty-slot state and the valid D1 result for `¢d`/`¢d¢`; the shell fills only when `len` is zero and the reader consumes with CS `len -> 0`. Therefore a Ctrl-D with no preceding bytes never creates an observable full state and can be overwritten before the reader sees it. Give the slot an independent present/state or sequence word, specify payload/flag publication and consume ordering, and test zero-byte Ctrl-D with and without its pending newline, overwrite refusal and generation cleanup.
- **R210-7 (P1), `docs/research/2026-12-12-omvs-full-screen-design.md:142,148,152,163-169`: an output-only attachment has no path to observe session hangup.** `hangup` lives in the input object, but only the input reader's attachment receives that object's address. Background children and other output-only stages can block in `osp_write`; waking their ring on leave does not let the optional abort test find `hangup`, despite the cleanup table promising `EIO`. Put a session/hangup reference or equivalent state in every attachment, define the abort check before copying and after every wake, and test foreground and background output-only writers blocked at leave, including the no-stale-POST rule.
- **R210-8 (P2), `docs/research/2026-12-12-omvs-full-screen-design.md:230-244`: BPXFX100 is not the null conversion table.** IBM's [conversion-table list](https://www.ibm.com/docs/en/zos/3.2.0?topic=conversion-using-character-tables) identifies BPXFX100 as the OMVS default table converting IBM-037 to/from IBM-1047; BPXFX111 is the null table. Correct the source statement and ensure G-CP and the F2 options distinguish terminal bytes, cc370 program bytes and screen-boundary conversion before a policy is chosen.

Checks: pinned libc370 `fcde4e88` confirms `usleep` is synchronous `STIMER WAIT`; the OSE-208 D1 table and OSE-204 protocol were rechecked. `python scripts/check_repo.py` RC 0; `git diff --check fd501b1..3d63c4a` RC 0; `python -I -m unittest discover -s tests/host` RC 0, 409 tests OK (rerun outside the filesystem sandbox after the sandbox invalidated the first attempt); changed-added-line password-value scan found 0 values; the five changed files match phase 1's allowed list. No guest run, lease, authorized execution, code mutation, merge or push.

### Rework r2 — 2026-12-12 (coordinator)
Review `5768441` fast-forwarded into the branch. Changed: the design note, `docs/status.md`, this card, `tasks/usage.jsonl`.
- **R210-6:** the input object is now the **session object** with an independent slot state word `sstate` (EMPTY/FULL), so a zero-byte record is a valid FULL slot. Publish (shell: payload, then CS EMPTY → FULL, then wake), consume (reader: copy, then CS FULL → EMPTY), delivery (D1 result and pending newline held in the process's own libose state, no second slot access) and discard (shell, only after every process of the generation is reaped, so it cannot race a consume) are specified. Host tests: `¢d`, `¢d¢`, `abc¢d`, overwrite refusal while a zero-byte record is FULL, generation discard.
- **R210-7:** every attachment holds the session object's address, so output-only and background processes see `hangup`. The abort check (interrupt → `EINTR` once, hangup → `EIO`) runs before copying any byte, in the re-check between `clear_ecb` and WAIT, and after every wake; partial counts are returned first. Leave sets `hangup` before waking each waiter once by the OSE-204 rule (POST only with the wait bit set, never FORCED); storage is freed only after reap, so no stale POST. Host tests for foreground and background output-only writers blocked at leave and for the clear–WAIT window.
- **R210-8:** BPXFX100 is no longer called the null table. ZOS-CONV (z/OS 3.2.0 "Using character conversion tables", read 2026-12-12) says BPXFX100 converts IBM-037 to and from IBM-1047 and is the OMVS default, BPXFX111 is null conversion; ZOS-CMD 3.1.0 still calls BPXFX100 "null", and the note records the disagreement and follows ZOS-CONV. Consequence stated: z/OS OMVS by default converts a 037 terminal to a 1047 shell (option (c)). G-CP and the F2 options now separate three layers: terminal bytes (T), cc370 program bytes (P) and the screen boundary (B). F2 stays open.
- **Commands:** `python scripts/check_repo.py`, `git diff --check` (results in the commit message). Documentation only; no guest run, no lease.
- **Next action:** focused independent high review of rework r2.

### Review r3 — 2026-12-12 (`review/OSE-210-r3`)

Focused independent high review of `5768441..cb677fe`: **VERIFIED; R210-6..8 are closed and phase 1 has independent high review.**

- **R210-6:** `sstate` independently represents EMPTY/FULL, so zero bytes is an ordinary FULL record. The shell publishes payload and flags before CS EMPTY → FULL; the sole reader copies before CS FULL → EMPTY; generation discard occurs only after every reader process has been reaped. The D1 delivery state is private to libose and covers `¢d`, `¢d¢`, prefixed data, pending newline, overwrite refusal and generation cleanup.
- **R210-7:** every attachment now owns a reference to the session object. The abort check therefore reaches persistent `hangup` for foreground, background and output-only processes before copying, in the clear–check–WAIT window and after wake. L1 sets hangup before its bounded wakes; the shared object, rings and attachments outlive the children through reap, and the required tests cover blocked writers and stale POSTs.
- **R210-8:** the note accurately records IBM's conflicting “null” terminology while following the more specific conversion-table definition: BPXFX100 maps IBM-037 ↔ IBM-1047 and is OMVS's default; BPXFX111 is byte-null conversion. F2 remains open. The T/P/B model and G-CP separately measure compiler bytes, terminal input/output and screen-boundary conversion before any policy is selected.

No unrelated meaning regressed. `python scripts/check_repo.py` RC 0; `git diff --check 5768441..cb677fe` RC 0; `python -I -m unittest discover -s tests/host` RC 0, 409 tests OK; changed-file scope and changed-added-line password-value checks pass. No guest run, lease, authorized execution, code mutation, merge or push. Phase 2 still requires the human's approval and the card's OSE-208/OSE-209 dependency gates.
