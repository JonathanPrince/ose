# OSE-016 — Platform repository cut-over (ADR-0008 decision 4, steps 3–6)
Status: MERGED (VERIFIED at 394769d; mvp-dev v1.0.1 published; GitHub import 0 changed)
Milestone: M0a follow-up (before M0b OSE work changes platform files)
Dependencies: OSE-014 (merged); mvp-dev 1.0.0 published at https://github.com/JonathanPrince/mvp-dev; mvp-dev 1.0.1 (this task, platform side)
Owner: coordinator
Risk: medium
Model tier: standard
Reviewer tier: standard independent review
Budget: local-only unless explicitly approved
Branch: task/OSE-016-platform-cut-over
Guest resources: none for the cut-over itself; the OSE host suite and affected guest gates after vendoring need a lease
Baseline commit: 63f0711 (OSE main); mvp-dev v1.0.0 f26b91c

## Goal and non-goals
Finish the ADR-0008 cut-over after steps 1–2 (fresh export validated standalone and published as the first commit of mvp-dev, tagged v1.0.0, on 2026-11-28; see OSE-014 handoff):

3. Split the dependency lock: the platform keeps Hercules, sysgen, MVP, RAKF, the toolchain, the MVP packages and the Debian snapshot pins; OSE keeps its own components (UFSD, BREXX, …).
4. Add the vendoring check (`scripts/check_repo.py` fails if a vendored file differs from the pinned release manifest) and an import script to OSE.
5. Replace OSE's platform files with the vendored v1.0.0 release and confirm byte identity against its `MANIFEST.json`; pin the release (tag, commit, manifest sha256) in the OSE lock (ADR-0004 rules).
6. Move `scripts/export/` out of OSE (the platform releases itself).

Non-goals: platform changes (those go to mvp-dev first), K14-IO1, OSE-owned files listed in ADR-0008 decision 3.

## Inputs and primary references
`docs/adr/0008-platform-version-and-ose-consumption.md` (Accepted), ADR-0004, `scripts/export/files.txt`, mvp-dev v1.0.0 `MANIFEST.json`.

## Allowed files / interfaces
`dependencies.lock.json`, `scripts/check_repo.py`, new import script, vendored platform paths, `scripts/export/` (removal), docs and tests for these.

## Acceptance tests (commands and expected outcomes)
- Vendored files byte-identical to the v1.0.0 manifest; `check_repo.py` RC 0, and RC 1 after a deliberate local edit to a vendored file.
- OSE host suite passes; affected guest gates rerun under lease, or the reason they are not needed recorded.

## Escalation triggers
Any vendored file that differs from the release; any change that needs a platform edit; lock entries whose ownership is unclear.

## Handoff
Human decisions 2026-11-30: split the lock **by use** (the platform keeps every component its guest or build contains, including the sysgen-installed ufsd, brexx370, ftpd, httpd, mvsmf, sdsf and ufsd-utils; only `mbt` and the `ufs370` exclusion move to OSE), recorded as a clarification in ADR-0008; and release the platform side as mvp-dev 1.0.1 (branch → independent review → maintainer push and tag) before OSE vendors it.

- **Platform side (mvp-dev, branch `release/1.0.1`, local; not pushed):** `97a2428` README (repository canonical), ADR-0008 clarification, `docs/releasing.md`, `CHANGELOG.md`, `scripts/release/manifest.py` (`write`/`check`, schema 2: every tracked file and its sha256) with `tests/host/test_release.py`, lock without `mbt`/`ufs370`, THIRD-PARTY row removed, VERSION 1.0.1; `f9ec8e8` MANIFEST.json (67 files). Local annotated tag `v1.0.1` on `f9ec8e8`, **not pushed**.
- **OSE side (this branch):**
  - step 3: new `ose.lock.json` with the `mvp-dev` pin (tag, commit, version, manifest sha256, `not_vendored`) plus `mbt` and the `ufs370` exclusion, moved unchanged. `dependencies.lock.json` is now the vendored platform lock.
  - step 4: `scripts/platform/vendor.py` (`check`; `import --tag` clones the tag, verifies the release against its own manifest, copies, removes dropped files, updates the pin, refuses to overwrite non-vendored OSE files unless `--adopt-existing`, used once here). `scripts/check_repo.py` validates both locks, rejects a component pinned in both, and runs the vendoring check.
  - step 5: imported v1.0.1 from the local clone: 55 vendored files, 53 already byte-identical, 2 updated (`dependencies.lock.json`, ADR-0008); `upstream/platform/MANIFEST.json` and `LICENSE` kept.
  - step 6: removed `scripts/export/` and `tests/host/test_export.py`.
  - docs: `upstream/platform/README.md`, `docs/runbooks/platform-vendoring.md`, README.

