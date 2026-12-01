# OSE-105 — M1 acceptance suite: persistence across IPL, binary roundtrip, failures (single-user lab)
Status: BACKLOG (proposed by OSE-010, 2026-12-01; READY after human M0b acceptance and ADRs 0009/0010 accepted)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101..OSE-104
Owner:
Risk: medium
Model tier: standard
Reviewer tier: high and human (M1 gate)
Budget: local-only
Branch: task/OSE-105-m1-guest-acceptance
Guest resources: lease required (disposable images; snapshot baseline as OSE-006)
Baseline commit:

## Goal and non-goals
Goal: one guest suite that demonstrates the spec M1 row: `OMVS` starts and exits cleanly; `hello` and the basic commands work; files survive an IPL; binary data round-trips; failure cases (full disk, UFSD stopped, command ABEND) are reported, not silent. The evidence is labelled single-user lab only.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- Spec §5 M1 row; the OSE-006 harness pattern (two phases around an IPL, evidence export); OSE-101..104.

## Allowed files / interfaces
`tests/guest/m1/`, `docs/status.md` (M1 gate rows), this card, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `sh tests/guest/m1/run.sh` on a disposable volume returns 0 with every test PASS, clean shutdowns and no UFSD ABEND except deliberate ones.
2. Phase 2, after an IPL, reads back phase 1's files byte for byte.
3. An independent repeat on a fresh volume passes.
4. The M1 gate rows in `docs/status.md` point to the evidence; the human decides M1.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- Any result that suggests another user's data is reachable through OSE → stop and report privately (OSE-007 trigger).

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
