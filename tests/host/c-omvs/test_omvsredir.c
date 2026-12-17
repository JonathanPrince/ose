/* OSE-212 host test: rd_open (src/omvs/omvsredir.c), the target of a
** built-in's output redirection, over a fake file layer that can fail any
** single call. Design note 2026-12-15 §5 (decision A1): whatever fails, the
** old content is in the target or in the backup the result names; RD_EOPEN
** and RD_EBACKUP leave the target unchanged and no backup; RD_OK leaves the
** old content in the target, no backup, and the descriptor at its end.
** Pure C; built by tests/host/test_omvscmd.py. */
#include <errno.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
#include "omvsredir.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- the fake file layer */
#define NF 16
#define FSZ 20000
static struct { int used, dir; char name[RD_BKMAX + 8]; char data[FSZ]; long len; } g_f[NF];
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

    if (fd < 3 || fd >= 11 || !g_d[d].used) {
        ++g_calls;
        return -EBADF;                  /* as libose for a descriptor it does not hold */
    }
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

static int g_unknown;                    /* R212-5: the layer cannot say */

static int f_isopen(int fd)
{
    if (g_unknown)
        return -1;
    return fd >= 3 && fd < 11 && g_d[fd - 3].used;
}

/* ---- R212-1, R212-3: an ABEND seam. g_abendat: the call that "ABENDs"
** (a longjmp out of the layer, as the shell's try() would catch it).
** g_after 0: before the call has any effect. g_after 1: after its effect:
** an open has created or truncated the file and holds its descriptor in
** the layer's table but has not returned it (R212-6: libose fills its
** entry before it returns); a write has written; a close has closed; an
** unlink has removed. g_after 2: as 1, but an open has allocated no
** descriptor (the ABEND inside UFSD before libose records one).
** g_inopen: the ABEND was in an open. */
static jmp_buf g_jb;
static int g_abendat, g_after, g_inopen;

#define ABEND_POINT() do { if (!g_after && g_calls + 1 == g_abendat) { g_calls++; longjmp(g_jb, 1); } } while (0)
#define ABEND_AFTER() do { if (g_after && g_calls == g_abendat) longjmp(g_jb, 1); } while (0)

static int a_kind(const char *p, long *size) { int r; ABEND_POINT(); r = f_kind(p, size); ABEND_AFTER(); return r; }
static int a_read(int fd, char *buf, int n) { int r; ABEND_POINT(); r = f_read(fd, buf, n); ABEND_AFTER(); return r; }
static int a_write(int fd, const char *buf, int n) { int r; ABEND_POINT(); r = f_write(fd, buf, n); ABEND_AFTER(); return r; }
static int a_close(int fd) { int r; ABEND_POINT(); r = f_close(fd); ABEND_AFTER(); return r; }
static int a_unlink(const char *p) { int r; ABEND_POINT(); r = f_unlink(p); ABEND_AFTER(); return r; }

static int a_open(const char *p, int mode)
{
    int r;

    if (!g_after && g_calls + 1 == g_abendat)
        g_inopen = 1;
    ABEND_POINT();
    r = f_open(p, mode);
    if (g_after && g_calls == g_abendat) {
        if (r >= 0 && g_after == 2) {   /* the file's effect stays, the descriptor never existed */
            g_d[r - 3].used = 0;
            g_open_fds--;
        }
        g_inopen = 1;
        longjmp(g_jb, 1);
    }
    return r;
}

static const RD_OPS g_ops = {f_kind, f_open, f_read, f_write, f_close, f_unlink, f_isopen};
static const RD_OPS g_aops = {a_kind, a_open, a_read, a_write, a_close, a_unlink, f_isopen};
static RD_STATE g_st;

/* rd_open with a fresh state; bksz 0: the full backup name buffer, else a
** shorter path test is made by the caller's path length */
static int ro(const char *path, int append, int bksz, char *bk, int *fd, int *e)
{
    int r;

    (void)bksz;
    rd_init(&g_st);
    r = rd_open(&g_ops, &g_st, path, append, e);
    *fd = r == RD_OK || r == RD_EUNLINK ? g_st.fd : -1;
    strcpy(bk, g_st.bk);
    return r;
}