| Command | RC | Result |
|---|---|---|
| mvp-dev 1.0.1: `test-sources.sh`; host suite | 0; 0 | 140 tests OK, 4 deliberate skips (135 + 5 release tests) |
| mvp-dev: `manifest.py check` | 0 | OK, 67 files, version 1.0.1 |
| OSE: `vendor.py import --tag v1.0.1 --source <local clone> --adopt-existing` | 0 | 55 vendored, 2 changed, 0 removed |
| OSE: `vendor.py check`; `check_repo.py`; `git diff --check` | 0; 0; 0 | OK |
| OSE host suite | 0 | 196 tests OK (197 − 11 export tests + 8 vendor + 2 check_repo) |

Evidence (local): `artifacts/evidence/ose-016/`.

- Tests not run and why: no guest gate; no platform script changed (53 files byte-identical, the 2 changed files are the lock and an ADR). Import from GitHub not run: v1.0.1 is not pushed yet.
- Decisions / ADRs: ADR-0008 clarification (in mvp-dev, vendored here).
- Known defects / blockers: the pin's commit `f9ec8e8` and manifest sha256 are of the local, unpushed tag; if review changes mvp-dev 1.0.1, re-tag locally and re-import before the push. Local patches (`upstream/platform/patches/`) are not supported by the check yet. K14-IO1 deferred.
- Next action: independent review of both sides; then the maintainer merges `release/1.0.1` to mvp-dev `main` (fast-forward), pushes `main` and tag `v1.0.1`; then `vendor.py import --tag v1.0.1` from GitHub must report 0 changed, and OSE-016 merges.
- Usage/cost if available: not recorded.
## Independent review and gate result


### Independent review — 2026-11-30

Reviewed OSE267cf71 (base63f0711), mvp-dev97a2428/f9ec8e8 and its local annotated v1.0.1 tag, in isolated branch/worktree `review/OSE-016-r1` / `artifacts/review/OSE-016-r1`. **Changes requested: R16-1..3 below, all P2, in OSE's importer.** No product fixes made. The platform release's current manifest, lock split and unchanged guest/build bytes pass independent verification; these importer findings do not invalidate the retained M0a cold/guest result.

**R16-1 [P2] — validate the complete schema-2 release contract before importing (`scripts/platform/vendor.py:149–155`).** `verify_release` hashes only entries that happen to be listed and compares the tag only with the JSON version. It never compares the manifest inventory with the release's tracked files or its version with VERSION. In a synthetic two-release Git fixture, the new release still tracks `scripts/drop.sh` but omits it from MANIFEST.json. The platform's own `manifest.py check` correctly returns1; OSE import returns0, deletes the previously vendored script as “dropped”, updates the pin and subsequently reports a clean vendoring check. A separate internally hash-consistent release with VERSION2.0.0 but manifest/tag1.0.1 is also rejected by the release checker and accepted by the importer. Before any OSE mutation, require the exact tracked payload inventory (excluding MANIFEST.json), unique safe paths, and agreement among VERSION, manifest version and requested tag. Add both regressions with proof that files, kept manifest and pin remain unchanged on refusal. Evidence: `probe-results.json`, `probe-output.txt`, `import-audit-results.json`, `import-audit-output.txt`.

