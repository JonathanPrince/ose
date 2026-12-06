/* exp4d.c - OSE-202 EXP-004 driver EXP4D (unauthorized batch program;
** PARM one of RETURN, ABEND, S0C4, DETACH: the design's ends 1-4, or JOIN:
** a normal return after the child ended its grandchild (end 5); one job
** each. A "/NOSP1" suffix (e.g. ABEND/NOSP1) runs the control: the same
** child without its subpool 1 block (human decision 2026-12-06: the
** subpool 0 total alone cannot tell a held subpool 1 block from the C
** runtime's residue). Design
** docs/research/experiments/EXP-004-termination-recovery.md.
**
**   1. probe "before";
**   2. ATTACH EXP4C by name (ECB=, R1 -> "C=hhhhhh" naming the shared block
**      exp4.h), as EXP-003's driver (tests/experiments/m2/exp3drv.c);
**   3. wait until the child posts ready (or ends); probe "held";
**   4. ends 1-3 and 5: post hold, wait for the child's end-of-task ECB, at most
**      CHILD_WAIT (a child that does not end is a result, recorded, and then
**      DETACHed); end 4: no post; the child waits;
**   5. the child's TCBCMP (TCB+X'10', libc370 include/ibm/mvs/ikjtcb.h:44)
**      while its TCB is still there; then DETACH without STAE=YES (end 4:
**      the design's DETACH of a waiting subtask);
**   6. probe "after"; the child's DCB open flag (DCBOFLGS DCB+X'30', bit
**      DCBOFOPN X'10', libc370 include/ibm/mvs/dcbd.h:215-228) read under
**      try(); FREEMAIN (conditional) of the child's subpool 0 block: RC 0
**      means it was still allocated, in subpool 0 of this task; probe
**      "freed"; the data set read back through its own DCB.
** A probe: the largest block a conditional GETMAIN obtains in subpool 0 and
** in subpool 1, the total of subpool 0 (OSE-201's probes, m2util.c), the
** TCBs of the address space (ASXBTCBS) and testlock() on the child's lock
** (0 free, 4 held by another task, include/mvs/lock.h).
** Lines (WTO):
**   EXP4 PROBE at=.. sp0k=.. sp1k=.. totk=.. tcbs=.. lock=..
**   EXP4 ATTACH rc=.. tcb=..    EXP4 READY posted=0|1
**   EXP4 WAITED ended=0|1 ecb=hhhhhhhh
**   EXP4 TCBCMP try=.. cmp=hhhhhhhh   EXP4 DETACH rc=..
**   EXP4 DCB try=.. addr=.. oflgs=hh open=0|1
**   EXP4 SP0FREE addr=.. rc=..        EXP4 DATASET open=0|1 lines=..
**   EXP4 END mode=.. nosp1=0|1
** Lines of the child (exp4c.c): EXP4 CHILD tcb= mode= nosp1= sp0= sp1=;
** EXP4 GRAND tcb= otc= tcbs=; EXP4 HELD lockrc= fp= dcb= written= gtask= gtcb= tcbs=
** ok=;
** EXP4 ENDING mode= (ends 1-3, 5); EXP4 JOINED rc= tcbs= (end 5).
** SINGLE-USER LAB ONLY.
*/
#include <stdio.h>
#include <string.h>
#include <mvs/lock.h>
#include <mvs/ecb.h>
#include <mvs/thread.h>
#include <mvs/recovery.h>
#include "exp4.h"
#include "m2util.h"

#define CHILD_WAIT 6000U                /* 60 s in STIMER units             */

static struct exp4comm comm;
static ECB cecb;
static unsigned ctcb;
static unsigned cmp;
static unsigned char oflgs;

static void probe(const char *at)
{
    long sp0 = m2_splarge_k(0);
    long sp1 = m2_splarge_k(1);
    long tot = m2_sptotal_k(0);

    m2_out("EXP4 PROBE at=%s sp0k=%ld sp1k=%ld totk=%ld tcbs=%d lock=%d", at, sp0, sp1, tot, m2_tcbs(),
           testlock(&comm.lockthing, LOCK_EXC));
}

