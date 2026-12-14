/* prspawn.c - OSE-203 process prototype, the MVS part: spawn, wait and exit
** as subtasks of the OMVS shell (PM-C). SINGLE-USER LAB ONLY (ADR 0009,
** ADR 0013). Design: docs/research/2026-12-07-process-prototype-design.md.
**
** ose_spawn(), on the shell's task, in this order (every refusal before the
** slot is taken has no side effect, except IDENTIFY RC 0, design §1 step 4):
**   1. inputs: fds, argv (prargv.c), envp and cwd (prenv.c) into scratch;
**   2. path -> module through the registry (omvsreg.c);
**   3. JSCBAUTH clear (EPERM otherwise);
**   4. the CTHREAD binding check (prbind.c, the probes below): the only
**      binding gate; a failure latches spawn closed for the session;
**   5. room: a conditional GETMAIN of PR_ROOM bytes (EAGAIN otherwise);
**   6. a table slot (prtab.c) and its own storage (R203-5);
**   7. OSE-103 steps 1-4 (ext_prepare, omvsexec.c);
**   8. libc370 cthread_create_ex(pr_thread, slot): ATTACH EP=CTHREAD.
** The thread function (on the child task) calls the verified entry point in
** try() and reports through the slot's request object (prstat.c, R203-2).
**
** ose_waitpid() blocks on WAIT ECBLIST= over the children's end-of-task
** ECBs (libc370 ecb_waitlist) unless WNOHANG. Reap, on the shell's task:
** cthread_detach (never a live task), cthread_delete, DELETE (ext_unload).
** ose_end_all() DETACHes live children without STAE=YES (S13E, EXP-004
** end 4) and reaps every child.
**
** Pipes (OSE-204, docs/research/2026-12-10-bounded-pipe-design.md §4-§5):
** ose_spawn takes pipe-end handles in fds[0]/fds[1] and passes them in a
** descriptor map, word 3 of the R1 list. pr_thread closes the inherited
** ends after the module, inside a second try(), and records the result
** (pclose); the reap closes any end still open and, when pclose is not 1,
** wakes every peer even of an end already closed (R204-1, R204-5).
** ose_end_all sets FORCED on every pipe before its first DETACH, and marks
** a DETACHed child's ends closed without waking anyone (H-P1).
**
** TTY (OSE-210, docs/research/2026-12-12-omvs-full-screen-design.md §7):
** while the shell owns the full screen (ose_tset with a session), every
** terminal descriptor of a new child is a TTY entry (eye OSEFDM03) naming
** the child's attachment; a child with a TTY fd 1 or 2 gets its own output
** ring (an OSE-204 pipe object it alone writes and the shell alone reads).
** pr_thread's second try() closes the ring's write end; end_one sets
** FORCED on the ring (and rforced for the input reader) before DETACH;
** the reap drains what is left into the shell's sink, then frees ring and
** attachment, so no POST reaches freed storage (design §7 cleanup).
**
** Children run unauthorized and have no file access (design §5). The shell
** (omvs.c) opens no SVC 244 window while ose_children() > 0 (design §2).
*/
#include <stdlib.h>
#include <string.h>
#include <ibm/mvs/ihacde.h>
#include <mvs/ecb.h>
#include <mvs/link.h>
#include <mvs/recovery.h>
#include <mvs/thread.h>
#include "../omvs/omvs.h"
#include "../cmds/oseenv.h"
#include "../ipc/osepipe.h"
#include "../ipc/osetty.h"
#include "process.h"

#define A24(x) ((unsigned)(x) & 0x00FFFFFFU)
#define PR_ROOM (512U * 1024U)          /* proposed threshold, design §5 */

typedef struct {
    unsigned short len;
    char           text[PR_PARM_MAX];
} PR_PARMAREA;

typedef struct {
    PR_PARMAREA  parm;
    unsigned     plist[3];
    PR_REQ       req;
    CTHDTASK    *task;
    EXTRES       ext;
    unsigned     drv_entry;             /* H-C4: R15 at the driver's entry */
    unsigned     rbstab;                /* H-C5 oracle (test build)        */
    unsigned     rbcde;
    int          forced;                /* ose_end_all reached its DETACH  */
    int          detach_rc;
    int          pipes;                 /* OSE-204: the map has a pipe end */
                                        /* (OSE-208: NULL is not a pipe)   */
    int          pclose;                /* 1 closed, 0 ABENDed, -1 not reached */
    unsigned     pclose_code;           /* try()'s code when pclose is 0   */
    int          phook;                 /* test build: U3908 seam, or 0    */
    OSE_TTYA    *att;                   /* OSE-210: TTY fds, or 0          */
    OSE_PIPE    *ring;                  /* OSE-210: its output ring, or 0  */
    OSE_FDMAP    fdmap;                 /* word 3 (OSE-204, design §5)     */
    unsigned char env[OSE_ENVBLK_MAX];
} PR_MVS;