**R16-2 [P2] — preflight resolved destination paths and ancestors before copying (`scripts/platform/vendor.py:172–182`).** Lexical `safe()` does not constrain filesystem resolution. With `ose/docs` a Windows junction to a sibling directory outside the synthetic OSE root, a normal release entry `docs/new.md` is copied outside OSE; import returns0 and `vendor.check` returns[]. No adoption flag was used. A separate existing-parent-file conflict (`docs` is an OSE-owned regular file, release adds `docs/new.md`) is missed by the direct-leaf clash test: earlier sorted files have already been updated when mkdir raises FileExistsError; the old pin/manifest remain, leaving a partial import. Resolve and validate all destination/metadata/removal paths against the intended root, reject unsafe links/junctions and incompatible existing ancestors before any copy or deletion. Return a normal refusal with no changed bytes for these detectable conflicts. Add junction/symlink escape and parent-file regressions; do not broaden adoption into permission to follow paths outside the root. Evidence: `junction-results.json`, `junction-output.txt`, `probe-results.json` (parent_file_conflict).

**R16-3 [P2] — authenticate the old kept manifest before using it as an ownership/deletion list (`scripts/platform/vendor.py:163–165`).** Import reads the previous manifest directly without checking it against `ose.lock.json`'s manifest_sha256. A changed manifest can therefore nominate OSE-owned files for deletion, or bypass the non-vendored-file protection. In the independent fixture, adding an OSE-owned `src/ose-native.c` entry to the kept manifest makes the existing vendoring check report a hash mismatch. Re-importing the valid original tag nevertheless returns0, deletes that native file as a dropped platform file, replaces the bad manifest and ends with a clean check. Validate the old manifest's pinned identity before deriving `old`, and refuse without mutation if it is missing/corrupt where a prior vendored release is expected. Preserve the explicit initial cut-over/adoption case. Regression: tampered old manifest naming a native file must leave that file, all platform bytes and the pin intact. Evidence: `old-manifest-results.json`, `old-manifest-output.txt`.

Independent positive audit: exact local tag peels to f9ec8e8c48856baeebdf11994d89eb5ec2be7969; schema2 lists67 payloads and exactly covers the tag's tracked files except MANIFEST.json; every payload hash matches its committed blob. Manifest SHA25678effacb5bb3327e3fe68deab9911afa0d37f1e3e5956f6fb243b5e229eeb189 matches OSE's pin and kept manifest. All55 vendored files match;53 are byte-identical to1.0.0, with only dependencies.lock.json and ADR-0008 changed. Kept LICENSE matches the tag. `mbt` and `ufs370` entries are structurally identical to the old lock with every value retained; the remaining component/exclusion inventories are unchanged and docker-mvsce stays excluded in the platform lock. Exporter/tests removed as specified. README, releasing/changelog and ADR clarification reflect the supplied human lock-by-use decision and phase B. `audit.py`/`audit-results.json` capture these assertions.

A real `vendor.py import --tag v1.0.1 --source <isolated local clone>` into a disposable copy of OSE's55 vendored files/pin/metadata returns0:55 files,0 changed,0 removed; every copied byte including the pin remains unchanged. Real target `vendor.py check` and `check_repo.py` pass; duplicate-component/local-edit checks are in the independently run suite. The failure probes use temporary synthetic Git repositories only (including their synthetic tags); the junction points to another disposable directory in its own fixture and is removed before cleanup. No OSE-owned real file, platform source repository, guest, lease, Docker resource or actual release tag was mutated. No source fixes, OSE-015 work, K14-IO1 investigation, merge, push or publication. GitHub import remains unrun because v1.0.1 is unpublished. Next: fix importer R16-1..3, add refusal regressions and request focused re-review; human owns integration/publication.


Independent commands/results (logs, RC sidecars and reproducible probe programs in `artifacts/evidence/review-ose-016-r1/`):

