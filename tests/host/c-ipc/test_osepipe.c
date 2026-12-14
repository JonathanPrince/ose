/* OSE-204 host test: the bounded pipe's pure parts. src/ipc/osepipe.c (the
** object, protocol, descriptor map and shell pipe table) and
** src/libose/osepfd.c (libose's pipe descriptors and the terminator's
** registration), with stub machine operations that model the ECB bits
** (GC28-0683-3: WAIT sets bit 0, POST clears it and sets bit 1). A WAIT
** that nobody would ever POST is a hang: the stub records it as a failure
** and returns. Built by tests/host/test_ipc.py. Design
** docs/research/2026-12-10-bounded-pipe-design.md §8 "Host tests". */
#include <errno.h>
#include <setjmp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "osepipe.h"
#include "osepfd.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- the stub machine */

typedef struct {
    int   cas_calls, waits, posts, hangs;
    void (*peer)(void *arg);            /* what the other task does while this one WAITs */
    void *peer_arg;
    int   inject_at;                    /* call the injection at this CS call (0: never) */
    void (*inject)(void *arg);
    void *inject_arg;
} STUB;

static STUB g_st;

static int st_cas(unsigned *mem, unsigned *expect, unsigned value, void *ctx)
{
    (void)ctx;
    if (++g_st.cas_calls == g_st.inject_at && g_st.inject) {
        void (*f)(void *) = g_st.inject;

        g_st.inject = 0;                /* once; it may itself use CS */
        f(g_st.inject_arg);
    }
    if (*mem == *expect) {
        *mem = value;
        return 0;
    }
    *expect = *mem;
    return 1;
}

static void st_wait(unsigned *ecb, void *ctx)
{
    (void)ctx;
    g_st.waits++;
    if (*ecb & OSP_ECB_POSTED)
        return;                         /* posted before: WAIT returns at once */
    *ecb = OSP_ECB_WAIT | 0x00ABCDEFU;  /* the wait bit and an RB address */
    if (g_st.peer) {
        void (*f)(void *) = g_st.peer;

        g_st.peer = 0;
        f(g_st.peer_arg);
    }
    if (!(*ecb & OSP_ECB_POSTED)) {
        g_st.hangs++;                   /* nobody posted: the real task would hang */
        *ecb = OSP_ECB_POSTED;          /* let the test go on */
    }
}

static void st_post(unsigned *ecb, void *ctx)
{
    (void)ctx;
    g_st.posts++;
    *ecb = OSP_ECB_POSTED;
}

static const OSP_OPS OPS = { st_cas, st_wait, st_post, 0 };

static void reset(void)
{
    memset(&g_st, 0, sizeof g_st);
}

static OSE_PIPE *newpipe(void)
{
    OSE_PIPE *p = (OSE_PIPE *)malloc(sizeof *p);

    osp_init(p);
    return p;
}

static unsigned char pat(unsigned i)
{
    return (unsigned char)(i * 7 + 3);
}

static void fill(unsigned char *b, unsigned from, unsigned n)
{
    unsigned i;

    for (i = 0; i < n; i++)
        b[i] = pat(from + i);
}

static int same(const unsigned char *b, unsigned from, unsigned n)
{
    unsigned i;

    for (i = 0; i < n; i++)
        if (b[i] != pat(from + i))
            return 0;
    return 1;
}

/* ---- layout */

static void t_layout(void)
{
    CHECK(offsetof(OSE_PIPE, ring) == 48, "ring at %u", (unsigned)offsetof(OSE_PIPE, ring));
    CHECK(sizeof(OSE_PIPE) == 4144, "size %u", (unsigned)sizeof(OSE_PIPE));
    CHECK(offsetof(OSE_PIPE, wpos) == 12 && offsetof(OSE_PIPE, rpos) == 16, "counters");
    CHECK(offsetof(OSE_PIPE, flags) == 20 && offsetof(OSE_PIPE, recb) == 24 && offsetof(OSE_PIPE, wecb) == 28,
          "flags and ECBs");
    CHECK(offsetof(OSE_PIPE, rwaits) == 32 && offsetof(OSE_PIPE, wpid) == 44, "tail of the header");
    CHECK((OSE_PIPE_SIZE & (OSE_PIPE_SIZE - 1)) == 0, "power of 2");
}

/* ---- data, EOF, EPIPE */

static void t_basic(void)
{
    OSE_PIPE *p = newpipe();
    unsigned char in[5000], out[5000];
    long r;

    reset();
    CHECK(osp_check(p), "eye");
    fill(in, 0, 100);
    CHECK(osp_write(p, in, 100, &OPS) == 100, "write 100");
    CHECK(osp_avail(p, &OPS) == 100, "avail 100");
    CHECK(osp_close(p, OSP_WRITE, &OPS) == 1, "close sets");
    r = osp_read(p, out, 60, &OPS);
    CHECK(r == 60 && same(out, 0, 60), "read 60: %ld", r);
    r = osp_read(p, out, 5000, &OPS);
    CHECK(r == 40 && same(out, 60, 40), "the last 40 after the close: %ld", r);
    r = osp_read(p, out, 5000, &OPS);
    CHECK(r == 0, "EOF only after the last byte: %ld", r);
    CHECK(osp_read(p, out, 0, &OPS) == 0, "n 0");
    CHECK(g_st.waits == 0 && g_st.hangs == 0, "no wait");
    memset(p->eye, 0, 8);
    CHECK(osp_read(p, out, 1, &OPS) == -EBADF && osp_write(p, in, 1, &OPS) == -EBADF, "bad object EBADF");
    free(p);

    p = newpipe();
    reset();
    osp_close(p, OSP_READ, &OPS);
    CHECK(osp_write(p, in, 10, &OPS) == -EPIPE, "EPIPE with nothing written");
    free(p);
}

