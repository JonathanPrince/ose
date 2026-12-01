# OSE-010 — M0 gate review and M1 task decomposition
Status: IMPLEMENTED (2026-12-01; independent review, then the human decides M0b and the ADRs)
Milestone: M0b (OSE gate after M0a)
Dependencies: OSE-014 (M0a independently accepted with human gate approval), OSE-001 to OSE-009, OSE-011, OSE-012, OSE-013
Owner: coordinator (integration owner); human maintainer decides
Risk: high
Model tier: high and human
Reviewer tier: human (decides)
Budget: local-only
Branch: task/OSE-010-m0-gate
Guest resources: lease for re-running the evidence
Baseline commit: 632da32

## Goal and non-goals
Goal: decide whether M0b and therefore the combined M0 pass, by re-running and checking the evidence against each gate criterion in `docs/status.md`. Write the first architecture ADRs and settle the three spec §5 decision gates: the UFSD extension path, toolchain adequacy, and process isolation feasibility. Decompose M1 into cards.
Non-goals: implementing M1.

## Inputs and primary references
All M0 task handoffs, research notes, ADR-0001 to 0004, spec §5 and §10.

## Allowed files / interfaces
`docs/adr/*` (new ADRs), `docs/status.md`, `docs/compatibility.md`, `tasks/OSE-1NN-*.md`, `spec/` (only proposed amendments for the human, such as the RAKF row in §2 and the /home vs /u convention).

## Acceptance tests (commands and expected outcomes)
1. Confirm the earlier M0a acceptance in OSE-014 without making platform delivery depend on this card. Each M0b gate row in `docs/status.md` points to evidence that was re-run, with date, command and RC.
2. Each spec §10 M0 question has a recorded answer or an explicit deferral: exact versions, build host, terminal APIs, target C subset, RAKF baseline, available historical macros, and whether UFSD exposes trustworthy identity.
3. ADRs cover at least the process model direction (or "constrain to single-user"), the UFSD reuse strategy and the identity approach. Each ADR is marked Proposed until the human accepts it.
4. M1 cards follow the template and pass `make check`.

## Escalation triggers
A gate item fails → M0 stays open. The human decides whether to waive it, and spec §5 forbids waiving M3-type security gates.

## Gate review (coordinator draft, 2026-12-01; the human decides)

### Evidence re-run for this review

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Host suite on `main` `0cc9698` (OSE-007, E-5, OSE-008, EXP-007 merged) | `python -m unittest discover -s tests/host` | 2026-12-01 | 0 | 241 tests OK, 366 s; no branch change during the run |
| Repository checks | `python scripts/check_repo.py` | 2026-12-01 | 0 | OK at every commit of this card |
| UFSD guest suite (OSE-006), new disposable volume `ose-g010-a`, restored from the verified baseline `h009-base-20261127t165549z-1614` under a lease | `DASD_VOLUME=ose-g010-a sh tests/guest/ufsd/run.sh` | 2026-12-01 20:51 | 0 | T001–T008 PASS (T003 in both phases); phase 1 224 s, phase 2 133 s; both shutdowns clean; no taint. UFSTEST `ae2e6d0c…5e86d7c942` is the build OSE-006's review recorded; ufsd `1a63bf52`. `artifacts/evidence/ose-006/guest/runs/20261201T205125Z-16780/summary.txt` sha256 `86eb5043…6c483427d`. Lease released |
| Identity on a guest (OSE-007 E-5) | `sh tests/experiments/e5/run-e5.sh …` | 2026-12-01 | 0 (run 2) | TSO SUBMIT runs as the submitter; internal reader without it runs as PROD; independently verified |
| Unprivileged START on a guest (EXP-007) | `sh tests/experiments/e7/run-e7.sh …` | 2026-12-01 | 1 (stop rule) | UD-5: an ordinary user STARTed a procedure through `/*$VS` on the internal reader; recorded as an upstream issue; independently verified |
| Experiment harness tests | `python -I -m unittest discover -s tests/experiments/e5` and `…/e7` | 2026-12-01 | 0 | 8 OK and 4 OK |

### M0b gate rows (assessment)

| Gate criterion | Assessment | Evidence | Open items carried forward |
|---|---|---|---|
| UFSD read/write across two guest clients, persistence and failures | **Met** | OSE-005; OSE-006 VERIFIED (d062852); re-run above | Session leak on client ABEND (G-4/G-14); G-6, G-15 integrity follow-ups (OSE-006 handoff) |
| Trusted identity, alternate access paths and OSE security feasibility | **Met as a feasibility result, not as security.** No existing unforgeable caller identity (UFSD identity is client-asserted). The human chose M-5 (an OSE user SVC), designed under OSE-017 with a pointer-safety gate. Upstream defaults UD-1..UD-5 limit what OSE can ever claim on default MVS/CE | OSE-005; OSE-007 (merged, E-5 observed); EXP-007 (UD-5); threat model T-1..T-13; security plan | M-5 is design-only; P-4..P-6 unresolved; E-1 (TSO, keys), E-2/NEG-ID-02 (negative), NEG-PL baseline including NEG-PL-05d not run; upstream reports are the human's |
| Execution mechanisms/runtime feasibility and actual OSE interfaces | **Met as documented feasibility.** Mechanisms, libc370 global state and three process models are documented. Isolation is unproven and is measured in M2 | OSE-008 (merged, VERIFIED r9); OSE-011; OSE-012; OSE-004 | EXP-001..006 and EXP-008 not run (M2; EXP-008 gated); libc370 thread-unsafe items G-5..G-7 |
| Remaining M0 questions, decisions and M1 decomposition | **This card** | Below, plus ADR drafts and M1 cards | Human acceptance |