| Command/check | RC | Result |
|---|---|---|
| OSE: pinned `test-sources.sh`, then `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v` |0,0|**196/196 passed, no skips**, including8 vendor and2 new check_repo cases |
| Isolated platform tag: same pinned fetch/full host suite |0,0|**136 passed,4 deliberate OSE-only skips** (140 total); all5 release-manifest tests pass |
| Platform `python -I scripts/release/manifest.py check` |0|67 payloads, version1.0.1 |
| Review audit.py / import-audit.py |0,0|Release/hash/lock assertions and real0-change local repeat import pass; separate VERSION defect reproduced |
| Review probes.py / junction-probe.py / old-manifest-probe.py |0,0,0|Defect reproductions complete; underlying bad imports return0 or raise FileExistsError as recorded in their JSON, not acceptance passes |
| OSE `python -I scripts/platform/vendor.py check`; `python -I scripts/check_repo.py` |0,0|Current real tree matches its pin and both locks validate |

Full-suite success does not close the separately reproduced negative-path findings. Acceptance remains changes requested; no platform source defect found in the requested manifest/write/check or lock work. Preserve these passing results for focused importer rework. No full Sysgen/guest repeat was needed because the53 guest/build files did not change; GitHub import is deferred until human publication.

Final repository/whitespace checks RC0. Reviewer evidence manifest `artifacts/evidence/review-ose-016-r1/REVIEW-SHA256SUMS`:47 files; SHA256 `adf7bda1c5db45efbca8166737bb59aad7a951a0acaab95a827be4bd2d8404b7`. All47 hashes independently rechecked before commit.

### R16-1..3 rework (author) — 2026-11-30

Review `3266184` merged. All three findings are in `scripts/platform/vendor.py`; mvp-dev 1.0.1 is unchanged (still `f9ec8e8`, local tag).

- **R16-1** `verify_release` now checks the whole release contract before anything changes: the manifest lists exactly the tag's tracked files except `MANIFEST.json` (`git ls-files -s`), each once (case-folded), as regular files (git mode 100644/100755: no links or submodules), each hash matches, and tag = `v` + manifest version = `VERSION`. Manifest entries are validated (`safe` path, 64-hex sha256); `safe` also rejects empty, `.`, trailing-dot/space and control-character components.
- **R16-2** every path to be written or removed (vendored files, removals, kept manifest, LICENSE, lock) is preflighted by `unsafe_path`: walking from the OSE root, no component may be a link or junction, an existing ancestor must be a directory and an existing leaf a regular file, and the resolved path must stay inside the root. A failure refuses the import with nothing changed. Writes are staged beside their targets (directories it creates are removed again if staging fails) and then renamed into place, the lock last. `check` also reports a vendored file reached through a link.
- **R16-3** the kept manifest is trusted as the list of files OSE may replace or delete only if its sha256 matches the pin; otherwise the import is refused. Without a kept manifest only `--adopt-existing` (the initial cut-over) may import, and adoption does not bypass a mismatching one.

Regressions (`tests/host/test_platform_vendor.py`, 7 new; each asserts the whole synthetic OSE tree is byte-identical after the refusal): manifest omitting a still-tracked file; VERSION disagreeing with tag/manifest (internally hash-consistent); path listed twice; junction (Windows) or symlink out of OSE, plus `check` through the link; existing file where a directory is needed, with a file sorted earlier not written; tampered kept manifest naming an OSE-owned file, with and without `--adopt-existing`; missing kept manifest without the flag. Against the previous importer the 7 fail (6 failures, 1 error: the parent-file `FileExistsError`); with the fix all pass.

| Command | RC | Result |
|---|---|---|
| vendor tests | 0 | 15 OK |
| the 7 R16 tests against the previous `vendor.py` (`git show HEAD:…`, restored after) | 1 | 6 FAIL, 1 ERROR, as expected |
| `vendor.py import --tag v1.0.1 --source <local clone>` (no `--adopt-existing`) | 0 | 55 vendored, 0 changed, 0 removed; `ose.lock.json` unchanged |
| `vendor.py check`; `check_repo.py`; `git diff --check` | 0; 0; 0 | OK |
| OSE host suite | 0 | 203 tests OK |

