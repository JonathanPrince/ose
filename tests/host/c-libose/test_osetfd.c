/* test_osetfd.c - OSE-208 host tests: libose terminal descriptors
** (src/libose/osetfd.c) with a scripted TGET, a recording TPUT and a fake
** atexit. Design: docs/research/2026-12-12-libose-terminal-descriptors-
** design.md §2 (reading, D1 table), §3 (writing, TPUT-failure table), §7
** (no map: closed). Compiled with -DOSE_TFD_SEAM (the T-F1 seam).
** Bytes are given as on MVS: X'15' newline, X'4A' the escape character,
** X'84'/X'C4' 'd'/'D'. Test text avoids ASCII 'J' (X'4A').
*/
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "osetfd.h"
#include "osepipe.h"

static int g_ok, g_fail;
#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

#define NL "\x15"
#define ESC "\x4A"
#define LD "\x84"
#define UD "\xC4"

/* ---- the scripted terminal */

typedef struct { int rc; const char *b; int len; } TGET_STEP;
static TGET_STEP g_in[32];
static int g_nin, g_tgets;
static char g_log[64][300];             /* TPUT lines, in order; "<TGET>" marks a TGET */
static int g_loglen[64], g_nlog, g_tputs;
static int g_tput_rc;                   /* RC of every TPUT while nonzero */
static int g_reg_rc, g_regs;
static void (*g_regfn)(void);
static const void *g_map;

static void logline(const void *b, int len)
{
    if (g_nlog < 64) {
        memcpy(g_log[g_nlog], b, (size_t)len);
        g_loglen[g_nlog++] = len;
    }
}

static int t_tget(unsigned char *buf, int max, int *len)
{
    TGET_STEP *s;

    g_tgets++;
    logline("<TGET>", 6);
    if (g_nin == 0) {
        *len = 0;
        return 99;                      /* the script ran out */
    }
    s = &g_in[0];
    *len = s->len > max ? max : s->len;
    memcpy(buf, s->b, (size_t)*len);
    {
        int rc = s->rc;
        memmove(g_in, g_in + 1, sizeof g_in[0] * (size_t)--g_nin);
        return rc;
    }
}

static int t_tput(const unsigned char *buf, int len)
{
    g_tputs++;
    if (g_tput_rc)
        return g_tput_rc;
    logline(buf, len);
    return 0;
}

static int t_reg(void (*fn)(void))
{
    g_regs++;
    if (g_reg_rc == 0)
        g_regfn = fn;
    return g_reg_rc;
}

static const void *t_map(void)
{
    return g_map;
}

static OTFD_ENV g_env = { t_reg, t_map, t_tget, t_tput };
static OSE_FDMAP g_m;

static void push(int rc, const char *b, int len)
{
    g_in[g_nin].rc = rc;
    g_in[g_nin].b = b;
    g_in[g_nin].len = len;
    g_nin++;
}

#define TYPE(s) push(0, s, (int)sizeof(s) - 1)

/* a fresh layer with map m (0: no map) */
static void fresh(const void *m)
{
    otfd_reset();
    otfd_env(&g_env);
    g_map = m;
    g_nin = g_tgets = g_nlog = g_tputs = g_tput_rc = 0;
    g_reg_rc = g_regs = 0;
    g_regfn = 0;
}

static void term_map(void)
{
    osp_mapinit(&g_m);
    fresh(&g_m);
}

static int logis(int i, const char *s, int len)
{
    return i < g_nlog && g_loglen[i] == len && memcmp(g_log[i], s, (size_t)len) == 0;
}
#define LOGIS(i, s) logis(i, s, (int)sizeof(s) - 1)

static int is(const unsigned char *b, long n, const char *s, int len)
{
    return n == len && memcmp(b, s, (size_t)len) == 0;
}
#define IS(b, n, s) is(b, n, s, (int)sizeof(s) - 1)

/* ---- which descriptors are terminal (design §7, R208-4) */

