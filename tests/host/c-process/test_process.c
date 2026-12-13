/* OSE-203 host test: the process prototype's pure parts (src/process/):
** argv PARM encoding, environment block builder, CTHREAD binding decision
** and latch, status decoding and the process table. Pure C; built by
** tests/host/test_process.py. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "process.h"
#include "oseenv.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- argv */

/* libc370 @@start.c:212-235 (fcde4e88), the PARM part, on a NUL-terminated
** copy: what the child will see as argv[1..]. */
#define MAXPARMS 50
static int tokenize(char *p, char **argv)
{
    int x = 1;

    while (*p == ' ') p++;
    if (*p) {
        while (x < MAXPARMS) {
            char srch = ' ';
            if (*p == '"') {
                p++;
                srch = '"';
            }
            argv[x++] = p;
            p = strchr(p, srch);
            if (!p) break;
            *p = '\0';
            p++;
            while (*p == ' ') p++;
            if (*p == '\0') break;
        }
    }
    argv[x] = NULL;
    return x;
}

static void argv_round_trip(char *const words[], const char *label)
{
    char text[PR_PARM_MAX + 1], *got[MAXPARMS + 1];
    unsigned len = 99;
    int rc, n, i, want = 0;

    rc = pr_argv_parm(words, text, &len);
    CHECK(rc == 0, "%s: rc %d", label, rc);
    if (rc)
        return;
    text[len] = '\0';
    n = tokenize(text, got);
    while (words[want + 1]) want++;
    CHECK(n - 1 == want, "%s: %d words back, want %d [%s]", label, n - 1, want, text);
    for (i = 1; i < n && i <= want; i++)
        CHECK(strcmp(got[i], words[i]) == 0, "%s: word %d [%s] want [%s]", label, i, got[i], words[i]);
}

static void test_argv(void)
{
    char text[PR_PARM_MAX], *w[60], buf[60][4], big[120];
    unsigned len = 77;
    int i;

    CHECK(pr_argv_parm(0, text, &len) == 0 && len == 0, "null argv");
    { char *a[] = {"hello", 0}; CHECK(pr_argv_parm(a, text, &len) == 0 && len == 0, "argv[0] only"); }
    { char *a[] = {"x", "a", "b c", "", "d\te", 0}; argv_round_trip(a, "mixed"); }
    { char *a[] = {"x", "a", 0}; pr_argv_parm(a, text, &len); CHECK(len == 1 && text[0] == 'a', "one word"); }
    { char *a[] = {"x", "", 0}; pr_argv_parm(a, text, &len); CHECK(len == 2 && memcmp(text, "\"\"", 2) == 0, "empty word quoted"); }
    { char *a[] = {"x", "a\"b", 0}; CHECK(pr_argv_parm(a, text, &len) == EINVAL, "quote is EINVAL"); }
    { char *a[] = {"x", "ok", "\"", 0}; CHECK(pr_argv_parm(a, text, &len) == EINVAL, "lone quote is EINVAL"); }
    /* word count: 49 accepted, 50 refused (R203-3) */
    w[0] = "x";
    for (i = 0; i < 55; i++) {
        sprintf(buf[i], "%c", 'a' + i % 26);
        w[i + 1] = buf[i];
    }
    w[50] = 0;
    CHECK(pr_argv_parm(w, text, &len) == 0 && len == 97, "49 words: len %u", len);
    argv_round_trip(w, "49 words");
    w[50] = buf[49];
    w[51] = 0;
    CHECK(pr_argv_parm(w, text, &len) == E2BIG, "50 one-letter words (99 chars) are E2BIG");
    /* length: exactly 100 accepted, 101 refused */
    memset(big, 'k', sizeof big);
    big[100] = '\0';
    { char *a[] = {"x", big, 0}; CHECK(pr_argv_parm(a, text, &len) == 0 && len == 100, "100 chars"); }
    big[100] = 'k';
    big[101] = '\0';
    { char *a[] = {"x", big, 0}; CHECK(pr_argv_parm(a, text, &len) == E2BIG, "101 chars"); }
    big[98] = '\0';
    { char *a[] = {"x", big, "", 0}; CHECK(pr_argv_parm(a, text, &len) == E2BIG, "98 + blank + quotes = 101"); }
    big[97] = '\0';
    { char *a[] = {"x", big, "", 0}; CHECK(pr_argv_parm(a, text, &len) == 0 && len == 100, "97 + blank + quotes = 100"); }
    big[4] = ' ';
    big[10] = '\0';
    { char *a[] = {"x", big, "z", 0}; argv_round_trip(a, "blank inside"); }
}