Evidence (local): `artifacts/evidence/ose-016/r16-suite.txt`, `r16-tests-against-old-importer.txt`.

Not done: GitHub import (v1.0.1 not pushed); no guest gate (no platform file changed). The final renames and removals are not transactional across files; a failure there (after a passing preflight and staging) leaves `check` failing loudly rather than a silent partial import. Next: focused re-review of R16-1..3.


### Independent focused re-review — 2026-11-30

Reviewed a99bf2b on isolated branch/worktree `review/OSE-016-r2` / `artifacts/review/OSE-016-r2`. **R16-1 and R16-3 closed. Changes requested: R16-2 remains open for the newly added staging paths; new P2 R16-4/R16-5 below.** High-tier re-review following the failed first review (tasks/README.md escalation rule). No product source fixes made. mvp-dev remains unchanged at f9ec8e8/local v1.0.1; its previous independent acceptance checks are retained.

Independent `replay.py` reconstructs all seven original refusal cases using disposable Git fixtures: omitted tracked file, internally hash-consistent VERSION mismatch, duplicate entry, parent-file conflict, junction escape, tampered kept manifest (both with and without adoption) and missing kept manifest. Every import returns1 and leaves all file bytes unchanged; the external junction target remains empty. The implementation now validates exact tracked inventory/modes, unique safe paths/hashes and version agreement; authenticates the old kept manifest before deriving ownership; and preflights the final destinations, removals and metadata. These checks close R16-1/R16-3 and fix the original R16-2 final-path reproductions.

**R16-2 remaining [P2] — exclusively create and own the staging files (`scripts/platform/vendor.py:337–342`).** `apply()` generates a predictable sibling `.<name>.vendor-tmp` and calls write_bytes without checking or exclusively creating it. These staging paths are absent from unsafe_path preflight. In an independent actual-import fixture, a pre-existing OSE-owned `scripts/.a.sh.vendor-tmp` is overwritten and subsequently removed by rename; import returns0 and vendor.check returns[]. In a second fixture that staging name is a hard link to a synthetic file outside the OSE root: staging overwrites the external file, again with importRC0 and a clean check. No race, privilege, final-rename failure or adoption flag is needed. This is distinct from the disclosed nontransactional final-apply limitation. Allocate each staging file with unique exclusive creation, write via the created descriptor, and clean up only files created by this invocation; preserve/refuse existing files and links rather than opening them. Add whole-tree/outside-file preservation regressions for pre-existing stage names (regular files and links), including failed staging. Evidence: staging-probe.py, staging-output.txt, staging-results.json.

**R16-4 [P2] — preserve the documented Python baseline in link detection (`scripts/platform/vendor.py:122–123`).** Unconditionally calling Path.is_junction breaks Python3.9–3.11 even on ordinary POSIX paths. README.md:41 advertises make check anywhere with Python3.9+, and the vendored build-host runbook:40 also specifies3.9+. Independently ran `python3 -I scripts/check_repo.py` under the existing pinned Debian helper image, Python3.11.2, with the review tree mounted read-only: RC1/AttributeError at is_link (`PosixPath` has no is_junction). The same vendor check works on the Windows3.14 review host. Use compatible platform-aware link/junction detection that retains path safety on supported Python versions, and add an older-Python check. Do not silently waive junction protection on older Windows. Evidence: python-version.txt/.rc, python311-check-repo.txt/.rc. This helper started only Python, as UID1000, with no guest volume or emulator; --rm removed it on exit.

Independent release audit retains all67 payload hashes,55 vendored paths,53 files identical to1.0.0, exact kept manifest/LICENSE and the unchanged lock split. A real local v1.0.1 repeat import into a disposable OSE copy returns0 (55 files,0 changed,0 removed), preserves every byte including the pin and leaves no stage files. All47 sealed first-review evidence hashes remain unchanged. The platform suite was not rerun because platform code/tag did not change; first-review140-test result remains retained. No GitHub import (tag unpublished), guest gate/Sysgen repeat, original repository/tag edit, K14-IO1/OSE-015 work, merge, push or publication. The disclosed final-rename/removal nontransactionality is recorded as a limit; these findings concern earlier staging writes and supported-host checks. Next: fix R16-2 staging ownership and R16-4 compatibility, add focused regressions and request re-review.


