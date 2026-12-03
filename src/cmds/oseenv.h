/* oseenv.h - the environment block the OMVS shell passes to an external
** command (OSE-104 acceptance 4). SINGLE-USER LAB ONLY (ADR 0009).
**
** How it travels: the shell calls a command with R1 -> a two-word list,
**   word 1  A(PARM)            halfword length + text, as for a batch PARM
**   word 2  A(block) + X'80'   this block; the X'80' ends the list
** libc370's __start() keeps the words of that list in grt->grtptrs (up to
** the X'80' word, libc370 2.25.1 src/mvs/crt/@@start.c), and gives main()
** argv from word 1 as before. A command that wants the environment calls
** ose_envimport() first; it copies every variable into the command's own
** libc370 environment with setenv(). A command that does not call it sees
** only its own (SYSENV) environment, as before.
**
** The block is built afresh for each command from the shell's table
** (src/omvs/omvsenv.c). The command gets copies: setenv() in the command,
** or even a store into the block, does not change the shell's variables.
**
** Layout: eye "OSEENV01" (8 bytes, no NUL), unsigned len (bytes of the
** whole block, header included), unsigned count, then count strings
** "NAME=value" each ended by X'00'. Everything inside len.
*/
#ifndef OSE_OSEENV_H
#define OSE_OSEENV_H

#define OSE_ENVBLK_EYE     "OSEENV01"
#define OSE_ENVBLK_HDR     16
#define OSE_ENVBLK_MAX     8192        /* bytes, header included */
#define OSE_ENVBLK_COUNT   64          /* variables at most      */
#define OSE_ENV_NAME_MAX   32          /* characters of a name   */

typedef int (*ose_envfn)(const char *name, const char *value, void *ctx);

/* Check a block and call fn for each variable, in order. Returns the
** number of variables, or -1 if the block is not a valid OSE block (then
** fn has not been called). Pure C: no MVS dependency (oseenvw.c). */
int ose_envwalk(const void *blk, unsigned maxlen, ose_envfn fn, void *ctx);

/* In a command started by the shell: copy the shell's variables into this
** program's environment (setenv). Returns how many, 0 if the program was
** not started with a block, -1 if setenv failed (oseenv.c, MVS only). */
int ose_envimport(void);

/* The block this program was called with (word 2 of its R1 list), or 0
** when the list had one word (MVS only). Not checked: see ose_envwalk. */
const void *ose_envblock(void);

#endif
