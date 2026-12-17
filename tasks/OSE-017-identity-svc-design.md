# OSE-017 — M-5 identity SVC: design, interface contract and threat model
Status: REVIEW (design done 2026-12-17; awaiting independent high security review; ADR 0016 Proposed; not ready for implementation until E-1, E-2, E-6; scheduled by the human 2026-12-17 after declaring M2; card VERIFIED r2)
Milestone: M3 entry (ADR 0015 decision 5.1, accepted by the human 2026-12-12)
Dependencies: OSE-007 merged (ed18270, E-5 f2f4a22); OSE-008 merged (1483b0c, EXP-007 96b641b); the interface contract part follows OSE-010 (`docs/interfaces/README.md`: `ose-*` contracts are drafted only after OSE-010) unless the human changes that order
Owner: coordinator (claimed 2026-12-17)
Risk: high (privileged code design, security boundary, cross-space ABI)
Model tier: high
Reviewer tier: high and human (security-critical; spec §3.2, §3.4)
Budget: local-only
Branch: task/OSE-017-identity-svc-design
Guest resources: none in this card. Designs may reference (a) **E-1**, a read-only probe of the caller's own ASCB/ASXB/ACEE, and (b) **E-2 / NEG-ID-02**, a **negative test** in which an ordinary user tries to store into its own ACEE/ASXB (identity audit E-2; `tests/security/PLAN.md` NEG-ID-02). Neither runs under this card. Each needs its own human approval and a disposable image under a lease, and E-2 is treated as a negative security test, not a read-only experiment.
Baseline commit: 55d0a82

## Goal and non-goals
Goal: a reviewable design for M-5, the OSE user SVC that is the only way a client reaches an OSE server, and that attaches the caller's RAKF identity taken from the system-built ACEE, never from the caller (identity audit M-5; spec §3.1, §3.2).

Non-goals:
- writing, assembling or installing any SVC, exit or authorized code (spec §3.2: "No new SVC or authorized code until reviewed");
- approving implementation. **Gate:** no implementation card for the SVC is proposed or approved while the pointer, key and residency rule (threat model P-4..P-6) is unresolved. Resolution needs pinned-source evidence (and, where a guest experiment is required, its own human approval), plus independent review. The design may carry P-4..P-6 as open items, but it cannot be marked ready for implementation while they are open (spec §3.2: validate every copy boundary);
- changing the SVC table, LPA, RAKF profiles or any guest;
- fixing upstream defaults UD-1..UD-5 (human decisions 2026-11-30 and 2026-12-01);
- the authorized resource manager (separate human decision).

## Inputs and primary references
- `docs/research/2026-11-30-identity-audit.md`: control-block table, M-5, UD-3, UD-4, **UD-5 and A-10** (an ordinary user can START a procedure through a `/*$VS` card on the internal reader; it runs under the default STC account), E-1, E-2, and the E-5 results.
- `docs/research/2026-12-01-threat-model-draft.md`: T-1..T-13 (**T-13**: operator commands from ordinary users) and the pointer-validation rule P-1..P-7 (P-4..P-6 unresolved).
- `docs/research/2026-12-01-exp007-unprivileged-start.md` (EXP-007) and `docs/research/2026-12-01-execution-model-audit.md` (OSE-008: PM-A/B/C, X-5, the STC identity in PM-B).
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
4. **Copy boundary.** Every caller pointer and length validated in the caller's key, with the storage-key transitions documented. P-4..P-6 (LRA/ISK per 2 KB block, PGFIX residency) are either resolved with pinned evidence or listed as **open items that block implementation approval** (non-goals gate). The design must not be marked ready for implementation while any of them is open.
5. **Hand-off to the server.** Where the copied request lives (subpool, key), who frees it, queueing, server-side ownership, timeout, cancellation, ABEND and server-not-active behaviour, and the ASID/identity pairing the server receives.
5a. **Untrusted START (UD-5, T-13).** The design assumes that **anyone can START any OSE procedure**, including the server and any launcher, and that a started procedure runs as STC/STCGROUP (SVC 244, `DATASET * ALTER`) unless the site changes the default. It states:
    - how the server recognises a legitimate instance, and refuses a duplicate or an unexpected one;
    - that no OSE procedure takes a program, library, exec or access target from a start parameter;
    - what a hostile START can and cannot do against the SVC's queues and common storage;
    - that the server never treats "I was started" as evidence of operator intent.
