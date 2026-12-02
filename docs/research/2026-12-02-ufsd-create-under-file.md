# UFSD creates names under a regular file — 2026-12-02

- Found by: OSE-102 (POSIX file layer), guest run `20261202T130729Z-38360` (run 1), on the disposable volume `ose-g102-a` restored from `h009-base-20261127t165549z-1614`.
- Component: UFSD 1.5.2, `mvslovers/ufsd@1a63bf52fe51a276757b9062aa4072cb17a62762` (the pin in `dependencies.lock.json`).
- Rating: **M1, data integrity** (new gap, next to G-6 and G-15 of the OSE-005 audit). The lookup part (finding B) becomes **M3, security** once UFSD enforces per-file permissions.
- Upstream report: the human handles it (decision 2026-12-02). OSE ships no UFSD patch (ADR 0010, decision 4).

## What was observed

The layer under test called libufs `ufs_mkdir(ufs, "/tmp/ose102/f1/x")` while `/tmp/ose102/f1` was a regular file of 10,000 bytes. **UFSD returned `UFSD_RC_OK`.** POSIX requires ENOTDIR.

That is the only observation. Run 1 did not stat or read `f1` afterwards, and the tree was removed at the end of the test, so the effect on `f1` was not seen. Run 2 used the layer's new parent check, so UFSD was not asked again.

Evidence: `artifacts/evidence/ose-102/guest/runs/20261202T130729Z-38360/run/result.json`, test T-PSX-005, check `MKDIR f1/x: MKDIR ENOTDIR`, result `{"ret": "0", "err": "0", "path": "f1/x"}`; `prt00e.txt` has the POSIXT output.

## Why (read from source at the pin; not observed)

### A. Creating a name under a file (`mkdir`, and `fopen` for write)

1. `ufsd_path_lookup` (`src/ufsd#dir.c:239-326`) walks `/tmp/ose102/f1/x`. The component `f1` exists, so it becomes the current inode. The component `x` is the last one; `ufsd_dir_lookup(f1, "x")` does not find it. Result: inode 0, with `parent_ino` = `f1`'s inode and `name` = `x`. Nothing checks that `f1` is a directory.
2. `do_mkdir` (`src/ufsd#fil.c:438-548`) sees "does not exist, parent known" and goes on. Its guard (l.479-485) only checks that the last path component was reached. It never reads the parent inode's mode. The write check (`ufsd_check_write`, l.488) is per mount, not per inode.
3. It allocates an inode and a block for the new directory, then calls `ufsd_dir_add(disk, parent_ino = f1, "x", new_ino)` (l.540).
4. `ufsd_dir_add` (`src/ufsd#dir.c:80-158`) treats `f1`'s data blocks as directory blocks. A directory entry is 64 bytes: a 4-byte inode number, then a 60-byte name (`include/ufsd.h:148-150`).
   - **Either** it finds a 64-byte slot whose first word is 0 and overwrites that slot with the new entry (l.107-121). That overwrites 64 bytes of `f1`'s data with an inode number and the name `x`.
   - **Or**, with no such slot, it allocates a new block, stores the entry in it, appends the block to `f1`'s address list and adds 4096 to `f1`'s size (l.124-151). `f1` then contains a 4 KiB block of directory data after its own bytes.
   - In both cases `f1`'s content changes, and the new directory's inode and block are reachable only through `f1`'s data.
5. When `f1` is later removed, `do_remove` frees `f1`'s blocks (the added block too), but not the inode and block of `x`. They stay allocated until `F UFSD,REBUILD` (U-7.6). Read from code, not traced in full.

`do_fopen` in write mode for a missing file (`src/ufsd#fil.c:803-835`) has the same shape: path guard only (l.809-814), then `ufsd_dir_add(disk, parent_ino, …)` (l.829) with no type check on `parent_ino`. So `ufs_fopen(ufs, "file/y", "w")` would damage `file` in the same way. Not run.