/* ---- environment */

typedef struct { int n; char name[70][40]; char value[70][210]; } SEEN;

static int collect(const char *name, const char *value, void *ctx)
{
    SEEN *s = (SEEN *)ctx;
    if (s->n >= 70)
        return 1;
    strcpy(s->name[s->n], name);
    strcpy(s->value[s->n], value);
    s->n++;
    return 0;
}

static unsigned char g_blk[OSE_ENVBLK_MAX + 16];

static int build(char *const envp[], const char *cwd, SEEN *s)
{
    int n = pr_env_build(g_blk, OSE_ENVBLK_MAX, envp, cwd);

    s->n = 0;
    if (n > 0)
        CHECK(ose_envwalk(g_blk, (unsigned)n, collect, s) == s->n, "walk of a built block");
    return n;
}

static void test_env(void)
{
    SEEN s;
    char *many[70], names[70][8], longv[260], longcwd[260], bigv[40][210];
    int i, n;

    CHECK(build(0, 0, &s) == OSE_ENVBLK_HDR && s.n == 0, "null envp, null cwd: empty block");
    { char *e[] = {0}; CHECK(build(e, 0, &s) == OSE_ENVBLK_HDR, "empty envp"); }
    { char *e[] = {"A=1", "B_2=x=y", "_c=", 0};
      n = build(e, 0, &s);
      CHECK(n > 0 && s.n == 3, "three variables: %d %d", n, s.n);
      CHECK(s.n == 3 && strcmp(s.value[1], "x=y") == 0, "value with '=' split at the first");
      CHECK(s.n == 3 && strcmp(s.name[2], "_c") == 0 && s.value[2][0] == '\0', "empty value"); }
    /* EINVAL cases */
    { char *e[] = {"NOEQUALS", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -EINVAL, "no '='"); }
    { char *e[] = {"=v", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -EINVAL, "empty name"); }
    { char *e[] = {"1A=v", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -EINVAL, "digit first"); }
    { char *e[] = {"A-B=v", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -EINVAL, "bad character"); }
    { char *e[] = {"A=1", "B=2", "A=3", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -EINVAL, "duplicate"); }
    { char *e[] = {"ABCDEFGHIJKLMNOPQRSTUVWXYZ012345=v", 0}; CHECK(build(e, 0, &s) > 0, "32-character name"); }
    { char *e[] = {"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456=v", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -EINVAL, "33-character name"); }
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, 0, "rel/dir") == -EINVAL, "relative cwd");
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, 0, "") == -EINVAL, "empty cwd");
    /* E2BIG: value, cwd */
    strcpy(longv, "V=");
    memset(longv + 2, 'v', 200);
    longv[202] = '\0';
    { char *e[] = {longv, 0}; CHECK(build(e, 0, &s) > 0 && strlen(s.value[0]) == 200, "200-character value"); }
    longv[202] = 'v'; longv[203] = '\0';
    { char *e[] = {longv, 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0) == -E2BIG, "201-character value"); }
    longcwd[0] = '/';
    memset(longcwd + 1, 'd', 199);
    longcwd[200] = '\0';
    CHECK(build(0, longcwd, &s) > 0 && s.n == 1 && strlen(s.value[0]) == 200, "200-character cwd");
    longcwd[200] = 'd'; longcwd[201] = '\0';
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, 0, longcwd) == -E2BIG, "201-character cwd");
    /* PWD precedence */
    { char *e[] = {"A=1", "PWD=/old", "B=2", 0};
      n = build(e, "/u/new", &s);
      CHECK(n > 0 && s.n == 3 && strcmp(s.name[1], "PWD") == 0 && strcmp(s.value[1], "/u/new") == 0,
            "cwd replaces PWD in place");
      CHECK(s.n == 3 && strcmp(s.name[2], "B") == 0, "order kept"); }
    { char *e[] = {"A=1", 0};
      build(e, "/u/new", &s);
      CHECK(s.n == 2 && strcmp(s.name[1], "PWD") == 0 && strcmp(s.value[1], "/u/new") == 0, "cwd added at the end"); }
    { char *e[] = {"PWD=/kept", 0};
      build(e, 0, &s);
      CHECK(s.n == 1 && strcmp(s.value[0], "/kept") == 0, "null cwd keeps envp's PWD"); }
    longv[0] = 'P'; longv[1] = 'W'; longv[2] = 'D'; longv[3] = '=';
    { char *e[] = {longv, 0};
      CHECK(build(e, "/x", &s) > 0 && s.n == 1 && strcmp(s.value[0], "/x") == 0, "a long PWD replaced by cwd is not checked"); }
    { char *e[] = {"PWD", 0}; CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, e, "/x") == -EINVAL, "PWD without '=' still EINVAL"); }
    /* count: 64 accepted, 65 refused; with cwd the added PWD counts */
    for (i = 0; i < 70; i++) {
        sprintf(names[i], "V%d=", i);
        many[i] = names[i];
    }
    many[64] = 0;
    CHECK(build(many, 0, &s) > 0 && s.n == 64, "64 variables");
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, many, "/x") == -E2BIG, "64 + added PWD");
    many[64] = names[64];
    many[65] = 0;
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, many, 0) == -E2BIG, "65 variables");
    /* size: 8192 accepted, 8193 refused. Each "Bnn=" + 200 characters + NUL
       is 205 bytes; 16 + 39*205 = 8011, and one more entry fills the rest */
    for (i = 0; i < 40; i++) {
        sprintf(bigv[i], "B%02d=", i);
        memset(bigv[i] + 4, 'z', 200);
        bigv[i][204] = '\0';
        many[i] = bigv[i];
    }
    many[40] = 0;                       /* 16 + 40*205 = 8216: too big */
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, many, 0) == -E2BIG, "40 x 205 bytes");
    many[39] = 0;                       /* 16 + 39*205 = 8011 */
    {   char last[200];
        unsigned room = OSE_ENVBLK_MAX - (16 + 39 * 205);   /* 181 */
        strcpy(last, "L=");
        memset(last + 2, 'q', room - 3);
        last[room - 1] = '\0';          /* "L=" + room-3 chars + NUL = room bytes */
        many[39] = last;
        many[40] = 0;
        CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, many, 0) == OSE_ENVBLK_MAX, "exactly 8192 bytes");
        last[room - 1] = 'q';
        last[room] = '\0';
        CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX, many, 0) == -E2BIG, "8193 bytes");
    }
    /* nothing written on refusal */
    memset(g_blk, 0xEE, 32);
    { char *e[] = {"A=1", "A=2", 0}; pr_env_build(g_blk, OSE_ENVBLK_MAX, e, 0); }
    CHECK(g_blk[0] == 0xEE && g_blk[20] == 0xEE, "buffer untouched on refusal");
    CHECK(pr_env_build(g_blk, OSE_ENVBLK_MAX + 1, 0, 0) == -E2BIG, "size over the maximum");
    /* the copy does not depend on the caller's arrays afterwards */
    {   char v[] = "C=before";
        char *e[] = {v, 0};
        n = build(e, 0, &s);
        strcpy(v, "C=after!");
        s.n = 0;
        ose_envwalk(g_blk, (unsigned)n, collect, &s);
        CHECK(s.n == 1 && strcmp(s.value[0], "before") == 0, "block is a copy"); }
}

