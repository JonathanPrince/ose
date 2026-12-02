/* omvsexec.c - OSE-103 external commands: LINK a registered module from the
** OSE load library only. SINGLE-USER LAB ONLY (ADR 0009).
**
** The module is LINKed (SVC 6) synchronously on the shell's own task, with
** the DCB of the library OMVS was CALLed from: TSO CALL attaches the program
** with that library as its task library, which MVS keeps in TCBJLB (TCB+X'28',
** IKJTCB tcbjlb, libc370 include/ibm/mvs/ikjtcb.h:219 at fcde4e88; observed
** non-zero in the guest). When TCBJLB is 0 (OMVS not CALLed from a library),
** external commands are refused: there is no library to confine LINK to.
**
** A DCB does not confine LINK to that library: OSE-103 guest run 2 LINKed
** IEFBR14 (registered in the test build, not in the OSE library) with the
** DCB, and it ran (RC 0), found elsewhere (the link pack area is the likely
** place; not identified). So the shell first issues BLDL against the same
** DCB (ext_in_library) and LINKs only a member found in that library ("z"
** byte DE_PRIVATE); otherwise it refuses without a LINK. LINK then takes the
** member from that library before the link pack area. Residual: the job pack
** area is searched before any library, so a module of the same name already
** loaded in this task chain would be used (single-user lab: accepted,
** recorded for review).
**
** LINK goes through libc370 __linkx (src/mvs/link/@@linkx.c), which turns
** LINK's error exit (S806 for a missing module, S106 ...) into a return
** value, inside try() (ESTAE), so that a module that ABENDs returns to the
** shell with its completion code instead of ending the shell.
**
** Arguments reach the module as an EXEC-style PARM: R1 -> A(X'80' + parm),
** parm = halfword length + text (the rest of the command line, at most 100
** characters, as for a batch PARM); libc370's @@CRT0 makes argv from it. A
** LINKed C module builds its own runtime on the shell's task and inherits
** only the heap subpool (libc370 docs/startup.md:29-33). Its environment is
** its own (SYSENV DD); the shell passes none (it has no variables yet).
**
** Authorization: the caller (omvs.c) clears JSCBAUTH and checks it before
** every LINK (card acceptance 6), so a module never runs authorized.
*/
#include <string.h>
#include <mvs/link.h>
#include <mvs/pds.h>
#include <mvs/recovery.h>
#include "omvs.h"

typedef struct {
    unsigned short len;
    char           text[EXT_PARM_MAX];
} PARM;

typedef struct {
    const char *member;
    void       *dcb;
    void       *plist;
    int         rc;
    unsigned    link_code;
} LINKREQ;

static PARM     g_parm;
static unsigned g_plist[1];

void *ext_library_dcb(void)
{
    unsigned char *tcb = (unsigned char *)(*(unsigned *)540 & 0x00FFFFFFU);  /* PSATOLD */

    return (void *)(*(unsigned *)(tcb + 0x28) & 0x00FFFFFFU);              /* TCBJLB */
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

static int do_link(LINKREQ *r)
{
    __linkx(r->member, r->dcb, r->plist, &r->rc, &r->link_code);
    return 0;
}

int ext_run(const char *member, void *dcb, const char *args, int *rc, unsigned *link_code)
{
    LINKREQ r;
    unsigned n = strlen(args);
    int trc;

    if (n > EXT_PARM_MAX)
        n = EXT_PARM_MAX;
    memcpy(g_parm.text, args, n);
    g_parm.len = (unsigned short)n;
    g_plist[0] = (unsigned)&g_parm | 0x80000000U;

    r.member = member;
    r.dcb = dcb;
    r.plist = g_plist;
    r.rc = -1;
    r.link_code = 0;
    trc = try(do_link, &r);
    *rc = r.rc;
    *link_code = r.link_code;
    return trc;
}
