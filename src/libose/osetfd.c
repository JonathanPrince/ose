/* osetfd.c - OSE-208: the terminal descriptors of the OSE POSIX file layer.
** SINGLE-USER LAB ONLY (ADR 0009, ADR 0013, ADR 0014). See osetfd.h and
** docs/research/2026-12-12-libose-terminal-descriptors-design.md §2-§3.
**
** Pure C: no SVC here (osetfdw.c). No ENQ and no lock is taken here; the
** one registration with reg (atexit on MVS) is libc370's.
*/
#include <errno.h>
#include <string.h>
#include "osetfd.h"
#include "../ipc/osepipe.h"

typedef struct {
    int           open;
    int           len;                  /* bytes held for the next line    */
    int           pend;                 /* a TPUT failed at a later flush  */
    unsigned char b[OTFD_LINE];
} OUTFD;

static const OTFD_ENV *g_env;
static int g_taken;                     /* the map was read                */
static int g_latch;                     /* reg(otfd_term) returned 0       */
static int g_lastrc;
static int g_in_open;
static int g_in_pos, g_in_len;          /* held input bytes [pos, len)     */
static int g_in_nl;                     /* a newline after Ctrl-D (D1)     */
static unsigned char g_in[OTFD_LINE + 1];
static OUTFD g_out[2];
#ifdef OSE_TFD_SEAM
int otfd_failput;
int otfd_tron;
int otfd_ntrace;
OTFD_TRACE otfd_trace[OTFD_NTRACE];

static void tput_rec(int fd, const unsigned char *b, int len)
{
    OTFD_TRACE *t;
    int i;

    if (!otfd_tron || otfd_ntrace >= OTFD_NTRACE)
        return;
    t = &otfd_trace[otfd_ntrace++];
    t->fd = fd;
    t->len = len;
    t->sum = 0;
    memset(t->head, 0, sizeof t->head);
    for (i = 0; i < len; i++) {
        t->sum += b[i];
        if (i < (int)sizeof t->head)
            t->head[i] = b[i];
    }
}
#endif

void otfd_env(const OTFD_ENV *e)
{
    g_env = e;
}

void otfd_reset(void)
{
    g_env = 0;
    g_taken = g_latch = g_lastrc = 0;
    g_in_open = g_in_pos = g_in_len = g_in_nl = 0;
    memset(g_out, 0, sizeof g_out);
#ifdef OSE_TFD_SEAM
    otfd_failput = 0;
    otfd_tron = otfd_ntrace = 0;
    memset(otfd_trace, 0, sizeof otfd_trace);
#endif
}

int otfd_lastrc(void)
{
    return g_lastrc;
}

/* The TERM entries of a valid map, once. No map: nothing is open. */
static void take(void)
{
    const void *map;

    if (g_taken || !g_env)
        return;
    map = g_env->map ? g_env->map() : 0;
    g_in_open = osp_mapget(map, 0, 0) == OSE_FDK_TERM;
    g_out[0].open = osp_mapget(map, 1, 0) == OSE_FDK_TERM;
    g_out[1].open = osp_mapget(map, 2, 0) == OSE_FDK_TERM;
    g_taken = 1;
}

int otfd_is(int fd)
{
    if (fd < 0 || fd > 2)
        return 0;
    take();
    return fd == 0 ? g_in_open : g_out[fd - 1].open;
}

/* Send o's held bytes as one line (one blank if none); 0 or the RC. The
** bytes are gone either way: a failed line is not resent (§3). */
static int send(OUTFD *o)
{
    static const unsigned char blank = OTFD_BLANK;
    const unsigned char *b = o->len ? o->b : &blank;
    int n = o->len ? o->len : 1;
    int rc;

#ifdef OSE_TFD_SEAM
    if (otfd_failput > 0) {
        otfd_failput--;
        rc = 99;
    } else {
        tput_rec(o == &g_out[0] ? 1 : 2, b, n);
        rc = g_env->tput(b, n);
    }
#else
    rc = g_env->tput(b, n);
#endif
    o->len = 0;
    if (rc)
        g_lastrc = rc;
    return rc;
}

/* Before a TGET: fd 1, then fd 2; a failure is kept as a pending error. */
static void flush_out(void)
{
    int i;

    for (i = 0; i < 2; i++)
        if (g_out[i].open && g_out[i].len > 0 && send(&g_out[i]) != 0)
            g_out[i].pend = 1;
}

