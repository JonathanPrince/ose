/* osepipe.c - OSE-204 bounded pipe: the object, its protocol, the
** descriptor map and the shell's pipe table. SINGLE-USER LAB ONLY (ADR
** 0009, ADR 0013). Pure C: the machine operations come in through OSP_OPS
** (osepipw.c on MVS, a stub on the host). See osepipe.h and the design
** note docs/research/2026-12-10-bounded-pipe-design.md (§1-§5).
**
** Serialization (§1, §2): the writer alone advances wpos, the reader alone
** rpos, each with CS after its copy, so a task stopped between copy and
** publish has published nothing. flags has two writers and is set by a CS
** loop. Each side fetches its peer's counter and the flags through CS
** (osp_load), a serializing fetch on the guest's two processors.
**
** Waiting (§2): only the reader WAITs on recb and only the writer on wecb
** (ends are never duplicated), so "only one WAIT ... can refer to an ECB at
** a time" (GC28-0683-3 txt:2241-2256) holds. A side clears its own ECB,
** then checks again, then WAITs: a POST before the clear is seen by the
** check, one after it posts an ECB that is then waited on or already
** posted. Nothing here takes an ENQ or a lock.
*/
#include <errno.h>
#include <string.h>
#include "osepipe.h"

#define CAS(o, m, e, v) ((o)->cas((m), (e), (v), (o)->ctx))

void osp_init(OSE_PIPE *p)
{
    memset(p, 0, OSP_HDR_SIZE);
    memcpy(p->eye, OSE_PIPE_EYE, 8);
    p->size = OSE_PIPE_SIZE;
}

int osp_check(const OSE_PIPE *p)
{
    return p && memcmp(p->eye, OSE_PIPE_EYE, 8) == 0 && p->size == OSE_PIPE_SIZE;
}

/* CS with the same value: a serializing fetch. If *mem is 0 the swap
** stores 0 again, which no other value can be confused with. */
unsigned osp_load(unsigned *mem, const OSP_OPS *o)
{
    unsigned v = 0;

    CAS(o, mem, &v, 0);
    return v;
}

unsigned osp_avail(OSE_PIPE *p, const OSP_OPS *o)
{
    return osp_load(&p->wpos, o) - osp_load(&p->rpos, o);
}

/* Publish a counter this side alone writes: CS old -> new. It cannot fail
** (one writer); the loop only keeps the contract if a caller breaks that. */
static void publish(unsigned *ctr, unsigned old, unsigned value, const OSP_OPS *o)
{
    unsigned e = old;

    while (CAS(o, ctr, &e, value) != 0)
        e = old;
}

/* Clear this side's own ECB: CS from whatever it holds to 0. */
static void clear_ecb(unsigned *ecb, const OSP_OPS *o)
{
    unsigned e = 0;

    while (CAS(o, ecb, &e, 0) != 0)
        ;                               /* e now holds the current value */
}

static void wake(OSE_PIPE *p, unsigned *ecb, const OSP_OPS *o)
{
    unsigned e = 0;

    if (osp_load(&p->flags, o) & OSP_FORCED)
        return;                         /* never POST a DETACHed waiter (H-P1) */
    for (;;) {
        if (CAS(o, ecb, &e, OSP_ECB_POSTED) == 0)
            return;                     /* posted with no waiter: WAIT returns at once */
        if (e & OSP_ECB_WAIT) {
            o->post(ecb, o->ctx);       /* the peer is in WAIT */
            return;
        }
        if (e & OSP_ECB_POSTED)
            return;                     /* already posted */
        /* any other value: try again from it */
    }
}

int osp_setf(OSE_PIPE *p, unsigned flag, const OSP_OPS *o)
{
    unsigned e = osp_load(&p->flags, o);

    for (;;) {
        if (e & flag)
            return 0;
        if (CAS(o, &p->flags, &e, e | flag) == 0)
            return 1;
    }
}

void osp_peer(OSE_PIPE *p, int end, const OSP_OPS *o)
{
    wake(p, end == OSP_WRITE ? &p->recb : &p->wecb, o);
}

static unsigned done_bit(int end)
{
    return end == OSP_WRITE ? OSP_WDONE : OSP_RDONE;
}

int osp_close(OSE_PIPE *p, int end, const OSP_OPS *o)
{
    if (!osp_setf(p, end == OSP_WRITE ? OSP_WCLOSED : OSP_RCLOSED, o))
        return 0;
    osp_peer(p, end, o);
    osp_setf(p, done_bit(end), o);      /* R204-10: the wake is complete */
    return 1;
}

int osp_done(OSE_PIPE *p, int end, const OSP_OPS *o)
{
    return (osp_load(&p->flags, o) & done_bit(end)) != 0;
}