/* Ring arithmetic across the 2^32 wrap of the counters. */
static void t_wrap(void)
{
    OSE_PIPE *p = newpipe();
    unsigned char in[3000], out[3000];
    unsigned from = 0;
    long r;
    int i, ok = 1;

    reset();
    p->wpos = p->rpos = 0xFFFFF800U;    /* 2 KiB before the wrap, mid-ring */
    for (i = 0; i < 10; i++) {
        fill(in, from, 3000);
        if (osp_write(p, in, 3000, &OPS) != 3000) ok = 0;
        r = osp_read(p, out, 3000, &OPS);
        if (r != 3000 || !same(out, from, 3000)) ok = 0;
        from += 3000;
    }
    CHECK(ok, "30000 bytes through the wrap");
    CHECK(p->wpos == 0xFFFFF800U + 30000U && p->wpos < 0x10000U, "wpos wrapped: %08X", p->wpos);
    CHECK(osp_avail(p, &OPS) == 0, "empty");
    free(p);
}

/* ---- blocking, with the peer acting while this side waits */

typedef struct {
    OSE_PIPE *p;
    unsigned  n;                        /* bytes to drain or to publish */
    unsigned  from;
    int       close;                    /* then close this end */
} PEER;

static void peer_drain(void *a)          /* the reader drains n bytes, maybe closes */
{
    PEER *x = (PEER *)a;
    unsigned char out[OSE_PIPE_SIZE];

    if (x->n)
        osp_read(x->p, out, x->n, &OPS);
    if (x->close)
        osp_close(x->p, OSP_READ, &OPS);
}

static void peer_write(void *a)          /* the writer publishes n bytes, maybe closes */
{
    PEER *x = (PEER *)a;
    unsigned char in[OSE_PIPE_SIZE];

    if (x->n) {
        fill(in, x->from, x->n);
        osp_write(x->p, in, x->n, &OPS);
    }
    if (x->close)
        osp_close(x->p, OSP_WRITE, &OPS);
}

static void t_backpressure(void)
{
    OSE_PIPE *p = newpipe();
    unsigned char in[6000], out[OSE_PIPE_SIZE];
    PEER x;
    long r;

    reset();
    fill(in, 0, 6000);
    x.p = p; x.n = 3000; x.from = 0; x.close = 0;
    g_st.peer = peer_drain;
    g_st.peer_arg = &x;
    r = osp_write(p, in, 6000, &OPS);   /* 4096 fit, then WAIT for room */
    CHECK(r == 6000, "write 6000 with a drain: %ld", r);
    CHECK(p->wwaits == 1 && g_st.waits == 1 && g_st.hangs == 0, "one writer WAIT, posted: %u %d %d",
          p->wwaits, g_st.waits, g_st.hangs);
    CHECK(g_st.posts == 1, "the reader POSTed the waiting writer: %d", g_st.posts);
    r = osp_read(p, out, OSE_PIPE_SIZE, &OPS);
    CHECK(r == 3000 && same(out, 3000, 3000), "the rest in order: %ld", r);
    free(p);

    /* EPIPE after a partial write: room for 100, then the reader closes */
    p = newpipe();
    reset();
    p->wpos = OSE_PIPE_SIZE - 100;      /* 3996 bytes in the pipe */
    x.p = p; x.n = 0; x.close = 1;
    g_st.peer = peer_drain;
    g_st.peer_arg = &x;
    r = osp_write(p, in, 200, &OPS);
    CHECK(r == 100, "the bytes written before the reader closed: %ld", r);
    CHECK(g_st.hangs == 0 && g_st.posts == 1, "the close woke the writer");
    CHECK(osp_write(p, in, 10, &OPS) == -EPIPE, "then EPIPE");
    free(p);

    /* the reader waits; the writer publishes, then closes */
    p = newpipe();
    reset();
    x.p = p; x.n = 50; x.from = 0; x.close = 1;
    g_st.peer = peer_write;
    g_st.peer_arg = &x;
    r = osp_read(p, out, 100, &OPS);
    CHECK(r == 50 && same(out, 0, 50) && p->rwaits == 1 && g_st.hangs == 0, "reader woken by data: %ld", r);
    CHECK(osp_read(p, out, 100, &OPS) == 0, "then EOF");
    free(p);

    /* the reader waits; the writer closes with nothing written: EOF */
    p = newpipe();
    reset();
    x.p = p; x.n = 0; x.close = 1;
    g_st.peer = peer_write;
    g_st.peer_arg = &x;
    CHECK(osp_read(p, out, 100, &OPS) == 0 && g_st.hangs == 0 && g_st.posts == 1, "EOF wakes the reader");
    free(p);
}

/* A spurious wake (the reap's R204-5 wake, or a stale post) is absorbed by
** the re-check: the reader waits again. */
static void spurious(void *a)
{
    OSE_PIPE *p = (OSE_PIPE *)a;
    static PEER x;

    osp_peer(p, OSP_WRITE, &OPS);       /* a wake with no data and no close */
    x.p = p; x.n = 7; x.from = 0; x.close = 0;
    g_st.peer = peer_write;             /* the next WAIT gets real data */
    g_st.peer_arg = &x;
}

