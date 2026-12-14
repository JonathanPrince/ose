/* LDRCT - OSE-203 collision setup. SINGLE-USER LAB ONLY (ADR 0009). Test
** library only. CALLed from the OSE library: LOADs the foreign CTHREAD
** module from that library by name (it stays in this task's job pack area),
** then LOADs OMVST and calls it, so OMVST starts with a CTHREAD already in
** the job pack area (design §1 collision test). When OMVST returns, both
** are DELETEd. OSE-210: OMVST gets the operand LINEMODE (the OSE-203
** driver drives a line-mode shell; without it the shell enters full screen).
**   LDRCT ENTER  LOAD CTHREAD rc/epa, then the shell runs
**   LDRCT LEAVE  rc of OMVST, DELETE results
*/
#include <stdio.h>
#include <string.h>
#include <mvs/link.h>
#include "omvs.h"

static struct {
    unsigned short len;
    char text[8];
} g_parm;

int main(void)
{
    char msg[120];
    unsigned code = 0, code2 = 0;
    void *dcb = ext_library_dcb(), *ct, *sh;
    unsigned plist[1];
    int rc = -1;

    ct = ext_load("CTHREAD", dcb, &code);
    sprintf(msg, "LDRCT ENTER CTHREAD EPA=%06X CODE=%03X", (unsigned)ct & 0xFFFFFFU, code & 0xFFFU);
    term_put(msg);
    if (!ct)
        return 8;
    sh = ext_load("OMVST", dcb, &code2);
    if (sh) {
        memcpy(g_parm.text, "LINEMODE", 8);
        g_parm.len = 8;
        plist[0] = (unsigned)&g_parm | 0x80000000U;
        rc = __call(sh, plist);
    }
    sprintf(msg, "LDRCT LEAVE OMVST=%06X RC=%d DELSH=%d DELCT=%d", (unsigned)sh & 0xFFFFFFU, rc,
            sh ? __delete("OMVST") : -1, __delete("CTHREAD"));
    term_put(msg);
    return 0;
}
