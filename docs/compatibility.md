# Compatibility matrix

Status values: `absent` | `prototype` | `supported` | `limited`. A row may claim `supported` or `limited` only if it lists a passing test ID. Unsupported calls return ENOSYS (spec §1).

## Platform

| Item | Value | Evidence |
|---|---|---|
| Guest OS | MVS 3.8j via MVS/CE Sysgen, commit TBD (OSE-002/003) | |
| Emulator | SDL Hercules >= 4.5, exact version TBD (OSE-003) | |
| Guest C toolchain | CC/370 + LIBC/370, commit TBD (OSE-004/012) | |
| Build host | see ADR-0003 | |

## POSIX functions

Seeded by OSE-012 from libc370 2.25.1 (`fcde4e88`). Per-function source locations are in `docs/research/data/libc370-functions.json`, and the analysis is in `docs/research/2026-11-26-libc370-inventory.md`. The upstream column is a static read: nothing was compiled or tested.

**OSE file layer (OSE-102, `src/libose`, single-user lab only, ADR 0009).** The rows marked `limited` below are OSE's own functions over UFSD's libufs (ADR 0010), with OSE headers `fcntl.h`, `unistd.h` (adds to libc370's), `sys/stat.h`, `sys/types.h`, `dirent.h`, `errno.h` (adds ENOSYS) and `ose/fs.h`. Limits common to every row:
- The caller must be APF-authorized while it calls in (libufs; OSE-005 U-1.4): the OSE shell sets JSCBAUTH through RAKF SVC 244 around the calls. Unauthorized, every call fails with EPERM and no session is opened (T-PSX-007).
- One UFSD session per program, opened on first use and closed by `ose_fs_term()` (also at `atexit`). A program that ABENDs leaves its session in UFSD (OSE-006 T008).
- Paths are resolved by the layer against its own cwd (UFSD does not interpret `.` or `..`): at most 251 characters resolved, 59 per component (ENAMETOOLONG). No symbolic links exist on UFSD. `a/..` is resolved only if `a` exists and is a directory (ENOENT, ENOTDIR otherwise); a trailing `/` never creates a file; `rmdir` of a path ending in `.` or `..` is EINVAL.
- Before anything that creates a name, the layer checks that the parent is a directory: UFSD itself adds a directory entry to a regular file when asked to create `file/x` (OSE-102 guest run 1).
- Errors use libc370's errno names. Not thread-safe.

Test IDs: guest tests `T-PSX-001`..`008` (`tests/guest/posix/`; first run `20261202T131059Z-38500`, r1 rework run in the OSE-102 card); host test `tests/host/test_libose.py` for the mapping logic.

| Function | Header | OSE status | Upstream libc370 status | Test IDs | Notes |
|---|---|---|---|---|---|
| rename | stdio.h | absent | implemented | — | ISO C |
| getenv, setenv, unsetenv | stdlib.h | absent | implemented | — | `getenv` is also declared in mvs/env.h:19 (corrected after review round 1) |
| time | time.h | absent | implemented | — | ISO C |
| sleep, usleep | unistd.h | absent | implemented | — | timed ECB / STIMER |
| select | sys/select.h | absent | implemented (sockets) | — | dyn75 socket layer, not general fds |
| signal | signal.h | absent | implemented (C89 table only) | — | no async delivery; no sigaction |
| open | fcntl.h | limited | absent | T-PSX-002, 004, 005, 007 | O_RDONLY; O_WRONLY with O_CREAT, O_EXCL, O_TRUNC. O_RDWR and O_APPEND give ENOSYS (libufs opens read or write-from-0; its "a" truncates). O_WRONLY without O_TRUNC on a non-empty file gives ENOSYS, so nothing is truncated silently. `mode` is not used (UFSD creates 0644). Directories: EISDIR (use opendir). At most 32 open descriptors (EMFILE); numbers from 3 |
| close | unistd.h | limited | absent | T-PSX-002, 005 | EBADF for 0-2 and unknown descriptors |
| read | unistd.h | limited | absent | T-PSX-002, 003 | read descriptors only (EBADF otherwise); 0 at end of file |
| write | unistd.h | limited | absent | T-PSX-002, 006 | write descriptors only; synchronous (libufs sends each write). On a full disk a short count, then -1/ENOSPC; data written stays readable |
| lseek | unistd.h | limited | absent | T-PSX-003 | UFSD has no seek. Read descriptors: emulated by reading forward, or reopening and reading when moving back (cost grows with the offset); past the end allowed, reads then give 0. Write descriptors: only a seek to the current position; else ENOSYS |
| stat, fstat | sys/stat.h | limited | absent | T-PSX-001, 002, 005 | S_IFDIR/S_IFREG and 9 permission bits as UFSD keeps them; st_uid/st_gid 0 (UFSD keeps 8-character names), st_dev 0, one time for atime/mtime/ctime (seconds) |
| mkdir | sys/stat.h | limited | absent | T-PSX-001, 005 | `mode` not used (UFSD creates 0755) |
| rmdir, unlink | unistd.h | limited | absent | T-PSX-001, 005 | rmdir("/") EBUSY; unlink of a directory EISDIR |
| opendir, readdir, closedir | dirent.h | limited | absent | T-PSX-001, 002 | the directory is read whole at opendir; "." and ".." first, then names sorted |
| getcwd, chdir | unistd.h | limited | absent | T-PSX-001, 005 | the cwd is the layer's own (starts at "/"); getcwd needs a buffer (no allocation), ERANGE if too small |
| creat | fcntl.h | limited | absent | T-PSX-008 | `open(path, O_WRONLY\|O_CREAT\|O_TRUNC)`, with open's limits |
| fsync | unistd.h | limited | absent | T-PSX-008 | 0 on a layer descriptor: writes are already synchronous; EBADF otherwise |
| isatty | unistd.h | limited | absent | T-PSX-008 | 0 with ENOTTY on a layer descriptor; 0 with EBADF on any other number, 0-2 included |
| umask | sys/stat.h | limited | absent | T-PSX-008 | keeps and returns the mask (initially 022); the mask changes nothing, because UFSD ignores the creation mode |
| dup, dup2, pipe, ftruncate, access, chown, link, symlink, readlink (unistd.h); chmod, fchmod (sys/stat.h); utime (utime.h); fdopen, fileno (stdio.h) | see Function | absent (declared; -1/NULL with ENOSYS) | absent | T-PSX-008 | stubs in `src/libose/osestub.c` (review R102-2): UFSD has no rename, link, chmod, chown, utime, truncate or access (OSE-005 U-8); the layer has no descriptor sharing, no pipes and no bridge to libc370 FILE streams |
| fork, vfork, exec*, posix_spawn, spawn, wait, waitpid, kill, sigaction | — | absent | absent | — | spec: spawn-first; fork deferred (§1) |
| getpid, getppid, getuid, geteuid, getgid, getegid | — | absent | absent | — | depends on the OSE-007 identity model |
| errno / ENOSYS | errno.h | limited | present without ENOSYS | T-PSX-004, 008 | non-Linux numbering; `errno` is `*(__errno())`. *Corrected 2026-12-02 (OSE-102):* libc370 2.25.1 defines ENOSYS only inside `#if 0` (`include/errno.h:46-53`; 38 is ENOTSOCK), also in 2.29.2. OSE's `errno.h` defines **ENOSYS = 134** (X'86', z/OS UNIX's value; unused in libc370): human decision 2026-12-02. `ose_strerror()` gives its text |

## Utilities

| Utility | Built-in / external | Status | Test IDs | Notes |
|---|---|---|---|---|
| pwd, cd, ls, cat, echo, mkdir, rm, cp, exit, hello | M1 scope | absent | | |
