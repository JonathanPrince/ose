# Updating the vendored mvp-dev platform (OSE)

The platform scripts, tests, runbooks and `dependencies.lock.json` in this repository are vendored from a pinned mvp-dev release (`upstream/platform/README.md`, ADR-0008). They are not edited here.

## Changing the platform
1. Make the change in https://github.com/JonathanPrince/mvp-dev on a branch, with its tests (`docs/releasing.md` there), and get it reviewed.
2. The maintainer releases it as a new version and tag.
3. Update OSE, below.

## Updating OSE to a release (one task card per update)
1. On a task branch: `python -I scripts/platform/vendor.py import --tag vX.Y.Z`. It clones the tag, checks every release file against the release's `MANIFEST.json`, copies the vendored files, removes files the release dropped, and updates the `mvp-dev` pin in `ose.lock.json`. It refuses to overwrite an OSE file that the previous release did not vendor; resolve that by hand.
2. Read the release's `CHANGELOG.md` for interface changes and the import's list of updated and removed files.
3. Run `python -I scripts/check_repo.py` (includes the vendoring check) and the OSE host suite; rerun the affected guest gates under a lease.
4. Commit the import as its own commit and request review.

## Exit status
`vendor.py`: 0 ok; 1 check or verification failure (each problem named); 2 usage or environment error, such as a tag that cannot be cloned.
