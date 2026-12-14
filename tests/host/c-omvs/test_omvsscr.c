/* OSE-210 host test: the screen model (src/omvs/omvsscr.c). Design note
** docs/research/2026-12-12-omvs-full-screen-design.md §2-§5, §8, §10,
** §11; H-S8 (escape conversion and D1, host part). The appendix D rows
** below are typed from z/OS 3.1 UNIX System Services User's Guide
** (SA23-2279) appendix D, Tables 13 and 14 (printed pp.303-304), with the
** EBCDIC control characters of IBM-037/IBM-1047. Built by
** tests/host/test_omvscmd.py. A small 3270 model (render) turns the
** outbound data stream back into a screen so the layout is checked by
** cell. Terminal and program bytes are EBCDIC (E() converts the test's
** ASCII text); the shell's own text is host literals. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "omvsscr.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ASCII -> EBCDIC (IBM-037 = IBM-1047 for these) */
static unsigned char e1(char c)
{
    static const char a[] = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .-_@$=>/";
    static const unsigned char e[] = {
        0x81, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x91, 0x92, 0x93, 0x94,
        0x95, 0x96, 0x97, 0x98, 0x99, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0xA8, 0xA9,
        0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xD1, 0xD2, 0xD3, 0xD4,
        0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9,
        0xF0, 0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8, 0xF9,
        0x40, 0x4B, 0x60, 0x6D, 0x7C, 0x5B, 0x7E, 0x6E, 0x61};
    const char *p = strchr(a, c);

    if (c == '~')
        return 0x4A;                    /* the test's spelling of ¢ */
    if (c == '`')
        return 0x79;
    if (!p) {
        printf("e1: no EBCDIC for %c\n", c);
        exit(2);
    }
    return e[p - a];
}

static unsigned E(const char *s, unsigned char *b)
{
    unsigned n = 0;

    while (*s)
        b[n++] = e1(*s++);
    return n;
}

static void put(OSC_SCR *s, const char *t)
{
    unsigned char b[600];
    unsigned n = 0;

    for (; *t; t++)
        b[n++] = *t == '\n' ? OSC_E_NL : *t == '\t' ? OSC_E_HT : e1(*t);
    osc_put(s, b, n);
}

static void rows(OSC_SCR *s, int k, char c)       /* k rows "cN" */
{
    char t[20];
    int i;

    for (i = 0; i < k; i++) {
        sprintf(t, "%c%d\n", c, i);
        put(s, t);
    }
}

static unsigned char g_mem[3000 * 161];
static OSC_SCR S;

static OSC_SCR *fresh(unsigned r, unsigned c, unsigned lines)
{
    static const unsigned char cent = OSC_E_CENT;
    int rc = osc_init(&S, r, c, lines, g_mem);

    CHECK(rc == 0, "init %u x %u lines %u", r, c, lines);
    osc_setesc(&S, &cent, 1);
    return &S;
}

/* ---- a 3270 model of the outbound stream */
static unsigned char G[62 * 160];               /* cells          */
static int GA[62 * 160];                        /* attribute or -1 */
static unsigned GCUR, GW, GR, GC;

static int unx(unsigned char b)                 /* attribute byte -> 6 bits */
{
    static const unsigned char x[64] = {
        0x40, 0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0x4A, 0x4B, 0x4C, 0x4D, 0x4E, 0x4F,
        0x50, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F,
        0x60, 0x61, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0x6A, 0x6B, 0x6C, 0x6D, 0x6E, 0x6F,
        0xF0, 0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8, 0xF9, 0x7A, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F};
    int i;

    for (i = 0; i < 64; i++)
        if (x[i] == b)
            return i;
    return -1;
}

static int render(const unsigned char *b, unsigned n, unsigned r, unsigned c)
{
    unsigned i = 2, pos = 0, cells = r * c;

    GR = r;
    GC = c;
    memset(G, 0, sizeof G);
    for (i = 0; i < cells; i++)
        GA[i] = -1;
    GCUR = 99999;
    GW = b[1];
    if (n < 2 || b[0] != 0x7E)
        return -1;
    for (i = 2; i < n;) {
        if (b[i] == 0x11) {
            if (i + 2 >= n)
                return -1;
            pos = osc_daddr(b + i + 1);
            if (pos >= cells)
                return -1;
            i += 3;
        } else if (b[i] == 0x1D) {
            if (i + 1 >= n || unx(b[i + 1]) < 0)
                return -1;
            GA[pos] = unx(b[i + 1]);
            G[pos] = 0;
            pos = (pos + 1) % cells;
            i += 2;
        } else if (b[i] == 0x13) {
            GCUR = pos;
            i++;
        } else if (b[i] == 0x05 || b[i] == 0x08 || b[i] == 0x12 || b[i] == 0x28
                   || b[i] == 0x29 || b[i] == 0x2C || b[i] == 0x3C) {
            return -1;                  /* PT GE RA SA SFE MF: not sent */
        } else {                        /* data (host chrome is ASCII) */
            if (GA[pos] >= 0)
                return -1;              /* data over an attribute */
            G[pos] = b[i];
            pos = (pos + 1) % cells;
            i++;
        }
    }
    return 0;
}

/* the text of screen row r, columns c0.., nulls as blanks, host bytes */
static const char *grow(unsigned r, unsigned c0, unsigned n)
{
    static char t[200];
    unsigned i;

    for (i = 0; i < n; i++) {
        unsigned char v = G[r * GC + c0 + i];

        t[i] = v == 0 ? ' ' : (char)v;
    }
    t[n] = 0;
    while (n > 0 && t[n - 1] == ' ')
        t[--n] = 0;
    return t;
}

/* the field attribute in effect at a position */
static int fattr(unsigned pos)
{
    unsigned k, cells = GR * GC;

    for (k = 0; k < cells; k++) {
        unsigned p = (pos + cells - k) % cells;

        if (GA[p] >= 0)
            return GA[p];
    }
    return -1;
}

static unsigned char OB[62 * 160 * 2];

static unsigned build(OSC_SCR *s)
{
    unsigned n = osc_build(s, OB, osc_bufsize(s));

    CHECK(n > 0, "build");
    CHECK(render(OB, n, s->rows, s->cols) == 0, "render the built stream");
    return n;
}

