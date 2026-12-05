# Runbook: UFSD operator rules for the single-user lab (G-6 and G-15) (OSE-021)

**Scope.** These rules apply to the single-user lab of milestone M1 only. They are the human's decision of 2026-12-04, option (a), and they work around two UFSD 1.5.2 defects that OSE-020 observed on the guest:
- **G-6:** an unmount can silently redirect open files to another file system.
- **G-15:** after an I/O error, two files can end up sharing blocks.

Both stay **open defects**. They need a real fix, upstream or through an approved local patch, before any multi-user milestone. Rules followed by a person are not a security boundary.

**Last verified.** This runbook was not run as a procedure. Each rule rests on the OSE-020 guest runs `20261204T200442Z-1612` and `20261204T201052Z-913` and on the independent review run `20261204T205718Z-1411`, all against UFSD 1.5.2 (`1a63bf52`). The evidence and the code references are in [2026-12-04-ufsd-integrity.md](../research/2026-12-04-ufsd-integrity.md); this page does not repeat them.

**Command syntax.** For every UFSD operator command, see the upstream UFSD User's Guide at the pin (`docs/books/guide/ug-ops.typ` in `mvslovers/ufsd`, `1a63bf5`): "Mounting and Unmounting", "Rebuilding the Free Lists", and `SESSIONS`. Enter the commands at the MVS console. The examples below are the forms OSE-020 used.

## Rule 1 (G-6): no unmount while any session exists; no console mounts while OSE is in use

**The rules.**
1. **No console mounts while OSE is in use.** Do not enter `F UFSD,MOUNT …` while any OSE program, shell or test is running or about to run. Use the lab's parmlib mounts.
2. **No unmount while any session exists.** Before `F UFSD,UNMOUNT PATH=…`, enter `F UFSD,SESSIONS`. Unmount only if the answer is `UFSD050I ACTIVE SESSIONS: 0`.
   - The list does not say which file system a session uses. A session's open files and its working directory can be on any disk, including one that only moves in the table.
   - So any session at all blocks the unmount, not only sessions on the disk you want to remove.
3. **Stale sessions.** A session whose program has ended can stay in the list, for example after an ABEND (OSE-006 T-UFSD-008, [2026-11-30-ufsd-guest-tests.md](../research/2026-11-30-ufsd-guest-tests.md), "Failure behaviour").
   - `F UFSD,SESSIONS PRUNE` releases the sessions of address spaces that no longer exist: `UFSD052I` for each, then `UFSD053I`. Enter `F UFSD,SESSIONS` again afterwards.
   - **PRUNE may release nothing (observed).** In T-UFSD-008 a batch client ABENDed with a file open, its job ended, and `SESSIONS PRUNE` released **0** sessions: the session and its open file stayed listed. Waiting, or ending the program, did not make that session go away.
   - **Why, inferred, not measured:** a batch client's session names the address space of the JES2 initiator, and the initiator stays after the job ends, so PRUNE takes the session for a live one. T-UFSD-008 records this explanation as an inference.
   - **While the count is above 0, do not unmount.** This holds whether the sessions are live or stale.
   - **What you can do instead:** leave the file system mounted, and stop here. Or stop and start UFSD (`P UFSD`, then `S UFSD`), but only after **every program that uses UFSD** has been stopped: OSE programs, shells and tests, and any other UFSD client such as HTTPD or FTPD if they run. The upstream guide requires this before a stop, because a request still in progress when the stop's wait of about 10 seconds runs out is not completed (`ug-ops.typ`, "Stopping"). Then:
     - A mount made from the console is not kept across a stop (upstream `ug-ops.typ`, "Mounting and Unmounting"), so the stop itself takes the file system away. No `UNMOUNT` is needed. Observed in OSE-020 run `20261204T201052Z-913`: after `P UFSD` and `S UFSD` the server answered `UFSD001I … READY -- 6 DISKS` (the six parmlib mounts only), and the console mounts had to be mounted again (`UFSD060I`).
     - Stale sessions belong to the stopped server; T-UFSD-008 reports that they last "until UFSD restarts". OSE has not listed the sessions right after a restart, so enter `F UFSD,SESSIONS` after the start and check that the count is 0 before relying on it.
     - **`UFSD130W SUPERBLOCK WRITEBACK FAILED FOR DSN=dsn`** during the stop: the stop did not write that file system back. Upstream says to treat it as damaged and check it before the next start (`ug-ops.typ`, "Stopping"; `apx-messages.typ`). Do **not** enter `S UFSD`. There is no check tool (G-9), so go to "Keep the evidence and restore" for that data set.
     - **`UFSD098W n CLIENT(S) STILL IN FLIGHT -- CSA RETAINED, RECLAIMED AT NEXT START`:** clients were still in the middle of requests when the wait ran out, so the precondition was not met, and those requests were not completed. The next `S UFSD` frees the kept storage (upstream `ug-ops.typ`, "Stopping"; `ug-recover.typ`, "How UFSD Ends"), but it does not complete the requests: treat the files those clients were writing as suspect. OSE has not observed `UFSD098W`.
     - Only when the stop shows neither message and ends with `UFSD099I`, enter `S UFSD`.

