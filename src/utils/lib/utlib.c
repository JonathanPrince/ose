/* utlib.c - shared runtime of the OSE stream utilities (OSE-211). SINGLE-USER
** LAB ONLY (ADR 0009). See utlib.h and the design note §4-§5. */
#include <errno.h>
#include <string.h>
#ifndef UT_HOST_TEST
#include <unistd.h>
#include <ose/fs.h>
#endif
#include "utlib.h"

const char *ut_name = "util";

/* X'05' X'0B' X'0C' X'0D' X'15' X'40' (bit c&7 of byte c>>3) */
const unsigned char ut_space[32] = {
    0x20, 0x38, 0x20, 0, 0, 0, 0, 0,        /* X'05'; X'0B' X'0C' X'0D'; X'15' */
    0x01, 0, 0, 0, 0, 0, 0, 0,              /* X'40' */
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0
};

int ut_fmt(char *buf, int64_t v)
{
    char t[24];
    int n = 0, i;

    if (v < 0)
        v = 0;                          /* counts are never negative */
    do {
        t[n++] = (char)('0' + (int)(v % 10));
        v /= 10;
    } while (v);
    for (i = 0; i < n; i++)
        buf[i] = t[n - 1 - i];
    return n;
}

static size_t add(char *m, size_t at, size_t max, const char *s, size_t n)
{
    if (!s)
        return at;
    if (n > max - at)
        n = max - at;
    memcpy(m + at, s, n);
    return at + n;
}

void ut_msgb(const char *a, const char *b, size_t blen, const char *c)
{
    char m[256];
    size_t n = 0, max = sizeof m - 1;

    n = add(m, n, max, ut_name, strlen(ut_name));
    n = add(m, n, max, ": ", 2);
    n = add(m, n, max, a, a ? strlen(a) : 0);
    n = add(m, n, max, b, blen);
    n = add(m, n, max, c, c ? strlen(c) : 0);
    m[n++] = (char)UT_NL;
    (void)UT_WRITE(2, m, n);            /* a failed diagnostic is ignored */
}

void ut_msg(const char *a, const char *b, const char *c)
{
    ut_msgb(a, b, b ? strlen(b) : 0, c);
}

int ut_get(int fd, void *buf, size_t n, size_t *got)
{
    ssize_t r = UT_READ(fd, buf, n);

    *got = 0;
    if (r < 0) {
        if (errno == EINTR)
            return UT_ST_INTR;
        ut_msg("read error: ", UT_STRERR(errno), 0);
        return UT_ST_ERR;
    }
    *got = (size_t)r;
    return UT_ST_OK;
}

int ut_put(int fd, const void *buf, size_t n)
{
    const char *p = buf;
    ssize_t r;

    while (n) {
        r = UT_WRITE(fd, p, n);
        if (r < 0) {
            if (errno == EINTR)
                return UT_ST_INTR;
            if (errno == EPIPE)
                return UT_ST_PIPE;
            ut_msg("write error: ", UT_STRERR(errno), 0);
            return UT_ST_ERR;
        }
        if (r == 0) {                   /* no progress: never loop on it */
            ut_msg("write error: ", UT_STRERR(EIO), 0);
            return UT_ST_ERR;
        }
        if ((size_t)r < n && UT_ISATTY(fd) == 1)
            return UT_ST_INTR;          /* F1: a short count on a terminal */
        p += r;
        n -= (size_t)r;
    }
    return UT_ST_OK;
}

int ut_end(int st)
{
    if (UT_CLOSE(1) != 0 && st == UT_ST_OK) {
        ut_msg("write error: ", UT_STRERR(errno), 0);
        st = UT_ST_ERR;
    }
    return st;
}

int ut_usage(const char *why, const char *usage)
{
    char m[160];
    size_t n = strlen(usage);

    if (why)
        ut_msg(why, 0, 0);
    if (n > sizeof m - 1)
        n = sizeof m - 1;
    memcpy(m, usage, n);
    m[n++] = (char)UT_NL;
    (void)UT_WRITE(2, m, n);            /* "usage: ..." has no name prefix */
    return UT_ST_USAGE;
}

int ut_badop(int c, const char *usage)
{
    char l = (optopt > 0 && optopt < 256) ? (char)optopt : '?';

    ut_msgb(c == ':' ? "option requires an argument -- '" : "invalid option -- '", &l, 1, "'");
    return ut_usage(0, usage);
}

int ut_opnd(int argc, char **argv, int first, int *dashes)
{
    int i;

    *dashes = 0;
    for (i = first; i < argc; i++) {
        if (strcmp(argv[i], "-") != 0) {
            ut_msg(argv[i], ": file operands are not supported yet", 0);
            return UT_ST_ERR;
        }
        (*dashes)++;
    }
    return UT_ST_OK;
}

int ut_wcfed(UT_WC *s, const unsigned char *b, size_t n)
{
    int64_t lines = 0, words = 0;
    int in = s->inword;
    size_t i;

    for (i = 0; i < n; i++) {
        if (b[i] == UT_NL)
            lines++;
        if (ut_issp(b[i]))
            in = 0;
        else if (!in) {
            in = 1;
            words++;
        }
    }
    if (s->lines > INT64_MAX - lines || s->words > INT64_MAX - words ||
        s->bytes > INT64_MAX - (int64_t)n)
        return -1;
    s->lines += lines;
    s->words += words;
    s->bytes += (int64_t)n;
    s->inword = in;
    return 0;
}

size_t ut_hdtak(UT_HD *s, const unsigned char *b, size_t n)
{
    size_t i;

    for (i = 0; i < n && s->got < s->want; i++)
        if (b[i] == UT_NL)
            s->got++;
    return i;
}