static PR_TAB   g_tab;
static int      g_init;
static PR_BIND  g_bind;
static int      g_abnormal;             /* abnormal ends so far            */
static int      g_last_pid;
static char     g_why[120];             /* detail of the last refusal      */
static unsigned g_bind_cde;             /* the CTHREAD CDE the walk found  */
static unsigned g_bind_shell;           /* the shell's major CDE it found   */
static int      g_detach_rc = -1;       /* ose_end_all's last DETACH RC    */
static unsigned g_last_rbcde, g_last_rbstab, g_last_drv; /* last child's  */
static unsigned g_last_comp;
static unsigned char g_scratch[OSE_ENVBLK_MAX];
static SPT_TAB  g_pipes;                /* OSE-204: the shell's pipes      */
static int      g_pcf;                  /* failed pipe cleanups (pclose 0) */
static int      g_rpab;                 /* reap POSTs that ABENDed (caught) */
static OSE_TTYS *g_sess;                /* OSE-210: full screen, or 0      */
static unsigned g_gen;                  /* the generation of the next spawn */
static void   (*g_sink)(int pid, const unsigned char *b, unsigned n, void *ctx);
static void    *g_sinkctx;

extern int cthread_driver(void) asm("CTHREAD");    /* V(CTHREAD) */

#ifdef OMVS_TEST_HOOKS
static int g_hook;                      /* one-shot, see ose_test_hook    */
static int g_phook_seam, g_phook_end;   /* one-shot, see ose_phook         */
#endif

static void *pipe_alloc(unsigned long n)
{
    return calloc(1, n);              /* the shell's subpool 0, as the slots */
}

static void pipe_release(void *p)
{
    free(p);
}

static void init(void)
{
    if (!g_init) {
        prt_init(&g_tab);
        spt_init(&g_pipes, pipe_alloc, pipe_release);
        g_init = 1;
    }
}

static unsigned char *cur_tcb(void)
{
    return (unsigned char *)A24(*(unsigned *)540);                    /* PSATOLD */
}

/* ---- the binding probes (design §1 steps 1-2) */

static unsigned driver_addr(void)
{
#ifdef OMVS_TEST_HOOKS
    if (g_hook == 4)                    /* address hook: expect another address */
        return A24((unsigned)cthread_driver + 2);
#endif
    return A24((unsigned)cthread_driver);
}

typedef struct {
    unsigned entry;
    int      rc;
} IDREQ;

static int do_identify(IDREQ *r)
{
    static const char name[8] = "CTHREAD ";
    int rc;

    __asm__("LR\t0,%1\n\t"
            "LR\t1,%2\n\t"
            "SVC\t41              IDENTIFY EPLOC=(0),ENTRY=(1)\n\t"
            "LR\t%0,15"
            : "=r"(rc)
            : "r"(name), "r"(r->entry)
            : "0", "1", "14", "15", "memory");
    r->rc = rc;
    return 0;
}

static int probe_identify(void *ctx)
{
    IDREQ r;
    int code;

    (void)ctx;
    r.entry = A24((unsigned)cthread_driver);
    r.rc = -1;
    code = try(do_identify, &r);
    if (code)                           /* an ABEND of SVC 41: refused */
        return 0x10000 | (code & 0xFFFF);
    return r.rc;
}

static int is_name(const unsigned char *n, const char *want)
{
    char pad[8];
    int i;

    memset(pad, ' ', 8);
    for (i = 0; i < 8 && want[i]; i++)
        pad[i] = want[i];
    return memcmp(n, pad, 8) == 0;
}

/* One job pack queue (TCBJPQ, TCB+X'2C'): the CTHREAD CDEs and the major
** CDEs that are the shell's own module (pr_bshell). Returns 1 if the chain
** ended (null) within PR_WALK_MAX CDEs, 0 if not (a cycle or a damaged
** chain): the check then refuses (R203-12). */
static int walk_queue(unsigned char *tcb, PR_BINDCDE *o, CDE **first)
{
    CDE *c;
    XTLST *x;
    int n = 0;

    for (c = (CDE *)A24(*(unsigned *)(tcb + 0x2C)); c; c = (CDE *)A24(c->CDCHAIN)) {
        if (++n > PR_WALK_MAX)
            return 0;
        if (!(c->CDATTR & CDMIN) && (c->CDATTR2 & CDXLE)) {
            x = (XTLST *)A24(c->CDXLMJP);
            if (x && pr_bshell(c->CDNAME, c->CDATTR, c->CDATTR2, x->xtlnrfac,
                               x->xtlmsbaa, x->xtlmsbla, o->expect)) {
                o->shells++;
                o->shell = A24(c);
            }
        }
        if (!is_name(c->CDNAME, "CTHREAD"))
            continue;
        if (o->count++ == 0) {
            *first = c;
            o->minor = (c->CDATTR & CDMIN) != 0;
            o->entpt = A24(c->CDENTPT);
            o->major = o->minor ? A24(c->CDXLMJP) : 0;
        }
    }
    return 1;
}

