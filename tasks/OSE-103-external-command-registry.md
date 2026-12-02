# OSE-103 — External commands: path-to-module registry and LINK (single-user lab)
Status: BACKLOG (M0b and ADRs accepted 2026-12-02; READY after OSE-101 is VERIFIED or MERGED)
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
Goal: the shell runs external commands as synchronous MVS load modules (spec §3.1 first step), resolved only through a **path-to-module registry** that command text and ordinary unprivileged users cannot change. **Trust boundary:** in the lab the shell user is an ADMIN with `DATASET * ALTER` and SVC 244 (ADR 0009), so that user *can* change the registry; the registry protects against command input and against other, unprivileged users only. *[Revised 2026-12-01 (OSE-010 review R10-2)]*  It passes argv and environment, returns exit codes, and never LOADs a module named by an arbitrary path or user input (spec §3.1; T-13 lesson: nothing selectable by untrusted input). `hello` is the first external command.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- Spec §3.1; OSE-008 X-2 (libc370 runtime when a C module is LINKed: separate PPA/CRT/GRT, documented) and EXP-003 (separate copies unproven); OSE-004 hello; ADR 0009.

## Allowed files / interfaces
`src/omvs/`, the registry source and its install step, `tests/guest/omvs/`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `hello` runs from the shell, prints its output, and its exit code is shown.
2. A path that is not in the registry is refused, with no LOAD attempted (the guest log shows no module fetch).
3. A module that ABENDs returns to the shell with a reported failure; the shell survives.
4. (a) No shell command text adds, changes or redirects a registry entry (the test tries through arguments, environment and paths, and the resolved module is unchanged). (b) An ordinary user without SVC 244 (MVSCE02) tries to update the registry and is refused by RAKF. (c) The handoff states that the ADMIN shell user can change the registry, per the trust boundary above. *[Revised 2026-12-01 (OSE-010 review R10-2)]*
5. Repository checks and the host suite pass.
6. The actual `JSCBAUTH` bit is recorded while an external command runs: the command itself reads JSCB+236 X'01' (as OSE-101's `OSEJSCB` probe does), and the bit is recorded again at READY after the shell exits. Expected: clear in both. *[Added 2026-12-02: moved from OSE-101 acceptance 2a (review R101-4), human approval]*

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
