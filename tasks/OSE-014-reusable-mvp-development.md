# OSE-014 — Reusable MVP development platform, export and M0a gate
Status: MERGED (VERIFIED; human M0a acceptance 2026-11-28; ADR-0007/0008 accepted; published as mvp-dev v1.0.0; K14-IO1 deferred)
Milestone: M0a (first deliverable, spec §5.1)
Dependencies: OSE-009 VERIFIED or MERGED; accepted inventory, pins and build/deploy/toolchain baseline (OSE-002, OSE-003, OSE-004, OSE-012, OSE-013). No OSE-010/006/007/008 dependency.
Owner: coordinator session (standard tier)
Risk: medium
Model tier: standard
Reviewer tier: standard
Budget: local-only unless explicitly approved
Branch: task/OSE-014-reusable-mvp-development
Guest resources: lease required for package installation and guest tests
Baseline commit: 874dbcc (main, after OSE-009 merge)

## Goal and non-goals
Generalize and independently verify the existing build/deploy/test tooling, add a real MVP package workflow and package project configuration, and extract the development foundation into a separate repository suitable as a base for other MVS/CE MVP package projects. OSE uses the same foundation. Implement spec §§1.1, 4.1 and 5.1. Do not build another package manager or require OSE runtime services. Repository creation/publication and releases remain a later human-approved action.

## Inputs and primary references
Spec §§2, 4–6, 8–9; ADRs 0002–0006; dependencies.lock.json; OSE-003/004/009 runbooks and review evidence. Verify the MVP package format and installation path from the pinned MVP sources. XMIT RECEIVE by itself is not MVP acceptance.

## Allowed files / interfaces
Extraction manifest and staging tree under ignored artifacts; shared build/deploy/test harness, example package layout, packaging recipes, relevant runbooks, spec references and this card. Select concrete source/test paths within that scope and document the versioned consumption interface when claiming; any new dependency/interface decision needs an ADR. Do not modify OSE runtime behavior as part of extraction.

## Acceptance tests (commands and expected outcomes)
Use spec §5.1 as the acceptance checklist. Record exact commands, RCs, guest configuration, pins and evidence when implemented:
1. Independent clean-checkout build/deploy/batch/TSO/recovery repeat; all expected checks pass and negative paths fail.
2. A real MVP package installs through the documented MVP path on a disposable guest and passes listing/runtime checks; supported repeat installation and recovery are verified.
3. A second independent MVP example builds, packages, installs and passes guest checks through configuration/package files without shared harness source changes or OSE runtime services.
4. Export manifest, license/provenance review, supported-host matrix, isolated credentials/evidence and redistribution exclusions checked.
5. Independently validated standalone extracted tree with no private cache or OSE checkout/runtime dependency; foundation version/maintenance and OSE consumption plan documented.
6. Independent reviewer signs all spec §5.1 results; human accepts M0a in this card before OSE-006/007/008 start. Repository destination, publication and release remain separate human decisions; no published repository is required to establish the technical gate.

## Escalation triggers
Uncertain MVP install semantics or redistribution rights; new dependency; interface/versioning decision; privileged guest behavior; failed independent review. No publication until the human approves its concrete contents and destination.

## Handoff
- Changed files / commits: specification amendment and this follow-up card added on 2026-11-27 at the user's request; extraction not started.
- Commands run, RC, evidence paths: `python -I scripts/check_repo.py` -> RC 0; `git diff --check` -> RC 0 for the specification amendment. These validate documentation structure only.
- Tests not run and why: all export/guest/package acceptance tests; task is BACKLOG pending OSE-009 acceptance; it does not wait for the OSE-specific M0b gate.
- Decisions / ADRs: user direction 2026-11-27 to reuse the development environment as a separate base repository for other MVP package projects. No new dependency or ABI selected.
- Known defects / blockers: OSE-003/004 build/deploy findings are closed in merged work; generic isolation/recovery, the MVP package workflow, second-project reuse and standalone export still need demonstration.
- Next action: complete and accept OSE-009; then claim this card, generalize the harness, implement/test MVP packaging and the two examples, validate the standalone export, and obtain M0a review/human gate acceptance before new OSE-specific tasks.
- Usage/cost if available: not metered.

## Independent review and gate result
Pending; no claim that export acceptance has passed.

### Platform-first amendment — 2026-11-27
The human moved this deliverable ahead of remaining OSE-specific work. OSE-014 is no longer a post-OSE-010 follow-up: it owns the M0a technical gate and depends only on generic baseline/recovery work. Configuration must move package-specific names, data sets, credentials selection, artifact pins and expected output out of shared code; generic command defaults must operate on a selected package project. The existing HELLO recipe becomes an example/consumer, and the second example proves reuse. New dependencies or a selected public interface still require an ADR when designed. No implementation or export acceptance is claimed by this planning change.

Planning validation for the platform-first amendment: `python -I scripts/check_repo.py` RC 0; `git diff --check` RC 0; inline Python assertions of 009 → 014 → 006/007/008 → 010 dependencies and retained M3/no-host-mock gates RC 0. No implementation/host-suite/guest acceptance tests were run for this documentation and placeholder-label change.

### Claim and design decisions — 2026-11-27 (author)
Claimed at 874dbcc on `task/OSE-014-reusable-mvp-development`. Research `docs/research/2026-11-27-mvp-package-workflow.md` reads the pinned MVP's package format and install path. Three design questions went to the human; the chosen options are recorded in ADR-0007 (Proposed):
1. Package registration: MVP patch P-02, an offline `UPDATE` without `git pull`, applied to the guest's pinned MVP clone and offered upstream. Install stays `RX MVP INSTALL` / `EXEC MVP,INSTALL=`.
2. Install identity: MVSCE01 (ADMIN), credentials read at run time and redacted; runtime checks as MVSCE02.
3. Examples: two C programs, both MVP XMI packages (HELLO, and a second independent program).

Planned work, in order: (a) P-02 with pin/patch verification and tests; (b) package configuration and the shared build/package/install/test harness, generalised from the OSE-004 tooling; (c) the two examples, installed through MVP on disposable guests under OSE-009 leases, with repeat-install and snapshot-restore recovery; (d) the extraction manifest, standalone export tree, provenance and host matrix; (e) independent review and human M0a acceptance.

### Progress — 2026-11-27 (author)
- (a) **MVP patch P-02 done** (080d001): `upstream/mvp/patches/0001-offline-update-without-git-pull.patch` and `upstream/mvp/MANIFEST.md`; the `mvp` lock entry lists it. Host tests T-MVP-001..004 run the real MVP script at the pin with subprocess stubbed: patched with `git_pull = no` makes no git call, while the default and the unpatched script still pull.
- Research: REVIEW's payload decoded. An MVP XMI package with a load module is an XMIT of an FB/80 PDS whose `LOAD` member is a nested binary XMIT, which `#001JCL` RECV370s into its target. The pinned `xmit370` cannot build binary members.
- Fourth decision (human): a platform writer around xmit370, recorded in ADR-0007 decision 4. **`scripts/lib/pkgxmit.py` done**: in the toolchain image, a package of `#001JCL` (text) and `LOAD` (HELLO.xmit, binary) built twice gave byte-identical output (`40c0d7d0…`). `file370 -v` decodes `MVP.STAGING` FB/80 with both members (LOAD 1090 lines), and all 1090 binary records are present in order. Host tests `tests/host/test_pkgxmit.py`: 12 pass.
- Next: package configuration and the shared harness (build → package → register with offline UPDATE → `EXEC MVP,INSTALL=` as MVSCE01 → runtime checks as MVSCE02), then the two examples on disposable leased guests.

### Progress — 2026-11-27 (author): harness and both examples, guest-verified
- **Package harness** (spec §4.1: shared code apart from package configuration):
  - `examples/<pkg>/package.ini` holds everything package-specific: MVP name, version, description, sources, module, target library and volume, expected batch and TSO results.
  - `scripts/build.sh package DIR` runs `scripts/pkg/pkg.py` in the pinned toolchain image. It produces the load module and its XMIT, the install job from the shared template `scripts/pkg/install.jcl`, the MVP `cache` line, `desc/NAME` and the `packages/NAME` payload (`pkgxmit`), plus `manifest.json` with every sha256.
  - `scripts/pkg-guest.sh install|check-absent NAME` takes the OSE-009 lease and runs `scripts/guest/mvp_guest.py` via `guest_run`, with verified evidence export. Credentials are read at run time and redacted.
- **Examples:**
  - `examples/mvp-hello` (HELLOC, `SYSGEN.HELLOC.LOAD`, from `src/utils/hello/hello.c`);
  - `examples/mvp-tally` (TALLY, `SYSGEN.TALLY.LOAD`, its own `src/tally.c`: prints `TALLY WORDS=<n>`, RC = n).

  Built through the harness, HELLO and HELLO.xmit reproduce OSE-004's recorded hashes (`81757408…`, `0e69e9fa…`), and a TALLY rebuild is byte-identical.
- **End to end:** `BASE_SNAPSHOT=h009-base-20261127t165549z-1614 sh tests/integration/mvp/mvp_e2e.sh` → **RC 0, 10/10 RESULT ok, 38/38 CHECK ok** (`artifacts/evidence/ose-014/e2e/20261127T191811Z-697/`, `SHA256SUMS` 12 entries, `febb3860228f51409095eea15f8af3db36049c1b96dd606065b97d9aa84b9f5d`). For each example: build; clean guest from the baseline; then the install.
  - Install: P-02 applied to the guest's pinned MVP clone. `EXEC MVP,ACTION='UPDATE'` printed `MVP103I - git pull skipped` and the clone stayed at the pin. `EXEC MVP,INSTALL=NAME` ran as MVSCE01.
  - Every job MVP submitted (receive job and `#001JCL`) ran in this install with all steps 00000. The module is in the target library, the package is in `MVP.PACKAGES`, and there is exactly one `MVP.MVPDB` record.
  - Runtime as MVSCE02: batch RC and exact output (HELLOC `0004` / `OSE-004 HELLO RC=4`; TALLY `0003` / `TALLY WORDS=3`), and TSO CALL output (`RC=7`; `WORDS=5`).
  - A repeat install left one record and the module.
  - Then restore of the baseline (the recovery path, since MVP has no uninstall), after which the library is not cataloged and there is no `MVP.MVPDB` record.
