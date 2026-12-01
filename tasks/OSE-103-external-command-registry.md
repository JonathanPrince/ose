# OSE-103 — External commands: immutable path-to-module registry and LINK (single-user lab)
Status: BACKLOG (proposed by OSE-010, 2026-12-01; READY after human M0b acceptance and ADRs 0009/0010 accepted)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101
Owner:
Risk: high (loading code)
Model tier: standard
Reviewer tier: high and human
Budget: local-only
Branch: task/OSE-103-external-command-registry
Guest resources: lease required (disposable images)
Baseline commit:

## Goal and non-goals
Goal: the shell runs external commands as synchronous MVS load modules (spec §3.1 first step), resolved only through an **immutable path-to-module registry** that only trusted installation can change. It passes argv and environment, returns exit codes, and never LOADs a module named by an arbitrary path or user input (spec §3.1; T-13 lesson: nothing selectable by untrusted input). `hello` is the first external command.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- Spec §3.1; OSE-008 X-2 (libc370 runtime when a C module is LINKed: separate PPA/CRT/GRT, documented) and EXP-003 (separate copies unproven); OSE-004 hello; ADR 0009.

## Allowed files / interfaces
`src/omvs/`, the registry source and its install step, `tests/guest/omvs/`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `hello` runs from the shell, prints its output, and its exit code is shown.
2. A path that is not in the registry is refused, with no LOAD attempted (the guest log shows no module fetch).
3. A module that ABENDs returns to the shell with a reported failure; the shell survives.
4. The registry cannot be changed by the shell user without trusted installation (the test tries and fails).
5. Repository checks and the host suite pass.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- A command needs authorization of its own → not in M1; human decision.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
