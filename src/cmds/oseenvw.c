/* oseenvw.c - read an OSE environment block (oseenv.h). SINGLE-USER LAB
** ONLY (ADR 0009). OSE-104. No MVS dependency: host-tested.
**
** The block comes from another program (the shell), so it is checked as a
** whole before fn sees anything: eye, length within the header and maxlen,
** count within OSE_ENVBLK_COUNT, every string ended inside the block, a
** name of 1-OSE_ENV_NAME_MAX characters before its "=". */
#include <string.h>
#include "oseenv.h"

static int walk(const unsigned char *b, unsigned len, unsigned count, ose_envfn fn, void *ctx)
{
    char name[OSE_ENV_NAME_MAX + 1];
    unsigned off = OSE_ENVBLK_HDR, i, n;
    const char *s, *eq;

    for (i = 0; i < count; i++) {
        s = (const char *)b + off;
        n = 0;
        while (off + n < len && s[n] != '\0')
            n++;
        if (off + n >= len)
            return -1;                      /* not ended inside the block */
        eq = memchr(s, '=', n);
        if (!eq || eq == s || (unsigned)(eq - s) > OSE_ENV_NAME_MAX)
            return -1;
        if (fn) {
            memcpy(name, s, eq - s);
            name[eq - s] = '\0';
            if (fn(name, eq + 1, ctx) != 0)
                return -1;
        }
        off += n + 1;
    }
    return (int)count;
}

int ose_envwalk(const void *blk, unsigned maxlen, ose_envfn fn, void *ctx)
{
    const unsigned char *b = (const unsigned char *)blk;
    unsigned len, count;

    if (!b || maxlen < OSE_ENVBLK_HDR || memcmp(b, OSE_ENVBLK_EYE, 8) != 0)
        return -1;
    memcpy(&len, b + 8, sizeof len);
    memcpy(&count, b + 12, sizeof count);
    if (len < OSE_ENVBLK_HDR || len > maxlen || len > OSE_ENVBLK_MAX || count > OSE_ENVBLK_COUNT)
        return -1;
    /* check everything first, then deliver */
    if (walk(b, len, count, 0, 0) < 0)
        return -1;
    return walk(b, len, count, fn, ctx);
}
