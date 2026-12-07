/* osexp2.c - OSE-202 EXP-002 started program OSEXP2 (unauthorized, problem
** state). Runs as the only step of the procedure SYS2.PROCLIB(OSEXP2) on a
** disposable guest (design docs/research/experiments/EXP-002-address-space-
** start.md, setup). It does nothing with the started task's authority:
**   1. one WTO with its ASID and its start time (STCK):
**        EXP2 UP asid=xxxx tod=hhhhhhhhllllllll
**   2. wait for STOP (P) or MODIFY ... STOP (F), or 10 minutes (STIMER);
**   3. one WTO saying how it ended, then return 0:
**        EXP2 END asid=xxxx how=STOP|TIMER|NOTIMER|NOCOMM
** Console communication as libc370's own started-task example
** (docs/books/ex/pg-services/stc.c): EXTRACT COMM through __gtcom(),
** QEDIT through __cibset()/__cibdel(). SINGLE-USER LAB ONLY.
*/
#include <string.h>
#include <mvs/console.h>
#include <mvs/ecb.h>
#include "m2util.h"

#define TEN_MINUTES 60000U          /* STIMER BINTVL units: 0.01 s */
#define TIMER_POST  1U

int main(void)
{
    COM *com = __gtcom();
    CIB *cib;
    ECB timer = 0;
    ECB *list[2];
    unsigned tod[2];
    const char *how = 0;

    m2_wto_mode = 1;
    __asm__("STCK\t%0" : "=m" (tod) : : "cc", "memory");
    m2_out("EXP2 UP asid=%04X tod=%08X%08X", m2_asid(), tod[0], tod[1]);
    if (com == 0) {
        m2_out("EXP2 END asid=%04X how=NOCOMM", m2_asid());
        return 8;
    }
    cib = __cibget();                   /* drop the START command's CIB */
    if (cib && cib->cibverb == CIBSTART)
        __cibdel(cib);
    __cibset(1);
    list[0] = (ECB *)com->comecbpt;
    list[1] = (ECB *)((unsigned)&timer | 0x80000000U);
    while (how == 0) {
        if (ecb_timed_waitlist(list, &timer, TEN_MINUTES, TIMER_POST) < 0) {
            how = "NOTIMER";
            break;
        }
        if (timer & ECB_POSTED_BIT)
            how = "TIMER";
        while ((cib = __cibget()) != 0) {
            if (cib->cibverb == CIBSTOP)
                how = "STOP";
            else if (cib->cibverb == CIBMODFY && cib->cibdatln >= 4
                     && memcmp(cib->cibdata, "STOP", 4) == 0)
                how = "STOP";
            __cibdel(cib);
        }
    }
    m2_out("EXP2 END asid=%04X how=%s", m2_asid(), how);
    return 0;
}
