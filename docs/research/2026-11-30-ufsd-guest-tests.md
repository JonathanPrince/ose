# UFSD guest tests across address spaces (OSE-006)

- Task: OSE-006. Platform: MVS/CE from the OSE-009 baseline snapshot `h009-base-20261127t165549z-1614` (pinned Sysgen, Hercules 4.9.1), restored into the disposable volume `ose-g006-a` for every run. UFSD 1.5.2 (`1a63bf52`), libc370 2.25.1, cc370 1.6.3, all from `dependencies.lock.json`.
- Verified: 2026-11-30, by running the tests on the guest. Every row below is **observed** on the guest unless it says otherwise. Runs: `20261130T161317Z-6120` (first acceptance run) and `20261130T175717Z-15258` (after review r1, with the stricter T007/T008 criteria below); commands and RCs are in the OSE-006 card. Counts that depend on timing differ between runs (chunks written before `P`/`C`: 44/43 in the first run, 44/44 in the second). Evidence is local: `artifacts/evidence/ose-006/guest/runs/<run>/`.
- Static source findings and the gap list: [2026-11-26-ufsd-audit.md](2026-11-26-ufsd-audit.md) (OSE-005). This note confirms or refines them; it does not replace them.

## How the tests run
- **Client.** `UFSTEST` (`src/utils/ufstest/ufstest.c`) is linked with libufs from the pinned UFSD source (`client/libufs.c`, `include/`). It authorizes itself through RAKF SVC 244 with libc370 `clib_apf_setup`, as upstream's `LIBUFTST` does. It then opens one session and runs the commands in SYSIN, printing one `UFST …` line per result. Build: `sh tests/guest/ufsd/build.sh` (reproducible, byte-identical on rebuild).
- **Independent hash checks.** Every write and read prints the sha256 of the bytes it moved. The host computes the expected value from the same pattern definition (`tests/guest/ufsd/ufsdtest.py`). The C and Python pattern and sha256 code were cross-checked with host gcc before any guest run.
- **Two clients in separate address spaces.** Client A is a batch job as MVSCE01; client B is a separate batch job as IBMUSER. Each job runs in its own initiator address space. The card allows a job or a TSO session for B; TSO was not used.
- **Two IPLs.** Phase 1 runs T001, T002, T004–T007 and the T003 write, then `P UFSD` and a clean shutdown. Phase 2 IPLs again, starts UFSD, and runs the T003 read-back and the disruptive T008 last. Driver: `tests/guest/ufsd/ufsd_guest.py`; entry point `make test-guest` (`tests/guest/ufsd/run.sh`).
- **Disk.** All files are on `/tmp`, which is Sysgen's `UFSD.SCRATCH` disk (2 MB, 4K blocks, RW, no OWNER). Every test removes its own tree afterwards (`RMTREE`).
- **Writer files (T007, T008).** A `LOOP` writer writes chunk *i* as its tag byte, the counter *i* and the tag again, and reports how many bytes the server acknowledged. `CHECKLOOP` reads a file back and counts whole chunks per tag, torn chunks (`bad`) and whole chunks at the wrong offset (`misplaced`). The pass criteria compare that read-back with what the writers were told (review R06-1, R06-2):
  - T007 passes only if, for both pairs, the console shows each writer starting before the other ended, both writers acknowledged all 150 chunks, and each file holds exactly 150 whole chunks.
  - T008 passes only if the operator command reached MVS between the writer's start and end message, and the read-back (STAT and CHECKLOOP) holds every acknowledged byte in whole, correctly placed chunks, plus at most the one unacknowledged chunk in flight. The bytes the ABENDed client acknowledged must also read back unchanged.
  - Missing or unusable evidence fails the test. Lost or damaged acknowledged data also marks the run tainted, for escalation.

## Results

