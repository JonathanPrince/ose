/* omvs.h - OSE-101 OMVS shell skeleton. SINGLE-USER LAB ONLY (ADR 0009).
**
** Terminal: TSO line mode through TPUT/TGET (SVC 93) and an attention exit
** (STAX, SVC 96), per the OSE-011 terminal audit A-5. Authorization: RAKF
** SVC 244 sets or clears JSCBAUTH for the whole job step, i.e. the TSO
** session (identity audit UD-3); see omvsauth.c for the lifetime rules.
*/
#ifndef OSE_OMVS_H
#define OSE_OMVS_H

#define OMVS_LINE_MAX 255

/* ---- omvsterm.c */
int  term_put(const char *text);            /* TPUT EDIT,WAIT; returns TPUT RC     */
int  term_tput(const char *text);           /* always TPUT, never the hook         */
void term_hook(int (*fn)(const char *text)); /* OSE-210: term_put goes to fn (0: TPUT) */
int  term_get(char *buf, int max, int *len); /* TGET EDIT,WAIT; returns TGET RC     */
int  attn_on(void);                    /* STAX: establish the attention exit */
int  attn_off(void);                   /* STAX: cancel it; 0 = cancelled     */
int  attn_seen(void);                  /* 1 if the last TGET got RC 8 (attention) */

/* ---- omvsauth.c */
int  auth_jscb(void);                       /* JSCBAUTH bit: 1 set, 0 clear       */
int  auth_testauth(void);                   /* TESTAUTH FCTN=1 RC: 0 = authorized */
int  auth_begin(void);                      /* SVC 244 on; 0 if now authorized    */
int  auth_end(void);                        /* SVC 244 off if set; returns JSCBAUTH after */
unsigned jscb_addr(void);                   /* TCBJSCB, 24-bit                   */
unsigned jstcb_addr(void);                  /* TCBJSTCB, 24-bit                  */
int  auth_held(void);                       /* this shell set it and has not cleared */

#ifdef OMVS_TEST_HOOKS
void thook_badcancel(void);           /* _staxfail: skip the cancel, RC 99 */
void ahook_noclear(void);            /* _clearfail: skip the SVC 244 clear   */
void ahook_refuse(void);            /* _termauthfail: refuse the next begin */
#endif

/* ---- omvsreg.c (no MVS dependency): the path-to-module registry, OSE-103 */
#define REG_PATH_MAX 255
const char *reg_resolve(const char *word, char *path_out); /* member, or 0: not registered */
const char *reg_split(const char *line, char *word);      /* first word into word; returns the rest */
int  reg_count(void);
const char *reg_entry(int i, const char **member);

/* ---- omvsexec.c: run a registered module fetched from the OSE library, OSE-103 */
#define EXT_PARM_MAX 100                    /* as a batch PARM                    */
enum {                                      /* EXTRES.refused                     */
    EXT_RAN = 0,
    EXT_IN_JPA,                             /* a copy of that name was already loaded */
    EXT_NOT_IN_LIBRARY,                     /* BLDL: not in the OSE library       */
    EXT_LOAD_FAILED,                        /* LOAD's error exit (load_code)      */
    EXT_NOT_FETCHED                         /* the loaded copy's CDE failed the check */
};
typedef struct {
    int      refused;                       /* EXT_* (0: the module ran)          */
    int      ran;                           /* 1 if the module was called         */
    int      rc;                            /* its return code (-1 if not run)    */
    int      abend;                         /* try() code of its ABEND, 0 if none */
    unsigned load_code;                     /* LOAD completion code (0x806 ...)   */
    int      delete_rc;                     /* DELETE RC after the run            */
    int      left_loaded;                   /* a CDE remained after DELETE        */
} EXTRES;
void *ext_library_dcb(void);                /* TCBJLB: the CALLed library, or 0   */
int  ext_in_library(const char *member, void *dcb); /* BLDL: 1 in that library, 0 not, -1 error */
/* env: an OSE environment block (src/cmds/oseenv.h) passed as word 2 of the
** R1 list, or 0 for a one-word list (OSE-104 acceptance 4) */
int  ext_run(const char *member, void *dcb, const char *args, const void *env, EXTRES *res); /* returns res->refused */
/* OSE-203: steps 1-4 alone (EXT_RAN with *epa, or EXT_*), and step 6 */
int  ext_prepare(const char *member, void *dcb, EXTRES *res, void **epa);
void ext_unload(const char *member, EXTRES *res);
/* test hooks and diagnostics: the job pack area CDE of member (where: 1 this
** task, 2 job step task), and LOAD of member from dcb, kept loaded */
void *ext_jpa_find(const char *member, int *where);
void *ext_load(const char *member, void *dcb, unsigned *load_code); /* by name: test hooks only */
#ifdef OMVS_TEST_HOOKS
int  ext_test_swap(const char *a, const char *b); /* _swap: next A runs with B's directory entry data */
#endif

/* ---- omvsargs.c (no MVS dependency): words of a built-in's line, OSE-104 */
#define SH_ARGS_MAX 32
#define SH_SPLIT_QUOTE   (-1)               /* a quote is not closed       */
#define SH_SPLIT_TOOMANY (-2)               /* more than max words         */
int  sh_split(char *line, char **argv, int max); /* in place; argc or SH_SPLIT_* */

