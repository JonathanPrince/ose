/* OSE-210 host test: the terminal channel. src/ipc/osetty.c (session
** object, slot protocol, attachments, drain), the TTY descriptor map
** entries and osp_wrabt in src/ipc/osepipe.c, and libose's TTY descriptors
** src/libose/osettyf.c, with stub machine operations that model the ECB
** bits (GC28-0683-3: WAIT sets bit 0, POST clears it and sets bit 1), as
** test_osepipe.c does. A WAIT nobody would POST is a hang: recorded as a
** failure. Built by tests/host/test_ipc.py. Design
** docs/research/2026-12-12-omvs-full-screen-design.md §7, §14 (the host
** tests of the slot and hangup, R210-6, R210-7, and of the channel). */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "osepipe.h"
#include "osetty.h"
#include "osettyf.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- the stub machine */

#define MAXP 16
typedef struct {
    int       cas_calls, waits, posts, hangs;
    void    (*peer)(void *arg);         /* what other tasks do while this one WAITs */
    void     *peer_arg;
    int       inject_at;                /* call inject at this CS call (0: never) */
    void    (*inject)(void *arg);
    void     *inject_arg;
    unsigned *inject_mem;               /* or after a CS that stores 0 here */
    int       injected;
    unsigned *posted[MAXP];             /* the ECBs POSTed, in order */
} STUB;

static STUB g_st;