/* ---- binding check */

typedef struct {
    int idrc, identifies, walks;
    PR_BINDCDE cde;
    int jpa_added;                      /* what a real IDENTIFY RC 0 leaves */
    int loads, allocs, attaches;        /* must stay 0 on any refusal       */
} STUB;

static int st_identify(void *ctx)
{
    STUB *s = (STUB *)ctx;
    s->identifies++;
    if (s->idrc == 0)
        s->jpa_added = 1;               /* RC 0: the entry was added (R203-10) */
    return s->idrc;
}

static void st_walk(void *ctx, PR_BINDCDE *out)
{
    STUB *s = (STUB *)ctx;
    s->walks++;
    *out = s->cde;
}

/* The order of ose_spawn's MVS part: binding check, then LOAD, slot, ATTACH. */
static int spawn_model(PR_BIND *b, STUB *s)
{
    PR_BINDOPS ops = {st_identify, st_walk, s};
    int why = pr_bcheck(b, &ops);
    if (why != PR_BIND_OK)
        return EACCES;
    s->loads++;
    s->allocs++;
    s->attaches++;
    return 0;
}

static STUB good_stub(void)
{
    STUB s;
    memset(&s, 0, sizeof s);
    s.idrc = 4;
    s.cde.count = 1;
    s.cde.minor = 1;
    s.cde.entpt = 0x123456;
    s.cde.expect = 0x80123456;          /* high byte ignored */
    s.cde.walk_done = 1;
    s.cde.major = 0x9D0000;
    s.cde.shells = 1;
    s.cde.shell = 0x809D0000;           /* high byte ignored */
    return s;
}