static void probe_walk(void *ctx, PR_BINDCDE *o)
{
    unsigned char *tcb = cur_tcb();
    unsigned char *js = (unsigned char *)A24(*(unsigned *)(tcb + 0x7C));   /* TCBJSTCB */
    CDE *first = 0;
    int done;

    (void)ctx;
    o->expect = driver_addr();          /* pr_bshell needs it during the walk */
    done = walk_queue(tcb, o, &first);
    if (done && js && js != tcb)
        done = walk_queue(js, o, &first);
    o->walk_done = done;
    g_bind_cde = A24(first);
    g_bind_shell = o->shell;
}

/* ---- the child: the thread function (design §1, §5) */

static int do_call(PR_REQ *r)
{
    r->rc = __call(r->epa, r->plist);
    return 0;
}

/* OSE-204: close every inherited pipe end (design §4), on the child's task
** after the module, so the peer wakes before the task ends. An end the
** module closed completely has its DONE bit and wakes nobody; an end it
** closed only up to the flag (an ABEND in close, R204-10) or not at all is
** completed here: osp_finish wakes the peer and sets DONE. Test build:
** U3908 at seam 1 (before the flag) or seam 2 (after the flag, before the
** wake). */
static int do_pclose(PR_MVS *m)
{
    const OSP_OPS *o = osp_mvsops();
    OSE_PIPE *p;
    int fd, end, set;

    for (fd = 0; fd < OSE_FDM_COUNT; fd++) {
        /* OSE-208 R208-3: pipe ends only; TERM, NULL and any other value
        ** are skipped, so osp_setf never sees a null pointer */
        if (!osp_mapend(&m->fdmap, fd, &p, &end))
            continue;
#ifdef OMVS_TEST_HOOKS
        if (m->phook == 1)
            __asm__("ABEND\t3908" : : : "0", "1", "14", "15", "memory");
#endif
        set = osp_setf(p, end == OSP_WRITE ? OSP_WCLOSED : OSP_RCLOSED, o);
#ifdef OMVS_TEST_HOOKS
        if (set && m->phook == 2)
            __asm__("ABEND\t3908" : : : "0", "1", "14", "15", "memory");
#endif
        (void)set;
        osp_finish(p, end, o);          /* a no-op when DONE */
    }
    if (m->ring) {                      /* OSE-210: the output ring's write end */
        osp_setf(m->ring, OSP_WCLOSED, o);
        osp_finish(m->ring, OSP_WRITE, o);  /* the shell never waits: no POST */
    }
    return 0;
}

static int pr_thread(void *arg1, void *arg2)
{
    PR_MVS *m = (PR_MVS *)arg1;
    unsigned *sa;

    (void)arg2;
    /* H-C4, diagnostic only (design §1): this function's save area chains
    ** back to the driver's (CTHDSTK), and that one to the save area the
    ** driver was entered with, whose word +16 is R15 at entry
    ** (@@cthrd.asm:24-35). Not a gate: a foreign driver controls whether
    ** this runs at all (R203-8). */
    __asm__("LR\t%0,13" : "=r"(sa));
    sa = (unsigned *)A24(sa[1]);
    if (sa)
        sa = (unsigned *)A24(sa[1]);
    m->drv_entry = sa ? A24(sa[4]) : 0;
#ifdef OMVS_TEST_HOOKS
    {   /* H-C5 oracle, test build only: the current RB and its RBCDE1
        ** (IKJRB: RBSTAB1 at +X'0A', RBCDE = ORG RBEP at +X'0C'; libc370
        ** iharb.h; IKJTCB TCBRBP at +0) */
        unsigned char *rb = (unsigned char *)A24(*(unsigned *)cur_tcb());
        m->rbstab = rb ? rb[0x0A] : 0xFFFFFFFFU;
        m->rbcde = rb ? A24(*(unsigned *)(rb + 0x0C)) : 0;
    }
#endif
    if (m->drv_entry != A24((unsigned)cthread_driver)) {
        m->req.mismatch = 1;
        m->req.done = 1;
        return 0;
    }
#ifdef OMVS_TEST_HOOKS
    if (m->req.try_rc == -99) {         /* hook 1: as if try() failed */
        m->req.done = 1;
        return 0;
    }
    if (m->req.try_rc == -98)           /* hook 2: ABEND outside try() */
        __asm__("ABEND\t43" : : : "0", "1", "14", "15", "memory");
#endif
    m->req.try_rc = try(do_call, &m->req);
    m->req.done = 1;
    if (m->pipes || m->ring) {          /* OSE-204: a second try() (design §4) */
        int code = try(do_pclose, m);

        m->pclose_code = (unsigned)code;
        m->pclose = code == 0;
    }
    return 0;
}

/* ---- storage room */