/* OSE-209 (design docs/research/2026-12-13-foreground-pipelines-design.md
** §2): split a line into pipeline stages at each unquoted `|`, in place,
** under sh_split's quote rule, and classify every unquoted `&`. Returns the
** number of stages (stage[0..n-1] point into line), or SH_PIPE_*. A
** trailing `&` on a one-stage line is removed and sets *bg; every other
** unquoted `&` is a syntax error. */
#define SH_STAGES_MAX    5                  /* 8 slots, 4 pipes (§8)       */
#define SH_PIPE_EMPTY    (-1)               /* a stage with nothing in it  */
#define SH_PIPE_QUOTE    (-2)               /* a quote is not closed       */
#define SH_PIPE_TOOMANY  (-3)               /* more than max stages        */
#define SH_PIPE_AMP      (-4)               /* an `&` other than a trailing one */
#define SH_PIPE_BGPIPE   (-5)               /* a trailing `&` after a `|`  */
int  sh_stages(char *line, char **stage, int max, int *bg);
/* OSE-211 U2: 1 if "cat ..." (argv[0] "cat") runs /bin/cat, 0 if the
** built-in: external when every operand is "-" or there is none. */
int  sh_catext(int argc, char *const argv[]);
int  sh_haspipe(const char *line);          /* 1: an unquoted `|` in line  */

/* OSE-212: one output redirection (design note 2026-12-15 §3), found under
** sh_split's quote rule in a whole command line. `>` or `>>`, blanks allowed
** before the file word, the word's quotes removed into file (fsz bytes).
** On success the operator and its word are blanked out of line. Returns
** SH_REDIR_NONE, _OUT or _APPEND, or a refusal; for _NOTSUP *bad names the
** operator ("<", "n>", ">|", ">&", ">>>"). An unclosed quote outside a
** file word is left to sh_stages. */
#define SH_REDIR_NONE     0
#define SH_REDIR_OUT      1                 /* >                           */
#define SH_REDIR_APPEND   2                 /* >>                          */
#define SH_REDIR_QUOTE   (-1)               /* the file word's quote is open */
#define SH_REDIR_NOTSUP  (-2)               /* another redirection operator */
#define SH_REDIR_TWO     (-3)               /* more than one redirection   */
#define SH_REDIR_NOFILE  (-4)               /* no file word after it       */
#define SH_REDIR_LONG    (-5)               /* the file word is too long   */
int  sh_redir(char *line, char *file, unsigned fsz, const char **bad);

/* OSE-209 §4 checks 2-5, before anything is started (no side effect): n
** stages whose command words are word[0..n-1]. builtin(w) is 1 for a
** built-in, `wait` or `exit`; resolve(w) the registered module or 0.
** Returns SH_JOB_OK, or a refusal with *bad the stage it is about (for
** SH_JOB_DUP the later of the two). */
enum { SH_JOB_OK = 0, SH_JOB_BUILTIN, SH_JOB_NOTFOUND, SH_JOB_DUP, SH_JOB_ROOM };
int  sh_jobchk(int n, char *const word[], int (*builtin)(const char *),
               const char *(*resolve)(const char *), int free_slots, int free_pipes, int *bad);

/* ---- omvsenv.c (no MVS dependency): the shell's variables, OSE-104 */
#define SH_ENV_MAX       32                 /* variables                   */
#define SH_ENV_VALUE_MAX 200                /* characters of a value       */
#define SH_ENV_EINVAL    (-1)               /* not a valid name            */
#define SH_ENV_ETOOLONG  (-2)               /* value too long              */
#define SH_ENV_EFULL     (-3)               /* SH_ENV_MAX reached          */
int  sh_env_valid(const char *name);
int  sh_env_set(const char *name, const char *value);   /* 0 or SH_ENV_E*  */
const char *sh_env_get(const char *name);               /* value or 0      */
int  sh_env_unset(const char *name);                    /* 0 or SH_ENV_EINVAL */
int  sh_env_count(void);
const char *sh_env_entry(int i, const char **value);    /* name or 0       */
void sh_env_reset(void);
int  sh_env_block(void *buf, unsigned size);   /* OSE block (oseenv.h): its length, or -1 */

/* ---- omvscmd.c: the built-in commands, OSE-104 */
int  cmd_out(const char *text);             /* one terminal line; 0 or TPUT RC */
const void *cmd_find(const char *name);     /* the built-in, or 0          */
int  cmd_files(const void *b);              /* 1: runs in the SVC 244 window */
const char *cmd_name(const void *b);
int  cmd_call(const void *b, int argc, char **argv); /* its exit status */
/* OSE-212: standard output of a built-in. cmd_put writes a line to the
** terminal, or to the redirection target (the line and X'15'). Inside the
** SVC 244 window only: cmd_rdbegin opens the target (">>": the backup
** rewrite, omvsredir.c) and reports its own failure (1); cmd_rdend
** closes it, 1 after a write error (reported unless quiet). */
int  cmd_put(const char *text);
const void *cmd_null(void);                 /* the empty command (`> f`)   */
int  cmd_rdbegin(const void *b, int argc, char **argv, const char *path, int append);
int  cmd_rdend(int quiet);
int  cmd_rdactive(void);                    /* a redirection is between its open's first call and its end */
int  cmd_rdabort(void);                     /* R212-1: close all after an ABEND; 0 or the number still open */
void cmd_rdfail(void);                      /* R212-4: before the shell ends: what is still held */
#ifdef OMVS_TEST_HOOKS
void cmd_test_putfail(void);                /* _putfail: the next cmd_out fails */
int  th_mkfile(int argc, char **argv);      /* tests/guest/omvs/omvsth.c   */
int  th_mkbin(int argc, char **argv);
int  th_sha(int argc, char **argv);
#endif

/* ---- omvsline.c (no MVS dependency) */
enum { LINE_EMPTY, LINE_EXIT, LINE_BADEXIT, LINE_HOOK, LINE_OTHER, LINE_PIPE };
int  line_classify(const char *line, int *exit_code, const char **arg);
/* OSE-212 R212-2: a redirection on exit or a non-built-in test hook; SH_REDIR_* */
int  line_redir_pre(int kind, const char *line, int (*builtin)(const char *), const char **bad);

#endif
