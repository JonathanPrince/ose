/* omvsexec.c - OSE-103 external commands: run a registered module, and only
** the copy fetched from the OSE load library. SINGLE-USER LAB ONLY (ADR 0009).
**
** The library is the one OMVS was CALLed from: TSO CALL attaches the program
** with that library as its task library, which MVS keeps in TCBJLB (TCB+X'28',
** IKJTCB tcbjlb, libc370 include/ibm/mvs/ikjtcb.h:219 at fcde4e88; observed
** non-zero in every guest run). When TCBJLB is 0 (OMVS not CALLed from a
** library), external commands are refused.
**
** Why not LINK: a DCB does not confine LINK to that library. OSE-103 guest
** run 2 LINKed IEFBR14, which is not in the OSE library, with the DCB, and it
** ran. A BLDL check of the library before LINK fixes a missing member, but
** LINK still fetches by name and would take a module of the same name
** already in the job pack area (review R103-1). So the shell does not LINK.
** ext_run():
**   1. refuses when a contents directory entry (CDE) of that name is already
**      on a job pack queue (TCBJPQ of this task or of the job step task): the
**      shell cannot tell where such a copy came from;
**   2. BLDL against the library's DCB must find the member there (ext_in_library);
**   3. LOAD EPLOC=,DCB= that library (libc370 __loadx);
**   4. the CDE the LOAD made must be on a job pack queue, marked CDJPA ("module
**      is in job pack area"), not a minor CDE, not NIP/LPA, with the entry
**      point LOAD returned (IHACDE fields, libc370 include/ibm/mvs/ihacde.h).
**      Step 1 showed no such CDE before, so this copy was fetched now, from
**      a library into the job pack area: not from the link pack area (that
**      would be an LPA CDE), and not from a later library (BLDL found the
**      member in the first one searched for that DCB). Otherwise the copy is
**      deleted and the command refused;
**   5. call that copy at its entry point (BALR, libc370 __call) inside try()
**      (ESTAE), with the PARM, so an ABEND returns to the shell;
**   6. DELETE it; a copy still on the queue afterwards makes the next run
**      refuse at step 1 (fail closed).
** Steps 1-4 and 6 cost one BLDL, LOAD and DELETE per command.
**
** Calling by BALR instead of LINK: the module runs on the shell's task and
** request block, like a subroutine. A libc370 C module builds its own runtime
** (PPA/CRT/GRT) from its @@CRT0 and gives the caller's back at exit (libc370
** docs/startup.md:29-33, written for LINK; that it holds for a BALR call is
** what the guest test checks: hello, its exit code, and an ABEND).
**
** Arguments reach the module as an EXEC-style PARM: R1 -> A(X'80' + parm),
** parm = halfword length + text (the rest of the command line, at most 100
** characters, as for a batch PARM; omvs.c refuses longer). No environment is
** passed: the shell has none yet (human decision 2026-12-02: OSE-104).
**
** Authorization: the caller (omvs.c) clears JSCBAUTH and checks it before
** every command and again after it (card acceptance 6).
*/
#include <string.h>
#include <ibm/mvs/ihacde.h>
#include <mvs/link.h>
#include <mvs/pds.h>
#include <mvs/recovery.h>
#include "omvs.h"

typedef struct {
    unsigned short len;
    char           text[EXT_PARM_MAX];
} PARM;

typedef struct {
    void *epa;
    void *plist;
    int   rc;
} CALLREQ;

static PARM     g_parm;
static unsigned g_plist[1];

#define A24(x) ((unsigned)(x) & 0x00FFFFFFU)

static unsigned char *cur_tcb(void)
{
    return (unsigned char *)A24(*(unsigned *)540);                         /* PSATOLD */
}

void *ext_library_dcb(void)
{
    return (void *)A24(*(unsigned *)(cur_tcb() + 0x28));                   /* TCBJLB */
}

/* The CDE named member on the job pack queue of tcb (TCBJPQ, TCB+X'2C'). */
static CDE *jpq_find(unsigned char *tcb, const char *member)
{
    char name[8];
    CDE *c;
    int i, n = 0;

    memset(name, ' ', 8);
    for (i = 0; i < 8 && member[i]; i++)
        name[i] = member[i];
    for (c = (CDE *)A24(*(unsigned *)(tcb + 0x2C)); c && n < 4096; c = (CDE *)A24(c->CDCHAIN), n++)
        if (memcmp(c->CDNAME, name, 8) == 0)
            return c;
    return 0;
}

/* The CDE named member on this task's or the job step task's job pack queue;
** *where is 1 (this task) or 2 (job step task). */
void *ext_jpa_find(const char *member, int *where)
{
    unsigned char *tcb = cur_tcb();
    unsigned char *js = (unsigned char *)A24(*(unsigned *)(tcb + 0x7C));   /* TCBJSTCB */
    CDE *c = jpq_find(tcb, member);

    if (c) {
        if (where)
            *where = 1;
        return c;
    }
    if (js && js != tcb && (c = jpq_find(js, member)) != 0) {
        if (where)
            *where = 2;
        return c;
    }
    if (where)
        *where = 0;
    return 0;
}

int ext_in_library(const char *member, void *dcb)
{
    BLDL b;
    int i, rc;

    memset(&b, 0, sizeof b);
    b.ff = 1;
    b.ll = sizeof(DE14);
    memset(b.de14[0].name, ' ', 8);
    for (i = 0; i < 8 && member[i]; i++)
        b.de14[0].name[i] = member[i];
    rc = __bldl(&b, dcb);
    if (rc == 4)
        return 0;                       /* not in this library */
    if (rc != 0)
        return -1;
    return b.de14[0].z == DE_PRIVATE ? 1 : 0;
}

void *ext_load(const char *member, void *dcb, unsigned *load_code)
{
    unsigned size = 0, reason = 0;
    char ac = 0;

    *load_code = 0;
    return __loadx(dcb, member, &size, &ac, load_code, &reason);
}

static int do_call(CALLREQ *r)
{
    r->rc = __call(r->epa, r->plist);
    return 0;
}

int ext_run(const char *member, void *dcb, const char *args, EXTRES *res)
{
    CALLREQ r;
    CDE *c;
    void *epa;
    unsigned n = strlen(args);

    memset(res, 0, sizeof *res);
    res->rc = -1;
    if (ext_jpa_find(member, 0))
        return res->refused = EXT_IN_JPA;
    if (ext_in_library(member, dcb) != 1)
        return res->refused = EXT_NOT_IN_LIBRARY;
    epa = ext_load(member, dcb, &res->load_code);
    if (!epa)
        return res->refused = EXT_LOAD_FAILED;
    c = (CDE *)ext_jpa_find(member, 0);
    if (!c || !(c->CDATTR & CDJPA) || (c->CDATTR & (CDMIN | CDNIP))
        || A24(c->CDENTPT) != A24(epa)) {
        __delete(member);
        return res->refused = EXT_NOT_FETCHED;
    }

    if (n > EXT_PARM_MAX)
        n = EXT_PARM_MAX;
    memcpy(g_parm.text, args, n);
    g_parm.len = (unsigned short)n;
    g_plist[0] = (unsigned)&g_parm | 0x80000000U;
    r.epa = epa;
    r.plist = g_plist;
    r.rc = -1;
    res->ran = 1;
    res->abend = try(do_call, &r);
    res->rc = r.rc;
    res->delete_rc = __delete(member);
    res->left_loaded = ext_jpa_find(member, 0) != 0;
    return 0;
}
