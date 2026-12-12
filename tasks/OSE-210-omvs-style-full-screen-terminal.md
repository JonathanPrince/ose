# OSE-210 — OMVS-style full-screen terminal: output area, input line at the bottom, PF keys
Status: BACKLOG (released by the human 2026-12-12; phase 1 READY when OSE-208 phase 1 is VERIFIED; phase 2 after OSE-208 and OSE-209 merge; proposed 2026-12-12 at the human's request)
Milestone: post-M2 functionality track (ADR 0014), delivering the "terminal" part of spec §5's M4 row early on its own card; single-user lab
Dependencies: OSE-208 (terminal descriptors: the `TERM` ops boundary this card replaces under a screen owner); OSE-209 (foreground pipelines: the shell's foreground/background distinction drives the INPUT/RUNNING state); ADR 0013, 0014, 0015 (Accepted)
Owner:
Risk: medium-high (owns the 3270 screen; attention, TSO interplay and every child's terminal I/O pass through it; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-210-omvs-style-full-screen-terminal
Guest resources: lease required (see tasks/README.md)
Baseline commit:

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
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
