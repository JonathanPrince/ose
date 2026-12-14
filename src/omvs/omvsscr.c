/* omvsscr.c - OSE-210: the full-screen shell's screen model (omvsscr.h).
**
** Design note docs/research/2026-12-12-omvs-full-screen-design.md §2-§5,
** §8, §10, §11. Pure C, no SVC; driven by tests/host/c-omvs/test_omvsscr.c.
**
** The 3270 data stream forms (Erase/Write Alternate X'7E', WCC, SBA X'11',
** SF X'1D', IC X'13'), the buffer address code with its 64-entry table,
** the attribute bits and the AIDs are taken from BREXX/370 FSS at
** 5aabe493 (fss/fss.c:60-140, 1060-1310; fss/fss.h:59-85):
**
**   Copyright (c) 2012-2013 Tommy Sprinkle. Redistribution and use in
**   source and binary forms, with or without modification, are permitted
**   provided that the copyright notice and this condition are retained
**   (BSD-style licence, fss.c:1-5).
**
** Escape conversion: z/OS 3.1 UNIX System Services User's Guide (SA23-2279)
** appendix D: Tables 13 and 14 (printed pages 303-304) and Table 16
** (page 306, BPXFX111, the null conversion table: decision F2 (b), CP037
** terminal and program bytes with no conversion, 2026-12-14, probe G-CP run
** 20261214T073331Z-64393). Typed characters and results are CP037 bytes;
** the control characters are the EBCDIC ones. Table 16's row "] ]" has no
** escape form in the guide's text and is not converted. */
#include <string.h>
#include "omvsscr.h"

/* ---- 3270 (BREXX FSS) */
#define O_EWA   0x7E                    /* Erase/Write Alternate           */
#define O_W     0xF1                    /* Write                           */
#define O_SBA   0x11
#define O_SF    0x1D
#define O_IC    0x13
#define WCC_BASE 0xC3                   /* keyboard restore, reset MDT     */
#define WCC_KEEP 0xC2                   /* keyboard restore only (no MDT reset) */
#define WCC_ALARM 0x04
#define A_PROT  0x30                    /* protected (skip)                */
#define A_HI    0x08
#define A_NON   0x0C                    /* not displayed                   */
#define A_MDT   0x01

static const unsigned char x3270[64] = {
    0x40, 0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7,
    0xC8, 0xC9, 0x4A, 0x4B, 0x4C, 0x4D, 0x4E, 0x4F,
    0x50, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7,
    0xD8, 0xD9, 0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F,
    0x60, 0x61, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7,
    0xE8, 0xE9, 0x6A, 0x6B, 0x6C, 0x6D, 0x6E, 0x6F,
    0xF0, 0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7,
    0xF8, 0xF9, 0x7A, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F
};

void osc_addr(unsigned pos, unsigned char *b2)
{
    if (pos <= 4095) {
        b2[0] = x3270[(pos >> 6) & 0x3F];
        b2[1] = x3270[pos & 0x3F];
    } else {
        b2[0] = (unsigned char)((pos >> 8) & 0x3F);
        b2[1] = (unsigned char)(pos & 0xFF);
    }
}

unsigned osc_daddr(const unsigned char *b2)
{
    unsigned a = ((unsigned)b2[0] << 8) | b2[1];

    if (b2[0] & 0xC0)
        return (a & 0x3F) | ((a & 0x3F00) >> 2);
    return a & 0x3FFF;
}

