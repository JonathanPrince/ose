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
** Nor does it LOAD by name (EPLOC=): BLDL and a LOAD by name are two separate
** searches, and the CDE afterwards records where the copy sits, not which
** data set it came from (review R103-1, round r2). The LOAD is bound to the
** directory entry BLDL returned (DE=). ext_run():
**   1. refuses when a contents directory entry (CDE) of that name is already
**      on a job pack queue (TCBJPQ of this task or of the job step task): the
**      shell cannot tell where such a copy came from;
**   2. BLDL against the library's DCB must find the member there, in a
**      private library (Z byte 0), as a full 76-byte directory entry with the
**      load module's user data (ext_bldl);
**   3. LOAD DE=,DCB= with that entry and that DCB (ext_load_de): the
**      directory entry, not the name, says what to fetch. The operand is in
**      the pinned MVS 3.8j LOAD macro (maclib370 maclib/LOAD.macro: R0 = minus
**      the entry's address, R1 = the DCB, SVC 8). That the fetch follows the
**      entry's TTR is not taken from a manual (none is pinned): the guest test
**      `_swap` gives HELLO's entry OSEJSCB's TTR and user data, and OSEJSCB's
**      code is what runs under the name HELLO;
**   4. the CDE the LOAD made must be on a job pack queue, marked CDJPA ("module
**      is in job pack area"), not a minor CDE, not NIP/LPA, with the entry
**      point LOAD returned (IHACDE fields, libc370 include/ibm/mvs/ihacde.h).
**      Step 1 showed no such CDE before, so this is a new copy in the job
**      pack area, at the entry point of what LOAD fetched for that entry.
**      Otherwise the copy is deleted and the command refused;
**   5. call that copy at its entry point (BALR, libc370 __call) inside try()
**      (ESTAE), with the PARM, so an ABEND returns to the shell;
**   6. DELETE it; a copy still on the queue afterwards makes the next run
**      refuse at step 1 (fail closed).
** Steps 1-4 and 6 cost one BLDL, LOAD and DELETE per command.
**
** Not covered: the library changing between BLDL and LOAD (a member replaced
** or the data set compressed in between, by its owner); and another task of
** the same job step loading that name between steps 1 and 4. In the
** single-user lab neither happens; both are recorded on the card.
**
** Calling by BALR instead of LINK: the module runs on the shell's task and
** request block, like a subroutine. A libc370 C module builds its own runtime
** (PPA/CRT/GRT) from its @@CRT0 and gives the caller's back at exit (libc370
** docs/startup.md:29-33, written for LINK; that it holds for a BALR call is
** what the guest test checks: hello, its exit code, and an ABEND).
**
** Arguments reach the module as an EXEC-style PARM: R1 -> A(X'80' + parm),
** parm = halfword length + text (the rest of the command line, at most 100
** characters, as for a batch PARM; omvs.c refuses longer). The environment:
** omvs.c gives ext_run() an environment block, which goes in as word 2 of
** the list, with the X'80' end mark (OSE-104 acceptance 4,
** src/cmds/oseenv.h); word 1 then has no end mark.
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
static unsigned g_plist[2];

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

/* BLDL member in dcb's library into *de (the full 76-byte entry, with the
** load module's directory user data). 1 found in a private library, 0 not
** there, -1 BLDL error. */
static int ext_bldl(const char *member, void *dcb, DE76 *de)
{
    BLDL b;
    int i, rc;

    memset(&b, 0, sizeof b);
    b.ff = 1;
    b.ll = sizeof(DE76);
    memset(b.de76[0].name, ' ', 8);
    for (i = 0; i < 8 && member[i]; i++)
        b.de76[0].name[i] = member[i];
    rc = __bldl(&b, dcb);
    if (rc == 4)
        return 0;                       /* not in this library */
    if (rc != 0)
        return -1;
    memcpy(de, &b.de76[0], sizeof *de);
    return de->z == DE_PRIVATE ? 1 : 0;
}

int ext_in_library(const char *member, void *dcb)
{
    DE76 de;

    return ext_bldl(member, dcb, &de);
}

/* LOAD DE=,DCB= with the return-code option (what the pinned LOAD macro
** generates for DE=,DCB=,ERRET=: R0 negative = the entry, R1 = the DCB with
** X'80000000', SVC 8, then R15 non-zero is a failure). On success R0 is the
** entry point; on failure R1 holds the completion code (X'806' ...), R15 the
** reason, as libc370 __loadx reads them. */
static void *ext_load_de(DE76 *de, void *dcb, unsigned *load_code)
{
    unsigned r0 = 0U - A24(de);
    unsigned r1 = A24(dcb) | 0x80000000U;
    unsigned epa = 0, info = 0, rsn = 0;

    __asm__("LR\t0,%3\n\t"
            "LR\t1,%4\n\t"
            "SVC\t8              LOAD DE=,DCB=\n\t"
            "LR\t%0,0\n\t"
            "LR\t%1,1\n\t"
            "LR\t%2,15"
            : "=r"(epa), "=r"(info), "=r"(rsn)
            : "r"(r0), "r"(r1)
            : "0", "1", "14", "15", "memory");
    if (rsn != 0) {
        *load_code = info ? info : rsn;
        return 0;
    }
    *load_code = 0;
    return (void *)epa;
}

/* Test hooks only: LOAD by name (EPLOC=), used by _preload to put a copy in
** the job pack area. The shell's own command path never loads by name. */
void *ext_load(const char *member, void *dcb, unsigned *load_code)
{
    unsigned size = 0, reason = 0;
    char ac = 0;

    *load_code = 0;
    return __loadx(dcb, member, &size, &ac, load_code, &reason);
}

#ifdef OMVS_TEST_HOOKS
/* _swap A B: the next command for module A runs with A's directory entry but
** B's TTR, concatenation number, Z, C and user data (the name stays A). If
** LOAD DE= fetches by the entry, B's code runs under the name A. One-shot. */
static char g_swap_for[9], g_swap_from[9];

int ext_test_swap(const char *a, const char *b)
{
    DE76 de;

    if (strlen(a) > 8 || strlen(b) > 8 || ext_bldl(b, ext_library_dcb(), &de) != 1)
        return -1;
    strcpy(g_swap_for, a);
    strcpy(g_swap_from, b);
    return 0;
}

static void swap_entry(const char *member, void *dcb, DE76 *de)
{
    DE76 other;

    if (g_swap_for[0] && strcmp(member, g_swap_for) == 0) {
        if (ext_bldl(g_swap_from, dcb, &other) == 1)
            memcpy(de->ttr, other.ttr, sizeof *de - sizeof de->name);
        g_swap_for[0] = '\0';
    }
}
#endif

static int do_call(CALLREQ *r)
{
    r->rc = __call(r->epa, r->plist);
    return 0;
}

/* OSE-103 steps 1-4 on the calling task: refuse a copy already loaded,
** BLDL, LOAD DE=,DCB=, CDE check. Returns 0 (EXT_RAN) with *epa set, or
** EXT_*; res->load_code is set. Shared by ext_run and the OSE-203 spawn
** path (src/process/prspawn.c), which runs the copy on a subtask. */
int ext_prepare(const char *member, void *dcb, EXTRES *res, void **epa_out)
{
    CDE *c;
    DE76 de;
    void *epa;

    *epa_out = 0;
    if (ext_jpa_find(member, 0))
        return res->refused = EXT_IN_JPA;
    if (ext_bldl(member, dcb, &de) != 1)
        return res->refused = EXT_NOT_IN_LIBRARY;
#ifdef OMVS_TEST_HOOKS
    swap_entry(member, dcb, &de);
#endif
    epa = ext_load_de(&de, dcb, &res->load_code);
    if (!epa)
        return res->refused = EXT_LOAD_FAILED;
    c = (CDE *)ext_jpa_find(member, 0);
    if (!c || !(c->CDATTR & CDJPA) || (c->CDATTR & (CDMIN | CDNIP))
        || A24(c->CDENTPT) != A24(epa)) {
        __delete(member);
        return res->refused = EXT_NOT_FETCHED;
    }
    *epa_out = epa;
    return res->refused = EXT_RAN;
}

/* Step 6: DELETE the copy; a copy still on the queue makes the next run
** refuse at step 1 (fail closed). */
void ext_unload(const char *member, EXTRES *res)
{
    res->delete_rc = __delete(member);
    res->left_loaded = ext_jpa_find(member, 0) != 0;
}

int ext_run(const char *member, void *dcb, const char *args, const void *env, EXTRES *res)
{
    CALLREQ r;
    void *epa;
    unsigned n = strlen(args);

    memset(res, 0, sizeof *res);
    res->rc = -1;
    if (ext_prepare(member, dcb, res, &epa) != EXT_RAN)
        return res->refused;

    if (n > EXT_PARM_MAX)
        n = EXT_PARM_MAX;
    memcpy(g_parm.text, args, n);
    g_parm.len = (unsigned short)n;
    if (env) {                          /* OSE-104: word 2 is the environment */
        g_plist[0] = (unsigned)&g_parm;
        g_plist[1] = (unsigned)env | 0x80000000U;
    } else {
        g_plist[0] = (unsigned)&g_parm | 0x80000000U;
    }
    r.epa = epa;
    r.plist = g_plist;
    r.rc = -1;
    res->ran = 1;
    res->abend = try(do_call, &r);
    res->rc = r.rc;
    ext_unload(member, res);
    return 0;
}
