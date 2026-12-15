/* OSE-212 host test: rd_open (src/omvs/omvsredir.c), the target of a
** built-in's output redirection, over a fake file layer that can fail any
** single call. Design note 2026-12-15 §5 (decision A1): whatever fails, the
** old content is in the target or in the backup the result names; RD_EOPEN
** and RD_EBACKUP leave the target unchanged and no backup; RD_OK leaves the
** old content in the target, no backup, and the descriptor at its end.
** Pure C; built by tests/host/test_omvscmd.py. */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "omvsredir.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- the fake file layer */
#define NF 16
#define FSZ 20000
static struct { int used, dir; char name[80]; char data[FSZ]; long len; } g_f[NF];
static struct { int used, file, mode; long pos; } g_d[8];
static int g_calls, g_failat, g_failerr, g_shortat, g_open_fds;
static int g_readmax = 4096;

static int fail_now(void)
{
    ++g_calls;
    return g_calls == g_failat;
}

static int find(const char *p)
{
    int i;

    for (i = 0; i < NF; i++)
        if (g_f[i].used && strcmp(g_f[i].name, p) == 0)
            return i;
    return -1;
}

static int mkfile(const char *p, const char *data, long len, int dir)
{
    int i;

    for (i = 0; i < NF; i++)
        if (!g_f[i].used) {
            g_f[i].used = 1;
            g_f[i].dir = dir;
            strcpy(g_f[i].name, p);
            memcpy(g_f[i].data, data, len);
            g_f[i].len = len;
            return i;
        }
    return -1;
}

static int f_kind(const char *p, long *size)
{
    int i;

    if (fail_now())
        return -g_failerr;
    i = find(p);
    if (i < 0)
        return RD_KIND_NONE;
    *size = g_f[i].len;
    return g_f[i].dir ? RD_KIND_DIR : RD_KIND_FILE;
}

static int f_open(const char *p, int mode)
{
    int i, d;

    if (fail_now())
        return -g_failerr;
    i = find(p);
    if (mode == RD_READ && i < 0)
        return -ENOENT;
    if (mode == RD_EXCL && i >= 0)
        return -EEXIST;
    if (i >= 0 && g_f[i].dir)
        return -EISDIR;
    if (i < 0)
        i = mkfile(p, "", 0, 0);
    if (i < 0)
        return -ENOSPC;
    if (mode == RD_TRUNC)
        g_f[i].len = 0;
    for (d = 0; d < 8; d++)
        if (!g_d[d].used) {
            g_d[d].used = 1;
            g_d[d].file = i;
            g_d[d].mode = mode;
            g_d[d].pos = 0;
            g_open_fds++;
            return d + 3;
        }
    return -EMFILE;
}

static int f_read(int fd, char *buf, int n)
{
    int d = fd - 3, f;
    long left;

    if (fail_now())
        return -g_failerr;
    f = g_d[d].file;
    left = g_f[f].len - g_d[d].pos;
    if (n > g_readmax)
        n = g_readmax;
    if (n > left)
        n = (int)left;
    memcpy(buf, g_f[f].data + g_d[d].pos, n);
    g_d[d].pos += n;
    return n;
}

static int f_write(int fd, const char *buf, int n)
{
    int d = fd - 3, f = g_d[d].file;

    if (fail_now())
        return -g_failerr;
    if (g_calls == g_shortat)
        n = n > 1 ? n / 2 : n;          /* a short write: full disk */
    if (g_d[d].pos + n > FSZ)
        return -ENOSPC;
    memcpy(g_f[f].data + g_d[d].pos, buf, n);
    g_d[d].pos += n;
    if (g_d[d].pos > g_f[f].len)
        g_f[f].len = g_d[d].pos;
    return n;
}

static int f_close(int fd)
{
    int d = fd - 3;

    g_d[d].used = 0;                    /* closed even when it reports an error */
    g_open_fds--;
    if (fail_now())
        return -g_failerr;
    return 0;
}

