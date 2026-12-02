# OSE-104 — Basic commands: echo, pwd, cd, ls, cat, cp, mkdir, rm (single-user lab)
Status: BACKLOG (M0b and ADRs accepted 2026-12-02; READY after OSE-102 and OSE-103 are VERIFIED or MERGED)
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
Goal: the built-in commands `echo, pwd, cd, ls, cat, cp, mkdir, rm`, on the OSE-102 file layer, with POSIX-like exit codes and messages. *[Revised 2026-12-02 (human decision): `ls, cat, cp, mkdir, rm` are built-ins, not external commands through the OSE-103 registry.]*

**Access rule (human decision 2026-12-02):** what these commands may do to a file or directory is governed by filesystem permissions on the object itself, not by whether a command runs inside or outside the shell. **Today's limit:** UFSD 1.5.2 enforces no per-object permissions, only a per-mount write check (OSE-005 G-3, rated M3). So in this single-user lab the built-ins act with the shell's authorization (SVC 244 around the file calls, ADR 0009), and the ADMIN lab user can reach every object. Per-object enforcement belongs to the trusted entry (ADR 0011, OSE-017), not to this card. The built-ins must not add an access check of their own that pretends to be that enforcement.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- OSE-102, OSE-103; spec M1 row.

## Allowed files / interfaces
`src/omvs/`, `src/cmds/` (new), `tests/guest/omvs/`, `docs/compatibility.md`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Each command has a guest test covering success and at least one error path, with an exact exit code and message.
2. `cp` of a binary file preserves every byte (sha256 on both sides).
3. Repository checks and the host suite pass.
4. The shell passes its environment to external commands: a variable the shell sets is visible to an external command through `getenv`, and a command cannot change the shell's environment. *[Added 2026-12-02: moved from OSE-103's goal (review R103-2), human decision. A LINKed or called libc370 C module reads its environment from the `SYSENV` DD (libc370 `docs/startup.md:56-60`), so this needs a mechanism; it is not there yet.]*

**Design question, resolved 2026-12-02 (human):** as external commands, `ls`, `cat`, `cp`, `mkdir` and `rm` could not have reached UFSD: libufs needs an authorized caller (OSE-005 U-1.4), and OSE-103 acceptance 6 runs every external command with JSCBAUTH clear. **Decision:** they are built-ins, and access is a matter of filesystem permissions on the objects (see the access rule under Goal). Acceptance 4 still needs an external command, a test-only one that prints `getenv` results. The `src/cmds/` directory in the allowed files may stay unused.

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
