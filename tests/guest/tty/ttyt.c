/* TTYT / TTYR - OSE-208 test command for the libose terminal descriptors.
** SINGLE-USER LAB ONLY (ADR 0009). Test library and the OMVST test
** registry only (/bin/ttyt, /bin/ttyr: one source linked under two names,
** because one module runs at most once at a time, OSE-203 design §4).
** Linked with the OSE file layer (src/libose) built with -DOSE_TFD_SEAM, so
** read(0), write(1), write(2), close, isatty and fstat are libose's.
** OSE-210 (design 2026-12-12 §16): under the full-screen shell, where fd
** 2 is a TTY descriptor (osettyf.h), every report goes to fd 2 with write
** instead, so that it reaches the screen through the channel; otherwise
** reports go through TPUT (src/omvs/omvsterm.c term_put), never through
** the descriptors under test, except in probe mode (printf: it also runs as
** a batch step, where there is no terminal). Design:
** docs/research/2026-12-12-libose-terminal-descriptors-design.md §9.
**
**   ttyt echo n=N     T-E1: N reads of fd 0 (fewer at 0 or an error), each
**                     written to fd 1 in full; then
**                       TTYT ECHO READS=k BYTES=b X=<hex of the bytes read>
**   ttyr hex          T-E1 (b): reads fd 0 until 0; TTYR HEX BYTES=b X=<hex>
**   ttyt dump n=N     T-D1, T-A1, T-B1, T-L1: N reads of 300 bytes, after
**                     each  TTYT D<i> N=<r> E=<errno name> X=<hex>; a read
**                     of more than 24 bytes has X= empty and its bytes in
**                     rows  TTYT D<i> R=<hex>  (32 per row, R208-11)
**   ttyt lines        T-B1/§3: lines, an empty line, a 300-byte line, X'25'
**                     inside a line, a line on fd 2, then "PART" with no
**                     newline left for the terminator; before PART, each
**                     TPUT the lines made (the otfd_trace seam, R208-8):
**                       TTYT P<i> F=<fd> L=<len>
**                       TTYT P<i> X=<hex>   (every byte, 32 per row, R208-10)
**                       TTYT PUTS N=<count>
**                     then TTYT LINES DONE
**   ttyt mix          T-M1 (H-T6): printf and write(1) lines alternately,
**                     P1 W1 P2 W2 P3 W3; TTYT MIX DONE
**   ttyt fail         T-F1: the TPUT seam (otfd_failput) at each flush site;
**                     TTYT F1..F4 lines (below); F4's line is never shown
**   ttyt flood n=N    T-A2 (H-T3): N lines on fd 1; TTYT FLOOD OK=k ERR=e E=..
**                     SHORT=s (E= the errno of the last failed write, s the
**                     writes that returned a partial count; OSE-210)
**   ttyt probe        T-N1, T-I1: printf
**                       TTYT PROBE R0=r E0=.. W1=w E1=.. TTY0=t ET0=.. TTY1=t
**                       M0=<st_mode octal or -1>
*/
#include <errno.h>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include "omvs.h"
#include "osetfd.h"                   /* otfd_failput (-DOSE_TFD_SEAM) */
#include "osettyf.h"                  /* ottf_is (OSE-210)                */

static char g_msg[OMVS_LINE_MAX + 40];

/* One report line: TPUT, or fd 2 under the full-screen shell (OSE-210). */
static void say_line(const char *t)
{
    if (ottf_is(2)) {
        write(2, t, strlen(t));
        write(2, "\n", 1);             /* X'15' (cc370) */
    } else {
        term_put(t);
    }
}
static unsigned char g_buf[400];
static unsigned char g_all[400];
static int g_nall;

static const char *ename(int e)
{
    switch (e) {
    case 0: return "0";
    case EIO: return "EIO";
    case EINTR: return "EINTR";
    case EBADF: return "EBADF";
    case ENOTTY: return "ENOTTY";
    case ESPIPE: return "ESPIPE";
    case EPIPE: return "EPIPE";
    default: return "OTHER";
    }
}

static void hex(char *out, const unsigned char *b, int n, int max)
{
    static const char d[] = "0123456789ABCDEF";
    int i;

    if (n > max)
        n = max;
    for (i = 0; i < n; i++) {
        out[2 * i] = d[b[i] >> 4];
        out[2 * i + 1] = d[b[i] & 15];
    }
    out[2 * (n > 0 ? n : 0)] = '\0';
}