static void t_selection(void)
{
    unsigned char b[10];
    OSE_PIPE p;

    fresh(0);
    CHECK(!otfd_is(0) && !otfd_is(1) && !otfd_is(2), "no map: closed");
    CHECK(otfd_read(0, b, 10) == -EBADF && otfd_write(1, "x" NL, 2) == -EBADF
          && otfd_write(2, "x", 1) == -EBADF && otfd_close(1) == EBADF, "no map: EBADF");
    CHECK(g_tgets == 0 && g_tputs == 0 && g_regs == 0, "no map: no TGET, TPUT or atexit");

    term_map();
    CHECK(otfd_is(0) && otfd_is(1) && otfd_is(2), "OSEFDM01 all TERM");
    CHECK(!otfd_is(3) && !otfd_is(-1), "only 0-2");

    osp_init(&p);
    osp_mapinit(&g_m);
    g_m.ent[0].kind = OSE_FDK_PIPER;
    g_m.ent[0].pipe = &p;
    g_m.ent[1].kind = OSE_FDK_PIPEW;
    g_m.ent[1].pipe = &p;
    fresh(&g_m);
    CHECK(!otfd_is(0) && !otfd_is(1) && otfd_is(2), "pipe ends are not terminal");

    osp_mapinit(&g_m);
    osp_mapnull(&g_m);
    fresh(&g_m);
    CHECK(!otfd_is(0) && otfd_is(1) && otfd_is(2), "OSEFDM02: NULL fd 0 is not terminal");

    osp_mapinit(&g_m);
    g_m.eye[0] = 'X';
    fresh(&g_m);
    CHECK(!otfd_is(0) && !otfd_is(1), "a bad eye is no map");

    term_map();
    CHECK(otfd_read(1, b, 1) == -EBADF && otfd_write(0, "x", 1) == -EBADF, "wrong direction EBADF");
    CHECK(otfd_read(0, b, 0) == 0 && g_tgets == 0, "n 0: no TGET");
}

/* ---- reading (design §2) */

static void t_read(void)
{
    unsigned char b[300];
    static char line255[255], line300[255];
    long n;

    term_map();
    TYPE("abc");
    CHECK(IS(b, otfd_read(0, b, 2), "ab") && g_tgets == 1, "partial read");
    CHECK(IS(b, otfd_read(0, b, 10), "c" NL) && g_tgets == 1, "the rest, no TGET");
    TYPE("");
    CHECK(IS(b, otfd_read(0, b, 10), NL) && g_tgets == 2, "empty line: X'15'");

    memset(line255, 'x', sizeof line255);
    push(0, line255, 255);
    n = otfd_read(0, b, 200);
    CHECK(n == 200, "255-byte line, first 200: %ld", n);
    n = otfd_read(0, b, 100);
    CHECK(n == 56 && b[55] == 0x15 && b[54] == 'x', "the rest and X'15': %ld", n);

    /* H-T2 confirmed: RC 12 with a full buffer, the next TGET continues */
    memset(line300, 'y', sizeof line300);
    push(OTFD_RC_LONG, line300, 255);
    TYPE("zz");
    n = otfd_read(0, b, 300);
    CHECK(n == 255 && b[254] == 'y', "first part without X'15': %ld", n);
    CHECK(IS(b, otfd_read(0, b, 300), "zz" NL) && otfd_lastrc() == OTFD_RC_LONG, "the rest of the line");
    push(OTFD_RC_LONG, "short", 5);
    CHECK(otfd_read(0, b, 300) == -EIO, "RC 12 without a full buffer: EIO");

    push(OTFD_RC_ATTN, "", 0);
    CHECK(otfd_read(0, b, 10) == -EINTR && otfd_lastrc() == 8, "attention: EINTR");
    TYPE("ok");
    CHECK(IS(b, otfd_read(0, b, 10), "ok" NL), "reads again after EINTR");
    push(16, "", 0);
    CHECK(otfd_read(0, b, 10) == -EIO && otfd_lastrc() == 16, "other RC: EIO");

    /* close(0) drops held input; then EBADF */
    TYPE("held");
    CHECK(otfd_read(0, b, 1) == 1, "one byte");
    CHECK(otfd_close(0) == 0 && otfd_read(0, b, 10) == -EBADF && otfd_close(0) == EBADF, "closed");
}

