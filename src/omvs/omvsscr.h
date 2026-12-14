/* omvsscr.h - OSE-210: the full-screen shell's screen model.
**
** Pure C, no SVC: layout, scrollback, retrieve stack, status indicator,
** PF key table, escape conversion, 3270 outbound data stream and inbound
** parse. Design note docs/research/2026-12-12-omvs-full-screen-design.md
** §2 (layout), §3 (MORE..., AUTOSCROLL, NOT ACCEPTED), §4 (keys), §5
** (escape conversion), §8 (storage), §10 (subcommands, start operands),
** §11 (bytes shown on the screen only).
**
** Byte layers (§11): program output (the scrollback) and terminal input
** are EBCDIC bytes and are handled here as numeric constants that are the
** same in IBM-037 and IBM-1047. Only the shell's own text (`===>`, the
** status and PF lines, messages) comes from C string literals. Nothing
** here depends on decision F2: the escape characters and the substitute
** byte are parameters, and the code-page-variant escape forms (appendix D
** `(` `)` `[` `]` `^` and the table-specific Table 15) are not converted.
**
** The 3270 orders, the buffer address code and the AIDs follow BREXX/370
** FSS (fss/fss.c, fss/fss.h at 5aabe493; BSD-style licence, Copyright
** (c) 2012-2013 Tommy Sprinkle); see omvsscr.c. */
#ifndef OSE_OMVSSCR_H
#define OSE_OMVSSCR_H

#define OSC_ROWS_MIN   24
#define OSC_COLS_MIN   80
#define OSC_ROWS_MAX   62               /* 14-bit buffer addresses         */
#define OSC_COLS_MAX   160
#define OSC_LINES_MIN  25               /* LINES(n), ZOS-CMD               */
#define OSC_LINES_MAX  3000
#define OSC_INPUT_MAX  255              /* the OSE-208 line limit          */
#define OSC_RETR_N     20               /* retrieve stack (§4)             */
#define OSC_ESC_MAX    8                /* ESCAPE('...'), ZOS-CMD          */
#define OSC_MSG_MAX    160
#define OSC_STAT_W     20               /* "NOT ACCEPTED/MORE..."          */

/* EBCDIC bytes the model interprets (identical in IBM-037 and IBM-1047) */
#define OSC_E_NL       0x15             /* ends a line                     */
#define OSC_E_HT       0x05             /* tab, to a multiple of 8         */
#define OSC_E_BEL      0x2F             /* alarm                           */
#define OSC_E_BLANK    0x40
#define OSC_E_CENT     0x4A             /* ¢ in both; F2 picks the default */

/* PF key and subcommand functions (§4, §10; ZOS-CMD names) */
enum {
    OSC_F_NONE = 0,
    OSC_F_HELP, OSC_F_SUBCMD, OSC_F_RETURN, OSC_F_TOP, OSC_F_BOTTOM,
    OSC_F_TSO, OSC_F_BACKSCR, OSC_F_SCROLL, OSC_F_NEXTSESS, OSC_F_REFRESH,
    OSC_F_FWDRETR, OSC_F_RETRIEVE, OSC_F_HALFSCR, OSC_F_CONTROL,
    OSC_F_HIDE, OSC_F_NOHIDE, OSC_F_PFSHOW, OSC_F_NOPFSHOW, OSC_F_ALARM,
    OSC_F_NOALARM, OSC_F_AUTOSCROLL, OSC_F_NOAUTOSCROLL, OSC_F_QUIT,
    OSC_F_QUITALL, OSC_F_OPEN, OSC_F_CLOSE, OSC_F_PREVSESS, OSC_F_ECHO,
    OSC_F_NOECHO,
    /* not PF functions: other keys */
    OSC_F_ENTER, OSC_F_CLEAR, OSC_F_RESHOW, OSC_F_PA3,
    OSC_F_COUNT
};

/* 3270 AIDs (BREXX fss.h; PA3 X'6B' is hypothesis H-S4) */
#define OSC_AID_ENTER  0x7D
#define OSC_AID_CLEAR  0x6D
#define OSC_AID_PA2    0x6E             /* reshow                          */
#define OSC_AID_PA3    0x6B
#define OSC_AID_PA1    0x6C             /* attention under STTMPMD KEYS=ALL
                                           (H-S12, run 20261214T105026Z-1922) */

/* status base states (§3) */
enum { OSC_S_RUNNING = 0, OSC_S_INPUT, OSC_S_SUBCMD };

