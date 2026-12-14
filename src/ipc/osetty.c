/* osetty.c - OSE-210 terminal channel: the session object, the slot
** protocol, attachments and the shell's drain of the output rings.
** SINGLE-USER LAB ONLY (ADR 0009, ADR 0013). See osetty.h and the design
** note docs/research/2026-12-12-omvs-full-screen-design.md §7.
**
** Words and their writers (design §7 table): gen, hangup, slotgen, len,
** sflags, bytes, rforced and an attachment's flags only by the shell;
** sstate by the shell (EMPTY -> FULL, and the discard FULL -> EMPTY after
** the generation's last reap) and by the reader (FULL -> EMPTY after its
** copy); rwait by the reader (and reset by the shell when no reader is
** alive); intr set by the shell, cleared by its child. Every shared word is
** fetched and stored through CS (osp_load), as in OSE-204.
** ECBs: iecb has one waiter, the input reader (only a foreground job's
** first stage has the TTY fd 0, design §7), and one poster, the shell. A
** ring's wecb is OSE-204's: the child waits, the shell's read posts; the
** shell never waits on recb (ott_drain reads only what osp_avail shows).
** POST only when the waiter's wait bit is set, and never to a forced
** waiter (OSE-204 H-P1). No ENQ and no lock.
*/
#include <errno.h>
#include <string.h>
#include "osetty.h"

#define CAS(o, m, e, v) ((o)->cas((m), (e), (v), (o)->ctx))

/* Store value into a word this side owns: a CS loop from its current
** value, a serializing store. */
static void store(unsigned *mem, unsigned value, const OSP_OPS *o)
{
    unsigned e = osp_load(mem, o);

    while (CAS(o, mem, &e, value) != 0)
        ;                               /* e now holds the current value */
}

void ott_sinit(OSE_TTYS *s)
{
    memset(s, 0, sizeof *s);
    memcpy(s->eye, OTTY_SEYE, 8);
}

int ott_scheck(const OSE_TTYS *s)
{
    return s && memcmp(s->eye, OTTY_SEYE, 8) == 0;
}

void ott_ainit(OSE_TTYA *a, OSE_TTYS *s, int pid, unsigned gen, OSE_PIPE *ring, int reader)
{
    memset(a, 0, sizeof *a);
    memcpy(a->eye, OSE_TTYA_EYE, 8);
    a->pid = pid;
    a->gen = gen;
    a->ring = ring;
    a->sess = s;
    a->flags = reader ? OTTY_AREADER : 0;
}

int ott_acheck(const OSE_TTYA *a)
{
    return a && memcmp(a->eye, OSE_TTYA_EYE, 8) == 0 && ott_scheck(a->sess);
}

/* Wake the input reader: as OSE-204's wake (osepipe.c), with the session's
** rforced in place of the pipe's FORCED. */
static void wake_reader(OSE_TTYS *s, const OSP_OPS *o)
{
    unsigned e = 0;

    if (osp_load(&s->rforced, o))
        return;                         /* never POST a DETACHed waiter (H-P1) */
    for (;;) {
        if (CAS(o, &s->iecb, &e, OSP_ECB_POSTED) == 0)
            return;                     /* no waiter: its WAIT returns at once */
        if (e & OSP_ECB_WAIT) {
            s->posts++;
            o->post(&s->iecb, o->ctx);
            return;
        }
        if (e & OSP_ECB_POSTED)
            return;                     /* already posted */
    }
}

int ott_newgen(OSE_TTYS *s, unsigned gen, const OSP_OPS *o)
{
    if (gen == 0)
        return EINVAL;
    if (osp_load(&s->sstate, o) != OTTY_EMPTY)
        return EBUSY;
    store(&s->iecb, 0, o);              /* no reader alive: nobody waits */
    store(&s->rwait, 0, o);
    store(&s->rforced, 0, o);
    store(&s->gen, gen, o);
    return 0;
}

int ott_publish(OSE_TTYS *s, const unsigned char *b, unsigned len, unsigned flags,
                const OSP_OPS *o)
{
    unsigned g = osp_load(&s->gen, o), e = OTTY_EMPTY;

    if (g == 0)
        return ESRCH;
    if (len > OTTY_SLOT)
        return EINVAL;
    if (osp_load(&s->sstate, o) != OTTY_EMPTY)
        return EBUSY;                   /* NOT ACCEPTED: never overwritten */
    s->slotgen = g;                     /* the payload, while EMPTY */
    s->len = len;
    s->sflags = flags & (OTTY_CTRLD | OTTY_NONL);
    if (len)
        memcpy(s->bytes, b, len);
    if (CAS(o, &s->sstate, &e, OTTY_FULL) != 0)
        return EBUSY;                   /* not reached: only the shell fills */
    wake_reader(s, o);
    return 0;
}

int ott_endgen(OSE_TTYS *s, const OSP_OPS *o)
{
    unsigned g = osp_load(&s->gen, o), e = OTTY_FULL;

    store(&s->gen, 0, o);
    if (g == 0 || osp_load(&s->slotgen, o) != g)
        return 0;
    return CAS(o, &s->sstate, &e, OTTY_EMPTY) == 0;
}

