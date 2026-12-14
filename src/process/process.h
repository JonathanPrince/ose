/* process.h - OSE-203 process prototype: spawn, wait and exit as subtasks of
** the OMVS shell (PM-C). SINGLE-USER LAB ONLY (ADR 0009, ADR 0013).
**
** Design: docs/research/2026-12-07-process-prototype-design.md (phase 1,
** reviewed r4). This header has two parts:
**   - the pure parts (no MVS dependency, host-tested by
**     tests/host/c-process/test_process.c): the argv PARM encoder, the
**     environment block builder, the CTHREAD binding decision, status
**     decoding and the process table;
**   - (later) the MVS part, ose_spawn/ose_waitpid/ose_exit_info.
*/
#ifndef OSE_PROCESS_H
#define OSE_PROCESS_H

#include <errno.h>
#include <signal.h>

#ifndef ENOTSUP
#define ENOTSUP EOPNOTSUPP              /* libc370 has only EOPNOTSUPP     */
#endif

#define PR_SLOTS      8                 /* process table slots (§4)        */
#define PR_PARM_MAX   100               /* PARM text, as EXT_PARM_MAX      */
#define PR_ARGS_MAX   49                /* words after argv[0] (@@start.c) */
#define PR_VALUE_MAX  200               /* SH_ENV_VALUE_MAX                */
#define PR_CWD_MAX    200               /* characters of cwd               */
#define PR_NOTRUN     126               /* exit status: the module did not run */

/* ---- prargv.c: argv[1..] -> the text of an EXEC PARM (design §3).
** Words are joined with single blanks; an empty word or one containing a
** blank is double-quoted; a word containing a double quote is EINVAL. More
** than PR_ARGS_MAX words, or more than PR_PARM_MAX characters, is E2BIG.
** argv[0] is not passed (libc370 sets it). text gets PR_PARM_MAX bytes, not
** NUL-terminated; *len its length. Returns 0 or an errno value; on error
** text and *len are unspecified. argv may be 0 (no words). */
int pr_argv_parm(char *const argv[], char *text, unsigned *len);

/* ---- prenv.c: the caller's envp and cwd -> an OSE environment block
** (src/cmds/oseenv.h; design §3, review R203-9).
**   envp: null-terminated "NAME=value" array, or 0 for none. Split at the
**     first '='. Name: a letter or '_', then letters, digits or '_', at most
**     OSE_ENV_NAME_MAX. Value at most PR_VALUE_MAX. Missing '=', bad name
**     or a name twice: EINVAL. Value too long: E2BIG.
**   cwd: 0 (no PWD added) or an absolute path ('/' first), at most
**     PR_CWD_MAX (E2BIG beyond; EINVAL if relative or empty). A non-null
**     cwd always wins: it replaces envp's PWD at that entry's place, or is
**     added after the last entry.
**   At most OSE_ENVBLK_COUNT variables and size (<= OSE_ENVBLK_MAX) bytes:
**   E2BIG beyond.
** Everything is checked before buf is written. Returns the block's length,
** or minus an errno value. */
int pr_env_build(void *buf, unsigned size, char *const envp[], const char *cwd);