long otfd_read(int fd, void *buf, unsigned long n)
{
    unsigned char *out = (unsigned char *)buf;
    int rc, len, nl, eof;
    unsigned long k;

    if (fd != 0 || !otfd_is(0))
        return -EBADF;
    if (n == 0)
        return 0;
    for (;;) {
        if (g_in_pos < g_in_len) {
            k = (unsigned long)(g_in_len - g_in_pos);
            if (k > n)
                k = n;
            memcpy(out, g_in + g_in_pos, k);
            g_in_pos += (int)k;
            return (long)k;
        }
        if (g_in_nl) {                  /* the newline typed after Ctrl-D */
            g_in_nl = 0;
            out[0] = OTFD_NL;
            return 1;
        }
        flush_out();
        len = 0;
        rc = g_env->tget(g_in, OTFD_LINE, &len);
        if (len < 0 || len > OTFD_LINE)
            len = 0;
        g_in_pos = g_in_len = 0;
        if (rc == OTFD_RC_ATTN) {
            g_lastrc = rc;
            return -EINTR;
        }
        if (rc == OTFD_RC_LONG && len == OTFD_LINE) {
            g_lastrc = rc;              /* H-T2: a part, no X'15' */
            g_in_len = len;
            continue;
        }
        if (rc != 0) {
            g_lastrc = rc;
            return -EIO;
        }
        /* D1 (R208-6, R208-7): suppression, then Ctrl-D, then newline */
        nl = 1;
        eof = 0;
        if (len > 0 && g_in[len - 1] == OTFD_ESC) {
            len--;
            nl = 0;
        }
        if (len >= 2 && g_in[len - 2] == OTFD_ESC
            && (g_in[len - 1] == OTFD_LOW_D || g_in[len - 1] == OTFD_UP_D)) {
            len -= 2;
            eof = 1;
        }
        if (eof) {
            g_in_len = len;
            g_in_nl = nl;
            if (len == 0)
                return 0;               /* end of file, not sticky */
            continue;
        }
        if (nl)
            g_in[len++] = OTFD_NL;
        g_in_len = len;                 /* 0: the escape alone, TGET again */
    }
}

/* A TPUT inside write failed: the bytes of this call before the failed
** line, or -EIO if there were none (POSIX partial write, §3). */
static long failed(unsigned long start)
{
    return start > 0 ? (long)start : -EIO;
}

long otfd_write(int fd, const void *buf, unsigned long n)
{
    const unsigned char *in = (const unsigned char *)buf;
    unsigned long i, start = 0;
    OUTFD *o;

    if (fd < 1 || fd > 2 || !otfd_is(fd))
        return -EBADF;
    o = &g_out[fd - 1];
    if (o->pend) {
        o->pend = 0;
        return -EIO;
    }
    if (n == 0)
        return 0;
    if (!g_latch && g_env->reg && g_env->reg(otfd_term) == 0)
        g_latch = 1;
    for (i = 0; i < n; i++) {
        if (in[i] == OTFD_NL) {
            if (send(o) != 0)
                return failed(start);
            start = i + 1;
            continue;
        }
        if (o->len == OTFD_LINE) {      /* full: sent as a line of its own */
            if (send(o) != 0)
                return failed(start);
            start = i;
        }
        o->b[o->len++] = in[i];
    }
    if (!g_latch && o->len > 0 && send(o) != 0)
        return failed(start);           /* write-through: no terminator */
    return (long)n;
}

int otfd_close(int fd)
{
    OUTFD *o;
    int e = 0;

    if (!otfd_is(fd))
        return EBADF;
    if (fd == 0) {
        g_in_open = 0;
        g_in_pos = g_in_len = g_in_nl = 0;   /* held input is dropped */
        return 0;
    }
    o = &g_out[fd - 1];
    if (o->len > 0 && send(o) != 0)
        e = EIO;
    if (o->pend)
        e = EIO;
    memset(o, 0, sizeof *o);            /* freed in any case */
    return e;
}

void otfd_term(void)
{
    int i;

    for (i = 0; i < 2; i++)
        if (g_out[i].open && g_out[i].len > 0)
            (void)send(&g_out[i]);      /* no caller left to report to */
}
