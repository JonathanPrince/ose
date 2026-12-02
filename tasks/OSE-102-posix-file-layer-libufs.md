# OSE-102 — POSIX file layer over libufs (single-user lab)
Status: VERIFIED (r2 independent high-tier review 2026-12-02; single-user lab only; human integration pending)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101; ADR 0010
Owner: coordinator
Risk: medium
Model tier: standard
Reviewer tier: high
Budget: local-only
Branch: task/OSE-102-posix-file-layer-libufs
Guest resources: lease required (disposable images)
Baseline commit: 8c7c459

## Goal and non-goals
Goal: an OSE C library layer that maps `open, close, read, write, lseek, stat, fstat, mkdir, rmdir, unlink, opendir, readdir, closedir, getcwd, chdir` onto libufs sessions and descriptors. Unsupported calls return ENOSYS (spec §1). Names and errno values use libc370's symbolic constants (OSE-012 L-2).

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- OSE-005 (libufs API, limits, errors); OSE-006 (observed behaviour, limits, session leak); OSE-012 and `docs/compatibility.md`; ADR 0010.

## Allowed files / interfaces
`src/libose/` (new), `tests/host/` (pure mapping logic), `tests/guest/posix/`, `docs/compatibility.md` (rows move from absent to prototype or limited only with passing test IDs), this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Host unit tests for flag, mode and errno mapping and for path normalisation pass.
2. Guest tests: each listed call works on a fresh UFS, and its errors (ENOENT, EEXIST, ENOTDIR, ENOSPC and so on) match the documented mapping. A full-disk write reports an error and truncates nothing silently (as OSE-006 T006).
3. `docs/compatibility.md` lists each function with its test ID; ENOSYS for the rest.
4. Repository checks and the host suite pass.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- libufs semantics that cannot be mapped without changing UFSD → human decision (ADR 0010).

## Handoff

### Implementation — 2026-12-02

