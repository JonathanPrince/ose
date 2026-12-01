# OSE-104 — Basic commands: echo, pwd, cd, ls, cat, cp, mkdir, rm (single-user lab)
Status: BACKLOG (proposed by OSE-010, 2026-12-01; READY after human M0b acceptance and ADRs 0009/0010 accepted)
Milestone: M1 (single-user lab only)
Dependencies: OSE-102, OSE-103
Owner:
Risk: low
Model tier: standard
Reviewer tier: standard
Budget: local-only
Branch: task/OSE-104-basic-commands
Guest resources: lease required (disposable images)
Baseline commit:

## Goal and non-goals
Goal: the built-in commands `echo, pwd, cd`, and the external commands `ls, cat, cp, mkdir, rm` installed through the OSE-103 registry, on the OSE-102 file layer, with POSIX-like exit codes and messages.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- OSE-102, OSE-103; spec M1 row.

## Allowed files / interfaces
`src/omvs/`, `src/cmds/` (new), `tests/guest/omvs/`, `docs/compatibility.md`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Each command has a guest test covering success and at least one error path, with an exact exit code and message.
2. `cp` of a binary file preserves every byte (sha256 on both sides).
3. Repository checks and the host suite pass.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).


## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
