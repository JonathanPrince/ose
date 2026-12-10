/* CTHREAD (foreign) - OSE-203 collision test module. SINGLE-USER LAB ONLY
** (ADR 0009). Test library only. A load module named CTHREAD whose entry is
** libc370's own thread driver (src/mvs/thread/@@cthrd.asm at fcde4e88),
** linked here as a separate module (ld370 --entry CTHREAD): a copy that is
** not the shell's. LDRCT LOADs it before the shell starts, so the shell's
** binding check must refuse every spawn (design §1, H-C3), and the H-C5
** calibration (gate bypassed once) must show this module's CDE.
** This file only makes autocall pull the driver from libc.a.
*/
extern int ctfgn_driver(void) asm("CTHREAD");

int ctfgn_ref(void)
{
    return (int)ctfgn_driver;
}
