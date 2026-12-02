# 0009 — Process model direction: single-user PM-C first, multi-user gated
Status: Accepted (2026-12-02, M0b gate)
Date: 2026-12-01
Deciders: project owner delegated the M0b decision to the independent reviewer (2026-12-02)
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- MVS 3.8j at the pin offers subtasks (ATTACH) and address spaces created by START, TSO logon or a JES2 initiator. No cross-memory or address-space-create macros were found in maclib370; OS-level absence is a hypothesis (OSE-008 X-1; documented).
- Three models were analysed (OSE-008 X-4):
  - **PM-A**, a TCB per process for many users in one address space. It fails spec §3.1 for multi-user use: there is no storage isolation between tasks attached by unauthorized code (expected; EXP-003), and identity is per address space (documented).
  - **PM-B**, an address space per process. Its private areas are separate, but whether that isolates unauthorized code depends on the absence of cross-memory access, which is a hypothesis (OSE-008 X-1, PM-B), and is unmeasured until M2. Common storage stays shared. It needs an authorized launcher, because a started task runs as STC/STCGROUP with SVC 244 (documented). *[Revised 2026-12-01 (OSE-010 review R10-1)]*
  - **PM-C**, an address space per user with a TCB per process, whose identity is the user's own TSO logon.
- Ordinary users can START procedures through a `/*$VS` card on the internal reader (UD-5, observed). Any launcher design must assume an untrusted START (T-13).
- UFSD clients must be authorized: `iefssreq()` refuses an unauthorized caller (OSE-005 1.2; observed). Until the M-5 entry exists, an OSE shell that uses UFSD has to run authorized.
- None of the M2 experiments (EXP-001..006, EXP-008) has run, so isolation is **unproven, not shown infeasible**.

## Decision
1. **M1, and M2 until measured, is a single-user lab** on PM-C: one user's TSO address space, processes as subtasks running synchronous external load modules (spec §3.1 first step). Every M1 artefact is labelled "single-user lab only".
2. In that lab the OSE shell runs **authorized through SVC 244 as a user who holds that grant** (an ADMIN-class user, as UFSD's existing clients do), because libufs requires it. This is a known, accepted lab exposure: the shell and every program it runs act as that ADMIN user, who holds `DATASET * ALTER` and SVC244 READ (pinned Sysgen `sysgen/profiles.conf:5,37`) and can set APF authorization at will. Clearing `JSCBAUTH` before external commands (OSE-101) limits accidents only; it is not a boundary against that user. Nothing in the lab, including the OSE-103 registry, is protected from the shell user. It is never offered as a multi-user configuration. *[Revised 2026-12-01 (OSE-010 review R10-2/3)]*
3. **Multi-user** OSE needs PM-B, or PM-C with an authorized launcher, plus the M-5 trusted entry (ADR 0011). It is decided only after the M2 measurements (EXP-001..004, and EXP-008 if wanted), and is gated by M3, which is non-waivable.
4. No fork compatibility (spec §3.1).

## Alternatives considered
- **PM-A for several users:** rejected; no isolation and no per-task identity.
- **PM-B from the start:** deferred; it needs authorized launcher code and untrusted-START handling before any measurement exists.
- **Shell unauthorized, talking to UFSD:** not possible without new code. libufs refuses unauthorized callers, and replacing that is the M-5 work.

## Consequences (incl. what would make us revisit)
- M1 can be built and tested now, but its security claims are nil beyond "single user, lab".
- Revisit when:
  - EXP-001..004 measure task cost, storage and recovery;
  - the M-5 entry (OSE-017) is accepted, so the shell no longer needs SVC 244;
  - EXP-008 shows key isolation inside one address space;
  - any of the hypotheses in OSE-008 X-1 is contradicted.
