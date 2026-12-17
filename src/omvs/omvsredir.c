/* omvsredir.c - open the target of a built-in's output redirection.
** SINGLE-USER LAB ONLY (ADR 0009). OSE-212, design note 2026-12-15 §5, §7.
** No MVS dependency: the file calls come through RD_OPS, so the host test
** drives every failure point, and every ABEND point, with a fake layer.
**
** UFSD 1.5.2 has no append and no seek: every write open truncates (G-7).
** ">>" therefore rewrites the file (decision A1, human 2026-12-15):
**   1. copy the target to a new backup "<path>.oseN" (N 0-9, created
**      exclusively); the target is not touched yet;
**   2. truncate the target and copy the backup back into it;
**   3. remove the backup; the descriptor is left at the end of the file.
** The old content is always in the target or in the backup: a failure in
** step 1 removes the backup and leaves the target as it was (RD_EBACKUP);
** a failure in step 2 keeps the backup and names it (RD_EREWRITE).
**
** R212-1: every descriptor and the backup's progress are kept in RD_STATE
** from the moment they exist, so that rd_abort can close them after an
** ABEND inside this code (the shell's try() catches it, omvs.c
** run_builtin) and say where the old content is. Runs in the shell's SVC
** 244 window (omvscmd.c cmd_rdbegin).
*/
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "omvsredir.h"

static char g_buf[4096];

void rd_init(RD_STATE *st)
{
    st->fd = st->b = st->in = -1;
    st->active = 0;
    st->stage = RD_ST_NONE;
    st->bk[0] = '\0';
    st->nchk = 0;
    st->opening = 0;
    st->nleft = -1;
}

int rd_active(const RD_STATE *st)
{
    return st->active;
}

int rd_tty_held(int tty, int err)
{
    if (tty)
        return -1;                          /* a terminal is never a redirection target */
    if (err == EBADF)
        return 0;
    return err == ENOTTY ? 1 : -1;
}

int rd_held(const RD_STATE *st)
{
    return st->fd >= 0 || st->b >= 0 || st->in >= 0;
}

/* close a recorded descriptor; it is forgotten only after the close returned */
static int rd_close(const RD_OPS *o, int *slot)
{
    int r = o->close(*slot);

    *slot = -1;
    return r;
}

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

/* open into a recorded slot; the descriptor or a negative errno. R212-6:
** st->opening stays 1 if the open does not return (an ABEND) */
static int rd_openslot(const RD_OPS *o, RD_STATE *st, int *slot, const char *path, int mode)
{
    int fd;

    st->opening = 1;
    fd = o->open(path, mode);
    *slot = fd >= 0 ? fd : -1;
    st->opening = 0;
    return fd;
}

