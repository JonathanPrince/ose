# OSE-017 — M-5 identity SVC: design, interface contract and threat model
Status: BACKLOG (proposed 2026-12-01 after the human chose M-5; scheduling against OSE-008/OSE-010 is a human decision)
Milestone: M0b/M1 boundary (human to place)
Dependencies: OSE-007 merged (human security review); OSE-008 for the execution-model inputs; the interface contract part follows OSE-010 (`docs/interfaces/README.md`: `ose-*` contracts are drafted only after OSE-010) unless the human changes that order
Owner:
Risk: high (privileged code design, security boundary, cross-space ABI)
Model tier: high
Reviewer tier: high and human (security-critical; spec §3.2, §3.4)
Budget: local-only
Branch: task/OSE-017-identity-svc-design
Guest resources: none. Read-only experiments E-1/E-2 design may be referenced; running them needs a separate human approval and a lease.
Baseline commit:

## Goal and non-goals
Goal: a reviewable design for M-5, the OSE user SVC that is the only way a client reaches an OSE server, and that attaches the caller's RAKF identity taken from the system-built ACEE, never from the caller (identity audit M-5; spec §3.1, §3.2).

Non-goals:
- writing, assembling or installing any SVC, exit or authorized code (spec §3.2: "No new SVC or authorized code until reviewed"; a separate implementation card follows human approval of this design);
- changing the SVC table, LPA, RAKF profiles or any guest;
- fixing upstream defaults UD-1..UD-4 (human decision 2026-11-30);
- the authorized resource manager (separate human decision).

## Inputs and primary references
- `docs/research/2026-11-30-identity-audit.md`: control-block table, M-5, UD-3, UD-4, E-1, E-2.
- `docs/research/2026-12-01-threat-model-draft.md`: T-1..T-12 and the pointer-validation rule P-1..P-7 (P-4..P-6 unresolved).
- `tests/security/PLAN.md`: NEG-ID, NEG-MR, NEG-PL.
- OSE-007 card: human decision 2026-12-01.
- Spec §3.1, §3.2, §3.4.
- Pinned MVS 3.8j macros (maclib370 `e85286a7`) and RAKF `941b07dc`. Not z/OS documentation (ADR-0002).
- UFSD observed interface (`docs/interfaces/ufsd-observed.md`), to decide reuse versus replacement of its transport.

## Allowed files / interfaces
- `docs/adr/NNNN-identity-svc-trusted-entry.md` (status Proposed; only the human changes it)
- `docs/interfaces/ose-identity-svc.md` (draft contract; see the dependency on OSE-010)
- `docs/research/YYYY-MM-DD-identity-svc-design.md`
- updates to the threat model draft and `tests/security/PLAN.md` (designs only, no executable negative tests)
- this card, `docs/status.md`, `tasks/usage.jsonl`

## Acceptance tests (commands and expected outcomes)
The reviewer checks that the design states, with pinned-source citations and ADR-0002 confidence labels:
1. **SVC type and residency.** Type (2/3/4), LPA or nucleus placement, how the SVC number is chosen and checked free on the pinned Sysgen, and how installation is done by trusted installation only.
2. **Identity source.** The exact path PSATOLD/PSAAOLD → ASCB → ASXB → ASXBSENV → ACEE fields used, what happens with no ACEE (must refuse: fail closed, unlike UD-4), and the stated limit that already-authorized callers (including SVC 244 holders, UD-3) can present another identity.
3. **Request ABI** per spec §3.2: version, operation ID, lengths, flags, correlation ID, return codes, fixed-width big-endian fields, no padding, no cross-space raw pointers, maximum sizes.
4. **Copy boundary.** Every caller pointer and length validated in the caller's key, with a resolution or an explicit open item for P-4..P-6 (LRA/ISK, PGFIX), and the storage-key transitions documented.
5. **Hand-off to the server.** Where the copied request lives (subpool, key), who frees it, queueing, server-side ownership, timeout, cancellation, ABEND and server-not-active behaviour, and the ASID/identity pairing the server receives.
6. **Recovery.** ESTAE/FRR plan, so an ABEND inside the SVC cannot leave CSA or locks held.
7. **Relation to UFSD.** Whether UFSD's SSI/SVC 34 transport is kept behind the SVC, wrapped or replaced, with evidence (spec §3.2 "avoid duplicating it without evidence").
8. **Negative tests.** NEG-ID, NEG-MR and new SVC-specific cases cover forged identity, bad pointers, bad lengths, key mismatch, no ACEE, and server absence. Designed only.
9. **Open questions and escalations** listed for the human, including any item that needs a guest experiment.
10. `python scripts/check_repo.py` and `git diff --check` return 0.

## Escalation triggers
- Any design element that would let an unauthorized caller become authorized, or that relies on a caller-supplied identity → stop and report to the human.
- Ambiguous ABI or control-block layout at the pin → escalate, do not guess.
- Evidence of a new default-platform exposure → write it up privately for the human first (as OSE-007).
- Any proposal to change the platform's SVC table or install code → human decision; not in this card.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