**R16-5 [P2] — publish completion metadata only after dropped-file removals succeed (`scripts/platform/vendor.py:346–349`).** The staged writes include the new kept manifest and lock; all are renamed into place before unlinking the dropped files. The described limit (“a failure makes check fail”) therefore does not hold for a removal failure. Independently held the previously vendored scripts/drop.sh open on Windows while a real synthetic1.0.0→1.1.0 import removes it. Import raises PermissionError; the pin and kept manifest already say1.1.0, the obsolete script remains, and vendor.check returns[]. This uses actual filesystem behavior, not a mocked unlink. Keep the completion pin/manifest unpublished until required removals finish, or retain an independently checked incomplete-import marker. A finalization failure must not certify an incomplete update as clean. Add a dropped-file deletion-failure regression and verify a nonzero check after any partially applied update. Full multi-file rollback is not requested. Evidence: removal-probe.py, removal-output.txt, removal-results.json.


Independent checks (outputs/RC sidecars and probe programs in `artifacts/evidence/review-ose-016-r2/`):

| Command/check | RC | Result |
|---|---|---|
| Pinned `test-sources.sh`; full `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v` |0,0|**203/203 passed, no skips**, including all15 vendor tests |
| `python -I .../replay.py` |0|All7 original refusal scenarios return1 and preserve file bytes; tampering also refused with adoption |
| `python -I .../audit.py`; `python -I .../positive-import.py` |0,0|Unchanged release/lock checks pass; actual local repeat import0 changed/removed, all47 prior reviewer evidence hashes match |
| `python -I .../staging-probe.py` |0 (reproduction complete)|Two actual imports return0 with a clean check despite deletion of an existing stage-name file or overwrite of an external hard-link target |
| `python -I .../removal-probe.py` |0 (reproduction complete)|Actual open-file removal raises PermissionError after new pin/manifest publication; obsolete file remains and vendor.check returns[] |
| Pinned Debian helper Python3.11.2, read-only tree: `python3 -I scripts/check_repo.py` |1|AttributeError: PosixPath has no is_junction; separate from the passing Windows3.14 suite |
| Windows `vendor.py check`; `check_repo.py` |0,0|Real review tree/pin remain valid |

Full Windows-suite success does not close the independently reproduced staging/compatibility/finalization failures. Acceptance remains changes requested (R16-2, R16-4, R16-5); preserve R16-1/R16-3 closure and the unchanged platform result for focused rework.

Final repository/whitespace checks RC0. Reviewer manifest `artifacts/evidence/review-ose-016-r2/REVIEW-SHA256SUMS`:44 files; SHA256 `461ab33c3eb51346f3d40b0e84d6ae7783f66d261b7646df13d6f755bc9a2b81`. All44 hashes rechecked before commit.

### R16-2 (staging), R16-4, R16-5 rework (author) — 2026-11-30

Review `4ca80a5` merged. Only `scripts/platform/vendor.py` and its tests changed; mvp-dev unchanged (`f9ec8e8`, local tag).

- **R16-2 (staging)** `stage()` creates each staging file with `tempfile.mkstemp` in the target's directory (O_CREAT|O_EXCL, unique random name `.<name>.<random>.vendor-tmp`) and writes through that descriptor, so an existing file, a link or a hard link is never opened. On a staging failure only files and directories created by this call are removed.
- **R16-4** `is_link()` uses `os.lstat`: a symlink, or on Windows any reparse point (junctions included; `st_file_attributes`, available on every supported Python). `Path.is_junction` (3.12+) is no longer used. On Windows this is stricter than before: any reparse point on a vendored path is refused.
- **R16-5** `apply()` now renames the platform files, then removes dropped files, and only then renames the completion metadata (kept manifest, LICENSE, lock; the lock last). If a rename or removal fails, the staged metadata is discarded and the old pin and kept manifest stay in place, so `check` fails until the import is repeated; the import reports `import incomplete`.

