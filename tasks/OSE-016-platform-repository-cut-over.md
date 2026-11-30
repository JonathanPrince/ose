# OSE-016 — Platform repository cut-over (ADR-0008 decision 4, steps 3–6)
Status: REVIEW (R16-1..3 importer fixes; focused re-review requested; then maintainer push/tag of mvp-dev v1.0.1)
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