/* ---- names (§4, §10; ZOS-CMD spelling). Upper case; mixed-case PF line
** labels as z/OS shows them (ZOS-UG Figure 7). */
static const struct { const char *name; const char *label; } fnames[OSC_F_COUNT] = {
    {"", ""},
    {"HELP", "Help"}, {"SUBCOMMAND", "SubCmd"}, {"RETURN", "HlpRetrn"},
    {"TOP", "Top"}, {"BOTTOM", "Bottom"}, {"TSO", "TSO"},
    {"BACKSCR", "BackScr"}, {"SCROLL", "Scroll"}, {"NEXTSESS", "NextSess"},
    {"REFRESH", "Refresh"}, {"FWDRETR", "FwdRetr"}, {"RETRIEVE", "Retrieve"},
    {"HALFSCR", "HalfScr"}, {"CONTROL", "Control"}, {"HIDE", "Hide"},
    {"NOHIDE", "NoHide"}, {"PFSHOW", "PFShow"}, {"NOPFSHOW", "NoPFShow"},
    {"ALARM", "Alarm"}, {"NOALARM", "NoAlarm"}, {"AUTOSCROLL", "AutoScr"},
    {"NOAUTOSCROLL", "NoAutoScr"}, {"QUIT", "Quit"}, {"QUITALL", "QuitAll"},
    {"OPEN", "Open"}, {"CLOSE", "Close"}, {"PREVSESS", "PrevSess"},
    {"ECHO", "Echo"}, {"NOECHO", "NoEcho"},
    {"", ""}, {"", ""}, {"", ""}, {"", ""}
};

static const struct { const char *name; int fn; } faliases[] = {
    {"SUBCMD", OSC_F_SUBCMD}, {"HLPRETRN", OSC_F_RETURN},
    {"PF", OSC_F_PFSHOW}, {"NOPF", OSC_F_NOPFSHOW}, {0, 0}
};

static const unsigned char pfdefault[12] = {
    OSC_F_HELP, OSC_F_SUBCMD, OSC_F_RETURN, OSC_F_TOP, OSC_F_BOTTOM, OSC_F_TSO,
    OSC_F_BACKSCR, OSC_F_SCROLL, OSC_F_NEXTSESS, OSC_F_REFRESH, OSC_F_FWDRETR,
    OSC_F_RETRIEVE
};

