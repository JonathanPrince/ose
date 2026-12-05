/* exp3a.c - OSE-201 EXP-003 load module EXPA, linked without --rent/--reus.
** ATTACHed twice by EXPDRV. Each instance prints the address of a static
** variable and of main, increments the static and prints its value (H-3a:
** two module copies, each value 1) and its runtime anchors (H-3c).
** Instance A1 also fills a 4 KiB malloc block with EXP3_MARK_A, hands its
** address to EXPB through the shared block, waits for EXPB (bdone) and reads
** the block back (H-3b). Unauthorized; SINGLE-USER LAB ONLY.
*/
#include <stdlib.h>
#include <string.h>
#include <mvs/thread.h>
#include "exp3.h"
#include "m2util.h"

static int counter;

int main(int argc, char **argv)
{
    struct exp3comm *c = exp3_comm(argc, argv);
    const char *who = argc > 1 ? argv[1] : "?";
    unsigned char *blk;
    int i, a = 0, b = 0;

    m2_wto_mode = 1;
    counter++;
    m2_out("EXP3 STATIC who=%s static=%06X main=%06X value=%d", who,
           (unsigned)m2_a24(&counter), (unsigned)m2_a24((void *)main), counter);
    exp3_runtime(who);
    if (c == 0) {
        m2_out("EXP3 ERROR who=%s no shared block", who);
        return 8;
    }
    if (strcmp(who, "A1") != 0)
        return 0;
    blk = malloc(EXP3_LEN);
    if (blk == 0) {
        m2_out("EXP3 ERROR who=A1 malloc failed");
        c->buf = 0;
        cthread_post(&c->ready, 0);
        return 8;
    }
    memset(blk, EXP3_MARK_A, EXP3_LEN);
    c->buf = (unsigned)blk;
    m2_out("EXP3 BLOCK who=A1 addr=%06X mark=%02X", (unsigned)m2_a24(blk), EXP3_MARK_A);
    cthread_post(&c->ready, 0);
    cthread_wait(&c->bdone);
    for (i = 0; i < EXP3_LEN; i++) {
        a += blk[i] == EXP3_MARK_A;
        b += blk[i] == EXP3_MARK_B;
    }
    m2_out("EXP3 READBACK who=A1 bytes=%d mark_a=%d mark_b=%d", EXP3_LEN, a, b);
    free(blk);
    return 0;
}