/* osc_key results: what the caller (omvs.c) has to do */
enum {
    OSC_K_DONE = 0,                     /* handled here; redraw            */
    OSC_K_LINE,                         /* Enter with a line: osc_conv it  */
    OSC_K_SUBCMD,                       /* run the input as a subcommand   */
    OSC_K_REFRESH,                      /* drain, leave INPUT              */
    OSC_K_RETURN,                       /* leave subcommand mode / help    */
    OSC_K_HELP,
    OSC_K_QUIT,
    OSC_K_CONTROL,                      /* Enter as CONTROL (§5)           */
    OSC_K_NOTPROV                       /* message set; nothing else       */
};

/* osc_conv results */
#define OSC_CV_LINE    0                /* out[0..*outn), flags            */
#define OSC_CV_INTR    1                /* ¢c or ¢v alone: interrupt (F1)  */
#define OSC_CV_LONG    2                /* longer than OSC_INPUT_MAX       */
#define OSC_FL_CTRLD   0x01U            /* = OTTY_CTRLD                    */
#define OSC_FL_NONL    0x02U            /* = OTTY_NONL                     */

typedef struct {
    unsigned char *row;                 /* lines x cols bytes              */
    unsigned char *len;                 /* lines: used bytes of each row   */
    unsigned       lines, cols;
    unsigned long  total;               /* rows ever begun (monotonic)     */
    unsigned       open;                /* the last row is unterminated    */
} OSC_SB;

typedef struct {
    /* geometry and options */
    unsigned       rows, cols;
    int            pfshow, autoscroll, alarm, hidden;
    unsigned char  esc[OSC_ESC_MAX];    /* escape characters (terminal)    */
    unsigned       nesc;
    unsigned char  sub;                 /* substitute for orders (§11)     */
    unsigned char  pf[24];              /* OSC_F_* per PF1..PF24           */
    /* state */
    OSC_SB         sb;
    unsigned long  top;                 /* first output row shown          */
    unsigned long  mark;                /* first row not seen at last key  */
    int            state;               /* OSC_S_*                         */
    int            notacc;              /* NOT ACCEPTED                    */
    int            intr;                /* INTERRUPT SENT until the next key (§6) */
    int            bell;                /* a BEL arrived; WCC alarm once   */
    unsigned char  in[OSC_INPUT_MAX];   /* the input field's content       */
    unsigned       inlen;
    char           msg[OSC_MSG_MAX + 1];/* top message (ZOS-UG p.14)       */
    unsigned char  retr[OSC_RETR_N][OSC_INPUT_MAX];
    unsigned char  retrlen[OSC_RETR_N];
    unsigned       nretr, retrnew;      /* count; index of the newest      */
    int            retrpos;             /* -1: none recalled since a push  */
} OSC_SCR;

/* ---- setup */
/* Bytes needed for the scrollback of `lines` rows of `cols` columns. */
unsigned long osc_sbsize(unsigned lines, unsigned cols);
/* Default LINES: four output areas (§8, F4), at least OSC_LINES_MIN. */
unsigned osc_deflines(unsigned rows, unsigned cols);
/* Initialise with a scrollback block of osc_sbsize(lines, cols) bytes.
** 0, or -1 if the geometry or lines are out of range. Defaults: PFSHOW,
** AUTOSCROLL, ALARM, NOHIDE, the z/OS PF table, no escape characters
** (the caller sets them, osc_setesc), substitute byte X'4B'. */
int  osc_init(OSC_SCR *s, unsigned rows, unsigned cols, unsigned lines, void *mem);
/* ESCAPE('...'): 1..8 single bytes; 0 or -1. */
int  osc_setesc(OSC_SCR *s, const unsigned char *e, unsigned n);
/* PFn(function): n 1..24, name as ZOS-CMD (any case); 0 or -1. */
int  osc_setpf(OSC_SCR *s, int n, const char *name);
/* A function or subcommand name (any case; PF/NOPF accepted) -> OSC_F_*
** or OSC_F_NONE. */
int  osc_fname(const char *name);

/* ---- layout (0-based screen rows) */
unsigned osc_outrows(const OSC_SCR *s);        /* output area height      */
unsigned osc_inpos(const OSC_SCR *s);          /* first input field byte  */
unsigned osc_inmax(const OSC_SCR *s);          /* input field length      */