static int room(void)
{
    unsigned sp = 0, len = PR_ROOM;
    void *addr = 0;
    int rc = 0, frc = 0;

    __asm__("GETMAIN RC,LV=(%2),SP=(%3)\n\t"
            "LR\t%0,15\n\t"
            "LR\t%1,1"
            : "=r"(rc), "=r"(addr)
            : "r"(len), "r"(sp)
            : "0", "1", "14", "15", "memory");
    if (rc != 0)
        return 0;
    __asm__("FREEMAIN RC,A=(%1),LV=(%2),SP=(%3)\n\t"
            "LR\t%0,15"
            : "=r"(frc)
            : "r"(addr), "r"(len), "r"(sp)
            : "0", "1", "14", "15", "memory");
    return frc == 0;
}

/* ---- spawn */

static int refuse(int e, const char *why)
{
    strncpy(g_why, why, sizeof g_why - 1);
    g_why[sizeof g_why - 1] = '\0';
    return e;
}

int ose_spawn(int *pid, const char *path, char *const argv[], char *const envp[],
              const char *cwd, const int fds[3])
{
    char text[PR_PARM_MAX];
    unsigned len;
    const char *member;
    void *dcb, *epa;
    PR_MVS *m;
    PR_BINDOPS ops;
    OSE_PIPE *pp[2] = {0, 0};
    int rc, envlen, i, why, err, k, end, null0 = 0, tty[3] = {0, 0, 0};

    init();
    *pid = 0;
    g_why[0] = '\0';
    /* 1. inputs: no side effect. fds[0] the terminal, a read end the
    ** shell holds (OSE-204) or OSE_SPAWN_NULL (OSE-208), fds[1] the
    ** terminal or a write end */
    if (fds) {
        if (fds[2] != 2)
            return refuse(ENOTSUP, "descriptors other than the terminal");
        for (k = 0; k < 2; k++) {
            if (fds[k] == k)
                continue;
            if (fds[k] == OSE_SPAWN_NULL) {
                if (k != 0)
                    return refuse(ENOTSUP, "only fd 0 can read end of file");
                null0 = 1;
                continue;
            }
            if (fds[k] < OSP_HBASE)
                return refuse(ENOTSUP, "descriptors other than the terminal or a pipe");
            if (!spt_held(&g_pipes, fds[k], &pp[k], &end))
                return refuse(EBADF, "a pipe end the shell no longer holds");
            if (end != (k == 0 ? OSP_READ : OSP_WRITE))
                return refuse(ENOTSUP, "fd 0 must be a read end and fd 1 a write end");
        }
    }
    /* OSE-210: under the full screen the terminal descriptors are TTY */
    if (g_sess) {
        for (k = 0; k < 3; k++)
            tty[k] = !fds || fds[k] == k;
        if (tty[0] && g_gen == 0)
            return refuse(ENOTSUP, "a terminal fd 0 only for a foreground job");
        if (tty[0])
            for (k = 0; k < PR_SLOTS; k++)
                if (g_tab.slot[k].state != PR_FREE && g_tab.slot[k].mvs
                    && ((PR_MVS *)g_tab.slot[k].mvs)->att
                    && ((PR_MVS *)g_tab.slot[k].mvs)->att->gen == g_gen
                    && (((PR_MVS *)g_tab.slot[k].mvs)->att->flags & OTTY_AREADER))
                    return refuse(ENOTSUP, "a second terminal reader in one job");
    }
    rc = pr_argv_parm(argv, text, &len);
    if (rc)
        return refuse(rc, rc == E2BIG ? "more than 49 words or 100 characters" : "a word contains a double quote");
    envlen = pr_env_build(g_scratch, sizeof g_scratch, envp, cwd);
    if (envlen < 0)
        return refuse(-envlen, -envlen == E2BIG ? "environment or cwd too large" : "invalid environment or cwd");
    /* 2. the registry */
    member = reg_resolve(path, 0);
    if (!member)
        return refuse(ENOENT, "not registered");
    dcb = ext_library_dcb();
    if (!dcb)
        return refuse(EACCES, "no OSE load library");
    /* 3. never with JSCBAUTH set */
    if (auth_jscb())
        return refuse(EPERM, "JSCBAUTH is set");
    /* 4. the binding gate */
    ops.identify = probe_identify;
    ops.walk = probe_walk;
    ops.ctx = 0;
#ifdef OMVS_TEST_HOOKS
    if (g_hook == 3) {                  /* calibration: bypass the gate once */
        g_hook = 0;
        why = PR_BIND_OK;
    } else
#endif
    why = pr_bcheck(&g_bind, &ops);
#ifdef OMVS_TEST_HOOKS
    if (g_hook == 4)
        g_hook = 0;
#endif
    if (why != PR_BIND_OK)
        return refuse(EACCES, pr_bwhy(why));
    /* 5. room */
    if (!room())
        return refuse(EAGAIN, "less than 512 KiB of private storage free");
    /* 6. a slot and its own storage */
    i = prt_alloc(&g_tab, member, &err);
    if (i < 0)
        return refuse(err, err == EAGAIN ? "process table full, or module already running" : "bad module name");
    m = (PR_MVS *)calloc(1, sizeof *m);
    if (!m) {
        prt_set(&g_tab, i, PR_FREE);
        return refuse(EAGAIN, "no storage for the process slot");
    }
    g_tab.slot[i].mvs = m;
    if (tty[0] || tty[1] || tty[2]) {   /* OSE-210: attachment and ring */
        m->att = (OSE_TTYA *)calloc(1, sizeof *m->att);
        if (m->att && (tty[1] || tty[2])) {
            m->ring = (OSE_PIPE *)calloc(1, sizeof *m->ring);
            if (m->ring)
                osp_init(m->ring);
        }
        if (!m->att || ((tty[1] || tty[2]) && !m->ring)) {
            free(m->ring);
            free(m->att);
            free(m);
            prt_set(&g_tab, i, PR_FREE);
            return refuse(EAGAIN, "no storage for the terminal channel");
        }
        ott_ainit(m->att, g_sess, 0, g_gen, m->ring, tty[0]);
    }
    /* 7. OSE-103 steps 1-4 */
    if (ext_prepare(member, dcb, &m->ext, &epa) != EXT_RAN) {
        rc = m->ext.refused;
        free(m->ring);
        free(m->att);
        free(m);
        prt_set(&g_tab, i, PR_FREE);
        return refuse(EACCES, rc == EXT_IN_JPA ? "a module of that name is already loaded"
                              : rc == EXT_NOT_IN_LIBRARY ? "module not in the OSE library"
                              : rc == EXT_LOAD_FAILED ? "module could not be loaded"
                              : "module did not come from the OSE library");
    }
    memcpy(m->parm.text, text, len);
    m->parm.len = (unsigned short)len;
    memcpy(m->env, g_scratch, (unsigned)envlen);
    m->plist[0] = (unsigned)&m->parm;
    m->plist[1] = (unsigned)m->env | 0x80000000U;
    m->pclose = -1;
    osp_mapinit(&m->fdmap);             /* written once, before the ATTACH */
    for (k = 0; k < 2; k++)
        if (pp[k]) {
            m->fdmap.ent[k].kind = k == 0 ? OSE_FDK_PIPER : OSE_FDK_PIPEW;
            m->fdmap.ent[k].pipe = pp[k];
            m->pipes = 1;
        }
    if (null0)                          /* OSE-208 D2 (a): OSEFDM02 only now */
        osp_mapnull(&m->fdmap);
    for (k = 0; k < 3; k++)             /* OSE-210: OSEFDM03 only now */
        if (tty[k])
            osp_maptty(&m->fdmap, k, m->att);
    /* word 3: A(map)+X'80' (OSE-204 design §5). OSE-208: for every child,
    ** not only one given a pipe end, so that libose can tell a TERM entry
    ** (the shell's terminal) from no map (batch, a direct CALL: closed). */
    m->plist[1] = (unsigned)m->env;
    m->plist[2] = (unsigned)&m->fdmap | 0x80000000U;
#ifdef OMVS_TEST_HOOKS
    if (g_phook_seam && pp[g_phook_end == OSP_WRITE]) {
        m->phook = g_phook_seam;
        g_phook_seam = 0;
    }
#endif
    m->req.epa = epa;
    m->req.plist = m->plist;
    m->req.rc = -1;
#ifdef OMVS_TEST_HOOKS
    if (g_hook == 1 || g_hook == 2) {
        m->req.try_rc = g_hook == 1 ? -99 : -98;
        g_hook = 0;
    }
#endif
    /* 8. the subtask */
    m->task = cthread_create_ex(pr_thread, m, 0, 0);
    if (!m->task) {
        ext_unload(member, &m->ext);
        free(m->ring);
        free(m->att);
        free(m);
        prt_set(&g_tab, i, PR_FREE);
        return refuse(EAGAIN, "ATTACH failed");
    }
    prt_set(&g_tab, i, PR_RUNNING);
    *pid = g_last_pid = g_tab.slot[i].pid;
    if (m->att)
        m->att->pid = *pid;             /* diagnostic; the child reads no pid */
    for (k = 0; k < 2; k++)             /* consumed: the child holds them now */
        if (pp[k]) {
            spt_give(&g_pipes, fds[k], i);
            if (k == 0)
                pp[k]->rpid = *pid;
            else
                pp[k]->wpid = *pid;
        }
    return 0;
}

