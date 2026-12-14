/* osettyf.c - OSE-210: the TTY descriptors of the OSE POSIX file layer.
** SINGLE-USER LAB ONLY (ADR 0009, ADR 0013, ADR 0014). See osettyf.h and
** docs/research/2026-12-12-omvs-full-screen-design.md §7.
**
** Pure C: the channel protocol is src/ipc/osetty.c, the machine operations
** come in through OTTF_ENV. No SVC, no ENQ and no lock here.
*/
#include <errno.h>
#include <string.h>
#include "osettyf.h"

#define NL 0x15                         /* EBCDIC NL, cc370's '\n'         */

static const OTTF_ENV *g_env;
static int       g_taken;               /* the map was read                */
static OSE_TTYA *g_att;                 /* this child's attachment         */
static int       g_open[3];
static unsigned  g_pos, g_len;          /* held input bytes [pos, len)     */
static int       g_nl;                  /* a newline after Ctrl-D (D1)     */
static unsigned char g_in[OTTY_SLOT];

void ottf_env(const OTTF_ENV *e)
{
    g_env = e;
}

void ottf_reset(void)
{
    g_env = 0;
    g_taken = 0;
    g_att = 0;
    memset(g_open, 0, sizeof g_open);
    g_pos = g_len = 0;
    g_nl = 0;
}

/* The TTY entries of a valid OSEFDM03 map, once. They must all name one
** attachment; an entry naming another is not taken (stays closed). */
static void take(void)
{
    const void *map;
    OSE_TTYA *a;
    int fd;

    if (g_taken || !g_env)
        return;
    g_taken = 1;
    map = g_env->map ? g_env->map() : 0;
    for (fd = 0; fd < 3; fd++) {
        a = (OSE_TTYA *)osp_mapatt(map, fd);
        if (!a || !ott_acheck(a) || (g_att && a != g_att))
            continue;
        if (fd == 0 && !(a->flags & OTTY_AREADER))
            continue;                   /* only the reader has fd 0 */
        if (fd > 0 && !a->ring)
            continue;
        g_att = a;
        g_open[fd] = 1;
    }
}

int ottf_is(int fd)
{
    if (fd < 0 || fd > 2)
        return 0;
    take();
    return g_open[fd];
}

long ottf_read(int fd, void *buf, unsigned long n)
{
    unsigned char *out = (unsigned char *)buf;
    unsigned len, flags;
    unsigned long k;
    int e;

    if (fd != 0 || !ottf_is(0))
        return -EBADF;
    if (n == 0)
        return 0;
    for (;;) {
        if (g_pos < g_len) {
            k = g_len - g_pos;
            if (k > n)
                k = n;
            memcpy(out, g_in + g_pos, k);
            g_pos += (unsigned)k;
            return (long)k;
        }
        if (g_nl) {                     /* the newline typed after Ctrl-D */
            g_nl = 0;
            out[0] = NL;
            return 1;
        }
        e = ott_read(g_att, g_in, &len, &flags, g_env->ops);
        if (e)
            return -e;
        g_pos = 0;
        g_len = len;
        if (flags & OTTY_CTRLD) {
            g_nl = !(flags & OTTY_NONL);
            if (len == 0)
                return 0;               /* end of file, not sticky */
            continue;                   /* the bytes, without a newline */
        }
        /* len 0 and no Ctrl-D (the escape alone): nothing, read again */
    }
}

long ottf_write(int fd, const void *buf, unsigned long n)
{
    if (fd < 1 || fd > 2 || !ottf_is(fd))
        return -EBADF;
    if (n == 0)
        return 0;
    return ott_write(g_att, buf, n, g_env->ops);
}

int ottf_close(int fd)
{
    if (!ottf_is(fd))
        return EBADF;
    g_open[fd] = 0;
    if (fd == 0) {
        g_pos = g_len = 0;              /* held input is dropped */
        g_nl = 0;
        return 0;
    }
    if (!g_open[1] && !g_open[2])       /* the last output fd: no more bytes */
        osp_close(g_att->ring, OSP_WRITE, g_env->ops);
    return 0;
}
