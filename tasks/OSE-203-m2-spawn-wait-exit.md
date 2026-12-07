# OSE-203 — M2 process prototype: spawn, wait and exit in the single-user lab (PM-C)
Status: REVIEW (2026-12-07, coordinator: phase 1 design note and Proposed ADR 0013 written; independent review r1 requested, then the human's phase 2 decision. Was BACKLOG 2026-12-05)
Milestone: M2
Dependencies: OSE-201 (EXP-001, EXP-003 results); OSE-202 (EXP-004 results, before the cleanup part of phase 2); OSE-101..105 (MERGED: OMVS, libose, registry, external commands)
Owner: coordinator
Risk: high (task management inside an APF-authorized shell; changes how external commands run)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-203-m2-spawn-wait-exit
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`
Baseline commit: `72907bd` (main)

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

**Done 2026-12-07 (phase 1, design note §6):**
- R0 OSE: the OMVS external-command path is kept (OSE-103 steps 1-4 and 6), and only the call moves to a subtask.
- R0 pinned: libc370 `fcde4e88` `cthread_create_ex`/`CTHREAD`/`cthread_detach`/`cthread_delete`, licence BSD-style at the pin; **selected**.
- MVP packages in the lock: none provides process management.
- Public process libraries for MVS 3.8j: none among the pins and none searched outside them; **deferred**.
- Authorized audit surface: no new authorized code; the SVC 244 window is unchanged, and rule 1 keeps child code out of it.
- Register rows added.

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
- **Phase 1 handoff (2026-12-07, coordinator; review request r1).** Range `72907bd..` this commit: documents only, no code, no guest.
- Changed files / commits: new `docs/research/2026-12-07-process-prototype-design.md` (design note) and `docs/adr/0013-process-prototype-spawn-wait-exit.md` (Proposed); rows in `docs/research/README.md`, `docs/adr/README.md` and `docs/research/reuse-candidates.md`; this card; `docs/status.md`; `tasks/usage.jsonl`.
- **Design in brief:**
  - **Creation:** OSE-103 steps 1-4 on the shell's task, then libc370 `cthread_create_ex` (ATTACH of the in-storage IDENTIFYed `CTHREAD`), whose thread function calls the verified entry point in `try()`. ATTACH `DE=` was rejected: GC28-0683-3 pp. 91, 95 show the program manager chooses and fetches the copy under the new subtask, after ATTACH returns, so it cannot be checked first.
  - **Authorization (acceptance 2; for the human):** APF is per job step (GC28-0628-3 p. 23), so a concurrent child is authorized during any SVC 244 window, and its fetches risk S306. Rule: no window while any child is unreaped. File built-ins are refused while children exist, UFSD is closed only after all are reaped, and JSCBAUTH is checked before spawn, after reap, at prompt and before READY. A child setting JSCBAUTH with the user's own grant remains ADR 0009's accepted exposure.
  - **Interface:** spawn/waitpid/wait_info. argv as an EXEC PARM through libc370's tokenizer; terminal descriptors only.
  - **Table:** 8 slots, pids never reused, NEW/RUNNING/EXITED/REAPED, one instance per module.
  - **Orphans:** `exit` refused once, then children are ended (S13E) and reaped.
  - **Cleanup:** from EXP-004, with the 24-280 KiB abnormal-end residue counted and spawn refused below a free-storage threshold; `SZERO=NO` (H-R1) to be measured.
- Commands run, RC, evidence paths: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. Sources read: `src/omvs/`, `src/libose/`, libc370 `fcde4e88` (thread, crt), maclib370 `ATTACH`, GC28-0628-3 and GC28-0683-3 (the copies hashed in the OSE-206 note).
- Tests not run and why: no code changed. The host suite passed 383 on main at `efe46c9` today. Guest hypotheses H-C1, H-C2, H-A1, H-I1, H-R1 belong to phase 2.
- Decisions / ADRs: ADR 0013 Proposed. The human decides the authorization rule (acceptance 2) and approves phase 2 in writing on this card (acceptance 3).
- Known defects / blockers: none. Limits by design: one instance per module name, no child file access, PARM ≤ 100 characters, no argv[0].
- Next action: independent high review r1. For the reviewer: does every mechanism claim cite a pinned source or carry a hypothesis label with its test (acceptance 1)? Is the ATTACH `DE=` rejection right, and does the cthread route really fetch nothing from a library? Is the authorization analysis complete (anything a child can reach during a window that the rule misses)?
- Usage/cost if available: not recorded (`tasks/usage.jsonl`).

## Independent review and gate result