Regressions (`tests/host/test_platform_vendor.py`, 5 new): pre-existing old-style stage names (a regular OSE file and a hard link to a file outside OSE) are untouched by a successful import; a simulated staging failure leaves the whole tree byte-identical and removes the directories it created; a simulated removal failure keeps the old pin and manifest, leaves the obsolete file, makes `check` fail, leaves no stage files, and a repeat import completes; the same with a real open file on Windows (`WinError 32`); and on every Python 3.9–3.11 found on the host (here `py -3.10`), `is_link` detects a junction, `vendor.check` and `check_repo.py` pass. Against `a99bf2b` the 5 fail (1 FAIL, 4 ERROR; two of the errors are partly the new `stage`/`remove` seams being absent there).

| Command | RC | Result |
|---|---|---|
| vendor tests | 0 | 20 OK |
| the 5 new tests against `a99bf2b`'s `vendor.py` (restored after) | 1 | 1 FAIL, 4 ERROR |
| pinned image `ose-hercules:4.9.1-ee86c4de`, Python 3.11.2, read-only mount, `--network none`, no guest volume: `check_repo.py`; `vendor.py check` | 0; 0 | OK; OK |
| `py -3.10 -I scripts/check_repo.py` (Windows) | 0 | OK |
| repeat `import --tag v1.0.1` from the local clone | 0 | 0 changed, 0 removed, tree unchanged |
| `check_repo.py`; `git diff --check` | 0; 0 | OK |
| OSE host suite | 0 | 208 tests OK |

Evidence (local): `artifacts/evidence/ose-016/r16b-*`, `r16-python311-linux.txt`.

Not done: GitHub import (v1.0.1 not pushed); no guest gate. Remaining limit: renames of platform files are not rolled back on a later failure, but the completion metadata is never published unless every rename and removal succeeded, so `check` fails until the import is repeated. Next: focused re-review of R16-2, R16-4, R16-5.


### Independent focused R16-2/R16-4/R16-5 re-review — 2026-11-30

Reviewed394769d in isolated branch/worktree `review/OSE-016-r3` / `artifacts/review/OSE-016-r3`, high tier following the earlier failed reviews. **Focused reproductions pass: R16-2, R16-4 and R16-5 fixed; prior R16-1/R16-3 closures retained.** No new actionable finding in the code review. Full host-suite result is recorded below after completion. No product source changes by the reviewer.

R16-2: inspected mkstemp exclusive creation and descriptor writes. Independently reconstructed both prior actual-import cases: a pre-existing OSE-owned old-style stage name and a hard link to an external synthetic file both survive a successful update byte-identically; no newly created stage files remain. A separate injected staging error after an earlier successful stage preserves all file bytes and removes created directories. Only this invocation's files are cleaned up. `focused-replay.py` / `focused-replay-results.json` retain outputs and assertions.

R16-4: independently reran the original Linux reproduction in the existing pinned Debian helper image (Python3.11.2), UID1000, read-only review mount, --network none, no guest volume or emulator: both check_repo.py and vendor.py check return0. On native Windows Python3.10.2, both commands also return0; the full vendor regression additionally exercises junction detection on the older interpreter. The implementation uses lstat symlink/reparse metadata rather than the newer Path method. Full Linux build/guest workflow and Python3.9 runtime were not run; existing support limitations remain.

R16-5: inspected payload → removals → completion metadata ordering, with the lock last. Independently held the obsolete synthetic scripts/drop.sh open on Windows during the actual import: import returns1 normally, the old pin and kept manifest remain byte-identical, the obsolete file remains, vendor.check reports the partial update, and no stage files remain. Closing the handle and repeating completes successfully with the obsolete file removed and a clean check. This closes the exact earlier real-filesystem failure. The unit regression also covers an injected removal failure. Platform-file renames are not rolled back if a later step fails; this disclosed limit is retained, with completion metadata deferred until the payload/removal phase succeeds.