| ID | Test | Outcome | What was observed |
|---|---|---|---|
| T-UFSD-001 | A writes, B reads | PASS | 10 000 bytes written by A were read by B with an identical sha256. Both see the same inode and size. |
| T-UFSD-002 | All 256 byte values, NULs | PASS | Five files, each matching on both sides: 4096 bytes of every value 0–255 repeated, 1000 × X'00', 65 536 pseudo-random bytes, an empty file, and one byte. |
| T-UFSD-003 | Persistence across IPL | PASS | 150 000 + 4096 bytes written before `P UFSD` and shutdown read back unchanged after the IPL. The directory lists both files. |
| T-UFSD-004 | Names, depth, iteration | PASS | See "Limits" and "Error codes". 20 files are listed once each, sorted, plus `.` and `..`. |
| T-UFSD-005 | Boundaries, append, seek | PASS | Writes in chunks of 1, 247, 248, 249, 252, 253, 4095, 4096, 4097 and 8192 bytes, crossing the 248/252-byte inline and 4K buffer paths and 4K blocks, each read back with three read sizes: every hash matches. Append and seek: see "Behaviour". |
| T-UFSD-006 | Full file system | PASS | Out of blocks: the 32nd 64K file stops at 36 864 of 65 536 bytes. The client is told (short write, rc 44 NOSPACE), and stat size and content equal what it was told. Out of inodes: the 61st create fails with rc 48 NOINODES. After cleanup both kinds of space are reusable. Nothing is silently truncated. |
| T-UFSD-007 | Concurrent writers | PASS | For both pairs the console shows the two writers overlapping (start A, start B, end A, end B), a pass criterion since review R06-2. On different files each file holds all 150 chunks, none torn or misplaced. On the same file: see "Behaviour". |
| T-UFSD-008 | Server stop, cancel, client ABEND | PASS | See "Failure behaviour". Every byte the writers were told was written is on disk after `P` and after `C`, in whole chunks (criterion since review R06-1). No UFSD ABEND other than the S222 our own `C UFSD` causes. |

## Behaviour (observed)
- **Who can be a client.** Tested: the two ADMIN-group users (MVSCE01, IBMUSER) obtain APF authorization through SVC 244 and open sessions; MVSCE02 (group USER) gets `clib_apf_setup` rc 4, no session, and step RC 12. Configured, not tested here: Sysgen's RAKF profiles (`profiles.conf`) grant READ on FACILITY SVC244 to ADMIN, STARTED, STCGROUP and UFSROOT, with default NONE, so among the default users only ADMIN members can be batch clients, and started tasks or UFSROOT members could also be. OSE-007 owns that policy question. This supports OSE-005 U-1.4: every UFSD client is authorized. Who may obtain that authorization is OSE-007's question.
- **Ownership.** Files created through a session opened by `ufsnew()` (no `SETUSER`) have an empty owner and group. This matches U-3: identity is whatever the client sets.
- **Append.** `ufs_fopen(…, "a")` truncates: after a 1000-byte write and a 500-byte "append" the file holds only the 500 appended bytes. This matches the OSE-005 interface record ("everything else = write + truncate").
- **Seek.** `ufs_fseek` returns -1 for both `(10, SEEK_SET)` and `(0, SEEK_END)`, matching the interface record.
- **Same-file concurrent writers.** Each `fopen("w")` truncates and has its own position. Both writers report success for all 150 chunks (76 800 bytes), but the file then holds 150 whole chunks of the later writer only. The earlier writer's data is silently overwritten chunk for chunk, with no torn chunk. There is no locking and no error. This is consistent with the per-fd position in U-5.3. For OSE this means no write lock: any sharing policy must come from the layer above.

## Failure behaviour (T-UFSD-008, observed)
1. **Client ABEND while holding a handle.** The client opened a file, wrote 100 bytes, and ended with ABEND U0999 without closing.
   - The data reached the disk: another client stats and reads the 100 bytes, then rewrites the file normally.
   - **The dead client's session stays allocated with its file open:** `UFSD051I #1 … ASID=0008 … FDS=1/64`.
   - `F UFSD,SESSIONS PRUNE` releases **0** sessions.
   - This confirms U-5.5 (no automatic cleanup) on the guest.
   - It also supports U-5.6. The batch client's ASID belongs to the JES2 initiator, which stays assigned after the job, so PRUNE considers the session live. That PRUNE skips it for this reason is still an inference, not a measurement.
   - Consequence: each ABENDed batch client leaks a session slot (of 64) and its fds until UFSD restarts (G-4, G-14).