/* ---- prbind.c: the pre-ATTACH CTHREAD binding check (design §1, R203-1,
** R203-7, R203-10). The MVS part supplies the two probes; the decision and
** the session latch are here so that every transition is host-tested. */
enum {
    PR_BIND_OK = 0,
    PR_BIND_IDRC,                       /* IDENTIFY did not return 4        */
    PR_BIND_COUNT,                      /* not exactly one CTHREAD CDE      */
    PR_BIND_NOTMINOR,                   /* the CDE is not a minor entry     */
    PR_BIND_ENTPT,                      /* CDENTPT is not V(CTHREAD)        */
    PR_BIND_MAJOR,                      /* its major CDE is not the shell's */
    PR_BIND_LATCHED,                    /* an earlier check failed          */
    PR_BIND_WALK                        /* a queue was not walked to its end
                                           within PR_WALK_MAX (R203-12)     */
};
#define PR_WALK_MAX   4096              /* CDEs per job pack queue          */
/* CDE attribute bits (IHACDE: CDATTR at +X'1C', CDATTR2 at +X'1D') */
#define PR_CDMIN      0x04              /* CDATTR: minor CDE                */
#define PR_CDJPA      0x02              /* CDATTR: module in the job pack area */
#define PR_CDXLE      0x20              /* CDATTR2: extent list built       */
typedef struct {
    int      walk_done;                 /* 1: every queue ended (null chain)
                                           within PR_WALK_MAX              */
    int      count;                     /* CDEs named CTHREAD on both queues */
    int      minor;                     /* the one found has CDMIN          */
    unsigned entpt;                     /* its CDENTPT (24-bit)             */
    unsigned expect;                    /* V(CTHREAD) (24-bit)              */
    unsigned major;                     /* its CDXLMJP: the major CDE (24-bit) */
    int      shells;                    /* major CDEs for which pr_bshell() is 1 */
    unsigned shell;                     /* the address of such a CDE        */
} PR_BINDCDE;
typedef struct {
    int latched;                        /* 1 after the first failure        */
    int why;                            /* PR_BIND_* of that failure        */
    int idrc;                           /* IDENTIFY's code at that failure  */
    int identifies;                     /* IDENTIFY calls (test counter)    */
} PR_BIND;
typedef struct {
    int  (*identify)(void *ctx);        /* IDENTIFY EP=CTHREAD,ENTRY=V(CTHREAD) */
    void (*walk)(void *ctx, PR_BINDCDE *out); /* both job pack queues      */
    void *ctx;
} PR_BINDOPS;
/* 1 if a CDE is the shell's own module (design §1 step 2, R203-12): a
** major (not CDMIN) in the job pack area (CDJPA), named OMVS or OMVST, with
** an extent list (CDXLE) of one extent that holds expect (V(CTHREAD), the
** shell's own driver code). name is the 8-byte CDNAME. */
int pr_bshell(const unsigned char *name, unsigned attr, unsigned attr2, unsigned extents,
              unsigned xladdr, unsigned xllen, unsigned expect);
int pr_bdecide(int idrc, const PR_BINDCDE *c);          /* PR_BIND_*      */
int pr_bcheck(PR_BIND *st, const PR_BINDOPS *ops);      /* PR_BIND_*      */
const char *pr_bwhy(int why);                           /* _status text   */

/* ---- prstat.c: a child's end -> a wait status (design §5, R203-2).
** The thread function fills the request object; termecb is the task's
** end-of-task ECB. */
typedef struct {
    void *epa;                          /* the verified entry point         */
    void *plist;                        /* the slot's R1 list               */
    int   rc;                           /* __call's result                  */
    int   try_rc;                       /* try(): 0, encoded code, or < 0   */
    int   mismatch;                     /* driver-address diagnostic (H-C4) */
    int   done;                         /* 1 when the thread function ended */
} PR_REQ;
enum { PR_END_EXIT = 1, PR_END_ABEND, PR_END_NOTRUN };
typedef struct {
    int      how;                       /* PR_END_*                         */
    int      rc;                        /* return code (PR_END_EXIT)        */
    unsigned comp;                      /* completion code, low 24 bits:
                                           system code << 12 | user code   */
    unsigned ecb;                       /* the raw ECB                      */
    int      from_ecb;                  /* 1: the ECB's code won            */
    int      pclose;                    /* OSE-204, pr_thread's close of the
                                           inherited pipe ends: 1 done, 0 its
                                           try() caught an ABEND, -1 no pipe
                                           ends or not reached             */
    unsigned pclose_code;               /* try()'s code when pclose is 0    */
} PR_EXIT;
#define PR_ECB_POSTED 0x40000000U
/* Returns the wait status, or -1 if the ECB is not posted. */
int pr_status(unsigned ecb, const PR_REQ *r, PR_EXIT *e);
#define PR_WIFEXITED(s)   (((s) & 0x7F) == 0)
#define PR_WEXITSTATUS(s) (((s) >> 8) & 0xFF)
#define PR_WIFSIGNALED(s) (((s) & 0x7F) != 0)
#define PR_WTERMSIG(s)    ((s) & 0x7F)