- **Upstream MVP defect found** (research note): `MVP999E - ERROR - CANNOT CHECK JOB LOG` on every install, 3 of 3. `GET_JOBNUM` returns -1 without a retry, so MVP checks `#001JCL` against job number -1 and could accept a stale job of the same name. The install step still ends RC 0000. The harness tolerates only this exact text, and only when its own check of the MVP-submitted jobs passes. Any other `MVP999E` fails. Reporting upstream needs human approval.
- Errors of mine, caught and fixed before acceptance:
  - job-name reuse would have matched an earlier `$HASP395`;
  - spool slicing by job name lost output;
  - `members_listed` read into the next LISTDS block, which made both first "absent" checks fail until fixed (regression test from that spool);
  - a whole-environment patch in a new test (R09-6 repeat), replaced.
- Host: `python -I scripts/check_repo.py` RC 0; `python -I -m unittest discover -s tests/host` RC 0 (158 tests).
- Next: (d) runbook for package projects; extraction manifest and standalone export tree; provenance, notices, host/toolchain matrix and known limitations; then (e) independent review and the human M0a acceptance.

### Progress — 2026-11-27 (author): (d) runbook, export and standalone validation
- **What was added:**
  - **Runbook:** `docs/runbooks/mvp-package-development.md` (a7dcdd7).
  - **Extraction file set:** `scripts/export/files.txt`, 52 explicit paths.
  - **Export tool:** `scripts/export/export.py`. It stays in OSE and is not exported. It refuses:
    - a dirty tree;
    - a missing path;
    - a forbidden path: `artifacts/`, `tasks/`, `.claude/`, `docs/status.md`, or a path outside the repository;
    - any literal `PASSWORD=` value.

    It generates `README.md`, `THIRD-PARTY.md` (every lock component, with its licence and redistribution status), `HOSTS.md` (verified on Windows only), `LIMITATIONS.md`, `Makefile`, `VERSION` and `MANIFEST.json` (source commit and the sha256 of every file).
  - **Third-party content:** none is copied; every component is fetched at its pin.
  - **Host tests:** `tests/host/test_export.py`.
- **Standalone validation 0.1.0 (a7dcdd7): FAILED at sysgen.**
  - What passed first: host tests (110, 17 skipped), toolchain, libc, both packages, the Hercules image and doctor.
  - Then `sysgen.sh run` gave RC 1 after 4 s: it found an empty `artifacts/cache/src/sysgen/.git`.
  - Cause: the negative-pin harness test ran the real `sysgen.sh` with a fake `git` against the real source cache. That cache was always populated in OSE, so the fault never showed there.
  - Fixed in 13bf9cc: the cache can be overridden (`OSE_CACHE_DIR`), and the test uses a temporary cache and asserts where its fake clone went.
  - The tree was kept as `../mvp-devkit-0.1.0-failed-validation`.
- **Standalone validation 0.1.1 (13bf9cc): PASSED, RC 0, 2026-11-27 19:59–21:08 UTC.**
  - Run entirely inside a fresh `../mvp-devkit-0.1.1` with fresh clones; no OSE checkout, cache or image layer was used. Only the pinned base images and Debian snapshot were fetched.
  - Steps and results:

    | Step | Command | RC | Time |
    |---|---|---|---|
    | host tests | `python -I -m unittest discover -s tests/host` | 0 | 110 run, 17 skipped, 95 s |
    | toolchain | `sh scripts/build.sh toolchain` | 0 | 173 s |
    | libc | `sh scripts/build.sh libc` | 0 | 81 s |
    | HELLOC package | `sh scripts/build.sh package examples/mvp-hello` | 0 | |
    | TALLY package | `sh scripts/build.sh package examples/mvp-tally` | 0 | |
    | Hercules image | `sh scripts/host/hercules-image.sh` | 0 | 279 s |
    | doctor | `sh scripts/doctor.sh` | 0 | |
    | sysgen | `DASD_VOLUME=mvpdk-sysgen-1 sh scripts/sysgen.sh run` | 0 | 2981 s |
    | snapshot | leased `snapshot create --name mvpdk-base` | 0 | |
    | end to end | `BASE_SNAPSHOT=mvpdk-base VOL=mvpdk-e2e sh tests/integration/mvp/mvp_e2e.sh` | 0 | 528 s, 10/10 RESULT ok, 38/38 CHECK ok |

  - Every package file built in the export is byte-identical to OSE's build. For example, HELLOC payload `8a6b9501…`, TALLY payload `9a51d7f8…`, HELLO `81757408…` (matches OSE-004).
  - Afterwards there were no running containers and no leases. The volumes `mvpdk-sysgen-1` and `mvpdk-e2e` were kept, stopped.
- **Gap found by 0.1.1, fixed in ce332cd:**
  - 13 pin and MVP-patch host tests skipped in the export because they read clones in `artifacts/cache/{sysgen,MVP}` that existed only in the OSE checkout.
  - `scripts/host/test-sources.sh` (`make test-sources`) now fetches both at their pins into the shared source cache through the common pinned fetch, and the tests read from there.
  - Export 0.1.2 (ce332cd): host tests RC 0 (110 run, 17 skipped); `test-sources.sh` RC 0; host tests again RC 0 (110 run, 4 skipped). The 4 skips are the `audit-listing.sh` tests; that script is OSE-only and deliberately not exported.
  - The guest steps were not rerun for 0.1.2: since 0.1.1 the only changes are host tests, the export generator and a new fetch script.
- **Evidence:** `artifacts/evidence/ose-014/export-validation/` (0.1.0-failed, 0.1.1 with e2e and package manifests, 0.1.2-host). `SHA256SUMS` has 40 entries; its own sha256 is `9e7336b380cd26b9b2e5f1ba54f3f43fcc8139d9f60c7db00ec4140a1cafb6e3`.
- **OSE host checks at ce332cd:** `python -I -m unittest discover -s tests/host` RC 0 (169 run, 0 skipped); `python -I scripts/check_repo.py` RC 0; `git diff --check` RC 0.
- **Still open for the gate:**
  - (e) independent review of §5.1 items 1–5, including the licence and provenance review of `THIRD-PARTY.md`: sysgen, MVP and others are UNRESOLVED, so built guest images must not be redistributed;
  - the foundation version and OSE consumption plan (item 5), to be confirmed by the reviewer and the human;
  - human decisions: ADR-0007, the export repository's name, destination, licence and publication, and whether to report the MVP `GET_JOBNUM` defect and offer P-02 upstream.
- **Next action:** independent review of the `task/OSE-014-reusable-mvp-development` branch at ce332cd or later, then human M0a acceptance.

### Independent review — 2026-11-27

Reviewer: Codex, high tier (privileged MVP install path, pinning and export-gate review), independent of author. Reviewed `bf08b98d60475a299305a219d3b1201b6f97d9ec` against `874dbcc` on `review/OSE-014-r1`, separate worktree `artifacts/review/OSE-014-r1`. **Changes requested R14-1..R14-5; no M0a approval.** The positive package workflow works independently from a freshly generated standalone tree. No implementation changes, merge, external repository creation, publication or upstream contact.

- **R14-1 [P2], `scripts/guest/mvp_guest.py:367` — Fail absence verification when the database-reading job fails.** run() records fatal JCL/ABEND failures, but the check-absent path ignores them and does not require the DB step to execute successfully. A replay of the real absent-package spool with DB completion removed and a DB ABEND added still returns RC0/ok=true with no MVPDB record. An unreadable database is not evidence of absence. Require a successful DB read and no fatal job failures; apply the same fatal-failure handling to the other verification/repeat-install jobs. Evidence under reviewer root: `absence-replay.py, absence-replay-results.json`.

- **R14-2 [P2], `scripts/export/export.py:32` — Reject quoted and case-varied literal credentials.** The credential regex deliberately excludes a leading single quote, cannot match a leading double quote, and is case-sensitive. Real committed fixture repositories with single-quoted, double-quoted or lowercase PASSWORD assignments export successfully with their literal test credentials; the unquoted uppercase control is rejected. Cover supported quoting/case/whitespace forms while preserving variable/placeholder handling, and fail before writing the output. No real secret was used or found in this reproduction. Evidence under reviewer root: `credential-guard-repro.py, credential-guard-results.json`.

- **R14-3 [P2], `scripts/build.sh:60` — Pin the toolchain apt repositories as well as the base image.** The compiler image runs plain apt-get update/install from the pinned Debian image without the snapshot source rewrite used by the Hercules/tools images. Directly reading that pinned base image shows active URIs deb.debian.org; the snapshot URLs are comments only. Thus toolchain inputs can drift on a cache miss, contrary to ADR-0006 decision2 and generated THIRD-PARTY.md. Use the locked snapshot configuration for this image and retain installed-version evidence. Evidence under reviewer root: `base-apt-sources.txt, scripts/build.sh image(), generated THIRD-PARTY.md`.

- **R14-4 [P2], `scripts/export/export.py:165` — Make the generic build target select a package project.** The exported build target calls scripts/build.sh all, whose final action always compiles src/utils/hello/hello.c as HELLO. The independent make dry run with DIR=examples/mvp-tally still emits sh scripts/build.sh all. This leaves an OSE-specific recipe in the generic default build path, contrary to spec4.1 and this card's selected-package-default requirement. Route the stable build command through package configuration and keep HELLO as an explicit example/compatibility recipe; compiler/bootstrap already has a separate toolchain target. Evidence under reviewer root: `selected-build-dry-run.txt, scripts/build.sh all/hello cases`.

- **R14-5 [P2], `tasks/OSE-014-reusable-mvp-development.md:138` — Provide the required foundation version and OSE consumption plan.** Acceptance5/spec5.1.5 and spec4.1 require a documented foundation version/maintenance and OSE migration/consumption plan. The handoff still leaves it to be confirmed, and the submitted docs contain no concrete owner/canonical-source, pin/import/update or compatibility strategy. VERSION in an export and its source commit provide provenance but do not explain how OSE and the new repository avoid independently maintained copies. Supply a concrete plan for independent/human review; repository publication is not required to document it. Evidence under reviewer root: `task acceptance5, handoff pending item5, document search`.

Validation (paths relative to this review worktree unless noted):

