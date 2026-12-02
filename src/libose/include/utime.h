/* utime.h - OSE POSIX file layer. SINGLE-USER LAB ONLY (ADR 0009). OSE-102.
** UFSD keeps one time per file and has no request to set it: utime() is
** declared so that programs compile, and fails with -1 and ENOSYS. */
#ifndef OSE_UTIME_H
#define OSE_UTIME_H
#include <sys/types.h>

struct utimbuf {
    time_t actime;
    time_t modtime;
};

int utime(const char *path, const struct utimbuf *t);

#endif
