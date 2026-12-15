/* WC - /bin/wc, the OSE stream wc (OSE-211; design note
** docs/research/2026-12-14-stream-only-utilities-design.md §4.6, §5).
** SINGLE-USER LAB ONLY (ADR 0009). Unauthorized; no files.
**
**   wc [-c|-m] [-lw]
** Counts the X'15' bytes (lines), the words (maximal runs of bytes that are
** not CP037 white space, utlib.h) and the bytes of fd 0. -m counts bytes
** (CP037 is single-byte). No option means -lwc. The selected counts are
** written in POSIX order, lines, words, bytes, whatever the option order
** (decision U3c), separated by one blank, then X'15'; no name for standard
** input. Counters are 64-bit and never wrap: an overflow stops with "count
** too large", status 1 and no counts. A file operand is status 1 (M-5). */
#include <string.h>
#ifndef UT_HOST_TEST
#include <unistd.h>
#endif
#include "utlib.h"

#define USAGE "usage: wc [-c|-m] [-lw]"

static unsigned char g_buf[UT_BUF];

int ut_wcmai(int argc, char **argv)
{
    int c, st, dashes, fl = 0, fw = 0, fc = 0, fm = 0, len;
    size_t n;
    UT_WC s;
    char out[3 * 21 + 3];

    ut_name = "wc";
    opterr = 0;
    optind = 0;
    while ((c = getopt(argc, argv, ":clmw")) != -1) {
        switch (c) {
        case 'c': fc = 1; break;
        case 'l': fl = 1; break;
        case 'm': fm = 1; break;
        case 'w': fw = 1; break;
        default:  return ut_end(ut_badop(c, USAGE));
        }
    }
    if (fc && fm)
        return ut_end(ut_usage("-c and -m cannot be used together", USAGE));
    if (!fc && !fl && !fm && !fw)
        fc = fl = fw = 1;
    st = ut_opnd(argc, argv, optind, &dashes);
    if (st != UT_ST_OK)
        return ut_end(st);
    if (dashes) {                       /* "wc -" is standard input too */
        ut_msg("-: file operands are not supported yet", 0, 0);
        return ut_end(UT_ST_ERR);
    }
    memset(&s, 0, sizeof s);
    for (;;) {
        st = ut_get(0, g_buf, sizeof g_buf, &n);
        if (st != UT_ST_OK)
            return ut_end(st);
        if (n == 0)
            break;
        if (ut_wcfed(&s, g_buf, n) != 0) {
            ut_msg("count too large", 0, 0);
            return ut_end(UT_ST_ERR);
        }
    }
    len = 0;
    if (fl)
        len += ut_fmt(out + len, s.lines);
    if (fw) {
        if (len)
            out[len++] = ' ';
        len += ut_fmt(out + len, s.words);
    }
    if (fc || fm) {
        if (len)
            out[len++] = ' ';
        len += ut_fmt(out + len, s.bytes);
    }
    out[len++] = (char)UT_NL;
    return ut_end(ut_put(1, out, (size_t)len));
}

#ifndef UT_HOST_TEST
int main(int argc, char **argv)
{
    return ut_wcmai(argc, argv);
}
#endif
