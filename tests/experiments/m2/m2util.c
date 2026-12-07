/* m2util.c - OSE-201 helpers for the M2 experiment programs. Test code only.
**
** Offsets, from the pinned macros (maclib370 e85286a7):
**   PSAAOLD  PSA+X'224'  current ASCB        (amodgen/IHAPSA.macro)
**   ASCBASID ASCB+X'24'                       (amodgen/IHAASCB.macro:47)
**   ASCBASXB ASCB+X'6C'                       (amodgen/IHAASCB.macro:120)
**   ASXBTCBS ASXB+X'0C', halfword             (amodgen/IHAASXB.macro:32)
** Each block's eye catcher is checked before a field is used.
**
** The storage probe is the one of src/omvs/osejscb.c (OSE-101, reviewed):
** conditional GETMAIN RC / FREEMAIN RC in subpool 0, halving in 4 KiB steps
** below 16 MiB - 4 KiB (OSE-202: any subpool, same method). It is re-implemented here, not linked, because
** osejscb.c is a program with its own main() (OSE-201 reuse check, R0).
*/
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include <mvs/wto.h>
#include "m2util.h"

#define STEP 4096U
#define TOP  0x00FFF000U

/* "ASCB" and "ASXB" in EBCDIC */
static const unsigned char EYE_ASCB[4] = {0xC1, 0xE2, 0xC3, 0xC2};
static const unsigned char EYE_ASXB[4] = {0xC1, 0xE2, 0xE7, 0xC2};

unsigned char *m2_a24(const void *p)
{
    return (unsigned char *)((unsigned)p & 0x00FFFFFFU);
}

unsigned char *m2_ascb(void)
{
    unsigned char *ascb = m2_a24(*(void **)0x224);

    return memcmp(ascb, EYE_ASCB, 4) == 0 ? ascb : 0;
}

unsigned char *m2_asxb(void)
{
    unsigned char *ascb = m2_ascb();
    unsigned char *asxb;

    if (ascb == 0)
        return 0;
    asxb = m2_a24(*(void **)(ascb + 0x6C));
    return asxb != 0 && memcmp(asxb, EYE_ASXB, 4) == 0 ? asxb : 0;
}

int m2_tcbs(void)
{
    unsigned char *asxb = m2_asxb();

    return asxb ? *(unsigned short *)(asxb + 0x0C) : -1;
}

unsigned m2_asid(void)
{
    unsigned char *ascb = m2_ascb();

    return ascb ? *(unsigned short *)(ascb + 0x24) : 0;
}

unsigned long long m2_tod_us(void)
{
    unsigned tod[2];

    __asm__("STCK\t%0" : "=m" (tod) : : "cc", "memory");
    /* bit 51 is one microsecond */
    return (((unsigned long long)tod[0] << 32) | tod[1]) >> 12;
}

static void *sp_get(unsigned sp, unsigned len)
{
    int rc = 0;
    void *addr = 0;

    __asm__("GETMAIN RC,LV=(%2),SP=(%3)\n\t"
            "LR\t%0,15\n\t"
            "LR\t%1,1"
            : "=r" (rc), "=r" (addr)
            : "r" (len), "r" (sp)
            : "0", "1", "14", "15", "memory");
    return rc == 0 ? addr : 0;
}

static int sp_free(unsigned sp, void *addr, unsigned len)
{
    int frc = 0;

    __asm__("FREEMAIN RC,A=(%1),LV=(%2),SP=(%3)\n\t"
            "LR\t%0,15"
            : "=r" (frc)
            : "r" (addr), "r" (len), "r" (sp)
            : "0", "1", "14", "15", "memory");
    return frc;
}

long m2_splarge_k(unsigned sp)
{
    unsigned lo = 0, hi = TOP / STEP;

    while (lo < hi) {
        unsigned mid = (lo + hi + 1) / 2;
        void *addr = sp_get(sp, mid * STEP);

        if (addr == 0) {
            hi = mid - 1;
            continue;
        }
        if (sp_free(sp, addr, mid * STEP) != 0)
            return -1;
        lo = mid;
    }
    return (long)lo * (STEP / 1024);
}

long m2_sptotal_k(unsigned sp)
{
    void *blk[64];
    unsigned len[64];
    int n = 0, i;
    long total = 0, k = 0;

    while (n < 64 && (k = m2_splarge_k(sp)) > 0) {
        blk[n] = sp_get(sp, (unsigned)k * 1024U);
        if (blk[n] == 0)
            break;
        len[n++] = (unsigned)k * 1024U;
        total += k;
    }
    if (k < 0)
        total = -1;
    for (i = 0; i < n; i++)
        if (sp_free(sp, blk[i], len[i]) != 0)
            total = -1;
    return total;
}

long m2_largest_free_k(void)
{
    return m2_splarge_k(0);
}

long m2_total_free_k(void)
{
    return m2_sptotal_k(0);
}

void *m2_getmain(unsigned sp, unsigned len)
{
    return sp_get(sp, len);
}

int m2_freemain(unsigned sp, void *addr, unsigned len)
{
    return sp_free(sp, addr, len);
}

int m2_wto_mode;

void m2_out(const char *fmt, ...)
{
    va_list ap;

    va_start(ap, fmt);
    if (m2_wto_mode) {
        char buf[200];

        vsnprintf(buf, sizeof buf, fmt, ap);
        buf[120] = 0;
        wto(buf);
    } else {
        vprintf(fmt, ap);
        printf("\n");
        fflush(stdout);
    }
    va_end(ap);
}
