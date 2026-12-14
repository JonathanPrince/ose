/* FSPROBE - OSE-210 probe G-CP and the first full-screen hypotheses.
** SINGLE-USER LAB ONLY (ADR 0009). Test library only; run by a direct TSO
** CALL from tests/guest/tty/gcp_guest.py. Problem state, unauthorized; no
** STAX exit (PA1 is pressed last, under STTMPMD KEYS=ALL: H-S12). Design note
** docs/research/2026-12-12-omvs-full-screen-design.md §11 (G-CP: the
** three byte layers P, T-in, T-out), §14 (H-S1, H-S2, H-S4, H-S5).
** Linked with src/omvs/omvsscr.c, src/omvs/omvsfs.c and omvsterm.c.
**
**   CALL FSPROBE 'line'  line mode (TPUT EDIT / TGET EDIT, omvsterm.c):
**       FSP P<i> X=<hex>        layer P: the bytes cc370 compiled for
**                               literal i of LITS (below)
**       FSP L: <the literals, raw, one blank between>
**       FSP G<h>: <X'h0'..X'hF' raw, one blank between>, h = 4..F
**       FSP TYPE                then one TGET EDIT: the driver types
**       FSP TIN RC=<r> LEN=<n> X=<hex>   layer T-in (line mode)
**       FSP LINE DONE
**   CALL FSPROBE 'full'  full screen (omvsfs.c, omvsscr.c):
**       GTTERM; STFSMODE ON; STTMPMD ON,KEYS=ALL; one Erase/Write Alternate screen
**       with "FSPROBE FULL", the literal line and the grid rows as above
**       (layer T-out in full screen, read back by the driver); one TGET
**       ASIS NOWAIT (H-S2); then TGET ASIS NOWAIT polled every 200 ms
**       until PF3, 16 records or IDLE_S seconds with no record (the probe
**       never waits on TSO's 30-minute limit), each record shown on the
**       screen as "IN<k> RC= LEN= AID=" and redrawn (H-S4, H-S5, H-S12);
**       then STLINENO(1), STFSMODE OFF, STTMPMD
**       OFF (design §9a L2-L4), and in line mode:
**       FSP F GTTERM RC=<r> P=<rows>X<cols> A=<rows>X<cols>
**       FSP F ON FS=<rc> TMP=<rc> TPUT=<rc>
**       FSP F NOWAIT RC=<r> LEN=<n>
**       FSP F IN<k> RC=<r> LEN=<n> AID=<hex> CUR=<pos> IN=<hex of the field>
**       FSP F R<k> X=<hex>     the raw record, 64 hex digits per row
**       FSP F END <PF3|LIMIT|IDLE|TPUT>
**       FSP F OFF LN=<rc> FS=<rc> TMP=<rc>
**       FSP FULL DONE
*/
#include <stdio.h>
#include <string.h>
#include <ctype.h>
#include <stdlib.h>
#include <unistd.h>
#include "omvs.h"
#include "omvsscr.h"

#define IDLE_S 120   /* seconds with no record before the probe leaves */

/* the literals of probe G-CP (§11); the source file is UTF-8, so the two
** non-ASCII ones show what cc370 makes of a multi-byte source character */
static const char *const LITS[] = {
    "[", "]", "{", "}", "\\", "|", "!", "^", "~", "¬", "¢",
    "#", "@", "$"
};
#define NLITS (int)(sizeof LITS / sizeof LITS[0])

static char g_msg[OMVS_LINE_MAX + 1];
static char g_gt[80];
static const char HX[] = "0123456789ABCDEF";

static void hex(char *o, const unsigned char *b, unsigned n)
{
    unsigned i;

    for (i = 0; i < n; i++) {
        *o++ = HX[b[i] >> 4];
        *o++ = HX[b[i] & 15];
    }
    *o = 0;
}

/* "<label> b b b ..." for X'h0'..X'hF' (X'FF' left out) */
static unsigned gridrow(unsigned char *o, const char *label, int h)
{
    unsigned n = 0, i;

    for (i = 0; label[i]; i++)
        o[n++] = (unsigned char)label[i];
    for (i = 0; i < 16; i++) {
        unsigned b = (unsigned)h * 16 + i;

        if (b == 0xFF)
            break;
        o[n++] = (unsigned char)b;
        o[n++] = (unsigned char)' ';
    }
    return n;
}

