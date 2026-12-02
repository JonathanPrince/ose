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
| Identity on a guest (OSE-007 E-5) | `sh tests/experiments/e5/run-e5.sh …`, run 2 `20261201T163421Z-5971` on `ose-e5-20261201-2` (harness hashes in `2026-12-01-e5-tso-submit-identity.md`) | 2026-12-01 | 0 (run 2) | TSO SUBMIT runs as the submitter; internal reader without it runs as PROD; independently verified |
| Unprivileged START on a guest (EXP-007) | `sh tests/experiments/e7/run-e7.sh …`, run 2 `20261201T185224Z-11493` on `ose-exp007-20261201-2` (harness hashes in `2026-12-01-exp007-unprivileged-start.md`) | 2026-12-01 | 1 (stop rule) | UD-5: an ordinary user STARTed a procedure through `/*$VS` on the internal reader; recorded as an upstream issue; independently verified |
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
| Exact versions | Sysgen `4746195d`; RAKF **v2.1.0** `941b07dc`, as Sysgen installs it, not the v2.0.0 the spec row names; UFSD v1.5.2 `1a63bf52`; cc370 v1.6.3 `802dde1c`; libc370 v2.25.1 `fcde4e88`; maclib370 v1.0.0 `e85286a7`; mbt v3.0.1; Hercules SDL Hyperion 4.9.1 `ee86c4de`, built directly per ADR-0006 *[Revised 2026-12-01 (OSE-010 review R10-5)]*; platform mvp-dev v1.0.1 | `dependencies.lock.json`, `ose.lock.json`; OSE-002, OSE-013, OSE-016; sysgen-pins P-2 |
| Build host | Windows workstation with Docker (ADR-0003 Accepted, option A); Debian-pinned containers (ADR-0006) | ADR-0003, ADR-0006, OSE-003 |
| Terminal APIs | TSO line mode via SVC 93/94/96 (TGET/TPUT/TCLEARQ family), BREXX and libc370 terminal I/O; no name collision for the OSE command | OSE-011 (`2026-11-26-tso-terminal-audit.md`, guest listing) |
| Target C subset | ISO C with MVS extensions. C89 baseline passes under `-std=c89 -pedantic-errors`; the default mode is GNU89; mixed declarations and `for (int i…)` need `-std=c99` or `-std=gnu99`. `long long`, `//`, designated initializers, `__VA_ARGS__`, `static inline`, `<stdint.h>` exact widths and `packed` compile. These are compile-and-assemble results only; runtime behaviour on the guest is not validated. POSIX file, process and identity calls are absent (8 of 61 present) *[Revised 2026-12-01 (OSE-010 review R10-5)]* | OSE-012 (`2026-11-26-libc370-inventory.md` probes p00–p08), OSE-004 T-4/T-7/T-8; `docs/compatibility.md` |
| RAKF baseline | v2.1.0 with Sysgen profiles: `DATASET *` READ, STCGROUP ALTER and SVC244. A batch job whose card names neither `USER=` nor `PASSWORD=`, with nothing supplying them, runs as PROD/PRDGROUP (M-8, UD-4; E-5 observed one internal-reader case). A `PASSWORD=`-only card is **unresolved** (NEG-PL-05d), with a possible no-ACEE fail-open path. Upstream defaults UD-1..UD-5 *[Revised 2026-12-01 (OSE-010 review R10-4)]* | OSE-007 identity audit, E-5, EXP-007 |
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
- **Next action:** independent high-tier review of `632da32..HEAD`; then the human's M0b decision. After r1: focused re-review of the r1 rework (below).
- **Usage/cost if available:** not measured.
## Independent review and gate result

### Round r1 — 2026-12-01, independent high-tier gate review

Reviewed `632da32..e2a42ef` on `review/OSE-010-r1`: **changes requested**. The M0a acceptance is correctly kept separate. The UFSD evidence row is supported by saved run `20261201T205125Z-16780`: T001–T008 PASS, both phases RC 0, no taint or corruption records, clean shutdowns, and the cited `summary.txt` sha256 matches. The identity and execution rows explicitly say **feasibility**, and do not claim multi-user security; open M-5, pointer, negative-test and isolation items are carried forward. The human still decides M0b and all three ADRs. All new ADRs are `Proposed`; the five M1 cards follow `tasks/TEMPLATE.md`, are BACKLOG, and label their scope single-user lab. No guest run was repeated for this review.

