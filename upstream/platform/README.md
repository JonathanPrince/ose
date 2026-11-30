# Vendored platform: mvp-dev

OSE consumes the MVS/CE MVP package development platform as a pinned, vendored release (ADR-0008 decision 3; cut-over OSE-016).

- **Source:** https://github.com/JonathanPrince/mvp-dev (canonical; MIT, see `LICENSE` here).
- **Pin:** component `mvp-dev` in `ose.lock.json` at the repository root: tag, commit, version and the sha256 of `MANIFEST.json` here.
- **Files:** every file of the release, at its platform path, except the entry's `not_vendored` list (the platform's own README, Makefile, release tooling and similar). That includes `dependencies.lock.json`, which is the platform's lock; OSE's own pins are in `ose.lock.json`.
- **Check:** `python -I scripts/platform/vendor.py check`, also run by `scripts/check_repo.py`, fails when any vendored file differs from the manifest. Do not edit vendored files: make the change in mvp-dev, release it, then update OSE.
- **Update:** `docs/runbooks/platform-vendoring.md`.
- **Local patches:** none. ADR-0008 allows a temporary reviewed patch under `upstream/platform/patches/` for an urgent fix; the check does not support one yet, so adding one also means extending `vendor.py`.
