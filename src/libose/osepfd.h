/* osepfd.h - OSE-204: the pipe descriptors of the OSE POSIX file layer.
** SINGLE-USER LAB ONLY (ADR 0009, ADR 0013).
**
** Pure C (host-tested, tests/host/c-ipc/test_osepipe.c); the MVS hooks are
** installed by osefs.c. Descriptors:
**   - 0-2: the ends a child inherits through the descriptor map, word 3 of
**     its parameter list (src/ipc/osepipe.h), taken on first use;
**   - OSE_FD_FIRST and up: the two ends of each pipe() of this program,
**     sharing the number space with osefs.c's files (busy() below).
** The terminator (design §4, reviews R204-4, R204-6, R204-9): before the
** first pipe end enters the table, reg(opfd_term) is called (atexit on
** MVS). The latch is set only when it returned 0. If it fails, nothing is
** allocated or entered: pipe() fails with ENOMEM, the inherited ends are
** not taken (0-2 stay EBADF here), and the next pipe use tries again.
** opfd_term closes every end in the table and frees each pipe() object
** whose two ends are then closed.
** OSE-208 (design §5, D2 (a)): a NULL fd 0 (map kind OSE_FDK_NULL, a
** background child) is entered here too, without the terminator (it needs
** none): read returns 0, write EBADF, close frees it, size 0. */
#ifndef OSE_OSEPFD_H
#define OSE_OSEPFD_H

#include <ose/fsconst.h>
#include "../ipc/osepipe.h"

#define OPFD_FDS (OSE_FD_FIRST + OSE_OPEN_MAX)

typedef struct {
    int         (*reg)(void (*fn)(void));       /* atexit                  */
    const void *(*map)(void);                   /* word 3, or 0            */
    void       *(*alloc)(unsigned long n);
    void        (*release)(void *p);
    const OSP_OPS *ops;
} OPFD_ENV;

void opfd_env(const OPFD_ENV *e);
/* OSE_FDK_PIPER, OSE_FDK_PIPEW, OSE_FDK_NULL (fd 0 only), or 0 if fd is
** none of them. For 0-2 the inherited ends are taken first, if not yet
** (see above). */
int  opfd_kind(int fd);
long opfd_read(int fd, void *buf, unsigned long n);          /* or -errno */
long opfd_write(int fd, const void *buf, unsigned long n);   /* or -errno */
int  opfd_close(int fd);                                      /* 0 or errno */
#ifdef OSE_PFD_SEAM
/* Test programs only (PIPEW/PIPER, host tests): called by opfd_close after
** the closed flag is set and before the peer is woken (R204-10). */
extern void (*opfd_seam)(void);
#endif
/* fds[0] read end, fds[1] write end: 0, EMFILE, ENOMEM. busy(fd) is 1 for
** a descriptor number osefs.c uses for a file. */
int  opfd_pipe(int fds[2], int (*busy)(int fd));
unsigned opfd_size(int fd);                     /* bytes in the pipe       */
void opfd_term(void);
int  opfd_latch(void);                          /* 1 once reg() returned 0 */
void opfd_reset(void);                          /* host tests only         */

#endif
