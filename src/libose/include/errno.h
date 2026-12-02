/* errno.h - OSE additions to libc370's errno.h. SINGLE-USER LAB ONLY (ADR
** 0009). OSE-102.
**
** libc370 2.25.1 (fcde4e88) and 2.29.2 (70e450f5) define ENOSYS only inside
** "#if 0" (include/errno.h:46-53); the number Linux uses, 38, is ENOTSOCK
** there. Spec section 1 requires ENOSYS for unsupported calls, so OSE
** defines it here, in the gap 87-116 that libc370 leaves unused (no #define,
** strerror() has no text for it, no source stores it).
**
** PROVISIONAL ABI CHOICE (OSE-102, escalated to the human): the value 88 is
** OSE's own. If libc370 later defines ENOSYS, its value wins (#ifndef) and
** OSE binaries built with 88 must be rebuilt. The alternative considered is
** to return libc370's EOPNOTSUPP (45) instead. strerror(ENOSYS) gives
** "Unknown error" with libc370; ose_strerror() gives the right text. */
#ifndef OSE_ERRNO_H
#define OSE_ERRNO_H
#include_next <errno.h>

#ifndef ENOSYS
#define ENOSYS 88           /* Function not implemented (OSE) */
#endif

#endif
