# 0010 — UFSD reuse: keep UFSD as the file system, put a trusted entry in front
Status: Accepted (2026-12-02, M0b gate)
Date: 2026-12-01
Deciders: project owner delegated the M0b decision to the independent reviewer (2026-12-02)
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- UFSD v1.5.2 (`1a63bf52`) works across two guest clients: persistence, binary data, limits, full disk, concurrent writers, server stop/cancel and client ABEND. OSE-006 T001–T008 passed and were re-run for OSE-010 on 2026-12-01 (observed).
- Its interface has no version, length or correlation fields, dereferences client pointers in key 0, and takes the caller's identity from the client (OSE-005 U-2.x; documented). It enforces no file permissions in the documented version (spec §2; OSE-005).
- Known defects: a session leak on client ABEND (G-4/G-14, observed); G-6 and G-15 integrity risks (OSE-006 handoff).
- Default MVS/CE exposes the UFS disks and data sets to ordinary users (UD-1, UD-2; documented). Ordinary users can also START existing procedures, which then run as STC/STCGROUP (UD-5, observed with a fixed `IEFBR14` procedure); whether that reaches user-selected UFS files or data sets is A-10's untested hypothesis. OSE does not change upstream defaults (human decision 2026-11-30). *[Revised 2026-12-01 (OSE-010 review R10-1)]*

## Decision
1. **Reuse UFSD as OSE's file system.** Do not fork or replace it, and do not duplicate its transport without evidence (spec §3.2).
2. **Do not trust UFSD's client-asserted identity.** For multi-user use, requests reach UFSD only through the M-5 trusted entry (ADR 0011), which supplies the system-derived identity. That is the "narrow adapter" of the spec §5 decision gate. How the entry talks to UFSD (wrap the SSI path or replace it behind the SVC) is decided in OSE-017, with evidence.
3. In the single-user lab (ADR 0009), the OSE shell uses libufs directly, authorized.
4. UFSD defects and missing permission checks go to the upstream maintainers through the human. OSE ships no UFSD patches unless the human approves one (ADR-0004).

## Alternatives considered
- **Extend UFSD's ABI in place** (version fields, identity, permissions): this needs upstream agreement and still leaves client-asserted identity. It remains an upstream conversation, not an OSE dependency.
- **Write an OSE file system:** rejected for M1; UFSD works, and the effort is not justified by evidence.

## Consequences (incl. what would make us revisit)
- M1 file work builds on libufs plus an OSE POSIX layer (`docs/compatibility.md`; the fd layer is absent today).
- OSE cannot claim file confidentiality or integrity on default MVS/CE while A-1..A-10 stay open (OSE-007 inventory).
- Revisit if:
  - upstream accepts a versioned, identity-aware interface;
  - the session leak or the G-6/G-15 integrity risks block M1 tests;
  - OSE-017 shows the entry cannot reach UFSD safely.
