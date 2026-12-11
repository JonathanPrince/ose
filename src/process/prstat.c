/* prstat.c - a child's end -> a wait status. SINGLE-USER LAB ONLY
** (ADR 0009). OSE-203, design §5 (review R203-2). No MVS dependency:
** host-tested.
**
** The thread function always returns 0, so a task that ended normally posts
** termecb with code 0. A nonzero code in the ECB's low 24 bits means the task
** itself ended abnormally (EXP-004 calibration: system code << 12 | user
** code), and that code wins, also over a request object that says the
** module returned (S A03: it returned with its own subtasks attached).
** Otherwise the request object gives the result. try() returns 0 after
** every normal call (libc370 @@@try.c:129-139), so the module's return code
** is req->rc, never try()'s result.
*/
#include "process.h"

int pr_status(unsigned ecb, const PR_REQ *r, PR_EXIT *e)
{
    unsigned code = ecb & 0x00FFFFFFU;

    e->how = 0;
    e->rc = 0;
    e->comp = 0;
    e->ecb = ecb;
    e->from_ecb = 0;
    e->pclose = -1;                     /* set by the MVS part (OSE-204) */
    e->pclose_code = 0;
    if (!(ecb & PR_ECB_POSTED))
        return -1;
    if (code != 0 || !r->done) {
        e->how = PR_END_ABEND;
        e->comp = code;
        e->from_ecb = 1;
        return SIGABRT;
    }
    if (r->mismatch || r->try_rc < 0) {
        e->how = PR_END_NOTRUN;
        e->rc = PR_NOTRUN;
        return PR_NOTRUN << 8;
    }
    if (r->try_rc > 0) {
        e->how = PR_END_ABEND;
        e->comp = (unsigned)r->try_rc & 0x00FFFFFFU;
        return SIGABRT;
    }
    e->how = PR_END_EXIT;
    e->rc = r->rc;
    return (r->rc & 0xFF) << 8;
}
