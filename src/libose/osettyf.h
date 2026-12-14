/* osettyf.h - OSE-210: the TTY descriptors of the OSE POSIX file layer,
** used when the shell runs in full-screen mode. SINGLE-USER LAB ONLY
** (ADR 0009, ADR 0013, ADR 0014).
**
** Design: docs/research/2026-12-12-omvs-full-screen-design.md §7 "libose"
** (phase 1 VERIFIED r3; phase 2 approved 2026-12-13). Pure C, host-tested
** (tests/host/c-libose/test_osettyf.c); the MVS operations are osepipw.c's.
**
** A descriptor 0-2 is a TTY descriptor when the descriptor map (word 3 of
** the parameter list, src/ipc/osepipe.h) has eye OSEFDM03 and the entry is
** OSE_FDK_TTY; all TTY entries of one child name its one attachment
** (src/ipc/osetty.h).
**   - fd 0 (the foreground job's input reader only): one record per line
**     from the session object's slot. The screen owner already applied
**     escape conversion and OSE-208's D1 rule, so a record is the bytes
**     (with X'15' unless suppressed) and the flags CTRLD and NONL. Delivery
**     is OSE-208's (osetfd.h): bytes across as many reads as needed; with
**     CTRLD the read that reaches the end returns them without a newline,
**     or 0 if there were none (end of file, not sticky); then, unless NONL,
**     a newline is kept and returned by the next read without the slot. A
**     record with no bytes and no CTRLD delivers nothing.
**   - fds 1 and 2 share the child's ring, in program order; the ring's
**     write end is closed when the last of them is closed (the child's
**     cleanup closes it otherwise, prspawn.c do_pclose).
**   - EINTR once per interrupt, EIO after hangup (and, for read, after the
**     generation ended), checked before any byte (osetty.h ott_check).
** isatty 1, fstat S_IFCHR, lseek ESPIPE (osefs.c). Not thread-safe: one
** task uses the layer at a time, as for osefs.c.
*/
#ifndef OSE_OSETTYF_H
#define OSE_OSETTYF_H

#include "../ipc/osetty.h"

typedef struct {
    const void    *(*map)(void);        /* word 3, or 0                    */
    const OSP_OPS *ops;
} OTTF_ENV;

void ottf_env(const OTTF_ENV *e);
int  ottf_is(int fd);                   /* 1: fd (0-2) is an open TTY fd   */
long ottf_read(int fd, void *buf, unsigned long n);          /* or -errno */
long ottf_write(int fd, const void *buf, unsigned long n);   /* or -errno */
int  ottf_close(int fd);                                      /* 0 or errno */
void ottf_reset(void);                  /* host tests only                 */

#endif
