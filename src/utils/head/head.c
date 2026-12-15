/* HEAD - /bin/head, the OSE stream head (OSE-211; design note
** docs/research/2026-12-14-stream-only-utilities-design.md §4.6).
** SINGLE-USER LAB ONLY (ADR 0009). Unauthorized; no files.
**
**   head [-n number]
** Copies the first `number` X'15'-ended lines of fd 0 (default 10; a final
** line without X'15' counts as a line), then stops reading, so an upstream
** stage sees EPIPE. `number` is a positive decimal integer, 1..2147483647
** (POSIX); 0, a sign, other characters or a larger value is a usage error
** (status 2). The obsolescent -number form is not provided. A file operand is
** status 1 (M-5). */
#include <string.h>
#ifndef UT_HOST_TEST
#include <unistd.h>
#endif
#include "utlib.h"

#define USAGE "usage: head [-n number]"

static unsigned char g_buf[UT_BUF];

/* 1..2147483647 from decimal digits only; 0 if invalid */
static int32_t lines_arg(const char *a)
{
    int32_t v = 0;
    int d;

    if (!*a)
        return 0;
    for (; *a; a++) {
        if (*a < '0' || *a > '9')
            return 0;
        d = *a - '0';
        if (v > (2147483647 - d) / 10)
            return 0;
        v = v * 10 + d;
    }
    return v;
}

int ut_hdmai(int argc, char **argv)
{
    int c, st, dashes;
    size_t n, k;
    UT_HD s;

    ut_name = "head";
    opterr = 0;
    optind = 0;
    s.want = 10;
    s.got = 0;
    while ((c = getopt(argc, argv, ":n:")) != -1) {
        if (c != 'n')
            return ut_end(ut_badop(c, USAGE));
        s.want = lines_arg(optarg);
        if (s.want == 0) {
            ut_msg("invalid number of lines: ", optarg, 0);
            return ut_end(ut_usage(0, USAGE));
        }
    }
    st = ut_opnd(argc, argv, optind, &dashes);
    if (st != UT_ST_OK)
        return ut_end(st);
    if (dashes) {
        ut_msg("-: file operands are not supported yet", 0, 0);
        return ut_end(UT_ST_ERR);
    }
    while (s.got < s.want) {
        st = ut_get(0, g_buf, sizeof g_buf, &n);
        if (st != UT_ST_OK)
            return ut_end(st);
        if (n == 0)
            break;
        k = ut_hdtak(&s, g_buf, n);
        st = ut_put(1, g_buf, k);
        if (st != UT_ST_OK)
            return ut_end(st);
    }
    return ut_end(UT_ST_OK);
}

#ifndef UT_HOST_TEST
int main(int argc, char **argv)
{
    return ut_hdmai(argc, argv);
}
#endif
