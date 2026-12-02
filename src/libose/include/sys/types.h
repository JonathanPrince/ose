/* sys/types.h - OSE POSIX file layer types. SINGLE-USER LAB ONLY (ADR
** 0009). OSE-102. libc370 has no sys/types.h (OSE-012 L-1). */
#ifndef OSE_SYS_TYPES_H
#define OSE_SYS_TYPES_H
#include <stddef.h>                 /* size_t */
#include <time.h>                   /* time_t */

typedef long            off_t;      /* 32-bit: UFSD files are at most about 4 MB */
typedef int             ssize_t;
typedef unsigned int    mode_t;
typedef unsigned int    ino_t;
typedef unsigned int    nlink_t;
typedef unsigned int    dev_t;
typedef unsigned int    uid_t;
typedef unsigned int    gid_t;

#endif