/* ---- tests */
static void test_addr(void)
{
    unsigned char a[2];
    unsigned p, bad = 0;

    osc_addr(0, a);
    CHECK(a[0] == 0x40 && a[1] == 0x40, "addr 0 = 40 40");
    osc_addr(80, a);
    CHECK(a[0] == 0xC1 && a[1] == 0x50, "addr 80 = C1 50 (%02X %02X)", a[0], a[1]);
    osc_addr(1919, a);
    CHECK(a[0] == 0x5D && a[1] == 0x7F, "addr 1919 = 5D 7F (%02X %02X)", a[0], a[1]);
    osc_addr(4095, a);
    CHECK(a[0] == 0x7F && a[1] == 0x7F, "addr 4095 = 7F 7F");
    osc_addr(4096, a);
    CHECK(a[0] == 0x10 && a[1] == 0x00, "addr 4096 = 14-bit 10 00");
    for (p = 0; p < 62 * 160; p++) {
        osc_addr(p, a);
        if (osc_daddr(a) != p)
            bad++;
        if (p <= 4095 && !(a[0] & 0xC0))
            bad++;
    }
    CHECK(bad == 0, "addr round trip 0..9919 (%u bad)", bad);
}

static void test_init(void)
{
    OSC_SCR t;

    CHECK(osc_init(&t, 23, 80, 80, g_mem) == -1, "23 rows refused");
    CHECK(osc_init(&t, 24, 79, 80, g_mem) == -1, "79 columns refused");
    CHECK(osc_init(&t, 63, 80, 80, g_mem) == -1, "63 rows refused");
    CHECK(osc_init(&t, 24, 161, 80, g_mem) == -1, "161 columns refused");
    CHECK(osc_init(&t, 24, 80, 24, g_mem) == -1, "LINES(24) refused");
    CHECK(osc_init(&t, 24, 80, 3001, g_mem) == -1, "LINES(3001) refused");
    CHECK(osc_init(&t, 24, 80, 25, 0) == -1, "no memory refused");
    CHECK(osc_init(&t, 24, 80, 25, g_mem) == 0, "LINES(25)");
    CHECK(osc_init(&t, 24, 80, 3000, g_mem) == 0, "LINES(3000)");
    CHECK(osc_deflines(24, 80) == 80, "default LINES 24 x 80 = 80 (§8)");
    CHECK(osc_deflines(43, 80) == 156, "default LINES 43 x 80 = 156");
    CHECK(osc_sbsize(80, 80) == 80 * 81, "scrollback 80 x 80 = 6480");
    CHECK(osc_sbsize(3000, 80) == 3000UL * 81, "scrollback LINES(3000)");
    CHECK(t.pfshow && t.autoscroll && t.alarm && !t.hidden, "defaults PFSHOW AUTOSCROLL ALARM NOHIDE");
    CHECK(t.nesc == 0, "no escape character until the caller sets one (F2)");
    CHECK(osc_setesc(&t, (const unsigned char *)"12345678", 8) == 0, "8 escape characters");
    CHECK(osc_setesc(&t, (const unsigned char *)"123456789", 9) == -1, "9 refused");
    CHECK(osc_setesc(&t, (const unsigned char *)"", 0) == -1, "0 refused");
}

static void test_layout(void)
{
    OSC_SCR *s = fresh(24, 80, 80);

    CHECK(osc_outrows(s) == 20, "24 x 80: 20 output rows");
    CHECK(osc_inpos(s) == 20 * 80 + 5, "input after ===> at row 21");
    CHECK(osc_inmax(s) == 133, "input field 133 bytes (%u)", osc_inmax(s));
    s->pfshow = 0;
    CHECK(osc_outrows(s) == 22, "NOPFSHOW: 22 output rows");
    CHECK(osc_inpos(s) == 22 * 80 + 5, "NOPFSHOW input row 23");
    s = fresh(43, 80, 80);
    CHECK(osc_outrows(s) == 39, "43 x 80: 39 output rows");
    s = fresh(27, 132, 80);
    CHECK(osc_inmax(s) == 237, "27 x 132 input field 237 (%u)", osc_inmax(s));
    s = fresh(62, 160, 80);
    CHECK(osc_inmax(s) == OSC_INPUT_MAX, "160 columns: input capped at 255");
}

static void test_scrollback(void)
{
    OSC_SCR *s = fresh(24, 80, 25);
    unsigned char r[200], x[200];
    unsigned n, i;
    char t[100];

    put(s, "abc\n");
    CHECK(s->sb.total == 1 && !s->sb.open, "one line");
    n = osc_vrow(s, 0, r);
    CHECK(n == 3 && memcmp(r, x, E("abc", x)) == 0, "row 0 = abc");
    put(s, "\n\n");
    CHECK(s->sb.total == 3, "two empty lines (%lu)", s->sb.total);
    CHECK(osc_vrow(s, 1, r) == 0 && osc_vrow(s, 2, r) == 0, "empty rows");
    s = fresh(24, 80, 25);
    for (i = 0; i < 85; i++)
        t[i] = 'x';
    t[85] = 0;
    put(s, t);
    CHECK(s->sb.total == 2 && s->sb.open, "85 bytes wrap at 80 into 2 rows");
    CHECK(osc_vrow(s, 0, r) == 80 && osc_vrow(s, 1, r) == 5, "80 + 5");
    put(s, "\n");
    CHECK(s->sb.total == 2 && !s->sb.open, "newline ends the wrapped row");
    t[80] = '\n';
    t[81] = 0;
    put(s, t);
    CHECK(s->sb.total == 3 && !s->sb.open, "exactly 80 + newline: one row, no blank row");
    s = fresh(24, 80, 25);
    put(s, "a\tb\n");
    n = osc_vrow(s, 0, r);
    CHECK(n == 9 && r[0] == 0x81 && r[8] == 0x82, "tab to column 8 (%u)", n);
    for (i = 1; i < 8; i++)
        CHECK(r[i] == 0x40, "tab blank %u", i);
    put(s, "12345678\tz\n");
    n = osc_vrow(s, 1, r);
    CHECK(n == 17 && r[16] == 0xA9, "tab at column 8 goes to 16 (%u)", n);
    put(s, "\tq\n");
    CHECK(osc_vrow(s, 2, r) == 9, "tab at column 0 gives 8 blanks");
    /* a tab when the row is full starts the next row */
    for (i = 0; i < 80; i++)
        t[i] = 'y';
    t[80] = 0;
    put(s, t);
    put(s, "\tw\n");
    n = osc_vrow(s, 4, r);
    CHECK(n == 9 && r[8] == 0xA6, "tab after a full row: next row (%u)", n);
    /* BEL */
    {
        unsigned char b[3] = {0xC1, OSC_E_BEL, OSC_E_NL};

        s = fresh(24, 80, 25);
        osc_put(s, b, 3);
        CHECK(s->bell == 1 && osc_vrow(s, 0, r) == 1, "BEL rings and is not stored");
        s = fresh(24, 80, 25);
        osc_key(s, OSC_F_NOALARM);
        osc_put(s, b, 3);
        CHECK(s->bell == 0, "NOALARM: no bell");
    }
    /* other bytes are stored exactly (§11) */
    {
        unsigned char b[5] = {0x11, 0x1D, 0x13, 0xFF, OSC_E_NL};

        s = fresh(24, 80, 25);
        osc_put(s, b, 5);
        n = osc_vrow(s, 0, r);
        CHECK(n == 4 && memcmp(r, b, 4) == 0, "orders kept in the scrollback");
    }
    /* overflow of LINES */
    s = fresh(24, 80, 25);
    rows(s, 30, 'r');
    CHECK(s->sb.total == 30, "30 rows begun");
    osc_key(s, OSC_F_TOP);
    CHECK(s->top == 5, "TOP is the oldest kept row (%lu)", s->top);
    n = osc_vrow(s, 0, r);
    CHECK(n == 2 && r[0] == 0x99 && r[1] == 0xF5, "oldest kept is r5");
}