| Command/check | RC | Result / evidence |
|---|---|---|
| `python -I scripts/export/export.py --out artifacts/standalone --version review-bf08b98` | 0 | clean exact-commit export: 52 copied files, 7 generated. All manifest hashes match; no tasks/artifacts/Git metadata copied; `export.txt`, `export-manifest-audit.json` |
| `PYTHON=python sh scripts/host/test-sources.sh`; `OSE_BASH=C:/Program Files/Git/bin/bash.exe python -I -m unittest discover -s tests/host -v` in review checkout | 0, 0 | pinned test sources fetched; 169 tests passed, none skipped; `test-sources.txt`, `host-tests.txt` and `.rc` |
| Same test-source fetch and host suite in `artifacts/standalone` | 0, 0 | 110 tests: 106 passed, 4 deliberately skipped OSE audit-only entry-point tests; `standalone-test-sources.txt`, `standalone-host-tests.txt` and `.rc` |
| In standalone tree, `sh scripts/build.sh toolchain`; `... libc`; `... package examples/mvp-hello`; `... package examples/mvp-tally` | 0 each | fresh source cache and independent toolchain/libc/packages. cc370/as370/ld370 1.6.3 (802dde1); macros 1035/1035; libc.a d3a422e8...; all six package-file hashes per example match the author's build exactly; per-step logs/RCs and `package-hash-audit.json` |
| In standalone tree, `BASE_SNAPSHOT=h009-base-20261127t171821z-785 VOL=ose-review-014-export-r1 PYTHON=python sh tests/integration/mvp/mvp_e2e.sh` | 0 | 10/10 RESULT and 38/38 CHECK. Both packages built/installed through MVP, listed, batch/TSO run as non-admin, repeat install, baseline restore and absence check. `artifacts/standalone/artifacts/evidence/ose-014/e2e/20261127T220148Z-577/summary.txt`; wrapper `standalone-e2e.txt`/`.rc` |
| Independent audit of four guest result files | 0 | positive verification DB steps actually executed RC0000, fatal job lists empty, independently observed MVP-submitted jobs ended with all steps 00000; `independent-guest-audit.json`. This confirms the current positive result despite R14-1's negative-path defect |
| `python artifacts/evidence/review-ose-014/absence-replay.py` | 0 (reproduction assertions) | real recorded absent-package spool baseline -> RC0; damaged replay with DB completion removed and DB ABEND added -> incorrectly RC0/ok=true. Mocked orchestration, no additional guest mutation; `absence-replay-results.json` |
| `python artifacts/evidence/review-ose-014/credential-guard-repro.py` | 0 (reproduction assertions) | isolated committed Git fixtures: unquoted uppercase test credential rejected, quoted/lowercase literal credentials copied. Synthetic TESTPW only; `credential-guard-results.json` |
| Pinned base-image `cat /etc/apt/sources.list.d/debian.sources` | 0 | active URIs use deb.debian.org; snapshot URLs only comments; `base-apt-sources.txt`. Compared with build.sh and ADR-0006 decision2 |
| Generated Makefile `make -n build DIR=examples/mvp-tally` in toolchain container | 0 | emits `sh scripts/build.sh all`, independent of project choice; `selected-build-dry-run.txt` |
| Python SHA256 author evidence audit | 0 | export-validation 40/40 match (manifest 9e7336b3...), author e2e 12/12 match (manifest febb3860...); full hashes in `author-evidence-audit.json` |
| Actual evidence credential scan and final state checks | 0 | no install/runtime user passwords found in reviewer/standalone evidence; no actual running containers or tool leases. `credential-scan.*`, `final-running-containers.txt`, `final-tool-leases.txt` |
| `python -I scripts/check_repo.py`; `git diff --check` | 0, 0 | repository/docs checks |

Reviewer evidence/fixtures: `artifacts/evidence/review-ose-014/`. Runtime evidence is below the standalone tree's `artifacts/evidence/`. Tool leases enforced every real mutation. The only guest target was fresh disposable `ose-review-014-export-r1`, retained stopped. Its baseline snapshot was copied byte-for-byte from the earlier independent OSE-009 reviewer snapshot, not from an author volume. No author volume was mounted. The live-log inspection happened between container replacements once and reported no-such-container; this was a monitoring race, not an acceptance failure.

Review scope and limits: fresh export/source caches, toolchain/libc/package builds and full MVP workflow were run independently. Existing pinned Docker images/layers and the independently built baseline snapshot were reused. A new full Hercules build and 50-minute Sysgen-from-export repeat were not performed in this review; do not describe these results as a complete independent cold bootstrap or final spec §5.1 signoff. The existing independent OSE-003/009 evidence remains separate. Repeat the remaining clean-bootstrap gate after the blocking pinning/export defects are fixed. Linux/macOS hosts, multi-host leases and production/multi-user security were not exercised.

Provenance/licensing review: the submitted export file set and manifest exclude caches, task records, guest images and credential files. THIRD-PARTY.md reproduces dependency license/redistribution fields, with unresolved components explicitly restricted; no redistribution permission is inferred. Human repository name, destination, first-party license and publication decisions remain pending. ADR-0007 is Proposed, with options recorded as human-selected; this review does not accept its text or authorize upstream outreach. The nested-XMIT/P-02 normal path is supported by the independent runtime evidence. MVP's known CANNOT CHECK JOB LOG exception was tolerated only alongside successful independent job checks on this run; it is not treated as general MVP error permission.

Gate disposition: technical findings R14-1..R14-4 and the missing plan R14-5 must be addressed before VERIFIED. Spec §5.1 human gate acceptance is still mandatory; OSE-006/007/008 remain deferred. Next action: high-tier rework, negative regressions, the concrete consumption/version plan, then focused re-review and remaining independent clean-bootstrap/gate checks. Keep the positive standalone/package evidence; no need to discard it.

Review evidence manifest: `artifacts/evidence/review-ose-014/REVIEW-SHA256SUMS`, 290 files; SHA-256 `d1bc1db35f2aa3251769f7133247574e655dc055f8e360996f8e03c1167f7bd3`.

### Rework R14-1..R14-5 — 2026-11-27 (author)
Commit `d6c6db9` on `task/OSE-014-reusable-mvp-development` (review record `fd046c9` merged first).

- **R14-1** (`scripts/guest/mvp_guest.py`):
  - A pure `absent_checks()` reports absence only when the verification job ran: no JCL error or ABEND, and LIST and DB both executed with 0000 (`job_clean`, `VERIFY_STEPS`).
  - The same check now applies to the update, install, installed-listing, runtime, repeat-install and repeat-listing jobs.
  - Regressions in `tests/host/test_pkg.py` replay the real absent spool, then the same spool with the DB step ABENDed, missing, failing on a JCL error or returning 0012. Each damaged case fails every absence check.
- **R14-2** (`scripts/export/export.py`):
  - The guard matches the key in any case, with optional whitespace or a quote after it. Quoted values are literals unless they start like a variable or template (`{ $ & < %`); unquoted values are literals when they have MVS password form.
  - Generated files are scanned too, and the scan runs before anything is written.
  - Tests: the reviewer's four forms and more variants are caught; existing placeholders, code identifiers and prose pass. One committed fixture repository per form proves the export refuses with no output and no `.partial` directory.
- **R14-3** (`scripts/build.sh`, `scripts/lib/debpins.py`, `upstream/debian/packages.lock.json`):
  - The toolchain image is debpins image `toolchain`. It removes the base image's live sources and installs from the locked snapshot only; its packages are unhashed build packages.
  - The tag `ose-toolchain:ose004-6ed1c08956ec` names the pin set, and `drun` builds it if it is missing. The tools and Hercules digests are unchanged (`834605f5b6b7`, `6b7f565777a3`).
  - Rebuild: `sh scripts/build.sh toolchain`, `libc` and `hello` each RC 0. `apt-versions.txt` is identical to the earlier build, and `libc.a` `d3a422e8…`, `hello.s`, `hello.o`, HELLO `81757408…` and HELLO.xmit `0e69e9fa…` are unchanged. `build.sh package` for both examples gave RC 0 and the same six hashes each.
- **R14-4:**
  - The exported `make build` (and `make package`) runs `scripts/build.sh package $(DIR)`; `make hello` is the explicit HELLO recipe.
  - `build.sh` has no default command (RC 2 with usage), and `package` without DIR also gives RC 2.
  - OSE's own `make build` stays the OSE-004 recipe; OSE's `make package` is now implemented.
  - Tests: export Makefile assertions, and `build.sh` with no argument gives RC 2.
- **R14-5:** `docs/adr/0008-platform-version-and-ose-consumption.md` (Proposed), following the direction the human chose on 2026-11-27 (the new repository becomes canonical).
  - Versioning: semantic, with a stated versioned interface. The tested version is 0.1.1; the next is 0.2.0, because `make build` changed.
  - Phase A, now: OSE is canonical and exports are unedited snapshots.
  - Phase B, after cut-over: the platform repository is canonical. OSE pins a release in its lock with the hash of that release's `MANIFEST.json`, vendors it at the same paths, and `check_repo` fails on any difference. Updates go through a task card, and urgent fixes through PATCH releases or reviewed `upstream/platform/patches/` entries.
  - The cut-over steps are listed, including splitting the dependency lock.
  - Also: ADR-0008 is in the exported file set, the generated README links it, and `export.py --version` is now required.
- **Verification:**
  - OSE host suite: `python -I -m unittest discover -s tests/host`, RC 0, 177 tests, 0 skipped. `python -I scripts/check_repo.py` RC 0; `git diff --check` RC 0.
  - Guest: `BASE_SNAPSHOT=h009-base-20261127t165549z-1614 sh tests/integration/mvp/mvp_e2e.sh` → **RC 0, 10/10 RESULT ok, 48/48 CHECK ok**, 10 of them the new clean-job checks (`artifacts/evidence/ose-014/e2e/20261127T224047Z-1900/`). Afterwards no leases and no running containers.
  - Export 0.2.0 (`d6c6db9`, 53 files + 7 generated): `test-sources.sh` RC 0; host tests RC 0 (116 run, 4 OSE-only skips); `build.sh` with no argument → 2; `build.sh package` → 2.
- **Not run:** a new full standalone cold bootstrap (sysgen from the export) for 0.2.0. Since 0.1.1, the guest-path changes were checked by the OSE e2e above, and the toolchain image change by the in-OSE rebuild, which confirmed identical hashes. The reviewer's remaining clean-bootstrap gate is still open.
- **Evidence:** `artifacts/evidence/ose-014/r14-rework/`, `SHA256SUMS` 27 entries, sha256 `4c9811597c95c6cd2f2ffae77d01ae1785794ab63063090927aa6903c936dd12`.
- **Next:** focused re-review of R14-1..R14-5 at `d6c6db9` or later, then the remaining independent clean-bootstrap check and the human's M0a acceptance; also ADR-0007 and ADR-0008 acceptance.