static int st_cas(unsigned *mem, unsigned *expect, unsigned value, void *ctx)
{
    (void)ctx;
    if (++g_st.cas_calls == g_st.inject_at && g_st.inject) {
        void (*f)(void *) = g_st.inject;

        g_st.inject = 0;
        f(g_st.inject_arg);
    }
    if (*mem == *expect) {
        *mem = value;
        if (g_st.inject_mem == mem && value == 0 && g_st.inject) {
            void (*f)(void *) = g_st.inject;

            g_st.inject = 0;            /* once, right after the clear */
            g_st.injected = 1;
            f(g_st.inject_arg);
        }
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
        return;
    *ecb = OSP_ECB_WAIT | 0x00ABCDEFU;
    if (g_st.peer) {
        void (*f)(void *) = g_st.peer;

        g_st.peer = 0;
        f(g_st.peer_arg);
    }
    if (!(*ecb & OSP_ECB_POSTED)) {
        g_st.hangs++;
        *ecb = OSP_ECB_POSTED;
    }
}

static void st_post(unsigned *ecb, void *ctx)
{
    (void)ctx;
    if (g_st.posts < MAXP)
        g_st.posted[g_st.posts] = ecb;
    g_st.posts++;
    *ecb = OSP_ECB_POSTED;
}

static const OSP_OPS OPS = { st_cas, st_wait, st_post, 0 };

static void reset(void)
{
    memset(&g_st, 0, sizeof g_st);
}

/* ---- fixtures: a session, attachments, rings, and libose's map */

static OSE_TTYS g_s;
static OSE_PIPE g_ring[3];
static OSE_TTYA g_a[3];
static OSE_FDMAP g_map;
static const void *g_mapp;

static const void *mapfn(void)
{
    return g_mapp;
}

static OTTF_ENV g_env = { mapfn, &OPS };

/* a: attachment 0 of a foreground job (gen) with fds 0-2 on TTY */
static void setup(unsigned gen)
{
    int i;

    reset();
    ott_sinit(&g_s);
    for (i = 0; i < 3; i++)
        osp_init(&g_ring[i]);
    if (gen)
        CHECK(ott_newgen(&g_s, gen, &OPS) == 0, "newgen");
    ott_ainit(&g_a[0], &g_s, 2, gen, &g_ring[0], 1);       /* the reader */
    ott_ainit(&g_a[1], &g_s, 3, gen, &g_ring[1], 0);       /* a later stage */
    ott_ainit(&g_a[2], &g_s, 4, 0, &g_ring[2], 0);         /* background */
    osp_mapinit(&g_map);
    osp_maptty(&g_map, 0, &g_a[0]);
    osp_maptty(&g_map, 1, &g_a[0]);
    osp_maptty(&g_map, 2, &g_a[0]);
    g_mapp = &g_map;
    ottf_reset();
    ottf_env(&g_env);
}

static int publish(const char *b, unsigned len, unsigned flags)
{
    return ott_publish(&g_s, (const unsigned char *)b, len, flags, &OPS);
}

static int was_posted(unsigned *ecb)
{
    int i;

    for (i = 0; i < g_st.posts && i < MAXP; i++)
        if (g_st.posted[i] == ecb)
            return 1;
    return 0;
}

/* ---- the descriptor map (design §7 "Descriptor map") */

static void t_map(void)
{
    OSE_FDMAP m;
    OSE_TTYA bad;
    OSE_PIPE *p = (OSE_PIPE *)1;
    OSE_PIPE *pe;
    int end;

    setup(7);
    osp_mapinit(&m);
    CHECK(memcmp(m.eye, OSE_FDM_EYE, 8) == 0, "plain map stays OSEFDM01");
    osp_maptty(&m, 1, &g_a[0]);
    CHECK(memcmp(m.eye, OSE_FDM_EYE3, 8) == 0, "a TTY entry gives OSEFDM03");
    CHECK(osp_mapget(&m, 1, &p) == OSE_FDK_TTY && p == 0, "TTY kind, no pipe");
    CHECK(osp_mapatt(&m, 1) == &g_a[0], "the attachment");
    CHECK(osp_mapget(&m, 0, 0) == OSE_FDK_TERM, "fd 0 still TERM");
    CHECK(osp_mapatt(&m, 0) == 0, "no attachment for TERM");
    CHECK(osp_mapend(&m, 1, &pe, &end) == 0, "the pipe cleanup skips TTY");
    osp_mapnull(&m);
    CHECK(memcmp(m.eye, OSE_FDM_EYE3, 8) == 0, "NULL keeps OSEFDM03");
    CHECK(osp_mapget(&m, 0, 0) == OSE_FDK_NULL, "NULL under OSEFDM03");
    memcpy(m.eye, OSE_FDM_EYE2, 8);
    CHECK(osp_mapget(&m, 1, 0) == -1, "TTY under OSEFDM02 is refused");
    memcpy(m.eye, OSE_FDM_EYE, 8);
    CHECK(osp_mapget(&m, 1, 0) == -1, "TTY under OSEFDM01 is refused");
    memcpy(m.eye, OSE_FDM_EYE3, 8);
    memset(&bad, 0, sizeof bad);
    m.ent[1].pipe = (OSE_PIPE *)&bad;
    CHECK(osp_mapget(&m, 1, 0) == -1 && osp_mapatt(&m, 1) == 0, "an attachment without its eye");
    m.ent[1].pipe = 0;
    CHECK(osp_mapget(&m, 1, 0) == -1, "a TTY entry without an attachment");
    m.ent[1].kind = 5;
    CHECK(osp_mapget(&m, 1, 0) == -1, "an unknown kind");
}

/* ---- the slot (R210-6) */

static void t_ctrld_zero(void)
{
    unsigned char b[8];

    setup(5);
    CHECK(publish("", 0, OTTY_CTRLD) == 0, "publish a zero-byte Ctrl-D");
    CHECK(g_s.sstate == OTTY_FULL, "a zero-byte record is FULL");
    CHECK(ottf_read(0, b, sizeof b) == 0, "read gives 0 (end of file)");
    CHECK(g_s.sstate == OTTY_EMPTY, "consumed");
    CHECK(ottf_read(0, b, sizeof b) == 1 && b[0] == 0x15, "then the pending newline");
    CHECK(g_st.waits == 0 && g_st.hangs == 0, "without the slot or a WAIT");
}

static void pub_line(void *arg)
{
    (void)arg;
    CHECK(publish("x\x15", 2, 0) == 0, "peer publishes");
}

static void t_ctrld_nonl(void)
{
    unsigned char b[8];

    setup(5);
    CHECK(publish("", 0, OTTY_CTRLD | OTTY_NONL) == 0, "publish Ctrl-D, no newline");
    CHECK(ottf_read(0, b, sizeof b) == 0, "read gives 0");
    g_st.peer = pub_line;                /* no newline is held: the next read waits */
    CHECK(ottf_read(0, b, sizeof b) == 2 && b[0] == 'x', "the next line, no newline before it");
    CHECK(g_st.waits == 1 && g_st.hangs == 0, "it waited once and was posted");
    CHECK(was_posted(&g_s.iecb), "the shell posted iecb");
}

static void t_ctrld_bytes(void)
{
    unsigned char b[8];

    setup(5);
    CHECK(publish("abc", 3, OTTY_CTRLD) == 0, "publish abc then Ctrl-D");
    CHECK(ottf_read(0, b, sizeof b) == 3 && memcmp(b, "abc", 3) == 0, "abc without a newline");
    CHECK(ottf_read(0, b, sizeof b) == 1 && b[0] == 0x15, "then the newline");
    CHECK(publish("de\x15", 3, 0) == 0, "a plain line");
    CHECK(ottf_read(0, b, 1) == 1 && b[0] == 'd', "one byte at a time");
    CHECK(ottf_read(0, b, 8) == 2 && b[0] == 'e' && b[1] == 0x15, "the rest");
}

static void t_escape_alone(void)
{
    unsigned char b[8];

    setup(5);
    CHECK(publish("", 0, OTTY_NONL) == 0, "the escape alone: no bytes, no Ctrl-D");
    g_st.peer = pub_line;
    CHECK(ottf_read(0, b, sizeof b) == 2, "delivers nothing; the read takes the next line");
}

static void t_not_accepted(void)
{
    setup(5);
    CHECK(publish("", 0, OTTY_CTRLD) == 0, "a zero-byte record");
    CHECK(publish("zz\x15", 3, 0) == EBUSY, "a second line is NOT ACCEPTED");
    CHECK(g_s.len == 0 && g_s.sflags == OTTY_CTRLD, "the record is not overwritten");
    CHECK(ott_publish(&g_s, (const unsigned char *)"x", OTTY_SLOT + 1, 0, &OPS) == EINVAL, "too long");
}

static void t_discard(void)
{
    unsigned char b[8];

    setup(5);
    CHECK(publish("", 0, OTTY_CTRLD) == 0, "typeahead for generation 5");
    CHECK(ott_newgen(&g_s, 6, &OPS) == EBUSY, "no new generation while it is FULL");
    CHECK(ott_endgen(&g_s, &OPS) == 1, "discarded at its generation's end");
    CHECK(g_s.gen == 0 && g_s.sstate == OTTY_EMPTY, "gen 0, EMPTY");
    CHECK(publish("q", 1, 0) == ESRCH, "no foreground generation: nothing published");
    CHECK(ott_newgen(&g_s, 6, &OPS) == 0, "the next job");
    ott_ainit(&g_a[0], &g_s, 9, 6, &g_ring[0], 1);
    ottf_reset();
    ottf_env(&g_env);
    g_st.peer = pub_line;
    CHECK(ottf_read(0, b, sizeof b) == 2 && b[0] == 'x', "the next job reads its own line only");
    CHECK(ott_endgen(&g_s, &OPS) == 0, "nothing to discard");
}

static void t_stale_gen(void)
{
    unsigned char b[4];
    unsigned len, fl;

    setup(5);
    ott_endgen(&g_s, &OPS);              /* the job ended while its reader lives on */
    CHECK(ott_read(&g_a[0], b, &len, &fl, &OPS) == EIO, "an old generation's read: EIO");
    CHECK(g_st.waits == 0, "without a WAIT");
}

/* ---- interrupt (F1) */

static void t_interrupt(void)
{
    unsigned char b[8];

    setup(5);
    CHECK(ott_intr(&g_a[0], &OPS) == 1, "interrupt set");
    CHECK(ott_intr(&g_a[0], &OPS) == 0, "already set");
    CHECK(ottf_write(1, "a", 1) == -EINTR, "the next write: EINTR");
    CHECK(ottf_write(1, "a", 1) == 1, "once");
    CHECK(ott_intr(&g_a[0], &OPS) == 1, "again");
    CHECK(ottf_read(0, b, 8) == -EINTR, "the next read: EINTR");
    CHECK(g_a[0].intr == 0, "cleared by its own I/O");
    CHECK(g_a[1].intr == 0 && g_a[2].intr == 0, "other processes untouched");
    CHECK(ott_check(&g_a[2], 0, &OPS) == 0, "a background process has none");
}

static void intr_reader(void *arg)
{
    (void)arg;
    ott_intr(&g_a[0], &OPS);
}

static void t_interrupt_wakes_reader(void)
{
    unsigned char b[8];

    setup(5);
    g_st.peer = intr_reader;
    CHECK(ottf_read(0, b, 8) == -EINTR, "a waiting reader gets EINTR");
    CHECK(g_st.hangs == 0 && was_posted(&g_s.iecb), "woken through iecb");
    CHECK(g_s.rwait == 0, "no longer waiting");
}

/* ---- output rings */

static unsigned char g_big[9000];

static void t_fd_order(void)
{
    unsigned char b[16];

    setup(5);
    CHECK(ottf_write(1, "a", 1) == 1 && ottf_write(2, "b", 1) == 1 && ottf_write(1, "c", 1) == 1,
          "fd 1, fd 2, fd 1");
    CHECK(ott_drain(&g_ring[0], b, sizeof b, &OPS) == 3 && memcmp(b, "abc", 3) == 0,
          "one ring, program order");
    CHECK(ott_drain(&g_ring[0], b, sizeof b, &OPS) == 0, "empty");
    CHECK(g_st.waits == 0, "the shell never waits");
}

static void drain1000(void *arg)
{
    unsigned char b[1000];

    (void)arg;
    CHECK(ott_drain(&g_ring[0], b, sizeof b, &OPS) == 1000, "the shell drains 1000");
}

static void t_full_ring(void)
{
    unsigned char b[5000];

    setup(5);
    g_st.peer = drain1000;
    CHECK(ottf_write(1, g_big, 5000) == 5000, "5000 bytes into a 4096-byte ring");
    CHECK(g_st.waits == 1 && g_st.hangs == 0, "blocked once, until the drain");
    CHECK(was_posted(&g_ring[0].wecb), "the drain posted the writer");
    CHECK(ott_drain(&g_ring[0], b, sizeof b, &OPS) == 4000, "the rest");
}

static void t_concurrent(void)
{
    unsigned char b[64];
    int i;

    setup(5);
    for (i = 0; i < 10; i++) {
        CHECK(ott_write(&g_a[1], "F", 1, &OPS) == 1, "foreground");
        CHECK(ott_write(&g_a[2], "B", 1, &OPS) == 1, "background");
        if (i == 4) {
            CHECK(ott_drain(&g_ring[1], b, 3, &OPS) == 3, "partial drain");
            CHECK(ott_drain(&g_ring[2], b, 64, &OPS) == 5, "drain");
        }
    }
    CHECK(ott_drain(&g_ring[1], b, 64, &OPS) == 7 && memcmp(b, "FFFFFFF", 7) == 0, "foreground ring intact");
    CHECK(ott_drain(&g_ring[2], b, 64, &OPS) == 5 && memcmp(b, "BBBBB", 5) == 0, "background ring intact");
}

static void t_close(void)
{
    setup(5);
    CHECK(ottf_close(1) == 0, "close fd 1");
    CHECK(!(g_ring[0].flags & OSP_WCLOSED), "fd 2 still writes");
    CHECK(ottf_write(2, "z", 1) == 1, "fd 2 writes");
    CHECK(ottf_close(2) == 0, "close fd 2");
    CHECK((g_ring[0].flags & OSP_WCLOSED) && osp_done(&g_ring[0], OSP_WRITE, &OPS), "the last closes the write end");
    CHECK(ottf_write(1, "a", 1) == -EBADF, "closed");
    CHECK(ottf_close(1) == EBADF, "twice");
    CHECK(g_st.posts == 0, "nobody posted: the shell never waits on recb");
}

static void t_reader_rules(void)
{
    unsigned char b[4];

    setup(5);
    osp_maptty(&g_map, 0, &g_a[1]);     /* fd 0 of a process without the reader bit */
    osp_maptty(&g_map, 1, &g_a[1]);
    osp_maptty(&g_map, 2, &g_a[1]);
    ottf_reset();
    ottf_env(&g_env);
    CHECK(ottf_read(0, b, 4) == -EBADF && !ottf_is(0), "no TTY fd 0 without the reader bit");
    CHECK(ottf_is(1), "its output fds are TTY");
    osp_mapinit(&g_map);
    osp_mapnull(&g_map);                /* a background child: NULL fd 0 */
    osp_maptty(&g_map, 1, &g_a[2]);
    osp_maptty(&g_map, 2, &g_a[2]);
    ottf_reset();
    ottf_env(&g_env);
    CHECK(!ottf_is(0) && ottf_is(1) && ottf_is(2), "background: NULL fd 0, TTY fds 1-2");
    osp_maptty(&g_map, 2, &g_a[1]);     /* a second attachment is not taken */
    ottf_reset();
    ottf_env(&g_env);
    CHECK(ottf_is(1) && !ottf_is(2), "one attachment per child");
    g_mapp = 0;
    ottf_reset();
    ottf_env(&g_env);
    CHECK(!ottf_is(0) && !ottf_is(1), "no map: nothing");
}

/* ---- hangup (R210-7) */

static void hangup_all(void *arg)
{
    int i;

    (void)arg;
    ott_hangup(&g_s, &OPS);
    for (i = 0; i < 3; i++)
        ott_hupw(&g_a[i], &OPS);
}

static void t_hangup_writer(int which)
{
    unsigned char b[64];
    long r;

    setup(5);
    g_st.peer = hangup_all;
    r = ott_write(&g_a[which], g_big, 5000, &OPS);
    CHECK(r == 4096, "%s writer blocked at leave: its partial count (%ld)", which == 2 ? "background" : "output-only", r);
    CHECK(g_st.waits == 1 && g_st.hangs == 0, "woken once");
    CHECK(was_posted(&g_ring[which].wecb), "through its ring");
    CHECK(ott_write(&g_a[which], "x", 1, &OPS) == -EIO, "then EIO");
    CHECK(ott_write(&g_a[which], "x", 1, &OPS) == -EIO, "hangup is never cleared");
    /* reaped: the ring is drained and freed; nothing posts it afterwards */
    while (ott_drain(&g_ring[which], b, sizeof b, &OPS) > 0)
        ;
    g_st.posts = 0;
    ott_hangup(&g_s, &OPS);
    CHECK(g_st.posts == 0, "no POST after the reap");
}

static void intr_writer(void *arg)
{
    (void)arg;
    ott_intr(&g_a[1], &OPS);
}

/* run 20261214T133100Z-7747: an interrupt while the writer blocked with part
** of its buffer copied is one short write, not a short write and then an
** EINTR on the next write. */
static void t_interrupt_partial_write(void)
{
    unsigned char b[64];
    long r;

    setup(5);
    g_st.peer = intr_writer;
    r = ott_write(&g_a[1], g_big, 5000, &OPS);
    CHECK(r == 4096, "interrupted after 4096 bytes: the partial count (%ld)", r);
    CHECK(g_st.waits == 1 && g_st.hangs == 0, "woken once by the interrupt");
    CHECK(g_a[1].intr == 0, "the interrupt was delivered with the partial count");
    g_st.peer = 0;
    while (ott_drain(&g_ring[1], b, sizeof b, &OPS) > 0)
        ;
    CHECK(ott_write(&g_a[1], "x", 1, &OPS) == 1, "the next write is not interrupted again");
}

static void t_hangup_empty_write(void)
{
    setup(5);
    osp_close(&g_ring[0], OSP_READ, &OPS);   /* irrelevant to the order: */
    osp_init(&g_ring[0]);
    g_st.peer = 0;
    ott_hangup(&g_s, &OPS);
    CHECK(ott_write(&g_a[0], "x", 1, &OPS) == -EIO, "hangup before any byte: EIO, nothing copied");
    CHECK(osp_avail(&g_ring[0], &OPS) == 0, "no byte in the ring");
}

static void hup_inject(void *arg)
{
    (void)arg;
    g_s.hangup = 1;                     /* between the writer's clear and its WAIT */
}

static void t_hangup_clear_window(void)
{
    long r;

    setup(5);
    CHECK(ott_write(&g_a[0], g_big, 4096, &OPS) == 4096, "the ring is full");
    g_ring[0].wecb = OSP_ECB_POSTED;    /* an old POST: the clear must store 0 */
    g_st.inject = hup_inject;           /* the hangup lands right after the clear */
    g_st.inject_mem = &g_ring[0].wecb;
    r = ott_write(&g_a[0], "y", 1, &OPS);
    CHECK(g_st.injected, "the hangup came after the writer's clear");
    CHECK(r == -EIO, "the re-check sees the hangup (%ld)", r);
    CHECK(g_st.waits == 0, "and does not WAIT");
}

static void hup_reader(void *arg)
{
    (void)arg;
    ott_hangup(&g_s, &OPS);
}

static void t_hangup_reader(void)
{
    unsigned char b[8];

    setup(5);
    g_st.peer = hup_reader;
    CHECK(ottf_read(0, b, 8) == -EIO, "a blocked reader gets EIO");
    CHECK(g_st.hangs == 0 && was_posted(&g_s.iecb), "woken through iecb");
}

static void t_reader_clear_window(void)
{
    unsigned char b[8];

    setup(5);
    g_s.iecb = OSP_ECB_POSTED;
    g_st.inject = hup_inject;           /* hangup right after the reader's clear */
    g_st.inject_mem = &g_s.iecb;
    CHECK(ottf_read(0, b, 8) == -EIO, "the reader's re-check sees the hangup");
    CHECK(g_st.injected && g_st.waits == 0, "after its clear, without a WAIT");
}

/* ---- forced end: no POST to a DETACHed task (OSE-204 H-P1) */

static void t_forced(void)
{
    unsigned char b[64];

    setup(5);
    CHECK(ott_write(&g_a[0], g_big, 4096, &OPS) == 4096, "full");
    g_ring[0].wecb = OSP_ECB_WAIT | 0x00ABCDEFU;   /* its writer was in WAIT */
    g_s.iecb = OSP_ECB_WAIT | 0x00ABCDEFU;         /* and it was the reader */
    ott_force(&g_a[0], &OPS);
    CHECK(g_ring[0].flags & OSP_FORCED, "its ring FORCED");
    CHECK(g_s.rforced == 1 && (g_a[0].flags & OTTY_AFORCED), "the reader marked");
    while (ott_drain(&g_ring[0], b, sizeof b, &OPS) > 0)
        ;
    ott_intr(&g_a[0], &OPS);
    ott_hangup(&g_s, &OPS);
    CHECK(publish("a", 1, 0) == 0, "a record");
    CHECK(g_st.posts == 0, "drain, interrupt, hangup and publish post nothing");
    CHECK(ott_endgen(&g_s, &OPS) == 1, "the record is discarded at the end");
    CHECK(ott_newgen(&g_s, 6, &OPS) == 0 && g_s.rforced == 0 && g_s.iecb == 0, "the next job starts clean");
}

/* ---- osp_wrabt with abort 0 is osp_write */

static int never(void *ctx)
{
    (void)ctx;
    return 0;
}

static void t_wrabt(void)
{
    OSE_PIPE p;
    unsigned char b[16];

    reset();
    osp_init(&p);
    CHECK(osp_wrabt(&p, "abc", 3, &OPS, 0, 0) == 3, "abort 0");
    CHECK(osp_wrabt(&p, "de", 2, &OPS, never, 0) == 2, "an abort that never fires");
    CHECK(osp_read(&p, b, 16, &OPS) == 5 && memcmp(b, "abcde", 5) == 0, "the bytes");
    CHECK(g_st.waits == 0, "no WAIT");
}

int main(void)
{
    t_map();
    t_ctrld_zero();
    t_ctrld_nonl();
    t_ctrld_bytes();
    t_escape_alone();
    t_not_accepted();
    t_discard();
    t_stale_gen();
    t_interrupt();
    t_interrupt_wakes_reader();
    t_fd_order();
    t_full_ring();
    t_concurrent();
    t_close();
    t_reader_rules();
    t_hangup_writer(1);
    t_hangup_writer(2);
    t_interrupt_partial_write();
    t_hangup_empty_write();
    t_hangup_clear_window();
    t_hangup_reader();
    t_reader_clear_window();
    t_forced();
    t_wrabt();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail != 0;
}