static void refusal_case(const char *label, STUB s, int want_why, int want_walks)
{
    PR_BIND b = {0, 0, 0, 0};
    int rc;

    rc = spawn_model(&b, &s);
    CHECK(rc == EACCES, "%s: refused", label);
    CHECK(b.latched == 1 && b.why == want_why, "%s: latched, why %d want %d", label, b.why, want_why);
    CHECK(b.idrc == s.idrc, "%s: idrc recorded", label);
    CHECK(s.loads == 0 && s.allocs == 0 && s.attaches == 0, "%s: no LOAD, allocation or ATTACH", label);
    CHECK(s.walks == want_walks, "%s: walks %d", label, s.walks);
    CHECK(s.jpa_added == (s.idrc == 0), "%s: CDE added only for RC 0", label);
    /* next spawn: refused without a new IDENTIFY */
    s.idrc = 4;
    rc = spawn_model(&b, &s);
    CHECK(rc == EACCES && s.identifies == 1 && b.identifies == 1, "%s: latched, no second IDENTIFY", label);
    CHECK(pr_bcheck(&b, &(PR_BINDOPS){st_identify, st_walk, &s}) == PR_BIND_LATCHED, "%s: reports LATCHED", label);
    CHECK(strstr(pr_bwhy(b.why), "not bound") != 0, "%s: status text", label);
}

static void test_bind(void)
{
    STUB s = good_stub(), t;
    PR_BIND b = {0, 0, 0, 0};
    int i;

    for (i = 0; i < 3; i++)
        CHECK(spawn_model(&b, &s) == 0, "good binding passes, spawn %d", i);
    CHECK(s.identifies == 3 && s.walks == 3 && s.attaches == 3 && !b.latched, "checked before every ATTACH");
    CHECK(strcmp(pr_bwhy(PR_BIND_OK), "bound") == 0, "ok text");

    t = good_stub(); t.idrc = 0;    refusal_case("RC 0", t, PR_BIND_IDRC, 0);
    t = good_stub(); t.idrc = 8;    refusal_case("RC 8", t, PR_BIND_IDRC, 0);
    t = good_stub(); t.idrc = 0x14; refusal_case("RC X'14'", t, PR_BIND_IDRC, 0);
    t = good_stub(); t.idrc = 12;   refusal_case("RC 12", t, PR_BIND_IDRC, 0);
    t = good_stub(); t.cde.count = 0; refusal_case("no CDE", t, PR_BIND_COUNT, 1);
    t = good_stub(); t.cde.count = 2; refusal_case("two CDEs", t, PR_BIND_COUNT, 1);
    t = good_stub(); t.cde.minor = 0; refusal_case("major CDE", t, PR_BIND_NOTMINOR, 1);
    t = good_stub(); t.cde.entpt = 0x123458; refusal_case("other address", t, PR_BIND_ENTPT, 1);
    t = good_stub(); t.cde.expect = 0; t.cde.entpt = 0; refusal_case("zero address", t, PR_BIND_ENTPT, 1);
    /* R203-12: the major must be the shell's actual major CDE */
    t = good_stub(); t.cde.major = 0x9E0000; refusal_case("another major", t, PR_BIND_MAJOR, 1);
    t = good_stub(); t.cde.shells = 0; refusal_case("no shell major (name only)", t, PR_BIND_MAJOR, 1);
    t = good_stub(); t.cde.shells = 2; refusal_case("two shell majors", t, PR_BIND_MAJOR, 1);
    t = good_stub(); t.cde.shell = 0; t.cde.major = 0; refusal_case("zero major", t, PR_BIND_MAJOR, 1);
    t = good_stub(); t.cde.walk_done = 0; refusal_case("walk incomplete", t, PR_BIND_WALK, 1);
    t = good_stub(); t.cde.walk_done = 0; t.cde.count = 2; refusal_case("walk incomplete first", t, PR_BIND_WALK, 1);
    CHECK(strstr(pr_bwhy(PR_BIND_WALK), "walk") != 0, "walk text");
}