### Independent focused re-review — 2026-11-28

Reviewed `cd12962` (fixes `d6c6db9`) in isolated worktree `artifacts/review/OSE-014-r2`, branch `review/OSE-014-r2`. **Changes requested: R14-1/3/4/5 closed; R14-2 remains open for unquoted whitespace forms.** The remaining independent cold-bootstrap repeat and human gate acceptance are also outstanding; no M0a signoff.

| Finding | Independent closure evidence |
|---|---|
| R14-1 | Repeated the prior full-driver real-spool replay: intact absence evidence returns RC0/ok=true; removing DB completion and adding DB ABEND now returns RC1/ok=false, with all three absence checks false. Host regressions also cover missing DB, JCL error and DB RC0012. Verification and repeat jobs require executed LIST/DB RC0000 and no fatal job errors. `absence-replay.py`, `absence-replay-results.json` |
| R14-2, still open | The prior four committed synthetic Git fixtures now refuse and copy no credential file. However, an additional committed valid INI fixture, `[runtime]` followed by `password = TESTPW`, exports successfully with its literal credential unchanged. The unquoted regex branch at `scripts/export/export.py:42` still requires an adjacent `=`; whitespace is handled only in the quoted branch. This is a remaining part of the original request to cover supported whitespace forms. Apply the whitespace handling to unquoted literal assignments and add a committed-fixture refusal test, preserving variable/placeholder behavior. Synthetic TESTPW only. `credential-guard-results.json`, `credential-whitespace-repro.py`, `credential-whitespace-results.json` |
| R14-3 | Inspected the compiler image's active apt configuration: only the three locked 20261123T000000Z snapshot sources, no live Debian source file. Exported toolchain/libc rebuilt successfully with pin-derived tag `ose-toolchain:ose004-6ed1c08956ec`; compiler 1.6.3/802dde1, 1035/1035 macros and libc SHA d3a422e823cfac161cc0cc9107577ef7c3fe5aee103e4a7855395a0b6cd754ab. `toolchain-apt-sources.txt`, `standalone-toolchain.txt`, `standalone-libc.txt` |
| R14-4 | Actual standalone `make -n build DIR=examples/mvp-tally` emits `sh scripts/build.sh package examples/mvp-tally`; no-argument build and package-without-DIR both return RC2. Explicit HELLO target retained. `selected-build-dry-run.txt`, `build-no-args.rc`, `build-no-dir.rc` |
| R14-5 | ADR-0008 supplies semantic version/interface rules, current OSE ownership, future canonical platform ownership, pinned manifest-verified vendoring, reviewed updates/patches and the cut-over/migration sequence. Included in the export and linked from its README. This closes the missing-plan finding; the ADR remains Proposed for human acceptance. |

Fresh review export: `python -I scripts/export/export.py --out artifacts/standalone --version 0.2.0`, RC0, source `cd129627d3ffefee137b819020c33e569101cbe0`. All 53 copied and seven generated hashes verified, with no tasks, status or Git metadata exported. Author rework evidence 27/27 hashes verified; its SHA256SUMS remains `4c9811597c95c6cd2f2ffae77d01ae1785794ab63063090927aa6903c936dd12` (`export-author-audit.json`).

Independent commands (logs and RC sidecars under `artifacts/evidence/review-ose-014-r2/`):
- Review checkout: `PYTHON=python sh scripts/host/test-sources.sh`, RC0; `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v`, RC0, **177/177 passed, no skips**.
- Standalone export: same test-source fetch RC0; host suite RC0, **112 passed, four deliberate OSE-only skips** (116 total).
- Standalone: `sh scripts/build.sh toolchain`, `libc`, `package examples/mvp-hello`, `package examples/mvp-tally`: RC0 each. Both manifests and all six hashed files per package match the author output byte-for-byte (`package-hash-audit.json`).
- `python -I scripts/check_repo.py`, RC0. Prior failure probes rerun as above, RC0 for their regression assertions. `credential-whitespace-repro.py`, RC0 for its bypass-reproduction assertion (the product incorrectly accepts and copies the credential).

Review harness incidents retained: two sandboxed Git Bash launches failed DLL initialization (`-1073741502`); the same usage checks outside the sandbox returned the expected RC2. The first reviewer package audit incorrectly counted unmanifested `link.log` as a seventh payload; corrected to verify the six manifest entries and their declared hashes, then passed. Neither was a product failure. No implementation files changed in this review.

Standalone guest repeat: `BASE_SNAPSHOT=h009-base-20261127t171821z-785 VOL=ose-review-014-export-r2 PYTHON=python sh tests/integration/mvp/mvp_e2e.sh`, **RC0, 10/10 RESULT and 48/48 CHECK**, `artifacts/standalone/artifacts/evidence/ose-014/e2e/20261128T043005Z-333/summary.txt`. Both examples installed through MVP, ran batch and TSO as MVSCE02, repeated installation, restored the baseline and proved absence. Independent audit of all four exported guest results confirms executed LIST/DB RC0000, no fatal job errors and completed MVP-submitted jobs with every step 00000 (`independent-guest-audit.json`). The first summary audit counted the words CHECK inside diagnostic messages as extra records; corrected to count anchored CHECK lines, then passed. A live status query raced container removal once; no acceptance impact.

Isolation and scope: fresh previously nonexistent reviewer volume `ose-review-014-export-r2` only; all real mutation under the enforced lease, released after containers stopped. Baseline copied byte-for-byte (all files verified) from the earlier independent OSE-009 reviewer snapshot, not an author volume. The volume is retained stopped. No actual running containers or tool leases remain. Actual MVSCE01/02 passwords were scanned without displaying them; no matches in retained evidence. Synthetic credential probes use TESTPW only. Fresh source caches/toolchain/libc/packages were built; existing pinned Docker image layers and that independent baseline were reused. **No new full Hercules/Sysgen-from-export cold bootstrap was run**, and the earlier outstanding gate is not claimed complete. Linux/macOS and multi-host leases remain unverified. ADR-0007/0008, human M0a acceptance, repository destination/licence/publication and upstream outreach remain human decisions. No merge, push or publication.

Disposition: address the remaining R14-2 unquoted-whitespace bypass and add the corresponding negative export fixture, then focused re-review and the remaining independent cold-bootstrap gate. Keep the passing package/guest evidence.

Reviewer evidence manifest: `artifacts/evidence/review-ose-014-r2/REVIEW-SHA256SUMS`, 308 files; SHA-256 `81950fdd2c8282351132ff8aa8dc7589ca0b00c85822382a004ca5412ac89e05`. Final repository and whitespace checks RC0.

### Rework R14-2 round 2 — 2026-11-28 (author)
Commit `a6f6b12` (review record `2d86d01` merged first).
- **Fix** (`scripts/export/export.py`):
  - The unquoted branch allows spaces or tabs around `=` or `:`, so the reviewer's INI fixture `password = TESTPW` is refused. Before the fix, the old unquoted branch did not match it (checked).
  - New `credential(path, text)`: in configuration files (`.ini .conf .cfg .cnf .toml .yaml .yml .env .properties`), any unquoted value that is not a variable or template counts as a literal, in any case (`password = testpw`, `db_password=hunter2`).
- **Prose exception removed:** the JES2 smoke JCL comment "USER= AND PASSWORD= ARE FILLED IN" now reads "USER AND PASSWORD ARE FILLED IN". It is a comment only, so the guard needs no exception for prose. The OSE-003 smoke was not rerun for this comment change.
- **Tests:**
  - New export fixtures, each a committed repository: `runtime.ini` with `password = TESTPW` and with `password = testpw`, `guest.yaml` with `password: testpw`, and JCL with `PASSWORD = TESTPW`. Each is refused, with no output and no `.partial` directory.
  - Pattern tests for the whitespace and tab forms and the config rule. Placeholders, `password = pw` in code and `password: str` still pass.
- **Verification:**
  - OSE host suite RC 0: 178 tests, 0 skipped. `check_repo` RC 0; `git diff --check` RC 0.
  - Export 0.2.1 (`a6f6b12`, 53 + 7 files) exported with RC 0; `test-sources.sh` RC 0; host tests RC 0: 116 run, 4 OSE-only skips.
- **Evidence:** `artifacts/evidence/ose-014/r14-2-round2/`, `SHA256SUMS` with 4 entries, sha256 `574500318efb886eda6e50dcffb9c5a8691197d138ea93cbffcaa6198b7c04ee`.
- **Next:** focused re-review of R14-2, the remaining independent cold-bootstrap check, and the human's M0a acceptance.

### Independent R14-2 round 2 re-review — 2026-11-28

Reviewed `d0cd0eb` (fix `a6f6b12`) on isolated branch/worktree `review/OSE-014-r3`, `artifacts/review/OSE-014-r3`. **R14-2 closed, no new actionable findings. All five R14 findings are now closed.** The card stays REVIEW pending the remaining independent cold-bootstrap gate and human M0a acceptance; this focused result does not sign the full gate.

Independent commands/results (evidence and RC sidecars under `artifacts/evidence/review-ose-014-r3/`):

| Command/check | RC | Result |
|---|---|---|
| `python -I -m unittest discover -s tests/host -p test_export.py -v` | 0 | 11 tests passed, no skips; includes committed uppercase/lowercase INI, YAML and spaced JCL fixtures, refusal before output/partial creation, and preserved variables/placeholders/code identifiers |
| `python artifacts/evidence/review-ose-014-r3/credential-whitespace-repro.py` | 0 | Exact prior committed valid INI fixture `password = TESTPW` now refuses; no output or partial directory; synthetic TESTPW only |
| `python artifacts/evidence/review-ose-014-r3/credential-guard-repro.py` | 0 | All four original committed synthetic credential forms still refuse; no credential file exported |
| `python -I scripts/export/export.py --out artifacts/standalone --version 0.2.1` | 0 | Clean exact-commit export from d0cd0eb95ccaf4aa000a195bd20d8751d04b39e9: 53 copied and seven generated files |
| `python artifacts/evidence/review-ose-014-r3/audit.py` | 0 | All 60 export hashes match, forbidden task/status/Git paths absent; author round-2 evidence 4/4 hashes match, manifest SHA574500318efb886eda6e50dcffb9c5a8691197d138ea93cbffcaa6198b7c04ee |
| `python -I -c "import sys, unittest; sys.path.insert(0,'tests/host'); unittest.main(module='test_hello_guest', argv=['review','Deck','-v'])"` | 0 | Seven card-deck tests passed |
| `python artifacts/evidence/review-ose-014-r3/retained-evidence-audit.py` | 0 | Prior review manifest and all308 files unchanged, retaining the independent builds and 10/10 RESULT /48/48 CHECK guest repeat; smoke JCL executable lines unchanged, all cp037 records <=80 bytes |