/* ---- D1 (design §2 table; R208-6, R208-7) */

static void t_d1(void)
{
    unsigned char b[50];
    int t;

    term_map();
    TYPE("abc");
    CHECK(IS(b, otfd_read(0, b, 50), "abc" NL), "abc");
    t = g_tgets;
    TYPE("x");
    CHECK(IS(b, otfd_read(0, b, 50), "x" NL) && g_tgets == t + 1, "abc: next read TGETs");

    TYPE(ESC LD);                                       /* ¢d */
    CHECK(otfd_read(0, b, 50) == 0, "cent-d: 0");
    t = g_tgets;
    CHECK(IS(b, otfd_read(0, b, 50), NL) && g_tgets == t, "cent-d: then X'15', no TGET");
    TYPE("n");
    CHECK(IS(b, otfd_read(0, b, 50), "n" NL) && g_tgets == t + 1, "then a TGET");

    TYPE(ESC LD ESC);                                   /* ¢d¢ */
    CHECK(otfd_read(0, b, 50) == 0, "cent-d-cent: 0");
    t = g_tgets;
    TYPE("n");
    CHECK(IS(b, otfd_read(0, b, 50), "n" NL) && g_tgets == t + 1, "cent-d-cent: next read TGETs");

    TYPE("abc" ESC LD);                                 /* abc¢d */
    CHECK(IS(b, otfd_read(0, b, 50), "abc"), "abc-cent-d: abc");
    t = g_tgets;
    CHECK(IS(b, otfd_read(0, b, 50), NL) && g_tgets == t, "abc-cent-d: then X'15', no TGET");

    TYPE("abc" ESC LD ESC);                             /* abc¢d¢ */
    CHECK(IS(b, otfd_read(0, b, 50), "abc"), "abc-cent-d-cent: abc");
    t = g_tgets;
    TYPE("n");
    CHECK(IS(b, otfd_read(0, b, 50), "n" NL) && g_tgets == t + 1, "abc-cent-d-cent: next read TGETs");

    TYPE("abc" ESC);                                    /* abc¢ */
    CHECK(IS(b, otfd_read(0, b, 50), "abc"), "abc-cent: abc, no X'15'");
    t = g_tgets;
    TYPE("n");
    CHECK(IS(b, otfd_read(0, b, 50), "n" NL) && g_tgets == t + 1, "abc-cent: next read TGETs");

    TYPE(ESC UD);                                       /* ¢D */
    CHECK(otfd_read(0, b, 50) == 0 && IS(b, otfd_read(0, b, 50), NL), "cent-D as cent-d");
    TYPE(ESC UD ESC);
    CHECK(otfd_read(0, b, 50) == 0, "cent-D-cent: 0");
    t = g_tgets;
    TYPE("n");
    CHECK(IS(b, otfd_read(0, b, 50), "n" NL) && g_tgets == t + 1, "cent-D-cent: next read TGETs");

    TYPE("abc" ESC LD);
    CHECK(IS(b, otfd_read(0, b, 2), "ab") && IS(b, otfd_read(0, b, 2), "c")
          && IS(b, otfd_read(0, b, 2), NL), "abc-cent-d across small reads");

    TYPE(ESC);                                          /* ¢ alone: nothing */
    TYPE("q");
    t = g_tgets;
    CHECK(IS(b, otfd_read(0, b, 50), "q" NL) && g_tgets == t + 2, "cent alone delivers nothing");

    TYPE("a" ESC LD "b");                               /* not at the end */
    CHECK(IS(b, otfd_read(0, b, 50), "a" ESC LD "b" NL), "cent-d inside a line is data");
    TYPE("a" ESC "b");
    CHECK(IS(b, otfd_read(0, b, 50), "a" ESC "b" NL), "cent inside a line is data");
    TYPE(ESC LD ESC ESC);                               /* one level only */
    CHECK(IS(b, otfd_read(0, b, 50), ESC LD ESC), "cent-d-cent-cent: not Ctrl-D");
    TYPE("d" ESC);
    CHECK(IS(b, otfd_read(0, b, 50), "d"), "ASCII d is not EBCDIC d");

    /* the pending newline is discarded by close(0) */
    TYPE(ESC LD);
    CHECK(otfd_read(0, b, 50) == 0, "cent-d: 0");
    CHECK(otfd_close(0) == 0 && otfd_read(0, b, 50) == -EBADF, "close drops the pending newline");
}