static void test_view(void)
{
    OSC_SCR *s = fresh(24, 80, 200);
    unsigned char r[100];

    rows(s, 50, 'a');
    CHECK(s->top == 0 && osc_more(s), "50 rows: stop at the first screen, MORE");
    CHECK(strcmp(osc_status(s), "MORE...") == 0, "status MORE...");
    CHECK(osc_key(s, OSC_F_SCROLL) == OSC_K_DONE && s->top == 20, "Scroll: 20 (%lu)", s->top);
    CHECK(s->mark == 40, "mark 40");
    osc_key(s, OSC_F_SCROLL);
    CHECK(s->top == 30 && !osc_more(s), "Scroll: bottom 30 (%lu)", s->top);
    rows(s, 5, 'b');
    CHECK(s->top == 35, "at the bottom, new output follows (%lu)", s->top);
    rows(s, 30, 'c');
    CHECK(s->top == 50 && osc_more(s), "one area of new output, then MORE (%lu)", s->top);
    osc_key(s, OSC_F_BOTTOM);
    CHECK(s->top == 65 && !osc_more(s), "Bottom (%lu)", s->top);
    osc_key(s, OSC_F_BACKSCR);
    CHECK(s->top == 45, "BackScr (%lu)", s->top);
    osc_key(s, OSC_F_HALFSCR);
    CHECK(s->top == 55, "HalfScr (%lu)", s->top);
    osc_key(s, OSC_F_TOP);
    CHECK(s->top == 0, "Top");
    osc_key(s, OSC_F_BACKSCR);
    CHECK(s->top == 0, "BackScr at the top stays");
    osc_key(s, OSC_F_BOTTOM);
    osc_key(s, OSC_F_SCROLL);
    CHECK(s->top == 65, "Scroll at the bottom stays");

    /* a command's output after Enter: nothing unseen is skipped */
    s = fresh(24, 80, 200);
    rows(s, 5, 'p');
    s->inlen = E("ls", s->in);
    CHECK(osc_key(s, OSC_F_ENTER) == OSC_K_LINE, "Enter with input: a line");
    osc_accept(s);
    rows(s, 30, 'q');
    CHECK(s->top == 5, "first unseen row at the top (%lu)", s->top);
    osc_vrow(s, 0, r);
    CHECK(r[0] == 0x98 && r[1] == 0xF0, "row 0 is q0");
    CHECK(osc_key(s, OSC_F_ENTER) == OSC_K_DONE && s->top == 15, "empty Enter during MORE scrolls (%lu)",
          s->top);
    CHECK(!osc_more(s), "now at the bottom");
    rows(s, 3, 'z');
    CHECK(osc_key(s, OSC_F_CLEAR) == OSC_K_DONE, "Clear");
    CHECK(s->top == 18, "at the bottom after more output (%lu)", s->top);

    /* an unterminated row (a prompt) is continued: it stays in view */
    s = fresh(24, 80, 200);
    rows(s, 19, 'h');
    put(s, "$ ");
    osc_key(s, OSC_F_REFRESH);
    CHECK(s->mark == 19, "mark at the open row (%lu)", s->mark);
    put(s, "ls\n");
    rows(s, 40, 'o');
    CHECK(s->top == 19, "the continued prompt row is at the top (%lu)", s->top);

    /* NOAUTOSCROLL */
    s = fresh(24, 80, 200);
    osc_key(s, OSC_F_NOAUTOSCROLL);
    rows(s, 10, 'n');
    rows(s, 30, 'm');
    CHECK(s->top == 0 && osc_more(s), "NOAUTOSCROLL: the view does not move");
    osc_key(s, OSC_F_AUTOSCROLL);
    CHECK(s->autoscroll == 1, "AUTOSCROLL again");

    /* the view never shows rows older than LINES */
    s = fresh(24, 80, 25);
    rows(s, 20, 'k');
    osc_key(s, OSC_F_TOP);
    rows(s, 40, 'j');
    CHECK(s->top == 35, "top moved past the discarded rows (%lu)", s->top);

    /* a message takes two rows of the output area */
    s = fresh(24, 80, 200);
    rows(s, 20, 'g');
    CHECK(!osc_more(s), "20 rows fit");
    osc_key(s, OSC_F_TSO);
    CHECK(s->msg[0] != 0 && s->top == 2, "message: view of 18 rows at the bottom (%lu)", s->top);
    osc_key(s, OSC_F_BOTTOM);
    CHECK(s->msg[0] == 0, "the next key clears the message");
}