**What was built** (all within the allowed files):
- `src/libose/`: the layer. `osefs.c` maps the 15 calls onto one libufs session; `osemap.c` holds the pure logic (UFSD rc to errno, path resolution, the open() decision table, st_mode, time, lseek targets). Headers in `src/libose/include/`: `fcntl.h`, `sys/types.h`, `sys/stat.h`, `dirent.h`, `unistd.h` and `errno.h` (both add to libc370's through `#include_next`), `ose/fsconst.h`, `ose/fs.h` (`ose_fs_term`, `ose_fs_active`, `ose_strerror`). No authorized code: the caller must be authorized (the OSE-101 shell sets JSCBAUTH around the calls).
- `tests/host/test_libose.py` with `tests/host/c-libose/test_osemap.c`: the mapping logic compiled with host gcc against the pinned libc370 `errno.h` and UFSD `ufsdrc.h`. Also checks that every external name in `src/libose` is unique in its first 8 characters and collides with nothing in libc370 or libufs.
- `tests/guest/posix/`: `posixt.c` (test client: SYSIN commands, one `PSXT` line per result, errno by name), `posixcheck.py` (test plan and oracle: expected values written from POSIX and the documented mapping; sha256 from the OSE-006 patterns), `posix_guest.py` (driver; reuses the OSE-006 `Guest` class), `build.sh`, `run.sh`, `deploy.jcl`. `tests/host/test_posix_guest.py` tests the parser and oracle, mostly with wrong results that must fail.
- `docs/compatibility.md`: the 15 functions move to `limited`, each with test IDs and its restrictions; the ENOSYS row is corrected.

**Design decisions** (what libufs cannot do and what the layer does instead; full list in the `osefs.c` header):
- libufs opens for read, or for write from offset 0 (create or truncate). So O_RDWR and O_APPEND give ENOSYS, and O_WRONLY without O_TRUNC on a non-empty file gives ENOSYS: no call truncates a file the caller did not ask to truncate (acceptance 2).
- UFSD has no seek. On read descriptors lseek is emulated by reading forward, or reopening and reading forward; on write descriptors only a seek to the current position succeeds.
- UFSD does not interpret `.` or `..`. The layer resolves every path against its own cwd and sends absolute paths. Limits: 251 characters (an FOPEN request holds 4 bytes of mode, the path and its NUL in 256) and 59 per component, both ENAMETOOLONG before UFSD is asked (UFSD itself answers NOFILE and INVALID, OSE-006).
- NOFILE is refined to ENOTDIR when the nearest existing ancestor is a file. NOINODES maps to ENOSPC.
- The layer never opens a session for an unauthorized caller: EPERM.

**Findings:**
1. **libc370 has no ENOSYS** (`include/errno.h:46-53`, inside `#if 0`, in 2.25.1 `fcde4e88` and in 2.29.2 `70e450f5`). OSE-012 L-2 ("ENOSYS = 38 exists") is wrong: the static read missed the `#if 0`. 38 is ENOTSOCK. The two "duplicate" ENAMETOOLONG/ENOTEMPTY definitions noted while reading are not duplicates either (the first of each is in the same `#if 0`). **Provisional ABI choice, escalated (ambiguous ABI):** OSE's `errno.h` defines ENOSYS as 88, in the gap 87-116 that libc370 leaves unused (no `#define`, no `strerror` text, no source stores it). Alternative for the human: return libc370's EOPNOTSUPP (45). *[Superseded 2026-12-02: the human chose ENOSYS = 134, the z/OS value; see "Human decisions" below.]* The OSE-012 research note is outside this card's files; its correction is recorded here and on the board.
2. **UFSD creates names under a regular file** (new gap, data integrity). Guest run 1: `mkdir("/tmp/ose102/f1/x")` returned 0 although `f1` is a regular file. Source (`1a63bf52`): `do_mkdir` and the create path of `do_fopen` (`ufsd#fil.c`) never check that the parent inode is a directory, and `ufsd_dir_add` (`ufsd#dir.c:80-158`) then reads the file's data blocks as directory blocks: it writes the entry into the first 64-byte slot whose first word is 0, or appends a new block and adds 4096 to the file's size. That the file is damaged and an inode leaked is read from source, not observed (run 1 did not stat `f1` afterwards; the volume was disposable). The layer now checks the parent before every create; run 2 shows ENOTDIR and `f1` unchanged (size and sha256). Full write-up, the related lookup hypothesis and a draft upstream issue: `docs/research/2026-12-02-ufsd-create-under-file.md`. The human handles the upstream report (2026-12-02).

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/posix/build.sh` | 2026-12-02 | 0 | `-Wall` on `src/libose`: no warnings. sha256 POSIXT `693bbe75…`, POSIXT.xmit `c0b78ba0…` before the parent check; the run-2 build hashes are in `artifacts/evidence/ose-102/guest/runs/20261202T131059Z-38500/summary.txt`. Load-module map: OPEN, CLOSE, READ, WRITE, LSEEK, STAT, FSTAT, MKDIR, RMDIR, UNLINK, OPENDIR, READDIR, CLOSEDIR, GETCWD, CHDIR each defined once, in the layer's CSECT |
| Host tests (new) | `python -m unittest tests.host.test_libose tests.host.test_posix_guest` | 2026-12-02 | 0 | 17 OK (C driver: over 90 checks, 0 failed) |
| Guest run 1 | `DASD_VOLUME=ose-g102-a sh tests/guest/posix/run.sh` | 2026-12-02 13:07 | 1 | 6 of 7 tests passed; T-PSX-005 failed on `MKDIR f1/x` (finding 2). `…/runs/20261202T130729Z-38360/` |
| Guest run 2 | same, fresh restore of `h009-base-20261127t165549z-1614` under the script's lease | 2026-12-02 13:10 | 0 | **All 7 tests PASS** (111 command checks and 10 job-level checks; the driver repeats each job's checks in each of its tests, so its per-test counts add up to 133), jobs RC 0000, no UFSD ABEND, clean shutdown, 109 s. `…/runs/20261202T131059Z-38500/`; hashes of `summary.txt` and `run/result.json` below the table |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 273 OK (256 before + 17 new), none skipped, 402 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files in runs 1 and 2 containing any of the three guest passwords | 2026-12-02 | — | 0, 0 and 0 (counts only) |

Full hashes: `summary.txt` `997d5d147876a52b8040277d739901ffd5de8265f0d4acb0dfdbab707ed1585f`; `run/result.json` `725fd5361610c4e11768257c5b5871be00975a65e2307066f8ecc9257c65b189`.

Run 2 observations: files are created 0644, directories 0755; directory size 128; inode numbers are reused (a removed directory's inode 62 went to `f1`). Disk full after 2,072,576 bytes: the 32nd 64 KiB file stopped at 40,960 bytes with ENOSPC, and all 32 files read back exactly what their writers were told. Inodes: 61 one-byte files, then ENOSPC. MVSCE02: `clib_apf_setup` rc 4, every call EPERM, no session, step RC 0000. After the three jobs `F UFSD,SESSIONS` showed `UFSD050I ACTIVE SESSIONS: 0`, so every session the layer opened was closed.

Tests not run: persistence across IPL and binary round trip through the shell (OSE-105); concurrent writers through the layer (UFSD behaviour is OSE-006 T007); a program that ABENDs while holding a session (OSE-006 T008 covers UFSD's side). The layer is not yet called from the shell (OSE-104).

Next action: independent high-tier review; the human decides the ENOSYS value and the upstream report of finding 2. The disposable volume `ose-g102-a` is kept for the review.
### Human decisions — 2026-12-02

- **ENOSYS = 134** (X'86', z/OS UNIX's value), replacing the provisional 88. It is equally unused in libc370 2.25.1 and 2.29.2: no `#define` between 132 and 149, `strerror` covers 0-131 and 150-154, no source stores it.
- The UFSD create-under-a-file defect: the human handles the upstream report (`docs/research/2026-12-02-ufsd-create-under-file.md`).

### Rework after review r1 — 2026-12-02

Review record `47cac22` fast-forwarded into the task branch; the rework is in the commit after it.

- **R102-1 (path errors): fixed.**
  - `ose_resolve_chk` (`osemap.c`) calls a checker before each `..` removes a name; the layer's checker (`osefs.c` `dotdot_check`) stats the prefix and requires a directory. So `missing/../x` gives ENOENT and `file/../x` ENOTDIR. `prepare()` now opens the session first, because the checker asks UFSD.
  - `open()` refuses a trailing `/` on a missing name: EISDIR with O_CREAT, else ENOENT. No file is created.
  - Found while fixing it: `rmdir("sub/..")` resolved to `sub`'s parent and would have removed it if empty. `rmdir` now gives EINVAL when the last component is `.` or `..` (POSIX); helper `ose_last_is_dot`.
  - Host tests: a fake directory tree checks the resolver, including how many checks each path needs. Guest: 11 new steps in T-PSX-005 (`missing/../f1`, `f1/../f1` for stat and open, `chdir missing/..`, `sub/../f1`, `new/` with and without O_CREAT and nothing created, `rmdir sub/..` and `sub/.`, parent still present).
  - The external-name guard caught a collision on the way: the first names for the new helpers truncated to the same `OSE_PATH` as `ose_path_resolve`; renamed `ose_resolve_chk` and `ose_last_is_dot`.
- **R102-2 (ENOSYS for unsupported calls): fixed by stubs, no wording change.**
  - `src/libose/osestub.c`: `dup`, `dup2`, `pipe`, `ftruncate`, `access`, `chown`, `link`, `symlink`, `readlink`, `chmod`, `fchmod`, `utime`, `fileno` return -1 and `fdopen` NULL, all with ENOSYS. They are declared in `unistd.h`, `sys/stat.h`, the new `utime.h`, and the new `stdio.h` wrapper (`#include_next`).
  - Implemented instead of stubbed, because the layer can honour them: `creat`, `fsync` (0; writes are synchronous), `isatty` (0 with ENOTTY on a layer descriptor, EBADF otherwise) and `umask` (keeps the mask, which changes nothing; POSIX gives it no error).
  - Guest test T-PSX-008. `docs/compatibility.md` rows updated.
- **R102-3 (old ENOSYS claim): fixed.** `docs/research/2026-11-26-libc370-inventory.md` L-2 now strikes the claim and carries a dated correction.
- **Scope exceptions, recorded:** `docs/research/2026-11-26-libc370-inventory.md` (R102-3), `docs/research/2026-12-02-ufsd-create-under-file.md` and `docs/research/README.md` (the UFSD write-up the human asked for) are outside the card's listed files. All are documentation.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/posix/build.sh` | 2026-12-02 | 0 | `-Wall` on osemap, osefs, osestub: no warnings. Every stub and new call defined once in the load module (`file370-lmod.txt`). sha256 POSIXT `00374c7c…4cf26bed`, POSIXT.xmit `f8f7dc8e…0f0cc4` (full values in run 3's `summary.txt`) |
| Host tests (new/changed) | `python -m unittest tests.host.test_libose tests.host.test_posix_guest` | 2026-12-02 | 0 | 17 OK |
| Guest run 3 | `DASD_VOLUME=ose-g102-b sh tests/guest/posix/run.sh` (fresh restore of `h009-base-20261127t165549z-1614` under the script's lease) | 2026-12-02 15:55 | 0 | **All 8 tests PASS** (126 command checks and 10 job checks), no taint, clean shutdown, 97 s. `…/runs/20261202T155530Z-326/`: `summary.txt` sha256 `7dab0e1df66dcd80f8ab10ae01fe91eb77f1ed9a71208e42f31ff6f7e41ed0ba`, `run/result.json` sha256 `168f0df220b00421c7988af97aad1cbe9c3da9fc0afa61b2f75e01776f18a46a` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 273 OK, none skipped, 324 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files of run 3 containing the IBMUSER, MVSCE01 or MVSCE02 password | 2026-12-02 | — | 0, 0, 0 |

Next action: focused independent re-review of the rework (`47cac22..` the rework commit), recorded on `review/OSE-102-r2`. The disposable volume `ose-g102-b` is kept for it.

## Independent review and gate result
### Round r2 — 2026-12-02, independent high-tier focused re-review

Reviewed `47cac22..8366fa7` on `review/OSE-102-r2`: **VERIFIED**. R102-1 is closed: checked resolution asks UFSD about each component before `..` removes it; missing and regular-file components produce ENOENT and ENOTDIR, and a trailing slash cannot create a regular file. The `rmdir` final-dot guard prevents removing the resolved parent. R102-2 is closed for the declared OSE interface: fourteen new stubs link and return ENOSYS, while `creat`, `fsync`, `isatty` and `umask` have the documented limited behavior. R102-3 is closed by the dated correction to the libc370 inventory. The human selected ENOSYS=134; the pinned libc370 versions leave that value unused. The UFSD research-note scope exception and the separate research correction are recorded in the handoff. No new authorized code or upstream patch is present.

Independent `DASD_VOLUME=ose-review-102-r2 sh tests/guest/posix/run.sh` RC 0 under its lease, fresh snapshot restore, run `20261202T164423Z-268`: T-PSX-001..008 all PASS, `tainted=False`, clean shutdown in 99 s. Rebuilt POSIXT SHA-256 `00374c7c2ec12e2cc4389fa3d5f5a16018a4dd8ee505d628ea37e3763cf26bed` and XMIT `f8f7dc8edc1b9b047acd61cf30527290cf211adf0b400fe8b7d96f6ecc0d331c` match the author. Evidence `artifacts/evidence/ose-102/guest/runs/20261202T164423Z-268/`; `summary.txt` SHA-256 `1b8245a831ef22345e3485dd737631be00e32c7b3f2fddc7ae9862e5cf85ea7b`, `run/result.json` SHA-256 `97b11a35347f963eb3ebfb34eba046b383a81add07efb3a9fb38f769d1772a95`. Full host suite RC 0, 273 tests OK in 448.378 s; output `artifacts/evidence/review-ose-102-r2-host.txt`, SHA-256 `bbbbe039e00a04472829bab9ba9536c003daab6a131036f2f5f8a66eff92764a`. `python scripts/check_repo.py` and `git diff --check 47cac22..8366fa7` RC 0. No merge or push.

The acceptance evidence covers the single-user lab and documented limited calls; it makes no multi-user or full POSIX claim. Human owns integration and the separate UFSD report.

After the review, `ose-g102-b` and `ose-review-102-r2` were removed under separate leases after checking no attached containers; both were verified absent and no leases remain.

### Round r1 — 2026-12-02, independent high-tier review

Reviewed `8c7c459..aa3f1c6` on `review/OSE-102-r1`: **changes requested**. The pinned evidence supports the corrected ENOSYS observation: libc370 2.25.1 `include/errno.h:46-53` puts ENOSYS=38 inside `#if 0`, while active line 61 gives ENOTSOCK=38 and the active definitions leave 88 unused. OSE's 88 is explicitly provisional and still needs the human ABI decision. The pinned libufs source supports its read/write/seek and authorization assumptions. The UFSD create-under-file note distinguishes the one observed MKDIR success from source-derived damage and the untested forged-entry hypothesis. The guest oracle checks output against Python pattern hashes and explicit expected errno names; the full-disk test client reads back every acknowledged file and reports a mismatch. This is adequate for the tested cases, but those cases miss the paths below.

- **R102-1/P2 — lexical `..` and trailing slash break path errors.** `src/libose/osemap.c:84-91` removes an intermediate component before UFSD checks it. Thus `stat("/tmp/missing/../ok")` can reach `/tmp/ok` instead of ENOENT, and `open("/tmp/file/../ok", O_RDONLY)` can cross a regular-file component instead of ENOTDIR. Separately, `osefs.c:210-215` checks `must_dir` only for an existing target. `open("/tmp/new/", O_WRONLY|O_CREAT)` normalizes to `/tmp/new` and can create a regular file, rather than refuse the trailing slash. The host test intentionally covers lexical `x/../y`, and the guest tests cover only an existing-directory `sub/../sub2`; neither asserts the POSIX failure cases. Fix the checks or document and obtain approval for a narrower path contract, then add negative tests.
- **R102-2/P2 — the ENOSYS promise does not cover absent calls.** The card goal and acceptance 3 (`tasks/OSE-102-posix-file-layer-libufs.md:15,28`) and `docs/compatibility.md:3` say unsupported calls return ENOSYS. `src/libose` exports only the 15 implemented functions and has no `creat`, `dup`, `pipe` or other absent-call stubs; these calls fail to compile/link, not return ENOSYS. Provide the required stubs for the named unsupported interface, or amend the card and compatibility wording to distinguish unsupported modes of implemented calls from unavailable symbols, with the appropriate owner decision.
- **R102-3/P3 — the old ENOSYS claim remains unqualified.** `docs/research/2026-11-26-libc370-inventory.md:24-25` still says ENOSYS=38 exists and needs no new value. The card and compatibility matrix correct this, but the research note has no correction/superseded marker. Update that source record. This file is outside the card's original allowed list, as was the new UFSD defect note; record the scope exception.

Independent checks: `sh tests/guest/posix/build.sh` RC 0; POSIXT SHA-256 `2fdb509c51192b8cdd74176bd0a108519bece685565a92453416f52bce17bb31` and XMIT `5afe5f3604e2be927a3dcf65d63a8f4125ee7207a8e4f683756050924030d884`, both byte-identical to the author's run 2. `DASD_VOLUME=ose-review-102-r1 sh tests/guest/posix/run.sh` RC 0 under its lease, fresh snapshot restore, run `20261202T151139Z-637`: T-PSX-001..007 all PASS, `tainted=False`, no UFSD ABEND, clean shutdown, 105 s. Evidence `artifacts/evidence/ose-102/guest/runs/20261202T151139Z-637/`; `summary.txt` SHA-256 `596c683ed359e909bfb089f2eaf5a9dd202920b2b59fc42ee1cdfcd84d01a749`, `run/result.json` SHA-256 `baf60b0db9147bcb414f9ded7d9cb9653b27aa08bf45ae017205f9c8ca4fd370`. Full host suite `python -m unittest discover -s tests/host` RC 0, 273 tests OK in 389.615 s; output `artifacts/evidence/review-ose-102-r1-host.txt`, SHA-256 `8acde074a1bcc44e9c1a03f083da4bddde3a0e91b707c60ff036028823ccc4a3`. `python scripts/check_repo.py` and `git diff --check 8c7c459..aa3f1c6` RC 0. No new authorized code, upstream patch, merge or push.
After review, `ose-g102-a` and `ose-review-102-r1` were removed under separate leases after checking no attached containers; both leases were released and verified absent.