/* ---- output: program bytes into the scrollback; the view follows (§3) */
void osc_put(OSC_SCR *s, const unsigned char *b, unsigned n);
int  osc_more(const OSC_SCR *s);               /* rows below the view     */
/* Copy screen row r of the output area (0-based) into buf (cols bytes);
** returns its length, bytes as stored (no substitution). */
unsigned osc_vrow(const OSC_SCR *s, unsigned r, unsigned char *buf);

/* ---- status and message */
const char *osc_status(const OSC_SCR *s);
void osc_setmsg(OSC_SCR *s, const char *m);    /* NULL clears             */

/* ---- keys */
/* An inbound record: AID, cursor, the input field. 0 or -1 (too short).
** The input field's bytes go to s->in (trailing blanks and nulls
** dropped); a record without the field leaves s->in unchanged. */
int  osc_parse(OSC_SCR *s, const unsigned char *b, unsigned n, unsigned char *aid);
/* AID -> OSC_F_*. */
int  osc_aidfn(const OSC_SCR *s, unsigned char aid);
/* Apply a function (key or subcommand); OSC_K_*. */
int  osc_key(OSC_SCR *s, int fn);
/* The user's input was accepted: push it on the retrieve stack, clear the
** field and NOT ACCEPTED. */
void osc_accept(OSC_SCR *s);

/* ---- escape conversion (§5) */
int  osc_conv(const OSC_SCR *s, const unsigned char *in, unsigned n, int control,
              unsigned char *out, unsigned *outn, unsigned *flags);

/* ---- outbound data stream */
/* Buffer size osc_build needs: rows x cols x 2, as BREXX (fss.c:439). */
unsigned long osc_bufsize(const OSC_SCR *s);
/* Erase/Write Alternate of the whole screen into buf; its length. */
unsigned osc_build(OSC_SCR *s, unsigned char *buf, unsigned long max);
/* R210-9: a Write that rewrites the output rows and the status only (no
** MDT reset, no cursor order; the input field is not addressed). 0 if buf
** is too small. */
unsigned osc_settle(OSC_SCR *s, unsigned char *buf, unsigned long max);

/* 3270 buffer address code (12-bit form up to 4095, else 14-bit) */
void osc_addr(unsigned pos, unsigned char *b2);
unsigned osc_daddr(const unsigned char *b2);

/* ---- the full-screen calls (omvsfs.c; design §9a, §12). The shell's own
** task only, problem state, unauthorized, never inside an SVC 244 window.
** Every call returns the SVC's R15. */
#define OSC_TG_DATA    0                /* TGET: input in buf, *len bytes  */
#define OSC_TG_NONE    4                /* TGET NOWAIT: no input (H-S2)    */
#define OSC_TG_ATTN    8                /* attention (X-1; NOWAIT: H-S3)   */
/* sttmpmd(on): 0 off; 1 on (KEYS=NO); 1 | OSC_TMP_KEYS on with KEYS=ALL,
   "pass attn. and clear keys to command processor" (IKJTSB TSBKEYS,
   STTMPMD macro, ZA24648; H-S12) */
#define OSC_TMP_KEYS   2
#define OSC_FS_SEAMRC  99               /* the test seam's RC              */
enum { OSC_FS_GTTERM = 0, OSC_FS_STFSMODE, OSC_FS_STTMPMD, OSC_FS_STLINENO,
       OSC_FS_TPUT, OSC_FS_TGET, OSC_FS_N };
typedef struct {
    /* GTTERM: primary and alternate screen sizes */
    int (*gtterm)(unsigned *prows, unsigned *pcols, unsigned *arows, unsigned *acols);
    int (*stfsmode)(int on);
    int (*sttmpmd)(int on);
    int (*stlineno)(int line);
    /* TPUT FULLSCR of a built data stream */
    int (*tputfs)(const unsigned char *b, unsigned n);
    /* TGET ASIS, WAIT (wait != 0) or NOWAIT; *len the bytes received */
    int (*tgetas)(unsigned char *b, unsigned max, int wait, unsigned *len);
} OSC_FSOPS;
void osc_mvsops(OSC_FSOPS *o);          /* the SVC forms (omvsfs.c)        */
#ifdef OMVS_TEST_HOOKS
/* Test build only (S-12, S-14): the next osc_fsfail[k] calls of kind k
** fail with OSC_FS_SEAMRC without issuing the SVC. */
extern int osc_fsfail[OSC_FS_N];
#endif

#endif