6. **Recovery.** ESTAE/FRR plan, so an ABEND inside the SVC cannot leave CSA or locks held.
7. **Relation to UFSD.** Whether UFSD's SSI/SVC 34 transport is kept behind the SVC, wrapped or replaced, with evidence (spec §3.2 "avoid duplicating it without evidence").
8. **Negative tests.** NEG-ID, NEG-MR and new SVC-specific cases cover forged identity, bad pointers, bad lengths, key mismatch, no ACEE, server absence, and **an untrusted START of the server or launcher procedure** (UD-5), including a second instance and crafted start parameters. All are designed only; running any of them needs human approval and a disposable leased image.
9. **Open questions and escalations** listed for the human, including any item that needs a guest experiment.
10. `python scripts/check_repo.py` and `git diff --check` return 0.

## Escalation triggers
- Any design element that would let an unauthorized caller become authorized, or that relies on a caller-supplied identity → stop and report to the human.
- Ambiguous ABI or control-block layout at the pin → escalate, do not guess.
- Evidence of a new default-platform exposure → write it up privately for the human first (as OSE-007).
- Any proposal to change the platform's SVC table or install code → human decision; not in this card.

## Handoff
### Design — 2026-12-17 (coordinator)
- **Changed files:**
  - `docs/research/2026-12-17-identity-svc-design.md` (the design; acceptance 1–9 in §2–§11);
  - `docs/adr/0016-identity-svc-trusted-entry.md` (Proposed) and its row in `docs/adr/README.md`;
  - `docs/interfaces/ose-identity-svc.md` (draft contract, ABI 1) and its row in `docs/interfaces/README.md`;
  - `docs/research/2026-12-01-threat-model-draft.md` (dated update under P-4..P-6);
  - `tests/security/PLAN.md` (NEG-SVC-01..12, design only);
  - this card, `docs/status.md`, `tasks/usage.jsonl`.
- **What the design decides (for review):**
  - a type 3 SVC (proposal 245; 240–255 are already defined at the pin, odd = type 3, unrestricted, `IEFBR14` placeholders) reads the ACEE from `PSAAOLD` → ASCB → ASXB → `ASXBSENV` at every call and refuses without one;
  - **P-4..P-6 are replaced by a copy rule**: data moves only with `MVCK` under the caller's key taken from the caller's RB old PSW (`MODESET KEYADDR=RBT234` rule), so the hardware checks each access when it happens; IBM documents this as the MVS convention (GC28-0628-3 pp. 42–43). No `LRA`/`ISK`/`PGFIX`;
  - requests go through a fixed slot pool in fetch-protected key-0 CSA to one server `OSED`, which is OSE's only UFSD client (UFSD kept, wrapped); compare-and-swap slot states; quota and pool bound;
  - an installation resource manager (`IEAVTRML`) cleans up at task and address-space end, including the UFSD session leak;
  - untrusted START: registration needs an authorized caller running as the `OSED` started-task user and no live instance; no START parameter is used.
- **Commands run, RC, evidence:** source and manual reading only (paths and lines in the design note §0). `python scripts/check_repo.py` and `git diff --check`: see the commit. No host test (documents only), no guest run, no experiment, no authorized code.
- **Tests not run and why:** E-1, E-2/NEG-ID-02, E-6 (new: `MVCK` and the key source on the guest) and E-3 need human approval and a disposable leased image; none is in this card's scope.
- **Decisions / ADRs:** ADR 0016 Proposed. Escalations for the human in design §11 (copy rule as the P-4..P-6 resolution; SVC number and `SYS1.LPALIB` change; the resource manager entry; the `OSED` started task, RAKF user, parmlib and `IEFSSNxx` entries; timeouts; fairness; the experiments).
- **Known defects / blockers:** the design is **not ready for implementation**: E-1, E-2 and E-6 must run and the human must accept ADR 0016 decision 3 first (card non-goals gate). `MVCK` on the guest is documented from the pinned Hercules source only. The fallback without `MVCK` (§5.3) is not claimed safe.
- **Next action:** independent high (security) review of the design branch; then the human's decisions in §11.
- **Usage/cost:** see `tasks/usage.jsonl`.
## Independent review and gate result

### Round r2 — 2026-12-01, focused independent security review of the proposed card