2. **`P UFSD` while a client writes.**
   - UFSD writes every superblock and shuts down cleanly (UFSD098I, UFSD131I, UFSD099I).
   - The client's next write fails: libufs returns -1 (the SSI call no longer reaches a server). The client ends after 44 of 600 chunks; it does not hang.
   - After `S UFSD` the file holds exactly the 44 whole chunks (22 528 bytes).
3. **`C UFSD` while a client writes.**
   - UFSD intercepts the S222 (UFSD098E "ABEND INTERCEPTED -- EMERGENCY SHUTDOWN") and still writes every superblock.
   - The client ends with -1 after 43 chunks.
   - The next `S UFSD` reclaims the orphaned CSA by itself (UFSD144I–148I) and reaches READY; UFSDCLNP was not needed.
   - The file holds exactly the 43 whole chunks.
   - An unrelated 150 000-byte file is unchanged. This matches U-5.9.
4. No data corruption and no unexpected server ABEND were seen in any run. The escalation trigger of the card was not met.

## Error codes (observed)
| Request | rc | Note |
|---|---|---|
| create a name of 60 or 100 characters (limit 59) | 28 NOFILE | not 64 NAMETOOLONG. The name is not shortened: nothing is created. |
| `mkdir` whose path would be 263 characters (limit 255) | 20 INVALID | not 64 NAMETOOLONG |
| write past the last free block | 44 NOSPACE | short write; `ferror` set; the partial data is kept and reported |
| create with no free inode | 48 NOINODES | |
| create in a directory that does not exist | 28 NOFILE | |
| `mkdir` with no free inode | 48 NOINODES | |

Two of these differ from what a caller would expect from the code list in the interface record (`include/ufsdrc.h`: 64 NAMETOOLONG exists but was not returned). They are not silent failures, so the card's "nothing silently truncated" holds. For OSE, errno mapping cannot rely on 64 alone.

## Limits (observed on this guest)
| Item | Value |
|---|---|
| Sessions | 64 in total: 63 more opened beside the client's own, the 64th refused (U-7.3) |
| Name | 59 characters accepted; stat reports 59 |
| Path | the deepest directory created has a 252-character path; the next level (263) is refused. Nested `mkdir` reached 21 levels of 10-character names and 3 levels of 59-character names under `/tmp/ose006/t004/…` |
| `/tmp` data | 2 068 480 bytes of file data before NOSPACE (2 MB disk, 4K blocks) |
| `/tmp` inodes | 60 one-byte files created in a fresh directory; the 61st create is refused with NOINODES (with the test's own directories present) |
| Directory size | `stat` of a directory reports 128 bytes |

## Harness lessons (for later guest tasks)
- An operator command sent while the console is busy can be lost. In the first run, `S UFSD` sent in the same second as `$S PRT1` never reached MVS. The driver now waits for MVS to echo each command and resends up to three times.
- A deck sent to the card reader while it still reads the previous one can be lost (the first full run lost `OSEU007B`). The driver now waits for `$HASP100 <job> ON READER` and resends.
- SYSPRINT's last block is lost when a program ABENDs, even after `fflush`. Report anything an ABEND test needs on the console (WTO) as well.
- The 2 MB `/tmp` disk has about 60 free inodes. A test that leaves files behind makes every later test fail with NOINODES (second full run). Each test now removes its tree.
- IBMUSER's published default password is also a common system data set qualifier. Redaction therefore also hides those qualifiers in saved logs.

## Not covered here
- Unmount with open handles (G-6, U-7.5), which OSE-005 assigned to OSE-006 to prove, is not one of this card's eight tests and was not run.
- A client cancelled while waiting in the router (U-5.7) and I/O failures during truncate or unlink (G-15) were not run either.
- Security enforcement (owner, mode bits, other users' homes) is OSE-007's.
