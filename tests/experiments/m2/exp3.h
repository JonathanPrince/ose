/* exp3.h - OSE-201 EXP-003: the block EXPDRV shares with EXPA and EXPB
** (design docs/research/experiments/EXP-003-shared-address-space-isolation.md).
** EXPDRV owns it (its own storage, subpool 0); its address reaches each
** program in the ATTACH parameter, as text "ROLE C=xxxxxx".
*/
#ifndef EXP3_H
#define EXP3_H
#include <mvs/ecb.h>

#define EXP3_LEN    4096
#define EXP3_MARK_A 0xA1               /* EXPA instance 1 fills its block */
#define EXP3_MARK_B 0xB2               /* EXPB writes this over it        */

struct exp3comm {
    char     eye[8];                   /* "EXP3COMM"                      */
    ECB      ready;                    /* EXPA 1 posts: buf is set        */
    ECB      bdone;                    /* EXPB (or EXPDRV) posts          */
    unsigned buf;                      /* EXPA 1's malloc'ed block        */
};

/* "C=xxxxxx" from argv: the shared block, or 0 if it does not check */
struct exp3comm *exp3_comm(int argc, char **argv);

/* the addresses that show which runtime a program runs in (H-3c) */
void exp3_runtime(const char *who);

#endif