static int attach(void)
{
    unsigned work[16];
    static struct { unsigned short len; char text[20]; } parm;
    static unsigned plist;
    char ep[9] = "EXP4C   ";
    int rc = 0;

    memset(work, 0, sizeof work);
    parm.len = (unsigned short)sprintf(parm.text, "C=%06X", (unsigned)&comm);
    plist = 0x80000000U | (unsigned)&parm;
    __asm__("LA\t1,0(,%2)\n\t"
            "LA\t0,0(,%3)\n\t"
            "ATTACH EPLOC=(0),ECB=(%4),SF=(E,(%5))\n\t"
            "ST\t1,%0\n\t"
            "ST\t15,%1"
            : "=m" (ctcb), "=m" (rc)
            : "r" (&plist), "r" (ep), "r" (&cecb), "r" (work)
            : "0", "1", "14", "15", "memory");
    m2_out("EXP4 ATTACH rc=%d tcb=%06X", rc, (unsigned)m2_a24((void *)ctcb));
    return rc;
}

static int read_cmp(void *unused)
{
    (void)unused;
    cmp = *(unsigned *)(m2_a24((void *)ctcb) + 0x10);
    return 0;
}

static int read_dcb(void *unused)
{
    (void)unused;
    oflgs = *((unsigned char *)comm.dcb + 0x30);
    return 0;
}

/* "MODE" or "MODE/NOSP1" -> mode 1-5 and *nosp1; 0 if not one of them */
static int mode_of(const char *w, int *nosp1)
{
    static const char *names[] = {"RETURN", "ABEND", "S0C4", "DETACH", "JOIN"};
    size_t n;
    int i;

    *nosp1 = 0;
    if (w == 0)
        return 0;
    n = strlen(w);
    if (n > 6 && strcmp(w + n - 6, "/NOSP1") == 0) {
        *nosp1 = 1;
        n -= 6;
    }
    for (i = 0; i < 5; i++)
        if (strlen(names[i]) == n && strncmp(w, names[i], n) == 0)
            return i + 1;
    return 0;
}

int main(int argc, char **argv)
{
    ECB *list[2];
    ECB timer = 0;
    int ended = 0, r, rc = 0, lines = 0;
    FILE *f;
    char buf[100];

    m2_wto_mode = 1;
    memcpy(comm.eye, "EXP4COMM", 8);
    comm.mode = mode_of(argc > 1 ? argv[1] : 0, &comm.nosp1);
    if (comm.mode == 0) {
        m2_out("EXP4 END mode=0 (PARM must be RETURN, ABEND, S0C4, DETACH or JOIN, optionally /NOSP1)");
        return 12;
    }
    probe("before");
    if (attach() != 0)
        return 8;
    list[0] = &comm.ready;
    list[1] = (ECB *)((unsigned)&cecb | 0x80000000U);
    ecb_waitlist(list);
    m2_out("EXP4 READY posted=%d", (comm.ready & ECB_POSTED_BIT) != 0);
    probe("held");
    if (comm.mode != M_DETACH) {
        cthread_post(&comm.hold, 0);
        list[0] = (ECB *)((unsigned)&cecb | 0x80000000U);
        if (ecb_timed_waitlist(list, &timer, CHILD_WAIT, 1) == 0)
            ended = (cecb & ECB_POSTED_BIT) != 0;
        m2_out("EXP4 WAITED ended=%d ecb=%08X", ended, (unsigned)cecb);
    }
    r = try(read_cmp, 0);
    m2_out("EXP4 TCBCMP try=%08X cmp=%08X", (unsigned)r, cmp);
    {
        void *tcb = (void *)ctcb;

        __asm__("DS\t0H\n\t"
                "DETACH (%1)\n\t"
                "ST\t15,%0"
                : "=m" (rc) : "r" (&tcb) : "14", "15", "0", "1", "memory");
    }
    m2_out("EXP4 DETACH rc=%d ecb=%08X", rc, (unsigned)cecb);
    probe("after");
    if (comm.dcb) {
        r = try(read_dcb, 0);
        m2_out("EXP4 DCB try=%08X addr=%06X oflgs=%02X open=%d", (unsigned)r, (unsigned)comm.dcb, oflgs,
               r == 0 && (oflgs & 0x10) != 0);
    }
    if (comm.sp0) {
        rc = m2_freemain(0, comm.sp0, EXP4_BLOCK);
        m2_out("EXP4 SP0FREE addr=%06X rc=%d", (unsigned)comm.sp0, rc);
    }
    probe("freed");
    f = fopen("DD:EXP4OUT", "r");
    if (f) {
        while (fgets(buf, sizeof buf, f))
            lines++;
        fclose(f);
    }
    m2_out("EXP4 DATASET open=%d lines=%d", f != 0, lines);
    m2_out("EXP4 END mode=%d nosp1=%d", comm.mode, comm.nosp1);
    return 0;
}
