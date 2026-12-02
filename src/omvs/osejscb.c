/* osejscb.c - OSE-101 probe: report this job step's JSCBAUTH bit.
** SINGLE-USER LAB ONLY. Test program; unauthorized; fetch only.
**
** CALLed from TSO after OMVS has ended, to see what the shell left behind
** (card acceptance 2a). JSCBAUTH belongs to the job step, so a program
** CALLed later in the same TSO session reads the same bit. Prints one line:
**   OSEJSCB JSCBAUTH=n TESTAUTH=rc
** It never changes the bit, and its exit code is the bit (0 or 1).
*/
#include <stdio.h>
#include "omvs.h"

int main(void)
{
    char msg[64];
    int bit = auth_jscb();

    sprintf(msg, "OSEJSCB JSCBAUTH=%d TESTAUTH=%d", bit, auth_testauth());
    term_put(msg);
    return bit;
}
