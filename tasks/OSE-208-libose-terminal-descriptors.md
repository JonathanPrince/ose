# OSE-208 — libose terminal descriptors: fds 0–1 to TGET/TPUT when they are not pipes
Status: READY (released by the human 2026-12-12; proposed 2026-12-11 by OSE-205 under ADR 0014 item 8)
Milestone: post-M2 functionality track (ADR 0014; single-user lab)
Dependencies: OSE-203, OSE-204 (merged); ADR 0013, ADR 0014, ADR 0015 (Accepted 2026-12-12)
Owner:
Risk: medium (terminal I/O in children; attention handling; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-208-libose-terminal-descriptors
Guest resources: lease required (see tasks/README.md)
Baseline commit:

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
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
