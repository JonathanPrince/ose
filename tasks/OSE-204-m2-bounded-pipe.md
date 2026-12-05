# OSE-204 — M2 bounded pipe between two concurrent programs: EOF, backpressure and ABEND cleanup
Status: BACKLOG (2026-12-05: after OSE-203 phase 1 is VERIFIED and approved)
Milestone: M2
Dependencies: OSE-203 (design VERIFIED and approved; prototype for the guest tests); OSE-202 (EXP-004 cleanup results)
Owner:
Risk: high (shared storage and synchronization between tasks of the authorized shell's address space)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-204-m2-bounded-pipe
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`
Baseline commit:

## Goal and non-goals
Goal: the spec §5 M2 items "two concurrent compiled programs transfer data through bounded pipe; EOF/backpressure/ABEND cleanup", single-user lab only, built on OSE-203's process table and descriptor inheritance.
- **Design first** (a section of OSE-203's design note or its own note, reviewed before code): buffer location and size limit, ownership, serialization (`WAIT`/`POST`, `ENQ`, or compare-and-swap, with pinned-source citations), descriptor semantics (`pipe`, `read`, `write`, `close`), EOF when every writer closes, blocking when full or empty, `EPIPE` when every reader closes, and what happens to the pipe and the peer when either end ABENDs or is DETACHed.
- **Prototype** in `src/ipc/` and libose's descriptor layer; `pipe()` leaves the `ENOSYS` stub list (`src/libose/osestub.c`) only when its tests pass.
- **Measurements** for OSE-205: storage per pipe, throughput for a fixed transfer, and cleanup results.

Non-goals: named pipes, `select`/`poll`, signals (`SIGPIPE` is reported as `EPIPE` only), shell pipelines and redirection (M4), anything between address spaces.

## Inputs and primary references
- Spec §3.1, §5; ADR 0009; OSE-203 design and ADR; OSE-201/202 findings (EXP-003 shared storage, EXP-004 cleanup).
- `src/libose/` descriptor table and `osestub.c`; `docs/compatibility.md` rows for `pipe`, `dup`, `dup2`.
- Pinned maclib370 `WAIT`, `POST`, `ENQ`/`DEQ`, `ESTAE`; libc370 `fcde4e88` lock support.

## Allowed files / interfaces
`src/ipc/`, `src/libose/` (descriptor layer and stubs), the OSE-203 process files only where the reviewed design requires, guest tests under `tests/guest/ipc/`, host tests, `docs/compatibility.md` rows, the design note, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`.

## Reuse check
Full evaluation at design time (a synchronization algorithm and buffer format beyond a trivial helper): R0 OSE and the pinned platform (libc370 lock, MVP packages), public ring-buffer implementations that compile with cc370; register rows.

## Acceptance tests (commands and expected outcomes)
1. Guest: a writer and a reader, compiled with the pinned toolchain and spawned through OSE-203, transfer a fixed binary stream of at least 10× the pipe's limit; the reader's sha256 equals the writer's.
2. Backpressure: the writer blocks when the pipe is full and resumes; the guest test shows the writer waited (not spun) by its recorded wait count or CPU time.
3. EOF: when the writer closes, the reader gets 0 after the last byte. `EPIPE`: a write after every reader closed fails with `EPIPE`.
4. ABEND: the writer ABENDs mid-stream → the reader gets EOF (or a stated error) and does not hang; the reader ABENDs → the writer gets `EPIPE`; afterwards the pipe's storage and any ENQ are released (EXP-004 method).
5. OSE-105 M1 suites and OSE-203 tests still pass; `check_repo` RC 0; `git diff --check`; host suite.

## Escalation triggers
- A design that needs storage or serialization outside the shell's address space, or authorized code: human approval first.
- A reader or writer that can hang forever after its peer's ABEND, with no supported fix: stop and report.
- Two failed reviews: escalate to the human.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
