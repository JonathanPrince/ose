/* osejscb.c - OSE-101 probe: report this job step's JSCBAUTH bit, its task
** count and its largest free private-area block. SINGLE-USER LAB ONLY. Test
** program; unauthorized; problem state.
**
** CALLed from TSO after OMVS has ended, to see what the shell left behind
** (card acceptance 1 and 2a). JSCBAUTH belongs to the job step, so a program
** CALLed later in the same TSO session reads the same bit. Prints one line:
**   OSEJSCB JSCBAUTH=n TESTAUTH=rc TASKS=t FREEK=k JSCB=a JSTCB=a
** and its exit code is the bit (0 or 1). It never changes the bit. JSCB and
** JSTCB are 24-bit hex addresses (see jscb_addr() in omvsauth.c).
**
** TASKS (review R101-3): the TCBs in this job step's task tree, counted from
** TCBJSTCB (TCB+X'7C') through TCBLTC (+X'88', last task attached) and
** TCBNTC (+X'80', the previous sibling), offsets from libc370 e85286a7
** include/ibm/mvs/ikjtcb.h:270-290 (IKJTCB). Fetch only. The probe's own
** task is in the count, so the same number before and after the shell runs
** means the shell left no task behind.
**
** FREEK: the largest block of subpool 0 a conditional GETMAIN can obtain,
** in KiB, found by halving between 0 and 16 MiB - 4 KiB in 4 KiB steps;
** each block obtained is freed at once. GETMAIN RC / FREEMAIN RC with
** registers as libc370 src/mvs/storage/getmain.c:59-64,154 issues them (not
** that wrapper: it writes a WTO on failure). It measures the free private
** area below the region limit; LSQA and system subpools are not covered.
*/
#include <stdio.h>
#include "omvs.h"

#define MAX_TCBS 64
#define STEP     4096U
#define TOP      0x00FFF000U

static unsigned char *a24(void *p)
{
    return (unsigned char *)((unsigned)p & 0x00FFFFFFU);
}

static int task_count(void)
{
    unsigned char *tcb = a24(*(void **)540);                 /* PSATOLD */
    unsigned char *stack[MAX_TCBS];
    int n = 0, top = 0;

    stack[top++] = a24(*(void **)(tcb + 0x7C));              /* TCBJSTCB */
    while (top > 0) {
        unsigned char *t = stack[--top];
        unsigned char *c;

        if (t == 0)
            continue;
        if (++n >= MAX_TCBS)
            return -1;                                       /* not a tree */
        for (c = a24(*(void **)(t + 0x88)); c != 0;          /* TCBLTC */
             c = a24(*(void **)(c + 0x80))) {                /* TCBNTC */
            if (top >= MAX_TCBS)
                return -1;
            stack[top++] = c;
        }
    }
    return n;
}

/* 1 if a conditional GETMAIN of len bytes from subpool 0 succeeds; the
** block is freed again before returning. */
static int can_get(unsigned len)
{
    unsigned sp = 0;
    int rc = 0;
    void *addr = 0;
    int frc = 0;

    __asm__("GETMAIN RC,LV=(%2),SP=(%3)\n\t"
            "LR\t%0,15\n\t"
            "LR\t%1,1"
            : "=r" (rc), "=r" (addr)
            : "r" (len), "r" (sp)
            : "0", "1", "14", "15", "memory");
    if (rc != 0)
        return 0;
    __asm__("FREEMAIN RC,A=(%1),LV=(%2),SP=(%3)\n\t"
            "LR\t%0,15"
            : "=r" (frc)
            : "r" (addr), "r" (len), "r" (sp)
            : "0", "1", "14", "15", "memory");
    return frc == 0 ? 1 : -1;
}

static long largest_free_k(void)
{
    unsigned lo = 0, hi = TOP / STEP;                        /* in 4 KiB units */

    while (lo < hi) {
        unsigned mid = (lo + hi + 1) / 2;
        int r = can_get(mid * STEP);

        if (r < 0)
            return -1;                                       /* FREEMAIN failed */
        if (r)
            lo = mid;
        else
            hi = mid - 1;
    }
    return (long)lo * (STEP / 1024);
}

int main(void)
{
    char msg[128];
    int bit = auth_jscb();

    sprintf(msg, "OSEJSCB JSCBAUTH=%d TESTAUTH=%d TASKS=%d FREEK=%ld JSCB=%06X JSTCB=%06X",
            bit, auth_testauth(), task_count(), largest_free_k(), jscb_addr(), jstcb_addr());
    term_put(msg);
    return bit;
}