static unsigned litrow(unsigned char *o, const char *label)
{
    unsigned n = 0, i;
    int k;

    for (i = 0; label[i]; i++)
        o[n++] = (unsigned char)label[i];
    for (k = 0; k < NLITS; k++) {
        for (i = 0; LITS[k][i]; i++)
            o[n++] = (unsigned char)LITS[k][i];
        o[n++] = (unsigned char)' ';
    }
    return n;
}

static int do_line(void)
{
    unsigned char row[120];
    char lab[16], in[300];
    unsigned n;
    int k, h, rc, len = 0;

    for (k = 0; k < NLITS; k++) {
        sprintf(g_msg, "FSP P%d X=", k);
        hex(g_msg + strlen(g_msg), (const unsigned char *)LITS[k], (unsigned)strlen(LITS[k]));
        term_put(g_msg);
    }
    n = litrow(row, "FSP L: ");
    row[n] = 0;
    term_put((char *)row);
    for (h = 4; h <= 15; h++) {
        sprintf(lab, "FSP G%c: ", HX[h]);
        n = gridrow(row, lab, h);
        row[n] = 0;
        term_put((char *)row);
    }
    term_put("FSP TYPE");
    rc = term_get(in, 255, &len);
    if (len < 0 || len > 255)
        len = 0;
    sprintf(g_msg, "FSP TIN RC=%d LEN=%d X=", rc, len);
    hex(g_msg + strlen(g_msg), (const unsigned char *)in, (unsigned)(len > 100 ? 100 : len));
    term_put(g_msg);
    term_put("FSP LINE DONE");
    return 0;
}

#define NREC 16
static unsigned char g_rec[NREC][400];
static unsigned g_rlen[NREC];
static int g_rrc[NREC];
static unsigned char g_raid[NREC];
static unsigned g_rcur[NREC];
static unsigned char g_rin[NREC][OSC_INPUT_MAX];
static unsigned g_rinl[NREC];
static OSC_SCR g_s;

static void sput(const char *t)
{
    unsigned char b[200];
    unsigned n = (unsigned)strlen(t);

    if (n > sizeof b - 1)
        n = sizeof b - 1;
    memcpy(b, t, n);
    b[n++] = OSC_E_NL;
    osc_put(&g_s, b, n);
}

