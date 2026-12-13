/* omvs.c - OSE-101 OMVS shell skeleton. SINGLE-USER LAB ONLY (ADR 0009).
**
** CALLed from TSO. Shows a prompt, reads lines with TGET, runs the built-in
** `exit [n]`, and returns to READY cleanly, also after attention or an
** ABEND inside the shell. The built-ins of OSE-104 (omvscmd.c: echo, pwd,
** cd, ls, cat, cp, mkdir, rm, export, unset) run in the shell; those that
** use files run inside the SVC 244 window (run_builtin), since libufs needs
** an authorized caller (ADR 0009 decision 2). Any other command word is an
** external command (OSE-103): only a module named in the compiled-in
** registry (omvsreg.c), run only as a copy the shell itself fetched from
** the library OMVS was CALLed from (omvsexec.c), never while JSCBAUTH is
** set, with the shell's variables as an environment block (OSE-104). At
** start the shell checks whether this user can obtain SVC 244 authorization
** and says so. It is not a multi-user or a secure system, and says that too.
**
** Processes (OSE-203, ADR 0013; src/process/): `cmd args &` starts a
** registered module as a subtask (ose_spawn) and prints [pid]; `wait`,
** `wait pid` and `wait $!` reap children and report how each ended. The
** shell opens no SVC 244 window while any child exists (design §2): file
** built-ins are refused then, and every way out (exit, attention, shell
** recovery, the fatal end) ends and reaps the children before the UFSD
** session is closed. `exit` with running children is refused once; a
** second `exit` ends them (S13E). JSCBAUTH is also checked at every prompt.
**
** Foreground jobs (OSE-209, design docs/research/2026-12-13-foreground-
** pipelines-design.md; decision P1 (a)): every external command line typed
** without `&` is a foreground job of one stage per `|`-separated command,
** at most 5. All checks come before any spawn; the stages are spawned
** right to left, each with the read end of the pipe from its left
** neighbour as fd 0 and the write end of the pipe to its right neighbour
** as fd 1 (the terminal at the ends; fd 2 always the terminal). The shell
** waits for the job's own pids only (ose_wset) and reaps each as it ends;
** the status is the last stage's. After a refused spawn the shell closes
** the handles it holds, waits at most T_END for the started stages, then
** ends only those (ose_endset, the approved OSE-204 extension).
**
** Exit status of the last command (shown by the test build's _rc): a
** built-in's own; an external command's return code; 127 command not
** found; 126 found but not run (refused, not loaded, arguments too long);
** 134 ended by an ABEND.
**
** Authorization lifetime: see omvsauth.c. Every way out of main() passes
** finish() first, except the deliberate unrecovered ABEND of the test
** build's _abendx hook, which exists to measure that case (card 2a).
** finish() clears JSCBAUTH and cancels the attention exit, then checks both
** results (OSE-101 review R101-1, R101-2). If the bit is still set, or the
** STAX cancel failed, the shell does not return normally to READY: it says
** why, tells the user to LOGOFF (JSCBAUTH belongs to the TSO session's job
** step, which LOGOFF ends), and ABENDs U3903 (bit still set) or U3904 (exit
** not cancelled) so that TSO reports a failure instead of a clean end. The
** start-up grant check gets the same treatment.
**
** If the attention exit cannot be set, the shell does not start (review
** R101-6): without it, attention would not reach finish(). The test build
** simulates that failure when CALLed with the parameter _nostax.
**
** Built twice (tests/guest/omvs/build.sh): OMVS, and OMVST with
** -DOMVS_TEST_HOOKS, which adds the `_` hooks used by the guest tests:
**   _jscb      print JSCBAUTH, TESTAUTH and whether the shell holds it
**   _auth      obtain and release authorization, printing the state each time
**   _abend     obtain authorization, then ABEND U3901 inside the shell's
**              recovery (try()); recovery must clear it
**   _abendx    leave the shell, obtain authorization, then ABEND U3902 with
**              no shell recovery active; the state after it is measured
**   _echo text print the line exactly as TGET returned it (length, text)
**   _status    modules run so far, the last module's RC, ABEND, LOAD
**              completion code and refusal (EXT_*), and TCBJLB (OSE-103)
**   _jpa M     whether a module M is in the job pack area (1 this task,
**              2 the job step task), with its CDE address
**   _preload M LOAD M from the OSE library and keep it loaded, so that
**              the next command M must be refused (review R103-1)
**   _unload M  DELETE M
**   _rc        the exit status of the last command (OSE-104)
**   _putfail   the next terminal line of a built-in fails, as if TPUT had
**              returned 8 (echo's write error, OSE-104)
**   _mkfile, _mkbin, _sha  make a text or binary file, or print a file's
**              sha256 (tests/guest/omvs/omvsth.c; OSE-104 inputs)
**   _swap A B  the next command for module A runs with A's directory entry
**              carrying B's TTR and user data (review R103-1 round r2: shows
**              that LOAD DE= fetches what the entry points at, not the name)
**   _clearfail leave the shell holding authorization with the SVC 244 clear
**              skipped, as if RAKF refused it; finish() must catch it (U3903)
**   _staxfail  leave the shell with the STAX cancel skipped and reported as
**              failed (RC 99), the exit still queued; finish() must catch
**              it (U3904); the test then presses PA1 at READY
**   _termauthfail  at the end of the shell, the authorization for closing
**              the UFSD session is refused (review R104-1); the shell must
**              not return to READY normally (U3905)
**   _termabend at the end of the shell, the session close ABENDs U3906
**              before it reaches UFSD (review R104-1); the same end, U3905
**   _pstatus   OSE-203: children, abnormal ends, the binding latch and
**              IDENTIFY count, and the H-C4/H-C5 values of the last child
**   _childhook N  OSE-203, one-shot for the next spawn: 1 try() "fails",
**              2 ABEND outside try(), 3 bypass the binding gate (H-C5
**              calibration), 4 the gate expects another driver address,
**              5 the next forced end ABENDs U3907 where it would DETACH
**   _spawnlit  OSE-203 R203-9: two spawns with literal envp/cwd arrays
**   _endall    OSE-203: end (S13E) and reap every child now
**   _pipe [-b] 'W args' 'R args'  OSE-204 (or double quotes): one pipe; R is spawned with
**              its read end as fd 0, then W with its write end as fd 1;
**              both are reaped as each ends (as `wait`), unless -b: then
**              the shell returns to the prompt and `wait` reaps them, and
**              W's fd 0 reads end of file (OSE-208 D2, as for `&`)
**   _fg 'cmd args'  OSE-208 (design §7, R208-2): spawn cmd with fds 0-2
**              the terminal, wait for it as `wait` does and report its
**              end; the only way before OSE-209 to give a child fds 0
**              and 1 both as the terminal
**   _spawnnull OSE-208 R208-3: ose_spawn with OSE_SPAWN_NULL as fd 1 must
**              be refused (ENOTSUP); prints the RC and the reason
**   _pipehook S E  OSE-204, one-shot: pr_thread's close of the next
**              child given end E (r or w) ABENDs U3908 at seam S (1
**              before the closed flag, 2 after it, before the wake)
**   _testlock A  OSE-204: testlock() (EXP-004 oracle) on address A, hex
**   _hp1       OSE-204 H-P1, once, last: a reader waits, the shell ends
**              it (DETACH), then POSTs its ECB directly and reports
**              what the POST did
**   _job       OSE-209: the last foreground job: stages, the refused
**              stage, how many the shell ended, the 100 ms ticks it waited
**              after a refusal, its status, the microseconds spent
**              spawning (SP) and then waiting (WT), and the pids
** The OMVS build treats `_` lines as unknown commands.
*/
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <mvs/link.h>
#include <mvs/lock.h>
#include <mvs/recovery.h>
#include <ose/fs.h>
#include <ose/fsconst.h>
#include <unistd.h>
#include "omvs.h"
#include "../cmds/oseenv.h"
#include "../process/process.h"
#include "../ipc/osepipe.h"