static void t_spurious(void)
{
    OSE_PIPE *p = newpipe();
    unsigned char out[100];
    long r;

    reset();
    g_st.peer = spurious;
    g_st.peer_arg = p;
    r = osp_read(p, out, 100, &OPS);
    CHECK(r == 7 && same(out, 0, 7), "data after a spurious wake: %ld", r);
    CHECK(p->rwaits == 2 && g_st.hangs == 0, "waited again: %u %d", p->rwaits, g_st.hangs);
    free(p);
}

/* The wake-up protocol: the peer publishes at each point between the
** reader's check, its clear and its re-check (design §2). */
static void inj_publish(void *a)
{
    PEER *x = (PEER *)a;

    peer_write(x);
}

static void t_interleave(void)
{
    unsigned char out[100];
    int at, okd = 1, okh = 1, cases = 0;
    long r;

    /* the reader's CS calls on an empty pipe: 1 load wpos, 2 load flags,
    ** 3 clear recb, 4 load wpos, 5 load flags, then WAIT. Inject the
    ** writer's publish before each of them. */
    for (at = 1; at <= 5; at++) {
        OSE_PIPE *p = newpipe();
        PEER x;

        reset();
        x.p = p; x.n = 9; x.from = 0; x.close = 0;
        g_st.inject_at = at;
        g_st.inject = inj_publish;
        g_st.inject_arg = &x;
        r = osp_read(p, out, 100, &OPS);
        if (r != 9 || !same(out, 0, 9)) okd = 0;
        if (g_st.hangs) okh = 0;
        cases++;
        free(p);
    }
    CHECK(okd && okh && cases == 5, "a publish at any point is seen, no lost wake-up (%d %d)", okd, okh);

    /* the same for a close with no data: EOF, never a hang */
    for (okd = okh = 1, at = 1; at <= 5; at++) {
        OSE_PIPE *p = newpipe();
        PEER x;

        reset();
        x.p = p; x.n = 0; x.close = 1;
        g_st.inject_at = at;
        g_st.inject = inj_publish;
        g_st.inject_arg = &x;
        if (osp_read(p, out, 100, &OPS) != 0) okd = 0;
        if (g_st.hangs) okh = 0;
        free(p);
    }
    CHECK(okd && okh, "a close at any point gives EOF, no hang");

    /* the writer side, full ring: 1 load flags, 2 load rpos, 3 clear wecb,
    ** 4 load rpos, 5 load flags, then WAIT; the reader drains before each */
    for (okd = okh = 1, at = 1; at <= 5; at++) {
        OSE_PIPE *p = newpipe();
        unsigned char in[10];
        PEER x;

        reset();
        p->wpos = OSE_PIPE_SIZE;        /* full */
        x.p = p; x.n = 10; x.close = 0;
        g_st.inject_at = at;
        g_st.inject = peer_drain;
        g_st.inject_arg = &x;
        fill(in, 0, 10);
        if (osp_write(p, in, 10, &OPS) != 10) okd = 0;
        if (g_st.hangs) okh = 0;
        free(p);
    }
    CHECK(okd && okh, "room made at any point is seen by the writer");
}

/* ---- close and wake */

static void t_close(void)
{
    OSE_PIPE *p = newpipe();

    reset();
    p->recb = OSP_ECB_WAIT | 0x123456U; /* the reader is in WAIT */
    CHECK(osp_close(p, OSP_WRITE, &OPS) == 1 && g_st.posts == 1, "close posts the waiting reader");
    p->recb = OSP_ECB_WAIT | 0x123456U;
    CHECK(osp_close(p, OSP_WRITE, &OPS) == 0 && g_st.posts == 1, "a second close: no flag, no wake");
    CHECK(p->flags == (OSP_WCLOSED | OSP_WDONE), "flags %X: closed and its wake done", p->flags);

    p->wecb = 0;                        /* the writer is not waiting */
    CHECK(osp_close(p, OSP_READ, &OPS) == 1 && g_st.posts == 1 && p->wecb == OSP_ECB_POSTED,
          "close of a non-waiting peer: CS to posted, no POST");
    osp_peer(p, OSP_READ, &OPS);
    CHECK(g_st.posts == 1 && p->wecb == OSP_ECB_POSTED, "already posted: nothing");
    free(p);

    p = newpipe();
    reset();
    p->recb = OSP_ECB_WAIT | 0x123456U;
    CHECK(osp_setf(p, OSP_FORCED, &OPS) == 1, "FORCED set");
    CHECK(osp_close(p, OSP_WRITE, &OPS) == 1 && g_st.posts == 0 && p->recb == (OSP_ECB_WAIT | 0x123456U),
          "FORCED: the close sets the flag and posts nobody (H-P1)");
    osp_peer(p, OSP_WRITE, &OPS);
    CHECK(g_st.posts == 0, "FORCED: no wake");
    free(p);

    /* R204-10: osp_finish completes a close interrupted after its flag */
    p = newpipe();
    reset();
    osp_setf(p, OSP_WCLOSED, &OPS);     /* the flag, then an ABEND */
    p->recb = OSP_ECB_WAIT | 0x123456U;
    CHECK(!osp_done(p, OSP_WRITE, &OPS), "interrupted: closed, not DONE");
    CHECK(osp_finish(p, OSP_WRITE, &OPS) == 1 && g_st.posts == 1 && osp_done(p, OSP_WRITE, &OPS),
          "finish: the reader woken, DONE");
    p->recb = OSP_ECB_WAIT | 0x123456U;
    CHECK(osp_finish(p, OSP_WRITE, &OPS) == 0 && g_st.posts == 1, "finish again: nothing");
    CHECK(osp_finish(p, OSP_READ, &OPS) == 0 && g_st.posts == 1, "finish of an open end: nothing");
    CHECK(osp_close(p, OSP_READ, &OPS) == 1 && osp_finish(p, OSP_READ, &OPS) == 0,
          "a complete close leaves nothing to finish");
    free(p);
}

