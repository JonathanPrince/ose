/* OSE-211 host tests: the stream utilities cat, wc and head with scripted
** descriptor calls (design note docs/research/2026-12-14-stream-only-
** utilities-design.md §8.1). Compiled with -DUT_HOST_TEST together with
** src/utils/{lib/utlib.c,cat/cat.c,wc/wc.c,head/head.c} and musl getopt.c
** from the pinned cache. Data are bytes; the newline is X'15' as on MVS.
** Prints one line per failed check and "SUMMARY <checks> <failures>". */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "utlib.h"

static int g_checks, g_fails;

#define CHECK(cond, what) do { g_checks++; if (!(cond)) { g_fails++; \
    printf("FAIL %s:%d %s\n", __FILE__, __LINE__, what); } } while (0)

/* ---- the scripted descriptors ---- */
#define MAXOPS 64
typedef struct { int kind; const unsigned char *data; size_t len; int err; } OP;
enum { OP_DATA, OP_ERR };          /* reads */
enum { W_FULL, W_SHORT, W_ERR };   /* writes */

static OP      g_rd[MAXOPS];
static int     g_nrd, g_ird, g_reads;
static OP      g_wr[MAXOPS];       /* fd 1 only; then W_FULL */
static int     g_nwr, g_iwr, g_writes1;
static unsigned char g_out[1 << 20];
static size_t  g_nout;
static char    g_err[4096];
static size_t  g_nerr;
static int     g_tty1, g_closerr, g_closes;
static size_t  g_chunk;            /* reads return at most this many bytes */
static size_t  g_rdpos;            /* offset into the current read op */

static void reset(void)
{
    g_nrd = g_ird = g_reads = g_nwr = g_iwr = g_writes1 = 0;
    g_nout = g_nerr = 0;
    g_tty1 = g_closerr = g_closes = 0;
    g_chunk = (size_t)-1;
    g_rdpos = 0;
    memset(g_err, 0, sizeof g_err);
}

static void rd_data(const void *b, size_t n)
{
    g_rd[g_nrd].kind = OP_DATA; g_rd[g_nrd].data = b; g_rd[g_nrd].len = n; g_nrd++;
}

static void rd_err(int e)
{
    g_rd[g_nrd].kind = OP_ERR; g_rd[g_nrd].err = e; g_nrd++;
}

static void wr_op(int kind, size_t len, int e)
{
    g_wr[g_nwr].kind = kind; g_wr[g_nwr].len = len; g_wr[g_nwr].err = e; g_nwr++;
}

ssize_t ut_t_read(int fd, void *buf, size_t n)
{
    OP *o;
    size_t k;

    g_reads++;
    if (fd != 0 || g_ird >= g_nrd)
        return 0;
    o = &g_rd[g_ird];
    if (o->kind == OP_ERR) {
        g_ird++;
        errno = o->err;
        return -1;
    }
    k = o->len - g_rdpos;
    if (k > n) k = n;
    if (k > g_chunk) k = g_chunk;
    memcpy(buf, o->data + g_rdpos, k);
    g_rdpos += k;
    if (g_rdpos >= o->len) { g_ird++; g_rdpos = 0; }
    return (ssize_t)k;
}

ssize_t ut_t_write(int fd, const void *buf, size_t n)
{
    OP *o;
    size_t k = n;

    if (fd == 2) {
        if (g_nerr + n < sizeof g_err) { memcpy(g_err + g_nerr, buf, n); g_nerr += n; }
        return (ssize_t)n;
    }
    if (fd != 1)
        { errno = EBADF; return -1; }
    g_writes1++;
    if (g_iwr < g_nwr) {
        o = &g_wr[g_iwr++];
        if (o->kind == W_ERR) { errno = o->err; return -1; }
        if (o->kind == W_SHORT && o->len < n) k = o->len;
    }
    if (g_nout + k <= sizeof g_out) { memcpy(g_out + g_nout, buf, k); g_nout += k; }
    return (ssize_t)k;
}

int ut_t_close(int fd)
{
    if (fd == 1) g_closes++;
    if (fd == 1 && g_closerr) { errno = EIO; return -1; }
    return 0;
}

int ut_t_isatty(int fd)
{
    return fd == 1 && g_tty1;
}

