/* ABENDT - OSE-103 test module (single-user lab only; test library only,
** registered as /bin/abendt in the OMVST test build). Prints one line and
** ends with ABEND U0042, so the guest test can see that a module that
** ABENDs returns to the shell with a reported failure (card acceptance 3). */
#include "omvs.h"

int main(void)
{
    term_put("ABENDT START");
    __asm__("ABEND\t42" : : : "0", "1", "14", "15", "memory");
    return 0;
}
