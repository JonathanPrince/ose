# 0008 — Platform foundation version, ownership and OSE consumption
Status: Accepted
Date: 2026-11-27
Deciders: human maintainer (direction chosen 2026-11-27: the new repository becomes canonical; ADR accepted 2026-11-28)
Supersedes / superseded by: —

## Context (with evidence links and confidence)
Spec §4.1 requires the foundation's ownership and versioning, and how OSE consumes its releases, to be recorded, and says to "avoid independently maintained copies of the same harness". Spec §5.1 item 5 requires a tested foundation version and an OSE migration/consumption plan. Review finding R14-5 (OSE-014 card) found neither documented.

Current state (observed):
- The platform is the 52 paths in `scripts/export/files.txt`. They live in OSE and are edited there.
- `scripts/export/export.py` copies them into a new tree with `VERSION` and `MANIFEST.json`. The manifest holds the source commit and the sha256 of every copied and generated file.
- Export 0.1.1 (source `13bf9cc`) was validated standalone from scratch (OSE-014 card, 2026-11-27).
- `dependencies.lock.json` is exported whole. It also pins OSE-only components (`ufsd`, `ufsd-utils`, `ftpd`, `httpd`, `mvsmf`, `mbt`, `brexx370`).

No platform repository exists yet. Its name, destination, licence and publication are open human decisions (spec §9).

## Decision
1. **Version.**
   - The platform uses semantic versioning, MAJOR.MINOR.PATCH, recorded in `VERSION` and in `MANIFEST.json`.
   - The versioned interface is:
     - the generated `Makefile` targets;
     - the command lines and exit codes of `scripts/build.sh`, `scripts/pkg-guest.sh`, `scripts/guest/guest.py`, `scripts/sysgen.sh`, `scripts/smoke.sh` and `tests/integration/mvp/mvp_e2e.sh`;
     - the `package.ini` schema;
     - the lease, snapshot and restore protocol;
     - the evidence layout.
   - A change that can break a package project bumps MAJOR. While the version is 0.x, it bumps MINOR instead. Fixes bump PATCH.
   - 1.0.0 is the first release after the human accepts M0a and approves publication.
   - The tested foundation version is 0.1.1 (`13bf9cc`). The R14 rework changes `make build` to require `DIR`, so the next export is **0.2.0**.
2. **Canonical source, in two phases.**
   - **Phase A** (now, until the human creates the repository):
     - OSE is canonical.
     - Platform files are edited only in OSE, on task branches, with review.
     - Each export is a numbered snapshot of one OSE commit, never edited after export.
     - A fix to an export is made in OSE and re-exported under a new version.
   - **Phase B** (from the cut-over in decision 4):
     - The platform repository is canonical.
     - Platform files are edited only there, under its own review. Its maintainer is the human; the agent roles are as in AGENTS.md.
     - OSE no longer edits them. An OSE task that needs a platform change opens the change in the platform repository first.
3. **How OSE consumes a release (phase B).**
   - **Pin.** OSE pins one platform release, a tag and its commit, as a component in its dependency lock, together with the sha256 of that release's `MANIFEST.json` (ADR-0004 rules).
   - **Layout.** The release's files are vendored into OSE at their platform paths, so OSE's scripts keep their current paths.
   - **Check.** `scripts/check_repo.py` fails if any vendored file differs from the release manifest. A local edit to a platform file is therefore a failing check, not a fork.
   - **Updates.** An update has its own task card: import the new release, run the OSE host suite and the affected guest gates, then review. Release notes list interface changes; a deprecated interface stays for at least one MINOR release before removal.
   - **Urgent fixes.** An urgent OSE-side fix goes to the platform as a PATCH release. A temporary local patch is allowed only as a reviewed entry in `upstream/platform/patches/` (ADR-0004), and is dropped at the next bump.
   - **OSE-owned files.** OSE-specific files are never vendored and stay OSE's: `scripts/deploy.sh`, the audit drivers, the OSE tests and docs, `spec/`, `tasks/` and `docs/status.md`.
4. **Cut-over** (one task, after the human creates the repository):
   1. Validate a fresh export standalone, as was done for 0.1.1.
   2. Make it the repository's first commit, tagged with its version.
   3. Split the dependency lock. The platform keeps Hercules, sysgen, MVP, RAKF, the toolchain, the MVP packages and the Debian snapshot pins. OSE keeps its own components, such as UFSD and BREXX.
   4. Add the vendoring check and the import script to OSE.
   5. Replace OSE's platform files with the vendored release, and confirm byte identity against the manifest.
   6. Move `scripts/export/` out of OSE, because the platform repository then releases itself.

   Until then, phase A applies.

## Alternatives considered
- **OSE stays canonical**, with the separate repository a read-only export. This is simple, but platform users then depend on OSE's cadence and review, and platform history is split from its users.
- **Git submodule**, with the platform repository canonical. It pins by commit, but adds submodule handling to every OSE checkout, worktree, export and review, and moves the platform files under a subdirectory, which changes all their paths.

## Consequences (incl. what would make us revisit)
- Until cut-over there is still one copy, OSE's, so there is no drift. After cut-over, drift is prevented mechanically by the manifest check, not by convention.
- OSE gains one pinned component and a recurring update task.
- Platform pins move out of OSE's lock at cut-over. An OSE need for a newer pin then goes through a platform release.
- Revisit if the human chooses a destination that cannot host tags, or if OSE needs to diverge from the platform for long, which would call for a fork decision instead.

## Clarification — cut-over (human decision 2026-11-30)
- **Lock split by use.** Decision 4 step 3 named UFSD and BREXX as OSE components. The pinned sysgen installs `ufsd`, `brexx370`, `ftpd`, `httpd`, `mvsmf`, `sdsf` and `ufsd-utils` into every platform guest, so they are part of the platform guest's provenance and stay in this lock. Only components that nothing in the platform uses move to OSE's lock: `mbt` and the `ufs370` exclusion. Release 1.0.1 removes them here.
- **Phase B from 1.0.1.** Steps 1–2 were done with 1.0.0 (2026-11-28). Release 1.0.1 replaces OSE's `scripts/export/` with `scripts/release/manifest.py` (step 6); the manifest lists every tracked file and its sha256, with no source-commit fields. OSE completes steps 3–5 by vendoring 1.0.1 (OSE task OSE-016). From 1.0.1 this repository is canonical and platform changes are made here (`docs/releasing.md`).