Scope: only export scanning/tests and one JCL comment changed. The guard now handles spaces/tabs and `=`/`:` in the unquoted branch, with a configuration-file rule for lowercase literals. All scanning still precedes output creation. No implementation changes made by the reviewer. Full host/standalone suites, compiler/package builds and guest workflows were not rerun for this focused fix; their previous independent evidence is retained and hash-verified. No guest/container work or lease acquisition this turn. A new full Hercules/Sysgen-from-export repeat remains outstanding, as do human M0a and ADR-0007/0008 acceptance and publication decisions. No merge, push, publication or outreach. Next: remaining independent cold-bootstrap validation, then human M0a acceptance.

Final `python -I scripts/check_repo.py` and `git diff --check`: RC0. Reviewer evidence manifest `artifacts/evidence/review-ose-014-r3/REVIEW-SHA256SUMS`: 197 files, SHA-256 `7542e03bb4cc45f03a77b2b363adf679b44159ae39709e30152eb89cd217686a`.

### Independent full cold bootstrap — 2026-11-28

Target: fresh export **0.2.1** from `d0cd0eb95ccaf4aa000a195bd20d8751d04b39e9` (same product files as a6f6b12), in `artifacts/review/OSE-014-cold/artifacts/standalone`; review branch `review/OSE-014-cold`. Prior R14-1..R14-5 closures remain accepted. This run starts with no source/build/package/snapshot caches, no guest and no project images under the reviewer aliases. No previous author/reviewer guest or snapshot is used as an input.

**New finding R14-6 [P2], `scripts/sysgen.sh:52–54`: retain Sysgen evidence per invocation.** The real recovery run replaced the first run's `artifacts/evidence/ose-003/run-summary.txt`, `sysgen-attempt-1.out`, `sysgen-attempt-1.log` and `SHA256SUMS` at the same default paths. `export_out` removes the previous exported evidence tree, copies with `cp -f`, then regenerates the same manifest; the container also reuses `/work/evidence/sysgen-attempt-1.*` across invocations. The first RC20/ValueError trace would have been lost without the reviewer's manual archive. This violates spec §5.1's per-run evidence retention and prevents auditing a failed build after a later successful resume. Allocate a unique run directory on the volume and host, pass the run identity through export/status, and regression-test two invocations preserving the first hashes. Keep resume checkpoints separate from evidence identity. Evidence: `artifacts/standalone/artifacts/evidence/cold-review/evidence-overwrite-audit.json`, including original/replacement hashes for all four reused paths. This is a product finding, independent of the I/O failure below; no evidence was actually lost in this review.

**Observed build failure K14-IO1 (owner: coordinator; cause unresolved):** the first strict single-attempt invocation returned wrapper RC20 after **1960 s**. In step 5, usermod ZUM0008 (51/63), SMP APPLY returned0016 instead of0000. Printer diagnostics: `IEB139I` I/O error during read of SMPPTS, `80- OP,PROGRAM CHECK`; `HMA3034` COMPRESS FAILED/SMPPTS RC04, then `HMA2050` APPLY RC16. This is observed output, not a diagnosed root cause. The wrapper correctly stopped. No source, pin, JCL or expected RC was changed to bypass it.

Before recovery, the complete first-run host evidence was copied to `artifacts/standalone/artifacts/evidence/cold-review/failed-sysgen-1/`; the entire stopped failed volume was copied under leases to `ose-review-014-cold-failed-1`. All regular-file hashes matched, aggregate SHA256 `a82de22064d492a785e6635c3aa0127519f44683b4013ec7249349992b6721d5`. Original failed spool provenance and redacted diagnostics retained. The forensic volume is not a usable accepted reference guest.

One documented `--CONTINUE` retry was then run. Pinned `step_05_usermods` restores `24_SYSGEN06` and reapplies all63 usermods (`USERMOD_IPL_POINTS=()`, `usermod_restart_index=0`), so no partially applied failed usermod was accepted. ZUM0008 passed0000 on the retry, followed by every later build stage. The resumed invocation returned **RC0,1854 s**; pre/post pin evidence is byte-identical, all three checks OK (SHA256 d8f81840ffd7ac5a5aa38e0a77ab96e3084a584075ecf12bda9cad1188d0b757). The normal script default permits three attempts; the reviewer used ATTEMPTS=1 for each invocation to stop and retain failures. This is a clean-start build completed with checkpoint recovery, **not first-attempt success**. Track K14-IO1 and the forensic reproduction material; do not infer that its cause is fixed merely because one recovery passed.

Execution/isolation: all commands after export run inside the standalone tree. Reviewer-only controls under its `artifacts/cold-review/` map the three fixed Docker tags to unused `ose-review-014-cold-*` aliases and add `--no-cache` to every build, also redirecting the tools layer's FROM to this run's Hercules image. The immutable pinned Debian base image is the only reused build image input; the pinned in-tree Hercules external libraries are used as ADR-0006 specifies. No compiled project image layer is reused. The shipped OSE_HERC_IMAGE/OSE_DOCKER settings select that same fresh image for Python snapshot/restore helpers. Product files remain byte-identical to the export manifest. Recorded Sysgen mounts are only the exported tree read-only at /ose and the new reviewer volume at /work, UID1000:1000. Initial PowerShell preflight command resolution was corrected to explicit native docker.exe before any volume creation; no product failure resulted. GNU Make is absent on this Windows host, so the documented `sh` commands are used.

Stage logs, commands/arguments, UTC timestamps, RCs and elapsed times: `artifacts/standalone/artifacts/evidence/cold-review/stages.jsonl` and per-stage `.txt`/`.rc` sidecars. Initial export command/evidence: `artifacts/evidence/review-ose-014-cold/`. Completed build checks: source fetch RC0; standalone host suite112 passed/4 deliberate OSE-only skips (116 total), RC0; no-cache Hercules build RC0 with293/293 self-tests; doctor RC0 and deliberate root rejection RC1; fresh toolchain/libc/both packages RC0, macros1035/1035. All12 package hashes and accepted HELLO/libc/MVP payload hashes match (`initial-package-manifests.json`). Both independent cold IPLs/JES/TSO passed RC0 and clean shutdowns; new snapshot create/verify RC0; wrong MVP commit rejected in step9 before installation (innerRC20, negative-test commandRC0). Final two-package MVP runtime/recovery checks and evidence sealing follow below.

**New finding R14-7 [P2], `scripts/lib/sysgen-in-container.sh:116`: redact credentials before retaining/exporting Sysgen logs.** The wrapper copies upstream `sysgen.log` unchanged into evidence and the host exporter copies it unchanged again. A scan using the actual MVSCE01/MVSCE02 passwords flagged three exported `.log` files: the first failed run, the resumed successful run and the negative-pin run. Redacted context proves these are real credential-bearing DEBUG records: `Password set to <redacted>` and `Adding user: MVSCE01 <redacted> ...` / the corresponding MVSCE02 row. This violates the spec's password-free logging and §4.1 credential-redaction requirement. Redact configured credential values and password-bearing messages before evidence persistence/export/checksums, on success, failure and negative paths; add a regression against the real log formats. The source export excludes artifacts and was not contaminated. Only the pinned upstream default lab credentials were used; no password value was displayed in chat or committed. Proof: SDK `artifacts/evidence/cold-review/credential-context-redacted.json` and the failed credential-scan result (RC1). Original private raw logs remain unmodified locally for forensic/checksum integrity; they are excluded from the shareable reviewer manifest. Three redacted review copies (six replacements, also covering the other user-record format) and raw/redacted hashes are in reviewer `redaction-map.json` and `redacted-sdk-evidence/`.

Final standalone commands/results:

| Command/check (SDK root) | RC | Actual result |
|---|---|---|
| `sh scripts/smoke.sh all`, DASD_VOLUME=ose-review-014-cold-sysgen | 0 | Two cold IPLs7/8s; clean shutdowns with all three ordered messages, no forced quit; JES2 BR14=0000/PLANT=0004; MVSCE02 TIME/logoff pass; `artifacts/evidence/ose-003/smoke-runs/20261128T090900Z-1472/` |
| Leased `guest.py snapshot create` and `snapshot verify` | 0 | New review014-cold-base-20261128 from this build only;325 files,184350720bytes; saved inside this standalone export; no prior snapshot imported |
| `sh scripts/sysgen.sh negative-pin` on own copy | 0 | Inner RC20, explicit checkout of40zero MVP commit rejected in step9 before installation; baseline unchanged |
| `BASE_SNAPSHOT=review014-cold-base-20261128 VOL=ose-review-014-cold-e2e sh tests/integration/mvp/mvp_e2e.sh` | 0 | **10/10 RESULT,48/48 CHECK**: both HELLOC/TALLY built, installed through MVP, listed, batch/TSO as non-admin, repeat install, restored baseline and verified absence; `artifacts/evidence/ose-014/e2e/20261128T091348Z-934/summary.txt` |
| `python -I artifacts/cold-review/package-audit.py` | 0 | Both package manifests and all12 hashes identical before/after E2E rebuild, also matching accepted HELLO/libc/MVP payload hashes |
| `python -I artifacts/cold-review/final-audit.py` | 0 | All60 product hashes unchanged; three fresh no-cache images;293 self-tests; isolated read-only SDK mount/UID1000; both IPL/JES/TSO results; four guest result files and all job RCs audited, including LIST/DB0000 and MVP-submitted jobs00000; seven original failed-build evidence hashes still valid |
| `python -I artifacts/cold-review/evidence-overwrite-audit.py` | 0 (defect reproduction) | R14-6: four default evidence paths replaced on rerun; original retained only by manual reviewer preservation |
| Actual credential scan over exported evidence | 1 (product finding) | R14-7: three raw log files contain credentials; redacted copies created separately; no raw originals altered |