const char *ut_t_strerror(int e)
{
    return e == EIO ? "I/O error" : e == EPIPE ? "broken pipe" : "error";
}

/* ---- running a utility ---- */
typedef int (*MAINF)(int, char **);

static int run(MAINF f, const char *a0, const char *a1, const char *a2, const char *a3)
{
    char *argv[6];
    int argc = 0;
    static char w[5][64];
    const char *in[4];
    int i;

    in[0] = a0; in[1] = a1; in[2] = a2; in[3] = a3;
    for (i = 0; i < 4 && in[i]; i++) {
        strncpy(w[i], in[i], sizeof w[i] - 1);
        w[i][sizeof w[i] - 1] = 0;
        argv[argc++] = w[i];
    }
    argv[argc] = 0;
    return f(argc, argv);
}

/* the fd 2 text with X'15' shown as '|' */
static const char *errtext(void)
{
    static char t[4096];
    size_t i;
    for (i = 0; i < g_nerr && i < sizeof t - 1; i++)
        t[i] = g_err[i] == (char)UT_NL ? '|' : g_err[i];
    t[i] = 0;
    return t;
}

static int out_is(const char *s)
{
    size_t n = strlen(s), i;
    if (n != g_nout) return 0;
    for (i = 0; i < n; i++)
        if ((s[i] == '|' ? (unsigned char)UT_NL : (unsigned char)s[i]) != g_out[i]) return 0;
    return 1;
}

/* ---- cat ---- */
static void test_cat(void)
{
    static unsigned char all[256];
    int i, st;

    for (i = 0; i < 256; i++) all[i] = (unsigned char)i;
    reset(); rd_data(all, 256); g_chunk = 100;
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 0, "cat: status 0");
    CHECK(g_nout == 256 && memcmp(g_out, all, 256) == 0, "cat: all 256 byte values unchanged");
    CHECK(g_nerr == 0, "cat: nothing on fd 2");
    CHECK(g_closes == 1, "cat: close(1) once");

    reset(); rd_data("ab", 2);
    st = run(ut_ctmai, "cat", "-u", 0, 0);
    CHECK(st == 0 && out_is("ab"), "cat -u: copies");

    reset(); rd_data("ab", 2);
    st = run(ut_ctmai, "cat", "-", "-", 0);
    /* first '-' reads "ab" then EOF; the second reads EOF again */
    CHECK(st == 0 && out_is("ab") && g_reads == 3, "cat - -: two passes over fd 0");

    reset(); rd_data("ab", 2);
    st = run(ut_ctmai, "cat", "--", "-", 0);
    CHECK(st == 0 && out_is("ab"), "cat -- -: reads fd 0");

    reset();
    st = run(ut_ctmai, "cat", "x", 0, 0);
    CHECK(st == 1 && g_reads == 0 && g_nout == 0, "cat x: status 1, nothing read");
    CHECK(strcmp(errtext(), "cat: x: file operands are not supported yet|") == 0, errtext());

    reset();
    st = run(ut_ctmai, "cat", "-x", 0, 0);
    CHECK(st == 2 && g_reads == 0, "cat -x: status 2");
    CHECK(strcmp(errtext(), "cat: invalid option -- 'x'|usage: cat [-u] [-]...|") == 0, errtext());

    reset();
    st = run(ut_ctmai, "cat", "-uv", 0, 0);
    CHECK(st == 2 && strstr(errtext(), "invalid option -- 'v'") != 0, "cat -uv: z/OS -v refused");

    reset();
    st = run(ut_ctmai, "cat", "-W", "filecodeset=x", 0);
    CHECK(st == 2 && strstr(errtext(), "invalid option -- 'W'") != 0, "cat -W: refused");
}