static int arg_n(int argc, char **argv, int dflt)
{
    int i;

    for (i = 2; i < argc; i++)
        if (strncmp(argv[i], "n=", 2) == 0)
            return atoi(argv[i] + 2);
    return dflt;
}

static void keep(const unsigned char *b, long n)
{
    while (n-- > 0 && g_nall < (int)sizeof g_all)
        g_all[g_nall++] = *b++;
}

static int do_echo(int n)
{
    char h[2 * 100 + 1];
    long r = 0, total = 0;
    int k = 0;

    while (k < n) {
        r = read(0, g_buf, sizeof g_buf);
        if (r <= 0)
            break;
        k++;
        total += r;
        keep(g_buf, r);
        if (write(1, g_buf, (size_t)r) != r)
            break;
    }
    hex(h, g_all, g_nall, 100);
    sprintf(g_msg, "TTYT ECHO READS=%d BYTES=%ld X=%s", k, total, h);
    say_line(g_msg);
    return r < 0 ? 2 : 0;
}

static int do_hex(void)
{
    char h[2 * 100 + 1];
    long r, total = 0;

    while ((r = read(0, g_buf, sizeof g_buf)) > 0) {
        total += r;
        keep(g_buf, r);
    }
    hex(h, g_all, g_nall, 100);
    sprintf(g_msg, "TTYR HEX BYTES=%ld R=%ld E=%s X=%s", total, r, ename(r < 0 ? errno : 0), h);
    say_line(g_msg);
    return r < 0 ? 2 : 0;
}

#define DUMP_ROW 32                     /* bytes per report row: 75 columns */
#define DUMP_LINE 24                    /* X= holds a read of at most this */

static int do_dump(int n)
{
    char h[2 * DUMP_ROW + 1];
    long r;
    int i, k;

    for (i = 1; i <= n; i++) {
        errno = 0;
        r = read(0, g_buf, 300);
        hex(h, g_buf, (int)r, DUMP_LINE);
        sprintf(g_msg, "TTYT D%d N=%ld E=%s X=%s", i, r, ename(r < 0 ? errno : 0),
                r > DUMP_LINE ? "" : h);
        say_line(g_msg);
        for (k = 0; r > DUMP_LINE && k < (int)r; k += DUMP_ROW) {  /* every byte, R208-11 */
            hex(h, g_buf + k, (int)r - k, DUMP_ROW);
            sprintf(g_msg, "TTYT D%d R=%s", i, h);
            say_line(g_msg);
        }
    }
    sprintf(g_msg, "TTYT DUMP DONE RC=%d", otfd_lastrc());
    say_line(g_msg);
    return 0;
}

/* A X'25' B NL. Not a string literal: cc370 emitted the escape \x25 in
** one as X'15' (cc370 -O1 -S; run 20261212T223052Z-15245, R208-8; only
** that escape was probed); this initializer keeps X'25'. */
static const unsigned char g_x25[4] = { 0xC1, 0x25, 0xC2, 0x15 };

#define TRACE_ROW 32                    /* bytes per report row: 75 columns */

static int do_lines(void)
{
    static unsigned char big[301];
    char h[2 * TRACE_ROW + 1];
    int i, k;

    otfd_ntrace = 0;
    otfd_tron = 1;                   /* R208-8: the TPUTs themselves */
    write(1, "L1\n", 3);
    write(1, "\n", 1);                  /* an empty line: one blank */
    memset(big, 'k', 300);
    big[300] = '\n';
    write(1, big, 301);                 /* 255, then 45 */
    write(1, g_x25, 4);                 /* X'25' is an ordinary byte */
    write(2, "E2\n", 3);
    otfd_tron = 0;
    for (i = 0; i < otfd_ntrace; i++) {
        sprintf(g_msg, "TTYT P%d F=%d L=%d", i + 1, otfd_trace[i].fd, otfd_trace[i].len);
        say_line(g_msg);
        for (k = 0; k < otfd_trace[i].len; k += TRACE_ROW) {   /* every byte */
            hex(h, otfd_trace[i].b + k, otfd_trace[i].len - k, TRACE_ROW);
            sprintf(g_msg, "TTYT P%d X=%s", i + 1, h);
            say_line(g_msg);
        }
    }
    sprintf(g_msg, "TTYT PUTS N=%d", otfd_ntrace);
    say_line(g_msg);
    write(1, "PART", 4);                /* the terminator sends it */
    say_line("TTYT LINES DONE");
    return 0;
}