static void test_keys(void)
{
    OSC_SCR *s = fresh(24, 80, 80);
    static const unsigned char aids[24] = {
        0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8, 0xF9, 0x7A, 0x7B, 0x7C,
        0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0x4A, 0x4B, 0x4C};
    static const int want[12] = {
        OSC_F_HELP, OSC_F_SUBCMD, OSC_F_RETURN, OSC_F_TOP, OSC_F_BOTTOM, OSC_F_TSO,
        OSC_F_BACKSCR, OSC_F_SCROLL, OSC_F_NEXTSESS, OSC_F_REFRESH, OSC_F_FWDRETR, OSC_F_RETRIEVE};
    int i;

    for (i = 0; i < 24; i++)
        CHECK(osc_aidfn(s, aids[i]) == want[i % 12], "PF%d default", i + 1);
    CHECK(osc_aidfn(s, 0x7D) == OSC_F_ENTER, "Enter AID");
    CHECK(osc_aidfn(s, 0x6D) == OSC_F_CLEAR, "Clear AID");
    CHECK(osc_aidfn(s, 0x6E) == OSC_F_RESHOW, "PA2 reshow AID");
    CHECK(osc_aidfn(s, 0x6B) == OSC_F_PA3, "PA3 AID");
    CHECK(osc_aidfn(s, 0x6C) == OSC_F_NONE, "PA1 AID is no key (attention)");
    CHECK(osc_setpf(s, 13, "retrieve") == 0 && osc_aidfn(s, 0xC1) == OSC_F_RETRIEVE, "PF13(retrieve)");
    CHECK(osc_aidfn(s, 0xF1) == OSC_F_HELP, "PF1 unchanged");
    CHECK(osc_setpf(s, 24, "HalfScr") == 0 && osc_aidfn(s, 0x4C) == OSC_F_HALFSCR, "PF24(HalfScr)");
    CHECK(osc_setpf(s, 0, "TOP") == -1 && osc_setpf(s, 25, "TOP") == -1, "PF0, PF25 refused");
    CHECK(osc_setpf(s, 1, "NOSUCH") == -1, "unknown function refused");
    CHECK(osc_setpf(s, 1, "") == -1, "empty function refused");
    CHECK(osc_fname("subcmd") == OSC_F_SUBCMD && osc_fname("SubCommand") == OSC_F_SUBCMD, "SUBCMD names");
    CHECK(osc_fname("pf") == OSC_F_PFSHOW && osc_fname("NOPF") == OSC_F_NOPFSHOW, "PF, NOPF");
    CHECK(osc_fname("hlpretrn") == OSC_F_RETURN, "HLPRETRN");
    CHECK(osc_fname("noautoscroll") == OSC_F_NOAUTOSCROLL, "NOAUTOSCROLL");
    CHECK(osc_fname("QUITALL") == OSC_F_QUITALL && osc_fname("quit") == OSC_F_QUIT, "QUIT names");
    CHECK(osc_fname("TOPX") == OSC_F_NONE && osc_fname("TO") == OSC_F_NONE, "no prefixes");
    CHECK(osc_fname(0) == OSC_F_NONE, "NULL name");

    s = fresh(24, 80, 80);
    CHECK(osc_key(s, OSC_F_SUBCMD) == OSC_K_DONE && s->state == OSC_S_SUBCMD, "empty SubCmd: mode");
    CHECK(strcmp(osc_status(s), "SUBCOMMAND") == 0, "status SUBCOMMAND");
    s->inlen = E("pf", s->in);
    CHECK(osc_key(s, OSC_F_ENTER) == OSC_K_SUBCMD, "Enter in subcommand mode");
    CHECK(osc_key(s, OSC_F_SUBCMD) == OSC_K_SUBCMD, "SubCmd with text");
    CHECK(osc_key(s, OSC_F_RETURN) == OSC_K_RETURN, "Return");
    CHECK(osc_key(s, OSC_F_HELP) == OSC_K_HELP, "Help (F5)");
    CHECK(osc_key(s, OSC_F_QUIT) == OSC_K_QUIT && osc_key(s, OSC_F_QUITALL) == OSC_K_QUIT
          && osc_key(s, OSC_F_CLOSE) == OSC_K_QUIT, "Quit, QuitAll, Close");
    CHECK(osc_key(s, OSC_F_REFRESH) == OSC_K_REFRESH && osc_key(s, OSC_F_RESHOW) == OSC_K_REFRESH
          && osc_key(s, OSC_F_PA3) == OSC_K_REFRESH, "Refresh, PA2, PA3");
    CHECK(osc_key(s, OSC_F_CONTROL) == OSC_K_CONTROL, "Control");
    CHECK(osc_key(s, OSC_F_TSO) == OSC_K_NOTPROV && strstr(s->msg, "TSO: not provided"), "TSO not provided");
    CHECK(osc_key(s, OSC_F_NEXTSESS) == OSC_K_NOTPROV && strstr(s->msg, "one session"), "NextSess");
    CHECK(osc_key(s, OSC_F_PREVSESS) == OSC_K_NOTPROV && osc_key(s, OSC_F_OPEN) == OSC_K_NOTPROV, "PrevSess, Open");
    CHECK(osc_key(s, OSC_F_ECHO) == OSC_K_NOTPROV && osc_key(s, OSC_F_NOECHO) == OSC_K_NOTPROV, "Echo");
    CHECK(osc_key(s, OSC_F_NONE) == OSC_K_NOTPROV && strstr(s->msg, "No function"), "unassigned key");
    osc_key(s, OSC_F_NOPFSHOW);
    CHECK(s->pfshow == 0, "NoPFShow");
    osc_key(s, OSC_F_PFSHOW);
    CHECK(s->pfshow == 1, "PFShow");
    osc_key(s, OSC_F_HIDE);
    CHECK(s->hidden == 1, "Hide");
    osc_key(s, OSC_F_NOHIDE);
    CHECK(s->hidden == 0, "NoHide");
    osc_key(s, OSC_F_ALARM);
    CHECK(s->alarm == 1, "Alarm");
}

static int in_is(OSC_SCR *s, const char *t)
{
    unsigned char x[300];
    unsigned n = E(t, x);

    return s->inlen == n && memcmp(s->in, x, n) == 0;
}

static void accept(OSC_SCR *s, const char *t)
{
    s->inlen = E(t, s->in);
    osc_accept(s);
}

static void test_retrieve(void)
{
    OSC_SCR *s = fresh(24, 80, 80);
    int i;
    char t[20];

    osc_key(s, OSC_F_RETRIEVE);
    CHECK(s->inlen == 0, "empty stack: nothing");
    accept(s, "one");
    accept(s, "two");
    accept(s, "");
    accept(s, "three");
    CHECK(s->nretr == 3, "empty lines not kept (%u)", s->nretr);
    osc_key(s, OSC_F_RETRIEVE);
    CHECK(in_is(s, "three"), "Retrieve: newest");
    osc_key(s, OSC_F_RETRIEVE);
    CHECK(in_is(s, "two"), "Retrieve: two");
    osc_key(s, OSC_F_RETRIEVE);
    CHECK(in_is(s, "one"), "Retrieve: one");
    osc_key(s, OSC_F_RETRIEVE);
    CHECK(in_is(s, "three"), "Retrieve wraps");
    osc_key(s, OSC_F_FWDRETR);
    CHECK(in_is(s, "one"), "FwdRetr from the newest wraps to the oldest");
    osc_accept(s);
    CHECK(s->nretr == 4, "the recalled line is pushed again");
    osc_key(s, OSC_F_FWDRETR);
    CHECK(in_is(s, "one"), "FwdRetr after a push: oldest");
    osc_key(s, OSC_F_FWDRETR);
    CHECK(in_is(s, "two"), "FwdRetr: next");
    for (i = 0; i < 25; i++) {
        sprintf(t, "c%d", i);
        accept(s, t);
    }
    CHECK(s->nretr == OSC_RETR_N, "20 kept");
    osc_key(s, OSC_F_RETRIEVE);
    CHECK(in_is(s, "c24"), "newest c24");
    osc_key(s, OSC_F_FWDRETR);
    CHECK(in_is(s, "c5"), "FwdRetr from the newest: oldest kept c5");
    osc_key(s, OSC_F_FWDRETR);
    CHECK(in_is(s, "c6"), "then c6");
    s->notacc = 1;
    s->hidden = 1;
    osc_accept(s);
    CHECK(s->inlen == 0 && !s->notacc && !s->hidden, "accept clears input, NOT ACCEPTED, HIDE");
}

