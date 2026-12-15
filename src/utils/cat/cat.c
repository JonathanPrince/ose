/* CAT - /bin/cat, the OSE stream cat (OSE-211; design note
** docs/research/2026-12-14-stream-only-utilities-design.md §3, §4.6).
** SINGLE-USER LAB ONLY (ADR 0009). Unauthorized; no files.
**
**   cat [-u] [-]...
** Copies fd 0 to fd 1 byte for byte, once per "-" operand (once with none).
** -u changes nothing: every read is written at once. A file operand is
** status 1 (file access waits for M-5); the shell sends "cat FILE" to its
** built-in instead (decision U2). Statuses: 0, 1, 2 usage, 130 interrupt,
** 141 EPIPE (design §4.2-§4.3). */
#include <string.h>
#ifndef UT_HOST_TEST
#include <unistd.h>
#endif
#include "utlib.h"

#define USAGE "usage: cat [-u] [-]..."

static unsigned char g_buf[UT_BUF];

int ut_ctmai(int argc, char **argv)
{
    int c, st, passes, dashes;
    size_t n;

    ut_name = "cat";
    opterr = 0;
    optind = 0;                         /* a fresh scan (musl: optind 0 resets) */
    while ((c = getopt(argc, argv, ":u")) != -1)
        if (c != 'u')
            return ut_end(ut_badop(c, USAGE));
    st = ut_opnd(argc, argv, optind, &dashes);
    if (st != UT_ST_OK)
        return ut_end(st);
    passes = dashes ? dashes : 1;
    while (passes-- > 0) {
        for (;;) {
            st = ut_get(0, g_buf, sizeof g_buf, &n);
            if (st != UT_ST_OK)
                return ut_end(st);
            if (n == 0)
                break;
            st = ut_put(1, g_buf, n);
            if (st != UT_ST_OK)
                return ut_end(st);
        }
    }
    return ut_end(UT_ST_OK);
}

#ifndef UT_HOST_TEST
int main(int argc, char **argv)
{
    return ut_ctmai(argc, argv);
}
#endif
