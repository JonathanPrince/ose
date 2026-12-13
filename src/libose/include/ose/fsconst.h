/* ose/fsconst.h - OSE POSIX file layer constants. SINGLE-USER LAB ONLY
** (ADR 0009). OSE-102.
**
** Plain #defines with no includes, so the pure mapping code (osemap.c) and
** the host unit tests can use them without libc370's headers. The values
** are OSE's own: libc370 has no fcntl.h or sys/stat.h (OSE-012 L-1), and
** programs must use the names, never the numbers.
*/
#ifndef OSE_FSCONST_H
#define OSE_FSCONST_H

/* open() flags */
#define O_RDONLY    0x0000
#define O_WRONLY    0x0001
#define O_RDWR      0x0002          /* not supported: ENOSYS (libufs opens read or write) */
#define O_ACCMODE   0x0003
#define O_CREAT     0x0100
#define O_EXCL      0x0200
#define O_TRUNC     0x0400
#define O_APPEND    0x0800          /* not supported: ENOSYS (libufs "a" truncates) */

/* st_mode */
#define S_IFMT      0170000
#define S_IFDIR     0040000
#define S_IFREG     0100000
#define S_IFIFO     0010000         /* OSE-204: a pipe end (fstat) */
#define S_IFCHR     0020000         /* OSE-208: a terminal or NULL fd (fstat) */
#define S_ISDIR(m)  (((m) & S_IFMT) == S_IFDIR)
#define S_ISREG(m)  (((m) & S_IFMT) == S_IFREG)
#define S_ISFIFO(m) (((m) & S_IFMT) == S_IFIFO)
#define S_ISCHR(m)  (((m) & S_IFMT) == S_IFCHR)
#define S_IRWXU     0700
#define S_IRUSR     0400
#define S_IWUSR     0200
#define S_IXUSR     0100
#define S_IRWXG     0070
#define S_IRWXO     0007

/* Limits of the layer (UFSD 1.5.2 at 1a63bf52):
** OSE_PATH_MAX  resolved absolute path, without the NUL: an FOPEN request
**               carries 4 bytes of mode, the path and its NUL in 256 bytes
**               (UFSREQ_MAX_INLINE, libufs.c ufs_fopen), so 251; the same
**               limit is applied to every call so that they agree.
** OSE_NAME_MAX  one path component: 59 (UFSD directory entry; OSE-006
**               observed 59 accepted, 60 refused as NOFILE).
** OSE_OPEN_MAX  open descriptors of the layer (UFSD allows 64 per session).
** OSE_FD_FIRST  first descriptor number; 0-2 are not backed by UFS. */
#define OSE_PATH_MAX  251
#define OSE_NAME_MAX  59
#define OSE_OPEN_MAX  32
#define OSE_FD_FIRST  3

#endif
