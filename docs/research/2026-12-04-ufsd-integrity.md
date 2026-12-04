# UFSD integrity on the guest: unmount with open handles (G-6) and block double allocation after an I/O error (G-15) (OSE-020)

- **Task:** OSE-020.
- **Platform:** MVS/CE restored from the OSE-009 baseline snapshot `h009-base-20261127t165549z-1614` into the disposable volume `ose-g020-a` for every run. UFSD 1.5.2 (`1a63bf52`), libc370 2.25.1 and cc370 1.6.3, all from `dependencies.lock.json`.
- **Verified:** 2026-12-04 on the guest. Every row marked **observed** was seen in both runs:
  - `20261204T200442Z-1612` (run 1, before the G-15 oracle counted partial reuse; its raw records give the same result);
  - `20261204T201052Z-913` (run 2).

  Evidence is local, under `artifacts/evidence/ose-020/guest/runs/<run>/`. Commands and RCs are in the OSE-020 card.
- **Background:** [2026-11-26-ufsd-audit.md](2026-11-26-ufsd-audit.md) (OSE-005) U-7.5, U-7.6a, G-6 and G-15. This note turns their runtime hypotheses into observations. It does not replace the code reading.

## How the tests run

**Disks.** `tests/guest/ufsd-integrity/images.py` creates five 512 KB UFS370 images.
- **Tool:** the pinned ufsd-utils 1.0.1 release asset that Sysgen itself uses (sha256 checked against Sysgen's `mvslovers.conf`).
- **Licence:** ufsd-utils' licence is `UNRESOLVED` in the lock, so it is used locally only. Neither the tool nor its images are redistributed.
- **Upload:** Sysgen's own `disk_jobs` (pinned sysgen, imported at run time and not copied into OSE) uploads each image to a new data set `UFSD.OSE020.*` on PUB000. All five jobs end with RC 0000 in every step.

**Mounts.** The disks are mounted from the console with `F UFSD,MOUNT DSN=…,PATH=/G6A,MODE=RW` and so on.
- Each mount prints `UFSD126W MOUNT POINT … NOT FOUND ON PARENT DISK`: the root disk has no such directory.
- The path still resolves, as UFSD's own comment at `src/ufsd#ini.c:536-537` says.

**Client and commands.**
- **Client:** UFSTEST (OSE-006, `src/utils/ufstest/ufstest.c`) as IBMUSER batch jobs.
- **New commands:** `KEEP`/`KREAD`/`KWRITE`/`KCLOSE` keep a file handle open across later commands. `PAUSE` writes `UFST904I` to the console and sleeps, so that the driver can enter its operator command in the gap.
- **Hashes:** every read and write prints the sha256 of the bytes it moved, and the host computes the expected values from the same patterns.

**Operator commands.** Commands that change state (`MOUNT`, `UNMOUNT`, `REBUILD`, `P`/`S UFSD`) are sent exactly once, following OSE-105 review R105-3.

**Driver:** `tests/guest/ufsd-integrity/integrity_guest.py`; entry point `sh tests/guest/ufsd-integrity/run.sh`.

## G-6: unmount with open handles (audit U-7.5): confirmed

**Setup.** `/G6A`, `/G6B` and `/G6C` are mounted as disk indices 6, 7 and 8, after the six baseline disks.
- The same objects are created on `/G6B` and `/G6C` in the same order: files `r` and `w`, directory `d` and file `d/x`. Each holds a different pattern.
- Equal paths get equal inode numbers: 64, 63, 62 and 61 on both disks (observed by STAT). Inodes are taken from the top of the free inode cache.

**The test.** A client opens `/G6B/r` for read and `/G6B/w` for write and changes directory to `/G6B/d`. It then pauses. During the pause the operator unmounts `/G6A` (`UFSD064I UNMOUNTING UFSD.OSE020.G6A FROM /G6A`). Afterwards `MOUNT LIST` shows 8 disks, so `/G6B` and `/G6C` moved down one index.

**Controls.** Taken before the unmount, both read their own file system's data:
- a separate handle on `/G6B/r`;
- a relative read of `x`.

**Results after the unmount (observed, both runs).**

| What the client did after the unmount | Bytes went to / came from | Evidence (run 1) |
|---|---|---|
| Read 3000 bytes through the handle opened on `/G6B/r` | **`/G6C/r`**: sha `e1c00db0…` equals the `/G6C/r` read-back; `/G6B/r` is `f4707d91…` | KREAD slot 0; OSE20V1 READs |
| Wrote 3000 bytes through the handle opened on `/G6B/w` | **`/G6C/w`** was overwritten (read-back sha `3106f158…` = the bytes written); `/G6B/w` stayed empty (`e3b0c442…`) | KWRITE slot 1; OSE20V1 READs |
| Read the relative name `x` in its working directory `/G6B/d` | **`/G6C/d/x`** (`bd7766a9…`) | READ x before and after |
| Created the relative name `y` | **`/G6C/d/y`** exists; `/G6B/d/y` does not (`rc=28`) | WRITE y; STAT in OSE20V1 |

All requests returned `rc=0`. No error, no console message and no ABEND told the client or the operator that anything had gone wrong.

**Cause** (code, audit U-7.5, confirmed by the observations):
- An open file (`struct ufsd_gfile`, `include/ufsd.h:525`) and a session's working directory (`struct ufsd_ufs`, `include/ufsd.h:219`) keep an *index* into `stc->disks[]`.
- `ufsd_disk_umount` compacts that array (`src/ufsd#ini.c:821-828`) and does not check for open handles or sessions.
- After the unmount, index 7 names `/G6C`, and the inode numbers match. So reads, writes and lookups land on the other file system.
- A handle on the *last* disk would find `disks[i] == NULL` and get `UFSD_RC_IO` (`src/ufsd#fil.c:945, 1093, 1302`). This is code, not observed.

**Who can trigger it (observed).**
- UFSD uppercases operator command text before parsing it (`src/ufsd#cmd.c:40-50`, upstream comment "PATH values from the console are therefore always uppercase").
- `F UFSD,UNMOUNT PATH=/tmp` was refused with `UFSD133E UNMOUNT: NO FILESYSTEM MOUNTED ON /TMP`. The baseline's six mounts come from parmlib with lowercase paths (`/`, `/www`, `/tmp`, `/u/ibmuser`, `/u/mvsce01`, `/u/mvsce02`), so none of them can be unmounted from the console.
- G-6 is reachable only after an operator has mounted a file system from the console (uppercase path). The client must then hold a handle or a working directory on a disk mounted *after* the one being unmounted.
- The upstream guide's own example (`docs/books/ex/ug-ops/unmount.txt`) unmounts an uppercase `/TMP`.

## G-15: blocks given out twice after an I/O error (audit U-7.6a path (a)): confirmed

**Fault method (no change to UFSD).**
- `/G15A` and `/G15B` each hold:
  - `big.bin` and `big2.bin`, 100 000 bytes each: 16 direct blocks and one single-indirect block;
  - `keep.bin`, 20 000 bytes.
- `images.py` then sets `addr[16]` of `big.bin` and `big2.bin` to block 1000, outside the 128-block data set. Only those 4 bytes of each inode change (`ufsdimg.set_indirect`, host-tested).
- ufsd-utils itself then reports `read indirect block (sector 1000): EOF`.
- On the guest, UFSD's BSAM read of that block fails: `UFSD063E I/O ERROR ON DSN=UFSD.OSE020.G15A BLOCK=1000 (READ)`. This is a real I/O error from the access method, reported by `ufsd_blk_read` (`src/ufsd#blk.c:34-50`), not a simulated return code.
- **Not tested:** the inode-write failures of paths (b) (truncate, `ufsd_ino_write` after `blk_free_all`) and (c) (unlink, `inode_release`). No method was found that makes one inode write fail without changing UFSD or detaching the whole volume. They are unchanged **hypotheses** from the code. The cause is the same: `blk_free_all` frees into the cache before the inode on disk changes.

**Before** (observed). Reading `big.bin` returns its first 65 536 bytes unchanged and then stops: `rc=0`, `eof=1`, `ferr=0`. The client is not told that the rest of the file could not be read.

**Truncate on `/G15A` (observed, both runs).**
- `fopen("w")` of `big.bin` fails with `rc=52` (`UFSD_RC_IO`), and `STAT` still shows 100 000 bytes.
- Next, the client writes `new.bin`, 65 536 bytes of pattern `B`. That pattern repeats every 256 bytes, so every block of it is identical.
- `big.bin` then reads as **8 blocks of `new.bin`'s data followed by its own blocks 8–15**. The oracle checks every possible count from 0 to 16 and reports `cross-linked 8/16`. The run-1 sha `0f83482a…` matches exactly this composition.
- Two files now share 8 blocks, and every write to either one changes the other.
- **Why 8:**
  - The image's free-block cache held 43 of 51 entries.
  - `blk_free_all` pushed `addr[0..7]` until the cache was full.
  - `ufsd_sb_free_block` drops the rest ("Cache overflow: sector leaked for this session", `src/ufsd#sbl.c:234-243`) and still counts them in `total_freeblock`.
  - `new.bin` took the 8 pushed blocks back.
  - With more room in the cache, all 16 would have been reused (inferred from the code).
- **After `P UFSD`, `S UFSD` and a remount:** `big.bin` still reads `cross-linked 8/16`. The cross-link is on disk, not only in memory.
- **Controls:** `keep.bin` on the same disk is unchanged throughout.

**Unlink on `/G15A` (observed).**
- `REMOVE big2.bin` returns `rc=52`, but the directory entry is already gone: `STAT` gives `rc=28` (`src/ufsd#fil.c:714`).
- The next 16-block file is written normally.
- `big2.bin`'s inode (63) is now unreachable by path, but on disk it still points at blocks that the free cache handed out. A client cannot see that cross-link, because no path reaches the old inode. It is **inferred** from the code and the truncate result, not observed directly.

**REBUILD before reuse on `/G15B` (observed).**
- The same failed truncate of `big.bin` (`rc=52`) is followed by `F UFSD,REBUILD` before anything allocates on that disk.
- REBUILD rescanned every RW disk (`UFSD073I`/`UFSD074I`, `FREEBLK=51` on each) without an error.
- The 16-block `new.bin` that followed did **not** take `big.bin`'s blocks: `big.bin` read `intact`, also after the restart.
- This confirms the upstream comment that REBUILD reconciles the disk, provided it runs before any allocation. It also confirms the audit's caveat that REBUILD comes too late once space has been reused (the `/G15A` case).

## What this means for M1 (proposal; the human decides)

| Gap | Observed exposure in the single-user lab | Options (OSE-020 implements none of them) |
|---|---|---|
| G-6 | Only after an operator mounts a file system from the console (uppercase path) and unmounts a disk mounted before another that is in use. OSE's M1 configuration uses the six parmlib mounts, which cannot be unmounted from the console. | **(1)** Operator rule for the lab: do not use `F UFSD,UNMOUNT` while `F UFSD,SESSIONS` shows any session, and do not mount from the console while OSE is in use. **(2)** Upstream report (drafted in the card; outreach is the human's): refuse UNMOUNT while a handle or session uses that disk or a later index, or keep disk pointers with a generation instead of indices. **(3)** A local UFSD patch: privileged code, needs an ADR and independent review. |
| G-15 | Needs a real I/O error during a truncate or unlink. On emulated DASD that means a damaged block or a device fault, which is rare. The damage is silent and persistent: shared blocks, no message beyond the one `UFSD063E`. | **(1)** Operator rule: after any `UFSD063E`, stop writing to that disk and run `F UFSD,REBUILD` before anything allocates there (observed to prevent the cross-link). **(2)** Upstream report: free blocks only after the inode on disk no longer references them, or mark the disk read-only after an I/O error. **(3)** A local patch, as for G-6. |

**Coordinator's recommendation, for the human:**
- **For the single-user lab M1:** options (1) for both gaps, recorded as an operator runbook, together with the two upstream reports (2). Neither gap occurs in the M1 configuration without an operator action (G-6) or a DASD fault (G-15).
- **Before any multi-user milestone:** both remain open defects. A fix would be needed there, either upstream or by an approved local patch.

## Not done
- G-15 paths (b) and (c) (inode-write failures) were not injected. See above.
- The unlink cross-link with the orphaned inode was not made visible; it is inferred.
- G-6 on the *last* disk index (`RC_IO` expected) was not run.
- No fsck exists (G-9), so a full-disk consistency check was not possible. The checks are per file, by sha256.
