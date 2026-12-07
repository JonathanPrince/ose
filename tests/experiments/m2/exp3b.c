/* exp3b.c - OSE-201 EXP-003 load module EXPB, ATTACHed once by EXPDRV after
** EXPA instance A1 has filled its block. Reads the block (expects
** EXP3_MARK_A in every byte), then writes EXP3_MARK_B over it, each access
** under try() so that a refusal (S0C4) is reported, not fatal (H-3b).
** Posts bdone in every case. Unauthorized; SINGLE-USER LAB ONLY.
*/
#include <string.h>
#include <mvs/thread.h>
#include <mvs/recovery.h>
#include "exp3.h"
#include "m2util.h"

static int count_a;

static int do_read(void *p)
{
    const unsigned char *blk = p;
    int i;

    count_a = 0;
    for (i = 0; i < EXP3_LEN; i++)
        count_a += blk[i] == EXP3_MARK_A;
    return 0;
}

static int do_write(void *p)
{
    memset(p, EXP3_MARK_B, EXP3_LEN);
    return 0;
}

int main(int argc, char **argv)
{
    struct exp3comm *c = exp3_comm(argc, argv);
    int rr, wr;

    m2_wto_mode = 1;
    exp3_runtime("B");
    if (c == 0) {
        m2_out("EXP3 ERROR who=B no shared block");
        return 8;
    }
    if (c->buf == 0) {
        m2_out("EXP3 ERROR who=B no block from A1");
        cthread_post(&c->bdone, 0);
        return 8;
    }
    rr = try(do_read, (void *)c->buf);
    m2_out("EXP3 CROSSREAD who=B addr=%06X try=%08X mark_a=%d of %d",
           (unsigned)m2_a24((void *)c->buf), (unsigned)rr, count_a, EXP3_LEN);
    wr = try(do_write, (void *)c->buf);
    m2_out("EXP3 CROSSWRITE who=B addr=%06X try=%08X", (unsigned)m2_a24((void *)c->buf), (unsigned)wr);
    cthread_post(&c->bdone, 0);
    return 0;
}