static int f_unlink(const char *p)
{
    int i;

    if (fail_now())
        return -g_failerr;
    i = find(p);
    if (i < 0)
        return -ENOENT;
    g_f[i].used = 0;
    return 0;
}

static const RD_OPS g_ops = {f_kind, f_open, f_read, f_write, f_close, f_unlink};

static void reset(void)
{
    memset(g_f, 0, sizeof g_f);
    memset(g_d, 0, sizeof g_d);
    g_calls = g_failat = g_shortat = g_open_fds = 0;
    g_failerr = EIO;
    g_readmax = 4096;
}

static int has(const char *p, const char *data, long len)
{
    int i = find(p);

    return i >= 0 && !g_f[i].dir && g_f[i].len == len && memcmp(g_f[i].data, data, len) == 0;
}

static int nfiles(void)
{
    int i, n = 0;

    for (i = 0; i < NF; i++)
        n += g_f[i].used;
    return n;
}

/* ---- tests */
static char g_old[FSZ];
static long g_oldlen;

static void fill_old(long len)
{
    long i;

    for (i = 0; i < len; i++)
        g_old[i] = (char)(i * 7 + 3);   /* binary bytes, X'15' among them */
    g_oldlen = len;
}

static void test_trunc(void)
{
    char bk[100];
    int fd, e, r;

    /* > on a missing file creates it */
    reset();
    r = rd_open(&g_ops, "/f", 0, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && fd >= 3 && has("/f", "", 0) && bk[0] == '\0', "> missing: r %d", r);
    /* > on a file truncates it */
    reset();
    mkfile("/f", "old", 3, 0);
    r = rd_open(&g_ops, "/f", 0, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", "", 0), "> existing: r %d", r);
    /* > and >> on a directory: EISDIR, nothing touched */
    reset();
    mkfile("/d", "", 0, 1);
    r = rd_open(&g_ops, "/d", 0, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == EISDIR && fd == -1, "> dir: r %d e %d", r, e);
    r = rd_open(&g_ops, "/d", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == EISDIR && fd == -1 && nfiles() == 1, ">> dir: r %d e %d", r, e);
    /* the stat fails: its errno, no open */
    reset();
    g_failat = 1;
    g_failerr = ENOTDIR;
    r = rd_open(&g_ops, "/x/f", 0, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == ENOTDIR && fd == -1 && nfiles() == 0, "> stat fails: r %d", r);
    /* the open fails */
    reset();
    g_failat = 2;
    g_failerr = EACCES;
    r = rd_open(&g_ops, "/f", 0, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == EACCES && fd == -1, "> open fails: r %d", r);
}

static void test_append_ok(void)
{
    char bk[100];
    int fd, e, r, w;

    /* >> on a missing or empty file: a plain create, no backup */
    reset();
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", "", 0) && nfiles() == 1 && g_calls == 2, ">> missing: r %d calls %d", r, g_calls);
    reset();
    mkfile("/f", "", 0, 0);
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && nfiles() == 1 && g_calls == 2, ">> empty: r %d calls %d", r, g_calls);
    /* >> on content: old content back, no backup, fd at the end */
    reset();
    fill_old(10000);                    /* more than two copy buffers */
    mkfile("/f", g_old, g_oldlen, 0);
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", g_old, g_oldlen) && nfiles() == 1 && bk[0] == '\0', ">> content: r %d", r);
    CHECK(g_open_fds == 1, ">> content: %d descriptors open, want 1", g_open_fds);
    w = f_write(fd, "NEW", 3);
    memcpy(g_old + g_oldlen, "NEW", 3);
    CHECK(w == 3 && has("/f", g_old, g_oldlen + 3), ">> content: a write goes to the end");
    /* short reads do not matter */
    reset();
    fill_old(777);
    mkfile("/f", g_old, g_oldlen, 0);
    g_readmax = 100;
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", g_old, g_oldlen) && nfiles() == 1, ">> short reads: r %d", r);
    /* backup names taken: the next one; all ten taken: EBACKUP, f unchanged */
    reset();
    fill_old(50);
    mkfile("/f", g_old, g_oldlen, 0);
    mkfile("/f.ose0", "x", 1, 0);
    mkfile("/f.ose1", "y", 1, 0);
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", g_old, g_oldlen) && has("/f.ose0", "x", 1) && has("/f.ose1", "y", 1)
          && nfiles() == 3, ">> names taken: r %d", r);
    reset();
    fill_old(50);
    mkfile("/f", g_old, g_oldlen, 0);
    {
        char n[40];
        int i;
        for (i = 0; i < RD_BACKUPS; i++) {
            sprintf(n, "/f.ose%d", i);
            mkfile(n, "z", 1, 0);
        }
    }
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    CHECK(r == RD_EBACKUP && e == EEXIST && fd == -1 && has("/f", g_old, g_oldlen) && nfiles() == 11
          && bk[0] == '\0', ">> all names taken: r %d e %d", r, e);
    /* a path too long for a backup name */
    reset();
    mkfile("/abcdefgh", "q", 1, 0);
    r = rd_open(&g_ops, "/abcdefgh", 1, bk, 14, &fd, &e);
    CHECK(r == RD_EBACKUP && e == ENAMETOOLONG && has("/abcdefgh", "q", 1) && nfiles() == 1, ">> long name: r %d", r);
}

