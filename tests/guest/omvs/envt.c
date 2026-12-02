/* ENVT - OSE-104 test command: what an external command sees of the shell's
** environment (acceptance 4). SINGLE-USER LAB ONLY (ADR 0009). Test build
** registry only (/bin/envt in OMVST), never in OMVS.
**
**   envt NAME...   ENVT IMPORTED n            variables copied in
**                  ENVT NAME=value | ENVT NAME UNSET, for each NAME
**                  then it tries to change the shell's environment two
**                  ways: setenv() of every NAME in its own environment, and
**                  a store of 'X' over every value in the block it was
**                  called with; ENVT CHANGED k (values overwritten)
** Returns n (0 when it was not called with a block).
**
** Output goes through TPUT (src/omvs/omvsterm.c), as ABENDT's does.
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "omvs.h"
#include "oseenv.h"

static int scribble(const char *name, const char *value, void *ctx)
{
    (void)name;
    memset((char *)value, 'X', strlen(value));
    ++*(int *)ctx;
    return 0;
}

int main(int argc, char **argv)
{
    char msg[OMVS_LINE_MAX + 40];
    const char *v;
    int n, i, k = 0;

    n = ose_envimport();
    sprintf(msg, "ENVT IMPORTED %d", n);
    term_put(msg);
    for (i = 1; i < argc; i++) {
        v = getenv(argv[i]);
        if (v)
            sprintf(msg, "ENVT %.40s=%.200s", argv[i], v);
        else
            sprintf(msg, "ENVT %.40s UNSET", argv[i]);
        term_put(msg);
    }
    for (i = 1; i < argc; i++)
        setenv(argv[i], "CHANGED", 1);
    if (ose_envblock() && ose_envwalk(ose_envblock(), OSE_ENVBLK_MAX, 0, 0) >= 0)
        ose_envwalk(ose_envblock(), OSE_ENVBLK_MAX, scribble, &k);
    sprintf(msg, "ENVT CHANGED %d", k);
    term_put(msg);
    return n < 0 ? 255 : n;
}