/* ---- descriptor map */

static void t_map(void)
{
    OSE_FDMAP m;
    OSE_PIPE *p = newpipe(), *got;

    osp_mapinit(&m);
    CHECK(osp_mapget(&m, 0, &got) == OSE_FDK_TERM && got == 0, "TERM");
    m.ent[0].kind = OSE_FDK_PIPER;
    m.ent[0].pipe = p;
    m.ent[1].kind = OSE_FDK_PIPEW;
    m.ent[1].pipe = p;
    CHECK(osp_mapget(&m, 0, &got) == OSE_FDK_PIPER && got == p, "read end");
    CHECK(osp_mapget(&m, 1, &got) == OSE_FDK_PIPEW && got == p, "write end");
    CHECK(osp_mapget(&m, 3, &got) == -1 && osp_mapget(&m, -1, &got) == -1, "fd range");
    CHECK(osp_mapget(0, 0, &got) == -1, "no map");
    m.ent[2].kind = 9;
    CHECK(osp_mapget(&m, 2, &got) == -1, "unknown kind");
    m.count = 4;
    CHECK(osp_mapget(&m, 0, &got) == -1, "count");
    m.count = 3;
    m.eye[0] = 'X';
    CHECK(osp_mapget(&m, 0, &got) == -1, "eye");
    m.eye[0] = 'O';
    p->eye[0] = 'X';
    CHECK(osp_mapget(&m, 0, &got) == -1 && got == 0, "a freed pipe fails osp_check");
    free(p);

    /* OSE-208 (R208-3): NULL only under OSEFDM02, pipe 0, never osp_check */
    {
        OSE_FDMAP n;
        OSE_PIPE *q = newpipe(), *gp;
        int end;

        osp_mapinit(&n);
        CHECK(memcmp(n.eye, "OSEFDM01", 8) == 0, "mapinit: OSEFDM01");
        n.ent[0].kind = OSE_FDK_NULL;
        CHECK(osp_mapget(&n, 0, &got) == -1, "NULL under OSEFDM01 refused");
        osp_mapinit(&n);
        osp_mapnull(&n);
        CHECK(memcmp(n.eye, "OSEFDM02", 8) == 0 && n.ent[0].kind == OSE_FDK_NULL && n.ent[0].pipe == 0,
              "mapnull: OSEFDM02, kind 3, pipe 0");
        CHECK(osp_mapget(&n, 0, &got) == OSE_FDK_NULL && got == 0, "NULL under OSEFDM02");
        CHECK(osp_mapget(&n, 1, &got) == OSE_FDK_TERM && osp_mapget(&n, 2, &got) == OSE_FDK_TERM,
              "TERM under OSEFDM02");
        n.ent[1].kind = OSE_FDK_PIPEW;
        n.ent[1].pipe = q;
        CHECK(osp_mapget(&n, 1, &got) == OSE_FDK_PIPEW && got == q, "a pipe end under OSEFDM02");
        n.ent[0].pipe = q;
        CHECK(osp_mapget(&n, 0, &got) == -1, "NULL with a nonzero pipe refused");
        n.ent[0].pipe = (OSE_PIPE *)8;  /* never dereferenced */
        CHECK(osp_mapget(&n, 0, &got) == -1, "NULL with a bad pointer refused without osp_check");
        n.ent[0].pipe = 0;
        n.ent[2].kind = 4;
        CHECK(osp_mapget(&n, 2, &got) == -1, "kind 4 refused under OSEFDM02");
        n.eye[7] = '3';                 /* OSE-210: NULL and TTY are valid there */
        CHECK(osp_mapget(&n, 0, &got) == OSE_FDK_NULL, "NULL under OSEFDM03");
        CHECK(osp_mapget(&n, 2, &got) == -1, "kind 4 without an attachment refused under OSEFDM03");
        n.eye[7] = '4';
        CHECK(osp_mapget(&n, 0, &got) == -1, "OSEFDM04 refused");
        /* do_pclose's filter: pipe ends only */
        osp_mapinit(&n);
        osp_mapnull(&n);
        n.ent[1].kind = OSE_FDK_PIPEW;
        n.ent[1].pipe = q;
        n.ent[2].kind = 7;
        gp = 0;
        end = 0;
        CHECK(osp_mapend(&n, 0, &gp, &end) == 0 && gp == 0, "mapend: NULL skipped");
        CHECK(osp_mapend(&n, 1, &gp, &end) == 1 && gp == q && end == OSP_WRITE, "mapend: write end");
        CHECK(osp_mapend(&n, 2, &gp, &end) == 0, "mapend: unknown skipped");
        osp_mapinit(&n);
        CHECK(osp_mapend(&n, 0, &gp, &end) == 0, "mapend: TERM skipped");
        n.ent[0].kind = OSE_FDK_PIPER;
        n.ent[0].pipe = q;
        CHECK(osp_mapend(&n, 0, &gp, &end) == 1 && end == OSP_READ, "mapend: read end");
        free(q);
    }
}

/* ---- the shell's pipe table */

static int g_allocs, g_frees, g_alloc_fail;

static void *t_alloc(unsigned long n)
{
    if (g_alloc_fail)
        return 0;
    g_allocs++;
    return malloc(n);
}

static void t_free(void *p)
{
    g_frees++;
    free(p);
}

static int g_dead = -1;                 /* the slot whose child has ended */

static int t_alive(int slot)
{
    return slot != g_dead;
}