/* ---- the I/O policy (design §4.3) ---- */
static void test_io_policy(void)
{
    int st;

    reset(); rd_err(EINTR);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 130 && g_nerr == 0 && g_writes1 == 0, "read EINTR: 130, silent");

    reset(); rd_data("abcdef", 6); wr_op(W_ERR, 0, EINTR);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 130 && g_nerr == 0 && g_writes1 == 1 && g_reads == 1, "write EINTR: 130, no further calls");

    reset(); rd_data("abcdef", 6); g_tty1 = 1; wr_op(W_SHORT, 2, 0);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 130 && g_nerr == 0 && g_writes1 == 1, "short tty write: 130 at once");

    reset(); rd_data("abcdef", 6); wr_op(W_SHORT, 2, 0); wr_op(W_ERR, 0, EPIPE);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 141 && g_nerr == 0 && g_writes1 == 2 && g_nout == 2, "short pipe write then EPIPE: 141, silent");

    reset(); rd_data("abcdef", 6); wr_op(W_SHORT, 2, 0);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 0 && out_is("abcdef") && g_writes1 == 2, "short pipe write is retried");

    reset(); rd_data("ab", 2); g_closerr = 1;
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 1 && strcmp(errtext(), "cat: write error: I/O error|") == 0, "failed close(1): status 1 and message");

    reset(); rd_data("ab", 2); wr_op(W_ERR, 0, EPIPE); g_closerr = 1;
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 141 && g_nerr == 0, "EPIPE then failed close: still 141, silent");

    reset(); rd_err(EIO);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 1 && strcmp(errtext(), "cat: read error: I/O error|") == 0, "read EIO: status 1 and message");

    reset(); rd_data("ab", 2); wr_op(W_ERR, 0, EIO);
    st = run(ut_ctmai, "cat", 0, 0, 0);
    CHECK(st == 1 && strcmp(errtext(), "cat: write error: I/O error|") == 0, "write EIO: status 1 and message");
}

/* ---- wc ---- */
static void wc_case(const unsigned char *b, size_t n, size_t chunk, const char *a1, const char *a2,
                    const char *want, const char *what)
{
    int st;
    reset(); if (n) rd_data(b, n); g_chunk = chunk;
    st = run(ut_wcmai, "wc", a1, a2, 0);
    CHECK(st == 0 && out_is(want) && g_nerr == 0, what);
}