The first reviewer functional-audit invocation assumed flat smoke exports; corrected to the actual per-IPL subfolders, then passed. A live log query once raced container removal; no guest acceptance failure. Source test/build/runtime code was not changed. No fresh source input or build product was imported from another checkout: the full workflow is independent of the OSE checkout, old caches, task artifacts and OSE runtime services. External host tools and the host-wide lease registry are the documented prerequisites. Full OSE-only tests, Linux/macOS hosts, multi-host leases and production/multi-user security were not exercised; accepted OSE-009 forced-termination/corruption evidence remains separate, while this run independently verifies two cold starts/clean stops and package snapshot recovery.

Final resources: no running containers or actual tool leases. Own volumes retained stopped: `ose-review-014-cold-sysgen` (completed reference), `ose-review-014-cold-e2e` (restored baseline), `ose-review-014-cold-sysgen-negpin` (intentional failure) and `ose-review-014-cold-failed-1` (original forensic copy). Fresh private image IDs and creation times retained; old image tags untouched. No source fixes, merge, push, publication or upstream outreach.

Disposition: the independent cold build and full runtime/recovery repeat are completed, with the documented Sysgen retry explicitly retained. **Changes requested R14-6/R14-7 before M0a signoff.** Keep this positive cold evidence: a fix confined to evidence naming/redaction should receive focused retention/privacy regression review rather than discarding the independent build/runtime result. Coordinator owns K14-IO1 follow-up and its forensic material. Human M0a and ADR-0007/0008 acceptance and repository/licence/publication decisions remain pending. No new OSE-specific task is authorized by this review.

Final repository and whitespace checks RC0. Shareable reviewer manifest: `artifacts/evidence/review-ose-014-cold/REVIEW-SHA256SUMS`, **206 files**, SHA256 `da5817888fa5e3c2b7b89b0af13f6425929a528fc3d9d531c405058fa1d5e5aa`. The bundle verifier checked every sealed hash, found zero actual admin/runtime password matches, verified masked DEBUG formats and exclusion of all three credential-bearing files in the SDK evidence tree. Their redacted replacements are sealed instead. Raw checksum manifests describe the private originals, not the redacted replacements; `redaction-map.json` gives both hashes explicitly. Raw build-output mirrors and guest/forensic images also remain private local material, outside the shareable manifest. All actual passwords remain outside Git.

### R14-6 / R14-7 rework (author) — 2026-11-28

Fix commit `117aca1` (`117aca16ef14`), on top of the merged cold review (4d3b9e5). Scope: Sysgen evidence naming and redaction only; no build, guest, package or pin change.

**R14-6 (evidence per invocation).** `scripts/sysgen.sh` gives each `run`/`negative-pin` invocation a run identity `<UTC>-<pid>[-negpin]`, passed to the container as `OSE_RUN_ID`. `scripts/lib/sysgen-in-container.sh` writes `/work/evidence/runs/<id>/` and refuses a directory that exists (RC 1, before any work). The host copies the run to `artifacts/evidence/ose-003/sysgen-runs/<id>/` and never replaces a retained file, checks the container's `SHA256SUMS`, writes `HOST-SHA256SUMS` for its own `run-summary.txt`/`container-*.log`, and appends `<id> rc=N volume=V` to `sysgen-runs/index.txt`. `export` copies every run not yet on the host; `status` shows the latest run. The resume checkpoint stays sysgen's own `.step`, separate from the evidence identity. `artifacts/sysgen/MVSCE` is still replaced (it is the build output, not evidence).

**R14-7 (redaction before persistence).** New `scripts/lib/redact_evidence.py` (in the export list) rewrites every file of the run in place: the DEBUG records `Password set to …` and `Adding user: NAME PW …`, `PASSWORD=` values (unquoted only when directly after `=`/`:`, so the usermod prose "USER= and PASSWORD= on JOB card" is kept), and every `users.conf` password plus values those rules reveal, as standalone tokens of 4+ characters. The container runs it from an EXIT trap on every path (success, RC 10/20/30 failures, refusals) and only then writes `SHA256SUMS`; nothing is written after. A file still holding a credential is moved to `/work/withheld/<id>/` (never exported) and the RC is 40; if the redactor itself cannot run, all files are withheld. The host also redacts its own container logs before hashing. The raw upstream `sysgen.log` remains in the guest tree only.

Evidence `artifacts/evidence/ose-014/r14-6-7/` (commands, outputs, `.rc` sidecars):

| Command | RC | Result |
|---|---|---|
| `python -m unittest discover -s tests/host` (OSE) | 0 | 187 tests OK, 0 skipped (9 new: Redactor 3, SysgenRunEvidence 5, ShellLeases two-run retention 1; negative-pin test extended) |
| `python -I scripts/check_repo.py`; `git diff --check` | 0; 0 | OK |
| `python -I scripts/export/export.py --version 0.2.2 --out …/mvp-devkit-0.2.2` | 0 | 54 files + 7 generated from `117aca16ef14`; the export credential guard first refused the new redactor's docstring example and the synthetic test JCL, both reworded/built at run time |
| in the export: `sh scripts/host/test-sources.sh`, then the host suite | 0, 0 | 125 tests, 121 pass, 4 deliberate OSE-only skips (before fetching sources: 17 skips, the documented cache-dependent tests) |
| real-format check (scratchpad copies of the seven raw local Sysgen logs, four from this checkout's earlier runs and the cold reviewer's three) | 0 | default-password occurrences per file 1/4/4/4/1/1/4 → all 0; 19 replacements, exactly the two DEBUG record formats; no other line changed; values never printed |

Tests: two fake-docker `sysgen.sh run` invocations (RC 20, then 0) keep two run directories, the first byte-identical, with index lines in order; the real container wrapper with a fake `sysgen.py` keeps a failed and a resumed run separately, refuses a used directory without running sysgen, has no synthetic secret in any evidence file on success or failure and hashes the redacted files, seals the evidence of a refused tree, and withholds everything when the redactor cannot run.

Not done: no real Sysgen, IPL or guest run (no lease taken); the R14-6/7 paths have been exercised only with fakes and real log copies. Evidence written before this fix in the old fixed paths (`artifacts/evidence/ose-003/*.log`, `negative-pin/`) is unredacted, local only (never committed) and was left unmodified for checksum integrity; it must not be shared. K14-IO1 (ZUM0008 SMPPTS I/O program check) is not investigated in this round and stays open with the coordinator. Next: focused independent re-review of R14-6/R14-7 (the reviewer suggested evidence-only rework keeps the passing cold result), then human M0a and ADR-0007/0008 decisions.

### Independent focused R14-6/R14-7 re-review — 2026-11-28

Reviewed `24972b1` (fix `117aca1`) in isolated worktree `artifacts/review/OSE-014-r5`, branch `review/OSE-014-r5`. **R14-6 closed; changes requested on R14-7's exception path.** Normal redaction is fixed, and the prior independent cold build/runtime result remains accepted. No source fixes made by the reviewer.

**R14-6 closure:** the complete host suite independently runs the two-invocation failed/resumed retention cases through the real container wrapper with a synthetic sysgen, plus the host fake-Docker cases. Two new directories/index entries are retained, the first run's bytes/hashes stay unchanged, used run directories refuse before running sysgen, and success/failure manifests describe the redacted files. The negative-pin identity and lease cleanup cases pass. The new redactor is included in the standalone export.

**R14-7 remaining [P2], `scripts/lib/sysgen-in-container.sh:41–42`: an unhandled redactor exception is mistaken for successful withholding.** A real Python read/write exception exits1, the same status that `redact_evidence.py` returns after deliberately withholding residual credentials. The wrapper's `r == 1` branch merely prints that files were withheld and sets RC40; it does not quarantine the remaining evidence. In the independent synthetic reproduction, precreating `sysgen-attempt-1.log.redact-tmp` as a directory makes the real redactor raise PermissionError while writing its temporary file. The wrapper returns40 but leaves the synthetic plaintext credential log in the exportable run directory, with a valid SHA256SUMS entry, and no withheld directory exists. `sysgen.sh run` still calls export on nonzero results, so the valid manifest does not prevent copying that raw log to the host. Distinguish unexpected exceptions from handled withholding and/or quarantine all remaining files on every redactor failure before hashing/export. Add a genuine I/O-exception regression, including proof that no raw log remains eligible for export. The existing “redactor failure” test exercises an unavailable script (Python exit2), which misses this exit1 path.

Independent checks (logs/RC sidecars under `artifacts/evidence/review-ose-014-r5/`):

| Command/check | RC | Result |
|---|---|---|
| `PYTHON=python sh scripts/host/test-sources.sh`; `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v` | 0,0 | **187/187 passed, no skips**, including normal retention/redaction/refusal and unavailable-redactor cases |
| `python -I scripts/export/export.py --out artifacts/standalone --version 0.2.2` | 0 | Clean export from24972b143784e113108788508e33ce54195db482:54 copied+7generated; all61 hashes match; no Git/task/status data copied |
| Same source fetch/host suite inside standalone | 0,0 | **121 passed/four deliberate OSE-only skips** (125 total) |
| `python -I artifacts/evidence/review-ose-014-r5/normal-redaction-audit.py` | 0 | New helper removes all six credential occurrences in the three original cold-run logs; outputs byte-identical to the previously sanitized copies and idempotent. Raw originals read only in memory, never copied into new evidence. All206 prior cold-review hashes unchanged |
| `python -I artifacts/evidence/review-ose-014-r5/export-author-audit.py` | 0 | Export61/61 and author rework11/11 hashes match; author SHA256SUMS digest b9ca10509a17dc896affa63a6cb108a7636fb304d4466c26a28ff2cb00af4d75 |
| `python -I artifacts/evidence/review-ose-014-r5/redactor-write-failure.py` | 0 (defect reproduction assertions) | Real wrapper and redactor, fake pinned sysgen/credentials only: wrapperRC40, raw credential log still exportable/checksummed, every manifest digest valid, withheld directory absent. `redactor-write-failure-results.json`, captured traceback/output and synthetic run evidence retained |

The failure injection changes only the disposable synthetic sysgen fixture at its own fake pin; it does not alter product code or a real guest. All new raw test values are synthetic. Real-log audit outputs contain redacted data only, with raw/clean hashes for provenance. No actual password values were displayed or newly retained in this review. No guest/container run, lease acquisition or repeated full Sysgen/compile/runtime test was needed for this evidence-only rework; the accepted cold result and its documented recovery/K14-IO1 limitation remain unchanged. Human M0a/ADR-0007/0008 and repository/licence/publication decisions remain pending. No merge, push or publication. Next: fix the exit1 exception path and add the corresponding negative regression, then focused re-review; retain the passing evidence and cold result.