int ose_pipnew(int *rd, int *wr)
{
    init();
    return spt_new(&g_pipes, rd, wr);
}

int ose_pipcls(int h)
{
    init();
    return spt_drop(&g_pipes, h, osp_mvsops());
}

/* ---- wait and reap */

static void poll_ended(void)
{
    int i;
    PR_SLOT *s;
    PR_MVS *m;

    for (i = 0; i < PR_SLOTS; i++) {
        s = &g_tab.slot[i];
        if (s->state != PR_RUNNING)
            continue;
        m = (PR_MVS *)s->mvs;
        if (!(m->task->termecb & PR_ECB_POSTED))
            continue;
        s->status = pr_status(m->task->termecb, &m->req, &s->end);
        s->end.pclose = m->pipes ? m->pclose : -1;
        s->end.pclose_code = m->pclose_code;
        if (s->end.how == PR_END_ABEND)
            g_abnormal++;
        g_last_comp = s->end.comp;
        g_last_rbcde = m->rbcde;
        g_last_rbstab = m->rbstab;
        g_last_drv = m->drv_entry;
        prt_set(&g_tab, i, PR_EXITED);
    }
}

/* The reap's wake (R204-10): only toward a child whose task has not
** ended (spt_reap), and the POST itself inside try(), so that an ECB that
** went stale in between (H-P1: ABEND S202) cannot end the shell. */
static int reap_alive(int j)
{
    PR_MVS *m;

    if (j < 0 || j >= PR_SLOTS || g_tab.slot[j].state != PR_RUNNING)
        return 0;
    m = (PR_MVS *)g_tab.slot[j].mvs;
    return m != 0 && m->task != 0 && !(m->task->termecb & PR_ECB_POSTED);
}

