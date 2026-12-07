/* exp4.h - OSE-202 EXP-004: the block the driver (EXP4D) shares with the
** child it attaches (EXP4C). Design docs/research/experiments/
** EXP-004-termination-recovery.md. Test programs only, unauthorized.
** SINGLE-USER LAB ONLY.
*/
#ifndef EXP4_H
#define EXP4_H
#include <mvs/ecb.h>

#define EXP4_BLOCK 65536U               /* the design's 64 KB blocks        */

/* how the child ends (the design's ends 1-4, and 5: a normal return after
** the child joined its grandchild: human decision 2026-12-06); the PARM word of
** each, optionally followed by "/NOSP1" (the control: no subpool 1 block) */
enum exp4_mode { M_RETURN = 1, M_ABEND = 2, M_S0C4 = 3, M_DETACH = 4, M_JOIN = 5 };

struct exp4comm {
    char      eye[8];                   /* "EXP4COMM"                       */
    int       mode;
    ECB       ready;                    /* child: everything acquired       */
    ECB       hold;                     /* driver: end now (ends 1-3)       */
    unsigned  lockthing;                /* lock() resource (its address)    */
    /* filled by the child */
    void     *sp0;                      /* 64 KB, subpool 0                 */
    void     *sp1;                      /* 64 KB, subpool 1                 */
    int       lockrc;                   /* lock(): 0 acquired               */
    void     *fp;                       /* fopen("DD:EXP4OUT", "w")         */
    void     *dcb;                      /* its DCB (FILE+8)                 */
    int       written;                  /* records written, never closed    */
    void     *gtask;                    /* the grandchild's CTHDTASK        */
    ECB       gstarted;                 /* posted by the grandchild         */
    ECB       gnever;                   /* the grandchild waits on it       */
    unsigned  child_tcb;
    int       nosp1;                    /* 1: the control, no subpool 1     */
    int       joinrc;                   /* M_JOIN: cthread_detach of gtask  */
};

/* the child's view: parse "MODE C=hhhhhh" (exp4c.c) */
struct exp4comm *exp4_comm(int argc, char **argv);

#endif
