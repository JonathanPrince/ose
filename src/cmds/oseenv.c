/* oseenv.c - import the shell's environment into an external command.
** SINGLE-USER LAB ONLY (ADR 0009). OSE-104 acceptance 4. See oseenv.h.
**
** libc370 (2.25.1, fcde4e88) keeps the caller's R1 words in grt->grtptrs
** (include/mvs/crt.h: "pointers passed in via argv", up to the VL bit);
** item 1 is the PARM, item 2 the block when the OMVS shell called. */
#include <stdlib.h>
#include <ext/array.h>
#include <mvs/crt.h>
#include "oseenv.h"

static int set1(const char *name, const char *value, void *ctx)
{
    (void)ctx;
    return setenv(name, value, 1) == 0 ? 0 : -1;
}

/* The block this program was called with, or 0. */
const void *ose_envblock(void)
{
    CLIBGRT *grt = __grtget();

    if (!grt || !grt->grtptrs || arraycount(&grt->grtptrs) < 2)
        return 0;
    return arrayget(&grt->grtptrs, 2);
}

int ose_envimport(void)
{
    const void *blk = ose_envblock();
    int n;

    if (!blk)
        return 0;
    n = ose_envwalk(blk, OSE_ENVBLK_MAX, 0, 0);
    if (n <= 0)
        return 0;                           /* not an OSE block, or empty */
    return ose_envwalk(blk, OSE_ENVBLK_MAX, set1, 0) < 0 ? -1 : n;
}
