/* errno.h - OSE additions to libc370's errno.h. SINGLE-USER LAB ONLY (ADR
** 0009). OSE-102.
**
** libc370 2.25.1 (fcde4e88) and 2.29.2 (70e450f5) define ENOSYS only inside
** "#if 0" (include/errno.h:46-53); the number Linux uses, 38, is ENOTSOCK
** there. Spec section 1 requires ENOSYS for unsupported calls, so OSE
** defines it.
**
** Value 134 (X'86'): the human's decision of 2026-12-02 (OSE-102 r1
** rework). It is z/OS UNIX System Services' ENOSYS, and libc370 leaves it
** unused: no #define between 132 and 149, strerror() covers 0-131 and
** 150-154 only, and no libc370 source stores it. libc370's other values are
** Linux-style, so OSE matches z/OS for this value only. If libc370 later
** defines ENOSYS, its value wins (#ifndef) and OSE binaries must be rebuilt.
** strerror(ENOSYS) gives "Unknown error" with libc370; ose_strerror() gives
** the right text. */
#ifndef OSE_ERRNO_H
#define OSE_ERRNO_H
#include_next <errno.h>

#ifndef ENOSYS
#define ENOSYS 134          /* Function not implemented (OSE; z/OS value) */
#endif

#endif