static int reap_post1(unsigned *ecb)
{
    const OSP_OPS *o = osp_mvsops();

    o->post(ecb, o->ctx);
    return 0;
}

static void reap_post(unsigned *ecb, void *ctx)
{
    (void)ctx;
    if (try(reap_post1, ecb) != 0)
        g_rpab++;
}

static const OSP_OPS *reap_ops(void)
{
    static OSP_OPS ops;

    if (!ops.cas) {
        ops = *osp_mvsops();
        ops.post = reap_post;
    }
    return &ops;
}

static void reap(int i)
{
    PR_SLOT *s = &g_tab.slot[i];
    PR_MVS *m = (PR_MVS *)s->mvs;

    if (!m->forced || m->detach_rc != 0)   /* not DETACHed by ose_end_all */
        m->detach_rc = cthread_detach(m->task);
    if (m->pipes) {                     /* OSE-204: the reap fallback (design §4) */
        if (m->pclose == 0 && !m->forced)
            g_pcf++;
        spt_reap(&g_pipes, i, m->pclose == 1, reap_alive, reap_ops());
    }
    if (m->ring) {                      /* OSE-210: the rest of its output */
        unsigned char b[512];
        unsigned k;

        while ((k = ott_drain(m->ring, b, sizeof b, osp_mvsops())) > 0)
            if (g_sink)
                g_sink(s->pid, b, k, g_sinkctx);
        free(m->ring);                  /* its task has ended: nobody waits */
    }
    free(m->att);
    cthread_delete(&m->task);
    ext_unload(s->module, &m->ext);
    free(m);
    prt_set(&g_tab, i, PR_FREE);
}

int ose_waitpid(int pid, int *status, int options, PR_EXIT *info)
{
    ECB *list[PR_SLOTS];
    int i, n, got;

    init();
    for (;;) {
        poll_ended();
        i = prt_exited(&g_tab, pid);
        if (i >= 0) {
            got = g_tab.slot[i].pid;
            if (status)
                *status = g_tab.slot[i].status;
            if (info)
                *info = g_tab.slot[i].end;
            reap(i);
            return got;
        }
        if (pid == -1 ? prt_count(&g_tab, -1) == 0 : prt_find(&g_tab, pid) < 0) {
            errno = ECHILD;
            return -1;
        }
        if (options & PR_WNOHANG)
            return 0;
        for (i = n = 0; i < PR_SLOTS; i++)
            if (g_tab.slot[i].state == PR_RUNNING && (pid == -1 || g_tab.slot[i].pid == pid))
                list[n++] = &((PR_MVS *)g_tab.slot[i].mvs)->task->termecb;
        if (n == 0) {
            errno = ECHILD;
            return -1;
        }
        list[n - 1] = (ECB *)((unsigned)list[n - 1] | 0x80000000U);
        ecb_waitlist(list);
    }
}

static int in_job(const int *pids, int n, int pid)
{
    int j;

    for (j = 0; j < n; j++)
        if (pids[j] > 0 && pids[j] == pid)
            return 1;
    return 0;
}

/* OSE-209: ose_waitpid over a foreground job's pids only (design note
** 2026-12-13 §5): never reaps an unlisted pid. */
int ose_wset(const int *pids, int n, int *status, int options, PR_EXIT *info)
{
    ECB *list[PR_SLOTS];
    int i, c, got;

    init();
    for (;;) {
        poll_ended();
        i = prt_xset(&g_tab, pids, n);
        if (i >= 0) {
            got = g_tab.slot[i].pid;
            if (status)
                *status = g_tab.slot[i].status;
            if (info)
                *info = g_tab.slot[i].end;
            reap(i);
            return got;
        }
        if (prt_nset(&g_tab, pids, n, -1) == 0) {
            errno = ECHILD;
            return -1;
        }
        if (options & PR_WNOHANG)
            return 0;
        for (i = c = 0; i < PR_SLOTS; i++)
            if (g_tab.slot[i].state == PR_RUNNING && in_job(pids, n, g_tab.slot[i].pid))
                list[c++] = &((PR_MVS *)g_tab.slot[i].mvs)->task->termecb;
        if (c == 0) {
            errno = ECHILD;
            return -1;
        }
        list[c - 1] = (ECB *)((unsigned)list[c - 1] | 0x80000000U);
        ecb_waitlist(list);
    }
}