int ott_intr(OSE_TTYA *a, const OSP_OPS *o)
{
    unsigned e = 0;
    int set = CAS(o, &a->intr, &e, 1) == 0;

    if (a->ring)
        osp_peer(a->ring, OSP_READ, o); /* its writer; never a FORCED ring */
    if ((a->flags & OTTY_AREADER) && !(osp_load(&a->flags, o) & OTTY_AFORCED))
        wake_reader(a->sess, o);
    return set;
}

int ott_hangup(OSE_TTYS *s, const OSP_OPS *o)
{
    unsigned e = 0;
    int set = CAS(o, &s->hangup, &e, 1) == 0;

    wake_reader(s, o);                  /* after the flag: a re-check sees it */
    return set;
}

void ott_hupw(OSE_TTYA *a, const OSP_OPS *o)
{
    if (a->ring)
        osp_peer(a->ring, OSP_READ, o);
}

void ott_force(OSE_TTYA *a, const OSP_OPS *o)
{
    if (a->ring)
        osp_setf(a->ring, OSP_FORCED, o);
    store(&a->flags, osp_load(&a->flags, o) | OTTY_AFORCED, o);
    if (a->flags & OTTY_AREADER)
        store(&a->sess->rforced, 1, o);
}

unsigned ott_drain(OSE_PIPE *ring, unsigned char *buf, unsigned max, const OSP_OPS *o)
{
    unsigned k = osp_avail(ring, o);
    long r;

    if (k == 0 || max == 0)
        return 0;
    if (k > max)
        k = max;
    r = osp_read(ring, buf, k, o);      /* bytes present: returns without WAIT */
    return r > 0 ? (unsigned)r : 0;
}

int ott_rwaiting(OSE_TTYS *s, const OSP_OPS *o)
{
    return osp_load(&s->rwait, o) != 0;
}

/* ---- the child */

int ott_check(OSE_TTYA *a, int forread, const OSP_OPS *o)
{
    unsigned e = 1;

    if (osp_load(&a->intr, o) && CAS(o, &a->intr, &e, 0) == 0)
        return EINTR;                   /* one EINTR per interrupt */
    if (osp_load(&a->sess->hangup, o))
        return EIO;                     /* never cleared */
    if (forread && osp_load(&a->sess->gen, o) != a->gen)
        return EIO;                     /* the job's generation ended */
    return 0;
}

typedef struct {
    OSE_TTYA      *a;
    const OSP_OPS *o;
} PEEK;

/* osp_wrabt's abort test: the flag is left for ott_write to clear. */
static int peek(void *ctx)
{
    PEEK *p = (PEEK *)ctx;

    if (osp_load(&p->a->intr, p->o))
        return EINTR;
    if (osp_load(&p->a->sess->hangup, p->o))
        return EIO;
    return 0;
}

int ott_read(OSE_TTYA *a, unsigned char *b, unsigned *len, unsigned *flags,
             const OSP_OPS *o)
{
    OSE_TTYS *s = a->sess;
    unsigned e;
    int err;

    for (;;) {
        err = ott_check(a, 1, o);
        if (err) {
            store(&s->rwait, 0, o);
            return err;
        }
        if (osp_load(&s->sstate, o) == OTTY_FULL && osp_load(&s->slotgen, o) == a->gen) {
            *len = s->len > OTTY_SLOT ? OTTY_SLOT : s->len;
            *flags = s->sflags;
            if (*len)
                memcpy(b, s->bytes, *len);
            e = OTTY_FULL;              /* copied: now release the slot */
            (void)CAS(o, &s->sstate, &e, OTTY_EMPTY);
            store(&s->rwait, 0, o);
            return 0;
        }
        store(&s->rwait, 1, o);         /* the shell goes to INPUT (§3) */
        e = 0;
        while (CAS(o, &s->iecb, &e, 0) != 0)
            ;                           /* clear iecb */
        if (osp_load(&s->sstate, o) == OTTY_FULL && osp_load(&s->slotgen, o) == a->gen)
            continue;                   /* published before the clear */
        if (osp_load(&a->intr, o) || osp_load(&s->hangup, o)
            || osp_load(&s->gen, o) != a->gen)
            continue;                   /* an abort before the clear */
        o->wait(&s->iecb, o->ctx);
    }
}

long ott_write(OSE_TTYA *a, const void *buf, unsigned long n, const OSP_OPS *o)
{
    PEEK ctx;
    unsigned e = 1;
    int err;
    long r;

    if (!a->ring)
        return -EBADF;
    err = ott_check(a, 0, o);           /* before copying any byte */
    if (err)
        return -err;
    ctx.a = a;
    ctx.o = o;
    r = osp_wrabt(a->ring, buf, n, o, peek, &ctx);
    /* reported now: cleared. Also a partial count with the flag set: POSIX
    ** write() interrupted after some bytes returns that count and the
    ** interrupt is delivered; left set, the next write took a second EINTR
    ** (OSE-210 run 20261214T133100Z-7747, ttyt flood ERR=2). */
    if (r == -EINTR || (r >= 0 && (unsigned long)r < n && osp_load(&a->intr, o)))
        (void)CAS(o, &a->intr, &e, 0);
    return r;
}