int osp_finish(OSE_PIPE *p, int end, const OSP_OPS *o)
{
    unsigned f = osp_load(&p->flags, o);

    if (!(f & (end == OSP_WRITE ? OSP_WCLOSED : OSP_RCLOSED)) || (f & done_bit(end)))
        return 0;
    osp_peer(p, end, o);
    osp_setf(p, done_bit(end), o);
    return 1;
}

long osp_read(OSE_PIPE *p, void *buf, unsigned long n, const OSP_OPS *o)
{
    unsigned char *out = (unsigned char *)buf;
    unsigned r, w, k, at, first;

    if (!osp_check(p))
        return -EBADF;
    if (n == 0)
        return 0;
    for (;;) {
        r = p->rpos;                    /* this side's own counter */
        w = osp_load(&p->wpos, o);
        if (w != r) {
            k = w - r;
            if (k > n)
                k = (unsigned)n;
            at = r & (OSE_PIPE_SIZE - 1);
            first = OSE_PIPE_SIZE - at;
            if (first > k)
                first = k;
            memcpy(out, p->ring + at, first);
            memcpy(out + first, p->ring, k - first);
            publish(&p->rpos, r, r + k, o);
            wake(p, &p->wecb, o);       /* room was made */
            return (long)k;
        }
        if (osp_load(&p->flags, o) & OSP_WCLOSED) {
            /* the writer publishes before it closes: look once more */
            if (osp_load(&p->wpos, o) != r)
                continue;
            return 0;                   /* EOF */
        }
        clear_ecb(&p->recb, o);
        if (osp_load(&p->wpos, o) != r || (osp_load(&p->flags, o) & OSP_WCLOSED))
            continue;                   /* a publish or close before the clear */
        p->rwaits++;
        o->wait(&p->recb, o->ctx);
    }
}

long osp_write(OSE_PIPE *p, const void *buf, unsigned long n, const OSP_OPS *o)
{
    return osp_wrabt(p, buf, n, o, 0, 0);
}

/* OSE-210: the abort test runs only where the writer would WAIT (after
** clear_ecb, with the room check) and after a wake; with abort 0 the code
** path is osp_write's of OSE-204. */
long osp_wrabt(OSE_PIPE *p, const void *buf, unsigned long n, const OSP_OPS *o,
                int (*abort)(void *actx), void *actx)
{
    const unsigned char *in = (const unsigned char *)buf;
    unsigned long done = 0;
    unsigned r, w, room, k, at, first;
    int woke = 0, e;

    if (!osp_check(p))
        return -EBADF;
    while (done < n) {
        if (osp_load(&p->flags, o) & OSP_RCLOSED)
            return done ? (long)done : -EPIPE;
        if (abort && woke) {
            woke = 0;
            if ((e = abort(actx)) != 0)
                return done ? (long)done : -e;
        }
        w = p->wpos;                    /* this side's own counter */
        r = osp_load(&p->rpos, o);
        room = OSE_PIPE_SIZE - (w - r);
        if (room > 0) {
            k = n - done > room ? room : (unsigned)(n - done);
            at = w & (OSE_PIPE_SIZE - 1);
            first = OSE_PIPE_SIZE - at;
            if (first > k)
                first = k;
            memcpy(p->ring + at, in + done, first);
            memcpy(p->ring, in + done + first, k - first);
            publish(&p->wpos, w, w + k, o);
            done += k;
            wake(p, &p->recb, o);       /* data arrived */
            continue;
        }
        clear_ecb(&p->wecb, o);
        if (osp_load(&p->rpos, o) != r || (osp_load(&p->flags, o) & OSP_RCLOSED))
            continue;                   /* room made or reader closed before the clear */
        if (abort && (e = abort(actx)) != 0)
            return done ? (long)done : -e;   /* set before the clear: no WAIT */
        p->wwaits++;
        o->wait(&p->wecb, o->ctx);
        woke = 1;
    }
    return (long)done;
}

/* ---- the descriptor map */

void osp_mapinit(OSE_FDMAP *m)
{
    memset(m, 0, sizeof *m);
    memcpy(m->eye, OSE_FDM_EYE, 8);
    m->count = OSE_FDM_COUNT;
}

void osp_mapnull(OSE_FDMAP *m)
{
    if (memcmp(m->eye, OSE_FDM_EYE3, 8) != 0)
        memcpy(m->eye, OSE_FDM_EYE2, 8);
    m->ent[0].kind = OSE_FDK_NULL;
    m->ent[0].pipe = 0;
}

void osp_maptty(OSE_FDMAP *m, int fd, void *att)
{
    memcpy(m->eye, OSE_FDM_EYE3, 8);
    m->ent[fd].kind = OSE_FDK_TTY;
    m->ent[fd].pipe = (OSE_PIPE *)att;
}