Reviewed `71a1ade..ac37f2c` on `review/OSE-017-r2`: **VERIFIED** for the proposed task card. R17-1 is closed: the card now cites merged UD-5/A-10/T-13 and OSE-008, requires an untrusted-START design for the server and launcher under default STC identity, and includes matching negative-test designs. R17-2 is closed: E-1 is read-only, while E-2/NEG-ID-02 is a negative store test with separate human approval and a disposable leased guest. R17-3 is closed: unresolved P-4..P-6 may be recorded in the design, but explicitly block an SVC implementation card or approval until pinned evidence and independent review resolve them. This verification does not approve an SVC design, authorized code, or a guest test.

The range includes a merge of `main`; the focused check was the card diff. `git diff main..ac37f2c -- docs/status.md` contains only the OSE-017 board row and OSE-017 r1/rework sections, with no change to other status entries. Checks: `python scripts/check_repo.py` RC 0; `git diff --check 71a1ade..ac37f2c` RC 0. No host suite (documents only), guest run, negative test, authorized code, profile change, merge, push, or upstream contact.

### Round r1 — 2026-12-01, independent security review of the proposed card

Reviewed `b23912b..3cec711` on `review/OSE-017-r1`: **changes requested**. This reviews the proposed task scope and gates, not an M-5 design or implementation. The card correctly requires a system-derived ACEE, fail-closed no-ACEE handling, versioned ABI, pinned MVS 3.8j evidence, separate authorized-code approval, and negative-test designs. Three corrections are needed before the card is scheduled:

- **R17-1/P2 — the security inputs predate UD-5.** `tasks/OSE-017-identity-svc-design.md:20,23-25,45,48` names upstream defaults only UD-1..UD-4 and threat model T-1..T-12. The now-merged EXP-007 evidence added UD-5/A-10/T-13: an ordinary user started a fixed procedure as STC through a JES2 internal-reader command card. The design must account for untrusted START of any OSE procedure or launcher, its default STC identity, and the consequent server/launcher and negative-test assumptions. Update the card against the merged OSE-007/OSE-008 baseline before implementation work.
- **R17-2/P2 — E-2 is classified as read-only.** `tasks/OSE-017-identity-svc-design.md:11` calls E-1/E-2 read-only experiments. Identity audit E-2 (`:245`) and security plan NEG-ID-02 (`:50`) require an ordinary user to attempt a store into its ACEE/ASXB, a negative security test. Name E-2 separately and keep the human approval and disposable leased guest gate explicit.
- **R17-3/P2 — unresolved pointer safety can pass the design gate.** `tasks/OSE-017-identity-svc-design.md:17-18,44,49` permits an explicit open item for P-4..P-6 and then says a separate implementation card follows approval of this design. Threat model P-4..P-6 remain unresolved, and spec §3.2 requires every copy boundary to be validated. An open item may be acceptable for a draft, but the card must state that no SVC implementation approval follows until the pointer/key/residency rule is resolved with pinned evidence and independently reviewed; otherwise the acceptance tests could mark the security design ready while its central boundary is still hypothetical.

The branch is based on `b23912b` and contains only this proposed card and a status row. Its later context (E-5 completed, OSE-008 and EXP-007 merged) must be reconciled before the human integrates the plan. Checks: `python scripts/check_repo.py` RC 0; `git diff --check b23912b..3cec711` RC 0. No host suite (documents only), guest run, negative test, authorized code, profile change, merge, push, or upstream contact.

### Rework after review r1 — 2026-12-01 (coordinator)

The plan branch was reconciled with `main` (`9b7f188`, status formatting restored in `0790048`), so the card now sits on the merged OSE-007, E-5, OSE-008 and EXP-007 baseline.
- **R17-1.**
  - Inputs now include UD-5, A-10, T-13, the EXP-007 note and the OSE-008 audit.
  - The non-goals cover UD-1..UD-5.
  - The new acceptance point 5a requires the design to assume untrusted START of any OSE procedure under the default STC identity.
  - Acceptance point 8 adds untrusted-START negative tests.
  - Dependencies record the merges.
- **R17-2.** Guest resources now separates E-1 (a read-only probe) from E-2 / NEG-ID-02 (a negative store test). Both need their own human approval and a disposable leased image, and neither runs under this card.
- **R17-3.** The non-goals state a gate: no SVC implementation card is proposed or approved while P-4..P-6 are unresolved; resolution needs pinned evidence and independent review. Acceptance point 4 lets the design carry them only as open items that block implementation approval.
- **Checks.** See the commit. Documents only.