static void t_spt(void)
{
    SPT_TAB t;
    OSE_PIPE *p, *q;
    int rd[5], wr[5], i, e, end;

    g_allocs = g_frees = g_alloc_fail = 0;
    reset();
    spt_init(&t, t_alloc, t_free);
    for (i = 0; i < 4; i++)
        CHECK(spt_new(&t, &rd[i], &wr[i]) == 0, "pipe %d", i);
    CHECK(spt_new(&t, &rd[4], &wr[4]) == EMFILE, "the limit is 4");
    CHECK(spt_live(&t) == 4 && g_allocs == 4, "4 live");
    CHECK(spt_held(&t, rd[0], &p, &end) && end == OSP_READ && osp_check(p), "read handle");
    CHECK(spt_held(&t, wr[0], &q, &end) && end == OSP_WRITE && q == p, "write handle, same object");
    CHECK(!spt_held(&t, 5, 0, 0) && !spt_held(&t, OSP_HBASE + 99, 0, 0), "not handles");

    /* pipe 0: both ends to children 3 and 5; reaped with pclose 1 */
    CHECK(spt_give(&t, rd[0], 3) == 0 && spt_give(&t, wr[0], 5) == 0, "given");
    CHECK(spt_give(&t, rd[0], 4) == EBADF && !spt_held(&t, rd[0], 0, 0), "consumed: EBADF on reuse");
    CHECK(spt_drop(&t, rd[0], &OPS) == EBADF, "the shell cannot close a consumed end");
    osp_close(p, OSP_WRITE, &OPS);      /* the writer closed (pr_thread) */
    g_st.posts = 0;
    p->recb = OSP_ECB_WAIT | 1;         /* pretend the reader waits (no POST expected for pclose 1) */
    CHECK(spt_reap(&t, 5, 1, t_alive, &OPS) == 1 && g_st.posts == 0, "pclose 1: an end already closed, no wake");
    CHECK(spt_live(&t) == 4, "not freed while the reader holds its end");
    p->recb = 0;
    CHECK(spt_reap(&t, 3, 1, t_alive, &OPS) == 1, "reader reaped");
    CHECK(spt_live(&t) == 3 && g_frees == 1 && t.freed == 1, "freed when both ends are done");

    /* pipe 1: pclose 0 with the end already closed: the peer is still woken (R204-5) */
    spt_held(&t, rd[1], &p, &end);
    spt_give(&t, rd[1], 2);
    spt_give(&t, wr[1], 6);
    osp_setf(p, OSP_WCLOSED, &OPS);     /* pr_thread set the flag, then ABENDed before the wake */
    p->recb = OSP_ECB_WAIT | 0x000222U; /* the reader still waits */
    g_st.posts = 0;
    CHECK(spt_reap(&t, 6, 0, t_alive, &OPS) == 1 && g_st.posts == 1 && p->recb == OSP_ECB_POSTED,
          "pclose 0: the reap wakes the peer of an end already closed");
    /* pclose 0 with the end still open (seam 1): close, which wakes, then the wake again (no double POST) */
    p->wecb = OSP_ECB_WAIT | 0x000333U;
    g_st.posts = 0;
    CHECK(spt_reap(&t, 2, 0, t_alive, &OPS) == 1 && g_st.posts == 1 && (p->flags & OSP_RCLOSED),
          "pclose 0, end open: closed and the peer woken once");
    CHECK(spt_live(&t) == 2, "pipe 1 freed");

    /* R204-10 at the reap: pclose 1 but an end closed without DONE wakes a
    ** live peer; a peer whose child has ended is never posted */
    for (i = 0; i < 2; i++) {
        OSE_PIPE *q2;
        int r2, w2;

        CHECK(spt_new(&t, &r2, &w2) == 0, "pipe for the reap cases");
        spt_held(&t, r2, &q2, &end);
        spt_give(&t, r2, 8);
        spt_give(&t, w2, 9);
        osp_setf(q2, OSP_WCLOSED, &OPS); /* the writer's close: flag only */
        q2->recb = OSP_ECB_WAIT | 0x000555U;
        g_st.posts = 0;
        g_dead = i ? 8 : -1;             /* second time: the reader's child has ended */
        CHECK(spt_reap(&t, 9, 1, t_alive, &OPS) == 1 && g_st.posts == (i ? 0 : 1),
              i ? "peer ended: no POST to its (stale) ECB" : "pclose 1, not DONE: the live reader woken");
        CHECK(i || osp_done(q2, OSP_WRITE, &OPS), "DONE after the reap's wake");
        g_dead = -1;
        spt_reap(&t, 8, 1, t_alive, &OPS);
    }
    g_st.posts = 0;

    /* pipe 2: a refused spawn, the shell closes both handles */
    CHECK(spt_drop(&t, rd[2], &OPS) == 0 && spt_drop(&t, wr[2], &OPS) == 0, "dropped");
    CHECK(spt_drop(&t, rd[2], &OPS) == EBADF, "dropped twice");
    CHECK(spt_live(&t) == 1, "pipe 2 freed");

    /* pipe 3: the forced end */
    spt_held(&t, rd[3], &p, &end);
    spt_give(&t, rd[3], 1);
    spt_give(&t, wr[3], 7);
    p->recb = OSP_ECB_WAIT | 0x000444U;
    g_st.posts = 0;
    spt_force(&t, &OPS);
    spt_detached(&t, 1, &OPS);
    spt_detached(&t, 7, &OPS);
    CHECK((p->flags & (OSP_FORCED | OSP_WCLOSED | OSP_RCLOSED)) == (OSP_FORCED | OSP_WCLOSED | OSP_RCLOSED)
          && g_st.posts == 0, "forced: closed, no POST");
    spt_reap(&t, 1, 0, t_alive, &OPS);
    spt_reap(&t, 7, 0, t_alive, &OPS);
    CHECK(g_st.posts == 0 && spt_live(&t) == 0 && t.made == 6 && t.freed == 6 && g_frees == 6,
          "forced reap wakes nobody; every object freed");

    g_alloc_fail = 1;
    CHECK(spt_new(&t, &rd[0], &wr[0]) == ENOMEM && spt_live(&t) == 0, "ENOMEM");
    g_alloc_fail = 0;
    CHECK(spt_new(&t, &rd[0], &wr[0]) == 0, "a slot is reused");
    spt_held(&t, rd[0], &p, &end);
    fill(p->ring, 0, 10);
    p->wpos = 10;
    CHECK(spt_bytes(&t, &OPS) == 10, "bytes in live pipes");
    e = spt_drop(&t, rd[0], &OPS) | spt_drop(&t, wr[0], &OPS);
    CHECK(e == 0 && t.last_bytes == 10 && spt_live(&t) == 0, "last_bytes %u", t.last_bytes);
}

