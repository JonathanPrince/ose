/* PROCT / PROCU - OSE-203 test command for the process prototype.
** SINGLE-USER LAB ONLY (ADR 0009). Test library and the OMVST test registry
** only (/bin/proct, /bin/procu: the same source linked under two names,
** because one module runs at most once at a time, design §4).
**
**   proct SECS MODE TAG [WORD...]
**     waits SECS seconds (libc370 sleep: a timed ECB), then prints
**       PROCT TAG ARGC=n
**       PROCT TAG W1=[word] ... (each WORD, as the child received it)
**       PROCT TAG PWD=[...] V=[...] (after ose_envimport)
**     and ends by MODE: a number (its return code), U42 (ABEND U0042) or
**     S0C4 (a store into low storage). MODE AUTH (review R203-14): set
**     JSCBAUTH through SVC 244 with the lab user's own grant (ADR 0009's
**     accepted exposure; src/omvs/omvsauth.c, no new authorized code),
**     print "PROCT TAG AUTH RC=n JSCBAUTH=b", then wait 120 seconds more, so
**     that the shell must end it with the bit set.
** Output goes through TPUT (src/omvs/omvsterm.c).
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "omvs.h"
#include "oseenv.h"

int main(int argc, char **argv)
{
    char msg[OMVS_LINE_MAX + 40];
    const char *tag = argc > 3 ? argv[3] : "-", *v, *pwd;
    int i, n;

    n = ose_envimport();
    if (argc > 1)
        sleep((unsigned)atoi(argv[1]));
    sprintf(msg, "PROCT %.20s ARGC=%d ENV=%d", tag, argc, n);
    term_put(msg);
    for (i = 4; i < argc; i++) {
        sprintf(msg, "PROCT %.20s W%d=[%.200s]", tag, i - 3, argv[i]);
        term_put(msg);
    }
    pwd = getenv("PWD");
    v = getenv("V");
    sprintf(msg, "PROCT %.20s PWD=[%.100s] V=[%.100s]", tag, pwd ? pwd : "(unset)", v ? v : "(unset)");
    term_put(msg);
    if (argc > 2 && strcmp(argv[2], "AUTH") == 0) {
        i = auth_begin();
        sprintf(msg, "PROCT %.20s AUTH RC=%d JSCBAUTH=%d", tag, i, auth_jscb());
        term_put(msg);
        sleep(120);
        return 0;
    }
    if (argc > 2 && strcmp(argv[2], "U42") == 0)
        __asm__("ABEND\t42" : : : "0", "1", "14", "15", "memory");
    if (argc > 2 && strcmp(argv[2], "S0C4") == 0)
        *(volatile int *)16 = 0;        /* key-0 storage: protection exception */
    return argc > 2 ? atoi(argv[2]) : 0;
}