/* ---- writing (design §3) */

static void t_write(void)
{
    unsigned char b[10];
    static char big[300];

    term_map();
    CHECK(otfd_write(1, "a" NL "bc" NL, 5) == 5, "two lines");
    CHECK(g_nlog == 2 && LOGIS(0, "a") && LOGIS(1, "bc"), "two TPUTs without X'15'");
    CHECK(g_regs == 1 && g_regfn == otfd_term, "the terminator registered once");
    CHECK(otfd_write(1, NL, 1) == 1 && LOGIS(2, "\x40"), "an empty line is one EBCDIC blank");
    CHECK(otfd_write(1, "pa", 2) == 2 && otfd_write(1, "rt", 2) == 2 && g_nlog == 3, "partial held");
    CHECK(otfd_write(2, "er", 2) == 2 && g_nlog == 3 && g_regs == 1, "fd 2 held");
    TYPE("in");
    CHECK(IS(b, otfd_read(0, b, 10), "in" NL), "read");
    CHECK(LOGIS(3, "part") && LOGIS(4, "er") && LOGIS(5, "<TGET>"), "fd 1, then fd 2, then the TGET");
    CHECK(otfd_write(1, "\x25" NL, 2) == 2 && LOGIS(6, "\x25"), "X'25' is an ordinary byte");

    term_map();
    memset(big, 'k', sizeof big);
    CHECK(otfd_write(1, big, 255) == 255 && g_nlog == 0, "255 held");
    CHECK(otfd_write(1, NL, 1) == 1 && g_nlog == 1 && g_loglen[0] == 255, "255 then X'15': one line");
    CHECK(otfd_write(1, big, 300) == 300 && g_nlog == 2 && g_loglen[1] == 255, "300: 255 sent when byte 256 came");
    CHECK(otfd_close(1) == 0 && g_nlog == 3 && g_loglen[2] == 45, "close sends the 45 left");
    CHECK(otfd_write(1, "x", 1) == -EBADF && otfd_close(1) == EBADF, "fd 1 closed");

    /* the terminator: fd 1, then fd 2 */
    term_map();
    otfd_write(2, "two", 3);
    otfd_write(1, "one", 3);
    CHECK(g_nlog == 0 && g_regfn == otfd_term, "held");
    g_regfn();
    CHECK(g_nlog == 2 && LOGIS(0, "one") && LOGIS(1, "two"), "terminator: fd 1 then fd 2");
    otfd_term();
    CHECK(g_nlog == 2, "nothing twice");

    /* atexit fails: write-through, retried */
    term_map();
    g_reg_rc = -1;
    CHECK(otfd_write(1, "ab", 2) == 2 && g_nlog == 1 && LOGIS(0, "ab"), "write-through");
    CHECK(otfd_write(1, "c" NL "d", 3) == 3 && LOGIS(1, "c") && LOGIS(2, "d"), "whole call through");
    CHECK(g_regs == 2, "registration retried: %d", g_regs);
    g_reg_rc = 0;
    CHECK(otfd_write(1, "e", 1) == 1 && g_nlog == 3 && g_regs == 3, "registered: buffered again");
}

