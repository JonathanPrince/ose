/* omvsredir.c - open the target of a built-in's output redirection.
** SINGLE-USER LAB ONLY (ADR 0009). OSE-212, design note 2026-12-15 §5.
** No MVS dependency: the file calls come through RD_OPS, so the host test
** drives every failure point with a fake file layer.
**
** UFSD 1.5.2 has no append and no seek: every write open truncates (G-7).
** ">>" therefore rewrites the file (decision A1, human 2026-12-15):
**   1. copy the target to a new backup "<path>.oseN" (N 0-9, created
**      exclusively); the target is not touched yet;
**   2. truncate the target and copy the backup back into it;
**   3. remove the backup; the descriptor is left at the end of the file.
** The old content is always in the target or in the backup: a failure in
** step 1 removes the backup and leaves the target as it was (RD_EBACKUP);
** a failure in step 2 keeps the backup and names it (RD_EREWRITE). Runs in
** the shell's SVC 244 window (omvscmd.c cmd_redir_begin).
*/
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "omvsredir.h"

static char g_buf[4096];

/* copy everything from in to out; 0, or a negative errno. *n: bytes copied */
static int copy(const RD_OPS *o, int in, int out, long *n)
{
    int r, w;

    *n = 0;
    for (;;) {
        r = o->read(in, g_buf, sizeof g_buf);
        if (r == 0)
            return 0;
        if (r < 0)
            return r;
        w = o->write(out, g_buf, r);
        if (w < 0)
            return w;
        if (w != r)
            return -ENOSPC;
        *n += r;
    }
}

int rd_open(const RD_OPS *o, const char *path, int append, char *bk, unsigned bksz, int *fd, int *e)
{
    long size = 0, n;
    int k, i, b, in, r, c;

    *fd = -1;
    *e = 0;
    bk[0] = '\0';
    k = o->kind(path, &size);
    if (k < 0) {
        *e = -k;
        return RD_EOPEN;
    }
    if (k == RD_KIND_DIR) {
        *e = EISDIR;
        return RD_EOPEN;
    }
    if (!append || k == RD_KIND_NONE || size == 0) {
        *fd = o->open(path, RD_TRUNC);
        if (*fd < 0) {
            *e = -*fd;
            *fd = -1;
            return RD_EOPEN;
        }
        return RD_OK;
    }
    /* 1: the backup */
    if (strlen(path) + 5 >= bksz) {
        *e = ENAMETOOLONG;
        return RD_EBACKUP;
    }
    b = -EEXIST;
    for (i = 0; i < RD_BACKUPS && b == -EEXIST; i++) {
        sprintf(bk, "%s.ose%d", path, i);
        b = o->open(bk, RD_EXCL);
    }
    if (b < 0) {
        *e = -b;
        bk[0] = '\0';
        return RD_EBACKUP;
    }
    in = o->open(path, RD_READ);
    if (in < 0) {
        *e = -in;
        o->close(b);
        o->unlink(bk);
        bk[0] = '\0';
        return RD_EBACKUP;
    }
    r = copy(o, in, b, &n);
    o->close(in);
    c = o->close(b);
    if (r == 0 && c < 0)
        r = c;
    if (r == 0 && n != size)
        r = -EIO;                           /* the file changed under us */
    if (r < 0) {
        *e = -r;
        o->unlink(bk);
        bk[0] = '\0';
        return RD_EBACKUP;
    }
    /* 2: truncate the target and put the old content back */
    *fd = o->open(path, RD_TRUNC);
    if (*fd < 0) {
        *e = -*fd;
        *fd = -1;
        return RD_EREWRITE;
    }
    in = o->open(bk, RD_READ);
    if (in < 0) {
        *e = -in;
        o->close(*fd);
        *fd = -1;
        return RD_EREWRITE;
    }
    r = copy(o, in, *fd, &n);
    o->close(in);
    if (r == 0 && n != size)
        r = -EIO;
    if (r < 0) {
        *e = -r;
        o->close(*fd);
        *fd = -1;
        return RD_EREWRITE;
    }
    /* 3: the old content is in the target again */
    r = o->unlink(bk);
    if (r < 0) {
        *e = -r;
        return RD_EUNLINK;                  /* *fd is good; bk is left over */
    }
    bk[0] = '\0';
    return RD_OK;
}
