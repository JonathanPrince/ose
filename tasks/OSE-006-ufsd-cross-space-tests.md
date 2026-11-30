# OSE-006 — UFSD cross-address-space filesystem tests
Status: IMPLEMENTED
Milestone: M0b (after reusable platform gate)
Dependencies: OSE-014 (M0a independently accepted with human gate approval); OSE-003, OSE-004, OSE-005 (OSE-009 strongly preferred for snapshot and restore)
Owner: coordinator
Risk: medium
Model tier: standard
Reviewer tier: standard
Budget: local-only
Branch: task/OSE-006-ufsd-tests
Guest resources: lease required; uses a disposable DASD copy only
Baseline commit: fffa4da

## Goal and non-goals
Goal: show through guest tests that the installed UFSD serves at least two independent clients in separate address spaces correctly and persistently. Also characterize its failure behavior. This covers the M0 gate item "UFSD read/write across two guest clients".
Non-goals: fixing UFSD (record defects as upstream issue drafts), security enforcement (OSE-007 plans it).

## Inputs and primary references
`docs/interfaces/ufsd-observed.md` (OSE-005), the OSE-004 harness, spec §3.3 and §6.

## Allowed files / interfaces
`src/utils/ufstest/` (test programs only), `jcl/ufsd-tests/*`, `tests/guest/ufsd/*`, `tests/fixtures/ufsd/*` (marked binary), `Makefile` (test-guest), `docs/research/YYYY-MM-DD-ufsd-guest-tests.md`, this card.

## Acceptance tests (commands and expected outcomes)
Each test has an ID (`T-UFSD-NNN`), runs as a guest job or TSO session, and has RC and output parsed by `make test-guest`:
1. Client A (batch job, user 1) writes a file and client B (another job or TSO session) reads back identical bytes.
2. A byte round trip of all 256 values plus embedded NULs, compared by sha256 on both sides.
3. Persistence: write, clean shutdown, IPL, read back identical data.
4. Long names, deep paths and directory iteration, with the observed limits recorded.
5. Partial and large writes across record or block boundaries, and append and seek behavior.
6. A full filesystem: the error is reported and nothing is silently truncated.
7. Concurrent writers to the same and to different files: record what happens.
8. UFSD stopped mid-operation, and a client ABEND while holding a handle: record server state and recovery.
Every test outcome is recorded, failures included. A failing test stays failing.

## Escalation triggers
Data corruption or server ABEND → capture the dump, mark the DASD as tainted, escalate to standard review and draft an upstream issue. Behavior that contradicts the OSE-005 audit → reopen the audit question.

## Handoff
All eight acceptance tests run on a guest and pass. Two clients (MVSCE01 and IBMUSER batch jobs, each its own address space) share UFSD correctly and persistently, and failure behaviour is recorded. Findings: [docs/research/2026-11-30-ufsd-guest-tests.md](../docs/research/2026-11-30-ufsd-guest-tests.md).

- **Changed files** (branch `task/OSE-006-ufsd-tests`):
  - `src/utils/ufstest/ufstest.c`: the test client UFSTEST. It is linked with libufs from the pinned UFSD source, self-authorizes through SVC 244 like upstream LIBUFTST, runs SYSIN commands and prints `UFST` result lines with sha256.
  - `tests/guest/ufsd/build.sh`: reproducible build with the pinned toolchain image and stamps; ufsd fetched at its lock commit.
  - `tests/guest/ufsd/ufsdtest.py`: patterns, decks and parser.
  - `tests/guest/ufsd/ufsd_guest.py`: guest driver, two phases.
  - `tests/guest/ufsd/run.sh`: lease, restore of the baseline into a disposable volume, both phases, summary.
  - `jcl/ufsd-tests/deploy.jcl`: the HELLO deploy job with UFSTEST names.
  - `Makefile`: `test-guest` runs the suite.
  - `tests/host/test_ufsd_guest.py`: 10 host tests. **Outside the card's file list**: host tests live in `tests/host`, and the parser needs one.
  - Research note and index row; this card; `docs/status.md`; `tasks/usage.jsonl`.
  - Vendored platform files are unchanged.
