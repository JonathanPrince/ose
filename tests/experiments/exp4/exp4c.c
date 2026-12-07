/* exp4c.c - OSE-202 EXP-004 child EXP4C (unauthorized; attached by EXP4D
** with ECB=, EXEC-style parameter "C=hhhhhh" naming the shared block,
** exp4.h). Design docs/research/experiments/EXP-004-termination-recovery.md:
** it acquires, in order, and records each:
**   1. 64 KB in subpool 0 (shared with the driver: ATTACH's SZERO=YES
**      default) and 64 KB in subpool 1 (task-owned);
**   2. an ENQ through libc370 lock() (QNAME CLIBLOCK, scope STEP,
**      include/mvs/lock.h) on the address of comm->lockthing;
**   3. an open sequential output DCB: fopen("DD:EXP4OUT", "w"), three
**      records written, never closed;
**   4. a libc370 thread of its own (cthread_create_ex), which posts
**      gstarted and then waits on an ECB nobody posts;
** then posts comm->ready and waits on comm->hold. When hold is posted it
** ends the way comm->mode says (the design's ends 1-3):
**   M_RETURN  return 0 from main;
**   M_ABEND   ABEND 1 (user completion code 1). libc370's abort() does not
**             ABEND (src/stdlib/abort.c raises SIGABRT, whose default
**             action is exit(EXIT_FAILURE)), so the macro is issued;
**   M_S0C4    ST to address 0 (the PSA, storage key 0) from key 8:
**             protection exception, S0C4;
**   M_JOIN    end the grandchild first (post gnever; spin on its ATTACH
**             ECB, then cthread_detach and cthread_delete: the join of
**             pinned libc370 test/mvs/tstsubp.c), then return 0. M_RETURN
**             returns with the grandchild still attached, which MVS ends
**             with S A03 (run 20261206T180534Z-990; pinned libc370
**             test/mvs/tstsubp.c:225, tstctwd.c);
** End 4 (M_DETACH): hold is never posted; the driver DETACHes this task
** while it waits.
** The control (comm->nosp1, PARM ".../NOSP1"): the same, without the
** subpool 1 block; the analysis compares the storage each leaves behind
** (exp4/analyze.py). Every line is one WTO. SINGLE-USER LAB ONLY.
*/
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <mvs/lock.h>
#include <mvs/thread.h>
#include <mvs/ecb.h>
#include "exp4.h"
#include "m2util.h"

struct exp4comm *exp4_comm(int argc, char **argv)
{
    int i;

    for (i = 1; i < argc; i++)
        if (strncmp(argv[i], "C=", 2) == 0) {
            struct exp4comm *c = (struct exp4comm *)strtoul(argv[i] + 2, 0, 16);

            if (c && memcmp(c->eye, "EXP4COMM", 8) == 0)
                return c;
        }
    return 0;
}

static int grandchild(void *arg1, void *arg2)
{
    struct exp4comm *c = arg1;
    void *tcb = m2_a24(*(void **)0x21C);

    (void)arg2;
    /* otc: TCBOTC (TCB+X'84', libc370 include/ibm/mvs/ikjtcb.h), the task
    ** that attached this one: must be the child (review R202-6) */
    m2_out("EXP4 GRAND tcb=%06X otc=%06X tcbs=%d", (unsigned)tcb,
           (unsigned)m2_a24(*(void **)((char *)tcb + 0x84)), m2_tcbs());
    cthread_post(&c->gstarted, 0);
    cthread_wait(&c->gnever);           /* nobody posts it */
    return 0;
}

int main(int argc, char **argv)
{
    struct exp4comm *c = exp4_comm(argc, argv);
    int i;

    m2_wto_mode = 1;
    if (c == 0) {
        m2_out("EXP4 CHILD no shared block");
        return 12;
    }
    c->child_tcb = (unsigned)m2_a24(*(void **)0x21C);
    c->sp0 = m2_getmain(0, EXP4_BLOCK);
    c->sp1 = c->nosp1 ? 0 : m2_getmain(1, EXP4_BLOCK);
    m2_out("EXP4 CHILD tcb=%06X mode=%d nosp1=%d sp0=%06X sp1=%06X", c->child_tcb, c->mode, c->nosp1,
           (unsigned)c->sp0, (unsigned)c->sp1);
    c->lockrc = lock(&c->lockthing, LOCK_EXC);
    c->fp = fopen("DD:EXP4OUT", "w");
    if (c->fp) {
        c->dcb = ((void **)c->fp)[2];   /* struct _file: DCB address at +8 */
        for (i = 0; i < 3; i++)
            c->written += fprintf(c->fp, "EXP4 RECORD %d MODE %d\n", i, c->mode) > 0;
    }
    c->gtask = cthread_create_ex(grandchild, c, 0, 16384);
    if (c->gtask)
        cthread_wait(&c->gstarted);
    /* ok=1 only if every resource was acquired (review R202-1). The child
    ** posts ready either way, so that the driver never hangs; the analysis
    ** accepts no end whose HELD line does not say ok=1. */
    /* gtcb: the grandchild's TCB from its CTHDTASK (cthread_get_tcb, pinned
    ** libc370 src/mvs/thread/@@ctgtcb.c): binds GRAND to gtask (R202-6) */
    m2_out("EXP4 HELD lockrc=%d fp=%06X dcb=%06X written=%d gtask=%06X gtcb=%06X tcbs=%d ok=%d",
           c->lockrc, (unsigned)c->fp, (unsigned)c->dcb, c->written, (unsigned)c->gtask,
           c->gtask ? (unsigned)m2_a24((void *)cthread_get_tcb(c->gtask)) : 0u, m2_tcbs(),
           c->sp0 != 0 && (c->sp1 != 0) != c->nosp1 && c->lockrc == 0 && c->fp != 0 && c->dcb != 0 && c->written == 3
           && c->gtask != 0);
    cthread_post(&c->ready, 0);
    cthread_wait(&c->hold);
    m2_out("EXP4 ENDING mode=%d", c->mode);
    switch (c->mode) {
    case M_ABEND:
        __asm__ __volatile__("ABEND 1" : : : "0", "1", "14", "15", "memory");
        break;
    case M_S0C4:
        /* explicit: a C store through a null pointer is undefined and the
        ** compiler could drop it */
        __asm__ __volatile__("SR\t1,1\n\tST\t1,0(,1)" : : : "1", "memory");
        break;
    case M_JOIN:
        cthread_post(&c->gnever, 0);
        if (c->gtask) {
            CTHDTASK *t = c->gtask;

            while (!(t->termecb & 0x40000000))
                cthread_yield();
            c->joinrc = cthread_detach(t);
            cthread_delete(&t);
        }
        m2_out("EXP4 JOINED rc=%d tcbs=%d", c->joinrc, m2_tcbs());
        break;
    default:
        break;
    }
    return 0;
}
