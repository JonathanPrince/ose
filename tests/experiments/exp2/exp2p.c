/* exp2p.c - OSE-202 EXP-002 common-storage probe EXP2P (unauthorized batch
** program, read-only). Design docs/research/experiments/EXP-002-address-
** space-start.md, sketch steps 1 and 3: three snapshots, then their median.
**
** Fields, all reached from the CVT (PSA+X'10'), each from a pinned source:
**   CVTASVT  CVT+X'22C'   libc370 include/ibm/mvs/cvt.h:446; amodgen/CVT.macro:908
**   CVTGDA   CVT+X'230'   libc370 include/ibm/mvs/cvt.h:448; amodgen/CVT.macro:910
**   GDA      CSAPQEP +X'08', SQASPLFT +X'1C'          amodgen/IHAGDA.macro:28,33
**   PQE      PQEFFBQE +0, PQESIZE +X'14', PQEREGN +X'18'
**            sysgen jcl/ZP60041.jcl:14253-14273 (IHAPQE)
**   FBQE     FWDPTR +0, SIZE +8                MVP packages/PVTMACS:89979-89990 (IHAFBQE)
**            the chain ends where the pointer comes back to the PQE
**   ASVT     ASVTASVT +X'200' ("ASVT"), ASVTMAXU +X'204', ASVTENTY +X'210',
**            one word per ASID, X'80' in the first byte = available
**            amodgen/IHAASVT.macro:31-37
** The chains are read without a lock (the design says so): each snapshot is
** approximate. Every snapshot runs under try(); a walk longer than 4096
** elements or a pointer above 16 MiB ends it as "bad" (count -1).
**
** One WTO per line (the job's console lines carry its job number):
**   EXP2 SNAP i=n try=hhhhhhhh cfree=bytes cblk=n cbig=bytes csize=bytes
**             sqa=bytes maxu=n asg=n
**   (CSA free, free blocks, largest free block, CSA size; SQA left;
**   ASVTMAXU; ASIDs assigned; lines stay under the 120-byte WTO limit)
**   EXP2 PROBE tag=TAG csafree=bytes sqaleft=bytes assigned=n maxu=n good=n
** (PROBE: the median of the good snapshots; TAG is the PARM.)
** SINGLE-USER LAB ONLY.
*/
#include <string.h>
#include <stdlib.h>
#include <mvs/recovery.h>
#include "m2util.h"

#define MAXWALK 4096

struct snap {
    long csafree, csablocks, csalargest, csasize, sqaleft, maxu, assigned;
};

static struct snap cur;

static unsigned w(unsigned addr, unsigned off)
{
    return *(unsigned *)m2_a24((void *)(addr + off));
}

static int over16m(unsigned p)
{
    return (p & 0xFF000000U) != 0;
}

static int take(void *unused)
{
    unsigned cvt = w(0, 0x10) & 0x00FFFFFFU;
    unsigned gda = w(cvt, 0x230) & 0x00FFFFFFU;
    unsigned asvt = w(cvt, 0x22C) & 0x00FFFFFFU;
    unsigned pqe = w(gda, 0x08) & 0x00FFFFFFU;
    unsigned p, i;

    (void)unused;
    memset(&cur, 0, sizeof cur);
    cur.sqaleft = (long)w(gda, 0x1C);
    cur.csasize = (long)w(pqe, 0x14);
    for (p = w(pqe, 0), i = 0; (p & 0x00FFFFFFU) != pqe; p = w(p, 0), i++) {
        unsigned size;

        if (i >= MAXWALK || over16m(p) || p == 0) {
            cur.csablocks = -1;
            break;
        }
        size = w(p, 8);
        cur.csafree += (long)size;
        cur.csablocks++;
        if ((long)size > cur.csalargest)
            cur.csalargest = (long)size;
    }
    if (memcmp(m2_a24((void *)(asvt + 0x200)), "ASVT", 4) != 0) {
        cur.maxu = -1;
        return 0;
    }
    cur.maxu = (long)w(asvt, 0x204);
    for (i = 0; i < (unsigned)cur.maxu && i < 4096; i++)
        if ((w(asvt, 0x210 + 4 * i) & 0x80000000U) == 0)
            cur.assigned++;
    return 0;
}

static int cmpl(const void *a, const void *b)
{
    long x = *(const long *)a, y = *(const long *)b;

    return x < y ? -1 : x > y;
}

static long median(long *v, int n)
{
    qsort(v, (size_t)n, sizeof *v, cmpl);
    return v[n / 2];
}

int main(int argc, char **argv)
{
    const char *tag = argc > 1 ? argv[1] : "-";
    long f[3], s[3], a[3], maxu = -1;
    int i, good = 0;

    m2_wto_mode = 1;
    for (i = 0; i < 3; i++) {
        int r = try(take, 0);

        m2_out("EXP2 SNAP i=%d try=%08X cfree=%ld cblk=%ld cbig=%ld csize=%ld sqa=%ld maxu=%ld asg=%ld",
               i, (unsigned)r, cur.csafree, cur.csablocks,
               cur.csalargest, cur.csasize, cur.sqaleft, cur.maxu, cur.assigned);
        if (r == 0 && cur.csablocks >= 0 && cur.maxu > 0) {
            f[good] = cur.csafree;
            s[good] = cur.sqaleft;
            a[good] = cur.assigned;
            maxu = cur.maxu;
            good++;
        }
    }
    if (good == 0) {
        m2_out("EXP2 PROBE tag=%s good=0", tag);
        return 8;
    }
    m2_out("EXP2 PROBE tag=%s csafree=%ld sqaleft=%ld assigned=%ld maxu=%ld good=%d", tag,
           median(f, good), median(s, good), median(a, good), maxu, good);
    return 0;
}
