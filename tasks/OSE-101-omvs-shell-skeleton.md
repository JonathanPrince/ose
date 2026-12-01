# OSE-101 — OMVS shell skeleton: start, prompt, exit (single-user lab)
Status: BACKLOG (proposed by OSE-010, 2026-12-01; READY after human M0b acceptance and ADRs 0009/0010 accepted)
Milestone: M1 (single-user lab only)
Dependencies: OSE-010 (human M0b acceptance); ADR 0009
Owner:
Risk: high (the shell runs authorized through SVC 244 in the lab)
Model tier: standard
Reviewer tier: high and human (authorized execution context)
Budget: local-only
Branch: task/OSE-101-omvs-shell-skeleton
Guest resources: lease required (disposable images)
Baseline commit:

## Goal and non-goals
Goal: a TSO command `OMVS` (name cleared by OSE-011) that starts, shows a prompt, reads lines through the TSO terminal APIs (OSE-011), runs built-in `exit`, and returns to READY cleanly, also after attention or an error. Per ADR 0009 it obtains authorization through SVC 244 only when it needs UFSD, and only as a user who holds that grant. It drops nothing it cannot restore, and states its lab-only status at start.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- ADR 0009; OSE-011 terminal audit; OSE-004/012 toolchain and C subset; libc370 `__autask`/SVC 244 helpers (OSE-008 X-2); spec §3.1.
- UD-3 (what SVC 244 grants) and UD-5/T-13: the lab shell must take no program or library from untrusted input.

## Allowed files / interfaces
`src/omvs/` (new), its build files, `tests/host/` for host-testable parts, `tests/guest/omvs/`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Guest test as an ADMIN-class lab user: `OMVS` starts, the prompt appears, `exit` returns to READY, and repeated starts leave no task, ENQ or storage behind (checked from the job and console logs).
2. Attention and a forced program error inside the shell end it cleanly, with a message and READY.
3. As MVSCE02, who has no SVC 244 grant, `OMVS` refuses file access with a clear message; it does not ABEND and gains no authority.
4. `python scripts/check_repo.py` and the host suite pass.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- The shell would need to stay authorized while running user code → record it; it is the exposure ADR 0009 accepts for the lab, and it needs explicit human confirmation before the first guest run.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
