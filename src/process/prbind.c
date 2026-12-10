/* prbind.c - the pre-ATTACH CTHREAD binding check. SINGLE-USER LAB ONLY
** (ADR 0009). OSE-203, design §1 steps 1-5 (reviews R203-1, R203-7,
** R203-10). No MVS dependency: host-tested through stub probes.
**
** libc370's cthread_create_ex ATTACHes EP=CTHREAD without a DCB, and the job
** pack area is searched first (GC28-0683-3 p. 24 [36]); @@CRT0 IDENTIFYs the
** shell's own driver but ignores the return code (@@crt0.asm:171-186). So
** before every ATTACH:
**   1. the shell's own IDENTIFY of CTHREAD at V(CTHREAD) must return 4 (the
**      name and address already exist; p. 152 [170]). Any other code refuses,
**      0 included: then this IDENTIFY has added the shell's minor CDE (the
**      one side effect of a refusal; it stays until OMVS ends), and the walk
**      is not used to rescue it;
**   2. the job pack queues must hold exactly one CTHREAD CDE: minor, at
**      V(CTHREAD), whose major is the shell's own module: exactly one major
**      CDE passes pr_bshell() (OMVS or OMVST, CDJPA, its one extent holding
**      V(CTHREAD)) and the minor's CDXLMJP is that CDE (review R203-12). A
**      queue not walked to its end within PR_WALK_MAX refuses;
**   3. the first failure latches: every later check refuses at once, with
**      no IDENTIFY, until OMVS ends.
** This is the only binding gate (review R203-8).
*/
#include <string.h>
#include "process.h"

int pr_bshell(const unsigned char *name, unsigned attr, unsigned attr2, unsigned extents,
              unsigned xladdr, unsigned xllen, unsigned expect)
{
    unsigned a = xladdr & 0x00FFFFFFU, e = expect & 0x00FFFFFFU;

    if (attr & PR_CDMIN)
        return 0;
    if (!(attr & PR_CDJPA) || !(attr2 & PR_CDXLE))
        return 0;
    if (memcmp(name, "OMVS    ", 8) != 0 && memcmp(name, "OMVST   ", 8) != 0)
        return 0;
    if (extents != 1 || a == 0 || e == 0)
        return 0;
    xllen &= 0x00FFFFFFU;
    return e >= a && e - a < xllen;
}

int pr_bdecide(int idrc, const PR_BINDCDE *c)
{
    if (idrc != 4)
        return PR_BIND_IDRC;
    if (!c->walk_done)
        return PR_BIND_WALK;
    if (c->count != 1)
        return PR_BIND_COUNT;
    if (!c->minor)
        return PR_BIND_NOTMINOR;
    if ((c->entpt & 0x00FFFFFFU) != (c->expect & 0x00FFFFFFU) || c->expect == 0)
        return PR_BIND_ENTPT;
    if (c->shells != 1 || c->shell == 0 || (c->major & 0x00FFFFFFU) != (c->shell & 0x00FFFFFFU))
        return PR_BIND_MAJOR;
    return PR_BIND_OK;
}

int pr_bcheck(PR_BIND *st, const PR_BINDOPS *ops)
{
    PR_BINDCDE c;
    int rc, why;

    if (st->latched)
        return PR_BIND_LATCHED;
    memset(&c, 0, sizeof c);            /* walk_done 0: no walk, no pass  */
    st->identifies++;
    rc = ops->identify(ops->ctx);
    if (rc == 4)
        ops->walk(ops->ctx, &c);
    why = pr_bdecide(rc, &c);
    if (why != PR_BIND_OK) {
        st->latched = 1;
        st->why = why;
        st->idrc = rc;
    }
    return why;
}

const char *pr_bwhy(int why)
{
    switch (why) {
    case PR_BIND_OK:       return "bound";
    case PR_BIND_IDRC:     return "thread driver not bound: IDENTIFY rc";
    case PR_BIND_COUNT:    return "thread driver not bound: CDE check: count";
    case PR_BIND_NOTMINOR: return "thread driver not bound: CDE check: not minor";
    case PR_BIND_ENTPT:    return "thread driver not bound: CDE check: entry point";
    case PR_BIND_MAJOR:    return "thread driver not bound: CDE check: major";
    case PR_BIND_LATCHED:  return "thread driver not bound: spawn closed for this session";
    case PR_BIND_WALK:     return "thread driver not bound: CDE check: queue walk incomplete";
    }
    return "thread driver not bound";
}