/* case-insensitive equality of two compiled literals' letters, without
** the locale (code-page neutral: the alphabets are compiled literals) */
static int upc(int c)
{
    static const char lo[] = "abcdefghijklmnopqrstuvwxyz";
    static const char up[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    const char *p;

    if (c == 0)
        return 0;
    p = strchr(lo, c);
    return p ? up[p - lo] : c;
}

static int sameword(const char *a, const char *b)
{
    while (*a && *b && upc((unsigned char)*a) == upc((unsigned char)*b)) {
        a++;
        b++;
    }
    return *a == 0 && *b == 0;
}

int osc_fname(const char *name)
{
    int i;

    if (name == 0 || *name == 0)
        return OSC_F_NONE;
    for (i = 1; i <= OSC_F_NOECHO; i++)
        if (sameword(name, fnames[i].name))
            return i;
    for (i = 0; faliases[i].name; i++)
        if (sameword(name, faliases[i].name))
            return faliases[i].fn;
    return OSC_F_NONE;
}

/* ---- setup */
unsigned long osc_sbsize(unsigned lines, unsigned cols)
{
    return (unsigned long)lines * cols + lines;
}

unsigned osc_deflines(unsigned rows, unsigned cols)
{
    unsigned n = 4 * (rows > 4 ? rows - 4 : 0);

    (void)cols;
    if (n < OSC_LINES_MIN)
        n = OSC_LINES_MIN;
    if (n > OSC_LINES_MAX)
        n = OSC_LINES_MAX;
    return n;
}

int osc_init(OSC_SCR *s, unsigned rows, unsigned cols, unsigned lines, void *mem)
{
    int i;

    if (s == 0 || mem == 0 || rows < OSC_ROWS_MIN || rows > OSC_ROWS_MAX
        || cols < OSC_COLS_MIN || cols > OSC_COLS_MAX
        || lines < OSC_LINES_MIN || lines > OSC_LINES_MAX)
        return -1;
    memset(s, 0, sizeof *s);
    s->rows = rows;
    s->cols = cols;
    s->pfshow = 1;
    s->autoscroll = 1;
    s->alarm = 1;
    s->sub = 0x4B;
    for (i = 0; i < 24; i++)
        s->pf[i] = pfdefault[i % 12];
    s->sb.row = (unsigned char *)mem;
    s->sb.len = (unsigned char *)mem + (unsigned long)lines * cols;
    s->sb.lines = lines;
    s->sb.cols = cols;
    s->state = OSC_S_RUNNING;
    s->retrpos = -1;
    return 0;
}

int osc_setesc(OSC_SCR *s, const unsigned char *e, unsigned n)
{
    if (n < 1 || n > OSC_ESC_MAX)
        return -1;
    memcpy(s->esc, e, n);
    s->nesc = n;
    return 0;
}

int osc_setpf(OSC_SCR *s, int n, const char *name)
{
    int f = osc_fname(name);

    if (n < 1 || n > 24 || f == OSC_F_NONE)
        return -1;
    s->pf[n - 1] = (unsigned char)f;
    return 0;
}

/* ---- layout (§2). Rows 0-based: output 0..inrow-1; "===>" and the input
** field from inrow; the status at the right of inrow+1; PF lines after. */
static unsigned inrow(const OSC_SCR *s)
{
    return s->pfshow ? s->rows - 4 : s->rows - 2;
}

unsigned osc_outrows(const OSC_SCR *s)
{
    return inrow(s);
}

unsigned osc_inpos(const OSC_SCR *s)
{
    return inrow(s) * s->cols + 5;
}

static unsigned statattr(const OSC_SCR *s)
{
    return (inrow(s) + 1) * s->cols + s->cols - OSC_STAT_W - 2;
}

unsigned osc_inmax(const OSC_SCR *s)
{
    unsigned n = statattr(s) - osc_inpos(s);

    return n > OSC_INPUT_MAX ? OSC_INPUT_MAX : n;
}

/* rows of the output area that show scrollback (a message takes two) */
static unsigned vh(const OSC_SCR *s)
{
    return inrow(s) - (s->msg[0] ? 2 : 0);
}

/* ---- scrollback and view (§3) */
static unsigned long sbfirst(const OSC_SB *b)
{
    return b->total > b->lines ? b->total - b->lines : 0;
}

static unsigned long bottomtop(const OSC_SCR *s)
{
    unsigned long f = sbfirst(&s->sb), t;

    t = s->sb.total > vh(s) ? s->sb.total - vh(s) : 0;
    return t < f ? f : t;
}

/* the first row the user has not seen: an unterminated last row counts as
** unseen, because new output continues it */
static void setmark(OSC_SCR *s)
{
    unsigned long seen = s->sb.total - (s->sb.open ? 1 : 0);
    unsigned long m = s->top + vh(s);

    s->mark = m < seen ? m : seen;
}

static void follow(OSC_SCR *s)
{
    unsigned long f = sbfirst(&s->sb), bt = bottomtop(s), t;

    if (s->top < f)
        s->top = f;
    if (s->autoscroll) {
        t = bt < s->mark ? bt : s->mark;
        if (t > s->top)
            s->top = t;
    }
    if (s->top > bt)
        s->top = bt;
}

/* keep the view inside the scrollback (keys; output uses follow) */
static void clamp(OSC_SCR *s)
{
    unsigned long f = sbfirst(&s->sb), bt = bottomtop(s);

    if (s->top < f)
        s->top = f;
    if (s->top > bt)
        s->top = bt;
}

static void newrow(OSC_SB *b)
{
    b->len[b->total % b->lines] = 0;
    b->total++;
    b->open = 1;
}

static void emit(OSC_SB *b, unsigned char c)
{
    unsigned i;

    if (!b->open || b->len[(b->total - 1) % b->lines] >= b->cols)
        newrow(b);
    i = (unsigned)((b->total - 1) % b->lines);
    b->row[(unsigned long)i * b->cols + b->len[i]++] = c;
}

void osc_put(OSC_SCR *s, const unsigned char *p, unsigned n)
{
    OSC_SB *b = &s->sb;
    unsigned i, k;

    for (i = 0; i < n; i++) {
        unsigned char c = p[i];

        if (c == OSC_E_NL) {
            if (!b->open)
                newrow(b);              /* an empty line */
            b->open = 0;
        } else if (c == OSC_E_BEL) {
            if (s->alarm)
                s->bell = 1;
        } else if (c == OSC_E_HT) {
            k = b->open ? b->len[(b->total - 1) % b->lines] : 0;
            if (k >= b->cols)
                k = 0;                  /* the tab starts the next row */
            k = 8 - k % 8;
            while (k--)
                emit(b, OSC_E_BLANK);
        } else
            emit(b, c);
    }
    follow(s);
}

int osc_more(const OSC_SCR *s)
{
    return s->top + vh(s) < s->sb.total;
}

unsigned osc_vrow(const OSC_SCR *s, unsigned r, unsigned char *buf)
{
    unsigned long a = s->top + r;
    unsigned i, n;

    if (r >= vh(s) || a >= s->sb.total || a < sbfirst(&s->sb))
        return 0;
    i = (unsigned)(a % s->sb.lines);
    n = s->sb.len[i];
    memcpy(buf, s->sb.row + (unsigned long)i * s->sb.cols, n);
    return n;
}

/* ---- status (ZOS-UG pp.20-21) and message */
const char *osc_status(const OSC_SCR *s)
{
    int more = osc_more(s), in = s->state == OSC_S_INPUT;

    if (s->state == OSC_S_SUBCMD)
        return "SUBCOMMAND";
    if (s->intr)
        return "INTERRUPT SENT";        /* design §6 */
    if (s->hidden) {
        if (s->notacc)
            return more ? "HIDDEN/NOTACC/MORE" : in ? "HIDDEN/NOTACC/INPUT" : "HIDDEN/NOT ACCEPTED";
        return more ? "HIDDEN/MORE" : in ? "HIDDEN/INPUT" : "INPUT HIDDEN";
    }
    if (s->notacc)
        return more ? "NOT ACCEPTED/MORE..." : "NOT ACCEPTED";
    return more ? "MORE..." : in ? "INPUT" : "RUNNING";
}

void osc_setmsg(OSC_SCR *s, const char *m)
{
    int atbottom = s->top >= bottomtop(s);

    if (m == 0)
        s->msg[0] = 0;
    else {
        strncpy(s->msg, m, OSC_MSG_MAX);
        s->msg[OSC_MSG_MAX] = 0;
    }
    /* the view height may have changed: a view at the bottom stays there */
    if (atbottom)
        s->top = bottomtop(s);
    clamp(s);
}

/* ---- keys (§4) */
int osc_parse(OSC_SCR *s, const unsigned char *b, unsigned n, unsigned char *aid)
{
    unsigned i, j, a, inpos = osc_inpos(s), max = osc_inmax(s);

    if (n < 1)
        return -1;
    *aid = b[0];
    i = 3;                              /* AID, cursor address */
    while (i < n) {
        if (b[i] != O_SBA || i + 2 >= n) {
            i++;                        /* not a field: skip */
            continue;
        }
        a = osc_daddr(b + i + 1);
        i += 3;
        j = i;
        while (j < n && b[j] != O_SBA)
            j++;
        if (a == inpos) {
            s->inlen = 0;
            for (; i < j; i++)
                if (b[i] != 0x00 && s->inlen < max)
                    s->in[s->inlen++] = b[i];
            while (s->inlen > 0 && s->in[s->inlen - 1] == OSC_E_BLANK)
                s->inlen--;
        }
        i = j;
    }
    return 0;
}

int osc_aidfn(const OSC_SCR *s, unsigned char aid)
{
    if (aid == OSC_AID_ENTER)
        return OSC_F_ENTER;
    if (aid == OSC_AID_CLEAR)
        return OSC_F_CLEAR;
    if (aid == OSC_AID_PA2)
        return OSC_F_RESHOW;
    if (aid == OSC_AID_PA3)
        return OSC_F_PA3;
    if (aid >= 0xF1 && aid <= 0xF9)
        return s->pf[aid - 0xF1];
    if (aid >= 0x7A && aid <= 0x7C)
        return s->pf[9 + aid - 0x7A];
    if (aid >= 0xC1 && aid <= 0xC9)
        return s->pf[12 + aid - 0xC1];
    if (aid >= 0x4A && aid <= 0x4C)
        return s->pf[21 + aid - 0x4A];
    return OSC_F_NONE;
}

static void retr_set(OSC_SCR *s)
{
    unsigned i = (unsigned)((s->retrnew + OSC_RETR_N - (unsigned)s->retrpos) % OSC_RETR_N);
    unsigned n = s->retrlen[i];

    if (n > osc_inmax(s))
        n = osc_inmax(s);
    memcpy(s->in, s->retr[i], n);
    s->inlen = n;
}

void osc_accept(OSC_SCR *s)
{
    if (s->inlen > 0) {
        s->retrnew = s->nretr == 0 ? 0 : (s->retrnew + 1) % OSC_RETR_N;
        memcpy(s->retr[s->retrnew], s->in, s->inlen);
        s->retrlen[s->retrnew] = (unsigned char)s->inlen;
        if (s->nretr < OSC_RETR_N)
            s->nretr++;
    }
    s->retrpos = -1;
    s->inlen = 0;
    s->notacc = 0;
    s->hidden = 0;
}

static void scroll(OSC_SCR *s, unsigned long d, int fwd)
{
    unsigned long f = sbfirst(&s->sb), bt = bottomtop(s);

    if (fwd)
        s->top = s->top + d > bt ? bt : s->top + d;
    else
        s->top = s->top > f + d ? s->top - d : f;
}

static int notprov(OSC_SCR *s, const char *m)
{
    osc_setmsg(s, m);
    setmark(s);
    return OSC_K_NOTPROV;
}

int osc_key(OSC_SCR *s, int fn)
{
    int rc = OSC_K_DONE;
    unsigned long h;

    osc_setmsg(s, 0);
    s->intr = 0;
    h = vh(s);
    switch (fn) {
    case OSC_F_ENTER:
        if (s->inlen == 0 && osc_more(s))
            scroll(s, h, 1);
        else
            rc = s->state == OSC_S_SUBCMD ? OSC_K_SUBCMD : OSC_K_LINE;
        break;
    case OSC_F_CLEAR:
        if (osc_more(s))
            scroll(s, h, 1);
        break;
    case OSC_F_SUBCMD:
        if (s->inlen > 0)
            rc = OSC_K_SUBCMD;
        else
            s->state = OSC_S_SUBCMD;
        break;
    case OSC_F_RETURN:   rc = OSC_K_RETURN; break;
    case OSC_F_HELP:     rc = OSC_K_HELP; break;
    case OSC_F_QUIT: case OSC_F_QUITALL: case OSC_F_CLOSE:
        rc = OSC_K_QUIT;
        break;
    case OSC_F_REFRESH: case OSC_F_RESHOW: case OSC_F_PA3:
        rc = OSC_K_REFRESH;
        break;
    case OSC_F_CONTROL:  rc = OSC_K_CONTROL; break;
    case OSC_F_TOP:      s->top = sbfirst(&s->sb); break;
    case OSC_F_BOTTOM:   s->top = bottomtop(s); break;
    case OSC_F_BACKSCR:  scroll(s, h, 0); break;
    case OSC_F_SCROLL:   scroll(s, h, 1); break;
    case OSC_F_HALFSCR:  scroll(s, h / 2 ? h / 2 : 1, 1); break;
    case OSC_F_HIDE:     s->hidden = 1; break;
    case OSC_F_NOHIDE:   s->hidden = 0; break;
    case OSC_F_PFSHOW:   s->pfshow = 1; break;
    case OSC_F_NOPFSHOW: s->pfshow = 0; break;
    case OSC_F_ALARM:    s->alarm = 1; break;
    case OSC_F_NOALARM:  s->alarm = 0; s->bell = 0; break;
    case OSC_F_AUTOSCROLL:   s->autoscroll = 1; break;
    case OSC_F_NOAUTOSCROLL: s->autoscroll = 0; break;
    case OSC_F_RETRIEVE:
        if (s->nretr) {
            s->retrpos = (s->retrpos + 1) % (int)s->nretr;
            retr_set(s);
        }
        break;
    case OSC_F_FWDRETR:
        if (s->nretr) {
            s->retrpos = s->retrpos <= 0 ? (int)s->nretr - 1 : s->retrpos - 1;
            retr_set(s);
        }
        break;
    case OSC_F_TSO:
        return notprov(s, "TSO: not provided; exit the shell to use TSO");
    case OSC_F_NEXTSESS: case OSC_F_PREVSESS: case OSC_F_OPEN:
        return notprov(s, "NEXTSESS/PREVSESS/OPEN: not provided; one session");
    case OSC_F_ECHO: case OSC_F_NOECHO:
        return notprov(s, "ECHO/NOECHO: not provided");
    default:
        return notprov(s, "No function is assigned to this key");
    }
    clamp(s);
    setmark(s);
    return rc;
}

/* ---- escape conversion (§5; appendix D Tables 13, 14) */
#define E_LC_D 0x84
#define E_UC_D 0xC4

static int isesc(const OSC_SCR *s, unsigned char c)
{
    unsigned i;

    for (i = 0; i < s->nesc; i++)
        if (s->esc[i] == c)
            return 1;
    return 0;
}

/* Ctrl-A .. Ctrl-Z as EBCDIC control characters (IBM-037 = IBM-1047) */
static const unsigned char ctl_az[26] = {
    0x01, 0x02, 0x03, 0x37, 0x2D, 0x2E, 0x2F, 0x16, 0x05, 0x15, 0x0B, 0x0C, 0x0D,
    0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x3C, 0x3D, 0x32, 0x26, 0x18, 0x19, 0x3F
};

/* the letter index 0..25 of an EBCDIC letter, or -1 */
static int letter(unsigned char c)
{
    unsigned char l = (unsigned char)(c & 0xBF);    /* upper -> lower case */

    if (c < 0x81 || (c >= 0xAA && c < 0xC1) || c > 0xE9)
        return -1;
    if (l >= 0x81 && l <= 0x89)
        return l - 0x81;
    if (l >= 0x91 && l <= 0x99)
        return 9 + l - 0x91;
    if (l >= 0xA2 && l <= 0xA9)
        return 18 + l - 0xA2;
    return -1;
}

/* the converted byte of escape + c, or -1 if (c) is not in the table */
static int escconv(unsigned char c)
{
    int k = letter(c);

    if (k >= 0)
        return ctl_az[k];
    switch (c) {
    case 0x7C: case 0xF0: return 0x00;  /* @ 0  NUL                    */
    case 0xF2:            return 0x27;  /* 2    ESC                    */
    case 0xF3:            return 0x1C;  /* 3    IS4                    */
    case 0xF4:            return 0x1D;  /* 4    IS3                    */
    case 0xF5:            return 0x1E;  /* 5    IS2                    */
    case 0xF6: case 0x6D: return 0x1F;  /* 6 _  IS1                    */
    case 0xBA:            return 0x27;  /* [    ESC (Table 14)         */
    case 0xBB:            return 0x1D;  /* ]    IS3 (Table 14)         */
    case 0x4D:            return 0xBA;  /* (    [   (Table 13)         */
    case 0x5D:            return 0xBB;  /* )    ]   (Table 13)         */
    case 0xC0:            return 0xBA;  /* {    [   (Table 16)         */
    case 0x5F:            return 0x1E;  /* not  IS2 (Table 16)         */
    case 0x6F: case 0x7B: case 0xF7:
                          return 0x07;  /* ? # 7 DEL (Table 16)        */
    }
    return -1;
}

static int isintr(unsigned char c)
{
    int k = letter(c);

    return k == 2 || k == 21;           /* c, v */
}

int osc_conv(const OSC_SCR *s, const unsigned char *in, unsigned n, int control,
             unsigned char *out, unsigned *outn, unsigned *flags)
{
    unsigned i, o = 0, len = n;
    int v;

    *outn = 0;
    *flags = 0;
    if (n > OSC_INPUT_MAX)
        return OSC_CV_LONG;
    if (control) {
        /* CONTROL key (§5): every byte is an escaped character; no newline */
        *flags = OSC_FL_NONL;
        if (len == 1 && isintr(in[0]))
            return OSC_CV_INTR;
        if (len > 0 && (in[len - 1] == E_LC_D || in[len - 1] == E_UC_D)) {
            len--;
            *flags |= OSC_FL_CTRLD;
        }
        for (i = 0; i < len; i++) {
            v = escconv(in[i]);
            out[o++] = (unsigned char)(v >= 0 ? v : in[i]);
        }
        *outn = o;
        return OSC_CV_LINE;
    }
    /* OSE-208 D1, unchanged: (1) a final escape means no newline; (2) a
    ** remaining final escape + d/D means Ctrl-D; (3) the newline is the
    ** channel's (OTTY_NONL clear) */
    if (len > 0 && isesc(s, in[len - 1])) {
        len--;
        *flags |= OSC_FL_NONL;
    }
    if (len == 2 && isesc(s, in[0]) && isintr(in[1]))
        return OSC_CV_INTR;             /* F1: ¢c or ¢v alone */
    if (len >= 2 && isesc(s, in[len - 2]) && (in[len - 1] == E_LC_D || in[len - 1] == E_UC_D)) {
        len -= 2;
        *flags |= OSC_FL_CTRLD;
    }
    for (i = 0; i < len; i++) {
        if (isesc(s, in[i]) && i + 1 < len) {
            if (isesc(s, in[i + 1])) {
                out[o++] = in[i + 1];   /* two escapes: one literal */
                i++;
                continue;
            }
            v = escconv(in[i + 1]);
            if (v >= 0) {
                out[o++] = (unsigned char)v;
                i++;
                continue;
            }
        }
        out[o++] = in[i];               /* not in the table: unchanged */
    }
    *outn = o;
    return OSC_CV_LINE;
}

/* ---- outbound data stream */
unsigned long osc_bufsize(const OSC_SCR *s)
{
    return (unsigned long)s->rows * s->cols * 2;
}

typedef struct { unsigned char *b; unsigned long n, max; int over; } OUT;

static void ob(OUT *o, unsigned char c)
{
    if (o->n < o->max)
        o->b[o->n++] = c;
    else
        o->over = 1;
}

static void osba(OUT *o, unsigned pos)
{
    unsigned char a[2];

    osc_addr(pos, a);
    ob(o, O_SBA);
    ob(o, a[0]);
    ob(o, a[1]);
}

static void osf(OUT *o, unsigned pos, unsigned attr)
{
    osba(o, pos);
    ob(o, O_SF);
    ob(o, x3270[attr & 0x3F]);
}

/* the shell's own text: compiled literals, never substituted */
static void otext(OUT *o, const char *t, unsigned max)
{
    while (*t && max--)
        ob(o, (unsigned char)*t++);
}

static void pfline(const OSC_SCR *s, OUT *o, unsigned row, int k0, int esc)
{
    static const char *num[12] = {"1=", "2=", "3=", "4=", "5=", "6=",
                                  "7=", "8=", "9=", "10=", "11=", "12="};
    unsigned char line[OSC_COLS_MAX];
    unsigned n = 0, max = s->cols - 1, l, i;   /* the last column: an attribute */
    int k;

    if (esc) {
        memcpy(line, "ESC=", 4);
        n = 4;
        for (i = 0; i < s->nesc; i++)
            line[n++] = s->esc[i];      /* terminal bytes, as typed */
    }
    for (k = k0; k < k0 + 6; k++) {
        const char *lab = fnames[s->pf[k]].label;

        l = (unsigned)(strlen(num[k]) + strlen(lab));
        if (!*lab || n + (n ? 1 : 0) + l > max)
            continue;
        if (n)
            line[n++] = ' ';
        memcpy(line + n, num[k], strlen(num[k]));
        n += (unsigned)strlen(num[k]);
        memcpy(line + n, lab, strlen(lab));
        n += (unsigned)strlen(lab);
    }
    osba(o, row * s->cols);
    for (i = 0; i < n; i++)
        ob(o, line[i]);
}

/* OSE-210 R210-9: the recovery write. A Write (not Erase/Write) with no MDT
** reset and no cursor order, rewriting each output row in full and the
** status field from the model; the "===>" row, the input field, its
** attribute and the PF lines are not addressed, so text the user is typing
** and the cursor are kept. */
unsigned osc_settle(OSC_SCR *s, unsigned char *buf, unsigned long max)
{
    OUT o;
    unsigned r, i, n, ir = inrow(s), first = 0, len;
    unsigned char row[OSC_COLS_MAX];
    const char *st;

    o.b = buf;
    o.n = 0;
    o.max = max;
    o.over = 0;
    ob(&o, O_W);
    ob(&o, WCC_KEEP);
    if (s->msg[0]) {
        osba(&o, 0);
        for (i = 0; s->msg[i] && i < s->cols; i++)
            ob(&o, (unsigned char)s->msg[i]);
        for (; i < s->cols; i++)
            ob(&o, 0x40);
        for (i = 0; i < s->cols; i++)
            ob(&o, '-');
        first = 2;
    }
    for (r = 0; r + first < ir; r++) {
        n = osc_vrow(s, r, row);
        osba(&o, (r + first) * s->cols);
        for (i = 0; i < n; i++)
            ob(&o, (unsigned char)(row[i] < 0x40 || row[i] == 0xFF ? s->sub : row[i]));
        for (; i < s->cols; i++)
            ob(&o, 0x40);
    }
    st = osc_status(s);
    len = (unsigned)strlen(st);
    if (len > OSC_STAT_W)
        len = OSC_STAT_W;
    osba(&o, statattr(s) + 1);
    for (i = len; i < OSC_STAT_W; i++)
        ob(&o, 0x40);
    otext(&o, st, len);
    if (o.over)
        return 0;
    return (unsigned)o.n;
}

unsigned osc_build(OSC_SCR *s, unsigned char *buf, unsigned long max)
{
    OUT o;
    unsigned r, i, n, ir = inrow(s), first = 0, len;
    unsigned char row[OSC_COLS_MAX];
    const char *st;

    o.b = buf;
    o.n = 0;
    o.max = max;
    o.over = 0;
    ob(&o, O_EWA);
    ob(&o, (unsigned char)(WCC_BASE | (s->bell && s->alarm ? WCC_ALARM : 0)));
    /* output area: one protected field from position 0 (its attribute is
    ** the last buffer position, so every row has all its columns) */
    osf(&o, s->rows * s->cols - 1, A_PROT);
    if (s->msg[0]) {
        osba(&o, 0);
        otext(&o, s->msg, s->cols);
        osba(&o, s->cols);
        for (i = 0; i < s->cols; i++)
            ob(&o, '-');
        first = 2;
    }
    for (r = 0; r + first < ir; r++) {
        n = osc_vrow(s, r, row);
        if (n == 0)
            continue;
        osba(&o, (r + first) * s->cols);
        for (i = 0; i < n; i++)         /* §11: no 3270 orders on the screen */
            ob(&o, (unsigned char)(row[i] < 0x40 || row[i] == 0xFF ? s->sub : row[i]));
    }
    /* "===>" and the input field */
    osba(&o, ir * s->cols);
    otext(&o, "===>", 4);
    osf(&o, ir * s->cols + 4, (s->hidden ? A_NON : 0) | (s->inlen ? A_MDT : 0));
    for (i = 0; i < s->inlen; i++)
        ob(&o, s->in[i]);
    /* status: protected, high intensity, right-aligned before the last column */
    osf(&o, statattr(s), A_PROT | A_HI);
    st = osc_status(s);
    len = (unsigned)strlen(st);
    osba(&o, (ir + 1) * s->cols + s->cols - 1 - len);
    otext(&o, st, OSC_STAT_W);
    if (s->pfshow) {
        pfline(s, &o, ir + 2, 0, 1);
        pfline(s, &o, ir + 3, 6, 0);
    }
    /* cursor after the input text */
    n = s->inlen < osc_inmax(s) ? s->inlen : osc_inmax(s) - 1;
    osba(&o, osc_inpos(s) + n);
    ob(&o, O_IC);
    if (o.over)
        return 0;
    s->bell = 0;
    return (unsigned)o.n;
}