int rd_open(const RD_OPS *o, RD_STATE *st, const char *path, int append, int *e)
{
    long size = 0, n;
    int k, i, r, c;

    *e = 0;
    st->active = 1;                         /* before the first file call */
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
        r = rd_openslot(o, st, &st->fd, path, RD_TRUNC);
        if (r < 0) {
            *e = -r;
            return RD_EOPEN;
        }
        return RD_OK;
    }
    /* 1: the backup */
    if (strlen(path) + 6 > sizeof st->bk) {
        *e = ENAMETOOLONG;
        return RD_EBACKUP;
    }
    r = -EEXIST;
    for (i = 0; i < RD_BACKUPS && r == -EEXIST; i++) {
        sprintf(st->bk, "%s.ose%d", path, i);
        r = rd_openslot(o, st, &st->b, st->bk, RD_EXCL);
    }
    if (r < 0) {
        *e = -r;
        st->bk[0] = '\0';
        return RD_EBACKUP;
    }
    st->stage = RD_ST_BACKUP;               /* from here rd_abort removes bk */
    r = rd_openslot(o, st, &st->in, path, RD_READ);
    if (r >= 0) {
        r = copy(o, st->in, st->b, &n);
        rd_close(o, &st->in);
    }
    c = rd_close(o, &st->b);
    if (r >= 0 && c < 0)
        r = c;
    if (r >= 0 && n != size)
        r = -EIO;                           /* the file changed under us */
    if (r < 0) {
        *e = -r;
        o->unlink(st->bk);
        st->bk[0] = '\0';
        st->stage = RD_ST_NONE;
        return RD_EBACKUP;
    }
    /* 2: truncate the target and put the old content back */
    st->stage = RD_ST_REWRITE;              /* from here bk is the old content */
    r = rd_openslot(o, st, &st->fd, path, RD_TRUNC);
    if (r >= 0) {
        r = rd_openslot(o, st, &st->in, st->bk, RD_READ);
        if (r >= 0) {
            r = copy(o, st->in, st->fd, &n);
            rd_close(o, &st->in);
            if (r >= 0 && n != size)
                r = -EIO;
        }
        if (r < 0)
            rd_close(o, &st->fd);
    }
    if (r < 0) {
        *e = -r;
        return RD_EREWRITE;                 /* st->bk names the old content */
    }
    /* 3: the old content is in the target again */
    st->stage = RD_ST_UNLINK;
    r = o->unlink(st->bk);
    st->stage = RD_ST_NONE;
    if (r < 0) {
        *e = -r;
        return RD_EUNLINK;                  /* st->fd is good; st->bk is left over */
    }
    st->bk[0] = '\0';
    return RD_OK;
}

int rd_end(const RD_OPS *o, RD_STATE *st)
{
    int r = 0;

    if (st->fd >= 0)
        r = rd_close(o, &st->fd);           /* recorded until the close returned */
    st->active = 0;
    return r;
}

int rd_abort(const RD_OPS *o, RD_STATE *st, int *closed)
{
    int *slot[3], i, x, left = 0;
    long size;

    slot[0] = &st->in;
    slot[1] = &st->b;
    slot[2] = &st->fd;
    for (i = 0; i < 3; i++) {
        x = *slot[i];
        if (x < 0)
            continue;
        *slot[i] = -1;                      /* forgotten first: it is in chk from now */
        if (st->nchk < 3)
            st->chk[st->nchk++] = x;
        o->close(x);
    }
    /* a close that ABENDed (in an earlier call) left its descriptor open:
    ** close it again. The shell runs rd_abort a bounded number of times. */
    for (i = 0; i < st->nchk; i++)
        if (o->isopen(st->chk[i]) != 0)     /* held, or not known to be closed */
            o->close(st->chk[i]);
    if (st->stage == RD_ST_BACKUP) {        /* the target is untouched: the backup is not needed */
        st->stage = RD_ST_UNLINK;
        if (o->unlink(st->bk) == 0)
            st->bk[0] = '\0';
    }
    /* an ABEND in the open of a backup name (stage NONE): the name is
    ** reported only if the file exists (it may be an empty file the open
    ** created); it is not removed, as nothing shows it is ours. Stage
    ** UNLINK: the target is complete; a backup still there is reported. */
    if ((st->stage == RD_ST_NONE || st->stage == RD_ST_UNLINK) && st->bk[0]
        && o->kind(st->bk, &size) == RD_KIND_NONE)
        st->bk[0] = '\0';
    /* st->stage is left for the report: REWRITE, the old content is in
    ** st->bk; otherwise a non-empty st->bk is a backup left over */
    st->nleft = st->nchk;                   /* until each is checked */
    for (i = 0; i < st->nchk; i++)
        left += o->isopen(st->chk[i]) != 0 ? 1 : 0;
    st->nleft = left;
    *closed = st->nchk;
    if (st->opening)
        left++;                             /* R212-6: an interrupted open's descriptor is unknown */
    if (left == 0)
        st->active = 0;                     /* proven: the layer holds none of them */
    return left;
}