static void test_wc(void)
{
    static const unsigned char nl[] = { 0x15 };
    static const unsigned char nofinal[] = { 0xC1, 0xC2, 0x40, 0xC3 };          /* "AB C" */
    static const unsigned char spaces[] = { 0xC1, 0x05, 0x05, 0xC2, 0x0B, 0xC3, 0x0C, 0xC4,
                                            0x0D, 0x0D, 0xC5, 0x15, 0xC6, 0x40, 0x40, 0xC7 };
    static const unsigned char wordbytes[] = { 0x25, 0x40, 0x00, 0x40, 0xC1, 0x25, 0xC2, 0x15 };
    static const unsigned char split[] = { 0xC1, 0xC2, 0xC3, 0xC4, 0x15 };
    static const unsigned char ascii_sp[] = { 0x20, 0x0A, 0x09 };                /* not CP037 space */
    UT_WC s;
    char buf[32];
    int n, st;

    wc_case(0, 0, (size_t)-1, 0, 0, "0 0 0|", "wc: empty input");
    wc_case(nl, 1, (size_t)-1, 0, 0, "1 0 1|", "wc: one X'15'");
    wc_case(nofinal, 4, (size_t)-1, 0, 0, "0 2 4|", "wc: no final X'15'");
    wc_case(spaces, sizeof spaces, (size_t)-1, 0, 0, "1 7 16|", "wc: each of the six space bytes");
    wc_case(wordbytes, sizeof wordbytes, (size_t)-1, 0, 0, "1 3 8|", "wc: X'25' and X'00' are word bytes");
    wc_case(split, sizeof split, 2, "-w", 0, "1|", "wc -w: a word split across reads counts once");
    wc_case(ascii_sp, sizeof ascii_sp, (size_t)-1, 0, 0, "0 1 3|", "wc: ASCII blank/LF/HT are word bytes");
    wc_case(spaces, sizeof spaces, (size_t)-1, "-l", 0, "1|", "wc -l");
    wc_case(spaces, sizeof spaces, (size_t)-1, "-c", 0, "16|", "wc -c");
    wc_case(spaces, sizeof spaces, (size_t)-1, "-m", 0, "16|", "wc -m counts bytes");
    wc_case(spaces, sizeof spaces, (size_t)-1, "-cwl", 0, "1 7 16|", "wc -cwl: POSIX order (U3c)");
    wc_case(spaces, sizeof spaces, (size_t)-1, "-c", "-l", "1 16|", "wc -c -l: lines first");
    wc_case(spaces, sizeof spaces, (size_t)-1, "-wm", 0, "7 16|", "wc -wm");

    reset();
    st = run(ut_wcmai, "wc", "-c", "-m", 0);
    CHECK(st == 2 && g_reads == 0, "wc -c -m: status 2");
    CHECK(strcmp(errtext(), "wc: -c and -m cannot be used together|usage: wc [-c|-m] [-lw]|") == 0, errtext());
    reset();
    st = run(ut_wcmai, "wc", "-q", 0, 0);
    CHECK(st == 2 && strcmp(errtext(), "wc: invalid option -- 'q'|usage: wc [-c|-m] [-lw]|") == 0, errtext());
    reset();
    st = run(ut_wcmai, "wc", "f", 0, 0);
    CHECK(st == 1 && g_reads == 0 && strcmp(errtext(), "wc: f: file operands are not supported yet|") == 0, errtext());

    /* overflow: each counter at INT64_MAX - 3 takes 3 more, not 4 (design §8.1) */
    {
        static const unsigned char l3[] = { 0x15, 0x15, 0x15 }, l4[] = { 0x15, 0x15, 0x15, 0x15 };
        static const unsigned char w3[] = { 0xC1, 0x40, 0xC1, 0x40, 0xC1 };
        static const unsigned char w4[] = { 0xC1, 0x40, 0xC1, 0x40, 0xC1, 0x40, 0xC1 };
        memset(&s, 0, sizeof s); s.lines = INT64_MAX - 3;
        CHECK(ut_wcfed(&s, l3, 3) == 0 && s.lines == INT64_MAX, "lines: +3 accepted");
        memset(&s, 0, sizeof s); s.lines = INT64_MAX - 3;
        CHECK(ut_wcfed(&s, l4, 4) == -1 && s.lines == INT64_MAX - 3 && s.bytes == 0, "lines: +4 refused, unchanged");
        memset(&s, 0, sizeof s); s.words = INT64_MAX - 3;
        CHECK(ut_wcfed(&s, w3, sizeof w3) == 0 && s.words == INT64_MAX, "words: +3 accepted");
        memset(&s, 0, sizeof s); s.words = INT64_MAX - 3;
        CHECK(ut_wcfed(&s, w4, sizeof w4) == -1 && s.words == INT64_MAX - 3, "words: +4 refused");
        memset(&s, 0, sizeof s); s.bytes = INT64_MAX - 3;
        CHECK(ut_wcfed(&s, w3, 3) == 0 && s.bytes == INT64_MAX, "bytes: +3 accepted");
        memset(&s, 0, sizeof s); s.bytes = INT64_MAX - 3;
        CHECK(ut_wcfed(&s, w3, 4) == -1 && s.bytes == INT64_MAX - 3, "bytes: +4 refused");
    }

    /* the decimal formatter */
    n = ut_fmt(buf, 0); buf[n] = 0; CHECK(strcmp(buf, "0") == 0, "fmt 0");
    n = ut_fmt(buf, 9); buf[n] = 0; CHECK(strcmp(buf, "9") == 0, "fmt 9");
    n = ut_fmt(buf, 10); buf[n] = 0; CHECK(strcmp(buf, "10") == 0, "fmt 10");
    n = ut_fmt(buf, 2147483648LL); buf[n] = 0; CHECK(strcmp(buf, "2147483648") == 0, "fmt 2^31");
    n = ut_fmt(buf, 4294967296LL); buf[n] = 0; CHECK(strcmp(buf, "4294967296") == 0, "fmt 2^32");
    n = ut_fmt(buf, INT64_MAX); buf[n] = 0; CHECK(strcmp(buf, "9223372036854775807") == 0, "fmt INT64_MAX");
}

/* the whole wc run stops at overflow with nothing on fd 1: driven through
** the pure counter, since 2^63 bytes cannot be fed (design §4.6) */