Final `python -I scripts/check_repo.py` and `git diff --check`: RC0. Reviewer evidence manifest `artifacts/evidence/review-ose-014-r5/REVIEW-SHA256SUMS`:39 files; SHA256 `3d44144c07a9a471e819ec26f633e4e6e949e970448bc47240d0e6f235c16b9e`.

### R14-7 round 2 rework (author) — 2026-11-28

Fix commit `319ca7f` (`319ca7ff1a33`), on top of the merged re-review (abb7e16). Finding: a redactor exception exited 1, the same status as deliberate withholding, so the wrapper sealed and left raw files exportable.

- `scripts/lib/redact_evidence.py`: exit 0 only when every file is clean; **3** when a file is withheld (was 1); **4** when an exception is caught (message names only the exception type). An uncaught crash keeps Python's 1; usage stays 2.
- `scripts/lib/sysgen-in-container.sh` `seal()`: only status 0 counts as clean. **Any** other status moves every file of the run to `/work/withheld/<run>/` (guest volume only); if a move fails the file is deleted; if the directory still is not empty the wrapper exits 40 without writing `SHA256SUMS`. Otherwise the run directory keeps only `WITHHELD.txt` and `SHA256SUMS` (listing just `WITHHELD.txt`), RC 40.
- `scripts/sysgen.sh` `seal_host()`: if the host redaction of its own files fails, they move to `artifacts/withheld/<run>/`, outside the evidence tree, before anything is hashed (`HOST-WITHHELD.txt` stays).
- Runbook RC 40 text updated.

Evidence `artifacts/evidence/ose-014/r14-7-round2/`:

| Command | RC | Result |
|---|---|---|
| OSE host suite | 0 | 190 tests OK, 0 skipped (3 new) |
| new I/O regression run against the 24972b1 wrapper/redactor (temporarily restored, then put back) | — | FAILS as expected (no `redactor rc=4`; old path sealed the raw log) |
| `check_repo.py`; `git diff --check` | 0; 0 | OK |
| export 0.2.3 from `319ca7ff1a33` | 0 | 54 files + 7 generated |
| in the export: `test-sources.sh`, host suite | 0, 0 | 128 tests, 124 pass, 4 deliberate OSE-only skips |

New tests: the reviewer's reproduction through the real wrapper and real redactor (the redactor's temporary path pre-created as a directory) gives RC 40, `redactor rc=4`, no file except `WITHHELD.txt`/`SHA256SUMS` in the run directory, no synthetic secret in it, and the raw log only under the withheld directory; stub redactors exiting 1, 3, 4 and 2 each withhold everything; unit check that withholding returns 3 and a real write exception returns 4 without printing the value. The earlier unavailable-script test now also checks the manifest content.

Not done: no real Sysgen/guest run (no lease). K14-IO1 still open with the coordinator. Next: focused re-review of the R14-7 exception path, then human M0a and ADR-0007/0008 decisions.

### Independent focused R14-7 round 2 re-review — 2026-11-28

Reviewed `fdf3646` (fix `319ca7f`) in isolated worktree `artifacts/review/OSE-014-r6`, branch `review/OSE-014-r6`. **R14-7 closed; prior R14-1..R14-6 closures retained. Changes requested for new R14-8 below.** The exact earlier I/O-exception reproduction now returns40, places the raw synthetic log under withheld, and leaves only the safe notice/checksum in the exportable directory. Its manifest is valid and does not list a raw log. The suite also passes the explicit statuses1/2/3/4 withholding and unavailable-redactor cases. Normal redaction of the three original cold logs is unchanged, with all206 prior cold evidence hashes intact.

**R14-8 [P2], `scripts/sysgen.sh:85–88`: validate and seal a run before publishing its host copy.** `fetch_runs` copies a source run wholesale to `artifacts/sysgen/evidence/runs/<id>/` before the host checks for SHA256SUMS at line95. A real-Docker test with a new leased synthetic volume and an unsealed run containing a synthetic credential log returned exportRC1 and printed “not copied”, yet the raw log was already present on the host. Such an unsealed run can exist while a producer is in progress or after the new cannot-empty/no-seal exit path; rejecting it after copying does not protect the export boundary.

The same ordering also breaks recovery: a second real-Docker test first exported an unsealed run (RC1), then replaced the source log with a redacted version, wrote SHA256SUMS and successfully verified it inside the volume. Retrying the exporter still returnedRC1: `[ -e /out/evidence/runs/<id> ]` skipped refreshing the incomplete cached copy, which remained raw and had no manifest. No changes to product code were needed to reproduce either result. Validate the completed source seal/hashes before any exportable host copy, publish only complete verified transfers, and allow failed/unpublished staging to recover without overwriting genuinely retained evidence. Add both regressions: no raw copy on an unsealed export; a retry succeeds once the source is correctly sealed. This is a separate host export-order/cache issue, not a failure of the now-fixed redactor-exception quarantine.

Independent commands/results (logs and RC sidecars under `artifacts/evidence/review-ose-014-r6/`):

| Command/check | RC | Actual result |
|---|---|---|
| `PYTHON=python sh scripts/host/test-sources.sh`; `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v` | 0,0 | **190/190 passed, no skips** |
| `python -I scripts/export/export.py --out artifacts/standalone --version 0.2.3` | 0 | Exact source fdf364627c51b829611460b9f75d9a5e8101d2a6,54 copied+7generated, all61 hashes verified |
| Same source-fetch/host suite in standalone | 0,0 | **124 passed/four deliberate OSE-only skips**,128 total |
| `python -I artifacts/evidence/review-ose-014-r6/redactor-write-failure.py` | 0 | Exact prior synthetic I/O failure now safely quarantined: wrapperRC40; no raw log in run or manifest; valid safe manifest; withheld directory exists |
| `python -I artifacts/evidence/review-ose-014-r6/normal-redaction-audit.py` | 0 | Three real logs/six replacements, idempotent and byte-identical to prior sanitized copies; all206 cold-review hashes unchanged; raw inputs processed only in memory |
| `python -I artifacts/evidence/review-ose-014-r6/export-author-audit.py` | 0 | Export61/61 and author evidence10/10 match; author manifest SHA256 d26f167bee307aef8d987adecd78b863ef192ba0ae0dceba72b3097e5847d79f |
| `sh artifacts/evidence/review-ose-014-r6/unsealed-export.sh` | 0 (defect assertions) | Actual `sysgen.sh export` RC1 with a raw synthetic log already copied to host and no manifest; `unsealed-export-results.json`/command output retained |
| `sh artifacts/evidence/review-ose-014-r6/unsealed-retry.sh` | 0 (defect assertions) | Actual exports1 then1; source successfully sealed and hash-verified before retry, but host cache remains raw/unsealed; `unsealed-retry-results.json` and both command outputs retained |

The two Docker probes use only small synthetic file trees in two previously nonexistent, leased disposable volumes, with the real exporter and real Docker file copies (no emulated Docker responses). Reviewer-only tag mapping selects the prior independently built pinned Hercules helper image for file operations; no emulator is started. Both volumes were removed after testing, helper containers stopped and leases released. No existing guest, snapshot, source pin or real credential was changed; the original cold build/runtime result is retained. New raw probe text uses SYNTHPW9 only, not a real account credential. Real-log outputs are sanitized copies. No product source fixes, full bootstrap/IPL repetition, merge, push, publication or upstream outreach.

Next: fix R14-8's validation/publication order and failed-copy recovery, then focused re-review of the real export cases. Keep the passing exception/retention tests and prior independent cold evidence. Human M0a/ADR-0007/0008 and repository/licence/publication decisions remain pending; K14-IO1 is still owned by the coordinator. No new OSE-specific work is authorized.

Final repository and whitespace checks RC0. Reviewer evidence manifest `artifacts/evidence/review-ose-014-r6/REVIEW-SHA256SUMS`:56 files, SHA256 `5f88117b999a1dd4d55c49f1a32b8ccac2e9812f221a4e1a599db15089d4aaba`.

### R14-8 rework (author) — 2026-11-28

Fix commit `4e094ce` (`4e094ce1583d`), on top of the merged re-review (1915680). Finding: `fetch_runs` copied a run to the host before checking its seal, and a failed partial copy blocked later retries.

