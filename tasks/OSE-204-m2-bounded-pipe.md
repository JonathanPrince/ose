# OSE-204 — M2 bounded pipe between two concurrent programs: EOF, backpressure and ABEND cleanup
Status: REVIEW (2026-12-10, coordinator: phase 1 design note written; independent high review requested. Was BACKLOG 2026-12-05: after OSE-203 phase 1 is VERIFIED and approved)
Milestone: M2
Dependencies: OSE-203 (design VERIFIED and approved; prototype for the guest tests); OSE-202 (EXP-004 cleanup results)
Owner: coordinator
Risk: high (shared storage and synchronization between tasks of the authorized shell's address space)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-204-m2-bounded-pipe
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`
Baseline commit: `c76f964` (main, OSE-203 phase 2 merged)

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

## Human decision (phase 1 proposals)
On 2026-12-11 the human approved the four proposals of the phase 1 design note:
1. Ring size 4096 bytes.
2. A shell limit of 4 pipes.
3. A test-build `_pipe` built-in instead of pipeline syntax (pipeline syntax stays M4).
4. A reader whose writer ABENDs gets EOF; the ABEND shows only in the writer's wait status.

This does not approve phase 2. Phase 2 still needs the independent review of phase 1 and the human's approval.

## Handoff
- **Phase 1 (2026-12-10, coordinator; review request r1).** Range `c76f964..` this commit: documents only.
  - **Design note:** `docs/research/2026-12-10-bounded-pipe-design.md`.
    - One 4144-byte object per pipe, with one reader end and one writer end, serialized by CS (libc370 `__cas`) and WAIT/POST. No ENQ, no authorized code, nothing outside the address space, so no escalation trigger applies.
    - Each side waits only on its own ECB. The protocol is clear, then re-check, then WAIT, and the GC28-0683-3 "one WAIT per ECB" rule holds by construction.
    - On every end of a child, `pr_thread` closes the child's pipe ends after `try()`, inside a second `try()`. For a child ended by S13E, the shell closes its ends after DETACH RC 0.
    - Children find their pipe ends through a third parameter-list word holding a descriptor map; existing commands are unaffected. `pipe()` is implemented in libose.
  - **Hypothesis H-P1:** the manual does not say what POST does to an ECB whose waiting task was DETACHed. The design avoids that POST (`FORCED` is set before `ose_end_all`'s first DETACH, and only `ose_end_all` DETACHes a live child), and phase 2 measures it once.
  - **Proposals** for the human and the reviewer: ring size 4096, shell limit 4 pipes, a test-build `_pipe` built-in instead of pipeline syntax (M4), EOF (not an error) for a reader whose writer ABENDed.
  - **Tests:** none run; phase 1 is documents only. `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
  - **Next:** independent high review of phase 1, then the human's approval before any code.

## Independent review and gate result
