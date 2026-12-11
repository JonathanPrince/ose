# OSE-207 — Functionality-led utilities proposal
Status: MERGED (2026-12-11 as `8284359`; ADR 0014 Accepted by the human)
Milestone: M2 planning / M4 delivery policy
Dependencies: OSE-018, OSE-019; informs OSE-205
Owner: coordinator
Risk: medium (roadmap and architecture decision; no runtime code)
Model tier: high
Reviewer tier: high and human
Budget: local-only
Branch: task/OSE-207-functionality-drive
Guest resources: none
Baseline commit: `c76f964`

## Goal and non-goals
Goal: propose a controlled shift toward visible functionality once OSE has enough underlying structure: keep the native spawn-first shell, make small external utilities the primary near-term consumers of new interfaces, and require planning to pair accepted substrate capabilities with a useful consumer or an explicit blocker. Preserve the existing architecture, security and evidence gates.

Non-goals: select or port a utility; pin a dependency; implement shell syntax; accept `mrsh`; integrate BREXX; change M2/M3 acceptance; claim POSIX conformance, multi-user isolation or production security.

## Inputs and primary references
- Spec §§1, 3.1, 3.4–3.6, 5–8.
- ADRs 0009 and 0012.
- `docs/research/reuse-candidates.md`, especially the file-utility and shell rows.
- OSE-203 and OSE-204 process/pipe contracts; OSE-205 M2 gate card.
- The human direction of 2026-12-11: prefer utilities and the native shell for now; look for functionality wins after sufficient structure without compromising long-term integrity.

## Allowed files / interfaces
`docs/adr/0014-functionality-led-utilities.md`, `docs/adr/README.md`, this card, `docs/status.md`, `tasks/usage.jsonl`.

No code, interface, dependency lock, candidate-register outcome or accepted ADR is changed.

## Reuse check
Lightweight documentation/planning note:
- **R0:** the proposal reuses spec §3.5's native spawn-first shell and utility list, ADR 0012's evaluation/control system, the existing MVP package platform, and the OSE-203/204 process and descriptor work. It does not duplicate a runtime component.
- **Places and candidates searched:** the existing candidate register already covers sbase, toybox, BSD userland, BusyBox, Heirloom and full-shell candidates. The current discussion additionally identified `mrsh`, but this card deliberately does not evaluate or select it; ADR 0014 requires a later full evaluation before any parser experiment.
- **Why no full evaluation:** this card chooses delivery order and gates, not an implementation or third-party source. Each utility and any `mrsh` experiment must perform its own full ADR-0012 evaluation against the interfaces available then.

## Acceptance tests (commands and expected outcomes)
1. The proposal keeps the M2/M3, M-5, privileged-code and independent-review gates intact and prohibits utilities in the SVC 244 window.
2. It states an actionable planning rule: after M2, an accepted substrate capability normally gets a user-visible consumer in the next tranche or a recorded blocker.
3. It names the two actual post-M2 blockers: libose terminal descriptors for fds 0–1 and production foreground-pipeline syntax. It does not claim a stream-only utility is ready before both are reviewed.
4. It explicitly supersedes OSE-204's "pipeline syntax stays M4" timing decision if accepted, without changing OSE-204's pipe design or safety decisions.
5. It distinguishes early limited utilities from M4's integration/conformance gate, keeps each enabling feature and utility on its own card, and does not claim that illustrative utilities are selected.
6. It retains the native shell, gives its narrow near-term scope, and makes `mrsh` a non-blocking later evaluation rather than a commitment.
7. `python scripts/check_repo.py` returns 0.
8. `git diff --check` returns 0.
9. Independent high review is VERIFIED; the human accepts, changes or rejects ADR 0014. Only the human changes its status to Accepted and decides whether OSE-205 must depend on this card.

## Escalation triggers
- A utility would need to run authorized, bypass M-5 or weaken an M2/M3 acceptance condition: stop and return to the human and high security review.
- The first tranche requires a new public interface or dependency: open its ADR/card; do not extend this proposal into implementation.
- The tranche rule conflicts with recovery or security work: safety work wins, and the blocker is recorded rather than manufacturing a superficial feature.

## Handoff
- Changed files / commits: the five proposal files listed under Allowed files; initial proposal `9a004e4`; feedback revision in this commit.
- Commands run, RC, evidence paths: `python scripts/check_repo.py` RC 0 (`check_repo: OK`); `git diff --check` RC 0. No external evidence was generated.
- Tests not run and why: host and guest suites were not run because this is documentation-only and changes no executable behavior.
- Decisions / ADRs: ADR 0014 is Proposed; only the human may accept it.
- Known defects / blockers: OSE-205 is not yet updated to depend on this proposal. Stream-only external utilities are blocked on libose terminal descriptors and production foreground-pipeline syntax; file-aware external utilities are additionally blocked on M-5 and the unauthorized libose/UFSD path. The branch baseline predates the active OSE-204 branch, so `docs/status.md` will require an ordinary conflict resolution when integrated after OSE-204.
- Next action: independent high review, then human decision. If accepted, update ADR status and make OSE-205 record/open the two separate enabling cards before any stream-only utility card is released.
- Usage/cost if available: local-only; figures unavailable.

## Independent review and gate result
### Human decision — 2026-12-11
The coordinator's review comments on `9a004e4` (no input path in the first tranche; supersession of the OSE-204 pipeline-timing decision; per-utility cards; card status) were incorporated by the human in `6c78ad4`. The human then instructed the merge and acceptance: ADR 0014 is **Accepted**, merged as `8284359`. No separate independent high review was run; acceptance 9 is closed by the human's decision. OSE-205 now records the two enabling cards (ADR 0014 item 8). Documents only; `python scripts/check_repo.py` RC 0 and `git diff --check` RC 0 at the merge.