/* R203-12: which major CDE is the shell's own module */
static void test_bshell(void)
{
    const unsigned char omvst[] = "OMVST   ", omvs[] = "OMVS    ";
    const unsigned char omvsx[] = "OMVSX   ", cthr[] = "CTHREAD ";
    unsigned a = 0x0C0000, len = 0x80020000;    /* the X'80' flag byte is masked */

    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, a, len, 0x0C7230) == 1, "OMVST holding the driver");
    CHECK(pr_bshell(omvs, PR_CDJPA | 0x20, PR_CDXLE | 0x80, 1, a, len, 0x800C7230) == 1, "OMVS, other bits");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, a, len, a) == 1, "first byte");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, a, len, a + 0x1FFFF) == 1, "last byte");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, a, len, a + 0x20000) == 0, "one past the end");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, a, len, a - 1) == 0, "one before");
    CHECK(pr_bshell(omvst, PR_CDJPA | PR_CDMIN, PR_CDXLE, 1, a, len, 0x0C7230) == 0, "a minor CDE");
    CHECK(pr_bshell(omvst, 0, PR_CDXLE, 1, a, len, 0x0C7230) == 0, "not in the job pack area");
    CHECK(pr_bshell(omvst, PR_CDJPA, 0, 1, a, len, 0x0C7230) == 0, "no extent list");
    CHECK(pr_bshell(omvsx, PR_CDJPA, PR_CDXLE, 1, a, len, 0x0C7230) == 0, "another name");
    CHECK(pr_bshell(cthr, PR_CDJPA, PR_CDXLE, 1, a, len, 0x0C7230) == 0, "CTHREAD");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 2, a, len, 0x0C7230) == 0, "two extents");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, 0, len, 0x000100) == 0, "zero address");
    CHECK(pr_bshell(omvst, PR_CDJPA, PR_CDXLE, 1, a, len, 0) == 0, "zero driver address");
}

/* ---- status */

static void status_is(const char *label, unsigned ecb, PR_REQ r, int want_how, int want_rc, unsigned want_comp, int want_from_ecb)
{
    PR_EXIT e;
    int st = pr_status(ecb, &r, &e);

    CHECK(e.how == want_how, "%s: how %d want %d", label, e.how, want_how);
    CHECK(e.from_ecb == want_from_ecb, "%s: from_ecb %d", label, e.from_ecb);
    if (want_how == PR_END_EXIT || want_how == PR_END_NOTRUN) {
        CHECK(PR_WIFEXITED(st) && PR_WEXITSTATUS(st) == (want_rc & 255), "%s: exit status %d (st %X)", label, PR_WEXITSTATUS(st), st);
        CHECK(e.rc == want_rc, "%s: rc %d", label, e.rc);
    } else {
        CHECK(PR_WIFSIGNALED(st) && PR_WTERMSIG(st) == SIGABRT, "%s: signaled (st %X)", label, st);
        CHECK(e.comp == want_comp, "%s: comp %06X want %06X", label, e.comp, want_comp);
    }
}