/* ---- prtab.c: the process table (design §4). REAPED is a free slot. */
enum { PR_FREE = 0, PR_NEW, PR_RUNNING, PR_EXITED };
typedef struct {
    int     state;
    int     pid;
    char    module[9];
    int     status;                     /* wait status once EXITED          */
    PR_EXIT end;
    void   *mvs;                        /* the MVS part's per-slot data     */
} PR_SLOT;
typedef struct {
    PR_SLOT slot[PR_SLOTS];
    int     next_pid;                   /* 2 first; never reused            */
} PR_TAB;
#define PR_PID_LAST 0x7FFFFFFF
void prt_init(PR_TAB *t);
/* Take a free slot for module: its index, or -1 with *err EAGAIN (table
** full, module already live, or pids exhausted). The slot is NEW. */
int  prt_alloc(PR_TAB *t, const char *module, int *err);
int  prt_set(PR_TAB *t, int i, int state);  /* 0, or -1: not allowed      */
int  prt_find(const PR_TAB *t, int pid);    /* index of a live pid, or -1 */
int  prt_exited(const PR_TAB *t, int pid);  /* EXITED slot for pid (-1 any), or -1 */
int  prt_count(const PR_TAB *t, int state); /* slots in state (-1: not free) */
/* OSE-209: the same over the n pids of a foreground job only. prt_xset: the
** EXITED slot of a listed pid (the lowest pid first), or -1. prt_nset: the
** listed pids' slots in state (-1: not free); a pid that is not in the
** table is not counted. Pids <= 0 are ignored (a stage not started). */
int  prt_xset(const PR_TAB *t, const int *pids, int n);
int  prt_nset(const PR_TAB *t, const int *pids, int n, int state);

/* ---- prspawn.c: the MVS part (design §1-§5). Shell-internal: only the
** shell spawns. Errors are errno values (process.h list in design §3). */
#define PR_WNOHANG 1
typedef struct {
    int      children;                  /* slots not free (live or unreaped) */
    int      running;
    int      abnormal;                  /* abnormal ends so far             */
    int      last_pid;
    int      latched, bind_why, bind_idrc, identifies;
    unsigned bind_cde;                  /* the CTHREAD CDE the walk found   */
    unsigned bind_shell;                /* the shell's major CDE it found   */
    int      detach_rc;                 /* ose_end_all's last DETACH RC, -1 none */
    unsigned driver;                    /* V(CTHREAD)                       */
    unsigned last_drv;                  /* H-C4 value of the last child     */
    unsigned last_rbcde, last_rbstab;   /* H-C5 oracle (test build)         */
    unsigned last_comp;                 /* completion code of the last end  */
    int      pipes;                     /* OSE-204: shell pipes not freed   */
    unsigned pipe_bytes;                /* bytes in them                    */
    int      pcf;                       /* failed pipe cleanups (pclose 0)  */
    unsigned pipes_made, pipes_freed;
    unsigned last_rwaits, last_wwaits;  /* of the last pipe freed           */
    unsigned last_left;                 /* bytes left in it when freed      */
    int      reap_post_abends;          /* reap wakes whose POST ABENDed (caught; R204-10) */
} PR_PSTAT;
/* fds: 0 for the terminal, or (OSE-204) fds[0] a read-end handle and fds[1]
** a write-end handle of ose_pipnew; fds[2] must be 2. OSE-208: fds[0] may
** be OSE_SPAWN_NULL, an fd 0 that reads end of file (a background child,
** design D2 (a)); in fds[1] it gives ENOTSUP. A successful spawn consumes
** the handles it was given; a refused one leaves them with the shell. 0
** or an errno value (ENOTSUP: another descriptor; EBADF: a handle the
** shell no longer holds). Every child gets the descriptor map as word 3
** (OSE-208: a TERM entry is the terminal the shell is using). */
#define OSE_SPAWN_NULL (-2)
int  ose_spawn(int *pid, const char *path, char *const argv[], char *const envp[],
               const char *cwd, const int fds[3]);