void *osp_mapatt(const void *map, int fd)
{
    if (osp_mapget(map, fd, 0) != OSE_FDK_TTY)
        return 0;
    return ((const OSE_FDMAP *)map)->ent[fd].pipe;
}

int osp_mapget(const void *map, int fd, OSE_PIPE **pipe)
{
    const OSE_FDMAP *m = (const OSE_FDMAP *)map;
    unsigned kind;
    int v2, v3 = 0;

    if (pipe)
        *pipe = 0;
    if (!m || m->count != OSE_FDM_COUNT)
        return -1;
    if (memcmp(m->eye, OSE_FDM_EYE, 8) == 0)
        v2 = 0;
    else if (memcmp(m->eye, OSE_FDM_EYE2, 8) == 0)
        v2 = 1;
    else if (memcmp(m->eye, OSE_FDM_EYE3, 8) == 0)
        v2 = v3 = 1;                    /* OSE-210: NULL and TTY */
    else
        return -1;
    if (fd < 0 || fd >= OSE_FDM_COUNT)
        return -1;
    kind = m->ent[fd].kind;
    if (kind == OSE_FDK_TERM)
        return OSE_FDK_TERM;
    if (kind == OSE_FDK_NULL)           /* OSEFDM02/03 only, never osp_check */
        return v2 && m->ent[fd].pipe == 0 ? OSE_FDK_NULL : -1;
    if (kind == OSE_FDK_TTY)            /* OSEFDM03 only, an attachment */
        return v3 && m->ent[fd].pipe
               && memcmp((const char *)m->ent[fd].pipe, OSE_TTYA_EYE, 8) == 0 ? OSE_FDK_TTY : -1;
    if (kind != OSE_FDK_PIPER && kind != OSE_FDK_PIPEW)
        return -1;
    if (!osp_check(m->ent[fd].pipe))
        return -1;
    if (pipe)
        *pipe = m->ent[fd].pipe;
    return (int)kind;
}

int osp_mapend(const OSE_FDMAP *m, int fd, OSE_PIPE **pipe, int *end)
{
    unsigned kind = m->ent[fd].kind;

    if (kind != OSE_FDK_PIPER && kind != OSE_FDK_PIPEW)
        return 0;                       /* TERM, NULL, anything else: skip */
    *pipe = m->ent[fd].pipe;
    *end = kind == OSE_FDK_PIPEW ? OSP_WRITE : OSP_READ;
    return 1;
}

/* ---- the shell's pipe table */

void spt_init(SPT_TAB *t, void *(*alloc)(unsigned long), void (*release)(void *))
{
    memset(t, 0, sizeof *t);
    t->alloc = alloc;
    t->release = release;
}

int spt_new(SPT_TAB *t, int *rd, int *wr)
{
    int i;

    for (i = 0; i < OSE_PIPES_MAX; i++)
        if (!t->e[i].p)
            break;
    if (i == OSE_PIPES_MAX)
        return EMFILE;
    t->e[i].p = (OSE_PIPE *)t->alloc(sizeof(OSE_PIPE));
    if (!t->e[i].p)
        return ENOMEM;
    osp_init(t->e[i].p);
    t->e[i].st[0] = t->e[i].st[1] = SPT_SHELL;
    t->e[i].slot[0] = t->e[i].slot[1] = -1;
    t->made++;
    *rd = OSP_HANDLE(i, OSP_READ);
    *wr = OSP_HANDLE(i, OSP_WRITE);
    return 0;
}

static SPT_ENT *by_handle(SPT_TAB *t, int h, int *end)
{
    int i = (h - OSP_HBASE) / 2;

    if (h < OSP_HBASE || i >= OSE_PIPES_MAX || !t->e[i].p)
        return 0;
    *end = ((h - OSP_HBASE) & 1) ? OSP_WRITE : OSP_READ;
    return &t->e[i];
}

int spt_held(SPT_TAB *t, int h, OSE_PIPE **p, int *end)
{
    int e;
    SPT_ENT *x = by_handle(t, h, &e);

    if (!x || x->st[e - 1] != SPT_SHELL)
        return 0;
    if (p)
        *p = x->p;
    if (end)
        *end = e;
    return 1;
}

int spt_give(SPT_TAB *t, int h, int slot)
{
    int e;
    SPT_ENT *x = by_handle(t, h, &e);

    if (!x || x->st[e - 1] != SPT_SHELL)
        return EBADF;
    x->st[e - 1] = SPT_CHILD;
    x->slot[e - 1] = slot;
    return 0;
}