static void test_status(void)
{
    PR_REQ r;
    PR_EXIT e;

#define REQ(d, t, c, m) (r.done = (d), r.try_rc = (t), r.rc = (c), r.mismatch = (m), r)
    (void)REQ(1, 0, 0, 0);
    CHECK(pr_status(0, &r, &e) == -1, "not posted");
    status_is("exit 0", PR_ECB_POSTED, REQ(1, 0, 0, 0), PR_END_EXIT, 0, 0, 0);
    status_is("exit 7", PR_ECB_POSTED, REQ(1, 0, 7, 0), PR_END_EXIT, 7, 0, 0);
    status_is("exit 300", PR_ECB_POSTED, REQ(1, 0, 300, 0), PR_END_EXIT, 300, 0, 0);
    status_is("U0042 caught", PR_ECB_POSTED, REQ(1, 42, -1, 0), PR_END_ABEND, 0, 42, 0);
    status_is("S0C4 caught", PR_ECB_POSTED, REQ(1, 0x0C4000, -1, 0), PR_END_ABEND, 0, 0x0C4000, 0);
    status_is("try failed", PR_ECB_POSTED, REQ(1, -3, -1, 0), PR_END_NOTRUN, PR_NOTRUN, 0, 0);
    status_is("driver mismatch", PR_ECB_POSTED, REQ(1, 0, -1, 1), PR_END_NOTRUN, PR_NOTRUN, 0, 0);
    status_is("ABEND outside try", PR_ECB_POSTED | 0x0C4000, REQ(0, 0, -1, 0), PR_END_ABEND, 0, 0x0C4000, 1);
    status_is("S13E by the shell", PR_ECB_POSTED | 0x13E000, REQ(0, 0, -1, 0), PR_END_ABEND, 0, 0x13E000, 1);
    status_is("SA03 after a normal return", PR_ECB_POSTED | 0xA03000, REQ(1, 0, 0, 0), PR_END_ABEND, 0, 0xA03000, 1);
    status_is("done 0 with ECB 0", PR_ECB_POSTED, REQ(0, 0, -1, 0), PR_END_ABEND, 0, 0, 1);
#undef REQ
}

/* ---- table */

static void test_table(void)
{
    PR_TAB t;
    int i, j, err, pids[30], a, b;
    char m[9];

    prt_init(&t);
    CHECK(prt_count(&t, -1) == 0, "empty table");
    a = prt_alloc(&t, "HELLO", &err);
    CHECK(a >= 0 && t.slot[a].pid == 2 && t.slot[a].state == PR_NEW, "first pid is 2");
    CHECK(prt_alloc(&t, "HELLO", &err) < 0 && err == EAGAIN, "same module refused");
    b = prt_alloc(&t, "ENVT", &err);
    CHECK(b >= 0 && t.slot[b].pid == 3, "second module, pid 3");
    CHECK(prt_set(&t, a, PR_EXITED) == -1, "NEW -> EXITED not allowed");
    CHECK(prt_set(&t, a, PR_RUNNING) == 0 && prt_set(&t, a, PR_EXITED) == 0, "NEW -> RUNNING -> EXITED");
    CHECK(prt_set(&t, a, PR_RUNNING) == -1, "EXITED -> RUNNING not allowed");
    CHECK(prt_set(&t, b, PR_FREE) == 0, "NEW -> FREE (create failed)");
    CHECK(prt_find(&t, 3) == -1 && prt_find(&t, 2) == a, "find");
    CHECK(prt_exited(&t, -1) == a && prt_exited(&t, 3) == -1, "exited lookup");
    CHECK(prt_set(&t, a, PR_FREE) == 0 && prt_count(&t, -1) == 0, "reaped");
    CHECK(prt_set(&t, a, PR_FREE) == -1, "FREE -> FREE not allowed");
    CHECK(prt_alloc(&t, "", &err) < 0 && err == EINVAL, "empty name");
    CHECK(prt_alloc(&t, "NINECHARS", &err) < 0 && err == EINVAL, "9-character name");
    /* full */
    for (i = 0; i < PR_SLOTS; i++) {
        sprintf(m, "M%d", i);
        CHECK(prt_alloc(&t, m, &err) >= 0, "fill %d", i);
    }
    CHECK(prt_alloc(&t, "MORE", &err) < 0 && err == EAGAIN, "table full");
    CHECK(prt_count(&t, PR_NEW) == PR_SLOTS, "all NEW");
    /* pids never reused over 20 spawns */
    prt_init(&t);
    for (i = 0; i < 20; i++) {
        a = prt_alloc(&t, "HELLO", &err);
        pids[i] = t.slot[a].pid;
        prt_set(&t, a, PR_RUNNING);
        prt_set(&t, a, PR_EXITED);
        prt_set(&t, a, PR_FREE);
    }
    for (i = 0; i < 20; i++)
        for (j = i + 1; j < 20; j++)
            CHECK(pids[i] != pids[j], "pid %d reused", pids[i]);
    /* the counter's end */
    t.next_pid = PR_PID_LAST;
    CHECK(prt_alloc(&t, "HELLO", &err) < 0 && err == EAGAIN, "pids exhausted");
    /* the oldest exited child first for pid -1 */
    prt_init(&t);
    a = prt_alloc(&t, "A", &err);
    b = prt_alloc(&t, "B", &err);
    prt_set(&t, b, PR_RUNNING); prt_set(&t, b, PR_EXITED);
    prt_set(&t, a, PR_RUNNING); prt_set(&t, a, PR_EXITED);
    CHECK(prt_exited(&t, -1) == a, "lowest pid first");
}

