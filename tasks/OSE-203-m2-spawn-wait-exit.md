# OSE-203 — M2 process prototype: spawn, wait and exit in the single-user lab (PM-C)
Status: BACKLOG (2026-12-05: design phase may start after OSE-201's EXP-001 and EXP-003 results; code after the design is reviewed and the human approves)
Milestone: M2
Dependencies: OSE-201 (EXP-001, EXP-003 results); OSE-202 (EXP-004 results, before the cleanup part of phase 2); OSE-101..105 (MERGED: OMVS, libose, registry, external commands)
Owner:
Risk: high (task management inside an APF-authorized shell; changes how external commands run)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-203-m2-spawn-wait-exit
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`
Baseline commit:

## Goal and non-goals
Goal: the spec §5 M2 items "spawn/wait/exit", on PM-C as ADR 0009 directs (one user's TSO address space, a subtask per process), labelled **single-user lab only**. Two phases, each reviewed:

**Phase 1 — design note and proposed ADR (no code).** `docs/research/<date>-process-prototype-design.md` and a Proposed ADR, settling with pinned-source citations:
- **Creation.** How the shell starts a registered module as a subtask while keeping OSE-103's guarantee that only the copy from the OSE load library runs (`src/omvs/omvsexec.c`: BLDL + `LOAD DE=,DCB=`, no LINK or LOAD by name, review R103-1). Whether ATTACH can be bound to that loaded copy, and how, from the pinned `ATTACH` macro; if no bound form exists, the alternative and its risk.
- **Authorization.** The shell runs APF-authorized through SVC 244 (ADR 0009 decision 2) and OSE-101 clears `JSCBAUTH` around external commands. With a child running **concurrently**, the shell's own SVC 244 windows for UFSD calls overlap the child's run, and `JSCBAUTH` is per job step. The design must state what a concurrent child can reach during those windows and how the prototype prevents it, or must restrict the prototype (for example: no shell UFSD call while any child runs). This item decides whether phase 2 may proceed; it goes to the human.
- **Interface.** `spawn` with explicit argv, environment, working directory and the three standard descriptors (spec §3.1); `wait`/`waitpid` with exit status and ABEND completion code; `_exit`. No fork (ADR 0009 decision 4).
- **Process table.** PID with a generation or non-reuse rule, parent PID, owner, state NEW/RUNNING/EXITED/REAPED, exit code, handle references; failure transitions; orphan policy when the shell ends (spec §3.1).
- **Runtime.** Separate libc370 runtimes per child (EXP-003 H-3c result), the libose UFSD session per program (OSE-102: one session per program), and what EXP-001 measured about per-subtask storage.
- **Cleanup.** What the shell must do on child exit, ABEND and DETACH, from EXP-004's measured results (phase 2 cleanup waits for OSE-202).

**Phase 2 — prototype**, only after the phase 1 review and the human's approval: the smallest implementation of the reviewed design in `src/process/` and the OMVS integration it requires, with guest tests.

Non-goals: pipes and IPC (OSE-204); multi-user, PM-B or an authorized launcher (gated by M2 results and M3); signals; job control; any new SVC or authorized module beyond what the human approves in phase 1.

## Inputs and primary references
- Spec §3.1, §3.2, §5; ADRs 0009, 0010, 0011, 0012.
- `docs/research/2026-12-01-execution-model-audit.md` (PM-C, G-1..G-10, X-4); OSE-201 and OSE-202 findings notes.
- `src/omvs/omvsexec.c`, `src/omvs/osejscb.c`, `src/omvs/omvsauth.c`, `src/libose/`; OSE-101, OSE-103 cards (authorization window, library binding and their reviews).
- Pinned maclib370 `ATTACH`, `DETACH`, `LOAD`, `ESTAE`, `WAIT`/`POST`; libc370 `fcde4e88` thread and exit support.

## Allowed files / interfaces
Phase 1: the design note, the Proposed ADR under `docs/adr/`, `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: `src/process/`, the OMVS files the reviewed design names, guest tests under `tests/guest/process/`, host tests, `docs/compatibility.md` rows for the new functions, the runbook if operator behaviour changes. Nothing else without asking.

## Reuse check
Full evaluation at phase 1 (process management is security-sensitive and runs in an authorized shell): R0 OSE and pinned platform (OMVS external-command path, libc370 `cthread_*`, MVP packages in the lock), public process libraries for MVS 3.8j if any; authorized audit surface per ADR 0012 item 5. Register rows in `docs/research/reuse-candidates.md`.

## Acceptance tests (commands and expected outcomes)
Phase 1:
1. Every mechanism claim cites a pinned source file and line, or is labelled a hypothesis with the experiment that would settle it.
2. The authorization item states, with evidence, what a concurrent child can do during the shell's SVC 244 windows, and the prototype's rule.
3. Independent high review VERIFIED; the human approves phase 2 in writing on this card.

Phase 2 (defined in detail by the reviewed design; at least):
4. A guest test spawns a registered module with argv, environment and working directory, and `wait` returns its exit code; an ABENDing child is reaped with its completion code and the shell continues; a module not in the OSE library is refused as today.
5. Two children run at the same time and both are reaped; PIDs are not reused within the generation rule.
6. Existing M1 guest suites (OSE-105) still pass.
7. `python scripts/check_repo.py` RC 0; `git diff --check`; host suite.

## Escalation triggers
- No way to ATTACH only the OSE-library copy of a module: stop and report; do not weaken OSE-103's guarantee.
- A concurrent child can run during the shell's authorized window and no supported rule prevents it: stop; the human decides.
- Any new authorized code, SVC or APF change: human approval first.
- Two failed reviews on the same phase: escalate to the human.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