static void test_status(void)
{
    OSC_SCR *s = fresh(24, 80, 200);

    CHECK(strcmp(osc_status(s), "RUNNING") == 0, "RUNNING");
    s->state = OSC_S_INPUT;
    CHECK(strcmp(osc_status(s), "INPUT") == 0, "INPUT");
    s->notacc = 1;
    CHECK(strcmp(osc_status(s), "NOT ACCEPTED") == 0, "NOT ACCEPTED");
    s->hidden = 1;
    CHECK(strcmp(osc_status(s), "HIDDEN/NOTACC/INPUT") == 0, "HIDDEN/NOTACC/INPUT");
    s->state = OSC_S_RUNNING;
    CHECK(strcmp(osc_status(s), "HIDDEN/NOT ACCEPTED") == 0, "HIDDEN/NOT ACCEPTED");
    s->notacc = 0;
    CHECK(strcmp(osc_status(s), "INPUT HIDDEN") == 0, "INPUT HIDDEN");
    s->state = OSC_S_INPUT;
    CHECK(strcmp(osc_status(s), "HIDDEN/INPUT") == 0, "HIDDEN/INPUT");
    rows(s, 30, 'x');
    CHECK(strcmp(osc_status(s), "HIDDEN/MORE") == 0, "HIDDEN/MORE");
    s->notacc = 1;
    CHECK(strcmp(osc_status(s), "HIDDEN/NOTACC/MORE") == 0, "HIDDEN/NOTACC/MORE");
    s->hidden = 0;
    CHECK(strcmp(osc_status(s), "NOT ACCEPTED/MORE...") == 0, "NOT ACCEPTED/MORE...");
    CHECK(strlen("NOT ACCEPTED/MORE...") == OSC_STAT_W, "the widest status fits");
    /* F1 (design §6): INTERRUPT SENT until the next key */
    s->intr = 1;
    CHECK(strcmp(osc_status(s), "INTERRUPT SENT") == 0, "INTERRUPT SENT");
    s->state = OSC_S_SUBCMD;
    CHECK(strcmp(osc_status(s), "SUBCOMMAND") == 0, "SUBCOMMAND before INTERRUPT SENT");
    s->state = OSC_S_INPUT;
    osc_key(s, OSC_F_BOTTOM);
    CHECK(!s->intr && strcmp(osc_status(s), "INTERRUPT SENT") != 0, "a key clears INTERRUPT SENT");
    CHECK(OSC_AID_PA1 == 0x6C, "PA1 AID X'6C' (H-S12)");
}

/* ---- escape conversion: appendix D */
static int conv(OSC_SCR *s, const char *t, int control, unsigned char *out, unsigned *n, unsigned *fl)
{
    unsigned char x[300];

    return osc_conv(s, x, E(t, x), control, out, n, fl);
}

static void conv_is(OSC_SCR *s, const char *t, const char *want, unsigned wfl)
{
    unsigned char o[300], w[300];
    unsigned n, fl, wn = E(want, w);
    int rc = conv(s, t, 0, o, &n, &fl);

    CHECK(rc == OSC_CV_LINE && n == wn && memcmp(o, w, n) == 0 && fl == wfl,
          "conv [%s]: rc %d, %u bytes, flags %u", t, rc, n, fl);
}

static void conv_byte(OSC_SCR *s, const char *t, unsigned char want, const char *name)
{
    unsigned char o[300];
    unsigned n, fl;
    int rc = conv(s, t, 0, o, &n, &fl);

    CHECK(rc == OSC_CV_LINE && n == 1 && o[0] == want && fl == 0,
          "appendix D [%s] -> %s X'%02X' (rc %d n %u got %02X)", t, name, want, rc, n, n ? o[0] : 0);
}