The seven earlier refusal replays all still return1 and preserve file bytes (including tampered kept manifest with adoption). The unchanged local mvp-dev tag still identifies f9ec8e8, all67 payload hashes match, all55 vendored files and kept manifest/LICENSE match the pin, and the lock split retains every original entry value. A real local v1.0.1 repeat import into a disposable OSE copy gives0 changed/0 removed and preserves all bytes including the pin. Both prior sealed reviewer manifests verify47/47 and44/44 hashes. No platform suite repeat was needed: platform code/tag are unchanged and prior140-test result remains accepted.

All fault probes use disposable synthetic repositories/files; their synthetic tags are separate from the real release. Helper containers run only Python and remove themselves on exit. No real guest, lease, source repository/tag edit, K14-IO1/OSE-015 work, product fix, main merge, push or publication. GitHub import is not run because v1.0.1 remains unpublished. After technical acceptance, human integration/publication remains separate: publish the reviewed platform commit/tag, repeat the normal GitHub import and require0 changed before OSE integration.


**Independent technical acceptance: VERIFIED, all R16-1..5 findings closed, no new actionable findings.** Commands/results (reviewer evidence `artifacts/evidence/review-ose-016-r3/`):

| Command/check | RC | Result |
|---|---|---|
| Pinned `test-sources.sh`; full `OSE_BASH='C:/Program Files/Git/bin/bash.exe' python -I -m unittest discover -s tests/host -v` |0,0|**208/208 passed, no skips**, including all20 vendor tests and native older-Python junction detection |
| `python -I .../focused-replay.py` |0|Existing regular/hard-link stage names preserved; failed staging leaves tree unchanged; actual Windows removal failure keeps old metadata and fails check; retry completes with no stage files |
| `python -I .../replay.py` |0|Seven earlier refusal cases still preserve bytes; adoption does not bypass tampered-manifest refusal |
| `python -I .../audit.py`; `python -I .../positive-import.py` |0,0|All67 release payload hashes/55 vendored files/lock entries verified; actual local repeat import0 changed/removed, pin unchanged |
| Native Windows Python3.10.2: `check_repo.py`; `vendor.py check` |0,0|Both pass |
| Pinned Debian Python3.11.2, read-only mount/network disabled: same commands |0,0|Both pass; exact earlier compatibility failure closed |
| First/second reviewer evidence verification |0|47/47 and44/44 hashes unchanged |
| Windows Python3.14 `vendor.py check`; `check_repo.py` |0,0|Real reviewed tree matches the pin |

Technical review is complete. Publication and integration are human steps: publish the reviewed unchanged mvp-dev1.0.1 commit/tag, then run the normal GitHub import and require0 changed before merging OSE. This review neither publishes the release nor claims a GitHub import ran. Retain the documented nontransactional payload-rename limit and existing platform host/guest support limits. No further code rework is requested.

Final repository/whitespace checks RC0. Reviewer evidence manifest `artifacts/evidence/review-ose-016-r3/REVIEW-SHA256SUMS`:48 files; SHA256 `5811217b1f6b104236e98074e12185c851490103f2090c79c9fc906dd72e4249`. All48 hashes rechecked before commit.

### Publication and merge — 2026-11-30

The maintainer approved publication. mvp-dev `main` fast-forwarded to `f9ec8e8` (`manifest.py check` OK, 67 files) and pushed with annotated tag `v1.0.1` (tag object `e1717544`, peels to `f9ec8e8c4885`); release commits use the GitHub noreply address. `python -I scripts/platform/vendor.py import --tag v1.0.1` from https://github.com/JonathanPrince/mvp-dev: RC 0, 55 vendored files, 0 changed, 0 removed, working tree unchanged; `vendor.py check` and `check_repo.py` OK. Evidence: `artifacts/evidence/ose-016/github-import.txt`. ADR-0008 phase B is in effect: platform changes are made in mvp-dev and reach OSE through `vendor.py import` (`docs/runbooks/platform-vendoring.md`).
