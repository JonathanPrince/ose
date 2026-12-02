/* fcntl.h - OSE POSIX file layer. SINGLE-USER LAB ONLY (ADR 0009).
** OSE-102. libc370 has no fcntl.h (OSE-012 L-1). */
#ifndef OSE_FCNTL_H
#define OSE_FCNTL_H
#include <sys/types.h>
#include <ose/fsconst.h>

/* open(path, flags) or open(path, flags, mode); mode is not used. */
int open(const char *path, int flags, ...);

#endif
