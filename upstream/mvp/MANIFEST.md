# Upstream: MVS-sysgen/MVP

Pin: see `dependencies.lock.json` (`mvp`, `4c004a59`). Role: MVS/CE package manager; for M0a (ADR-0007) also the package format and installation path of the platform's example packages. Used unmodified except for the patch below.

## Patches

| ID | File | Purpose | Status | Upstream status |
|---|---|---|---|---|
| P-02 | `patches/0001-offline-update-without-git-pull.patch` | `MVP UPDATE` skips `git pull` when `MVP.ini` has `git_pull = no` and still loads the local `cache` and `desc/` into `MVP.PACKAGES`. Without the key, behaviour is upstream's. 7 lines in `MVP` | written 2026-11-27; host tests T-MVP-001..004 pass | not yet offered; outreach needs human approval |

Why P-02: `UPDATE` is the only way a package reaches MVP's on-MVS catalogue, and it runs `git pull` in the MVP folder first (`MVP:22-36, 316-343` at the pin). On a guest that moves MVP off its pin, the mutable fetch OSE-013 closed. See research 2026-11-27-mvp-package-workflow and ADR-0007.

## Interface for the platform (OSE-014)

On a leased guest volume (OSE-009), before any package is registered:

1. **Admit the clone:** `/work/sysgen/MVSCE/MVP` must be at the pin. Its tracked files must equal the pin, or the pin plus P-02 if P-02 was applied before (same tree comparison as OSE-003 step 1b). Anything else stops.
2. **Apply P-02 once:** `git -C /work/sysgen/MVSCE/MVP apply --check <patch>`, then `git apply <patch>`. Skip both if the tree already equals pin plus P-02.
3. **Set `git_pull = no`** in `/work/sysgen/MVSCE/MVP/MVP.ini` ([DEFAULT]). Keep every other key, including the generated `password`.
4. Register the package files in the MVP folder (`cache` line, `desc/NAME`, `packages/NAME`), then run `RX MVP UPDATE` on MVS. Its output must contain `MVP103I - git pull skipped`, and `git -C … rev-parse HEAD` must still be the pin afterwards.

Any nonzero RC stops the platform before a package is installed.
