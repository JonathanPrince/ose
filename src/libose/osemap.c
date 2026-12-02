/* osemap.c - pure mapping logic of the OSE POSIX file layer. SINGLE-USER
** LAB ONLY (ADR 0009). OSE-102. See osemap.h.
**
** Sources: UFSD_RC_* from ufsd 1.5.2 include/ufsdrc.h (1a63bf52); errno
** names from libc370 2.25.1 include/errno.h (fcde4e88), used by name only
** (OSE-012 L-2), plus ENOSYS from OSE's errno.h (src/libose/include), which
** libc370 does not define (its definition there is inside "#if 0").
*/
#include <errno.h>
#include <string.h>
#include <ose/fs.h>
#include "ufsdrc.h"
#include "osemap.h"

int ose_map_rc(int rc)
{
    switch (rc) {
    case UFSD_RC_OK:          return 0;
    case UFSD_RC_NOREQ:       return EAGAIN;        /* request pool empty: transient */
    case UFSD_RC_BADFUNC:     return ENOSYS;
    case UFSD_RC_NOTIMPL:     return ENOSYS;
    case UFSD_RC_INVALID:     return EINVAL;
    case UFSD_RC_NOFILE:      return ENOENT;
    case UFSD_RC_EXIST:       return EEXIST;
    case UFSD_RC_NOTDIR:      return ENOTDIR;
    case UFSD_RC_ISDIR:       return EISDIR;
    case UFSD_RC_NOSPACE:     return ENOSPC;
    case UFSD_RC_NOINODES:    return ENOSPC;        /* POSIX has no separate inode errno */
    case UFSD_RC_BADFD:       return EBADF;
    case UFSD_RC_NOTEMPTY:    return ENOTEMPTY;
    case UFSD_RC_NAMETOOLONG: return ENAMETOOLONG;
    case UFSD_RC_ROFS:        return EROFS;
    case UFSD_RC_EACCES:      return EACCES;
    default:                  return EIO;           /* -1 (no server), CORRUPT, BADSESS, IO, unknown */
    }
}

int ose_path_resolve(const char *cwd, const char *path, char *out, unsigned outsz,
                     int *must_dir)
{
    return ose_resolve_chk(cwd, path, out, outsz, must_dir, 0, 0);
}

int ose_resolve_chk(const char *cwd, const char *path, char *out, unsigned outsz,
                         int *must_dir, ose_dircheck check, void *ctx)
{
    char work[1024 + OSE_PATH_MAX + 2];
    unsigned len = 0;               /* length of the result in out, without NUL */
    const char *p, *end;
    unsigned plen;

    if (must_dir)
        *must_dir = 0;
    if (!path || !cwd || !out || cwd[0] != '/' || outsz < 2)
        return EINVAL;
    if (path[0] == '\0')
        return ENOENT;
    plen = strlen(path);
    if (plen > 1023)
        return ENAMETOOLONG;
    if (path[0] == '/')
        strcpy(work, path);
    else {
        if (strlen(cwd) > OSE_PATH_MAX)
            return EINVAL;
        strcpy(work, cwd);
        strcat(work, "/");
        strcat(work, path);
    }
    if (must_dir) {
        unsigned n = strlen(work);
        if (work[n - 1] == '/'
            || (n >= 2 && strcmp(work + n - 2, "/.") == 0)
            || (n >= 3 && strcmp(work + n - 3, "/..") == 0))
            *must_dir = 1;
    }

    out[0] = '/';
    len = 1;
    for (p = work; *p; p = end) {
        unsigned clen;

        while (*p == '/')
            p++;
        if (!*p)
            break;
        for (end = p; *end && *end != '/'; end++)
            ;
        clen = (unsigned)(end - p);
        if (clen == 1 && p[0] == '.')
            continue;
        if (clen == 2 && p[0] == '.' && p[1] == '.') {
            /* POSIX resolves "a/.." only if a exists and is a directory
            ** (review R102-1): ask the caller before the name is dropped */
            if (check && len > 1) {
                int e;

                out[len] = '\0';
                e = check(out, ctx);
                if (e)
                    return e;
            }
            while (len > 1 && out[len - 1] != '/')
                len--;
            if (len > 1)
                len--;              /* the slash before the removed name */
            continue;
        }
        if (clen > OSE_NAME_MAX)
            return ENAMETOOLONG;
        if ((len > 1 ? len + 1 : len) + clen > OSE_PATH_MAX)
            return ENAMETOOLONG;
        if ((len > 1 ? len + 1 : len) + clen + 1 > outsz)
            return EINVAL;
        if (len > 1)
            out[len++] = '/';
        memcpy(out + len, p, clen);
        len += clen;
    }
    out[len] = '\0';
    return 0;
}

