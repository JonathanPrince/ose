/* omvsauth.c - OSE-101 SVC 244 authorization lifetime. SINGLE-USER LAB ONLY.
**
** RAKF SVC 244 (rakf 941b07dc USERMODS/RAK0001.jcl, IGC0024D): with R0 = 0
** it RACHECKs FACILITY SVC244 READ (for setting *and* clearing) and, if
** granted, sets (R1 = 1) or clears (any other R1) JSCBAUTH, bit X'01' at
** JSCB+236, JSCB from TCB+180. A refused caller just gets control back.
** JSCBAUTH belongs to the job step, which under TSO is the whole session
** (identity audit UD-3).
**
** Lifetime (OSE-101 card, R10-3): the shell sets it only around work that
** needs it (UFSD, from OSE-102 on) and clears it before every return to
** READY, on attention and on its recovery path. auth_end() clears whenever
** the bit is set, so a bit left set by an earlier failure is cleared too.
** This limits accidents only; the ADMIN user can set it at will (ADR 0009).
**
** RAKF RACHECKs the clear as well (RAK0001.jcl:97-108) and returns without
** changing the bit if that check fails, so SVC 244 returning is no proof.
** auth_end() therefore reads JSCBAUTH afterwards and reports whether it is
** still set; the shell does not return normally to READY if it is (OSE-101
** review R101-1; see fatal_end() in omvs.c).
**
** auth_jscb() reads the bit directly: PSA+540 (PSATOLD) -> TCB, TCB+180
** (TCBJSCB) -> JSCB, JSCB+236 bit X'01'. Fetch only, problem state.
*/
#include "omvs.h"

static int held;
#ifdef OMVS_TEST_HOOKS
static int skip_clear;          /* _clearfail: simulate a refused clear */
static int fail_begin;          /* _termauthfail: the next begin is refused */

void ahook_noclear(void)
{
    skip_clear = 1;
}

void ahook_refuse(void)
{
    fail_begin = 1;
}
#endif

int auth_jscb(void)
{
    unsigned char *tcb = *(unsigned char **)540;            /* PSATOLD */
    unsigned char *jscb = *(unsigned char **)(tcb + 180);    /* TCBJSCB */

    jscb = (unsigned char *)((unsigned)jscb & 0x00FFFFFFU);
    return (jscb[236] & 0x01) ? 1 : 0;
}

/* The JSCB and job-step TCB addresses this task sees (TCB+180, TCB+X'7C'),
** printed by the test build and the probe so the evidence shows whether the
** shell and a later CALLed program share one JSCB (identity audit UD-3). */
unsigned jscb_addr(void)
{
    unsigned char *tcb = *(unsigned char **)540;
    return *(unsigned *)(tcb + 180) & 0x00FFFFFFU;
}

unsigned jstcb_addr(void)
{
    unsigned char *tcb = *(unsigned char **)540;
    return *(unsigned *)(tcb + 0x7C) & 0x00FFFFFFU;
}

int auth_testauth(void)
{
    volatile int rc = 0;

    __asm__("TESTAUTH\tFCTN=1\n\tST\t15,%0" : "=m" (rc) : : "0", "1", "14", "15", "memory");
    return rc;
}

static void svc244(int on)
{
    volatile int r1 = on ? 1 : 0;

    __asm__("SR\t0,0\n\t"
            "L\t1,%0\n\t"
            "SVC\t244"
            : : "m" (r1) : "0", "1", "14", "15", "memory");
}

int auth_begin(void)
{
#ifdef OMVS_TEST_HOOKS
    if (fail_begin) {           /* as if RAKF refused it: no SVC issued */
        fail_begin = 0;
        return 1;
    }
#endif
    svc244(1);
    if (auth_testauth() == 0) {
        held = 1;
        return 0;
    }
    return 1;
}

int auth_end(void)
{
    /* Only when there is something to clear: a refused SVC 244 is a RAKF
    ** violation, and a user without the grant cannot have set the bit. */
    if (held || auth_jscb()) {
#ifdef OMVS_TEST_HOOKS
        if (!skip_clear)
#endif
            svc244(0);
    }
    held = 0;
    /* The postcondition, read from the JSCB itself, not assumed (R101-1). */
    return auth_jscb();
}

int auth_held(void)
{
    return held;
}