**Why.**
- UFSD keeps an open file's disk, and a session's working-directory disk, as a position in its table of mounted file systems.
- `UNMOUNT` closes the gap in that table and does not check for users. Every file system mounted after the removed one moves down one position.
- OSE-020 observed what followed, every request returning `rc=0`:
  - a held read handle read another file system's file;
  - a held write handle overwrote another file system's file;
  - a relative read and a relative create in the working directory went to the other file system.
- Upstream says the same in a sentence: "Unmount a file system only when no client has a file open on it" (`ug-ops.typ`, "Mounting and Unmounting").

**Who can trigger it.**
- UFSD uppercases console command text. The lab's six parmlib mounts (`/`, `/www`, `/tmp`, `/u/ibmuser`, `/u/mvsce01`, `/u/mvsce02`) have lowercase paths, so they cannot be unmounted from the console: `F UFSD,UNMOUNT PATH=/tmp` gives `UFSD133E UNMOUNT: NO FILESYSTEM MOUNTED ON /TMP` (observed).
- The exposure therefore starts only when someone mounts a file system from the console (an uppercase path such as `/PROJ`) and later unmounts it, or unmounts another console mount, while a session holds a file or a working directory on a later disk.
- Rule 1 removes both steps.

**If the rule was broken.** An unmount ran while sessions existed. The symptoms are:
- data written by those sessions is missing from the file it was written to;
- another file system's file with the same inode number has changed;
- a file created with a relative name appears in another file system's directory.

No message tells you. What to do:
1. Stop the OSE programs that had sessions. Do not write anything more.
2. Enter `F UFSD,MOUNT LIST` and write down the table. Every file system that was mounted after the unmounted one may have been read from or written to by the wrong session. The parmlib mounts come first in the table, so these are console mounts. If you do not know the order of the mounts, treat every console mount as affected.
3. Treat those file systems as damaged. Do the steps in "Keep the evidence and restore" below.

## Rule 2 (G-15): after `UFSD063E`, stop writing to that disk and run REBUILD before anything allocates there

**The trigger.** The console message is one of:
- `UFSD063E I/O ERROR ON DSN=dsn BLOCK=n (READ)`
- `UFSD063E I/O ERROR ON DSN=dsn BLOCK=n (WRITE)`

UFSD prints it **once for each mounted file system**, however many errors follow (UFSD message reference, `ref/apx-messages.typ`). So the first `UFSD063E` for a data set is the only warning you get for that disk. A client sees the failure as return code 52 (`UFSD_RC_IO`), or not at all: a read that hits the bad block can end early with `rc=0` and end-of-file (observed).

**The rules.**
1. **Find the disk.** Enter `F UFSD,MOUNT LIST` and find the path on which `dsn` is mounted.
2. **Stop writes to it.** Stop every OSE program and job that may write to that path: no new files, no writes, no truncates, no deletes, no `mkdir`.
3. **Run REBUILD before anything allocates on that disk.** Enter `F UFSD,REBUILD`.
   - Each read/write file system gets `UFSD073I REBUILD: SCANNING …`, then `UFSD074I REBUILD: … DONE, FREEBLK=n FREEINODE=n`.
   - A `UFSD075E REBUILD: ddname FAILED RC=n` for that disk means REBUILD did not reconcile it. Treat the disk as damaged and go to "Keep the evidence and restore". Do not write to it.
   - REBUILD scans every read/write file system at once and clients wait meanwhile, so choose a quiet moment. The single-user lab has one.