static int do_full(void)
{
    OSC_FSOPS o;
    unsigned pr = 0, pc = 0, ar = 0, ac = 0, r, c, n, len = 0;
    int grc, fs, tmp = -1, tp = -1, nwrc, nk = 0, ln, fsoff, tmpoff, h, k, rc, idle;
    const char *end = "NOSCREEN";
    unsigned char *mem, *out, row[120], aid;
    unsigned nwlen = 0;
    unsigned long bsz;
    char t[120];
    static const unsigned char cent = OSC_E_CENT;

    osc_mvsops(&o);
    grc = o.gtterm(&pr, &pc, &ar, &ac);
    r = pr;
    c = pc;
    if (ar * ac > pr * pc) {
        r = ar;
        c = ac;
    }
    /* reported after leaving: a line-mode TPUT before full screen makes TSO
       hold the screen ("***") until Enter (run 20261214T053513Z-64123) */
    sprintf(g_gt, "FSP F GTTERM RC=%d P=%uX%u A=%uX%u", grc, pr, pc, ar, ac);
    if (grc != 0 || r < OSC_ROWS_MIN || c < OSC_COLS_MIN || r > OSC_ROWS_MAX || c > OSC_COLS_MAX) {
        term_put(g_gt);
        term_put("FSP FULL NOSCREEN");
        return 4;
    }
    mem = (unsigned char *)malloc(osc_sbsize(OSC_LINES_MIN * 4, c));
    if (mem == 0 || osc_init(&g_s, r, c, OSC_LINES_MIN * 4, mem) != 0) {
        term_put("FSP FULL NOMEM");
        return 8;
    }
    osc_setesc(&g_s, &cent, 1);
    bsz = osc_bufsize(&g_s);
    out = (unsigned char *)malloc(bsz);
    if (out == 0) {
        term_put("FSP FULL NOMEM");
        return 8;
    }
    sput("FSPROBE FULL");
    n = litrow(row, "L: ");
    row[n++] = OSC_E_NL;
    osc_put(&g_s, row, n);
    for (h = 4; h <= 15; h++) {
        sprintf(t, "G%c: ", HX[h]);
        n = gridrow(row, t, h);
        row[n++] = OSC_E_NL;
        osc_put(&g_s, row, n);
    }
    g_s.state = OSC_S_INPUT;

    fs = o.stfsmode(1);
    if (fs == 0)
        tmp = o.sttmpmd(1 | OSC_TMP_KEYS);
    if (fs == 0 && tmp == 0) {
        n = osc_build(&g_s, out, bsz);
        tp = n ? o.tputfs(out, n) : -1;
    }
    nwrc = -1;
    if (tp == 0) {
        nwrc = o.tgetas(g_rec[0], sizeof g_rec[0], 0, &nwlen);   /* H-S2 */
        end = "LIMIT";
        idle = 0;
        while (nk < NREC) {
            len = 0;
            rc = o.tgetas(g_rec[nk], sizeof g_rec[nk], 0, &len);
            if (rc == OSC_TG_NONE) {
                if (++idle >= IDLE_S * 5) {
                    end = "IDLE";
                    break;
                }
                usleep(200000);
                continue;
            }
            idle = 0;
            g_rrc[nk] = rc;
            g_rlen[nk] = len;
            aid = 0;
            g_s.inlen = 0;
            if (len > 0)
                osc_parse(&g_s, g_rec[nk], len, &aid);
            g_raid[nk] = aid;
            g_rcur[nk] = len >= 3 ? osc_daddr(g_rec[nk] + 1) : 0;
            memcpy(g_rin[nk], g_s.in, g_s.inlen);
            g_rinl[nk] = g_s.inlen;
            sprintf(t, "IN%d RC=%d LEN=%u AID=%02X", nk + 1, rc, len, aid);
            sput(t);
            g_s.inlen = 0;
            nk++;
            if (aid == 0xF3) {
                end = "PF3";
                break;
            }
            osc_key(&g_s, OSC_F_BOTTOM);
            n = osc_build(&g_s, out, bsz);
            if (n == 0 || o.tputfs(out, n) != 0) {
                end = "TPUT";
                break;
            }
        }
    }
    /* leave, §9a L2-L4: each step regardless of the one before */
    ln = fs == 0 ? o.stlineno(1) : -1;
    fsoff = fs == 0 ? o.stfsmode(0) : -1;
    tmpoff = tmp == 0 ? o.sttmpmd(0) : -1;

    term_put(g_gt);
    sprintf(g_msg, "FSP F ON FS=%d TMP=%d TPUT=%d ROWS=%u COLS=%u", fs, tmp, tp, r, c);
    term_put(g_msg);
    sprintf(g_msg, "FSP F NOWAIT RC=%d LEN=%u", nwrc, nwlen);
    term_put(g_msg);
    for (k = 0; k < nk; k++) {
        sprintf(g_msg, "FSP F IN%d RC=%d LEN=%u AID=%02X CUR=%u IN=", k + 1, g_rrc[k], g_rlen[k],
                g_raid[k], g_rcur[k]);
        hex(g_msg + strlen(g_msg), g_rin[k], g_rinl[k] > 60 ? 60 : g_rinl[k]);
        term_put(g_msg);
        for (n = 0; n < g_rlen[k] && n < 160; n += 32) {
            unsigned m = g_rlen[k] - n < 32 ? g_rlen[k] - n : 32;

            sprintf(g_msg, "FSP F R%d X=", k + 1);
            hex(g_msg + strlen(g_msg), g_rec[k] + n, m);
            term_put(g_msg);
        }
    }
    sprintf(g_msg, "FSP F END %s", end);
    term_put(g_msg);
    sprintf(g_msg, "FSP F OFF LN=%d FS=%d TMP=%d", ln, fsoff, tmpoff);
    term_put(g_msg);
    term_put("FSP FULL DONE");
    return 0;
}

int main(int argc, char **argv)
{
    char mode[8];
    const char *a = argc > 1 ? argv[1] : "";
    int i;

    for (i = 0; a[i] && i < (int)sizeof mode - 1; i++)
        mode[i] = (char)tolower((unsigned char)a[i]);
    mode[i] = 0;
    if (strcmp(mode, "line") == 0)
        return do_line();
    if (strcmp(mode, "full") == 0)
        return do_full();
    term_put("FSP USAGE: line|full");
    return 8;
}