/* Fail every call of a >> in turn (each with an error, then each write as a
** short write) and check the invariant after each. */
static void test_append_every_failure(void)
{
    char bk[100];
    int fd, e, r, n, total, shortw;

    reset();
    fill_old(9000);
    mkfile("/f", g_old, g_oldlen, 0);
    r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
    total = g_calls;
    CHECK(r == RD_OK && total > 10, ">> baseline: r %d, %d calls", r, total);
    for (shortw = 0; shortw < 2; shortw++)
        for (n = 1; n <= total; n++) {
            reset();
            mkfile("/f", g_old, g_oldlen, 0);
            if (shortw)
                g_shortat = n;
            else
                g_failat = n;
            r = rd_open(&g_ops, "/f", 1, bk, sizeof bk, &fd, &e);
            if (r == RD_OK) {
                CHECK(has("/f", g_old, g_oldlen) && nfiles() == 1 && fd >= 3 && g_open_fds == 1,
                      ">> call %d (%s): OK but content, files %d or descriptors %d wrong", n,
                      shortw ? "short" : "fail", nfiles(), g_open_fds);
            } else if (r == RD_EOPEN || r == RD_EBACKUP) {
                CHECK(has("/f", g_old, g_oldlen) && nfiles() == 1 && fd == -1 && bk[0] == '\0' && e != 0,
                      ">> call %d (%s): r %d but target changed or backup left (%d files)", n,
                      shortw ? "short" : "fail", r, nfiles());
            } else if (r == RD_EREWRITE) {
                CHECK(bk[0] != '\0' && has(bk, g_old, g_oldlen) && fd == -1 && e != 0,
                      ">> call %d (%s): EREWRITE but backup [%s] does not hold the old content", n,
                      shortw ? "short" : "fail", bk);
            } else if (r == RD_EUNLINK) {
                CHECK(has("/f", g_old, g_oldlen) && bk[0] != '\0' && fd >= 3 && e != 0,
                      ">> call %d (%s): EUNLINK but target wrong", n, shortw ? "short" : "fail");
            } else {
                CHECK(0, ">> call %d: unknown result %d", n, r);
            }
            if (r != RD_OK && r != RD_EUNLINK)
                CHECK(g_open_fds == 0, ">> call %d (%s): r %d leaves %d descriptors open", n,
                      shortw ? "short" : "fail", r, g_open_fds);
        }
}

int main(void)
{
    test_trunc();
    test_append_ok();
    test_append_every_failure();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
