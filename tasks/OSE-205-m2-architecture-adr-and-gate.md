# OSE-205 — M2 architecture ADR, measured storage budget and M2 gate review
Status: BACKLOG (2026-12-05: after OSE-201..204 are VERIFIED or MERGED)
Milestone: M2 (gate)
Dependencies: OSE-201, OSE-202, OSE-203, OSE-204, OSE-206 (EXP-008); ADR 0014 (accepted 2026-12-11, OSE-207)
Owner:
Risk: medium (decision document; it sets the direction for M3)
Model tier: high
Reviewer tier: high (independent) and human (M2 gate)
Budget: local-only
Branch: task/OSE-205-m2-architecture-adr-and-gate
Guest resources: none (uses the evidence of OSE-201..204)
Baseline commit:

## Goal and non-goals
Goal: close the spec §5 M2 row with what was measured.
- **Comparison** of the TCB and address-space models from EXP-001..004 and EXP-008: task creation time, private and common storage per process, concurrent capacity, resource recovery on each end type. Every number cites its run id and evidence path.
- **Storage budget:** per process, per pipe, per session, against the guest's private area and CSA/SQA as measured; how many concurrent processes the single-user lab supports.
- **Architecture ADR** (new number) that accepts, revises or supersedes ADR 0009 for M2's result, and states what M3 needs: whether multi-user requires PM-B or PM-C with an authorized launcher, what OSE-017 (M-5 entry) must provide, and which hypotheses (OSE-008 X-1, U-8) remain open.
- **M2 gate table** in `docs/status.md`, like the M1 table: each spec item, its owning task and evidence.
- **ADR 0014 tranche check (item 8):** record that stream-only utilities are blocked on (1) libose terminal descriptors (fds 0–1 mapped to TGET/TPUT when they are not pipes) and (2) production native-shell foreground-pipeline syntax; state the interface versions each needs from M2's process and pipe contracts; and propose each as its own BACKLOG card. No utility card is proposed before both pass their gates.

Non-goals: new experiments or code (open a card if a gap appears); M3 work.

## Inputs and primary references
Spec §3.1, §5; ADRs 0009–0014; OSE-201..204 findings notes, cards and reviews; `docs/research/2026-12-01-execution-model-audit.md`.

## Allowed files / interfaces
The new ADR under `docs/adr/` (and a status line in ADR 0009 if superseded), a findings or budget note under `docs/research/`, `docs/research/README.md`, `docs/status.md` (M2 gate table, this card's row, risks), this card, the two enabling BACKLOG cards under `tasks/` (ADR 0014 item 8), `tasks/usage.jsonl`.

## Reuse check
Lightweight note (documentation): R0 is the OSE-201..204 evidence, linked, not copied; no external candidate applies to a project decision record.

## Acceptance tests (commands and expected outcomes)
1. Every number in the comparison and the budget traces to a run id and evidence file; nothing measured on a host mock alone (spec §5).
2. Each spec M2 item has a gate row with an owning task and evidence, or is marked not met with the reason.
2a. The ADR 0014 tranche check names both blockers and links the two proposed enabling cards.
3. `python scripts/check_repo.py` RC 0; `git diff --check` clean.
4. Independent high review VERIFIED; the human accepts the ADR and declares M2.

## Escalation triggers
- The measurements contradict ADR 0009 (for example EXP-003 shows isolation between tasks, or EXP-004 shows resources that cannot be recovered): the ADR records it and the human decides the direction before M3 cards open.
- A spec M2 item cannot be met in the single-user lab: report; the human decides whether M2 closes with it open.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
