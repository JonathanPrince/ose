/* omvsterm.c - OSE-101 TSO line-mode terminal adapter. SINGLE-USER LAB ONLY.
**
** TPUT/TGET are issued as SVC 93 with the registers the pinned macros build
** (maclib370 e85286a7):
**   TPUT buf,len,EDIT,WAIT  R1 = buffer address, option byte X'00' (TPUT.macro
**                           .REGFM/.ORONE, &OPT 0 for EDIT,WAIT); R0 = TJID 0 |
**                           size. RC in R15.
**   TGET buf,len,EDIT,WAIT  R1 = X'80' (TGET.macro:24, &OPT X'80'; ASIS +1,
**                           NOWAIT +16, neither set) | buffer address; R0 =
**                           size. RC in R15, input length in R1 (as MVP
**                           EZASMI:2392-2393 uses it).
** STAX (SVC 96) gets the 20-byte list of STAX.macro .LROUT: +0 A(exit),
** +4 H ibuf len, +6 H obuf len, +8 A(obuf), +12 A(ibuf), +16 AL1(options)
** AL3(user parameter). R1 = 0 cancels the most recent STAX (.CANCEL).
** The exit receives R1 -> a list whose word +8 is the user parameter (MVP
** AUPGM:931 "L R13,8(R1)"; IKJTAXE TAXEUSER). It only sets the flag byte
** there and returns, as BREXX does (OSE-011 E-3); the shell acts on the flag
** at a safe point.
**
** Return codes other than TGET/TPUT 0 are recorded, not interpreted, until
** the guest shows them (OSE-101 acceptance 2).
*/
#include <string.h>
#include "omvs.h"

static volatile unsigned char attn_flag;
static unsigned stax_list[5];
static int stax_active;
#ifdef OMVS_TEST_HOOKS
static int fake_cancel_rc;      /* _staxfail: report a failed cancel */

void thook_badcancel(void)
{
    fake_cancel_rc = 99;
}
#endif

int term_put(const char *text)
{
    volatile unsigned r1 = (unsigned)text & 0x00FFFFFFU;
    volatile unsigned r0 = (unsigned)strlen(text) & 0x7FFFU;
    volatile int rc = 0;

    __asm__("L\t1,%1\n\t"
            "L\t0,%2\n\t"
            "SVC\t93\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "m" (r1), "m" (r0) : "0", "1", "14", "15", "memory");
    return rc;
}

int term_get(char *buf, int max, int *len)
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

int attn_on(void)
{
    volatile unsigned r1 = (unsigned)stax_list;
    volatile int rc = 0;
    unsigned exit_addr = 0;

    /* The attention exit, placed in this function's code the way libc370
    ** places try()'s RETRY label (@@@try.c:57, 141-142) and addressed by an
    ** =A() literal. Entered with R1 -> exit parameter list, R14 = return; it
    ** changes only R15 and the flag byte. Never reached by fall-through. */
    __asm__("L\t%0,=A(ATTNEX)\n\t"
            "B\tATTNEXE\n"
            "ATTNEX   DS    0H\n\t"
            "L\t15,8(,1)\n\t"
            "MVI\t0(15),X'FF'\n\t"
            "BR\t14\n"
            "ATTNEXE  DS    0H"
            : "=r" (exit_addr) : : "memory");
    attn_flag = 0;
    memset(stax_list, 0, sizeof stax_list);
    stax_list[0] = exit_addr;
    stax_list[4] = (unsigned)&attn_flag & 0x00FFFFFFU;     /* options byte 0 */
    __asm__("L\t1,%1\n\t"
            "SVC\t96\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "m" (r1) : "0", "1", "14", "15", "memory");
    if (rc == 0)
        stax_active = 1;
    return rc;
}

/* Cancels the exit; returns the STAX RC, 0 only when the cancel succeeded.
** A nonzero RC means the exit may still be queued with an address inside
** this module, so the caller must not return normally (R101-2): stax_active
** stays set and the RC goes back to omvs.c. The test build's _staxfail does
** the real cancel and then reports RC 99, so the failure path runs without
** leaving a real exit behind. */
int attn_off(void)
{
    volatile int rc = 0;

    if (!stax_active)
        return 0;
    __asm__("SR\t1,1\n\t"
            "SVC\t96\n\t"
            "ST\t15,%0"
            : "=m" (rc) : : "0", "1", "14", "15", "memory");
    if (rc == 0)
        stax_active = 0;
#ifdef OMVS_TEST_HOOKS
    if (rc == 0 && fake_cancel_rc)
        rc = fake_cancel_rc;
#endif
    return rc;
}

int attn_seen(void)
{
    if (attn_flag) {
        attn_flag = 0;
        return 1;
    }
    return 0;
}
