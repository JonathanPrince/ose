# OSE-016 — Platform repository cut-over (ADR-0008 decision 4, steps 3–6)
Status: BACKLOG
Milestone: M0a follow-up (before M0b OSE work changes platform files)
Dependencies: OSE-014 (merged); mvp-dev 1.0.0 published at https://github.com/JonathanPrince/mvp-dev
Owner: coordinator
Risk: medium
Model tier: standard
Reviewer tier: standard independent review
Budget: local-only unless explicitly approved
Branch: task/OSE-016-platform-cut-over
Guest resources: none for the cut-over itself; the OSE host suite and affected guest gates after vendoring need a lease
Baseline commit: main after the OSE-014 merge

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
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers: K14-IO1 (ZUM0008 SMPPTS I/O program check, first cold attempt) deferred by the human 2026-11-28.
- Next action:
- Usage/cost if available:
## Independent review and gate result
