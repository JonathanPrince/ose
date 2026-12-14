/* omvsfs.c - OSE-210: the full-screen terminal calls of the shell (design
** note docs/research/2026-12-12-omvs-full-screen-design.md §9a, §12;
** declared in omvsscr.h). SINGLE-USER LAB ONLY. The shell's own task,
** problem state, unauthorized; never inside an SVC 244 window.
**
** Register forms copied from BREXX/370 src/rxtso.c and fss/fss.c at
** 5aabe493 (Copyright (c) 2012- Tommy Sprinkle, New BSD licence,
** inc/rxtso.h:1-4), as X-3 and X-4 of the design note record them:
**   GTTERM     SVC 94, R0 = 17 << 24, R1 = list {primary, alternate,
**              X'80000000' (end of list on the empty attribute word), 0};
**              each size is 2 bytes {rows, columns} (rxtso.c gtterm,
**              fss.c:400-426).
**   STFSMODE   SVC 94, R0 X'12000000', R1 X'C0000000' on, 0 off.
**   STTMPMD    SVC 94, R0 X'14000000', R1 X'80000000' on, 0 off.
**   STLINENO   SVC 94, R0 X'13000000', R1 = line.
**   TPUT FULLSCR  SVC 93, R0 = X'80' | buffer, R1 = {halfword ASID 0,
**              halfword length, X'07' (CONTROL+ASIS, TPUT.macro:95-104,
**              + BREAKIN X'04', TPUT.macro .BRE; OSE-210 H-S13: added
**              for a stall later traced to a TGET WAIT in the shell, not to
**              NOBREAK; every measured full-screen run since used X'07',
**              NOBREAK was not measured again; design §17 B-16)
**              | buffer, user id 0, X'81000000'}.
**   TGET ASIS  SVC 93, R0 = size, R1 = X'81' | buffer (WAIT) or X'91' |
**              buffer (NOWAIT); length in R1. NOWAIT: the first byte is
**              cleared first; R15 4 with it still 0 means no input.
** Every call returns R15. BREXX checks none of the SVC 94 codes; the
** shell does (§9a L6). */
#include "omvsscr.h"

#ifdef OMVS_TEST_HOOKS
int osc_fsfail[OSC_FS_N];

static int seam(int k)
{
    if (osc_fsfail[k] > 0) {
        osc_fsfail[k]--;
        return 1;
    }
    return 0;
}
#define SEAM(k) do { if (seam(k)) return OSC_FS_SEAMRC; } while (0)
#else
#define SEAM(k) do { } while (0)
#endif

/* SVC 94 with R0, R1; R15 */
static int svc94(unsigned r0v, unsigned r1v)
{
    volatile unsigned r0 = r0v, r1 = r1v;
    volatile int rc = 0;

    __asm__("L\t0,%1\n\t"
            "L\t1,%2\n\t"
            "SVC\t94\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "m" (r0), "m" (r1) : "0", "1", "14", "15", "memory");
    return rc;
}

static int mvs_gtterm(unsigned *prows, unsigned *pcols, unsigned *arows, unsigned *acols)
{
    unsigned char prim[2], alt[2];
    unsigned list[4];
    int rc;

    SEAM(OSC_FS_GTTERM);
    prim[0] = prim[1] = alt[0] = alt[1] = 0;
    list[0] = (unsigned)prim & 0x00FFFFFFU;
    list[1] = (unsigned)alt & 0x00FFFFFFU;
    list[2] = 0x80000000U;
    list[3] = 0;
    rc = svc94(17U << 24, (unsigned)list);
    *prows = prim[0];
    *pcols = prim[1];
    *arows = alt[0];
    *acols = alt[1];
    return rc;
}

static int mvs_stfsmode(int on)
{
    SEAM(OSC_FS_STFSMODE);
    return svc94(0x12000000U, on ? 0xC0000000U : 0);
}

static int mvs_sttmpmd(int on)
{
    SEAM(OSC_FS_STTMPMD);
    /* R1 high byte: X'80' ON, X'40' KEYS=ALL (STTMPMD macro, maclib370) */
    return svc94(0x14000000U, on ? 0x80000000U | ((on & OSC_TMP_KEYS) ? 0x40000000U : 0) : 0);
}

static int mvs_stlineno(int line)
{
    SEAM(OSC_FS_STLINENO);
    return svc94(0x13000000U, (unsigned)line);
}

static int mvs_tputfs(const unsigned char *b, unsigned n)
{
    struct {
        unsigned short asid;
        unsigned short len;
        unsigned       buf;
        unsigned       userid;
        unsigned       flags2;
    } pl;
    volatile unsigned r0, r1;
    volatile int rc = 0;

    SEAM(OSC_FS_TPUT);
    pl.asid = 0;
    pl.len = (unsigned short)n;
    pl.buf = ((unsigned)b & 0x00FFFFFFU) | 0x07000000U;
    pl.userid = 0;
    pl.flags2 = 0x81000000U;
    r0 = ((unsigned)b & 0x00FFFFFFU) | 0x80000000U;
    r1 = (unsigned)&pl;
    __asm__("L\t0,%1\n\t"
            "L\t1,%2\n\t"
            "SVC\t93\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "m" (r0), "m" (r1) : "0", "1", "14", "15", "memory");
    return rc;
}

static int mvs_tgetas(unsigned char *b, unsigned max, int wait, unsigned *len)
{
    volatile unsigned r0 = max & 0x7FFFU;
    volatile unsigned r1 = ((unsigned)b & 0x00FFFFFFU) | (wait ? 0x81000000U : 0x91000000U);
    volatile int rc = 0;
    volatile int got = 0;

    *len = 0;
    SEAM(OSC_FS_TGET);
    b[0] = 0;
    __asm__("L\t0,%2\n\t"
            "L\t1,%3\n\t"
            "SVC\t93\n\t"
            "ST\t15,%0\n\t"
            "ST\t1,%1"
            : "=m" (rc), "=m" (got) : "m" (r0), "m" (r1) : "0", "1", "14", "15", "memory");
    if (!wait && rc == OSC_TG_NONE && b[0] == 0)
        return OSC_TG_NONE;
    if (got < 0 || (unsigned)got > max)
        got = 0;
    *len = (unsigned)got;
    return rc;
}

void osc_mvsops(OSC_FSOPS *o)
{
    o->gtterm = mvs_gtterm;
    o->stfsmode = mvs_stfsmode;
    o->sttmpmd = mvs_sttmpmd;
    o->stlineno = mvs_stlineno;
    o->tputfs = mvs_tputfs;
    o->tgetas = mvs_tgetas;
}
