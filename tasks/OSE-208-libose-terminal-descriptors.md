# OSE-208 — libose terminal descriptors: fds 0–1 to TGET/TPUT when they are not pipes
Status: REVIEW (2026-12-12, coordinator: phase 1 design note for independent high review; was READY 2026-12-12, released by the human; proposed 2026-12-11 by OSE-205 under ADR 0014 item 8)
Milestone: post-M2 functionality track (ADR 0014; single-user lab)
Dependencies: OSE-203, OSE-204 (merged); ADR 0013, ADR 0014, ADR 0015 (Accepted 2026-12-12)
Owner: coordinator
Risk: medium (terminal I/O in children; attention handling; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-208-libose-terminal-descriptors
Guest resources: lease required (see tasks/README.md)
Baseline commit: 764e81a

## Goal and non-goals
Goal: a child program that uses `read(0, …)` and `write(1, …)` works the same whether the shell gave it the terminal or a pipe end. Today a `TERM` entry leaves fds 0–2 `EBADF` in libose (OSE-204 design §5), so a stream utility would need two code paths. Two phases, each reviewed:
- **Phase 1 (design note, no code):**
  - how libose maps a `TERM` fd 0 to TGET and fd 1 to TPUT in an unauthorized child (pinned maclib370 `TGET`/`TPUT`; the shell's own `omvsterm.c` as R0);
  - line and byte semantics: one TGET line as a `read` (with or without a trailing newline), partial reads of a long line, the TPUT line limit, how bytes without a newline are flushed, EBCDIC newline (X'15') versus X'25', and what `read` returns at end of input (there is none on a terminal: state it);
  - attention while a child is in TGET (the shell's STAX exit is `CVTBRET`; OSE-203 R203-4, its "attention during wait" finding);
  - two children reading the terminal at once (hypothesis H-I1, OSE-203; open in ADR 0015 item 7): refuse, serialize, or give fd 0 only to the foreground child;
  - interleaving with libc370 stdio, which still writes to the terminal (`printf`): ordering rules, or a documented "do not mix" limit;
  - whether fd 2 is in scope (ADR 0014 names fds 0–1).
- **Phase 2 (only after review and the human's approval):** the smallest implementation in `src/libose/` and guest tests.

Non-goals: a bridge to libc370 `FILE` streams; pipeline syntax (OSE-209); termios, raw mode, job control, signals; any change inside the shell's SVC 244 window; UFSD access for children (M-5).

## Interface versions this card builds on (from M2)
- **Process contract:** ADR 0013 decision 3 as extended by OSE-204: `ose_spawn(pid, path, argv, envp, cwd, fds)` with `fds[i]` the terminal (0) or a pipe handle for fds 0–1, `fds[2]` the terminal (`src/process/process.h:186-192`, `prspawn.c:369-379`). Unchanged by this card.
- **Descriptor map `OSEFDM01`:** word 3 of the child's parameter list, `A(map)+X'80'`, three entries `{kind, A(pipe)}` with kinds `TERM`, `PIPE_R`, `PIPE_W` (OSE-204 design §5; `src/ipc/osepipe.h`). This card gives `TERM` a meaning in libose; a new kind or entry layout would need a new eye (`OSEFDM02`) and a review.
- **libose pipe descriptors:** `src/libose/osepfd.h` (`opfd_kind`, `opfd_read`, `opfd_write`, `opfd_close`, the terminator latch). Pipe behaviour is unchanged.

## Inputs and primary references
Spec §3.1, §3.5; ADRs 0012–0015; OSE-203 and OSE-204 design notes and cards; `docs/research/2026-12-11-m2-comparison-and-storage-budget.md`; `src/omvs/omvsterm.c`; `docs/research/2026-11-26-tso-terminal-audit.md`; pinned maclib370 `TGET`, `TPUT`, `STAX`; libc370 `fcde4e88` stdio.

## Allowed files / interfaces
Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: `src/libose/`, test programs and the guest suite under `tests/guest/`, host tests, `docs/compatibility.md` rows. `src/omvs/` only where the reviewed design names it. Nothing else without asking.

## Reuse check
Full evaluation at phase 1 (it defines user-visible I/O semantics). R0: `omvsterm.c` `term_get`/`term_put`, libc370's TSO stdio path. Record any public candidate searched and why it does or does not fit (ADR 0012 item 4: TGET/TPUT, EBCDIC, 24-bit).

## Acceptance tests (commands and expected outcomes)
1. Phase 1 note reviewed; the human approves phase 2.
2. Host tests for the mapping logic (TERM, pipe and closed fds; partial reads; long lines) pass: `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0.
3. Guest, under a lease: one test program run (a) with fds 0–1 the terminal and (b) with fd 1 a pipe end through the test-build `_pipe`, producing the same bytes; attention during a child's `read(0)` behaves as the design says; the H-I1 decision is tested.
4. OSE-203 and OSE-204 guest suites and the M1 suite still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED.

## Escalation triggers
- The design needs authorized code, a change to the STAX exit, or a terminal call inside an SVC 244 window.
- H-I1 shows concurrent TGET can hang or corrupt the session and no refusal rule is safe.

## Handoff
### Phase 1 — 2026-12-12 (coordinator)
- Changed files: `docs/research/2026-12-12-libose-terminal-descriptors-design.md` (new), `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`.
- Design: a `TERM` fd 0 reads one TGET EDIT line per line (bytes plus X'15', partial reads, no stripping); fds 1–2 are line-buffered and written with TPUT EDIT,WAIT,HOLD (255-byte lines, partial line flushed before a terminal read, on close and at exit); attention ends a terminal read with `EINTR` if H-T1 holds; libose installs no STAX exit; only a foreground child gets the terminal as fd 0, so libose never needs H-I1; libc370 stdio is not bridged and must not be mixed within one line.
- Decisions for the human (note, last section): D1 end of input (recommended: a line of exactly `/*`); D2 fd 0 of a background child (recommended: a `NULL` kind under a new eye `OSEFDM02`, which touches `src/ipc/` and `src/process/`, outside this card's listed files; alternative: a closed pipe in `omvs.c` only); D3 fd 2 in scope (recommended, write only).
- Hypotheses with their guest tests: H-T1 (attention ends a child's TGET, T-A1), H-T2 (long input line, T-L1), H-T3 (attention during TPUT, T-A2), H-T4 (TPUT HOLD from a subtask, T-E1); byte editing recorded by T-B1.
- Sources: pinned maclib370 `e85286a7` macros, libc370 `fcde4e88` stdio, `omvsterm.c`/`omvs.c`, OSE-101/OSE-203 guest observations. The IBM TSO programming manual for TGET/TPUT/STAX is not cached and bitsavers returned HTTP 403 (2026-12-12); statements it would settle are labelled hypothesis.
- Commands run: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. No code changed; no host or guest test run (phase 1 is a design note). No lease, guest mutation or authorized execution.
- Next action: independent high review of phase 1; then the human's phase 2 approval.

### Human decisions — 2026-12-12
- D1–D3 accepted ("the proposed solutions sound ok"), with the rule: align with POSIX and z/OS UNIX as closely as possible.
- Applying that rule, D1 was revised from libc370's `/*` line to the z/OS OMVS form. A final `¢d`/`¢D` is Ctrl-D: end of file on an empty line; after text, the text is sent without a newline. End of file is not sticky (POSIX VEOF). A final `¢` suppresses the newline. Source: the z/OS 3.1.0 OMVS command reference, read through a text extraction; the default escape character for cp037 is still to be confirmed.
- D2 (a) accepted: `NULL` kind under `OSEFDM02`. The acceptance covers the phase 2 changes in `src/ipc/` and `src/process/` that the note's §5 names.
- D3 accepted: fd 2, write only.
- The human also asked for the z/OS OMVS full screen (an input line at the bottom, PF keys) at the most logical point. Card OSE-210 (BACKLOG) was proposed for it. The note gains a "Forward compatibility" section: TGET/TPUT stay behind the ops table, so a screen owner can later replace them without changing programs.

## Independent review and gate result
