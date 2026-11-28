# Runbook: developing an MVP package for MVS/CE

Last verified: 2026-11-27, Windows 11 + Docker Desktop + Git Bash (see the OSE-014 card for commands, RCs and evidence). Linux hosts are unverified.

This is the workflow of the reusable platform: write a C program, describe it in one `package.ini`, build an MVP package from it with the pinned toolchain, install it on a disposable MVS/CE guest through MVP's own installation path, and check what it does. Everything package-specific lives in the package directory; the scripts are shared.

## 1. One-time setup
| Step | Command | Success | Runbook |
|---|---|---|---|
| Host image | `make fetch` | `make check` inside reports `Did 293 tests.  All OK.` | build-host |
| Host check | `make doctor` | `doctor: all checks passed` | build-host |
| Guest | `make sysgen` (about 50 minutes) | `sysgen run rc=0` | sysgen-and-ipl |
| Toolchain | `sh scripts/build.sh toolchain` then `sh scripts/build.sh libc` | cc370 1.6.3 (`802dde1`), `libc.a` built | (in build.sh) |
| Baseline snapshot | `guest.py lease acquire …`, then `guest.py snapshot create --volume ose-sysgen-1 --name base …` | `snapshot base created` | guest-lease-snapshot-restore |

## 2. A package directory
```
examples/mvp-tally/
  package.ini        all package-specific settings
  src/tally.c        the C sources
```
`package.ini`:
- `[package]`:
  - `name`: the MVP name, 1-8 of A-Z 0-9, first a letter. Check it is not in MVP's `cache` already.
  - `version`, `maintainer`, `homepage`.
  - `summary`: at most 60 characters.
  - `description`.
- `[build]`: `sources`, relative paths, compiled and linked together by cc370; `module`, the load module name.
- `[install]`: `library`, the target load library the install job creates; `volume`, where it is allocated (PUB001 on MVS/CE).
- `[test]`: `batch_parm`, `batch_rc` (4 digits), `batch_output` (an exact line of the program's output); `tso_parm`, `tso_output`. A PARM may not contain a quote.

`python -I scripts/pkg/pkg.py check DIR` validates it without the toolchain.

## 3. Build
`sh scripts/build.sh package examples/mvp-tally` builds `artifacts/packages/<NAME>/`:
- the load module and its XMIT;
- `#001JCL`, the install job, from `scripts/pkg/install.jcl`. It deletes an old copy of the library, then RECV370s the nested load-library XMIT into it. MVP fails an install unless every step ends with CC 0000;
- `mvp/cache.line`, `mvp/desc/NAME`, `mvp/packages/NAME`: the MVP package. Its payload is an XMIT of FB/80 `MVP.STAGING` with `#001JCL` and `LOAD`, built by `scripts/lib/pkgxmit.py` around the pinned `xmit370`;
- `manifest.json`, with the sha256 of every file. Builds are reproducible: a rebuild gives the same bytes.

## 4. Install and test on a guest
On a disposable guest made from the baseline: `guest.py lease acquire --volume g1 …`, then `guest.py restore --volume g1 --name base --token T --create`.
```
DASD_VOLUME=g1 sh scripts/pkg-guest.sh install NAME
```
This takes the guest's lease, and before the IPL makes the guest's MVP clone ready. It must be at its pin; MVP patch P-02 is applied and `git_pull = no` set, so registration never pulls upstream. Then, on MVS:
1. `EXEC MVP,ACTION='UPDATE'` as the ADMIN user MVSCE01 must log `MVP103I - git pull skipped`.
2. `EXEC MVP,INSTALL='NAME'` as MVSCE01. Every job MVP submits (the receive job and `#001JCL`) must run in this install and end with all steps 00000. This is checked independently of MVP.
3. A listing must show the module in the library, the package in `MVP.PACKAGES`, and exactly one `MVP.MVPDB` record.
4. As the non-admin MVSCE02, the batch run must give `batch_rc` and `batch_output` exactly, and TSO `CALL` must show `tso_output`.
5. A second install is run and recorded. MVP answers `<NAME> IS ALREADY INSTALLED`, and the run checks that one record and the module remain.

Success: RC 0 and every `CHECK … ok`. Evidence: `artifacts/evidence/ose-014/guest/runs/<UTC>-<pid>/install-NAME/`, exported with a verified sha256 manifest.

## 5. Removal and rollback
MVP has no uninstall. The supported way back is the OSE-009 snapshot: `guest.py restore --volume g1 --name base --token T`. Then `DASD_VOLUME=g1 sh scripts/pkg-guest.sh check-absent NAME` must show the library not cataloged and no `MVP.MVPDB` record. A repeat install over an installed package is refused by MVP with `<NAME> IS ALREADY INSTALLED`. The step still ends CC 0000, and nothing changes: one record, the module still there (observed for both examples). To reinstall, restore the snapshot first.

## 6. Both examples, end to end
`BASE_SNAPSHOT=base sh tests/integration/mvp/mvp_e2e.sh` runs §3-§5 for both examples on one disposable guest. Result lines go to `artifacts/evidence/ose-014/e2e/<UTC>-<pid>/summary.txt`. Last run: 10/10 results and 38/38 checks.

## Known limits
- **Lab rights.** Installation runs as an ADMIN user, and MVP runs host shell commands inside the Hercules container (`SHCMDOPT ENABLE DIAG8`). The guest uses upstream's published default passwords. Keep ports on 127.0.0.1.
- **MVP defect.** MVP prints `MVP999E - ERROR - CANNOT CHECK JOB LOG` on every install, because its `GET_JOBNUM` does not retry. The harness accepts that exact message only when its own check of the MVP-submitted jobs passes; any other `MVP999E` fails the install.
- **Package shape.** Packages are XMI packages with one load module. Several modules, CLISTs, help members or dependencies (`Depends:`) are not handled by the harness yet.