/* ---- OSE-209: the job-scoped forced end (approved OSE-204 extension) */

static void t_fset(void)
{
    SPT_TAB t;
    OSE_PIPE *p1, *p2, *p3;
    int r1, w1, r2, w2, r3, w3, end, c = 9;
    int job[3] = {2, 3, 4}, j2[2] = {2, 3}, j1[1] = {4};

    g_allocs = g_frees = g_alloc_fail = 0;
    reset();
    spt_init(&t, t_alloc, t_free);
    /* a 3-stage job in slots 2 | 3 | 4: pipe 1 (2 -> 3), pipe 2 (3 -> 4);
    ** pipe 3 belongs to a background _pipe -b pair in slots 6 -> 7 */
    spt_new(&t, &r1, &w1);
    spt_new(&t, &r2, &w2);
    spt_new(&t, &r3, &w3);
    spt_held(&t, r1, &p1, &end);
    spt_held(&t, r2, &p2, &end);
    spt_held(&t, r3, &p3, &end);
    spt_give(&t, r2, 4);
    spt_give(&t, w2, 3);
    spt_give(&t, r1, 3);
    spt_give(&t, w1, 2);
    spt_give(&t, r3, 7);
    spt_give(&t, w3, 6);
    p3->recb = OSP_ECB_WAIT | 0x000777U;    /* the background reader waits */
    g_st.posts = 0;

    /* the whole job: its two pipes forced, the background pipe untouched */
    CHECK(spt_fset(&t, job, 3, &c, &OPS) == 0 && c == 2, "job forced: %d pipes", c);
    CHECK((p1->flags & OSP_FORCED) && (p2->flags & OSP_FORCED), "both job pipes FORCED");
    CHECK(!(p3->flags & OSP_FORCED) && p3->recb == (OSP_ECB_WAIT | 0x000777U) && g_st.posts == 0,
          "the background pipe is neither forced nor woken");
    spt_detached(&t, 2, &OPS);
    spt_detached(&t, 3, &OPS);
    spt_detached(&t, 4, &OPS);
    CHECK(g_st.posts == 0, "forced: the DETACHed ends wake nobody");
    spt_reap(&t, 2, 0, t_alive, &OPS);
    spt_reap(&t, 3, 0, t_alive, &OPS);
    spt_reap(&t, 4, 0, t_alive, &OPS);
    CHECK(spt_live(&t) == 1 && g_st.posts == 0, "job pipes freed, background pipe live");

    /* a set that leaves a holder outside: EBUSY, nothing changed */
    reset();
    spt_new(&t, &r1, &w1);
    spt_held(&t, r1, &p1, &end);
    spt_new(&t, &r2, &w2);
    spt_held(&t, r2, &p2, &end);
    spt_give(&t, r2, 4);
    spt_give(&t, w2, 3);
    spt_give(&t, r1, 3);
    spt_give(&t, w1, 2);
    c = 9;
    CHECK(spt_fset(&t, j2, 2, &c, &OPS) == EBUSY && c == 0, "slot 4 holds pipe 2's read end: EBUSY");
    CHECK(!(p1->flags & OSP_FORCED) && !(p2->flags & OSP_FORCED), "EBUSY changed nothing (pipe 1 not forced)");
    CHECK(spt_fset(&t, j1, 1, &c, &OPS) == EBUSY, "slot 4 alone: its writer is outside");
    CHECK(spt_fset(&t, job, 3, &c, &OPS) == 0 && c == 2, "the whole set: ok");

    /* an end still held by the shell is outside the set: EBUSY */
    spt_reap(&t, 2, 0, t_alive, &OPS);
    spt_reap(&t, 3, 0, t_alive, &OPS);
    spt_reap(&t, 4, 0, t_alive, &OPS);
    reset();
    spt_new(&t, &r1, &w1);
    spt_held(&t, r1, &p1, &end);
    spt_give(&t, r1, 5);                    /* the shell still holds w1 */
    CHECK(spt_fset(&t, j1, 1, &c, &OPS) == 0 && c == 0, "a set holding no pipe: nothing forced");
    {
        int s5[1] = {5};
        CHECK(spt_fset(&t, s5, 1, &c, &OPS) == EBUSY && !(p1->flags & OSP_FORCED), "shell-held end: EBUSY");
        CHECK(spt_drop(&t, w1, &OPS) == 0, "the shell closes it");
        CHECK(spt_fset(&t, s5, 1, &c, &OPS) == 0 && c == 1 && (p1->flags & OSP_FORCED), "a DONE end is not a holder");
        spt_detached(&t, 5, &OPS);
        spt_reap(&t, 5, 0, t_alive, &OPS);
    }
    /* the background pipe is still intact; end it as before */
    CHECK(spt_live(&t) == 1 && !(p3->flags & OSP_FORCED), "background pipe still live and not forced");
    spt_reap(&t, 6, 1, t_alive, &OPS);
    spt_reap(&t, 7, 1, t_alive, &OPS);
    CHECK(spt_live(&t) == 0 && g_allocs == g_frees, "all freed: %d %d", g_allocs, g_frees);
}