static int do_mix(void)
{
    printf("P1\n");
    write(1, "W1\n", 3);
    printf("P2\n");
    write(1, "W2\n", 3);
    printf("P3\n");
    write(1, "W3\n", 3);
    say_line("TTYT MIX DONE");
    return 0;
}

static void rep_rc(const char *what, long r)
{
    sprintf(g_msg, "TTYT %s R=%ld E=%s", what, r, ename(r < 0 ? errno : 0));
    say_line(g_msg);
}

static int do_fail(void)
{
    long r;

    /* F1: inside write, the first line fails: -1 EIO */
    otfd_failput = 1;
    errno = 0;
    rep_rc("F1", write(1, "F1-LOST\n", 8));
    /* F2: before a read: the read goes on; the next write EIO, then works */
    write(1, "F2-LOST", 7);
    otfd_failput = 1;
    errno = 0;
    r = read(0, g_buf, 300);
    rep_rc("F2READ", r);
    errno = 0;
    rep_rc("F2W1", write(1, "F2-NOT\n", 7));
    errno = 0;
    rep_rc("F2W2", write(1, "F2-SHOWN\n", 9));
    /* F3: close with a failing flush: -1 EIO, then EBADF */
    write(2, "F3-LOST", 7);
    otfd_failput = 1;
    errno = 0;
    rep_rc("F3CLOSE", close(2));
    errno = 0;
    rep_rc("F3W", write(2, "x", 1));
    /* F4: the terminator's flush fails: not reportable, line not shown */
    write(1, "F4-LOST", 7);
    otfd_failput = 1;
    say_line("TTYT F4 ARMED");
    return 0;
}

static int do_flood(int n)
{
    char line[40];
    int i, ok = 0, err = 0, e = 0, shrt = 0;

    for (i = 1; i <= n; i++) {
        int len = sprintf(line, "FLOOD %d\n", i);
        int r = (int)write(1, line, (size_t)len);

        if (r == len) {
            ok++;
        } else {
            err++;
            if (r < 0)
                e = errno;
            else                        /* interrupted after some bytes */
                shrt++;
        }
    }
    sprintf(g_msg, "TTYT FLOOD OK=%d ERR=%d E=%s SHORT=%d", ok, err, ename(e), shrt);
    say_line(g_msg);
    return 0;
}

static int do_probe(void)
{
    struct stat st;
    long r0, w1;
    int e0, e1, t0, et0, t1, m0;

    errno = 0;
    r0 = read(0, g_buf, 10);
    e0 = r0 < 0 ? errno : 0;
    errno = 0;
    w1 = write(1, "probe\n", 6);
    e1 = w1 < 0 ? errno : 0;
    errno = 0;
    t0 = isatty(0);
    et0 = t0 ? 0 : errno;
    t1 = isatty(1);
    m0 = fstat(0, &st) == 0 ? (int)st.st_mode : -1;
    printf("TTYT PROBE R0=%ld E0=%s W1=%ld E1=%s TTY0=%d ET0=%s TTY1=%d M0=%o\n",
           r0, ename(e0), w1, ename(e1), t0, ename(et0), t1, m0 < 0 ? 0 : m0);
    return 0;
}

int main(int argc, char **argv)
{
    /* TSO CALL passes the parameter in upper case (run
    ** 20261212T184011Z-1897): compare the mode in lower case. */
    char mode[16];
    const char *a = argc > 1 ? argv[1] : "";
    int i;

    for (i = 0; a[i] && i < (int)sizeof mode - 1; i++)
        mode[i] = (char)tolower((unsigned char)a[i]);
    mode[i] = 0;

    if (strcmp(mode, "echo") == 0)
        return do_echo(arg_n(argc, argv, 1));
    if (strcmp(mode, "hex") == 0)
        return do_hex();
    if (strcmp(mode, "dump") == 0)
        return do_dump(arg_n(argc, argv, 1));
    if (strcmp(mode, "lines") == 0)
        return do_lines();
    if (strcmp(mode, "mix") == 0)
        return do_mix();
    if (strcmp(mode, "fail") == 0)
        return do_fail();
    if (strcmp(mode, "flood") == 0)
        return do_flood(arg_n(argc, argv, 30));
    if (strcmp(mode, "probe") == 0)
        return do_probe();
    sprintf(g_msg, "TTYT USAGE: echo|hex|dump|lines|mix|fail|flood|probe");
    say_line(g_msg);
    return 8;
}
