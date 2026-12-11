/* osepipw.c - OSE-204 bounded pipe: the MVS operations. SINGLE-USER LAB
** ONLY (ADR 0009, ADR 0013). See osepipe.h and the design note
** docs/research/2026-12-10-bounded-pipe-design.md (§2, §7 R0).
**
**   cas   libc370 fcde4e88 __cas() (src/s370/@@cas.c): one CS instruction
**   wait  the WAIT macro, ECB= (maclib370 e85286a7 WAIT.macro), issued
**         directly: libc370 cthread_wait's clear-after-wait is not the
**         protocol of §2
**   post  the POST macro, post code 0 (POST.macro), as libc370 ecb_post
** Problem state, the caller's key; no ENQ, no lock, nothing outside the
** address space.
*/
#include <s370/atomic.h>
#include "osepipe.h"

static int mvs_cas(unsigned *mem, unsigned *expect, unsigned value, void *ctx)
{
    (void)ctx;
    return __cas(mem, expect, value);
}

static void mvs_wait(unsigned *ecb, void *ctx)
{
    (void)ctx;
    __asm__("WAIT\tECB=(%0)" : : "r"(ecb) : "0", "1", "14", "15", "memory");
}

static void mvs_post(unsigned *ecb, void *ctx)
{
    (void)ctx;
    __asm__("POST\t(%0),0" : : "r"(ecb) : "0", "1", "14", "15", "memory");
}

static const OSP_OPS g_ops = { mvs_cas, mvs_wait, mvs_post, 0 };

const OSP_OPS *osp_mvsops(void)
{
    return &g_ops;
}