int ose_exit_info(int pid, PR_EXIT *e)
{
    int i;

    init();
    poll_ended();
    i = prt_find(&g_tab, pid);
    if (i < 0 || g_tab.slot[i].state != PR_EXITED)
        return -1;
    *e = g_tab.slot[i].end;
    return 0;
}

int ose_children(void)
{
    init();
    return prt_count(&g_tab, -1);
}

/* End every running child (design §4: the second exit, recovery, the fatal
** end). DETACH with the default STAE=NO ends an incomplete subtask and
** removes it; RC 0, "successful completion", is the only documented return
** for that form (GC28-0683-3 p. 113: RC 4 exists only for STAE=YES), and the
** only proof that the child is gone (reviews R203-13, R203-17). Any other RC
** is not expected and is treated as a failure, defensively: the child stays
** RUNNING with its CTHDTASK, stack, module and slot untouched, is not
** DETACHed again, and the result is -1. The failure that can happen is an
** ABEND of the DETACH: `forced` is set before the SVC, so a caller that
** recovers and calls again finds the slot forced, again gets -1, and must
** end fatally without opening an SVC 244 window. Otherwise the result is
** the number ended, and every ended child is reaped. The caller checks
** JSCBAUTH (R203-14). */
/* DETACH one RUNNING child i: 1 ended, 0 not (forced already, or DETACH RC
** not 0; the child stays RUNNING, untouched). The caller has set FORCED on
** every pipe the child holds. */
static int end_one(int i)
{
    PR_MVS *m = (PR_MVS *)g_tab.slot[i].mvs;
    void *tcb;
    int rc;

    if (m->forced)                      /* an earlier DETACH failed: unknown state */
        return 0;
    m->forced = 1;
    if (m->att)                         /* OSE-210: no POST to its ECBs from here */
        ott_force(m->att, osp_mvsops());
#ifdef OMVS_TEST_HOOKS
    if (g_hook == 5) {                  /* R203-17: ABEND at the DETACH, after forced */
        g_hook = 0;
        __asm__("ABEND\t3907" : : : "0", "1", "14", "15", "memory");
    }
#endif
    tcb = (void *)m->task->tcb;
    rc = -1;
    __asm__("DS\t0H\n\t"
            "DETACH (%1)\n\t"
            "ST\t15,%0"
            : "=m"(rc) : "r"(&tcb) : "0", "1", "14", "15", "memory");
    m->detach_rc = rc;
    g_detach_rc = rc;
    if (rc != 0)
        return 0;
    m->task->tcb = 0;                   /* gone: cthread_detach must not repeat it */
    spt_detached(&g_pipes, i, osp_mvsops());   /* closed, no wake (FORCED) */
    if (!(m->task->termecb & PR_ECB_POSTED))
        m->task->termecb = PR_ECB_POSTED | 0x13E000U;   /* not posted: record S13E */
    return 1;
}

int ose_end_all(void)
{
    int i, n = 0, failed = 0;

    init();
    poll_ended();
    if (prt_count(&g_tab, PR_RUNNING) > 0)
        spt_force(&g_pipes, osp_mvsops());  /* OSE-204: nobody posts from here on */
    for (i = 0; i < PR_SLOTS; i++) {
        if (g_tab.slot[i].state != PR_RUNNING)
            continue;
        if (end_one(i))
            n++;
        else
            failed = 1;
    }
    poll_ended();
    for (i = 0; i < PR_SLOTS; i++)
        if (g_tab.slot[i].state == PR_EXITED)
            reap(i);
    return failed ? -1 : n;
}

/* OSE-209, the approved OSE-204 extension (design note 2026-12-13 §4;
** human approval and review r3 conditions on the OSE-209 card). The
** invariant that replaces "every child is ended" for this path: every
** live holder of a forced pipe is ended. In order: (1) every listed pid is
** a child, else ECHILD; (2) spt_fset checks that no end of the listed
** children's pipes is held outside the list, else EBUSY; both before any
** change; (3) FORCED on those pipes before the first DETACH; (4) DETACH of
** each listed RUNNING child, a nonzero RC is a failure the caller treats
** as fatal; (5) only listed slots are reaped. */
int ose_endset(const int *pids, int n)
{
    int sl[PR_SLOTS], ns = 0, i, j, k, ended = 0, failed = 0;

    init();
    poll_ended();
    for (j = 0; j < n; j++) {
        if (pids[j] <= 0)
            continue;
        i = prt_find(&g_tab, pids[j]);
        if (i < 0) {
            errno = ECHILD;
            return -1;
        }
        for (k = 0; k < ns && sl[k] != i; k++)
            ;
        if (k == ns)
            sl[ns++] = i;
    }
    if (prt_nset(&g_tab, pids, n, PR_RUNNING) > 0) {
        if (spt_fset(&g_pipes, sl, ns, 0, osp_mvsops()) != 0) {
            errno = EBUSY;
            return -1;
        }
        for (k = 0; k < ns; k++) {
            if (g_tab.slot[sl[k]].state != PR_RUNNING)
                continue;
            if (end_one(sl[k]))
                ended++;
            else
                failed = 1;
        }
    }
    poll_ended();
    for (k = 0; k < ns; k++)
        if (g_tab.slot[sl[k]].state == PR_EXITED)
            reap(sl[k]);
    errno = 0;
    return failed ? -1 : ended;
}

