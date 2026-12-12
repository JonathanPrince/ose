/* osetfdw.c - OSE-208 terminal descriptors: the MVS operations. SINGLE-USER
** LAB ONLY (ADR 0009, ADR 0013, ADR 0014). See osetfd.h and the design
** note docs/research/2026-12-12-libose-terminal-descriptors-design.md (§7).
**
** SVC 93 with the registers the pinned macros build (maclib370 e85286a7),
** copied from the shell's adapter src/omvs/omvsterm.c term_get/term_put
** (R0, design §8), which is not linkable into a child:
**   TGET buf,len,EDIT,WAIT  R1 = X'80' (TGET.macro:24; no ASIS, no
**                           NOWAIT) | buffer address; R0 = size. RC in
**                           R15, input length in R1 (omvsterm.c, E-5).
**   TPUT buf,len,EDIT,WAIT,HOLD  R1 = option byte X'08' (TPUT.macro .HOL,
**                           &OPT+X'08'; libc370 fcde4e88 @@fflush.c:285,
**                           293 uses the same byte) | buffer address;
**                           R0 = TJID 0 | size. RC in R15.
** Unauthorized, problem state; no STAX here (design §4).
*/
#include "osetfd.h"

static int mvs_tget(unsigned char *buf, int max, int *len)
{
    volatile unsigned r1 = 0x80000000U | ((unsigned)buf & 0x00FFFFFFU);
    volatile unsigned r0 = (unsigned)max & 0x7FFFU;
    volatile int rc = 0;
    volatile int got = 0;

    __asm__("L\t1,%2\n\t"
            "L\t0,%3\n\t"
            "SVC\t93\n\t"
            "ST\t15,%0\n\t"
            "ST\t1,%1"
            : "=m" (rc), "=m" (got) : "m" (r1), "m" (r0) : "0", "1", "14", "15", "memory");
    if (got < 0 || got > max)
        got = 0;
    *len = got;
    return rc;
}

static int mvs_tput(const unsigned char *buf, int len)
{
    volatile unsigned r1 = 0x08000000U | ((unsigned)buf & 0x00FFFFFFU);
    volatile unsigned r0 = (unsigned)len & 0x7FFFU;
    volatile int rc = 0;

    __asm__("L\t1,%1\n\t"
            "L\t0,%2\n\t"
            "SVC\t93\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "m" (r1), "m" (r0) : "0", "1", "14", "15", "memory");
    return rc;
}

void otfd_mvsops(OTFD_ENV *e)
{
    e->tget = mvs_tget;
    e->tput = mvs_tput;
}