static void test_escape(void)
{
    OSC_SCR *s = fresh(24, 80, 80);
    /* Table 14 and the alphabetic rows of Table 13: <EscChar> letter ->
    ** Ctrl-letter, in either case */
    static const struct { char k; unsigned char v; const char *name; } az[26] = {
        {'a', 0x01, "SOH"}, {'b', 0x02, "STX"}, {'c', 0x03, "ETX"}, {'d', 0x37, "EOT"},
        {'e', 0x2D, "ENQ"}, {'f', 0x2E, "ACK"}, {'g', 0x2F, "BEL"}, {'h', 0x16, "BS"},
        {'i', 0x05, "HT"},  {'j', 0x15, "NL"},  {'k', 0x0B, "VT"},  {'l', 0x0C, "FF"},
        {'m', 0x0D, "CR"},  {'n', 0x0E, "SO"},  {'o', 0x0F, "SI"},  {'p', 0x10, "DLE"},
        {'q', 0x11, "DC1"}, {'r', 0x12, "DC2"}, {'s', 0x13, "DC3"}, {'t', 0x3C, "DC4"},
        {'u', 0x3D, "NAK"}, {'v', 0x32, "SYN"}, {'w', 0x26, "ETB"}, {'x', 0x18, "CAN"},
        {'y', 0x19, "EM"},  {'z', 0x3F, "SUB"}};
    unsigned char o[300], x[300];
    unsigned n, fl, i;
    char t[8];
    int rc;

    for (i = 0; i < 26; i++) {
        /* c and v alone are the interrupt; d at the end is Ctrl-D (D1) */
        if (az[i].k == 'c' || az[i].k == 'v' || az[i].k == 'd') {
            sprintf(t, "~%cq", az[i].k);
            rc = conv(s, t, 0, o, &n, &fl);
            CHECK(rc == OSC_CV_LINE && n == 2 && o[0] == az[i].v && o[1] == 0x98,
                  "appendix D [~%c] -> %s inside a line", az[i].k, az[i].name);
            sprintf(t, "~%cq", az[i].k - 32);
            rc = conv(s, t, 0, o, &n, &fl);
            CHECK(rc == OSC_CV_LINE && n == 2 && o[0] == az[i].v, "appendix D [~%c] upper case", az[i].k - 32);
            continue;
        }
        sprintf(t, "~%c", az[i].k);
        conv_byte(s, t, az[i].v, az[i].name);
        sprintf(t, "~%c", az[i].k - 32);
        conv_byte(s, t, az[i].v, az[i].name);
    }
    conv_byte(s, "~@", 0x00, "NUL");
    conv_byte(s, "~0", 0x00, "NUL");
    conv_byte(s, "~2", 0x27, "ESC");
    conv_byte(s, "~3", 0x1C, "IS4");
    conv_byte(s, "~4", 0x1D, "IS3");
    conv_byte(s, "~5", 0x1E, "IS2");
    conv_byte(s, "~6", 0x1F, "IS1");
    conv_byte(s, "~_", 0x1F, "IS1");

    /* D1, unchanged from OSE-208 */
    conv_is(s, "abc", "abc", 0);
    conv_is(s, "abc~", "abc", OSC_FL_NONL);
    conv_is(s, "~", "", OSC_FL_NONL);
    conv_is(s, "~d", "", OSC_FL_CTRLD);
    conv_is(s, "~D", "", OSC_FL_CTRLD);
    conv_is(s, "~d~", "", OSC_FL_CTRLD | OSC_FL_NONL);
    conv_is(s, "abc~d", "abc", OSC_FL_CTRLD);
    conv_is(s, "abc~d~", "abc", OSC_FL_CTRLD | OSC_FL_NONL);
    conv_is(s, "", "", 0);
    /* literal escape, unlisted and code-page-variant forms pass through */
    conv_is(s, "~~x", "~x", 0);
    conv_is(s, "a~~", "a~", OSC_FL_NONL);       /* D1 first: the final ~ */
    conv_is(s, "~1", "~1", 0);
    conv_is(s, "~9 x", "~9 x", 0);
    conv_is(s, "~.", "~.", 0);
    conv_is(s, "a~ b", "a~ b", 0);
    /* F2 (b), CP037 with no conversion: appendix D Tables 13, 14 and 16
       (BPXFX111), typed and converted as CP037 bytes */
    {
        static const unsigned char vf[][2] = {
            {0xBA, 0x27}, {0xBB, 0x1D},             /* [ ESC, ] IS3 (Table 14)  */
            {0x4D, 0xBA}, {0x5D, 0xBB},             /* ( [, ) ] (Table 13)      */
            {0xC0, 0xBA}, {0x5F, 0x1E},             /* { [, not IS2 (Table 16)  */
            {0x6F, 0x07}, {0x7B, 0x07}, {0xF7, 0x07} /* ? # 7 DEL (Table 16)   */
        };
        unsigned k;

        for (k = 0; k < sizeof vf / sizeof vf[0]; k++) {
            unsigned char in[3] = {0xC1, 0x4A, 0};

            in[2] = vf[k][0];
            rc = osc_conv(s, in, 3, 0, o, &n, &fl);
            CHECK(rc == OSC_CV_LINE && n == 2 && o[0] == 0xC1 && o[1] == vf[k][1] && fl == 0,
                  "CP037 escape form converted");
        }
    }
    {
        /* not in the tables: } (Table 16's "] ]" row has no escape form),
           ^ X'B0', the 1047/bracket bytes X'AD' X'BD', backslash */
        static const unsigned char pass[] = {0xD0, 0xB0, 0xAD, 0xBD, 0xE0};
        unsigned k;

        for (k = 0; k < sizeof pass; k++) {
            unsigned char in[3] = {0xC1, 0x4A, 0};

            in[2] = pass[k];
            rc = osc_conv(s, in, 3, 0, o, &n, &fl);
            CHECK(rc == OSC_CV_LINE && n == 3 && memcmp(o, in, 3) == 0, "unlisted form passes through");
        }
    }
    /* interrupt (F1): c or v alone */
    CHECK(conv(s, "~c", 0, o, &n, &fl) == OSC_CV_INTR, "~c alone: interrupt");
    CHECK(conv(s, "~C", 0, o, &n, &fl) == OSC_CV_INTR, "~C alone: interrupt");
    CHECK(conv(s, "~v", 0, o, &n, &fl) == OSC_CV_INTR, "~v alone: interrupt");
    CHECK(conv(s, "~V~", 0, o, &n, &fl) == OSC_CV_INTR, "~V~: interrupt");
    rc = conv(s, "x~c", 0, o, &n, &fl);
    CHECK(rc == OSC_CV_LINE && n == 2 && o[1] == 0x03, "~c inside a line: ETX");
    /* several escape characters */
    {
        unsigned char two[2] = {0x79, 0x4A};    /* ` and ¢ */

        osc_setesc(s, two, 2);
        conv_is(s, "`d", "", OSC_FL_CTRLD);
        conv_is(s, "a`", "a", OSC_FL_NONL);
        conv_is(s, "`~x", "~x", 0);    /* two different escapes: one literal */
        conv_is(s, "`~", "`", OSC_FL_NONL);    /* D1 first: the final ~ */
    }
    rc = conv(s, "`m~", 0, o, &n, &fl);
    CHECK(rc == OSC_CV_LINE && n == 1 && o[0] == 0x0D && fl == OSC_FL_NONL, "`m then final ~: CR, NONL");
    /* CONTROL key */
    s = fresh(24, 80, 80);
    rc = conv(s, "abc", 1, o, &n, &fl);
    CHECK(rc == OSC_CV_LINE && n == 3 && o[0] == 0x01 && o[2] == 0x03 && fl == OSC_FL_NONL,
          "CONTROL abc: SOH STX ETX, no newline");
    rc = conv(s, "d", 1, o, &n, &fl);
    CHECK(rc == OSC_CV_LINE && n == 0 && fl == (OSC_FL_NONL | OSC_FL_CTRLD), "CONTROL d: Ctrl-D");
    CHECK(conv(s, "c", 1, o, &n, &fl) == OSC_CV_INTR, "CONTROL c: interrupt");
    rc = conv(s, "1", 1, o, &n, &fl);
    CHECK(rc == OSC_CV_LINE && n == 1 && o[0] == 0xF1, "CONTROL 1: unchanged");
    /* length */
    memset(x, 0xC1, sizeof x);
    CHECK(osc_conv(s, x, OSC_INPUT_MAX + 1, 0, o, &n, &fl) == OSC_CV_LONG, "256 bytes: too long");
    CHECK(osc_conv(s, x, OSC_INPUT_MAX, 0, o, &n, &fl) == OSC_CV_LINE && n == OSC_INPUT_MAX, "255 bytes");
}