/* ---- libose's pipe descriptors */

static int g_reg_rc, g_regs;
static void (*g_regfn)(void);
static const void *g_map;

static int t_reg(void (*fn)(void))
{
    g_regs++;
    if (g_reg_rc == 0)
        g_regfn = fn;
    return g_reg_rc;
}

static const void *t_mapget(void)
{
    return g_map;
}

static int g_busy3;

static int t_busy(int fd)
{
    return fd == 3 && g_busy3;
}

static jmp_buf g_seam_jb;
static int g_seams;

static void seam_jump(void)             /* stands for ABEND U3909 caught by try() */
{
    g_seams++;
    longjmp(g_seam_jb, 1);
}

static void t_opfd(void)
{
    OPFD_ENV env;
    OSE_FDMAP m;
    OSE_PIPE *shellp = newpipe();
    unsigned char in[100], out[100];
    int fds[2], fds2[2];

    env.reg = t_reg;
    env.map = t_mapget;
    env.alloc = t_alloc;
    env.release = t_free;
    env.ops = &OPS;
    reset();

    /* registration fails: pipe() ENOMEM with nothing allocated, latch clear */
    opfd_reset();
    opfd_env(&env);
    g_allocs = g_frees = 0;
    g_reg_rc = -1;
    g_regs = 0;
    g_map = 0;
    CHECK(opfd_pipe(fds, t_busy) == ENOMEM && g_allocs == 0 && !opfd_latch(), "failed atexit: ENOMEM, nothing");
    CHECK(opfd_kind(3) == 0 && opfd_kind(4) == 0, "nothing entered");
    /* the inherited ends are not taken either, and are retried */
    osp_mapinit(&m);
    m.ent[1].kind = OSE_FDK_PIPEW;
    m.ent[1].pipe = shellp;
    g_map = &m;
    CHECK(opfd_kind(1) == 0 && opfd_write(1, in, 1) == -EBADF, "fd 1 EBADF while unregistered");
    CHECK(g_regs == 3 && !opfd_latch(), "each use retried the registration: %d", g_regs);
    /* registration succeeds on the retry */
    g_reg_rc = 0;
    CHECK(opfd_kind(1) == OSE_FDK_PIPEW && opfd_latch() && g_regs == 4, "taken after the retry");
    CHECK(opfd_kind(0) == 0 && opfd_kind(2) == 0, "TERM fds are not the layer's");
    fill(in, 0, 100);
    CHECK(opfd_write(1, in, 100) == 100, "write fd 1");
    CHECK(opfd_read(1, out, 10) == -EBADF, "read on a write end");
    CHECK(osp_avail(shellp, &OPS) == 100, "into the shell's pipe");
    CHECK(opfd_pipe(fds, t_busy) == 0 && fds[0] == 3 && fds[1] == 4 && g_regs == 4, "pipe(): 3,4, one registration");
    CHECK(opfd_write(fds[1], in, 50) == 50 && opfd_read(fds[0], out, 100) == 50 && same(out, 0, 50), "own pipe");
    CHECK(opfd_size(fds[0]) == 0, "size 0");
    CHECK(opfd_close(fds[1]) == 0 && opfd_read(fds[0], out, 10) == 0, "EOF after closing the write end");
    CHECK(g_frees == 0, "not freed with one end open");
    CHECK(opfd_close(fds[0]) == 0 && g_frees == 1, "freed when both ends are closed");
    CHECK(opfd_close(fds[0]) == EBADF, "closed twice: EBADF");
    g_busy3 = 1;
    CHECK(opfd_pipe(fds2, t_busy) == 0 && fds2[0] == 4 && fds2[1] == 5, "a file on 3 is skipped");
    g_busy3 = 0;

    /* the terminator: every end closed, own objects freed, the peer woken */
    shellp->recb = OSP_ECB_WAIT | 0x555U;
    g_st.posts = 0;
    CHECK(g_regfn == opfd_term, "the registered function is the terminator");
    if (g_regfn)
        g_regfn();
    CHECK((shellp->flags & OSP_WCLOSED) && g_st.posts == 1, "inherited write end closed, reader woken");
    CHECK(g_frees == 2 && opfd_kind(4) == 0 && opfd_kind(5) == 0 && opfd_kind(1) == 0, "own pipe freed, table empty");
    CHECK(osp_check(shellp), "the shell's pipe is never freed by the child");
    free(shellp);

    /* R204-10: an ABEND in close() after the flag, before the wake (the
    ** seam), for an inherited write end and an inherited read end */
    {
        OSE_PIPE *pw = newpipe(), *pr = newpipe();

        opfd_reset();
        opfd_env(&env);
        g_reg_rc = 0;
        osp_mapinit(&m);
        m.ent[0].kind = OSE_FDK_PIPER;
        m.ent[0].pipe = pr;
        m.ent[1].kind = OSE_FDK_PIPEW;
        m.ent[1].pipe = pw;
        g_map = &m;
        CHECK(opfd_kind(1) == OSE_FDK_PIPEW && opfd_kind(0) == OSE_FDK_PIPER, "both inherited");
        pw->recb = OSP_ECB_WAIT | 0x666U;           /* its reader waits */
        pr->wecb = OSP_ECB_WAIT | 0x777U;           /* its writer waits */
        g_st.posts = 0;
        opfd_seam = seam_jump;
        if (setjmp(g_seam_jb) == 0)
            opfd_close(1);
        if (setjmp(g_seam_jb) == 0)
            opfd_close(0);
        opfd_seam = 0;
        CHECK(g_seams == 2 && g_st.posts == 0, "both closes stopped at the seam: nobody woken");
        CHECK((pw->flags & OSP_WCLOSED) && !osp_done(pw, OSP_WRITE, &OPS)
              && (pr->flags & OSP_RCLOSED) && !osp_done(pr, OSP_READ, &OPS), "closed, not DONE");
        /* pr_thread's cleanup (do_pclose): the flag is set already; finish */
        CHECK(osp_setf(pw, OSP_WCLOSED, &OPS) == 0 && osp_finish(pw, OSP_WRITE, &OPS) == 1
              && osp_setf(pr, OSP_RCLOSED, &OPS) == 0 && osp_finish(pr, OSP_READ, &OPS) == 1
              && g_st.posts == 2, "the cleanup wakes both peers");
        CHECK(osp_done(pw, OSP_WRITE, &OPS) && osp_done(pr, OSP_READ, &OPS), "both DONE");
        /* without the seam, a complete close leaves nothing for the cleanup */
        opfd_reset();
        free(pw);
        free(pr);
    }

    /* no map, or terminal only: no registration at all */
    opfd_reset();
    opfd_env(&env);
    g_regs = 0;
    g_map = 0;
    CHECK(opfd_kind(0) == 0 && opfd_kind(1) == 0 && g_regs == 0, "no map: no atexit");
    opfd_reset();
    opfd_env(&env);
    osp_mapinit(&m);
    g_map = &m;
    CHECK(opfd_kind(0) == 0 && g_regs == 0, "terminal-only map: no atexit");

    /* OSE-208 (D2 (a)): a NULL fd 0 */
    {
        OSE_PIPE *pw = newpipe();
        unsigned char x[4];

        opfd_reset();
        opfd_env(&env);
        g_regs = 0;
        g_reg_rc = 0;
        osp_mapinit(&m);
        osp_mapnull(&m);
        g_map = &m;
        CHECK(opfd_kind(0) == OSE_FDK_NULL && opfd_kind(1) == 0 && g_regs == 0, "NULL taken, no atexit");
        CHECK(opfd_read(0, x, 4) == 0 && opfd_read(0, x, 4) == 0, "read: 0 at once, again");
        CHECK(opfd_write(0, x, 1) == -EBADF, "write: EBADF");
        CHECK(opfd_size(0) == 0, "size 0, no object");
        CHECK(opfd_close(0) == 0 && opfd_kind(0) == 0 && opfd_read(0, x, 4) == -EBADF, "close frees it");
        CHECK(opfd_close(0) == EBADF, "closed twice: EBADF");
        /* NULL with a write end (_pipe -b's writer): both, one atexit */
        opfd_reset();
        opfd_env(&env);
        g_regs = 0;
        osp_mapinit(&m);
        osp_mapnull(&m);
        m.ent[1].kind = OSE_FDK_PIPEW;
        m.ent[1].pipe = pw;
        g_map = &m;
        CHECK(opfd_kind(0) == OSE_FDK_NULL && opfd_kind(1) == OSE_FDK_PIPEW && g_regs == 1, "NULL and a write end");
        g_st.posts = 0;
        opfd_term();
        CHECK(opfd_kind(0) == 0 && (pw->flags & OSP_WCLOSED), "terminator: NULL dropped, the end closed");
        /* registration fails: NULL is still usable */
        opfd_reset();
        opfd_env(&env);
        g_reg_rc = -1;
        g_map = &m;
        m.ent[1].kind = OSE_FDK_PIPEW;
        CHECK(opfd_kind(0) == OSE_FDK_NULL && opfd_kind(1) == 0, "failed atexit: NULL still taken");
        g_reg_rc = 0;
        /* an old-format reader would see OSEFDM02 as no map: covered by
        ** osp_mapget's eye test; here OSEFDM01 with kind 3 */
        opfd_reset();
        opfd_env(&env);
        osp_mapinit(&m);
        m.ent[0].kind = OSE_FDK_NULL;
        g_map = &m;
        CHECK(opfd_kind(0) == 0 && opfd_read(0, x, 4) == -EBADF, "kind 3 under OSEFDM01: EBADF");
        opfd_reset();
        free(pw);
    }

    /* EMFILE: the table full */
    opfd_reset();
    opfd_env(&env);
    g_reg_rc = 0;
    {
        int n = 0, f[2];

        while (opfd_pipe(f, t_busy) == 0)
            n++;
        CHECK(n == OSE_OPEN_MAX / 2, "pipes until EMFILE: %d", n);
        CHECK(opfd_pipe(f, t_busy) == EMFILE, "EMFILE");
        opfd_term();
        CHECK(opfd_pipe(f, t_busy) == 0, "free again after the terminator");
        opfd_term();
    }
    opfd_reset();
}

int main(void)
{
    setvbuf(stdout, 0, _IONBF, 0);
    t_layout();
    t_basic();
    t_wrap();
    t_backpressure();
    t_spurious();
    t_interleave();
    t_close();
    t_map();
    t_spt();
    t_fset();
    t_opfd();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail != 0;
}
