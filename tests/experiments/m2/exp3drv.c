/* exp3drv.c - OSE-201 EXP-003 driver EXPDRV (unauthorized batch program).
** ATTACHes EXPA twice (A1, A2) and EXPB once, by name, each with its own
** end-of-task ECB and an EXEC-style parameter "ROLE C=xxxxxx" naming the
** shared block (exp3.h), then DETACHes them:
**   1. ATTACH EXPA "A1"; wait until A1 posts ready (its block is filled);
**   2. ATTACH EXPA "A2"; wait for its end;
**   3. ATTACH EXPB "B";  wait for its end; if B ended without posting
**      bdone, post it, so that A1 never waits for ever;
**   4. wait for A1's end; print every completion code; DETACH all.
** ATTACH as libc370 issues it (src/mvs/thread/@@ctcrtx.c, attach()): the
** execute form with a zeroed list, R1 = the parameter list. DETACH as in
** @@ctdet.c. SINGLE-USER LAB ONLY.
*/
#include <string.h>
#include <stdio.h>
#include <mvs/thread.h>
#include <mvs/ecb.h>
#include "exp3.h"
#include "m2util.h"

struct sub {
    const char *ep;                     /* load module name, 8 chars      */
    const char *role;
    ECB         ecb;                    /* posted by MVS at task end      */
    unsigned    tcb;
    int         rc;                     /* ATTACH return code             */
    struct { unsigned short len; char text[40]; } parm;
    unsigned    plist;
};

static struct exp3comm comm;

static int attach(struct sub *s)
{
    unsigned work[16];
    char ep[9];

    memset(work, 0, sizeof work);
    memset(ep, ' ', 8);
    memcpy(ep, s->ep, strlen(s->ep));
    ep[8] = 0;
    s->parm.len = (unsigned short)sprintf(s->parm.text, "%s C=%06X", s->role, (unsigned)&comm);
    s->plist = 0x80000000U | (unsigned)&s->parm;
    s->ecb = 0;
    __asm__("LA\t1,0(,%2)\n\t"
            "LA\t0,0(,%3)\n\t"
            "ATTACH EPLOC=(0),ECB=(%4),SF=(E,(%5))\n\t"
            "ST\t1,%0\n\t"
            "ST\t15,%1"
            : "=m" (s->tcb), "=m" (s->rc)
            : "r" (&s->plist), "r" (ep), "r" (&s->ecb), "r" (work)
            : "0", "1", "14", "15", "memory");
    m2_out("EXP3 ATTACH ep=%s role=%s rc=%d tcb=%06X", s->ep, s->role, s->rc,
           (unsigned)m2_a24((void *)s->tcb));
    return s->rc;
}

static void detach(struct sub *s)
{
    void *tcb = (void *)s->tcb;
    int rc = 0;

    if (s->rc != 0 || tcb == 0)
        return;
    __asm__("DS\t0H\n\t"
            "DETACH (%1),STAE=YES\n\t"
            "ST\t15,%0"
            : "=m" (rc) : "r" (&tcb) : "14", "15", "0", "1", "memory");
    m2_out("EXP3 DETACH role=%s rc=%d", s->role, rc);
}

/* wait once for the end-of-task ECB; cthread_wait() returns the posted
** value (the completion code: system code in bits 8-19, user code in bits
** 20-31) and clears the ECB, so it is called exactly once per task */
static void ended(struct sub *s)
{
    unsigned cc;

    if (s->rc != 0) {
        m2_out("EXP3 END role=%s not attached", s->role);
        return;
    }
    cc = (unsigned)cthread_wait(&s->ecb);
    m2_out("EXP3 END role=%s cc=%06X sys=%03X user=%d", s->role, cc, (cc >> 12) & 0xFFF, cc & 0xFFF);
}

int main(void)
{
    static struct sub a1 = {"EXPA", "A1"}, a2 = {"EXPA", "A2"}, b = {"EXPB", "B"};

    m2_wto_mode = 1;
    memcpy(comm.eye, "EXP3COMM", 8);
    exp3_runtime("DRV");
    if (attach(&a1) == 0) {
        /* A1 posts ready, or ends without doing so: wait for either; a
        ** WAIT list does not clear the ECBs */
        ECB *list[2];

        list[0] = &comm.ready;
        list[1] = (ECB *)((unsigned)&a1.ecb | 0x80000000U);
        ecb_waitlist(list);
    }
    if (attach(&a2) == 0)
        ended(&a2);
    if (attach(&b) == 0)
        ended(&b);
    /* B posts bdone; if it ended without doing so, A1 would wait for ever.
    ** A second POST of a posted ECB changes nothing. */
    cthread_post(&comm.bdone, 0);
    ended(&a1);
    detach(&a1);
    detach(&a2);
    detach(&b);
    m2_out("EXP3 DONE");
    return 0;
}