- New `scripts/lib/publish-runs.sh` (in the export list), run inside the Hercules image by `sysgen.sh fetch_runs` with the repository at `/ose:ro`. A run is copied only when its seal is complete: `SHA256SUMS` exists, every hash matches, and it lists exactly the run's regular files (an unlisted file, subdirectory, link or empty seal is refused). An unsealed run is refused before any byte is copied. The copy goes to `.staging/<id>`, is verified there and only then renamed to `runs/<id>`; leftover staging is cleared and redone.
- A published run that verifies is retained and never replaced. One that does not verify cannot have come from this script (a partial copy from before the fix): it is moved to `.rejected/<id>.<UTC>.<pid>` (kept, not deleted) and the run is copied again, so the reviewer's retry case succeeds once the source is sealed.
- Host stage: each published run is verified again with the same script, its files staged and verified, then added to `sysgen-runs/<id>` (which already holds the run's host-side files); an existing file must be identical and is never replaced.
- The tests also found two POSIX-sh global-variable clobbers in the new code, both fixed before commit: `fetch_runs` overwrote the caller's `rc` (a failed run reported 0), and `verify` overwrote the loop's `d`.
- Runbook updated.

Evidence `artifacts/evidence/ose-014/r14-8/`:

| Command | RC | Result |
|---|---|---|
| OSE host suite | 0 | 197 tests OK, 0 skipped (7 new `PublishRuns`) |
| `r14-8-image.sh`: `publish-runs.sh` in the real `ose-hercules:4.9.1-ee86c4de` image, synthetic bind-mounted tree (no guest volume, no lease) | 0 | unsealed run: rc 1, 0 files with the synthetic value on the host; after sealing in the image: retry rc 0, `sha256sum -c` OK, 0 raw files; unlisted file: rc 1 |
| `check_repo.py`; `git diff --check` | 0; 0 | OK |
| export 0.2.4 from `4e094ce1583d` | 0 | 55 files + 7 generated |
| in the export: `test-sources.sh`, host suite | 0, 0 | 135 tests, 131 pass, 4 deliberate OSE-only skips |

Regressions: unsealed export copies nothing and leaves no raw text anywhere under the host tree; retry succeeds once the source is sealed; the pre-fix raw partial copy is set aside and republished; a retained valid run is never replaced by a different source; unlisted file, bad hash and subdirectory are each refused with nothing copied; leftover staging is redone; `all` publishes sealed runs and reports unsealed ones (RC 1).

Not done: no Sysgen or guest run and no Docker volume test (the image check used a bind mount). The `.rejected/` copy of a pre-fix partial run may hold raw text; it is local only and not exported. K14-IO1 still open with the coordinator. Next: focused re-review of R14-8, then human M0a and ADR-0007/0008 decisions.


### Independent focused R14-8 acceptance — 2026-11-28

Reviewed `af84a3c` (fix `4e094ce`) in isolated worktree `artifacts/review/OSE-014-r7`, branch `review/OSE-014-r7`. **R14-8 closed; all R14-1..8 findings closed, no new findings. Independent technical review accepted**, including the previously recorded standalone cold build, package/runtime/recovery results and the documented K14-IO1 limitation. Human M0a acceptance under acceptance test6 and ADR-0007/0008 decisions remain pending; the card stays REVIEW for that gate.

The new publisher verifies the source seal and exact regular-file set inside the container before copying, verifies staging before publication, preserves valid retained copies and recovers invalid pre-fix copies. The host verifies the published copy and staging before adding files without replacing retained evidence. Both original real-Docker reproductions were independently repeated with the real `sysgen.sh export`: an unsealed run returns1 without copying its synthetic raw log to the host; after redacting/sealing and independently verifying the source, retry returns0 and publishes a complete clean copy. The source seal uses the producer's canonical `./filename` format. The seven publisher regressions also pass: unsealed refusal, successful retry, pre-fix partial recovery, retained valid copies, invalid file/hash/subdirectory refusal, leftover staging recovery and mixed `all` publication.

Independent commands/results (outputs and RC sidecars in `artifacts/evidence/review-ose-014-r7/`):

| Command/check | RC | Result |
|---|---|---|
| `PYTHON=python sh scripts/host/test-sources.sh`; `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v` | 0,0 | **197/197 passed, no skips**, including prior retention/redaction/exception and new publication regressions |
| `python -I scripts/export/export.py --out artifacts/standalone --version 0.2.4` | 0 | Fresh export from af84a3c24729358039c3a450fd68a53036a63b80;55 copied+7generated; all62 hashes verified, publisher included; no Git/task/status data copied |
| Same source-fetch/host suite in standalone | 0,0 | **131 passed/four deliberate OSE-only skips**,135 total |
| `python -I artifacts/evidence/review-ose-014-r7/export-author-audit.py` | 0 | Export62/62 and author13/13 hashes match; author manifest SHA256 6a634a8997eb923f2c7e53548acf719c2ef0dd3eff2ac56b1809d96da31caf0b |
| `python -I artifacts/evidence/review-ose-014-r7/normal-redaction-audit.py` | 0 | Three original cold logs/six replacements, idempotent and byte-identical to earlier sanitized copies; all206 cold-review evidence hashes unchanged; raw inputs read only in memory |
| `sh artifacts/evidence/review-ose-014-r7/unsealed-export.sh` | 0 | Actual exportRC1; no raw log copied to host; `unsealed-export-results.json` |
| `sh artifacts/evidence/review-ose-014-r7/unsealed-retry.sh` | 0 | Actual exports1 then0; source seal verified before retry, host copy clean and complete; `unsealed-retry-results.json` |

The two Docker probes used only synthetic file trees in previously nonexistent leased volumes `ose-review-014-r7-unsealed` and `ose-review-014-r7-unsealed-retry`. Reviewer-only tag mapping selected the prior cold-built pinned Hercules helper image for file operations; no emulator or real guest was run. Both volumes are removed, no containers are running and no leases remain. Probe credentials are synthetic; new real-log outputs are sanitized. Pre-fix `.rejected` copies can contain raw text and remain private local material as documented. No product source change, pin/dependency change, repeated full Sysgen/bootstrap, main merge, push or publication. Prior cold evidence and its documented one-recovery result remain accepted; K14-IO1 stays open with the coordinator. Human M0a/ADR decisions and repository/licence/publication decisions are separate; no new OSE-specific work is authorized by this review.

Final `python -I scripts/check_repo.py` and `git diff --check`: RC0. Reviewer evidence manifest `artifacts/evidence/review-ose-014-r7/REVIEW-SHA256SUMS`:51 files, SHA256 `cc89d391f6d3341c7cc3fa861821aa2d7b890accbbf45ce700cde9a5c225ea77`.

### Human gate — 2026-11-28

The human accepted M0a, ADR-0007 and ADR-0008 (Status lines set to Accepted by the human; Deciders lines updated). K14-IO1 deferred by the human ("don't worry about K14-IO1 at the moment"); it stays a known issue. Publication authorized to https://github.com/JonathanPrince/mvp-dev under the MIT licence (human choice). Per ADR-0008 the first release after M0a acceptance and publication approval is 1.0.0.

Export changes for publication: `scripts/export/export.py` default name `mvp-dev`, `REPO_URL`, generated `LICENSE` (MIT) and README text for the published repository; `tests/host/test_export.py` checks both. Cut-over steps 3–6 (ADR-0008 decision 4) are tasked as OSE-016 (OSE-015 is the release-image card on its own branch); until that is done, phase A applies (fixes are made in OSE and released to mvp-dev under a new version).

The MVP upstream issue is the human's to follow up; the draft was not posted by the agent.

### Publication — 2026-11-28

| Command | RC | Result |
|---|---|---|
| OSE host suite at the pre-export tree | 0 | 197 tests OK |
| `check_repo.py`; `git diff --check` | 0; 0 | OK |
| `export.py --version 1.0.0` from `708ff6ad4a22` | 0 | 55 files + 8 generated (now with `LICENSE`) |
| in the export: `test-sources.sh`, host suite | 0, 0 | 135 tests OK, 4 deliberate OSE-only skips |
| manifest check of the committed tree | 0 | 64 tracked files = manifest; every committed blob matches its sha256; no email, local path or cache file tracked |
| push to https://github.com/JonathanPrince/mvp-dev | 0 | `main` = `f26b91ceccf5`, annotated tag `v1.0.0` (`fd6e781f705f`) |

The release commit uses the maintainer's GitHub noreply address, not a personal email, and was made with `core.autocrlf=false` so the published bytes match `MANIFEST.json`. The suite output is kept locally in `artifacts/evidence/ose-014/publish/`. Next: OSE-016 (cut-over steps 3–6), then M0b (OSE-006/007/008).


### Independent post-acceptance/publication review — 2026-11-29

**Accepted, no actionable findings.** Reviewed OSE `1d1bd3f..c1a79a7` on isolated branch/worktree `review/OSE-014-r8` / `artifacts/review/OSE-014-r8`. Scope includes publication preparation708ff6a, publication record7223e64, renumbering e800002 and merge c1a79a7. The supplied human M0a/ADR-0007/0008 acceptance, K14-IO1 deferral and MIT publication authorization agree with the recorded gate; this review does not issue a new release or change those decisions.

Independent checks (commands, output/RC sidecars and audit code under `artifacts/evidence/review-ose-014-r8/`):

| Check | RC | Actual result |
|---|---|---|
| `git clone --no-checkout https://github.com/JonathanPrince/mvp-dev.git artifacts/published`; inspect refs, commit and annotated tag | 0 | Public main f26b91ceccf545ad07cca50ef344618c1e6417e4; annotated v1.0.0 fd6e781f705f60206290aa1dc519787cf89b843d peels to that commit; one root commit; author, committer and tagger use GitHub noreply |
| Detached clean checkout708ff6a: `python -I scripts/export/export.py --version 1.0.0 --out ../fresh-export` | 0 |55 copied+8generated from708ff6ad4a22; no dirty files |
| `python -I artifacts/evidence/review-ose-014-r8/audit.py` | 0 | All63 payload blobs byte-identical to fresh export and their manifest hashes; exact64-file tag tree (63 payloads plus MANIFEST.json), no extra paths; parsed manifests differ only in `exported` |
| `python -I -m unittest discover -s tests/host -p test_export.py -v` | 0 |11/11 pass: credential/placeholder/config handling, pre-write refusal, forbidden paths, manifest content, existing target and third-party coverage |
| Four real-export generated-content probes in audit.py | 0 | Injected synthetic uppercase and quoted/lowercase password literals separately into LICENSE and README; every case refuses before target or partial directory creation |

Published MANIFEST.json SHA256: `c68e747f88e2cdc73c6f5f6445bf0a5aa1b99184f2386db3137036a5c696eb01`. Comparison reads committed Git blobs, avoiding checkout newline conversions. The complete tracked tree has no artifacts/cache files, personal email, personal local path or credential-scanner match. The only content email is `t@example.invalid` in two Git test fixtures, a reserved synthetic address; the card's “no email” publication shorthand is understood as no personal email. No third-party source/binary payload is included; only pins, small reviewed patches, project code and documentation. Third-party components retain their licences and are fetched by the existing scripts. MIT text is the standard grant/disclaimer for platform-owned files.

README, LICENSE, accepted ADR status lines, human/publication sections, gate/task-board rows and OSE-016 agree: version1.0.0 follows human acceptance/authorization; OSE remains canonical in phase A until cut-over; fixes are reviewed in OSE and re-exported with a new version. OSE-016 maps ADR-0008 decision4 steps3–6 to lock splitting, import/manifest enforcement, byte-identical pinned vendoring and exporter migration. OSE-015 remains the separate release-image task. c1a79a7 has two parents and integrates e800002; publication itself used the earlier708ff6a as recorded.

The author's local host-suite and export-suite outputs were inspected and hashed in author-evidence.json:197 tests OK and135 tests OK with4 deliberate OSE-only skips. These full suites are author evidence, not newly rerun by this reviewer. Focused independent checks suffice because the post-acceptance executable change is limited to export naming/generated publication text, with no build, package, lease, guest or privileged behavior change. Prior independent cold/guest acceptance remains retained. No Sysgen, emulator/guest run, lease, K14-IO1 investigation, OSE-015/016 implementation, product source edit, main merge, push or publication performed by the reviewer.

Final repository and whitespace checks RC0. MANIFEST.json also matches byte-for-byte after replacing only its exported timestamp. Reviewer evidence manifest `artifacts/evidence/review-ose-014-r8/REVIEW-SHA256SUMS`:22 files; SHA256 `2276c745471a5c26ffa7995867545b903c32c6140e09feff22da12a931b44e65`.
