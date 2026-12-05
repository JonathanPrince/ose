/* exp3com.c - OSE-201 EXP-003 helpers linked into EXPA and EXPB. Test code. */
#include <stdlib.h>
#include <string.h>
#include <mvs/crt.h>
#include "exp3.h"
#include "m2util.h"

struct exp3comm *exp3_comm(int argc, char **argv)
{
    struct exp3comm *c;
    char *end;
    unsigned long a;

    if (argc < 3 || strncmp(argv[2], "C=", 2) != 0)
        return 0;
    a = strtoul(argv[2] + 2, &end, 16);
    if (*end != 0 || a == 0)
        return 0;
    c = (struct exp3comm *)a;
    return memcmp(c->eye, "EXP3COMM", 8) == 0 ? c : 0;
}

void exp3_runtime(const char *who)
{
    m2_out("EXP3 RUNTIME who=%s tcb=%06X ppa=%06X crt=%06X grt=%06X", who,
           (unsigned)m2_a24(*(void **)0x21C), (unsigned)m2_a24(__ppaget()),
           (unsigned)m2_a24(__crtget()), (unsigned)m2_a24(__grtget()));
}