- **R10-1/P2 — proposed ADRs exceed their cited evidence.** `docs/adr/0009-process-model-direction.md:11` says PM-B “isolates” without the OSE-008 qualification that private-area separation is conditional on the still-hypothetical absence of cross-memory access and M2 measurement. `docs/adr/0010-ufsd-reuse-with-trusted-entry.md:11` cites UD-5 as exposing UFS disks and data sets to ordinary users. UD-5 observed START of a fixed `IEFBR14` procedure; user-selected UFS/data-set access via a started procedure remains A-10's untested hypothesis. Keep the distinctions explicit in the ADRs. ADR 0011's system-derived-identity limits and P-4..P-6 implementation gate are appropriately proposed.
- **R10-2/P2 — the registry cannot be immutable against the selected shell user.** `tasks/OSE-103-external-command-registry.md:15,29` requires that the shell user fail to alter the registry. ADR 0009 decision 2 and OSE-101 put that shell under an ADMIN-class user with SVC 244; pinned `sysgen/profiles.conf:5,37` gives ADMIN `DATASET * ALTER` and SVC244 READ. The authorized shell user can change a normal registry data set or bypass a data-set rule through system authority. State the registry's trust boundary as protection from ordinary unprivileged users and command text, or change the lab execution identity/design. Acceptance test 4 must match the chosen boundary.
- **R10-3/P2 — authorization lifetime is underspecified in the shell card.** `tasks/OSE-101-omvs-shell-skeleton.md:15,27-29` says the shell obtains SVC 244 authorization only while UFSD needs it and returns cleanly after attention or error. RAKF SVC 244 sets or clears `JSCBAUTH` in the job step (`docs/research/2026-11-30-identity-audit.md:46-49`); the audit leaves persistence after an ABEND unverified (`:81`). ADR 0009 explicitly treats the shell and programs it runs as authorized in the lab. Specify whether authority is held for the whole shell or cleared before every return, attention and external command; test the actual `JSCBAUTH` state on those paths, or label the lifetime an open lab risk instead of claiming it is needed only transiently.
- **R10-4/P2 — the §10 RAKF baseline hides an unresolved partial-card case.** `tasks/OSE-010-m0-gate-review.md:63` says PROD/PRDGROUP for “batch without identity.” OSE-007 M-8 and UD-4 prove this for a card naming neither `USER=` nor `PASSWORD=` when nothing supplies them, with E-5 observing one internal-reader case. A `PASSWORD=`-only card is still unresolved (NEG-PL-05d), with a potential no-ACEE fail-open path. Use the exact condition in the §10 answer and preserve the unresolved case there, as the gate row already does.
- **R10-5/P3 — the §10 versions and C-subset answer are incomplete.** `tasks/OSE-010-m0-gate-review.md:59,62` gives “Hercules per ADR-0006” rather than the pinned exact version/commit (4.9.1, `ee86c4de`) requested by acceptance 2. The C-subset answer calls it “ISO C with MVS extensions” but omits OSE-012's measured compiler mode: C89 baseline passed with `-std=c89 -pedantic-errors`, while mixed declarations need `-std=c99`. Include those limits, and keep the probes' compile/assemble scope distinct from guest runtime validation.

