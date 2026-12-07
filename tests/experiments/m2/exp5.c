/* exp5.c - OSE-201 EXP-005: ACEE location and key; ASXBPSWD
** (design docs/research/experiments/EXP-005-acee-and-asxb-probe.md).
** Unauthorized, problem state; reads only its own address space's blocks:
** PSAAOLD -> ASCB -> ASCBASXB -> ASXB (m2util.c offsets), then
**   ASXBUSER  ASXB+X'C0', CL7   (amodgen/IHAASXB.macro)
**   ASXBSENV  ASXB+X'C8', A     -> ACEE (libc370 include/ibm/mvs/ihaacee.h)
**   ASXBPSWD  ASXB+X'98', CL8
** For ASXBPSWD it prints ONLY whether the fetch succeeded and how many of
** the 8 bytes are neither blank (X'40') nor X'00'. NEVER the bytes: they
** are read into a local buffer, counted and overwritten at once.
** Every fetch runs under try() (ESTAE): an ABEND (S0C4, fetch protection)
** is reported as "not readable" with its code.
** Runs in batch (EXEC PGM=EXP5) and under TSO (CALL); output by WTO, which
** reaches the job log or the console in both. SINGLE-USER LAB ONLY.
**
** Output (parsed by analyze.py):
**   EXP5 ENV where=WHERE asid=.. asxb=ok|missing
**   EXP5 ASXBUSER try=.. user=........
**   EXP5 ACEE try=.. addr=.. eye=ok|bad sp=.. usri=........ grpn=........
**   EXP5 PSWD try=.. readable=0|1 count=0..8
*/
#include <string.h>
#include <mvs/recovery.h>
#include <ibm/mvs/ihaacee.h>
#include "m2util.h"

static unsigned char *asxb;
static char user[8], usri[9], grpn[9];
static unsigned acee_addr, acee_sp;
static int acee_eye, pw_count;

/* copy an EBCDIC name field for printing; the program itself runs in
** EBCDIC, so the bytes stay as they are; control characters (below X'40')
** become '.' */
static void name(char *out, const unsigned char *in, int n)
{
    int i;

    for (i = 0; i < n; i++)
        out[i] = in[i] >= 0x40 ? (char)in[i] : '.';
    out[n] = 0;
}

static int read_user(void *unused)
{
    (void)unused;
    name(user, asxb + 0xC0, 7);
    return 0;
}

static int read_acee(void *unused)
{
    const ACEE *a = (const ACEE *)m2_a24(*(void **)(asxb + 0xC8));

    (void)unused;
    acee_addr = (unsigned)a;
    if (a == 0)
        return 0;
    acee_eye = memcmp(a->aceeacee, "\xC1\xC3\xC5\xC5", 4) == 0;      /* "ACEE" */
    acee_sp = (unsigned char)a->aceesp;
    name(usri, (const unsigned char *)a->aceeusri, 8);
    name(grpn, (const unsigned char *)a->aceegrpn, 8);
    return 0;
}

static int read_pswd(void *unused)
{
    volatile unsigned char b[8];
    int i, n = 0;

    (void)unused;
    for (i = 0; i < 8; i++)
        b[i] = asxb[0x98 + i];
    for (i = 0; i < 8; i++) {
        n += b[i] != 0x40 && b[i] != 0x00;
        b[i] = 0;
    }
    pw_count = n;
    return 0;
}

int main(int argc, char **argv)
{
    const char *where = argc > 1 ? argv[1] : "?";
    int r;

    m2_wto_mode = 1;
    asxb = m2_asxb();
    m2_out("EXP5 ENV where=%s asid=%04X asxb=%s", where, m2_asid(), asxb ? "ok" : "missing");
    if (asxb == 0)
        return 8;
    r = try(read_user, 0);
    m2_out("EXP5 ASXBUSER try=%08X user=%s", (unsigned)r, r == 0 ? user : "-");
    r = try(read_acee, 0);
    if (r == 0 && acee_addr != 0)
        m2_out("EXP5 ACEE try=%08X addr=%06X eye=%s sp=%u usri=%s grpn=%s", (unsigned)r,
               acee_addr, acee_eye ? "ok" : "bad", acee_sp, usri, grpn);
    else
        m2_out("EXP5 ACEE try=%08X addr=%06X", (unsigned)r, acee_addr);
    pw_count = -1;
    r = try(read_pswd, 0);
    m2_out("EXP5 PSWD try=%08X readable=%d count=%d", (unsigned)r, r == 0, r == 0 ? pw_count : -1);
    return 0;
}
