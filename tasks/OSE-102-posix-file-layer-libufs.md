# OSE-102 — POSIX file layer over libufs (single-user lab)
Status: BACKLOG (proposed by OSE-010, 2026-12-01; READY after human M0b acceptance and ADRs 0009/0010 accepted)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101; ADR 0010
Owner:
Risk: medium
Model tier: standard
Reviewer tier: high
Budget: local-only
Branch: task/OSE-102-posix-file-layer-libufs
Guest resources: lease required (disposable images)
Baseline commit:

## Goal and non-goals
Goal: an OSE C library layer that maps `open, close, read, write, lseek, stat, fstat, mkdir, rmdir, unlink, opendir, readdir, closedir, getcwd, chdir` onto libufs sessions and descriptors. Unsupported calls return ENOSYS (spec §1). Names and errno values use libc370's symbolic constants (OSE-012 L-2).

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- OSE-005 (libufs API, limits, errors); OSE-006 (observed behaviour, limits, session leak); OSE-012 and `docs/compatibility.md`; ADR 0010.

## Allowed files / interfaces
`src/libose/` (new), `tests/host/` (pure mapping logic), `tests/guest/posix/`, `docs/compatibility.md` (rows move from absent to prototype or limited only with passing test IDs), this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Host unit tests for flag, mode and errno mapping and for path normalisation pass.
2. Guest tests: each listed call works on a fresh UFS, and its errors (ENOENT, EEXIST, ENOTDIR, ENOSPC and so on) match the documented mapping. A full-disk write reports an error and truncates nothing silently (as OSE-006 T006).
3. `docs/compatibility.md` lists each function with its test ID; ENOSYS for the rest.
4. Repository checks and the host suite pass.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- libufs semantics that cannot be mapped without changing UFSD → human decision (ADR 0010).

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