/* OSE-204 shell pipes (src/ipc/osepipe.h): a new pipe's two handles; 0,
** EMFILE (4 pipes live) or ENOMEM. ose_pipcls closes a handle the shell
** still holds (EBADF otherwise), waking a peer already running. */
int  ose_pipnew(int *rd, int *wr);
int  ose_pipcls(int h);
/* pid > 0 or -1 for any child; options 0 or PR_WNOHANG. Returns the reaped
** pid, 0 (WNOHANG, none ended), or -1 with errno ECHILD. */
int  ose_waitpid(int pid, int *status, int options, PR_EXIT *info);
/* OSE-209 (design note 2026-12-13 §5, "ose_waitset"; 8-character name
** OSE@WSET): as ose_waitpid, over the n listed pids only. It never reaps a
** pid that is not listed, so background children stay for `wait`.
** Returns the reaped pid, 0 (PR_WNOHANG, none of them ended), or -1 with
** errno ECHILD if none of them is a child. */
int  ose_wset(const int *pids, int n, int *status, int options, PR_EXIT *info);
int  ose_exit_info(int pid, PR_EXIT *e);   /* EXITED, not yet reaped: 0  */
int  ose_children(void);
/* Live children ended (S13E) and every ended child reaped: the number
** ended, or -1 if a DETACH did not return 0 (that child stays; R203-13). */
int  ose_end_all(void);
/* OSE-209, the approved OSE-204 extension (design note 2026-12-13 §4,
** "ose_end_set"; 8-character name OSE@ENDS): end only the n listed
** children. Every listed pid must be a child (live or ended, not reaped):
** else -1, errno ECHILD, nothing changed. If a pipe end given to a listed
** child is held outside the list (spt_fset), -1, errno EBUSY, nothing
** changed. Otherwise FORCED is set on the listed children's pipes before
** the first DETACH; the listed live children are DETACHed (S13E) and every
** listed child is reaped. Children not listed are neither ended nor
** reaped. Returns the number ended, or -1 (errno 0) if a DETACH did not
** return 0 (that child stays, as in ose_end_all; the caller ends fatally). */
int  ose_endset(const int *pids, int n);
/* OSE-210 (design 2026-12-12 §7): the full-screen shell's terminal
** channel. ose_tset: sess (an OSE_TTYS, src/ipc/osetty.h) while the shell
** owns the screen, 0 in line mode; gen the foreground generation of the
** next spawns (0: background: no TTY fd 0, no interrupt). Under a session
** the terminal descriptors of a spawn are TTY; a terminal fd 0 needs gen
** != 0 and only one per generation (ENOTSUP otherwise). ose_tsink: where
** drained output goes (the scrollback); ose_tdrain moves at most max
** bytes of the live rings there without any WAIT, in slot order (the
** bytes moved; the shell calls it again while it wants more); the reap drains
** the rest before it frees a ring. ose_tintr: the interrupt flag of
** every running child of gen (F1), the number set. ose_thup: hangup
** (leave, L1), then each live child's writer is woken once. */
void ose_tset(void *sess, unsigned gen);
void ose_tsink(void (*sink)(int pid, const unsigned char *b, unsigned n, void *ctx), void *ctx);
unsigned ose_tdrain(unsigned max);
int  ose_tintr(unsigned gen);
void ose_thup(void);
const char *ose_why_spawn(void);           /* detail of the last refusal */
void ose_proc_status(PR_PSTAT *p);
#ifdef OMVS_TEST_HOOKS
void ose_test_hook(int n);
/* OSE-204, one-shot for the next spawn that is given end (1 read, 2
** write): pr_thread's close of the inherited ends ABENDs U3908 at seam 1
** (before it sets the closed flag) or 2 (after setting it, before the
** wake). Design §4, reviews R204-1, R204-5. */
void ose_phook(int seam, int end);
/* The pipe object of a handle the shell still holds, or 0 (H-P1 test). */
void *ose_pipobj(int h);
#endif

#endif