4. **Record what failed.** Note the client operations that returned 52 since the message: their paths and whether each was a truncate (`fopen` with `"w"`), a remove or a write. They are the files to check below.
5. **Decide whether the disk can be used.** The cause of the I/O error is still there; after a failed read, the block is still named by the file it belongs to. REBUILD reconciles the free lists only, and upstream says it "does not repair files that were stored wrongly before" (`ug-ops.typ`, "Rebuilding the Free Lists").
   - If the failure is a damaged block or a device fault, restore the disk ("Keep the evidence and restore").
   - Keep using it only for reads you can verify.

**Why.**
- When a truncate or a remove cannot read a file's indirect block, UFSD has already put the file's direct blocks on the free list, but the inode on disk still names them.
- The next file that allocates on that disk is then given the same blocks. Two files share them, and every write to one changes the other.
- In OSE-020 the truncated file read as `cross-linked 8/16`: 8 of its 16 blocks held the new file's data. That was still true after `P UFSD`, `S UFSD` and a remount.
- With `F UFSD,REBUILD` run after the failed truncate and **before** the next allocation, the new file did not take the damaged file's blocks. The damaged file still read as intact, also after a restart (observed).
- Only the read-error path was tested. Inode-write failures during truncate or unlink are expected to behave the same way but were not observed; Rule 2 covers any `UFSD063E`.

**If space was already reused.** If anything was written to the disk between the `UFSD063E` and the REBUILD, assume that two or more files share blocks. REBUILD after that point does not separate them (observed on `/G15A`).
- **No repair procedure exists.** UFSD has no file system check (fsck), no journal and no tool that lists shared blocks (audit G-9). OSE has none either. This runbook does not offer a repair.
- **Which files may be affected:**
  - each file whose truncate returned 52: its old blocks were handed out again;
  - each file that was created, written or extended on that disk after the error: it may have received those blocks;
  - a removed file whose remove returned 52 is already gone from its directory (observed). That its inode still names the blocks, which were then handed out again, is **inferred** from the code and from the truncate result, not observed: no path reaches that inode, so a client cannot read it.
- **Do not trust what those files contain.** Data read from any of them may be another file's data. Comparing against a copy kept elsewhere, for example by sha256, is the only check available.
- Then do the steps in "Keep the evidence and restore".

## Keep the evidence and restore

The same steps apply after either rule was broken.

1. **Stop writing.** Stop every OSE program. Do not run REBUILD again in the hope of fixing the files; it cannot.
2. **Keep the damaged state as evidence.**
   - Stop every program that uses UFSD (OSE programs, and HTTPD or FTPD if they run), as Rule 1 step 3 says. Then shut the guest down: `P UFSD`, then the normal MVS shutdown. Write down any `UFSD130W` or `UFSD098W` the stop prints: a `UFSD130W` data set was not written back and is damaged as well. Do not start UFSD again on this guest.
   - Take a snapshot of the stopped guest under a lease: [guest-lease-snapshot-restore.md](guest-lease-snapshot-restore.md), "Snapshots and restore". Give it a name that says it is damaged, for example `damaged-<date>-g15`.
   - Do not overwrite or delete the damaged volume until the files you need have been recovered from a good copy.
3. **Restore** the guest, or the affected UFSD data sets, from a backup or snapshot taken **before** the error or the unmount. The baseline snapshot of OSE-009 is one such snapshot; anything written since it was taken is lost unless you have a later good one.
4. **Recover user files** from copies kept outside the damaged file system, and check each one against a known sha256 where one exists.
5. **Record what happened** in the task card or the status log: the message and its time, the commands entered, the run directory or snapshot name. If the cause was a UFSD defect and not a device fault, it belongs in the upstream report for G-6 or G-15. The human sends upstream reports.

## Related
- Findings and options: [2026-12-04-ufsd-integrity.md](../research/2026-12-04-ufsd-integrity.md) (OSE-020).
- Code audit: [2026-11-26-ufsd-audit.md](../research/2026-11-26-ufsd-audit.md), U-7.5, U-7.6, U-7.6a and G-9 (OSE-005).
- Human decision and M1 gate: `docs/status.md`, "M1 gate".