#define BANNER1 "OMVS (OSE-101 skeleton) - SINGLE-USER LAB ONLY."
#define BANNER2 "Not a multi-user or secure system. Type exit to return to TSO."
#define PROMPT  "$"
#define EXIT_ATTN 130
#define EXIT_ABEND 134
#define EXIT_NOSTAX 1
#define MAX_READ_ERRORS 3
#define T_END_TICKS 50                  /* OSE-209 T_end: 50 x 100 ms = 5 s */
#define T_TICK_US 100000U

typedef struct {
    int exit_code;
    int raw_abend;
} SHELLCTX;

/* Last external command (OSE-103), for the test build's _status hook. */
static int      g_runs;             /* modules called since the shell started */
static int      g_last_refused;     /* EXT_* of the last command, 0 if it ran */
static int      g_last_rc;          /* module return code, -1 if it did not run */
static int      g_proc_fatal;       /* OSE-203: see proc_fatal()       */
static int      g_after_wait;       /* OSE-203: last command was a blocking wait */
static int      g_last_abend;       /* try() code of the module, 0 if none */
static unsigned g_last_load_code;   /* LOAD's completion code (0x806 ...) */
static int      g_status;           /* exit status of the last command (OSE-104) */
static int      g_last_bg;          /* pid of the last background command ($!) */
static char     g_envtext[SH_ENV_MAX][OSE_ENV_NAME_MAX + SH_ENV_VALUE_MAX + 2];
static char    *g_envp[SH_ENV_MAX + 1];

/* OSE-209: the last foreground job, for the test build's _job hook. */
typedef struct {
    int n;                              /* stages                          */
    int pid[SH_STAGES_MAX];             /* 0: not started                  */
    int refused;                        /* the refused stage, or -1        */
    int ended;                          /* stages the shell ended (ose_endset) */
    int ticks;                          /* 100 ms ticks waited after a refusal */
    int status;
    unsigned sp_us, wt_us;              /* H-F2: spawning, then waiting (TOD) */
} SHJOB;
static SHJOB g_job;

static void run_line(const char *line);
static int  end_children(void);
static void build_env(void);
#ifdef OMVS_TEST_HOOKS
static void run_pipe(const char *arg);
static void run_fg(const char *arg);
static void run_hp1(void);
#endif

static void say(const char *text)
{
    term_put(text);
}

static void sayn(const char *fmt, int a, int b, int c)
{
    char msg[160];

    sprintf(msg, fmt, a, b, c);
    term_put(msg);
}

#ifdef OMVS_TEST_HOOKS
static void hook_state(const char *tag)
{
    char msg[120];

    sprintf(msg, "OMVST %s JSCBAUTH=%d TESTAUTH=%d HELD=%d JSCB=%06X", tag,
            auth_jscb(), auth_testauth(), auth_held(), jscb_addr());
    term_put(msg);
}

/* Returns 1 if the shell must leave (_abendx, _clearfail, _staxfail). */
static int g_term_hook;         /* 1 _termauthfail, 2 _termabend */