The build-host, terminal-API, historical-macro and UFSD-identity §10 answers match their cited notes within the stated static/runtime limits. The toolchain decision is a proposal for the single-user M1 scope, with POSIX functions left for OSE to build. The E-5 and EXP-007 rows reuse prior human-approved experiments rather than new OSE-010 guest runs; their abbreviated commands should point to exact run IDs/evidence in the handoff for reproducibility.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 632da32..e2a42ef` RC 0; saved UFSD summary SHA-256 `86eb5043…6c483427d` matched, and both saved phase result JSON files were checked. No host suite (documents and task cards changed only), optional UFSD repeat, security negative test, profile change, merge, push, or upstream contact.

### Rework after r1 — 2026-12-02 (coordinator)

- **R10-1.** ADR 0009's PM-B bullet now says the private areas are separate, that isolation of unauthorized code depends on the hypothetical absence of cross-memory access (OSE-008 X-1, PM-B) and is unmeasured until M2, and that common storage stays shared. ADR 0010 now cites only UD-1/UD-2 for UFS disk and data-set exposure; UD-5 is stated as observed START of a fixed `IEFBR14` procedure, with user-selected UFS or data-set access through it as A-10's untested hypothesis.
- **R10-2.** The lab execution identity is unchanged (ADMIN with SVC 244; the human decides under ADR 0009). The trust boundary is stated instead: OSE-103's registry protects against command text and other, unprivileged users only, and ADR 0009 decision 2 says nothing in the lab is protected from the shell user. "Immutable" is removed from the OSE-103 title and board row. Acceptance 4 is now (a) command text cannot change an entry, (b) MVSCE02 is refused by RAKF, (c) the handoff states that the ADMIN user can change it.
- **R10-3.** OSE-101 now defines the lifetime: `JSCBAUTH` is set around UFSD calls and cleared before every external command, every return to READY, and on the attention and ESTAE paths. Clearing limits accidents, not the ADMIN user. New acceptance 2a reads the actual bit (JSCB+236 X'01') on each path, including an ABEND that bypasses recovery; the post-ABEND state (identity audit UD-3, unverified) stays an open lab risk until measured.
- **R10-4.** The §10 RAKF answer now states the exact condition for PROD/PRDGROUP (neither `USER=` nor `PASSWORD=`, nothing supplying them; M-8, UD-4; one E-5 internal-reader case observed) and keeps the `PASSWORD=`-only card unresolved (NEG-PL-05d), with its possible no-ACEE fail-open path.
- **R10-5.** §10 versions now give Hercules SDL Hyperion 4.9.1 `ee86c4de`. The C-subset answer gives the measured modes from OSE-012 (C89 under `-std=c89 -pedantic-errors`, default GNU89, `-std=c99`/`gnu99` for mixed declarations) and says these are compile-and-assemble results, not guest runtime validation.
- **Reviewer note (run IDs).** The E-5 and EXP-007 evidence rows now name run 2 IDs and volumes (`20261201T163421Z-5971` on `ose-e5-20261201-2`; `20261201T185224Z-11493` on `ose-exp007-20261201-2`) and point to the notes that hold the harness hashes.

Checks: see the commit; no guest run, host suite not rerun (documents and task cards only).

### Scheduling amendment — 2026-11-27
OSE-014 now supplies the earlier generic platform gate. This card retains every OSE-specific M0 decision and M1 decomposition requirement; it consumes M0a acceptance and is not a prerequisite for platform packaging/export. No OSE security gate is waived.

### Round r2 — 2026-12-02, independent high-tier review and delegated M0b decision

Reviewed `d67c446..bb80178` on `review/OSE-010-r2`, on top of the r1 review of `632da32..e2a42ef`: **VERIFIED; R10-1..R10-5 closed; no new finding**. ADR 0009 now makes PM-B isolation conditional on unmeasured cross-memory behaviour and explicitly accepts the ADMIN/SVC244 lab shell as an unrestricted trust exposure. ADR 0010 separates the documented UFS backing access from EXP-007's observed fixed-procedure START and the untested A-10 route. OSE-103's registry boundary excludes the ADMIN shell user. OSE-101 specifies `JSCBAUTH` clearing points and an actual-bit guest test, while retaining unhandled ABEND persistence as an open lab risk. The §10 answers now qualify the no-identity and partial-card cases and give the exact Hercules pin and C compiler-mode limits. The changed documents do not introduce a broader security or runtime claim.

The project owner delegated the following decisions to this reviewer on 2026-12-02:

1. **M0b passes as the OSE feasibility baseline**, and combined M0 is complete. The UFSD guest result and documented identity/execution feasibility satisfy spec §5. This is not a security or multi-user gate: P-4..P-6, negative tests, upstream defaults, UFSD defects and M2/M3 measurements remain open. M3 remains non-waivable.
2. **Accept ADRs 0009–0011 as written after r2.** In particular, M1's single-user lab shell runs as an ADMIN-class user authorized through SVC 244. Clearing `JSCBAUTH` limits accidental authority retention and is not a boundary against that user. ADR 0011 accepts an identity direction, not SVC implementation approval; OSE-017 and P-4..P-6 still gate code.
3. **Amend spec §2's RAKF row** to the installed v2.1.0 pin `941b07dc`, with the MVS-sysgen redirect and unresolved partial-card case stated.
4. **Release the M1 queue subject to card dependencies.** OSE-101 is READY now. OSE-102 and OSE-103 wait for OSE-101 VERIFIED/MERGED; OSE-104 waits for 102/103; OSE-105 waits for 101..104. `tasks/README.md` permits READY only after dependencies are VERIFIED/MERGED or an early subset is named; these cards name no such subset.

Checks: `git diff --check d67c446..bb80178` RC 0; `python scripts/check_repo.py` RC 0 before and after decision edits; `git diff --check` RC 0 after decision edits. No guest or host suite rerun (r2 changes are documents/cards only), negative test, profile change, merge, or push. The prior saved UFSD rerun and r1 evidence were used; no new runtime acceptance is claimed. The disposable `ose-g010-a` was removed after the review under a guest lease; see `docs/status.md`.