### Spec §10 M0 questions

| Question | Answer | Evidence |
|---|---|---|
| Exact versions | Sysgen `4746195d`; RAKF **v2.1.0** `941b07dc`, as Sysgen installs it, not the v2.0.0 the spec row names; UFSD v1.5.2 `1a63bf52`; cc370 v1.6.3 `802dde1c`; libc370 v2.25.1 `fcde4e88`; maclib370 v1.0.0 `e85286a7`; mbt v3.0.1; Hercules per ADR-0006; platform mvp-dev v1.0.1 | `dependencies.lock.json`, `ose.lock.json`; OSE-002, OSE-013, OSE-016; sysgen-pins P-2 |
| Build host | Windows workstation with Docker (ADR-0003 Accepted, option A); Debian-pinned containers (ADR-0006) | ADR-0003, ADR-0006, OSE-003 |
| Terminal APIs | TSO line mode via SVC 93/94/96 (TGET/TPUT/TCLEARQ family), BREXX and libc370 terminal I/O; no name collision for the OSE command | OSE-011 (`2026-11-26-tso-terminal-audit.md`, guest listing) |
| Target C subset | ISO C with MVS extensions; POSIX file, process and identity calls are absent (8 of 61 present); dialect probes compile with cc370 1.6.3 | OSE-012, OSE-004 T-4/T-7/T-8; `docs/compatibility.md` |
| RAKF baseline | v2.1.0 with Sysgen profiles: `DATASET *` READ, STCGROUP ALTER and SVC244, PROD/PRDGROUP for batch without identity; upstream defaults UD-1..UD-5 | OSE-007 identity audit, E-5, EXP-007 |
| Available historical macros | `SYS1.MACLIB`/`SYS1.AMODGEN` as maclib370 (TK5 Update 5). Cross-memory and address-space-create macros are not present (OS-level absence is a hypothesis). Not yet compared with MVS/CE's own AMODGEN | OSE-004 T-1/T-7; OSE-008 X-1 |
| Does UFSD expose trustworthy caller identity? | **No.** The client asserts its identity, and clients must be authorized. M-1/M-2 are infeasible; M-5 is chosen | OSE-005; OSE-007 M-1, M-2, M-5; human decision 2026-12-01 |

### Spec §5 decision gates (proposals; ADRs below)

| Gate | Proposal | ADR |
|---|---|---|
| UFSD extension path | Keep UFSD as the file system. Do not trust its client-asserted identity: put the M-5 trusted entry in front of it, as a narrow adapter. Upstream collaboration is the human's | Proposed ADR 0010 |
| Toolchain adequacy | Adequate for M1: cc370 + libc370 compile the needed C. The POSIX layer is OSE's to build. Avoid libc370 G-5..G-7 across threads | (no ADR needed; OSE-004/012 evidence) |
| Process isolation | **Unproven, not shown infeasible.** M1 and early M2 stay a **single-user lab** (PM-C, one user's address space). Multi-user needs PM-B or PM-C with an authorized launcher and the M-5 SVC, and is gated by M3 (non-waivable) | Proposed ADR 0009 |
| Identity approach | M-5 (human decision), design under OSE-017. No implementation approval while P-4..P-6 are open | Proposed ADR 0011 |

## Handoff
- **Changed files / commits:**
  - this card (gate review);
  - `docs/adr/0009`, `0010`, `0011` (Proposed) and the ADR index;
  - `tasks/OSE-101..105` (M1 cards, BACKLOG);
  - `docs/status.md`, `tasks/usage.jsonl`.
- **Commands run, RC, evidence paths:** see "Evidence re-run for this review" above.
- **Tests not run and why:**
  - NEG-* security tests: their own approvals; not part of the gate;
  - EXP-001..006 and EXP-008: M2;
  - E-1 (TSO part, keys) and E-3.
- **Decisions / ADRs:** for the human:
  1. Does M0b pass, given that the identity and execution rows are met as feasibility results with the open items listed?
  2. Accept or change ADRs 0009, 0010 and 0011. In particular, does the lab shell run authorized through SVC 244 (ADR 0009 decision 2)?
  3. Should the spec §2 RAKF row be amended to v2.1.0 (Sysgen installs v2.1.0)? This is proposed; spec amendments are the human's.
  4. Release the M1 cards to READY.
- **Known defects / blockers:**
  - UFSD session leak, G-6, G-15;
  - libc370 G-5..G-7 and the `signal()` NULL store;
  - UD-1..UD-5 (upstream);
  - P-4..P-6 unresolved.
- **Next action:** independent high-tier review of `632da32..HEAD`; then the human's M0b decision.
- **Usage/cost if available:** not measured.
## Independent review and gate result

### Scheduling amendment — 2026-11-27
OSE-014 now supplies the earlier generic platform gate. This card retains every OSE-specific M0 decision and M1 decomposition requirement; it consumes M0a acceptance and is not a prerequisite for platform packaging/export. No OSE security gate is waived.