static int run_hook(const char *arg, SHELLCTX *ctx, int len)
{
    char msg[OMVS_LINE_MAX + 40];

    if (strncmp(arg, "_jscb", 5) == 0 && arg[5] == '\0') {
        hook_state("JSCB");
    } else if (strncmp(arg, "_auth", 5) == 0 && arg[5] == '\0') {
        sayn("OMVST AUTH BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("AUTH-HELD");
        auth_end();
        hook_state("AUTH-ENDED");
    } else if (strcmp(arg, "_clearfail") == 0) {
        sayn("OMVST CLEARFAIL BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("CLEARFAIL-HELD");
        ahook_noclear();
        return 1;
    } else if (strcmp(arg, "_staxfail") == 0) {
        thook_badcancel();
        return 1;
    } else if (strncmp(arg, "_abendx", 7) == 0 && arg[7] == '\0') {
        ctx->raw_abend = 1;
        return 1;
    } else if (strncmp(arg, "_abend", 6) == 0 && arg[6] == '\0') {
        sayn("OMVST ABEND BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("ABEND-HELD");
        __asm__("ABEND\t3901" : : : "0", "1", "14", "15", "memory");
    } else if (strcmp(arg, "_status") == 0) {
        sprintf(msg, "OMVST STATUS RUNS=%d RC=%d ABEND=%06X LOADCODE=%03X REFUSED=%d JLB=%06X",
                g_runs, g_last_rc, (unsigned)g_last_abend & 0xFFFFFFU, g_last_load_code & 0xFFFU,
                g_last_refused, (unsigned)ext_library_dcb());
        term_put(msg);
    } else if (strncmp(arg, "_jpa ", 5) == 0) {
        int where = 0;
        void *c = ext_jpa_find(arg + 5, &where);
        sprintf(msg, "OMVST JPA %.8s FOUND=%d CDE=%06X", arg + 5, where, (unsigned)c & 0xFFFFFFU);
        term_put(msg);
    } else if (strncmp(arg, "_preload ", 9) == 0) {
        unsigned code = 0;
        void *epa = ext_load(arg + 9, ext_library_dcb(), &code);
        sprintf(msg, "OMVST PRELOAD %.8s EPA=%06X CODE=%03X", arg + 9, (unsigned)epa & 0xFFFFFFU, code & 0xFFFU);
        term_put(msg);
    } else if (strncmp(arg, "_swap ", 6) == 0) {
        char a[9], b[9];
        if (sscanf(arg + 6, "%8s %8s", a, b) == 2)
            sprintf(msg, "OMVST SWAP %s %s RC=%d", a, b, ext_test_swap(a, b));
        else
            sprintf(msg, "OMVST SWAP RC=-2");
        term_put(msg);
    } else if (strncmp(arg, "_unload ", 8) == 0) {
        sprintf(msg, "OMVST UNLOAD %.8s RC=%d", arg + 8, __delete(arg + 8));
        term_put(msg);
    } else if (strcmp(arg, "_termauthfail") == 0 || strcmp(arg, "_termabend") == 0) {
        g_term_hook = strcmp(arg, "_termauthfail") == 0 ? 1 : 2;
        sayn("OMVST TERMHOOK %d", g_term_hook, 0, 0);
    } else if (strcmp(arg, "_pstatus") == 0) {
        PR_PSTAT p;
        ose_proc_status(&p);
        /* short lines: the guest driver reads them from an 80-column screen */
        sprintf(msg, "OMVST PS1 CH=%d RUN=%d ABN=%d PID=%d DRC=%d", p.children, p.running, p.abnormal,
                p.last_pid, p.detach_rc);
        term_put(msg);
        sprintf(msg, "OMVST PS2 LATCH=%d WHY=%d IDRC=%X IDS=%d COMP=%06X", p.latched, p.bind_why,
                (unsigned)p.bind_idrc, p.identifies, p.last_comp);
        term_put(msg);
        sprintf(msg, "OMVST PS3 DRV=%06X BCDE=%06X LDRV=%06X SHL=%06X", p.driver, p.bind_cde, p.last_drv,
                p.bind_shell);
        term_put(msg);
        sprintf(msg, "OMVST PS4 RBSTAB=%02X RBCDE=%06X END", p.last_rbstab & 0xFFU, p.last_rbcde);
        term_put(msg);
        sprintf(msg, "OMVST PS5 PIPES=%d BYTES=%u PCF=%d MADE=%u FREED=%u", p.pipes, p.pipe_bytes, p.pcf,
                p.pipes_made, p.pipes_freed);
        term_put(msg);
        sprintf(msg, "OMVST PS6 LRW=%u LWW=%u LEFT=%u RPA=%d END", p.last_rwaits, p.last_wwaits, p.last_left,
                p.reap_post_abends);
        term_put(msg);
    } else if (strcmp(arg, "_spawnlit") == 0) {
        /* R203-9: explicit envp and cwd through ose_spawn, not the shell's
        ** table; the arrays are changed after the first spawn */
        char e1[] = "V=lit1", e2[] = "PWD=/wrong", c1[] = "/lit/one";
        char *envp[] = {e1, e2, 0};
        char *a1[] = {"proct", "6", "0", "L1", "x y", 0};
        char *a2[] = {"procu", "2", "0", "L2", 0};
        int p1 = 0, p2 = 0, r1, r2;

        r1 = ose_spawn(&p1, "proct", a1, envp, c1, 0);
        strcpy(e1, "V=bad1");
        strcpy(c1, "/bad/1");
        envp[1] = 0;
        strcpy(e1, "V=lit2");
        r2 = ose_spawn(&p2, "procu", a2, envp, "/lit/two", 0);
        e1[2] = 'X';
        sprintf(msg, "OMVST SPAWNLIT RC1=%d PID1=%d RC2=%d PID2=%d", r1, p1, r2, p2);
        term_put(msg);
    } else if (strcmp(arg, "_endall") == 0) {
        sayn("OMVST ENDALL %d", end_children(), 0, 0);
    } else if (strncmp(arg, "_pipe ", 6) == 0) {
        run_pipe(arg + 6);
    } else if (strncmp(arg, "_fg ", 4) == 0) {
        run_fg(arg + 4);
    } else if (strcmp(arg, "_spawnnull") == 0) {
        static const int nfds[3] = { 0, OSE_SPAWN_NULL, 2 };
        char *na[3], cwd[OSE_PATH_MAX + 1];
        int npid = 0, nrc;

        na[0] = "ttyt";
        na[1] = "probe";
        na[2] = 0;
        build_env();
        nrc = ose_spawn(&npid, "ttyt", na, g_envp, getcwd(cwd, sizeof cwd), nfds);
        sprintf(msg, "OMVST SPAWNNULL RC=%d ENOTSUP=%d PID=%d WHY=%.60s", nrc, ENOTSUP, npid,
                nrc ? ose_why_spawn() : "-");
        term_put(msg);
    } else if (strncmp(arg, "_pipehook ", 10) == 0 && arg[11] == ' ') {
        ose_phook(arg[10] - '0', arg[12] == 'w' ? 2 : 1);
        sprintf(msg, "OMVST PIPEHOOK %c %c", arg[10], arg[12]);
        term_put(msg);
    } else if (strncmp(arg, "_testlock ", 10) == 0) {
        unsigned a = (unsigned)strtoul(arg + 10, 0, 16);
        sprintf(msg, "OMVST TESTLOCK %08X RC=%d", a, testlock((void *)a, LOCK_EXC));
        term_put(msg);
    } else if (strcmp(arg, "_hp1") == 0) {
        run_hp1();
    } else if (strcmp(arg, "_job") == 0) {
        int k, at;
        at = sprintf(msg, "OMVST JOB N=%d REF=%d END=%d T=%d ST=%d SP=%u WT=%u PIDS", g_job.n, g_job.refused,
                     g_job.ended, g_job.ticks, g_job.status, g_job.sp_us, g_job.wt_us);
        for (k = 0; k < g_job.n; k++)
            at += sprintf(msg + at, " %d", g_job.pid[k]);
        term_put(msg);
    } else if (strncmp(arg, "_childhook ", 11) == 0) {
        ose_test_hook(arg[11] - '0');
        sayn("OMVST CHILDHOOK %d", arg[11] - '0', 0, 0);
    } else if (strcmp(arg, "_rc") == 0) {
        sayn("OMVST RC=%d", g_status, 0, 0);
    } else if (strcmp(arg, "_putfail") == 0) {
        cmd_test_putfail();
    } else if (strncmp(arg, "_mk", 3) == 0 || strncmp(arg, "_sha ", 5) == 0) {
        run_line(arg);                  /* test built-ins: omvsth.c */
    } else if (strncmp(arg, "_echo", 5) == 0) {
        sprintf(msg, "OMVST ECHO len=%d [%s]", len, arg);
        term_put(msg);
    } else {
        sprintf(msg, "omvs: %.200s: unknown test hook", arg);
        term_put(msg);
    }
    return 0;
}
#endif

/* The failure end (R101-1, R101-2): never returns. */
static void fatal_end(int auth_set, int stax_rc)
{
    if (ose_children() > 0 && ose_end_all() < 0)   /* OSE-203: no child outlives the shell */
        say("omvs: a process could not be ended (DETACH failed).");
    if (auth_jscb())                    /* a child may have set it (R203-14) */
        auth_set = 1;
    if (auth_set)
        say("omvs: SECURITY: JSCBAUTH is still set after the SVC 244 clear.");
    if (stax_rc)
        sayn("omvs: the attention exit was not cancelled (STAX rc=%d).", stax_rc, 0, 0);
    say("omvs: not returning to READY normally. LOGOFF now to end this TSO session.");
#ifdef OMVS_TEST_HOOKS
    hook_state("FATAL");
#endif
    if (auth_set)
        __asm__("ABEND\t3903" : : : "0", "1", "14", "15", "memory");
    __asm__("ABEND\t3904" : : : "0", "1", "14", "15", "memory");
}

/* Clear authorization and cancel the attention exit; return only if both
** are proven done. */
static void finish(void)
{
    int auth_set = auth_end();
    int stax_rc = attn_off();

    if (auth_set || stax_rc)
        fatal_end(auth_set, stax_rc);
}

/* A process-side failure (OSE-203, reviews R203-13 and R203-14): the shell
** ends fatally and never reaches fs_close(), whose SVC 244 window must not
** open. Inside shell(), main's try() catches fatal_end()'s ABEND, so
** g_proc_fatal makes main end fatally too, at its own level. While a child
** may still exist, JSCBAUTH is only read, not cleared through SVC 244. */
static void proc_fatal(const char *why)
{
    g_proc_fatal = 1;
    say(why);
    fatal_end(ose_children() > 0 ? auth_jscb() : auth_end(), attn_off());
}

/* End every child (second exit, _endall, main's cleanup) and check what
** design §2 requires after every reap: JSCBAUTH clear. A child not proven
** gone by DETACH RC 0 is left, and the shell ends fatally (R203-13). If the
** DETACH ABENDs inside shell(), main's try() catches it; main's own call
** then finds the child still recorded and ends fatally here (R203-17). */
static int end_children(void)
{
    int n = ose_end_all();

    if (n < 0 || ose_children() > 0)
        proc_fatal("omvs: a process could not be ended (DETACH failed).");
    if (auth_jscb())
        proc_fatal("omvs: SECURITY: JSCBAUTH was set when the processes were ended.");
    return n;
}

/* A built-in (OSE-104). Those that use files run inside the SVC 244
** window: authorization is set just before and cleared just after, and a
** clear that fails ends the shell (R101-1). try() catches an ABEND. */
typedef struct {
    const void *b;
    int         argc;
    char      **argv;
    int         rc;
} BREQ;

static int do_builtin(BREQ *r)
{
    r->rc = cmd_call(r->b, r->argc, r->argv);
    return 0;
}

static int run_builtin(const void *b, int argc, char **argv)
{
    char msg[120];
    BREQ r;
    int code, files = cmd_files(b);

    if (files && ose_children() > 0) {  /* OSE-203: no window while a child exists */
        sprintf(msg, "%s: file access is not available while processes exist (wait for them first)", cmd_name(b));
        say(msg);
        return 1;
    }
    if (files && auth_begin() != 0) {
        if (auth_end())
            fatal_end(1, attn_off());
        sprintf(msg, "%s: file access refused: this user has no SVC 244 grant", cmd_name(b));
        say(msg);
        return 1;
    }
    r.b = b;
    r.argc = argc;
    r.argv = argv;
    r.rc = 1;
    code = try(do_builtin, &r);
    if (files && auth_end())
        fatal_end(1, attn_off());
    if (code) {
        if ((code >> 12) & 0xFFF)
            sprintf(msg, "omvs: %s: ended by ABEND S%03X", cmd_name(b), (code >> 12) & 0xFFF);
        else
            sprintf(msg, "omvs: %s: ended by ABEND U%04d", cmd_name(b), code & 0xFFF);
        say(msg);
        return EXIT_ABEND;
    }
    return r.rc;
}

/* OSE-203: how a reaped child ended; sets g_status. */
static void report_end(int pid, const PR_EXIT *e)
{
    char msg[120];

    if (e->how == PR_END_ABEND && ((e->comp >> 12) & 0xFFF)) {
        sprintf(msg, "[%d] ended by ABEND S%03X", pid, (e->comp >> 12) & 0xFFF);
        g_status = EXIT_ABEND;
    } else if (e->how == PR_END_ABEND) {
        sprintf(msg, "[%d] ended by ABEND U%04d", pid, e->comp & 0xFFF);
        g_status = EXIT_ABEND;
    } else if (e->how == PR_END_NOTRUN) {
        sprintf(msg, "[%d] not run", pid);
        g_status = 126;
    } else {
        sprintf(msg, "[%d] exit status %d", pid, e->rc & 0xFF);
        g_status = e->rc & 0xFF;
    }
    say(msg);
#ifdef OMVS_TEST_HOOKS
    if (e->pclose != -1) {              /* OSE-204: pr_thread's close of the pipe ends */
        sprintf(msg, "OMVST PCLOSE %d PCL=%d PCC=%06X", pid, e->pclose, e->pclose_code & 0xFFFFFFU);
        say(msg);
    }
#endif
    if (auth_jscb())                    /* after every reap (design §2) */
        proc_fatal("omvs: SECURITY: JSCBAUTH was set when the process ended.");
}

/* `wait`, `wait pid`, `wait $!`. Blocks; attention is absorbed. The STAX
** exit does nothing outside TGET (design §3), but TSO keeps the attention
** pending and the next TGET returns RC 8 at once (guest runs
** 20261209T224140Z-131 and 20261209T225632Z-987; a TGET NOWAIT right after
** the wait did not report it). So g_after_wait makes shell() take RC 8 from
** the first TGET after a wait as that attention: it is absorbed and the
** prompt shown again. Cost: PA1 at exactly that prompt needs a second
** press. */
static void run_wait(char *args)
{
    char msg[120];
    PR_EXIT e;
    int pid = -1, got, st, any = 0;
    char *end;

    while (*args == ' ')
        args++;
    if (strcmp(args, "$!") == 0) {
        pid = g_last_bg;
    } else if (*args) {
        pid = (int)strtol(args, &end, 10);
        while (*end == ' ')
            end++;
        if (*end || pid <= 1) {
            sprintf(msg, "omvs: wait: %.80s: not a process id", args);
            say(msg);
            g_status = 2;
            return;
        }
    }
    g_status = 0;
    for (;;) {
        got = ose_waitpid(pid, &st, 0, &e);
        if (got <= 0)
            break;
        any = 1;
        report_end(got, &e);
        if (pid != -1)
            break;
    }
    if (pid != -1 && !any) {
        sprintf(msg, "omvs: wait: %d is not a child of this shell", pid);
        say(msg);
        g_status = 127;
    }
    g_after_wait = 1;
}

/* The shell's variables as a child's envp (g_envp). */
static void build_env(void)
{
    const char *name, *value;
    int i, n = sh_env_count();

    for (i = 0; i < n && i < SH_ENV_MAX; i++) {
        name = sh_env_entry(i, &value);
        sprintf(g_envtext[i], "%s=%s", name, value);
        g_envp[i] = g_envtext[i];
    }
    g_envp[i] = 0;
}

/* `cmd args &`: start a registered module as a process (OSE-203). The
** words are split as for a built-in; the environment is the shell's
** variables and PWD its working directory (ose_spawn's envp and cwd).
** OSE-208 (design D2 (a)): its fd 0 reads end of file, as POSIX gives an
** asynchronous list without job control; fds 1-2 stay the terminal. */
static void run_background(const char *line)
{
    char buf[OMVS_LINE_MAX + 1], msg[OMVS_LINE_MAX + 120], cwd[OSE_PATH_MAX + 1];
    char *argv[PR_ARGS_MAX + 3];
    static const int bgfds[3] = { OSE_SPAWN_NULL, 1, 2 };
    int argc, pid, rc;

    strncpy(buf, line, OMVS_LINE_MAX);
    buf[OMVS_LINE_MAX] = '\0';
    argc = sh_split(buf, argv, PR_ARGS_MAX + 2);
    if (argc == SH_SPLIT_QUOTE || argc == SH_SPLIT_TOOMANY || argc == 0) {
        say(argc == 0 ? "omvs: syntax error: nothing before &"
            : argc == SH_SPLIT_QUOTE ? "omvs: a quote is not closed" : "omvs: too many words");
        g_status = 2;
        return;
    }
    if (cmd_find(argv[0])) {
        sprintf(msg, "omvs: %.200s: a built-in cannot run as a process", argv[0]);
        say(msg);
        g_status = 2;
        return;
    }
    if (auth_end())                     /* never start a child authorized */
        fatal_end(1, attn_off());
    build_env();
    rc = ose_spawn(&pid, argv[0], argv, g_envp, getcwd(cwd, sizeof cwd), bgfds);
    if (rc) {
        sprintf(msg, "omvs: %.200s: not started: %s", argv[0], ose_why_spawn());
        say(msg);
        g_status = rc == ENOENT ? 127 : 126;
        return;
    }
    g_last_bg = pid;
    sayn("[%d]", pid, 0, 0);
    g_status = 0;
}

#ifdef OMVS_TEST_HOOKS
/* OSE-204 test built-ins. Copy the next "..." or '...' of *pp into out
** (the guest driver types single quotes: s3270 String() takes a double
** quote as its own delimiter); 0 or -1. */
static int quoted(const char **pp, char *out, unsigned size)
{
    const char *p = *pp, *e;

    while (*p == ' ')
        p++;
    if (*p != '"' && *p != '\'')
        return -1;
    e = strchr(p + 1, *p);
    if (!e || (unsigned)(e - p - 1) >= size)
        return -1;
    memcpy(out, p + 1, (unsigned)(e - p - 1));
    out[e - p - 1] = '\0';
    *pp = e + 1;
    return 0;
}

/* Spawn the command in line with fds {fd0, fd1, 2}; 0 or an errno value. */
static int spawn_end(char *line, int fd0, int fd1, int *pid)
{
    char *argv[PR_ARGS_MAX + 3], cwd[OSE_PATH_MAX + 1], msg[OMVS_LINE_MAX + 120];
    int fds[3], argc, rc;

    argc = sh_split(line, argv, PR_ARGS_MAX + 2);
    if (argc <= 0) {
        say("omvs: a command is empty or its quotes are not closed");
        return EINVAL;
    }
    fds[0] = fd0;
    fds[1] = fd1;
    fds[2] = 2;
    rc = ose_spawn(pid, argv[0], argv, g_envp, getcwd(cwd, sizeof cwd), fds);
    if (rc) {
        sprintf(msg, "omvs: %.100s: not started: %s", argv[0], ose_why_spawn());
        say(msg);
    }
    return rc;
}

/* _pipe [-b] "W args" "R args" (design §5): R first, so that a refused R
** leaves no writer; a refused W closes the write end, and R sees EOF. */
static void run_pipe(const char *arg)
{
    char w[OMVS_LINE_MAX + 1], r[OMVS_LINE_MAX + 1], msg[160];
    int bg = 0, rd, wr, pr = 0, pw = 0, rc, got, st, left;
    PR_EXIT e;
    PR_PSTAT p;

    while (*arg == ' ')
        arg++;
    if (strncmp(arg, "-b ", 3) == 0) {
        bg = 1;
        arg += 3;
    }
    if (quoted(&arg, w, sizeof w) || quoted(&arg, r, sizeof r)) {
        say("omvs: usage: _pipe [-b] \"W args\" \"R args\"");
        g_status = 2;
        return;
    }
    if (auth_end())                     /* never start a child authorized */
        fatal_end(1, attn_off());
    build_env();
    rc = ose_pipnew(&rd, &wr);
    if (rc) {
        sayn("OMVST PIPE NEW RC=%d", rc, 0, 0);
        g_status = 1;
        return;
    }
    if (spawn_end(r, rd, 1, &pr) != 0) {
        ose_pipcls(rd);
        ose_pipcls(wr);
        g_status = 126;
        return;
    }
    if (spawn_end(w, bg ? OSE_SPAWN_NULL : 0, wr, &pw) != 0) {
        ose_pipcls(wr);
        pw = 0;
    }
    sayn("OMVST PIPE W=%d R=%d", pw, pr, 0);
    g_last_bg = pr;
    g_status = 0;
    if (bg)
        return;
    left = pw ? 2 : 1;
    while (left > 0) {                  /* reap each as it ends (design §4) */
        got = ose_waitpid(-1, &st, 0, &e);
        if (got <= 0)
            break;
        report_end(got, &e);
        if (got == pr || got == pw)
            left--;
    }
    ose_proc_status(&p);
    sprintf(msg, "OMVST PIPE DONE RW=%u WW=%u LEFT=%u LIVE=%d", p.last_rwaits, p.last_wwaits,
            p.last_left, p.pipes);
    say(msg);
    g_after_wait = 1;
}

/* _fg "cmd args" (OSE-208 design §7, R208-2): fds {0, 1, 2}, all the
** terminal; the shell waits for that pid in ose_waitpid (not in TGET), as
** `wait` does, so the child's TGET is the only one outstanding. */
static void run_fg(const char *arg)
{
    char line[OMVS_LINE_MAX + 1];
    int pid = 0, got, st;
    PR_EXIT e;

    if (quoted(&arg, line, sizeof line)) {
        say("omvs: usage: _fg \"cmd args\"");
        g_status = 2;
        return;
    }
    if (auth_end())                     /* never start a child authorized */
        fatal_end(1, attn_off());
    build_env();
    if (spawn_end(line, 0, 1, &pid) != 0) {
        g_status = 126;
        return;
    }
    sayn("OMVST FG %d", pid, 0, 0);
    got = ose_waitpid(pid, &st, 0, &e);
    if (got == pid)
        report_end(got, &e);
    g_after_wait = 1;                   /* see run_wait() */
}

static int do_post(void *ecb)
{
    __asm__("POST\t(%0),0" : : "r"(ecb) : "0", "1", "14", "15", "memory");
    return 0;
}

/* H-P1 (design §4 "Stale waiter"): what a POST does to the ECB of a task
** DETACHed while it waited. The shell keeps the write end, so the object
** outlives the reader's reap; the POST bypasses osp_peer's FORCED check on
** purpose and runs under try(). */
static void run_hp1(void)
{
    char line[] = "piper r", msg[120];
    int rd, wr, pr = 0, i, n, code;
    OSE_PIPE *p;

    if (ose_pipnew(&rd, &wr) != 0) {
        say("OMVST HP1 NOPIPE");
        return;
    }
    if (auth_end())
        fatal_end(1, attn_off());
    build_env();
    if (spawn_end(line, rd, 1, &pr) != 0) {
        ose_pipcls(rd);
        ose_pipcls(wr);
        return;
    }
    p = (OSE_PIPE *)ose_pipobj(wr);
    for (i = 0; i < 30 && !(p->recb & OSP_ECB_WAIT); i++)
        sleep(1);
    sprintf(msg, "OMVST HP1 WAITING PID=%d RECB=%08X RW=%u", pr, p->recb, p->rwaits);
    say(msg);
    n = end_children();
    sprintf(msg, "OMVST HP1 ENDED %d RECB=%08X FLAGS=%X", n, p->recb, p->flags);
    say(msg);
    code = try(do_post, (void *)&p->recb);
    sprintf(msg, "OMVST HP1 POST TRY=%06X RECB=%08X", (unsigned)code & 0xFFFFFFU, p->recb);
    say(msg);
    sayn("OMVST HP1 CLOSE RC=%d LIVE=%d", ose_pipcls(wr), ose_children(), 0);
}
#endif

/* Microseconds of the TOD clock, mod 2^32 (bit 51 = 1 microsecond). */
static unsigned tod_us(void)
{
    unsigned tod[2];

    __asm__("STCK\t0(%0)" : : "r"(tod) : "memory");
    return (tod[0] << 20) | (tod[1] >> 12);
}

/* OSE-209 §4 check 2: a stage that names a built-in, `wait` or `exit`. */
static int job_builtin(const char *w)
{
    const char *e = "exit";
    int i;

    if (cmd_find(w) || strcmp(w, "wait") == 0)
        return 1;
    for (i = 0; i < 4 && w[i] && tolower((unsigned char)w[i]) == e[i]; i++)
        ;                               /* exit, as line_classify: any case */
    return i == 4 && w[4] == '\0';
}

static const char *job_resolve(const char *w)
{
    return reg_resolve(w, 0);
}

/* How a reaped stage ended: M1's message (nothing for status 0) and its
** exit status (OSE-209 §5). */
static int stage_end(const char *word, const PR_EXIT *e)
{
    char msg[OMVS_LINE_MAX + 60];

    if (e->how == PR_END_ABEND && ((e->comp >> 12) & 0xFFF)) {
        sprintf(msg, "omvs: %.200s: ended by ABEND S%03X", word, (e->comp >> 12) & 0xFFF);
        say(msg);
        return EXIT_ABEND;
    }
    if (e->how == PR_END_ABEND) {
        sprintf(msg, "omvs: %.200s: ended by ABEND U%04d", word, e->comp & 0xFFF);
        say(msg);
        return EXIT_ABEND;
    }
    if (e->how == PR_END_NOTRUN) {
        sprintf(msg, "omvs: %.200s: not run", word);
        say(msg);
        return PR_NOTRUN;
    }
    if (e->rc & 0xFF) {
        sprintf(msg, "omvs: %.200s: exit status %d", word, e->rc & 0xFF);
        say(msg);
    }
    return e->rc & 0xFF;
}

/* One reaped stage: record it; JSCBAUTH after every reap (OSE-203 §2). */
static int job_reaped(int got, const PR_EXIT *e, int n, PR_EXIT *ends, int *done)
{
    int k;

    if (auth_jscb())
        proc_fatal("omvs: SECURITY: JSCBAUTH was set when the process ended.");
    for (k = 0; k < n; k++)
        if (g_job.pid[k] == got && !done[k]) {
            ends[k] = *e;
            done[k] = 1;
            return 1;
        }
    return 0;
}

/* A foreground job (OSE-209 §3-§5): n stages, words already cut by
** sh_stages. Nothing is started unless every check passes. */
static void run_job(char **stage, int n)
{
    char *av[SH_STAGES_MAX][PR_ARGS_MAX + 3], cwd[OSE_PATH_MAX + 1], msg[OMVS_LINE_MAX + 120];
    char *word[SH_STAGES_MAX];
    PR_EXIT ends[SH_STAGES_MAX], e;
    PR_PSTAT p;
    int done[SH_STAGES_MAX], fds[3];
    int k, c, bad, rc = 0, hold = -1, rd, wr, got, st, live, refused = -1, ended = 0, at;
    unsigned t0, t1;

    memset(&g_job, 0, sizeof g_job);
    g_job.n = n;
    g_job.refused = -1;
    for (k = 0; k < n; k++) {
        c = sh_split(stage[k], av[k], PR_ARGS_MAX + 2);
        if (c <= 0) {                   /* quotes were checked by sh_stages */
            say(c == SH_SPLIT_TOOMANY ? "omvs: a command has too many words" : "omvs: syntax error");
            g_status = g_job.status = 2;
            return;
        }
        word[k] = av[k][0];
        done[k] = 0;
    }
    ose_proc_status(&p);
    switch (sh_jobchk(n, word, job_builtin, job_resolve, PR_SLOTS - p.children,
                      OSE_PIPES_MAX - p.pipes, &bad)) {
    case SH_JOB_BUILTIN:
        sprintf(msg, "omvs: %.200s: a built-in cannot run in a pipeline", word[bad]);
        say(msg);
        g_status = g_job.status = 2;
        return;
    case SH_JOB_NOTFOUND:
        sprintf(msg, "omvs: %.200s: command not found", word[bad]);
        say(msg);
        g_status = g_job.status = 127;
        return;
    case SH_JOB_DUP:
        sprintf(msg, "omvs: %.200s: one module cannot run twice at the same time (ADR 0013); not started",
                word[bad]);
        say(msg);
        g_status = g_job.status = 126;
        return;
    case SH_JOB_ROOM:
        sprintf(msg, "omvs: a pipeline of %d stages needs %d processes and %d pipes; %d processes and %d pipes are free",
                n, n, n - 1, PR_SLOTS - p.children, OSE_PIPES_MAX - p.pipes);
        say(msg);
        g_status = g_job.status = 126;
        return;
    default:
        break;
    }
    if (auth_end())                     /* check 6: never start a child authorized */
        fatal_end(1, attn_off());
    build_env();
    getcwd(cwd, sizeof cwd);
    t0 = tod_us();
    /* right to left: no writer starts without its reader (§4) */
    for (k = n - 1; k >= 0; k--) {
        rd = wr = -1;
        if (k > 0 && (rc = ose_pipnew(&rd, &wr)) != 0) {
            sprintf(msg, "omvs: %.200s: not started: no pipe (errno %d)", word[k], rc);
            say(msg);
            refused = k;
            break;
        }
        fds[0] = k > 0 ? rd : 0;
        fds[1] = k == n - 1 ? 1 : hold;
        fds[2] = 2;
        rc = ose_spawn(&g_job.pid[k], word[k], av[k], g_envp, cwd, fds);
        if (rc) {
            sprintf(msg, "omvs: %.200s: not started: %s", word[k], ose_why_spawn());
            say(msg);
            g_job.pid[k] = 0;
            if (k > 0) {                /* the pipe made for this stage */
                ose_pipcls(rd);
                ose_pipcls(wr);
            }
            refused = k;
            break;
        }
        hold = k > 0 ? wr : -1;         /* consumed: fds[0] and the old hold */
    }
    if (refused >= 0 && hold >= 0)      /* the right neighbour sees EOF (§4) */
        ose_pipcls(hold);
    t1 = tod_us();
    g_job.sp_us = t1 - t0;
    g_job.refused = refused;
    live = 0;
    for (k = 0; k < n; k++)
        if (g_job.pid[k] > 0)
            live++;
    if (refused >= 0 && live > 0) {
        /* bounded end (R209-2): the started stages get T_END to end */
        while (live > 0 && g_job.ticks < T_END_TICKS) {
            got = ose_wset(g_job.pid, n, &st, PR_WNOHANG, &e);
            if (got > 0) {
                live -= job_reaped(got, &e, n, ends, done);
                continue;
            }
            if (got < 0)
                break;
            usleep(T_TICK_US);
            g_job.ticks++;
        }
        if (live > 0) {
            int left[SH_STAGES_MAX];

            at = sprintf(msg, "omvs: ending the started commands of this pipeline (pids");
            for (k = 0; k < n; k++) {
                left[k] = g_job.pid[k] > 0 && !done[k] ? g_job.pid[k] : 0;
                if (left[k])
                    at += sprintf(msg + at, " %d", left[k]);
            }
            strcpy(msg + at, ")");
            say(msg);
            ended = ose_endset(left, n);
            if (ended < 0 && errno == EBUSY) {
                say("omvs: a pipe of this pipeline is held by another process; waiting for the commands to end");
                ended = 0;
            } else if (ended < 0) {
                proc_fatal("omvs: a process could not be ended (DETACH failed).");
            } else {
                if (auth_jscb())
                    proc_fatal("omvs: SECURITY: JSCBAUTH was set when the processes were ended.");
                g_job.ended = ended;
                for (k = 0; k < n; k++)
                    if (left[k])
                        done[k] = 2;    /* ended by the shell: no PR_EXIT */
                live = 0;
            }
        }
    }
    while (live > 0) {                  /* reap each as it ends (§5) */
        got = ose_wset(g_job.pid, n, &st, 0, &e);
        if (got <= 0)
            break;
        live -= job_reaped(got, &e, n, ends, done);
    }
    g_job.wt_us = tod_us() - t1;
    /* messages in stage order, after the job (§5) */
    st = 0;
    for (k = 0; k < n; k++)
        if (done[k] == 1)
            st = stage_end(word[k], &ends[k]);
    if (refused >= 0)
        g_status = (g_job.ended > 0 || !done[n - 1]) ? (rc == ENOENT ? 127 : 126) : st;
    else
        g_status = st;
    if (n == 1 && done[0] == 1) {       /* _status (OSE-103 fields), test build */
        g_runs += ends[0].how != PR_END_NOTRUN;
        g_last_rc = ends[0].how == PR_END_EXIT ? ends[0].rc : -1;
        g_last_abend = ends[0].how == PR_END_ABEND ? (int)ends[0].comp : 0;
        g_last_refused = 0;
    } else if (n == 1) {
        g_last_rc = -1;
        g_last_abend = 0;
        g_last_refused = rc;
    }
    g_last_load_code = 0;
    g_job.status = g_status;
    if (refused < 0 || g_job.pid[n - 1] > 0)
        g_after_wait = 1;               /* see run_wait() */
}

/* A command line (OSE-209 §2): cut into stages first; one stage is a
** built-in, `wait`, or a one-stage job (decision P1 (a)); a trailing `&` on
** one stage is a background command (OSE-203). */
static void run_line(const char *line)
{
    char word[OMVS_LINE_MAX + 1], buf[OMVS_LINE_MAX + 1], msg[120];
    char *argv[SH_ARGS_MAX + 1], *stage[SH_STAGES_MAX];
    const void *b;
    int argc, n, bg;

    strncpy(buf, line, OMVS_LINE_MAX);
    buf[OMVS_LINE_MAX] = '\0';
    n = sh_stages(buf, stage, SH_STAGES_MAX, &bg);
    if (n < 0) {
        say(n == SH_PIPE_QUOTE ? "omvs: a quote is not closed"
            : n == SH_PIPE_EMPTY ? "omvs: syntax error: a command of the pipeline is empty (|| is not supported)"
            : n == SH_PIPE_TOOMANY ? "omvs: a pipeline has at most 5 commands"
            : n == SH_PIPE_BGPIPE ? "omvs: background pipelines are not supported"
            : "omvs: syntax error: & only at the end of a command (lists are not supported)");
        g_status = 2;
        return;
    }
    if (bg) {
        run_background(stage[0]);
        return;
    }
    if (n > 1) {
        run_job(stage, n);
        return;
    }
    {
        const char *rest = reg_split(stage[0], word);
        if (strcmp(word, "wait") == 0) {
            strncpy(msg, rest, sizeof msg - 1);
            msg[sizeof msg - 1] = '\0';
            run_wait(msg);
            return;
        }
    }
    b = cmd_find(word);
    if (!b) {
        run_job(stage, 1);
        return;
    }
    argc = sh_split(stage[0], argv, SH_ARGS_MAX);
    if (argc == SH_SPLIT_QUOTE || argc == SH_SPLIT_TOOMANY) {
        if (argc == SH_SPLIT_QUOTE)
            sprintf(msg, "omvs: %s: a quote is not closed", cmd_name(b));
        else
            sprintf(msg, "omvs: %s: more than %d words", cmd_name(b), SH_ARGS_MAX);
        say(msg);
        g_status = 2;
        return;
    }
    g_status = run_builtin(b, argc, argv);
}

/* Close the UFSD session before returning to READY (review R104-1). The
** close is a request to UFSD, so it needs authorization (osefs.c
** ose_fs_term), which is cleared and checked here at once, as for a file
** built-in. Returns 0 only if no session was open or the close ran to its
** end and the layer holds no session afterwards; otherwise the caller must
** not return to READY normally (fs_fatal). libufs 1.5.2 ufsfree() ignores
** UFSD's answer to the close, so "closed" here means: the request was made
** and nothing of the session is left in this shell. The guest test checks
** UFSD's own count of sessions (F UFSD,SESSIONS). */
static int do_term(void *unused)
{
    (void)unused;
#ifdef OMVS_TEST_HOOKS
    if (g_term_hook == 2)
        __asm__("ABEND\t3906" : : : "0", "1", "14", "15", "memory");
#endif
    ose_fs_term();
    return 0;
}

static int fs_close(void)
{
    char msg[120];
    int code;

    if (!ose_fs_active())
        return 0;
#ifdef OMVS_TEST_HOOKS
    if (g_term_hook == 1)
        ahook_refuse();
#endif
    if (auth_begin() != 0) {
        if (auth_end())
            fatal_end(1, attn_off());
        say("omvs: the UFSD session could not be closed: authorization was refused");
        return 1;
    }
    code = try(do_term, 0);
    if (auth_end())
        fatal_end(1, attn_off());
    if (code) {
        if ((code >> 12) & 0xFFF)
            sprintf(msg, "omvs: the UFSD session close ended by ABEND S%03X", (code >> 12) & 0xFFF);
        else
            sprintf(msg, "omvs: the UFSD session close ended by ABEND U%04d", code & 0xFFF);
        say(msg);
    }
    if (code || ose_fs_active()) {
        if (ose_fs_active())
            say("omvs: the UFSD session is still open");
        return 1;
    }
    return 0;
}

/* The UFSD session was not proven closed (review R104-1). Authorization and
** the attention exit are already proven cleared by finish(). UFSD keeps
** the session until the TSO session ends (then F UFSD,SESSIONS PRUNE can
** release it). Never returns. */
static void fs_fatal(void)
{
    say("omvs: the UFSD session of this shell may still be open in UFSD.");
    say("omvs: not returning to READY normally. LOGOFF now to end this TSO session.");
#ifdef OMVS_TEST_HOOKS
    hook_state("FATAL");
#endif
    __asm__("ABEND\t3905" : : : "0", "1", "14", "15", "memory");
}

static int shell(SHELLCTX *ctx)
{
    char line[OMVS_LINE_MAX + 1];
    const char *arg;
    int len, rc, code, errors = 0, warned = 0, kind;
    PR_PSTAT p;

    for (;;) {
        if (auth_jscb())                /* OSE-203: at every prompt */
            proc_fatal("omvs: SECURITY: JSCBAUTH is set at the prompt.");
        say(PROMPT);
        memset(line, 0, sizeof line);
        rc = term_get(line, OMVS_LINE_MAX, &len);
        if (g_after_wait) {             /* see run_wait() */
            g_after_wait = 0;
            if (attn_seen()) {
                say("omvs: attention during wait ignored");
                continue;
            }
        }
        if (attn_seen()) {
            sayn("omvs: attention (TGET rc=%d) - leaving the shell", rc, 0, 0);
            ctx->exit_code = EXIT_ATTN;
            return 0;
        }
        if (rc != 0) {
            sayn("omvs: terminal read failed, TGET rc=%d length=%d", rc, len, 0);
            if (++errors >= MAX_READ_ERRORS) {
                ctx->exit_code = 1;
                return 0;
            }
            continue;
        }
        errors = 0;
        line[len] = '\0';
        kind = line_classify(line, &code, &arg);
        if (kind != LINE_EXIT)
            warned = 0;
        switch (kind) {
        case LINE_EMPTY:
            break;
        case LINE_EXIT:
            ose_proc_status(&p);
            if (p.running > 0 && !warned) {
                sayn("omvs: %d processes are running; wait for them, or exit again to end them",
                     p.running, 0, 0);
                warned = 1;
                break;
            }
            if (p.running > 0)
                sayn("omvs: ended %d processes", end_children(), 0, 0);
            ctx->exit_code = code;
            return 0;
        case LINE_BADEXIT:
            say("omvs: exit: operand must be a number 0-255");
            break;
#ifdef OMVS_TEST_HOOKS
        case LINE_HOOK:
            if (run_hook(arg, ctx, len))
                return 0;
            break;
#endif
        default:
            run_line(arg);
            break;
        }
    }
}

int main(int argc, char **argv)
{
    SHELLCTX ctx;
    int rc, attn_rc, granted, fs_left;

    ctx.exit_code = 0;
    ctx.raw_abend = 0;

    say(BANNER1);
    say(BANNER2);
#ifdef OMVS_TEST_HOOKS
    if (argc > 1 && (strcmp(argv[1], "_nostax") == 0 || strcmp(argv[1], "_NOSTAX") == 0))
        attn_rc = 99;
    else
#else
    (void)argc;
    (void)argv;
#endif
        attn_rc = attn_on();
    if (attn_rc != 0) {
        sayn("omvs: attention exit could not be set (STAX rc=%d) - not starting", attn_rc, 0, 0);
        finish();
        sayn("omvs: exit %d", EXIT_NOSTAX, 0, 0);
        return EXIT_NOSTAX;
    }

    /* Can this user obtain the authorization libufs needs? Released at once,
    ** and proven released before the prompt. */
    granted = auth_begin() == 0;
    if (auth_end())
        fatal_end(1, attn_off());
    if (granted) {
        say("omvs: file access available (this user holds the SVC 244 grant).");
    } else {
        say("omvs: file access refused: this user has no SVC 244 grant.");
        say("omvs: the lab shell needs an ADMIN-class user for files (ADR 0009).");
    }

    rc = try(shell, &ctx);
    if (rc != 0 && !g_proc_fatal) {
        sayn("omvs: recovered from ABEND S%03X U%04d", (rc >> 12) & 0xFFF, rc & 0xFFF, 0);
        ctx.exit_code = EXIT_ABEND;
    }
    if (g_proc_fatal || ose_children() > 0)     /* OSE-203: attention, recovery, exit */
        end_children();                 /* fatal here, outside try(), if not clean */
    if (g_proc_fatal)                   /* a process-side fatal end in shell() */
        fatal_end(auth_end(), attn_off());
    fs_left = fs_close();
    finish();
    if (fs_left)
        fs_fatal();
    if (rc != 0)
        say("omvs: authorization cleared (JSCBAUTH checked)");

#ifdef OMVS_TEST_HOOKS
    if (ctx.raw_abend) {
        sayn("OMVST ABENDX BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("ABENDX-HELD");
        __asm__("ABEND\t3902" : : : "0", "1", "14", "15", "memory");
    }
    hook_state("END");
#endif
    sayn("omvs: exit %d", ctx.exit_code, 0, 0);
    return ctx.exit_code;
}