/* ---- inbound */
static void test_parse(void)
{
    OSC_SCR *s = fresh(24, 80, 80);
    unsigned char b[400], aid;
    unsigned n = 0, i;

    CHECK(osc_parse(s, b, 0, &aid) == -1, "empty record");
    b[0] = 0x6D;
    s->inlen = E("keep", s->in);
    CHECK(osc_parse(s, b, 1, &aid) == 0 && aid == 0x6D && in_is(s, "keep"), "Clear: AID only, input kept");
    b[n++] = 0x7D;
    osc_addr(osc_inpos(s) + 5, b + n);
    n += 2;
    b[n++] = 0x11;
    osc_addr(osc_inpos(s), b + n);
    n += 2;
    n += E("ls -l", b + n);
    b[n++] = 0x00;
    b[n++] = 0x40;
    b[n++] = 0x40;
    CHECK(osc_parse(s, b, n, &aid) == 0 && aid == 0x7D, "Enter record");
    CHECK(in_is(s, "ls -l"), "input field, trailing blank and null dropped (%u)", s->inlen);
    /* another field first, then the input */
    n = 3;
    b[n++] = 0x11;
    osc_addr(5, b + n);
    n += 2;
    n += E("junk", b + n);
    b[n++] = 0x11;
    osc_addr(osc_inpos(s), b + n);
    n += 2;
    n += E("a b", b + n);
    osc_parse(s, b, n, &aid);
    CHECK(in_is(s, "a b"), "other fields ignored");
    /* an emptied field */
    n = 3;
    b[n++] = 0x11;
    osc_addr(osc_inpos(s), b + n);
    n += 2;
    osc_parse(s, b, n, &aid);
    CHECK(s->inlen == 0, "emptied field: no input");
    /* longer than the field: cut at osc_inmax */
    n = 3;
    b[n++] = 0x11;
    osc_addr(osc_inpos(s), b + n);
    n += 2;
    for (i = 0; i < 200; i++)
        b[n++] = 0xC1;
    osc_parse(s, b, n, &aid);
    CHECK(s->inlen == osc_inmax(s), "cut at the field length (%u)", s->inlen);
    /* a truncated SBA is ignored */
    s->inlen = 0;
    n = 3;
    b[n++] = 0x11;
    b[n++] = 0x40;
    CHECK(osc_parse(s, b, n, &aid) == 0 && s->inlen == 0, "truncated SBA");
    /* 14-bit addresses on a large screen */
    s = fresh(62, 160, 80);
    n = 3;
    b[n++] = 0x11;
    osc_addr(osc_inpos(s), b + n);
    CHECK(!(b[n] & 0xC0), "62 x 160 input address is 14-bit");
    n += 2;
    n += E("big", b + n);
    osc_parse(s, b, n, &aid);
    CHECK(in_is(s, "big"), "14-bit field address");
}

/* ---- outbound */
static void test_build(void)
{
    OSC_SCR *s = fresh(24, 80, 80);
    unsigned char x[200];
    unsigned n, k;
    char pf1[100];

    n = build(s);
    CHECK(OB[0] == 0x7E && OB[1] == 0xC3, "Erase/Write Alternate, WCC C3");
    CHECK(n <= osc_bufsize(s), "within rows x cols x 2");
    CHECK(GA[24 * 80 - 1] == 0x30, "output field attribute at the last position, protected");
    CHECK(fattr(0) == 0x30 && fattr(19 * 80 + 79) == 0x30, "output rows protected");
    CHECK(strcmp(grow(20, 0, 4), "===>") == 0, "===> at row 21 col 1");
    CHECK(GA[20 * 80 + 4] == 0x00, "input field unprotected, MDT off when empty");
    CHECK(GA[21 * 80 + 80 - 22] == 0x38, "status field protected, high intensity");
    CHECK(fattr(osc_inpos(s)) == 0 && fattr(osc_inpos(s) + osc_inmax(s) - 1) == 0, "input field span");
    CHECK(strcmp(grow(21, 58, 21), "              RUNNING") == 0, "RUNNING right-aligned [%s]", grow(21, 58, 21));
    CHECK(G[21 * 80 + 79] == 0, "status leaves the last column");
    sprintf(pf1, "ESC=%c 1=Help 2=SubCmd 3=HlpRetrn 4=Top 5=Bottom 6=TSO", 0x4A);
    CHECK(strcmp(grow(22, 0, 79), pf1) == 0, "PF line 1 [%s]", grow(22, 0, 79));
    CHECK(strcmp(grow(23, 0, 79), "7=BackScr 8=Scroll 9=NextSess 10=Refresh 11=FwdRetr 12=Retrieve") == 0,
          "PF line 2 [%s]", grow(23, 0, 79));
    CHECK(GCUR == osc_inpos(s), "cursor at the input start (%u)", GCUR);
    CHECK(fattr(22 * 80) == 0x38 && fattr(23 * 80 + 78) == 0x38, "PF lines protected");

    /* output, with orders substituted on the screen only */
    {
        unsigned char b[6] = {0xC1, 0x11, 0x1D, 0x13, 0xFF, OSC_E_NL};

        osc_put(s, b, 6);
    }
    put(s, "line two\n");
    build(s);
    CHECK(G[0] == 0xC1 && G[1] == 0x4B && G[2] == 0x4B && G[3] == 0x4B && G[4] == 0x4B,
          "orders and X'FF' shown as the substitute");
    E("line two", x);
    CHECK(memcmp(G + 80, x, 8) == 0, "row 2");
    /* a full screen of 80-column rows: every cell is written */
    s = fresh(24, 80, 80);
    for (k = 0; k < 20; k++) {
        unsigned char r[81];

        memset(r, 0xC1 + (k % 9), 80);
        r[80] = OSC_E_NL;
        osc_put(s, r, 81);
    }
    n = build(s);
    CHECK(G[19 * 80 + 79] == 0xC1 + 19 % 9 && G[0] == 0xC1, "full rows reach column 80");
    CHECK(strcmp(grow(20, 0, 4), "===>") == 0, "===> not overwritten");
    CHECK(n <= osc_bufsize(s), "a full screen fits rows x cols x 2 (%u)", n);
    CHECK(osc_build(s, OB, 100) == 0, "a short buffer: 0");
    /* input text, MDT, cursor, hidden */
    s = fresh(24, 80, 80);
    s->inlen = E("ls", s->in);
    build(s);
    CHECK(GA[20 * 80 + 4] == 0x01, "input with text: MDT on");
    CHECK(G[20 * 80 + 5] == 0x93 && G[20 * 80 + 6] == 0xA2, "input text drawn");
    CHECK(GCUR == osc_inpos(s) + 2, "cursor after the text");
    s->hidden = 1;
    build(s);
    CHECK(GA[20 * 80 + 4] == (0x0C | 0x01), "HIDE: non-display");
    sprintf(pf1, "%79s", "INPUT HIDDEN");
    CHECK(strcmp(grow(21, 0, 79), pf1) == 0, "INPUT HIDDEN ends at column 79 [%s]", grow(21, 0, 79));
    s->inlen = osc_inmax(s);
    memset(s->in, 0xC1, s->inlen);
    build(s);
    CHECK(GCUR == osc_inpos(s) + osc_inmax(s) - 1, "full field: cursor on its last byte");
    /* bell once */
    s = fresh(24, 80, 80);
    {
        unsigned char b = OSC_E_BEL;

        osc_put(s, &b, 1);
    }
    build(s);
    CHECK(OB[1] == 0xC7, "WCC with alarm");
    build(s);
    CHECK(OB[1] == 0xC3, "the alarm sounds once");
    /* NOPFSHOW */
    s = fresh(24, 80, 80);
    osc_key(s, OSC_F_NOPFSHOW);
    build(s);
    CHECK(strcmp(grow(22, 0, 4), "===>") == 0, "NOPFSHOW: ===> on row 23");
    CHECK(strcmp(grow(23, 72, 7), "RUNNING") == 0, "NOPFSHOW: status on row 24");
    /* message and separator */
    s = fresh(24, 80, 80);
    rows(s, 20, 'w');
    osc_key(s, OSC_F_TSO);
    build(s);
    CHECK(strcmp(grow(0, 0, 80), "TSO: not provided; exit the shell to use TSO") == 0, "message row");
    CHECK(G[80] == '-' && G[80 + 79] == '-', "separator row");
    CHECK(G[2 * 80] == 0xA6 && G[2 * 80 + 1] == 0xF2, "output under the separator starts at w2");
    /* several escape characters on the PF line; PF keys redefined */
    {
        unsigned char e3[3] = {0x4A, 0x79, 0x6C};

        osc_setesc(s, e3, 3);
        osc_setpf(s, 6, "halfscr");
        build(s);
        CHECK(G[22 * 80 + 4] == 0x4A && G[22 * 80 + 5] == 0x79 && G[22 * 80 + 6] == 0x6C, "ESC= three");
        CHECK(strstr(grow(22, 0, 79), "6=HalfScr") != 0, "PF6 label [%s]", grow(22, 0, 79));
    }
    /* large screens: 43 x 80 and 62 x 160 (14-bit addresses) with full rows */
    {
        static const unsigned dims[3][2] = {{43, 80}, {27, 132}, {62, 160}};
        int d;

        for (d = 0; d < 3; d++) {
            unsigned R = dims[d][0], C = dims[d][1];
            unsigned char r[161];

            s = fresh(R, C, 3000);
            memset(r, 0xC2, C);
            r[C] = OSC_E_NL;
            for (k = 0; k < 3000; k++)
                osc_put(s, r, C + 1);
            osc_key(s, OSC_F_BOTTOM);
            s->inlen = osc_inmax(s);
            memset(s->in, 0xC3, s->inlen);
            n = build(s);
            CHECK(n <= osc_bufsize(s), "%u x %u full: %u <= %lu", R, C, n, osc_bufsize(s));
            CHECK(G[(R - 5) * C + C - 1] == 0xC2, "%u x %u last output cell", R, C);
            CHECK(strcmp(grow(R - 4, 0, 4), "===>") == 0, "%u x %u ===>", R, C);
            CHECK(GCUR == osc_inpos(s) + osc_inmax(s) - 1, "%u x %u cursor", R, C);
        }
    }
}

