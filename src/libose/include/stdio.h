/* stdio.h - OSE additions to libc370's stdio.h. SINGLE-USER LAB ONLY (ADR
** 0009). OSE-102 (review R102-2).
**
** libc370's FILE streams and the layer's descriptors are separate: there is
** no bridge between them yet. fdopen() and fileno() are declared so that
** programs compile, and fail with ENOSYS (NULL / -1). */
#ifndef OSE_STDIO_H
#define OSE_STDIO_H
#include_next <stdio.h>

FILE *fdopen(int fd, const char *mode);
int   fileno(FILE *fp);

#endif