static void reset(void)
{
    memset(g_f, 0, sizeof g_f);
    memset(g_d, 0, sizeof g_d);
    g_calls = g_failat = g_shortat = g_open_fds = 0;
    g_abendat = g_after = g_unknown = g_inopen = 0;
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
    r = ro("/f", 0, 0, bk, &fd, &e);
    CHECK(r == RD_OK && fd >= 3 && has("/f", "", 0) && bk[0] == '\0', "> missing: r %d", r);
    /* > on a file truncates it */
    reset();
    mkfile("/f", "old", 3, 0);
    r = ro("/f", 0, 0, bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", "", 0), "> existing: r %d", r);
    /* > and >> on a directory: EISDIR, nothing touched */
    reset();
    mkfile("/d", "", 0, 1);
    r = ro("/d", 0, 0, bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == EISDIR && fd == -1, "> dir: r %d e %d", r, e);
    r = ro("/d", 1, 0, bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == EISDIR && fd == -1 && nfiles() == 1, ">> dir: r %d e %d", r, e);
    /* the stat fails: its errno, no open */
    reset();
    g_failat = 1;
    g_failerr = ENOTDIR;
    r = ro("/x/f", 0, 0, bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == ENOTDIR && fd == -1 && nfiles() == 0, "> stat fails: r %d", r);
    /* the open fails */
    reset();
    g_failat = 2;
    g_failerr = EACCES;
    r = ro("/f", 0, 0, bk, &fd, &e);
    CHECK(r == RD_EOPEN && e == EACCES && fd == -1, "> open fails: r %d", r);
}

static void test_append_ok(void)
{
    char bk[100];
    int fd, e, r, w;

    /* >> on a missing or empty file: a plain create, no backup */
    reset();
    r = ro("/f", 1, 0, bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", "", 0) && nfiles() == 1 && g_calls == 2, ">> missing: r %d calls %d", r, g_calls);
    reset();
    mkfile("/f", "", 0, 0);
    r = ro("/f", 1, 0, bk, &fd, &e);
    CHECK(r == RD_OK && nfiles() == 1 && g_calls == 2, ">> empty: r %d calls %d", r, g_calls);
    /* >> on content: old content back, no backup, fd at the end */
    reset();
    fill_old(10000);                    /* more than two copy buffers */
    mkfile("/f", g_old, g_oldlen, 0);
    r = ro("/f", 1, 0, bk, &fd, &e);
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
    r = ro("/f", 1, 0, bk, &fd, &e);
    CHECK(r == RD_OK && has("/f", g_old, g_oldlen) && nfiles() == 1, ">> short reads: r %d", r);
    /* backup names taken: the next one; all ten taken: EBACKUP, f unchanged */
    reset();
    fill_old(50);
    mkfile("/f", g_old, g_oldlen, 0);
    mkfile("/f.ose0", "x", 1, 0);
    mkfile("/f.ose1", "y", 1, 0);
    r = ro("/f", 1, 0, bk, &fd, &e);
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
    r = ro("/f", 1, 0, bk, &fd, &e);
    CHECK(r == RD_EBACKUP && e == EEXIST && fd == -1 && has("/f", g_old, g_oldlen) && nfiles() == 11
          && bk[0] == '\0', ">> all names taken: r %d e %d", r, e);
    /* a path too long for a backup name */
    reset();
    {
        static char longp[RD_BKMAX];
        memset(longp, 'p', RD_BKMAX - 5);
        longp[0] = '/';
        longp[RD_BKMAX - 5] = '\0';     /* + ".ose0" and the NUL do not fit */
        mkfile(longp, "q", 1, 0);
        r = ro(longp, 1, 0, bk, &fd, &e);
        CHECK(r == RD_EBACKUP && e == ENAMETOOLONG && has(longp, "q", 1) && nfiles() == 1 && g_open_fds == 0,
              ">> long name: r %d e %d", r, e);
    }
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
    r = ro("/f", 1, 0, bk, &fd, &e);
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
            r = ro("/f", 1, 0, bk, &fd, &e);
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

/* R212-1, R212-3, R212-4: the shell's whole redirection as omvscmd.c runs
** it (rd_open, writes through the target, rd_end) with an ABEND at call n,
** before or after its effect. The shell's test (rd_active, which
** cmd_rdactive returns) must ask for the cleanup whatever call ABENDed;
** then rd_abort runs as run_builtin runs it (at most 4 passes, the first
** with its own ABEND if abort_abend). Afterwards every recorded descriptor
** is closed and the old content is in the target or (stage REWRITE) in the
** named backup. The redirection has ended and nothing is open, except
** after an ABEND in an open (R212-6): then it stays active through every
** pass (the shell ends fatally), whether or not that open left a
** descriptor in the table. Returns 1 if an ABEND happened. */
#define NWRITES 3
static int g_nfatal;                    /* lifecycles that end the shell (R212-6) */
static int life(int append, int n, int after, int abort_abend)
{
    int e, r, i, closed, tries;
    volatile int got = 0, left = -1;

    reset();
    mkfile("/f", g_old, g_oldlen, 0);
    rd_init(&g_st);
    g_abendat = n;
    g_after = after;
    if (setjmp(g_jb) == 0) {
        r = rd_open(&g_aops, &g_st, "/f", append, &e);
        if (r == RD_OK || r == RD_EUNLINK) {
            for (i = 0; i < NWRITES; i++)
                a_write(g_st.fd, "zz\n", 3);
            rd_end(&g_aops, &g_st);
        } else
            rd_init(&g_st);
    } else
        got = 1;
    if (!got) {
        CHECK(!rd_active(&g_st) && g_open_fds == 0, "%s no ABEND (n %d): active %d, %d open",
              append ? ">>" : ">", n, rd_active(&g_st), g_open_fds);
        g_abendat = 0;
        return 0;
    }
    CHECK(rd_active(&g_st), "%s ABEND at call %d (%s its effect): the shell's test does not ask for cleanup",
          append ? ">>" : ">", n, after ? "after" : "before");
    g_after = 0;
    g_abendat = abort_abend ? g_calls + 1 : 0;      /* the first close in rd_abort */
    for (tries = 0; rd_active(&g_st) && tries < 4; tries++) {
        if (setjmp(g_jb) == 0)
            left = rd_abort(tries == 0 ? &g_aops : &g_ops, &g_st, &closed);
        g_abendat = 0;
    }
    if (g_inopen) {
        CHECK(rd_active(&g_st) && left >= 1 && g_open_fds == (after == 1 ? 1 : 0),
              "%s ABEND in the open at call %d (%s%s): active %d, %d open, rd_abort %d", append ? ">>" : ">", n,
              after ? "after" : "before", abort_abend ? ", and in rd_abort" : "", rd_active(&g_st), g_open_fds, left);
        g_nfatal++;
    } else
        CHECK(!rd_active(&g_st) && left == 0 && g_open_fds == 0,
              "%s ABEND at call %d (%s%s): active %d, %d open, rd_abort %d", append ? ">>" : ">", n,
              after ? "after" : "before", abort_abend ? ", and in rd_abort" : "", rd_active(&g_st), g_open_fds, left);
    for (i = 0; i < g_st.nchk; i++)
        CHECK(!f_isopen(g_st.chk[i]), "ABEND at call %d: descriptor %d still open", n, g_st.chk[i]);
    if (!append)
        return 1;
    if (g_st.stage == RD_ST_REWRITE) {
        CHECK(g_st.bk[0] && has(g_st.bk, g_old, g_oldlen),
              ">> ABEND at call %d (%s): REWRITE but the backup [%s] is not the old content", n,
              after ? "after" : "before", g_st.bk);
    } else {
        i = find("/f");
        CHECK(i >= 0 && g_f[i].len >= g_oldlen && memcmp(g_f[i].data, g_old, g_oldlen) == 0,
              ">> ABEND at call %d (%s, stage %d): the target does not start with the old content", n,
              after ? "after" : "before", g_st.stage);
        if (g_st.bk[0])
            CHECK((has(g_st.bk, g_old, g_oldlen) || has(g_st.bk, "", 0)) && nfiles() == 2,
                  ">> ABEND at call %d: the reported backup [%s] is wrong", n, g_st.bk);
        else
            CHECK(nfiles() == 1, ">> ABEND at call %d (%s): %d files, a backup is left unreported", n,
                  after ? "after" : "before", nfiles());
    }
    return 1;
}

static void test_abend(void)
{
    int n, after, ab, k, e;

    fill_old(9000);
    for (after = 0; after <= 2; after++)
        for (ab = 0; ab <= 1; ab++) {
            for (n = 1; life(1, n, after, ab); n++)
                ;
            CHECK(n > 20, ">> lifecycle: only %d calls", n);
            for (n = 1; life(0, n, after, ab); n++)
                ;
            CHECK(n > 3, "> lifecycle: only %d calls", n);
        }

    /* the reviewer's two cases by name: the backup's exclusive open creates
    ** .ose0 and ABENDs before it returns; the target's truncate-open (stage
    ** REWRITE) truncates and ABENDs before it returns */
    reset();
    mkfile("/f", g_old, g_oldlen, 0);
    rd_init(&g_st);
    g_after = 1;
    g_abendat = 2;                      /* kind, then the backup's open */
    if (setjmp(g_jb) == 0)
        rd_open(&g_aops, &g_st, "/f", 1, &k);
    g_after = g_abendat = 0;
    CHECK(rd_active(&g_st) && g_st.stage == RD_ST_NONE && find("/f.ose0") >= 0,
          "backup open ABEND: active %d stage %d", rd_active(&g_st), g_st.stage);
    CHECK(rd_abort(&g_ops, &g_st, &k) == 1 && rd_active(&g_st) && strcmp(g_st.bk, "/f.ose0") == 0
          && find("/f.ose0") >= 0 && has("/f", g_old, g_oldlen) && g_st.nleft == 0,
          "backup open ABEND: the shell must end, /f.ose0 reported and kept [%s]", g_st.bk);

    reset();
    mkfile("/f", g_old, g_oldlen, 0);
    rd_init(&g_st);
    rd_open(&g_ops, &g_st, "/f", 1, &k);
    k = g_calls;                        /* the calls of a whole >> */
    f_close(g_st.fd);
    for (n = 1; n <= k; n++) {
        reset();
        mkfile("/f", g_old, g_oldlen, 0);
        rd_init(&g_st);
        g_after = 2;
        g_abendat = n;
        if (setjmp(g_jb) == 0)
            rd_open(&g_aops, &g_st, "/f", 1, &e);
        g_after = g_abendat = 0;
        if (g_st.stage == RD_ST_REWRITE && g_st.fd < 0 && find("/f") >= 0 && g_f[find("/f")].len == 0)
            break;                      /* the truncate-open's ABEND */
        rd_abort(&g_ops, &g_st, &e);
    }
    CHECK(n <= k && rd_active(&g_st), "truncate-open ABEND not reached (n %d) or not active", n);
    CHECK(rd_abort(&g_ops, &g_st, &e) == 1 && rd_active(&g_st) && g_st.stage == RD_ST_REWRITE
          && has(g_st.bk, g_old, g_oldlen),
          "truncate-open ABEND: the shell must end with the old content reported in the backup [%s]", g_st.bk);
    CHECK(g_nfatal > 0, "no lifecycle ended in an open");

    /* R212-6, the reviewer's case: the target's open (">", one call after
    ** kind) has its descriptor in the table and ABENDs before returning it.
    ** Nothing is recorded (nchk 0), yet the redirection never ends. */
    reset();
    rd_init(&g_st);
    g_after = 1;
    g_abendat = 2;
    if (setjmp(g_jb) == 0)
        rd_open(&g_aops, &g_st, "/f", 0, &e);
    g_after = g_abendat = 0;
    for (n = 0; rd_active(&g_st) && n < 4; n++)
        k = rd_abort(&g_ops, &g_st, &e);
    CHECK(rd_active(&g_st) && k == 1 && g_st.nchk == 0 && g_st.nleft == 0 && g_st.opening && g_open_fds == 1,
          "unlearned descriptor: active %d, rd_abort %d, nchk %d, %d open", rd_active(&g_st), k, g_st.nchk, g_open_fds);
    /* an open that fails (returns) is not interrupted */
    reset();
    rd_init(&g_st);
    g_failat = 2;
    CHECK(rd_open(&g_ops, &g_st, "/f", 0, &e) == RD_EOPEN && !g_st.opening, "a failed open: opening %d", g_st.opening);
}

/* R212-4, R212-5: a descriptor the layer cannot account for keeps the
** redirection active through every pass; once known closed, it ends */
static void test_unknown(void)
{
    int closed, tries, left = 0;

    fill_old(9000);
    reset();
    mkfile("/f", g_old, g_oldlen, 0);
    rd_init(&g_st);
    g_abendat = 999;
    rd_open(&g_ops, &g_st, "/f", 1, &closed);
    g_abendat = 0;
    g_unknown = 1;
    for (tries = 0; rd_active(&g_st) && tries < 4; tries++)
        left = rd_abort(&g_ops, &g_st, &closed);
    CHECK(rd_active(&g_st) && left == 1, "unknown state: active %d, %d not proven closed", rd_active(&g_st), left);
    g_unknown = 0;
    left = rd_abort(&g_ops, &g_st, &closed);
    CHECK(!rd_active(&g_st) && left == 0 && g_open_fds == 0, "known again: active %d, left %d, %d open",
          rd_active(&g_st), left, g_open_fds);
}

int main(void)
{
    test_trunc();
    test_append_ok();
    test_append_every_failure();
    test_abend();
    test_unknown();
    /* R212-5: a live descriptor whose path is gone (rm f > f) or whose
    ** UFSD lookup fails is still in libose's table: isatty says ENOTTY */
    CHECK(rd_tty_held(0, ENOTTY) == 1, "ENOTTY: held");
    CHECK(rd_tty_held(0, EBADF) == 0, "EBADF: not held");
    CHECK(rd_tty_held(0, 0) == -1 && rd_tty_held(0, EIO) == -1 && rd_tty_held(0, ENOENT) == -1,
          "anything else: unknown");
    CHECK(rd_tty_held(1, 0) == -1, "a terminal: unknown");
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