/* ---- OSE-210: the terminal channel, for the full-screen shell */

void ose_tset(void *sess, unsigned gen)
{
    g_sess = (OSE_TTYS *)sess;
    g_gen = gen;
}

void ose_tsink(void (*sink)(int pid, const unsigned char *b, unsigned n, void *ctx), void *ctx)
{
    g_sink = sink;
    g_sinkctx = ctx;
}

unsigned ose_tdrain(unsigned max)
{
    unsigned char b[512];
    unsigned k, total = 0;
    PR_MVS *m;
    int i;

    init();
    for (i = 0; i < PR_SLOTS && total < max; i++) {
        if (g_tab.slot[i].state == PR_FREE || !(m = (PR_MVS *)g_tab.slot[i].mvs) || !m->ring)
            continue;
        while (total < max
               && (k = ott_drain(m->ring, b, max - total < sizeof b ? max - total : sizeof b,
                                 osp_mvsops())) > 0) {
            total += k;
            if (g_sink)
                g_sink(g_tab.slot[i].pid, b, k, g_sinkctx);
        }
    }
    return total;
}

int ose_tintr(unsigned gen)
{
    PR_MVS *m;
    int i, n = 0;

    init();
    if (gen == 0)
        return 0;
    for (i = 0; i < PR_SLOTS; i++)
        if (g_tab.slot[i].state == PR_RUNNING && (m = (PR_MVS *)g_tab.slot[i].mvs)
            && m->att && m->att->gen == gen && !m->forced) {
            ott_intr(m->att, osp_mvsops());
            n++;
        }
    return n;
}

void ose_thup(void)
{
    PR_MVS *m;
    int i;

    init();
    if (!g_sess)
        return;
    ott_hangup(g_sess, osp_mvsops());   /* first: a re-check sees it */
    for (i = 0; i < PR_SLOTS; i++)
        if (g_tab.slot[i].state == PR_RUNNING && (m = (PR_MVS *)g_tab.slot[i].mvs)
            && m->att && !m->forced)
            ott_hupw(m->att, osp_mvsops());
}

/* ---- status for the shell */

const char *ose_why_spawn(void)
{
    return g_why;
}

void ose_proc_status(PR_PSTAT *p)
{
    init();
    poll_ended();
    p->children = prt_count(&g_tab, -1);
    p->running = prt_count(&g_tab, PR_RUNNING);
    p->abnormal = g_abnormal;
    p->last_pid = g_last_pid;
    p->latched = g_bind.latched;
    p->bind_why = g_bind.why;
    p->bind_idrc = g_bind.idrc;
    p->identifies = g_bind.identifies;
    p->bind_cde = g_bind_cde;
    p->bind_shell = g_bind_shell;
    p->detach_rc = g_detach_rc;
    p->driver = A24((unsigned)cthread_driver);
    p->last_drv = g_last_drv;
    p->last_rbcde = g_last_rbcde;
    p->last_rbstab = g_last_rbstab;
    p->last_comp = g_last_comp;
    p->pipes = spt_live(&g_pipes);
    p->pipe_bytes = spt_bytes(&g_pipes, osp_mvsops());
    p->pcf = g_pcf;
    p->pipes_made = g_pipes.made;
    p->pipes_freed = g_pipes.freed;
    p->last_rwaits = g_pipes.last_rwaits;
    p->last_wwaits = g_pipes.last_wwaits;
    p->last_left = g_pipes.last_bytes;
    p->reap_post_abends = g_rpab;
}

#ifdef OMVS_TEST_HOOKS
/* One-shot hooks for the next spawn: 1 try() "fails" (module not called),
** 2 ABEND U0043 outside try(), 3 bypass the binding gate (H-C5
** calibration), 4 the gate expects another driver address (address test).
** 5 is for the next ose_end_all: ABEND U3907 where its DETACH would be
** issued, after the child is marked forced (review R203-17). */
void ose_test_hook(int n)
{
    g_hook = n;
}

void ose_phook(int seam, int end)
{
    g_phook_seam = seam;
    g_phook_end = end;
}

void *ose_pipobj(int h)
{
    OSE_PIPE *p = 0;

    init();
    return spt_held(&g_pipes, h, &p, 0) ? p : 0;
}
#endif
