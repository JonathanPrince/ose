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
**
** The exit routine is CVTBRET, the `BR 14` the nucleus keeps in the CVT for
** callers that need a do-nothing routine (CVT.macro: CVTEXIT SVC 3 at
** CVT+X'50', CVTBRET BR 14 at CVT+X'52'; CVT from FLCCVT, PSA+X'10';
** maclib370 e85286a7). Review r2 (R101-2): an exit inside this module could
** be left queued with its address in freed storage if the cancel failed;
** CVTBRET stays where it is for the life of the system, so a stale exit can
** only absorb attentions, never run freed code. The exit is given no buffers
** and no user parameter. Its job is only to keep attention from going to the
** TMP, which would end the shell without finish() (R101-6).
**
** The shell learns of attention from TGET: a TGET interrupted by attention
** returned RC 8 in every guest run (OSE-101 runs 2 and 3, PA1 at the prompt),
** and attn_seen() reports exactly that. Attention while the shell is not in
** TGET is absorbed (acceptable for the skeleton: it waits in TGET).
**
** Return codes other than TGET/TPUT 0 are recorded, not interpreted, until
** the guest shows them (OSE-101 acceptance 2).
**
** OSE-210 (design docs/research/2026-12-12-omvs-full-screen-design.md §7
** "Shell's own output"): while the shell owns the full screen, term_put
** hands each line to the hook the shell set (term_hook), which puts it in
** the scrollback; a line-mode TPUT there would break into the screen.
**
** Residual (recorded for review): the queued TAXE also keeps the address of
** the STAX list (IKJTAXE TAXESTAX), which is static storage of this module.
** With no buffers it is not known to be used after STAX returns; that is not
** verified from source.
*/
#include <string.h>
#include "omvs.h"

static int last_tget_rc;
static unsigned stax_list[5];
static int stax_active;
#ifdef OMVS_TEST_HOOKS
static int skip_cancel;         /* _staxfail: leave the exit queued */

void thook_badcancel(void)
{
    skip_cancel = 1;
}
#endif

static int (*put_hook)(const char *text);

void term_hook(int (*fn)(const char *text))
{
    put_hook = fn;
}

int term_put(const char *text)
{
    if (put_hook)
        return put_hook(text);
    return term_tput(text);
}

int term_tput(const char *text)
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
    last_tget_rc = rc;
    return rc;
}

int attn_on(void)
{
    volatile unsigned r1 = (unsigned)stax_list;
    volatile int rc = 0;
    unsigned char *cvt = (unsigned char *)(*(unsigned *)0x10 & 0x00FFFFFFU);   /* FLCCVT */

    last_tget_rc = 0;
    memset(stax_list, 0, sizeof stax_list);
    stax_list[0] = (unsigned)(cvt + 0x52);                                  /* CVTBRET */
    __asm__("L\t1,%1\n\t"
            "SVC\t96\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "m" (r1) : "0", "1", "14", "15", "memory");
    if (rc == 0)
        stax_active = 1;
    return rc;
}

/* Cancels the exit; returns the STAX RC, 0 only when the cancel succeeded.
** A nonzero RC means the exit may still be queued (harmless code, see the
** header, but it would absorb the session's attentions), so the caller must
** not return normally (R101-2): stax_active stays set and the RC goes back to
** omvs.c. The test build's _staxfail skips
** the cancel and reports RC 99, so the exit really is still queued when the
** shell takes its failure end (review r2). */
int attn_off(void)
{
    volatile int rc = 0;

    if (!stax_active)
        return 0;
#ifdef OMVS_TEST_HOOKS
    if (skip_cancel)
        return 99;
#endif
    __asm__("SR\t1,1\n\t"
            "SVC\t96\n\t"
            "ST\t15,%0"
            : "=m" (rc) : : "0", "1", "14", "15", "memory");
    if (rc == 0)
        stax_active = 0;
    return rc;
}

/* 1 if the last TGET was ended by attention (RC 8); reports it once. */
int attn_seen(void)
{
    if (last_tget_rc == 8) {
        last_tget_rc = 0;
        return 1;
    }
    return 0;
}