/* ---- head ---- */
static void test_head(void)
{
    static const unsigned char three[] = { 0xC1, 0x15, 0xC2, 0x15, 0xC3, 0x15 };
    static const unsigned char twelve[] = { 0xC1, 0x15, 0xC1, 0x15, 0xC1, 0x15, 0xC1, 0x15, 0xC1, 0x15, 0xC1, 0x15,
                                            0xC1, 0x15, 0xC1, 0x15, 0xC1, 0x15, 0xC1, 0x15, 0xC2, 0x15, 0xC3, 0x15 };
    static const unsigned char nofinal[] = { 0xC1, 0x15, 0xC2 };
    static const unsigned char rest[] = { 0xC9, 0x15 };
    static const char *bad[] = { "0", "-1", "+1", "1x", "2147483648", "", "00", 0 };
    int st, i;
    UT_HD h;

    reset(); rd_data(three, 6);
    st = run(ut_hdmai, "head", "-n", "1", 0);
    CHECK(st == 0 && g_nout == 2 && memcmp(g_out, three, 2) == 0, "head -n 1");
    reset(); rd_data(three, 6);
    st = run(ut_hdmai, "head", "-n2", 0, 0);
    CHECK(st == 0 && g_nout == 4, "head -n2 (attached)");
    reset(); rd_data(three, 6);
    st = run(ut_hdmai, "head", "-n", "5", 0);
    CHECK(st == 0 && g_nout == 6, "head -n 5 with 3 lines: all");
    reset(); rd_data(twelve, sizeof twelve);
    st = run(ut_hdmai, "head", 0, 0, 0);
    CHECK(st == 0 && g_nout == 20, "head: default 10 lines");
    reset(); rd_data(nofinal, 3);
    st = run(ut_hdmai, "head", "-n", "2", 0);
    CHECK(st == 0 && g_nout == 3, "head: final line without X'15' counts");
    reset(); rd_data(three, 6);
    st = run(ut_hdmai, "head", "--", 0, 0);
    CHECK(st == 0 && g_nout == 6, "head --");

    /* stops reading after line N: the stub counts reads */
    reset(); rd_data(three, 6); rd_data(rest, 2); g_chunk = 2;
    st = run(ut_hdmai, "head", "-n", "1", 0);
    CHECK(st == 0 && g_nout == 2 && g_reads == 1, "head -n 1: exactly one read, input not drained");
    reset(); rd_data(three, 6); rd_data(rest, 2);
    st = run(ut_hdmai, "head", "-n", "3", 0);
    CHECK(st == 0 && g_nout == 6 && g_reads == 1, "head -n 3: stops at line 3, no further read");

    for (i = 0; bad[i]; i++) {
        reset();
        st = run(ut_hdmai, "head", "-n", bad[i], 0);
        CHECK(st == 2 && g_reads == 0, bad[i]);
        CHECK(strstr(errtext(), "head: invalid number of lines: ") == errtext() &&
              strstr(errtext(), "|usage: head [-n number]|") != 0, errtext());
    }
    reset();
    st = run(ut_hdmai, "head", "-n", 0, 0);
    CHECK(st == 2 && strcmp(errtext(), "head: option requires an argument -- 'n'|usage: head [-n number]|") == 0,
          errtext());
    reset();
    st = run(ut_hdmai, "head", "-5", 0, 0);
    CHECK(st == 2 && strstr(errtext(), "invalid option -- '5'") != 0, "head -5: obsolescent form refused");
    reset();
    st = run(ut_hdmai, "head", "-c", "5", 0);
    CHECK(st == 2 && strstr(errtext(), "invalid option -- 'c'") != 0, "head -c: refused");
    reset();
    st = run(ut_hdmai, "head", "-n", "2147483647", 0);
    CHECK(st == 0, "head -n 2147483647 accepted");

    h.want = 2; h.got = 0;
    CHECK(ut_hdtak(&h, three, 6) == 4 && h.got == 2, "hdtak: two lines");
    h.want = 2; h.got = 0;
    CHECK(ut_hdtak(&h, three, 1) == 1 && h.got == 0, "hdtak: partial line");
}

int main(void)
{
    test_cat();
    test_io_policy();
    test_wc();
    test_head();
    printf("SUMMARY %d %d\n", g_checks, g_fails);
    return g_fails != 0;
}
