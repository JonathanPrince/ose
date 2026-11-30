# OSE-016 — Platform repository cut-over (ADR-0008 decision 4, steps 3–6)
Status: REVIEW (cut-over implemented against local mvp-dev v1.0.1; review of both sides, then maintainer push/tag of v1.0.1)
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