`do_rmdir` and `do_remove` read the target inode's type (l.598 and l.712), but not the parent's. They only remove entries that `ufsd_dir_lookup` found, so they would act on a forged entry (finding B).

### B. Looking up through a file (hypothesis, security-relevant later)

`ufsd_dir_lookup` (`src/ufsd#dir.c:26-67`) also never checks that `dir_ino` is a directory. It scans the inode's data blocks for any 64-byte record with a non-zero inode number and a matching name. So `ufsd_path_lookup` resolves `file/name` to whatever inode number a matching record in `file`'s **data** names.

**Hypothesis:** a client that can write a file can make `that-file/name` resolve to an arbitrary inode number on that disk, for every request that takes a path: `stat`, `fopen`, `diropen`, `chgdir`, `remove`, `rmdir`. Today UFSD enforces no per-file permissions (OSE-005 G-3), so this gives nothing that direct paths do not. Once UFSD or OSE enforces permissions or traversal checks on paths, it would bypass them. Not tested.

## Effect on OSE

- The OSE layer (`src/libose/osefs.c`, `parent_is_dir()`) checks that the parent is a directory before `mkdir` and before an `open` that creates, so OSE never asks UFSD to do this. Guest run 2 (`20261202T131059Z-38500`) shows ENOTDIR and `f1` unchanged in size and sha256.
- The layer's ENOTDIR for a lookup through a file (`nofile_errno()`) relies on `ufs_stat` of the ancestors, which rely on the same lookup, so finding B affects it in the forged-record case only.
- **Not covered:** other libufs clients (FTPD, HTTPD, mvsMF, batch programs) reach UFSD directly (A-1..A-10 of the identity audit) and are not protected.

## Reproduction (proposed; not run as written)

On a disposable volume, with a client authorized as OSE-006's `UFSTEST` is:

```
MKDIR  /tmp/r
WRITE  /tmp/r/f R 1 10000 4096      10,000 bytes, sha256 recorded
STAT   /tmp/r/f                      size 10000
MKDIR  /tmp/r/f/x                    expected NOTDIR; at the pin: rc 0 (observed with the OSE layer's call)
STAT   /tmp/r/f                      size 10000 or 14096?
READ   /tmp/r/f 4096                 sha256 unchanged?
LIST   /tmp/r/f/x                    does the new directory list?
REMOVE /tmp/r/f
```

`UFSTEST` (`src/utils/ufstest/ufstest.c`) supports every command above. OSE can run this on request to turn the source reading into an observation before the report goes out.

## Draft issue text for the UFSD maintainers

> **mkdir / fopen("w") under a regular file succeed and write a directory entry into the file's data**
>
> Version: ufsd 1.5.2 (`1a63bf52`).
>
> Observed: `ufs_mkdir(ufs, "/tmp/d/f/x")`, where `/tmp/d/f` is a regular file, returns `UFSD_RC_OK`. We expected `UFSD_RC_NOTDIR`.
>
> From the source: `do_mkdir` (and the create path of `do_fopen`) take `parent_ino` from `ufsd_path_lookup` without checking that it is a directory, and `ufsd_dir_add` then reads the file's data blocks as directory blocks. It either overwrites a 64-byte slot whose first word is zero, or appends a new block and grows the file by one block. Either way the file's content changes, and the new inode is only reachable through the file. `ufsd_dir_lookup` likewise does not check the type of the inode it scans, so a path through a regular file is resolved against the file's data.
>
> Suggested fix: in `ufsd_path_lookup`, return not-found with a NOTDIR indication when an intermediate component is not a directory. In `do_mkdir` and `do_fopen` (create), check that the parent inode is a directory before `ufsd_dir_add`. `ufsd_dir_add` and `ufsd_dir_lookup` could also refuse a non-directory inode as a last line of defence.
>
> Reproduction: see above (a regular file, then `mkdir file/x`, then compare the file's size and content).