static void maybe_free(SPT_TAB *t, SPT_ENT *x, const OSP_OPS *o)
{
    if (x->st[0] != SPT_DONE || x->st[1] != SPT_DONE)
        return;
    t->last_rwaits = x->p->rwaits;
    t->last_wwaits = x->p->wwaits;
    t->last_bytes = osp_avail(x->p, o);
    memset(x->p->eye, 0, 8);            /* a stale map entry fails osp_check */
    t->release(x->p);
    x->p = 0;
    x->st[0] = x->st[1] = SPT_FREE;
    t->freed++;
}

int spt_drop(SPT_TAB *t, int h, const OSP_OPS *o)
{
    int e;
    SPT_ENT *x = by_handle(t, h, &e);

    if (!x || x->st[e - 1] != SPT_SHELL)
        return EBADF;
    osp_close(x->p, e, o);
    x->st[e - 1] = SPT_DONE;
    maybe_free(t, x, o);
    return 0;
}

/* The peer end of end k+1 is held by a child that has not ended. */
static int peer_live(SPT_ENT *x, int k, int (*alive)(int))
{
    int q = 1 - k;

    return x->st[q] == SPT_CHILD && alive != 0 && alive(x->slot[q]);
}

int spt_reap(SPT_TAB *t, int slot, int pclose, int (*alive)(int slot), const OSP_OPS *o)
{
    int i, k, n = 0;
    SPT_ENT *x;

    for (i = 0; i < OSE_PIPES_MAX; i++) {
        x = &t->e[i];
        if (!x->p)
            continue;
        for (k = 0; k < 2; k++) {
            if (x->st[k] != SPT_CHILD || x->slot[k] != slot)
                continue;
            osp_close(x->p, k + 1, o);          /* a no-op when already closed */
            if ((!pclose || !osp_done(x->p, k + 1, o)) && peer_live(x, k, alive)) {
                osp_peer(x->p, k + 1, o);       /* R204-5, R204-10: wake even if it was closed */
                osp_setf(x->p, k == 1 ? OSP_WDONE : OSP_RDONE, o);
            }
            x->st[k] = SPT_DONE;
            x->slot[k] = -1;
            n++;
        }
        maybe_free(t, x, o);
    }
    return n;
}

void spt_force(SPT_TAB *t, const OSP_OPS *o)
{
    int i;

    for (i = 0; i < OSE_PIPES_MAX; i++)
        if (t->e[i].p)
            osp_setf(t->e[i].p, OSP_FORCED, o);
}

static int in_set(const int *slots, int n, int slot)
{
    int j;

    for (j = 0; j < n; j++)
        if (slots[j] == slot)
            return 1;
    return 0;
}

/* The end k of x is held by one of the listed slots. */
static int held_in(const SPT_ENT *x, int k, const int *slots, int n)
{
    return x->st[k] == SPT_CHILD && in_set(slots, n, x->slot[k]);
}

int spt_fset(SPT_TAB *t, const int *slots, int n, int *count, const OSP_OPS *o)
{
    int i, k, c = 0;
    SPT_ENT *x;

    if (count)
        *count = 0;
    for (i = 0; i < OSE_PIPES_MAX; i++) {     /* check everything first */
        x = &t->e[i];
        if (!x->p || !(held_in(x, 0, slots, n) || held_in(x, 1, slots, n)))
            continue;
        for (k = 0; k < 2; k++)
            if (!held_in(x, k, slots, n) && x->st[k] != SPT_DONE)
                return EBUSY;                 /* held outside the set: change nothing */
    }
    for (i = 0; i < OSE_PIPES_MAX; i++) {
        x = &t->e[i];
        if (x->p && (held_in(x, 0, slots, n) || held_in(x, 1, slots, n))) {
            osp_setf(x->p, OSP_FORCED, o);
            c++;
        }
    }
    if (count)
        *count = c;
    return 0;
}

void spt_detached(SPT_TAB *t, int slot, const OSP_OPS *o)
{
    int i, k;

    for (i = 0; i < OSE_PIPES_MAX; i++)
        for (k = 0; k < 2; k++)
            if (t->e[i].p && t->e[i].st[k] == SPT_CHILD && t->e[i].slot[k] == slot)
                osp_close(t->e[i].p, k + 1, o);     /* FORCED: wakes nobody */
}

int spt_live(SPT_TAB *t)
{
    int i, n = 0;

    for (i = 0; i < OSE_PIPES_MAX; i++)
        if (t->e[i].p)
            n++;
    return n;
}

unsigned spt_bytes(SPT_TAB *t, const OSP_OPS *o)
{
    int i;
    unsigned n = 0;

    for (i = 0; i < OSE_PIPES_MAX; i++)
        if (t->e[i].p)
            n += osp_avail(t->e[i].p, o);
    return n;
}