/* R210-9: osc_settle is a Write over the existing screen: no attribute, no
** cursor order, no MDT reset; it addresses only the output rows and the
** status field. Applied over a rendered screen with typed, unsent input. */
static unsigned g_out_end, g_st0, g_bad;    /* allowed: [0, out_end), status */
static int apply_w(const unsigned char *b, unsigned n)
{
    unsigned i, pos = 0, cells = GR * GC;

    if (n < 2 || b[0] != 0xF1)
        return -1;
    for (i = 2; i < n;) {
        if (b[i] == 0x11) {
            if (i + 2 >= n)
                return -1;
            pos = osc_daddr(b + i + 1);
            if (pos >= cells)
                return -1;
            i += 3;
        } else if (b[i] == 0x1D || b[i] == 0x13 || b[i] == 0x05 || b[i] == 0x08 || b[i] == 0x12
                   || b[i] == 0x28 || b[i] == 0x29 || b[i] == 0x2C || b[i] == 0x3C) {
            return -1;                  /* no field, cursor or other order */
        } else {
            if (GA[pos] >= 0)
                return -1;              /* never over an attribute */
            if (pos >= g_out_end && (pos < g_st0 || pos >= g_st0 + OSC_STAT_W))
                g_bad++;
            G[pos] = b[i];
            pos = (pos + 1) % cells;
            i++;
        }
    }
    return 0;
}

static void test_settle(void)
{
    OSC_SCR *s = fresh(24, 80, 80);
    static unsigned char g1[62 * 160], g2[62 * 160];
    static int a1[62 * 160];
    unsigned n, k, ir = osc_outrows(s), in0 = osc_inpos(s), cur, ok;
    unsigned st0 = (ir + 1) * 80 + 80 - OSC_STAT_W - 1;

    rows(s, 5, 'a');
    s->state = OSC_S_RUNNING;
    build(s);
    /* the user types "xyz" into the input field and has not pressed Enter */
    G[in0] = 0xA7; G[in0 + 1] = 0xA8; G[in0 + 2] = 0xA9;
    GA[in0 - 1] |= 0x01;
    GCUR = in0 + 3;
    cur = GCUR;
    /* the model moves on: more output, INPUT */
    rows(s, 7, 'b');
    s->state = OSC_S_INPUT;
    n = osc_settle(s, OB, osc_bufsize(s));
    CHECK(n > 0 && n <= osc_bufsize(s), "settle built (%u)", n);
    CHECK(OB[0] == 0xF1 && OB[1] == 0xC2, "Write, WCC C2: keyboard restore, no MDT reset");
    memcpy(a1, GA, sizeof a1);
    g_out_end = ir * 80;
    g_st0 = st0;
    g_bad = 0;
    CHECK(apply_w(OB, n) == 0, "only SBA and data: no SF, IC or other order");
    CHECK(g_bad == 0, "only output rows and the status field written (%u outside)", g_bad);
    CHECK(memcmp(a1, GA, sizeof a1) == 0, "no attribute changed");
    CHECK(G[in0] == 0xA7 && G[in0 + 1] == 0xA8 && G[in0 + 2] == 0xA9, "typed input kept");
    CHECK((GA[in0 - 1] & 0x01) == 1, "its MDT kept");
    CHECK(GCUR == cur, "cursor kept");
    memcpy(g1, G, sizeof g1);
    /* the same model drawn in full: output rows and status must match */
    build(s);
    memcpy(g2, G, sizeof g2);
    ok = 1;
    for (k = 0; k < ir * 80; k++)
        if ((g1[k] ? g1[k] : 0x40) != (g2[k] ? g2[k] : 0x40))
            ok = 0;
    CHECK(ok, "output rows as a full draw");
    ok = 1;
    for (k = st0; k < st0 + OSC_STAT_W; k++)
        if ((g1[k] ? g1[k] : 0x40) != (g2[k] ? g2[k] : 0x40))
            ok = 0;
    CHECK(ok, "status as a full draw");
    /* a message row and separator, then a too-small buffer */
    osc_setmsg(s, "omvs: a message");
    n = osc_settle(s, OB, osc_bufsize(s));
    CHECK(n > 0, "settle with a message");
    CHECK(osc_settle(s, OB, 10) == 0, "too small a buffer: 0");
}

int main(void)
{
    test_addr();
    test_init();
    test_layout();
    test_scrollback();
    test_view();
    test_keys();
    test_retrieve();
    test_status();
    test_escape();
    test_parse();
    test_build();
    test_settle();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