/* ---- TPUT failure (design §3 table; R208-5; seam T-F1) */

static void t_fail(void)
{
    unsigned char b[10];
    static char big[300];

    /* inside write, the first line: -EIO, the rest not consumed, line discarded */
    term_map();
    otfd_write(1, "ab", 2);
    otfd_failput = 1;
    CHECK(otfd_write(1, "c" NL "d" NL, 4) == -EIO, "first line fails: EIO");
    CHECK(g_nlog == 0, "nothing sent after the failure");
    CHECK(otfd_write(1, "z" NL, 2) == 2 && g_nlog == 1 && LOGIS(0, "z"), "the failed line was discarded");
    CHECK(otfd_lastrc() == 99, "RC kept: %d", otfd_lastrc());

    /* a TPUT RC (not the seam) fails the same way */
    term_map();
    CHECK(otfd_write(1, "x" NL, 2) == 2 && g_nlog == 1, "x sent");
    g_tput_rc = 4;
    CHECK(otfd_write(1, "y" NL, 2) == -EIO && otfd_lastrc() == 4, "TPUT RC 4: EIO");
    g_tput_rc = 0;
    /* the partial-write case (a later line of one call) is t_partial */

    /* full buffer fails inside write */
    term_map();
    memset(big, 'k', sizeof big);
    otfd_failput = 1;
    CHECK(otfd_write(1, big, 256) == -EIO, "a full line fails: EIO");
    otfd_failput = 0;

    /* before a read: the read goes on, pending errors on both, reported once */
    term_map();
    otfd_write(1, "p", 1);
    otfd_write(2, "q", 1);
    otfd_failput = 2;
    TYPE("in");
    CHECK(IS(b, otfd_read(0, b, 10), "in" NL) && g_tgets == 1, "the read goes on");
    CHECK(otfd_write(1, "ok" NL, 3) == -EIO && g_nlog == 1, "fd 1: pending EIO, nothing consumed");
    CHECK(otfd_write(1, "ok" NL, 3) == 3 && LOGIS(1, "ok"), "fd 1: cleared");
    CHECK(otfd_write(2, "e" NL, 2) == -EIO && otfd_write(2, "e" NL, 2) == 2, "fd 2: pending EIO once");

    /* close after a pending error, and close whose flush fails */
    term_map();
    otfd_write(1, "p", 1);
    otfd_failput = 1;
    TYPE("in");
    otfd_read(0, b, 10);
    CHECK(otfd_close(1) == EIO && otfd_write(1, "x", 1) == -EBADF, "close: pending EIO, freed");
    otfd_write(2, "zz", 2);
    otfd_failput = 1;
    CHECK(otfd_close(2) == EIO && otfd_close(2) == EBADF, "close: flush fails, EIO, freed");

    /* the terminator: failure not reportable, no crash */
    term_map();
    otfd_write(1, "p", 1);
    otfd_failput = 1;
    otfd_term();
    CHECK(otfd_failput == 0 && g_nlog == 0, "terminator failure absorbed");
}

/* a partial write: the second TPUT of one call fails */
static int g_fail_at;
static int t_tput_nth(const unsigned char *buf, int len)
{
    if (++g_tputs == g_fail_at)
        return 8;
    logline(buf, len);
    return 0;
}

static void t_partial(void)
{
    OTFD_ENV e = g_env;
    long r;

    osp_mapinit(&g_m);
    fresh(&g_m);
    e.tput = t_tput_nth;
    otfd_env(&e);
    g_fail_at = 2;
    r = otfd_write(1, "x" NL "yz" NL "w" NL, 7);
    CHECK(r == 2 && g_nlog == 1 && LOGIS(0, "x"), "POSIX partial write: %ld", r);
    CHECK(otfd_write(1, "w" NL, 2) == 2 && LOGIS(1, "w"), "the rest by the next call");
    osp_mapinit(&g_m);
    fresh(&g_m);
    otfd_env(&e);
    g_fail_at = 2;
    otfd_write(1, "ab", 2);
    r = otfd_write(1, "c" NL "d", 3);
    CHECK(r == 3 && LOGIS(0, "abc"), "carry-over line sent: %ld", r);
    /* the carry-over line itself fails: none of this call's bytes before it */
    osp_mapinit(&g_m);
    fresh(&g_m);
    otfd_env(&e);
    g_fail_at = 1;
    otfd_write(1, "ab", 2);
    CHECK(otfd_write(1, "c" NL "d", 3) == -EIO, "carry-over line fails: EIO");
}

