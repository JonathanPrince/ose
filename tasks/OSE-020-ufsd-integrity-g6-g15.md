# OSE-020 — UFSD integrity: unmount with open handles (G-6) and block double allocation after an I/O failure (G-15)
Status: MERGED (2026-12-04 to main `ebd80c5` on the human's instruction; VERIFIED r1 `3f9e006`; human M1 decision 2026-12-04: option (a), operator rules (OSE-021) and upstream reports)
Milestone: M1 (prerequisite to closing; single-user lab)
Dependencies: OSE-006 (MERGED, harness and `ufstest`), OSE-009 (snapshot and restore), OSE-105 (MERGED, `96c4ff3`)
Owner: coordinator
Risk: medium (fault injection on a disposable guest; may lead to a privileged-code decision)
Model tier: standard → high for the G-15 fault method and the mitigation proposal
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-020-ufsd-integrity
Guest resources: lease required; disposable volumes restored from the OSE-009 baseline only, never the shared baseline
Baseline commit: 4a75e65

## Goal and non-goals
Goal: turn the two M1-rated UFSD integrity gaps from code-reading hypotheses into guest evidence. Then propose how M1 handles each one. The human decides.

- **G-6 (audit U-7.5).** `F UFSD,UNMOUNT` does not check for open files, and it compacts the disk array. Open handles and session working directories store a disk *index*. So after disk *k* is unmounted, a handle on disk *k+1* may address a different file system by inode number.
  - **Test:** a client holds a file open on a later disk (`ufstest HOLD`, `SLEEP`). The operator unmounts an earlier disk; for example, `/tmp` is index 2 and `/u/ibmuser` is index 3 in the baseline mount order. The client then reads and writes through the same handle.
  - **Oracle:** sha256 patterns record which file system each byte lands on. The same check is applied to a session's working directory.
  - **Result:** the hypothesis is confirmed or refuted, with evidence either way.
- **G-15 (audit U-7.6a).** `blk_free_all` puts blocks in the in-memory free cache before the inode on disk stops referencing them. An I/O failure in any of the three paths the audit names leaves blocks that can be given to another file, cross-linking two inodes. The paths are: (a) the indirect-block read, (b) the inode write in truncate-on-open, and (c) `inode_release` in unlink.
  - **Step 1, method spike:** find a fault-injection method that fails exactly one of these I/Os on a disposable volume without changing UFSD. Candidates to verify against the pinned Hercules and UFSD are:
    - Hercules device commands on the backing DASD, such as `detach` or `devinit` to a short or read-only image, timed with `HOLD`/`SLEEP`;
    - a deliberately damaged indirect block for path (a).
    - Record what was tried, with RC and evidence, including methods that did not work.
  - **Step 2, if a method works:**
    - **Test:** run the failing truncate or unlink, then allocate a new file.
    - **Detect:** whether two files share a block, using distinct sha256 fill patterns and `CHECKLOOP`.
    - **REBUILD:** whether `F UFSD,REBUILD` repairs the disk when it runs before any reuse, and whether it still does after a reuse.
- **Mitigation proposal for each confirmed gap:** options with evidence, for the human to choose. Examples:
  - an OSE operator rule or guard (unmount only with `F UFSD,SESSIONS` at 0; after any UFSD I/O error, stop writes and run `REBUILD` before allocating again);
  - an upstream report (outreach is the human's);
  - a local UFSD patch, which would be privileged code and need an ADR and independent review.
  - State what each option leaves uncovered for the single-user lab M1.

Non-goals:
- No change to UFSD source, the UFSD pin or any authorized module. A patch is an escalation, not part of this card.
- No upstream outreach; drafts only, in the card, for the human.
- No change to the shared baseline snapshot, and no production access.
- G-9 (no fsck or journal, backups) stays later; other gaps (G-4/G-14 session leak, U-5.7) are out of scope.

## Inputs and primary references
- `docs/research/2026-11-26-ufsd-audit.md` U-7.5, U-7.6, U-7.6a, G-6, G-15 (code lines at the UFSD pin `1a63bf52`).
- `docs/research/2026-11-30-ufsd-guest-tests.md` (OSE-006 results; what was not run).
- `docs/adr/0010-ufsd-reuse-with-trusted-entry.md` (known defects and what blocks M1).
- `docs/research/2026-12-01-threat-model-draft.md` T-10.
- `tests/guest/ufsd/` (OSE-006 harness), `src/utils/ufstest/ufstest.c` (`HOLD`, `SLEEP`, `FILL`, `CHECKLOOP`, `SESSIONS`), `tests/guest/m1/m1_guest.py` (`console_cmd`, single-send `S UFSD`).
- Pinned UFSD `1a63bf52`: `src/ufsd#ini.c`, `src/ufsd#fil.c`, `src/ufsd#sbl.c`, `src/ufsd#cmd.c`.

## Allowed files / interfaces
`tests/guest/ufsd-integrity/` (new driver and `run.sh`), `src/utils/ufstest/ufstest.c` (new test ops only, if `HOLD`/`SLEEP` are not enough; this is a test client, not an authorized module), host tests for the new driver under `tests/host/`, `docs/research/2026-12-0x-ufsd-integrity.md` (new findings), `docs/research/README.md` (index row), `docs/research/2026-11-26-ufsd-audit.md` (runtime status of U-7.5/U-7.6a only), `docs/research/2026-12-01-threat-model-draft.md` (T-10 row), `docs/status.md` (this card's row, M1 gate row, risks), this card, `tasks/usage.jsonl`.

## Reuse check
Lightweight note (ADR 0012 item 1: test tooling and investigation).
- **R0:** the OSE-006 harness (`tests/guest/ufsd/`), `ufstest` with `HOLD`/`SLEEP`/`FILL`/`CHECKLOOP`, OSE-009 leases and snapshots, and OSE-105's echo-confirmed operator commands. Extend these; do not write a second harness.
- **Platform:** Hercules' own device commands are the first fault-injection candidates, so no new tool or dependency.
- **Public candidates:** no public UFSD fault-injection or fsck tool exists at the pin (fsck is planned upstream for ufsd-utils, phase 6; audit U-7.6). Any new tool or dependency needs a pin and the human (ADR 0004).

## Acceptance tests (commands and expected outcomes)
1. `sh tests/guest/ufsd-integrity/run.sh` returns 0 when every planned observation was made, whatever the verdict. Evidence is exported under `artifacts/evidence/ose-020/guest/runs/<run>/`. The run starts on a fresh leased volume restored from the baseline, and both shutdowns are clean.
2. **G-6:** the findings state "confirmed" or "refuted" for both handles and working directories. Each verdict cites console and `ufstest` output lines and the sha256 patterns.
3. **G-15:** the findings record every fault method tried, with RC and evidence. If a method worked, they give a verdict for each path, (a), (b) and (c), and the `REBUILD` before/after-reuse result. If none worked, they say so; this is an escalation, not a pass.
4. A mitigation proposal for each confirmed gap is in the findings and in the M1 gate row, and marked as the human's decision.
5. Host tests for the driver's oracles pass: `python -I -m unittest discover -s tests/host`.
6. `python scripts/check_repo.py` passes; `git diff --check` is clean.
7. Redaction: no password value in any saved file (counts only, values never printed).

## Escalation triggers
- Any fix needs UFSD source, an authorized module, an SVC or a new pin → stop and ask the human (privileged code; AGENTS.md).
- No fault-injection method works without changing UFSD → stop and ask the human how M1 treats G-15 (test differently, accept a documented risk, or patch).
- A test corrupts a volume beyond the disposable copy, or would need the shared baseline → stop.
- The confirmed behaviour also affects the OSE-105 M1 evidence (for example, a cross-link on `/tmp`) → report it before continuing.
- Two guest runs fail for the same unexplained reason → stop and report (repeated failures).

## Handoff
**Result.** G-6 is **confirmed** and G-15 path (a) is **confirmed**, both observed in two runs. The findings and the M1 options are in `docs/research/2026-12-04-ufsd-integrity.md`.

- **G-6:**
  - After `F UFSD,UNMOUNT PATH=/G6A`, a read handle, a write handle and a working directory opened on `/G6B` all addressed `/G6C` by inode number. They read `/G6C/r`, overwrote `/G6C/w`, read `/G6C/d/x` and created `/G6C/d/y`. Every request returned `rc=0`.
  - Operator text is uppercased: `UNMOUNT PATH=/tmp` gives `UFSD133E`. So the six parmlib mounts cannot be unmounted from the console, and G-6 needs a console mount first.
- **G-15 (a):**
  - A real I/O error on the indirect-block read (`UFSD063E … BLOCK=1000 (READ)`) made truncate fail with `rc=52` after 8 of 16 direct blocks were already on the free cache (the cache was full after 8). The next file took them, and `big.bin` now shares 8 blocks with `new.bin`, also after `P`/`S UFSD`.
  - Unlink returned `rc=52` with the directory entry already gone.
  - `F UFSD,REBUILD` before any reuse prevented the cross-link.
  - Paths (b) and (c) (inode-write failures) were not injected: no method without changing UFSD.

**Changed files (all allowed by this card)**
- `src/utils/ufstest/ufstest.c`: test client only. Adds kept handles `KEEP`/`KREAD`/`KWRITE`/`KCLOSE` (4 slots) and `PAUSE` (WTO `UFST904I`, then sleep). Existing commands are unchanged.
- `tests/guest/ufsd-integrity/`:
  - `images.py`: ufsd-utils asset sha256 checked against Sysgen's pin; five 512K disks; `addr[16]` patch.
  - `ufsdimg.py`: UFS370 reader and patcher.
  - `oracle.py`: verdicts.
  - `integrity_guest.py`: driver.
  - `run.sh`.
- `tests/host/test_ufsd_integrity.py`: 8 tests covering the patcher on a synthetic image (only the 4 bytes of `addr[16]` change), the G-6 classifiers and verdict, the G-15 k/16 states including run 1's observed sha, and the block-periodic filler.
- Docs:
  - `docs/research/2026-12-04-ufsd-integrity.md` (new) and its index row;
  - a runtime-status addendum in the OSE-005 audit (rows unchanged);
  - the threat-model T-10 row;
  - status (board, M1 gate row, risks);
  - this card and `usage.jsonl`.

**Reuse.** Per this card's `## Reuse check`, the driver reuses, rather than copies:
- OSE-006's `Guest`, decks and UFSTEST build;
- OSE-105's `console_cmd` and single-send `ufsd_start`;
- Sysgen's own `disk_jobs`, imported at run time from the pinned cache;
- the pinned ufsd-utils release asset, used locally only (licence `UNRESOLVED`).

No new dependency or pin.

**Commands run (RC, evidence)**

| Command | RC | Result |
|---|---:|---|
| `sh tests/guest/ufsd-integrity/run.sh` (run 1 `20261204T200442Z-1612`, on `108bf16`) | 0 | All checks true; G-6 confirmed. G-15 truncate reported `unknown`: the oracle assumed all-or-nothing reuse. The raw sha matched exactly "8 blocks of B + own blocks 8–15"; the oracle was fixed in `0732c08`. |
| same (run 2 `20261204T201052Z-913`, on `0732c08`) | 0 | All checks true. G-6 confirmed (4/4 parts redirected, both controls own). G-15 `cross-linked 8/16`, still after restart. REBUILD case `intact`, still after restart. Controls `keep.bin` intact 3/3. Clean shutdown; no UFSD ABEND; 4 × `UFSD063E` (the injected faults). |
| Run 2 hashes | | `summary.txt` `c31fb94c9d8b911a69f252a1242efdb55b933969c10e2fd12a94f0bafdd973ba`; `run/result.json` `5ec6ace53472a861635ecb6f676f122935d0113d61c525d930b8c0e1e5473889`. UFSTEST `c6d6f101…be296c3`, UFSTEST.xmit `ee34d91d…67be46`. Image hashes are in `summary.txt`; they differ per build because ufsd-utils stamps the time. |
| Redaction, both runs (6 files each), under a lease; values not printed | 0 | IBMUSER, MVSCE01, MVSCE02: 0 occurrences. The driver redacts all three, as OSE-006's does. |
| `python -I -m unittest discover -s tests/host` | 0 | 328 tests OK (320 + 8) |
| `python scripts/check_repo.py`; `git diff --check` | 0 | OK; clean |

**Tests not run**
- G-15 (b) and (c): see above.
- The unlink cross-link is inferred (orphaned inode, no path).
- G-6 for the last disk index (`RC_IO` by code).

**Decisions:** none taken. The M1 options and the coordinator's recommendation are in the findings note and the M1 gate row. **The human decides.**

**Known defects found:** G-6 and G-15 in pinned UFSD 1.5.2; also the free-cache overflow leak (`ufsd_sb_free_block`, matching audit G-9). Two upstream issue drafts follow. **Outreach is the human's; nothing has been sent.**

**Draft upstream issue 1 (G-6):** "UNMOUNT redirects open files and session working directories to another filesystem"
- **Steps:** mount three file systems from the console (`/G6A`, `/G6B`, `/G6C`) with the same objects on the last two. A client opens `/G6B/r` (read) and `/G6B/w` (write) and changes directory to `/G6B/d`. The operator then runs `F UFSD,UNMOUNT PATH=/G6A`.
- **Result:** the client's reads return `/G6C`'s data, its writes overwrite `/G6C/w`, and relative names resolve in `/G6C/d`. Every request returns RC 0.
- **Cause:** `ufsd_gfile.disk_idx` and `ufsd_ufs.disk_idx` are indices into `stc->disks[]`, which `ufsd_disk_umount` compacts (`src/ufsd#ini.c`), without checking for open files or sessions.
- **Suggested:** refuse UNMOUNT while any gfile or session refers to that disk or a later one, or stop indexing by array position.
- UFSD 1.5.2 `1a63bf5`; evidence available on request.

**Draft upstream issue 2 (G-15):** "I/O error in truncate/unlink lets two files share data blocks"
- **Steps:** use a file whose single-indirect block cannot be read (`UFSD063E`). `fopen("w")` fails with RC 52, but `blk_free_all` has already pushed the direct blocks onto the superblock free cache, while the inode on disk still lists them.
- **Result:** the next allocation hands them to a new file, and both files then share those blocks, also after a restart. Unlink fails the same way after removing the directory entry. `MODIFY REBUILD` repairs it only if it runs before the next allocation.
- **Suggested:** free blocks only after the inode change is on disk, or stop allocating on a disk after an I/O error until a REBUILD.
- **Also:** `ufsd_sb_free_block` silently drops blocks once the 51-entry cache is full, although the format has chain blocks for that.
- UFSD 1.5.2 `1a63bf5`.

**Guest state:** volume `ose-g020-a` is stopped and kept for the reviewer's comparison. It holds the damaged test disks `UFSD.OSE020.*`. No leases are held.

**Next action:** independent high-tier review (the card's tier), then the human's M1 decision on the options.

**Usage/cost:** not measured.

## Independent review and gate result

**VERIFIED (independent high-tier review, 2026-12-04).** Reviewed `4a75e65..baa728c` on `review/OSE-020-r1`.

- Independent fresh leased guest run `20261204T205718Z-1411` returned 0 with clean shutdown. G-6 was confirmed for read/write handles and working-directory read/create redirection, with controls remaining on their own file systems. G-15 was observed as `cross-linked 8/16`, still cross-linked after restart; the REBUILD-before-reuse case and all three controls remained intact.
- The first launch attempt stopped before taking a lease because the review worktree's toolchain junction was not visible inside Docker (`cc370 not found`). After copying the existing cache/toolchain into the worktree, the requested run completed; this was review-environment setup, not a guest or product failure.
- The cited pinned UFSD tree is commit `1a63bf52fe51a276757b9062aa4072cb17a62762`. Its session/handle disk-index fields, unmount compaction, dereferences, truncate/free ordering, console uppercasing and free-cache overflow agree with the findings. Untested paths and inferred conclusions remain explicitly qualified.
- Independent inspection of both damaged files in each generated G-15 image found the intended single 4-byte big-endian `addr[16]` slot. `set_indirect()` performs no other mutation, and the host regression rejects any changed byte outside that slot.
- `python -I -m unittest discover -s tests/host -p test_ufsd_integrity.py`: RC 0, 8 tests OK. Full host suite: RC 0, 328 tests OK. `python scripts/check_repo.py` and `git diff --check 4a75e65..baa728c`: RC 0.
- Redaction scan of the saved review evidence found zero occurrences for all three configured user/password values; values were not printed. The lease was released and the stopped disposable review volume was retained. No findings, merge, push or mitigation decision.