int ose_last_is_dot(const char *path)
{
    const char *end, *start;

    if (!path || !*path)
        return 0;
    end = path + strlen(path);
    while (end > path && end[-1] == '/')
        end--;
    start = end;
    while (start > path && start[-1] != '/')
        start--;
    return (end - start == 1 && start[0] == '.')
        || (end - start == 2 && start[0] == '.' && start[1] == '.');
}

int ose_open_plan(int flags, int exists, int isdir, unsigned long size, int *write)
{
    int acc = flags & O_ACCMODE;

    *write = 0;
    if (flags & ~(O_ACCMODE | O_CREAT | O_EXCL | O_TRUNC | O_APPEND))
        return EINVAL;
    if (acc == O_ACCMODE)
        return EINVAL;
    if ((flags & (O_CREAT | O_EXCL)) == (O_CREAT | O_EXCL) && exists)
        return EEXIST;
    if (acc == O_RDWR || (flags & O_APPEND))
        return ENOSYS;
    if (!exists && !(flags & O_CREAT))
        return ENOENT;
    if (exists && isdir)
        return EISDIR;
    if (acc == O_RDONLY) {
        if (flags & O_TRUNC)
            return ENOSYS;
        if (!exists)
            return ENOSYS;          /* O_CREAT on a missing file, read-only */
        return 0;
    }
    /* O_WRONLY: libufs "w" creates, or truncates an existing file */
    if (exists && !(flags & O_TRUNC) && size > 0)
        return ENOSYS;
    *write = 1;
    return 0;
}

unsigned ose_mode_from_attr(const char *attr)
{
    static const char perms[] = "rwxrwxrwx";
    unsigned m, k;

    if (!attr || strlen(attr) < 10)
        return S_IFREG;
    m = attr[0] == 'd' ? S_IFDIR : S_IFREG;
    for (k = 0; k < 9; k++)
        if (attr[1 + k] == perms[k])
            m |= 1U << (8 - k);
    return m;
}

unsigned long ose_ms_to_sec(unsigned long hi, unsigned long lo)
{
    /* (hi * 2^32 + lo) / 1000 with 32-bit arithmetic only, 16 bits at a
    ** time; the remainder stays below 1000, so (rem << 16) fits. */
    unsigned long rem = (hi & 0xFFFFFFFFUL) % 1000UL;
    unsigned long x, q1, q0;

    x = (rem << 16) | ((lo >> 16) & 0xFFFFUL);
    q1 = x / 1000UL;
    rem = x % 1000UL;
    x = (rem << 16) | (lo & 0xFFFFUL);
    q0 = x / 1000UL;
    return ((q1 << 16) | q0) & 0xFFFFFFFFUL;
}

const char *ose_strerror(int e)
{
    if (e == ENOSYS)
        return "Function not implemented";
    return strerror(e);
}

int ose_seek_target(long pos, long size, long offset, int whence, long *target)
{
    long base;

    switch (whence) {
    case 0: base = 0; break;
    case 1: base = pos; break;
    case 2: base = size; break;
    default: return EINVAL;
    }
    if (offset > 0 && base > 0x7FFFFFFFL - offset)
        return EINVAL;
    if (base + offset < 0)
        return EINVAL;
    *target = base + offset;
    return 0;
}