/* ---- the T-B1 trace seam (R208-8): exactly the TPUTs handed to the terminal */

static void t_trace(void)
{
    static char big[301];
    int i;

    term_map();
    otfd_write(1, "x" NL, 2);
    CHECK(otfd_ntrace == 0, "off: nothing recorded");
    otfd_tron = 1;
    otfd_write(1, "L1" NL, 3);
    otfd_write(1, NL, 1);
    memset(big, 'k', 300);
    big[300] = NL[0];
    otfd_write(1, big, 301);
    otfd_write(1, "A\x25" "B" NL, 4);
    otfd_write(2, "E2" NL, 3);
    otfd_failput = 1;
    otfd_write(1, "F" NL, 2);           /* a seam failure never reaches the terminal */
    otfd_tron = 0;
    otfd_write(1, "y" NL, 2);
    CHECK(otfd_ntrace == 6, "six TPUTs recorded: %d", otfd_ntrace);
    CHECK(otfd_trace[0].fd == 1 && otfd_trace[0].len == 2 && memcmp(otfd_trace[0].b, "L1", 2) == 0, "L1");
    CHECK(otfd_trace[1].len == 1 && otfd_trace[1].b[0] == 0x40, "the empty line: one blank");
    CHECK(otfd_trace[2].len == 255 && memcmp(otfd_trace[2].b, big, 255) == 0, "255 bytes: %d", otfd_trace[2].len);
    CHECK(otfd_trace[3].len == 45 && memcmp(otfd_trace[3].b, big, 45) == 0, "then 45: %d", otfd_trace[3].len);
    CHECK(otfd_trace[4].len == 3 && memcmp(otfd_trace[4].b, "A\x25" "B", 3) == 0, "X'25' inside one line");
    CHECK(otfd_trace[5].fd == 2 && otfd_trace[5].len == 2 && memcmp(otfd_trace[5].b, "E2", 2) == 0, "E2 on fd 2");
    for (i = 0; i < 6; i++)             /* every byte, R208-10 */
        CHECK(otfd_trace[i].len == g_loglen[i + 1]
              && memcmp(otfd_trace[i].b, g_log[i + 1], (size_t)g_loglen[i + 1]) == 0,
              "trace %d equals the TPUT log byte for byte", i);
    /* bytes after the eighth are kept: an equal-sum change is seen */
    term_map();
    otfd_tron = 1;
    big[100] = 'j';
    big[200] = 'l';
    otfd_write(1, big, 255);
    otfd_write(1, NL, 1);
    CHECK(otfd_ntrace == 1 && otfd_trace[0].b[100] == 'j' && otfd_trace[0].b[200] == 'l',
          "late bytes recorded");
    big[100] = big[200] = 'k';
    /* full: at most OTFD_NTRACE, no overrun */
    term_map();
    otfd_tron = 1;
    for (i = 0; i < OTFD_NTRACE + 4; i++)
        otfd_write(1, "z" NL, 2);
    CHECK(otfd_ntrace == OTFD_NTRACE, "bounded: %d", otfd_ntrace);
    otfd_reset();
    CHECK(otfd_tron == 0 && otfd_ntrace == 0, "reset clears the trace");
}

int main(void)
{
    setvbuf(stdout, 0, _IONBF, 0);
    t_selection();
    t_read();
    t_d1();
    t_write();
    t_fail();
    t_partial();
    t_trace();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail != 0;
}