/* OSE-209 (design note 2026-12-13 §5): the job-scoped lookups behind
** ose_wset never select an unlisted pid, so a background child that ends
** during a foreground job stays for `wait`. */
static void test_jobset(void)
{
    PR_TAB t;
    int bg, s1, s2, s3, err, job[5], none[2] = {0, 0};

    prt_init(&t);
    bg = prt_alloc(&t, "PROCT", &err);          /* a background child */
    s1 = prt_alloc(&t, "PIPEW", &err);
    s2 = prt_alloc(&t, "PIPEC1", &err);
    s3 = prt_alloc(&t, "PIPER", &err);
    prt_set(&t, bg, PR_RUNNING);
    prt_set(&t, s1, PR_RUNNING);
    prt_set(&t, s2, PR_RUNNING);
    prt_set(&t, s3, PR_RUNNING);
    job[0] = t.slot[s1].pid;
    job[1] = t.slot[s2].pid;
    job[2] = t.slot[s3].pid;
    job[3] = 0;                                 /* not started */
    job[4] = -1;
    CHECK(prt_nset(&t, job, 5, PR_RUNNING) == 3 && prt_nset(&t, job, 5, -1) == 3, "3 of the job running");
    CHECK(prt_xset(&t, job, 5) == -1, "none ended");
    prt_set(&t, bg, PR_EXITED);                 /* the background child ends first */
    CHECK(prt_xset(&t, job, 5) == -1, "an ended background child is never selected");
    CHECK(prt_exited(&t, -1) == bg, "ose_waitpid(-1) would have taken it");
    prt_set(&t, s3, PR_EXITED);
    prt_set(&t, s1, PR_EXITED);
    CHECK(prt_xset(&t, job, 5) == s1, "the lowest listed pid first");
    prt_set(&t, s1, PR_FREE);
    CHECK(prt_xset(&t, job, 5) == s3 && prt_nset(&t, job, 5, -1) == 2, "then the next");
    prt_set(&t, s3, PR_FREE);
    CHECK(prt_nset(&t, job, 5, PR_RUNNING) == 1 && prt_nset(&t, job, 5, PR_EXITED) == 0, "one left");
    prt_set(&t, s2, PR_EXITED);
    prt_set(&t, s2, PR_FREE);
    CHECK(prt_nset(&t, job, 5, -1) == 0 && prt_xset(&t, job, 5) == -1, "the job is gone");
    CHECK(prt_count(&t, PR_EXITED) == 1 && t.slot[bg].state == PR_EXITED, "the background child still waits");
    CHECK(prt_nset(&t, none, 2, -1) == 0 && prt_xset(&t, none, 2) == -1, "pids <= 0 are ignored");
    CHECK(prt_nset(&t, job, 0, -1) == 0, "an empty list");
}

int main(void)
{
    test_argv();
    test_env();
    test_bind();
    test_bshell();
    test_status();
    test_table();
    test_jobset();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
