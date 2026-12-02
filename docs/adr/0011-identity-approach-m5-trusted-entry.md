# 0011 — Identity approach: M-5, an OSE user SVC as the only way in
Status: Accepted (2026-12-02, M0b gate)
Date: 2026-12-01
Deciders: project owner chose M-5 on 2026-12-01 and delegated ADR acceptance to the independent reviewer on 2026-12-02
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- No existing, unprivileged way lets a server learn its caller's identity on MVS 3.8j with RAKF (OSE-007 feasibility verdicts; documented). UFSD's identity is client-asserted (M-1, infeasible).
- The ACEE built by RACINIT at logon or job start is anchored at `ASXBSENV`. For probed batch jobs it was in subpool 255 (E-5, observed). There is no TCB-level ACEE, so identity is per address space (documented).
- Callers that are already authorized, including SVC 244 holders, can change their own `ASXBSENV` (UD-3, M-5 subversion; documented).
- Ordinary users can START procedures (UD-5, observed), and a started task runs as STC/STCGROUP.
- Pointer validation P-4..P-6 (key per 2 KB block, residency) is unresolved (threat model).

## Decision
1. **M-5:** an OSE user SVC is the only way a client reaches an OSE server. It reads the caller's ACEE from the system-built chain (`PSAAOLD` → ASCB → ASXB → `ASXBSENV`) and **refuses when there is no ACEE** (fail closed, unlike UD-4). It never takes an identity from the caller. M-4 (an authorized broker in the user's address space) is not pursued.
2. **Stated limits:**
   - identity is per address space;
   - any caller that is already authorized can present another identity;
   - OSE claims nothing against authorized code.
3. **Design before code:** OSE-017 produces the design, interface contract and threat model. **No SVC implementation card is approved while P-4..P-6 are unresolved** (OSE-017 gate; spec §3.2).
4. The design assumes that anyone can START any OSE procedure (T-13).

## Alternatives considered
- **M-1/M-2, using UFSD's or the client's own identity:** infeasible.
- **M-3, passwords:** usable for remote logins only, not for local IPC.
- **M-4, an authorized broker in the user's address space:** feasible with conditions, but weaker; not pursued.
- **M-6/M-7:** infeasible alone.
- **M-8, batch job identity:** batch only, and it copies the password (OSE-007).

## Consequences (incl. what would make us revisit)
- New authorized code becomes necessary before any multi-user OSE. Each piece needs independent security review and human approval.
- Until then, OSE is single-user (ADR 0009).
- Revisit if:
  - OSE-017 shows the SVC cannot validate copy boundaries safely;
  - P-4..P-6 resolve against the design;
  - the platform gains a TCB-level identity or cross-memory services.