- **Commands run, RC, evidence:**

| Command | RC | Result |
|---|---|---|
| host gcc cross-check of the C patterns and sha256 against `ufsdtest.py` | 0 | 4 of 4 match (B 4096, R 100 000, Z 1000, empty) |
| `sh tests/guest/ufsd/build.sh`, twice | 0 | byte-identical rebuild; final build UFSTEST.xmit sha256 in the run's `summary.txt` |
| `python -m unittest discover -s tests/host` | 0 | 218 tests OK (208 before + 10 new) |
| `python -I scripts/check_repo.py`; `git diff --check` | 0; 0 | OK |
| `sh tests/guest/ufsd/run.sh` (= `make test-guest`), final run `20261130T161317Z-6120` on `ose-g006-a` from `h009-base-20261127t165549z-1614` | 0 | T001–T008 PASS; phase 1 260 s, phase 2 154 s; both shutdowns clean; no unexpected UFSD ABEND; lease released |

  - Evidence (local, gitignored): `artifacts/evidence/ose-006/guest/runs/20261130T161317Z-6120/` (`summary.txt`; per phase `console.txt`, `*-result.json`, `*-mvslog.txt`, `*-prt00e.txt`, `*-hercules.log`, exported with a verified sha256 manifest) and `artifacts/evidence/ose-006/build/`.
  - Each IBMUSER, MVSCE01 and MVSCE02 password string was searched for in every file of the final run: 0 files contain one.
  - Earlier runs are kept, each failure fixed in the harness, not in UFSD:
    - `20261130T150403Z-1801`: a lost `S UFSD`.
    - `20261130T151738Z-2205`: inode exhaustion from the T004 layout, a lost card-reader deck, and a weak T008 check.
    - `20261130T154724Z-2856`: the T003 listing count missed `.`/`..`, the taint rule counted our own `C UFSD`, and the ABEND lost the SYSPRINT block.
    - `20261130T155612Z-3185`: all PASS; the raw Hercules log was not yet redacted.
- **Tests not run and why:**
  - **Card scope:** client B is a batch job; no TSO session (the card allows either).
  - **OSE-005 items assigned to OSE-006 but not in the card's eight tests:** unmount with open handles (G-6, U-7.5), a client cancelled while it waits in the router (U-5.7), and I/O failure during truncate or unlink (G-15). Proposed follow-up: a card for G-6 and U-5.7, which needs a second scratch disk to unmount.
  - **Repeat:** no second host or independent repeat yet (review).
- **Decisions / ADRs:** none.
  - Observations for OSE-007, OSE-010 and the OSE broker design:
    - only RAKF group ADMIN can be a UFSD client on the pinned image;
    - same-file writers silently overwrite each other;
    - error codes: an over-long name gives 28 and an over-long path gives 20, never 64.
- **Known defects / blockers:**
  - **Upstream behaviour, confirmed on the guest:** a client that ABENDs keeps its session and open fd, and `SESSIONS PRUNE` releases 0 (U-5.5 confirmed; supports U-5.6, because the batch ASID is the initiator's). This makes G-4/G-14 resource leaks reachable by normal failures.
  - Not data corruption, so no escalation trigger. Behaviour matches OSE-005 everywhere tested, so no audit question is reopened.
  - An upstream issue draft can be added to the human's outreach list (status "Upstream reports"); not drafted or sent.
- **Next action:** independent review, standard tier: rerun `make test-guest`, check the diff and the research note.
- **Usage/cost:** not recorded; local-only.
## Independent review and gate result

### Scheduling amendment — 2026-11-27
Human direction: prioritize the reusable MVP development platform. This task remains BACKLOG until M0a acceptance recorded in OSE-014. Existing technical acceptance criteria and security requirements are unchanged; reuse the accepted platform when work starts.
