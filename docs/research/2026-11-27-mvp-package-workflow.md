# MVP package format and installation path (OSE-014, M0a)

Sources: MVS-sysgen/MVP at the pin `4c004a59` (`artifacts/cache/MVP`, the same commit that is cloned into every OSE guest at `/work/sysgen/MVSCE/MVP`); sysgen `4746195d` `conf/local.cnf`. Read 2026-11-27. Each item is labelled *documented* (README/comments), *observed in source* (code read at the pin) or *open* (needs a guest run).

## What an MVP package is
| Item | Finding | Evidence | Label |
|---|---|---|---|
| Catalogue | `cache`: one line per package, `NAME TYPE VERSION`, with TYPE `JCL`, `XMI` or `ZIP` (124 lines on the guest) | `cache`; `MVP:395-512` reads `package.split()[1]` | observed in source |
| Description | `desc/NAME`: Debian-control style (`Package:`, `Version:`, `Maintainer:`, `Depends:`, `Homepage:`, `Description:`) | `desc/DUMMY`, `desc/KLINGON` | observed in source |
| Payload, JCL type | `packages/NAME` is a plain job stream. MVP rewrites `USER=`/`PASSWORD=` on the job card to the MVP account and submits it to the ASCII reader (3505) | `MVP:405-471` | observed in source |
| Payload, XMI type | `packages/NAME` is a TRANSMIT of a PDS. MVP prepends a cp500 job (IDCAMS delete `MVP.WORK`; RECV370 into `MVP.WORK` on PUB001; `XMITIN DD DATA,DLM=$$`) and submits the whole deck to the EBCDIC reader (3506) | `MVP:222-251, 473-491` | observed in source |
| Install steps of an XMI package | `MVP.rexx` then looks for members `#001JCL`..`#010JCL` / `#nnnREX` in `MVP.WORK` and runs them in order, checking each RC. With none, it fails `MISSING PREINSTALL FILE #001JCL OR #001REX` | `MVP.rexx:595-690` | observed in source |
| Load modules | a PDS received as FB/80 cannot hold a load module (RECFM U) directly; it travels as a **nested XMIT member**. REVIEW, decoded with `file370 -v` and `xmit370 extract` (toolchain 1.6.3): an XMIT of FB/80 `MVP.STAGING` with members `#001JCL`, `CLIST`, `HELP`, `LOAD`; its `#001JCL` runs RECV370 with `XMITIN DD DSN=MVP.WORK(LOAD)` into `SYSGEN.REVIEW.LOAD`, once per nested member, after an IDCAMS delete of the targets | observed (decoded payload) |
| Installed-package record | `MVP.MVPDB` (sequential): `MARK_INSTALLED` appends `NAME VERSION`; a second install of an installed package is refused unless forced | `MVP.rexx:366-396` | observed in source |
| Removal | no uninstall command (`INSTALL`, `UPDATE`, `LIST`, `SEARCH`, `SHOW`/`INFO` only) | README "Command Syntax"; `MVP.rexx` ACTION list | documented |

## The documented installation path
1. On MVS: `RX MVP INSTALL NAME` in TSO, or in batch `//S EXEC MVP,INSTALL='NAME'` (procedure `SYS2.PROCLIB(MVP)`). *documented* (README "Batch Job Usage").
2. `MVP.rexx` checks that NAME is in `MVP.PACKAGES(CACHE)` (the catalogue as loaded on MVS) and not already in `MVP.MVPDB`, resolves `Depends:` and remembers the newest job number from the master trace table. *observed in source* (`MVP.rexx:85-110, 253-300, 442-486`).
3. It runs the host side with `ADDRESS COMMAND 'CP SH MVP/MVP INSTALL NAME'`, a Hercules shell command. *observed in source* (`MVP.rexx:459-469`). The guest's Hercules allows this: `SHCMDOPT ENABLE DIAG8` (`conf/local.cnf:27`). *observed in source*.
4. The host script submits the payload as above. `MVP.rexx` waits for the job on the trace table, checks every step RC, and for XMI runs `#nnnJCL`. Then it appends to `MVP.MVPDB`. *observed in source*.

## Constraints this puts on OSE-014
- **Admin identity.** `INSTALL` refuses a user without RAKF FACILITY READ on `DIAG8CMD` and `SVC244` ("RUN AS A RAKF ADMIN USER"), i.e. group ADMIN on MVS/CE (`MVP.rexx:253-262`). On the guest the MVP account itself is `DFLTGRP(ADMIN) GROUP(RAKFADM) OPERATIONS`, and its password is generated at install into `MVP.ini` on the volume (`MVP.ini` comment). So package installation runs with lab administrator rights. *observed in source*.
- **Host commands from MVS.** Step 3 means any user with that FACILITY access can run shell commands inside the Hercules container. That is acceptable for the M0a lab platform (container, not host), but it is a documented limit, not a security boundary.
- **`UPDATE` pulls upstream.** Adding a package to the catalogue on MVS is done by `MVP UPDATE`, which first runs `git pull` in the MVP folder (`MVP:22-36, 316-343`) and then loads `cache` and `desc/*` into `MVP.PACKAGES` with PDSLOAD. On a guest that pull would move MVP off its pin, the mutable fetch OSE-013 closed. So the platform cannot use `UPDATE` as is. **Decision needed** (OSE-014 card).
- **Repeat install and removal.** Repeat installs need MVP's force option; there is no uninstall. The supported "removal/rollback" is therefore the OSE-009 snapshot/restore of the disposable guest, plus whatever the package's own `#nnnJCL` does when re-run. This must be documented as such (spec §5.1 item 2).

## Toolchain gap: building such a package
The pinned toolchain cannot build that form. `xmit370 create` makes an FB/80 PDS XMIT from **text** files only. It refuses binary content ("binary content cannot be a fixed-length text member", cc370 `docs/books/ref/xmit370.typ:198` at `802dde1`), and `xmit370 extract` of REVIEW turned the binary `LOAD` member into converted text (515,937 bytes from 510,560). A nested XMIT member is binary EBCDIC, so the platform needs a writer for an FB/80 PDS XMIT with raw 80-byte members. A test oracle is available: for text members, such a writer must produce the same bytes as `xmit370 create` (same `--stats-date`), and `file370 -v` decodes the result.

## Open items (need a guest run)
- The force/reinstall semantics on a second install.
- Whether `RX MVP` is reachable in batch for the admin user without TSO profile setup.
