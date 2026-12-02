/* osemap.h - pure mapping logic of the OSE POSIX file layer. SINGLE-USER
** LAB ONLY (ADR 0009). OSE-102.
**
** No libufs, no I/O: everything here is unit-tested on the host with the
** host compiler (tests/host/test_libose.py), against libc370's errno.h and
** UFSD's ufsdrc.h from the pinned sources. osefs.c uses it on the guest. */
#ifndef OSE_OSEMAP_H
#define OSE_OSEMAP_H
#include <ose/fsconst.h>

/* errno value for a UFSD_RC_* code (or libufs's -1, "the request did not
** reach UFSD"); 0 for UFSD_RC_OK. Unknown codes give EIO. */
int ose_map_rc(int ufs_rc);

/* Resolve path against cwd (absolute, already resolved) into out, an
** absolute path without ".", ".." or repeated slashes. ".." of "/" is "/".
** Lexical: with no symbolic links on UFSD the result names the right
** object, but "missing/.." and "file/.." are not refused here; the layer
** uses ose_resolve_chk below, which refuses them.
** *must_dir is set when the path ends in "/", "/." or "/.." (POSIX: the
** result must be a directory). Returns 0 or an errno value:
**   ENOENT        empty path
**   ENAMETOOLONG  a component longer than OSE_NAME_MAX, a result longer than
**                 OSE_PATH_MAX, or an input longer than 1023
**   EINVAL        path or cwd NULL, cwd not absolute, or out too small */
int ose_path_resolve(const char *cwd, const char *path, char *out, unsigned outsz,
                     int *must_dir);

/* The same, but before each ".." removes a name, check(prefix, ctx) is
** called with the absolute path that ends in that name; a nonzero return
** (an errno value: ENOENT, ENOTDIR ...) ends the resolution with it. POSIX
** resolves "a/.." only when a exists and is a directory (review R102-1);
** the layer's checker asks UFSD. "." needs no check: a "." before another
** name leaves its directory in the path UFSD resolves, and a final "."
** sets *must_dir. With check NULL this is ose_path_resolve. */
typedef int (*ose_dircheck)(const char *prefix, void *ctx);
int ose_resolve_chk(const char *cwd, const char *path, char *out, unsigned outsz,
                         int *must_dir, ose_dircheck check, void *ctx);

/* 1 if the last component of path (trailing slashes ignored) is "." or
** "..": rmdir() must then fail with EINVAL (POSIX), not remove the
** directory the path resolves to. */
int ose_last_is_dot(const char *path);

/* Decide what open() does, given the flags and what stat() found.
** exists, isdir: the path exists / is a directory; size: its size.
** Returns 0 and sets *write (1: libufs "w", which creates or truncates;
** 0: "r") or an errno value. It never allows a call that would truncate a
** non-empty file without O_TRUNC, so nothing is truncated silently:
**   EINVAL   access mode 3, or unknown flag bits
**   ENOSYS   O_RDWR, O_APPEND, O_TRUNC with O_RDONLY, O_CREAT with
**            O_RDONLY on a missing file, O_WRONLY without O_TRUNC on a
**            non-empty file (libufs can only open for read, or write from 0)
**   EEXIST   O_CREAT|O_EXCL and the path exists
**   ENOENT   missing and no O_CREAT
**   EISDIR   a directory (use opendir) */
int ose_open_plan(int flags, int exists, int isdir, unsigned long size, int *write);

/* st_mode from a libufs attribute string ("drwxr-xr-x" / "-rw-r--r--"). */
unsigned ose_mode_from_attr(const char *attr);

/* Seconds from a 64-bit millisecond count given as its high and low words,
** truncated to 32 bits (UFSD mtime64_t; libc370 time_t is 32-bit). */
unsigned long ose_ms_to_sec(unsigned long hi, unsigned long lo);

/* Target offset of lseek(): base is 0, the position or the size for
** SEEK_SET, SEEK_CUR, SEEK_END (0, 1, 2). Returns 0 and sets *target, or
** EINVAL for a bad whence or a result that is negative or overflows. */
int ose_seek_target(long pos, long size, long offset, int whence, long *target);

#endif
