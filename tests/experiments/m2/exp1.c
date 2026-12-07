/* exp1.c - OSE-201 EXP-001: subtask creation cost and capacity in one
** address space (design docs/research/experiments/EXP-001-subtask-capacity.md).
** Unauthorized batch program; no common storage; SINGLE-USER LAB ONLY.
**
** For each stack size (4 KiB, 64 KiB) and each step N (1, 10, 50, 100, then
** doubling up to CAP): record the largest free subpool 0 block and
** ASXBTCBS, create N workers with cthread_create_ex() one at a time, each
** timed from STCK before the create to STCK after the worker posted its
** "started" ECB; record the probes again; post every worker's own "stop"
** ECB (an ECB may have only one waiter), wait for each end-of-task ECB and
** cthread_delete() it (which DETACHes); probe once more.
** A create that returns NULL ends the stack size: that N is the capacity.
**
** Output lines (parsed by analyze.py), each under 100 columns:
**   EXP1 START asid=.. tcbs=.. freek=.. cap=..
**   EXP1 STEP stack=S n=N created=C fail=0|1 endbad=B
**   EXP1 PROBE stack=S n=N at=before|full|after freek=K tcbs=T
**   EXP1 LATSUM stack=S n=N min= median= p95= max=     (microseconds)
**   EXP1 LAT stack=S n=N i=I us=v,v,...                (8 values a line)
**   EXP1 CAPPED stack=S last_n=N                       (no failure up to CAP)
**   EXP1 END freek=.. totalk=.. tcbs=..
** then a DIAGNOSTIC outside the design: two repeats of the 4 KiB n=800 step
** (lines RSTEP, RPROBE, RLATSUM, RLAT) and EXP1 RPROBE rep=1|2 freek totalk.
** endbad counts workers that did not end RC 0 or could not be deleted.
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <mvs/thread.h>
#include <mvs/ecb.h>
#include "m2util.h"

#define CAP 2048

struct worker {
    ECB started;
    ECB stop;
};

static struct worker w[CAP];
static CTHDTASK *task[CAP];

static int work(void *arg1, void *arg2)
{
    struct worker *me = arg1;

    (void)arg2;
    cthread_post(&me->started, 0);
    cthread_wait(&me->stop);
    return 0;
}

/* create up to n workers; returns how many were created, latencies in lat */
static int create(int n, unsigned stack, unsigned long *lat)
{
    int i;

    for (i = 0; i < n; i++) {
        unsigned long long t0, t1;

        w[i].started = 0;
        w[i].stop = 0;
        t0 = m2_tod_us();
        task[i] = cthread_create_ex(work, &w[i], 0, stack);
        if (task[i] == 0)
            return i;
        cthread_wait(&w[i].started);
        t1 = m2_tod_us();
        lat[i] = (unsigned long)(t1 - t0);
    }
    return n;
}

/* stop and DETACH the first n workers; the number that did not end RC 0 */
static int stop_all(int n)
{
    int i, bad = 0;

    for (i = 0; i < n; i++)
        cthread_post(&w[i].stop, 0);
    for (i = 0; i < n; i++) {
        cthread_wait(&task[i]->termecb);
        if (task[i]->rc != 0)
            bad++;
        cthread_delete(&task[i]);
        if (task[i] != 0)
            bad++;                          /* not deleted: still running */
    }
    return bad;
}

static int cmp_ul(const void *a, const void *b)
{
    unsigned long x = *(const unsigned long *)a, y = *(const unsigned long *)b;

    return x < y ? -1 : x > y;
}

static int step(unsigned stack, int n, const char *pfx)
{
    static unsigned long lat[CAP], srt[CAP];
    char buf[120];
    long fb, ff, fa;
    int tb, tf, ta, made, bad, i, k;

    fb = m2_largest_free_k();
    tb = m2_tcbs();
    made = create(n, stack, lat);
    ff = m2_largest_free_k();
    tf = m2_tcbs();
    bad = stop_all(made);
    fa = m2_largest_free_k();
    ta = m2_tcbs();
    m2_out("EXP1 %sSTEP stack=%u n=%d created=%d fail=%d endbad=%d", pfx, stack, n, made, made < n, bad);
    m2_out("EXP1 %sPROBE stack=%u n=%d at=before freek=%ld tcbs=%d", pfx, stack, n, fb, tb);
    m2_out("EXP1 %sPROBE stack=%u n=%d at=full freek=%ld tcbs=%d", pfx, stack, n, ff, tf);
    m2_out("EXP1 %sPROBE stack=%u n=%d at=after freek=%ld tcbs=%d", pfx, stack, n, fa, ta);
    if (made > 0) {
        memcpy(srt, lat, made * sizeof srt[0]);
        qsort(srt, made, sizeof srt[0], cmp_ul);
        m2_out("EXP1 %sLATSUM stack=%u n=%d min=%lu median=%lu p95=%lu max=%lu", pfx, stack, n,
               srt[0], srt[(made - 1) / 2], srt[(made * 95 + 99) / 100 - 1], srt[made - 1]);
    }
    for (i = 0; i < made; i += 8) {
        int j;

        k = sprintf(buf, "EXP1 %sLAT stack=%u n=%d i=%d us=", pfx, stack, n, i);
        for (j = i; j < made && j < i + 8; j++)
            k += sprintf(buf + k, j > i ? ",%lu" : "%lu", lat[j]);
        m2_out("%s", buf);
    }
    return made == n;
}

int main(void)
{
    static const unsigned stacks[2] = {4096, 65536};
    int s;

    /* the first line printed allocates the SYSPRINT buffers: print before
    ** the first probe, so that the probe does not count them */
    m2_out("EXP1 BEGIN");
    m2_out("EXP1 START asid=%04X tcbs=%d freek=%ld totalk=%ld cap=%d", m2_asid(), m2_tcbs(),
           m2_largest_free_k(), m2_total_free_k(), CAP);
    for (s = 0; s < 2; s++) {
        int n = 1;

        while (n <= CAP) {
            if (!step(stacks[s], n, ""))
                break;
            n = n == 1 ? 10 : n == 10 ? 50 : n == 50 ? 100 : n * 2;
        }
        if (n > CAP)
            m2_out("EXP1 CAPPED stack=%u last_n=%d", stacks[s], n / 2);
    }
    m2_out("EXP1 END freek=%ld totalk=%ld tcbs=%d", m2_largest_free_k(), m2_total_free_k(), m2_tcbs());
    /* DIAGNOSTIC, not in the EXP-001 design (OSE-201 run 20261205T135624Z-191:
    ** the free probe fell with the high-water count of 4 KiB-stack subtasks):
    ** repeat the 4 KiB n=800 step twice; if the probes after each repeat stay
    ** where END left them, the storage is kept for reuse, not lost each time */
    step(4096, 800, "R");
    m2_out("EXP1 RPROBE rep=1 freek=%ld totalk=%ld", m2_largest_free_k(), m2_total_free_k());
    step(4096, 800, "R");
    m2_out("EXP1 RPROBE rep=2 freek=%ld totalk=%ld", m2_largest_free_k(), m2_total_free_k());
    return 0;
}
