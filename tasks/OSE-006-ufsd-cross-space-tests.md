# OSE-006 — UFSD cross-address-space filesystem tests
Status: IMPLEMENTED (r1 findings R06-1..3 addressed; run 20261130T175717Z-15258 T001–T008 PASS; focused re-review next)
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
    - of the default users, only the ADMIN-group users tested (MVSCE01, IBMUSER) can be UFSD clients; MVSCE02 (USER) is refused. RAKF also grants SVC244 READ to STARTED, STCGROUP and UFSROOT (configured, not tested);
    - same-file writers silently overwrite each other;
    - error codes: an over-long name gives 28 and an over-long path gives 20, never 64.
- **Known defects / blockers:**
  - **Upstream behaviour, confirmed on the guest:** a client that ABENDs keeps its session and open fd, and `SESSIONS PRUNE` releases 0 (U-5.5 confirmed; supports U-5.6. The likely reason, not measured, is that the batch ASID is the initiator's). This makes G-4/G-14 resource leaks reachable by normal failures.
  - Not data corruption, so no escalation trigger. Behaviour matches OSE-005 everywhere tested, so no audit question is reopened.
  - An upstream issue draft can be added to the human's outreach list (status "Upstream reports"); not drafted or sent.
- **Next action:** independent review, standard tier: rerun `make test-guest`, check the diff and the research note.
- **Usage/cost:** not recorded; local-only.
## Independent review and gate result

### Scheduling amendment — 2026-11-27
Human direction: prioritize the reusable MVP development platform. This task remains BACKLOG until M0a acceptance recorded in OSE-014. Existing technical acceptance criteria and security requirements are unchanged; reuse the accepted platform when work starts.


### Independent review — 2026-11-30 (standard tier)

Reviewed aec9683 against fffa4da in isolated branch/worktree `review/OSE-006-r1` / `artifacts/review/OSE-006-r1`. **Changes requested on pass criteria, R06-1/R06-2 (P2), plus R06-3 documentation (P3).** The live repeat and complete host-suite results are recorded below after completion. No product source fixes made. The criteria reproductions replay existing redacted author results through the actual t007/t008 functions, with only the selected evidence changed and sleep/waits replaced; they do not change UFSD or a real guest.

**R06-1 [P2] — fail T008 on lost acknowledged data or corrupt cancellation read-back (`tests/guest/ufsd/ufsd_guest.py:508–509, 539–543`).** After P, the only file-integrity gate is CHECKLOOP.bad==0: an empty file is considered intact even when the writer acknowledged22528 bytes. After C, the cancel.dat CHECKLOOP is only noted, with no corruption gate at all; only the unrelated persistent file is asserted. Independent intact T008 replay passes; changing the P read-back/STAT to an empty file (bytes0/chunks0/bad0) still passes all8 checks with the writer's acknowledged data unchanged. Changing C's CHECKLOOP.bad from0 to1 also still reports PASS. Both violate the card's corruption/taint/escalation rule and can conceal failures in the file actually being exercised. Require valid read-back evidence for both files, reject torn chunks, and correlate retained size/content with acknowledged writes; missing/error evidence must not certify integrity. Corruption must cause failure and the required taint/evidence/escalation handling. Add intact, empty/truncated and torn-result regressions. The helper also records full successful LOOP reports without failing: do not prescribe a particular client error if a server legitimately drains work, but record evidence that the requested stop/cancel occurred while the operation was active. Evidence: `criteria-replay.py`, `criteria-replay-results.json`, `criteria-replay-output.txt`.

**R06-2 [P2] — require actual overlap before T007 can pass (`tests/guest/ufsd/ufsd_guest.py:443–453`).** The driver computes overlap but stores it only through note(). The final three data checks also pass after serial execution. Independent replay reordered each pair's console events to start A/end A/start B/end B; both overlap observations become false, yet the actual t007 function still reports PASS with no failed check. Require verified start/end evidence showing both jobs overlapped for both same-file and different-file runs, together with usable writer results; otherwise fail the acceptance run (an unproven/informational status must not count as PASS). Add a serial-event and missing-event regression. Intact replay currently shows both pairs overlapped and passes; the finding is the acceptance guard, not a claim that the author's actual jobs were serial. Evidence: same criteria-replay files.

**R06-3 [P3] — match research claims to measured identities and successful creates (`docs/research/2026-11-30-ufsd-guest-tests.md:28,73`).** The “only users in RAKF group ADMIN” statement exceeds the jobs' evidence (two successful ADMIN identities and rejected MVSCE02/USER). The same note and pinned Sysgen profiles.conf:35–39 also grant SVC244 READ to STARTED, STCGROUP and UFSROOT; qualify the observation to the tested default users and preserve those configured grants for OSE-007, including the card/status/driver wording. The inode limits row also reports61 one-byte files before NOINODES, but both the author's and reviewer's FILL results report files=61,total=60,last_written=0, and F060 fails:60 successful files plus the61st refused attempt. Correct that row; the results table's “61st create fails” is accurate. No authorization-policy change or expanded security test is requested in OSE-006.

T006's pass criteria are adequate on inspection: do_fill retains every acknowledged write count, stats and reads every created file, recomputes its expected prefix hash, and reports mismatches through FILLCHECK.bad; the host also requires an exhaustion error of44 or48. Independent intact replay passes both block/inode cases, while bad read-back and a missing write error each fail. This is not a finding against T006. Pinned UFSD client/libufstst.c:82 uses the same clib_apf_setup call; no new server or privilege mechanism was introduced. The research note labels the retained ABEND session/FD and PRUNE0 as observed, and explicitly labels the initiator/ASID explanation an inference rather than a measurement; retain that distinction.

Scope audit: all55 vendored platform files match their manifest. Changes are within the card's test/program/JCL/Makefile/research scope, plus the documented and justified host parser-test exception. Research index/status/usage edits satisfy normal repository record requirements. Existing pinned toolchain/libc prerequisites were copied into the isolated worktree and all1197 files verified byte-identical (no fresh compiler build claimed); UFSTEST itself was independently rebuilt and both module/XMIT match the author's bytes (scope-build-audit.json).

Independent guest resource: new `ose-review-006-r1` (absence checked before use), restored by the shipped script from verified snapshot h009-base-20261127t165549z-1614 with an enforced tool lease; live container label matched that lease's hash. The author's ose-g006-a/reference guests and baseline snapshot were not changed. GNU Make is installed as gmake.exe on this host; it executed the actual Makefile test-guest target. The initial bare make invocation returned127 before any guest start (make-not-found.txt/.rc).

Startup intervention: phase1 initially remained in an enabled wait with no hardcopy output. A display-only PSW query showed070E0000/IA0, enabled wait. One blank MVS console reply (the same action intended by the startup script's HAO rule) then allowed IPL to proceed. Evidence: ipl-console-reply.txt, psw-result.txt and subsequent progress JSON. The missed automatic reply's cause is unconfirmed; this was an operator-assisted repeat, not an unattended first-attempt pass. No source or guest configuration was modified to recover it.


Independent completed run: `20261130T165000Z-11921`, gmake.exe test-guest RC0, T001–T008 PASS; phase1 rc0 (691s including the assisted startup), phase2 rc0 (138s, no intervention). Both Hercules RC0, no quit fallback, clean shutdown messages present, tainted=false. The guest was restored once to new ose-review-006-r1 under lease; one blank console reply was required in phase1, so an unattended first-attempt bootstrap is not claimed. The module and XMIT hashes match the author. Export verification succeeded for each phase.

Manual audit beyond the weak gates: both T007 writer pairs actually overlapped in this repeat. T008's P and C read-backs each contain43 intact512-byte chunks (22016 bytes), exactly matching the bytes those writers acknowledged; the persistent150000-byte file also matches. No actual corruption or unexpected server ABEND was observed. Client ABEND leaves1 open fd in a session; PRUNE releases0: the leak is observed, while the initiator/ASID explanation remains a source-supported hypothesis, not an independent ASVT measurement. T006 reproduces2068480 total bytes before NOSPACE and60 successful one-byte inode-test files, followed by NOINODES.

| Independent command/check | RC | Result |
|---|---|---|
| Existing pinned toolchain/libc copied into this worktree; UFSTEST build via test-guest |0|1197 prerequisite files byte-verified; fresh UFSTEST and XMIT byte-identical to author |
| gmake.exe test-guest, DASD_VOLUME=ose-review-006-r1, OSE_SNAPSHOT_DIR pointing to the shared verified baseline |0|T001–T008 PASS; phase1 rc0/phase2 rc0, clean shutdowns; one phase1 console-reply intervention recorded |
| Pinned test-sources.sh; full host suite |0,0|**218/218 passed, no skips**, including10 new UFSD host tests |
| criteria-replay.py |0 (defect reproduction assertions)|Intact T007/T008 pass; serial T007, empty acknowledged P read-back and torn C read-back wrongly pass |
| fill-replay.py |0|Intact block/inode T006 cases pass; bad read-back and missing error each fail correctly |
| scope/build audit |0|55 vendored files unchanged; allowed paths and host-test exception checked; fresh test-client bytes reproduce |
| evidence-audit.py |0|Actual guest results/integrity/leak audited; no credential-string matches in scanned shareable evidence after the noted host-log sanitization |

Research note checked against author and independent evidence: its session-leak observation and explicitly qualified PRUNE explanation are supported at the stated confidence. Timing/chunk counts are run-specific (author P44/C43, reviewer P43/C43); no exact count reproducibility is claimed. R06-3 captures the two factual wording/count corrections. Preserving positive results does not close the false-pass findings.

Privacy/provenance: the host-suite diagnostic output contained a default-credential substring (also used as a qualifier in this environment). Its raw original is kept only in `artifacts/private-review-ose-006/host-tests-raw.txt`, excluded from shareable evidence. The sanitized host-tests.txt and original/clean SHA256 mapping in host-tests-redaction.json preserve provenance; no value is printed or committed. Author/reviewer guest exports and the shareable review evidence scan contain0 matching files. The separate brief evidence-audit lease was released after its read-only helper completed. No containers or leases remain; reviewer volume ose-review-006-r1 is retained stopped, untainted, for follow-up. No source fix, guest configuration change, upstream issue/message, main merge, push or publication.

Next: correct R06-1/R06-2 criteria and add intact/damaged-evidence tests, correct R06-3 research wording, then focused re-review. Keep this actual positive guest evidence. The startup reply should be tracked as a platform reliability observation (cause unconfirmed), not silently represented as an unattended pass. Other OSE-005 follow-ups remain as the author disclosed; no scope expansion or security gate acceptance is made here.

Final repository/whitespace checks RC0. Reviewer shareable manifest `artifacts/evidence/review-ose-006-r1/REVIEW-SHA256SUMS`:64 files, SHA256 `808bb04a1770fd87899118e39dacee3d0729e35390e89354f7e3c95e97875cfc`. Includes sanitized reviewer/guest evidence and test-client binaries; excludes raw host diagnostic original, credential file, snapshot and guest image. All64 hashes rechecked before commit.


### Rework after review r1 — 2026-11-30 (coordinator)

All three findings addressed; ready for focused re-review.

- **R06-1 (T008).** The pass criteria now compare what is on disk with what the writers were told, for both the `P UFSD` and the `C UFSD` file (`ut.interrupted_write`). Each needs:
  - console evidence that the operator command reached MVS between the writer's `UFST900I` start and `UFST901I` end;
  - the writer's LOOP record (acknowledged bytes, whole chunks);
  - a valid STAT and CHECKLOOP read-back;
  - no torn or misplaced chunk, STAT size equal to the bytes read, every acknowledged byte retained, and at most the one unacknowledged in-flight chunk beyond that.

  A writer that completes because the server drained its work is not a failure; no client error is prescribed. The 100 bytes the ABENDed HOLD client acknowledged must also read back with their known sha256. Lost or damaged acknowledged data sets `Test.corrupt`. The driver then marks the phase tainted (exit 1) and records a "DATA CORRUPTION … escalate" note. Missing evidence fails the test without being called corruption.
- **R06-2 (T007).** Overlap is now a check, for both pairs: both start and both end messages must be present, and each writer must start before the other ends (`ut.overlap`). Each writer's LOOP must also show all 150 chunks acknowledged without error. Every read-back must hold exactly 150 whole, correctly placed chunks of the expected tags (`ut.loop_file`); a failure there counts as corruption.
- **UFSTEST.** CHECKLOOP now also reports `misplaced`, the whole chunks whose counter is not their index. The client was rebuilt; the build stays reproducible, and the module and XMIT sha256 are in `artifacts/evidence/ose-006/build/sha256.txt`.
- **R06-3.** The ADMIN wording now names the tested identities and keeps the configured SVC244 grants (STARTED, STCGROUP, UFSROOT) for OSE-007. This covers the research note, this card, status and the driver docstring. The inode row now reads 60 successful creates and a refused 61st. The card and status now call the initiator explanation of the leak "likely, not measured".
- **Regressions.** 23 new host tests in `tests/host/test_ufsd_guest.py`:
  - unit tests of `overlap`, `loop_complete`, `loop_file` and `interrupted_write`;
  - the driver's real `t007` and `t008` run on a fake guest: intact passes; serial events, missing events, a torn same-file read-back, an empty `P` file (acknowledged data lost), a torn `C` read-back and missing console evidence each FAIL, and the corruption cases taint.

  The new checks were also applied to the console log of the earlier run `20261130T161317Z-6120`: both pairs overlapped and both interrupted files pass.

| Command | RC | Result |
|---|---|---|
| `sh tests/guest/ufsd/run.sh` (builds, leases, restores `ose-g006-a` from `h009-base-20261127t165549z-1614`) | 0 | run `20261130T175717Z-15258`: T001–T008 PASS, phase1 rc 0 (233 s), phase2 rc 0 (134 s), both shutdowns clean, tainted=false, no operator assistance. T007: both pairs overlapped. T008: P and C each 44 chunks acknowledged = 22 528 bytes retained, misplaced 0. Lease released, no containers left. |
| password scan of the run's 11 evidence files, values read inside the tools container from the volume's `users.conf`, counts only | 0 | 0 files contain any of the 3 passwords |
| `python -m unittest discover -s tests/host -v` | 0 | 241 tests OK (218 before + 23 new) |
| `python scripts/check_repo.py`; `git diff --check` | 0; 0 | OK; clean |

The reviewer's phase-1 enabled wait was not seen here. Both IPLs completed unattended in 8–9 s. The cause of the reviewer's wait is still unconfirmed and is tracked as a platform reliability observation.
