/* osestub.c - OSE POSIX file layer: calls it declares but cannot support.
** SINGLE-USER LAB ONLY (ADR 0009). OSE-102 (review R102-2).
**
** Spec section 1 and the OSE-102 card: unsupported calls return ENOSYS. So
** each call below exists, links, and fails with -1 (NULL for fdopen) and
** errno ENOSYS, instead of failing to compile or link. UFSD 1.5.2 has no
** rename, link, chmod, chown, utime, truncate or access (OSE-005 U-8); the
** layer has no descriptor sharing (dup), no pipes, and no bridge between
** libc370 FILE streams and its descriptors (fdopen, fileno).
**
** umask is not a stub: POSIX defines no error for it. It keeps the mask and
** returns the previous one, but the mask changes nothing, because UFSD
** ignores the creation mode (files 0644, directories 0755).
*/
#include <errno.h>
#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <utime.h>
#include <sys/stat.h>

static mode_t g_umask = 022;

static int nosys(void)
{
    errno = ENOSYS;
    return -1;
}

int dup(int fd) { (void)fd; return nosys(); }
int dup2(int fd, int fd2) { (void)fd; (void)fd2; return nosys(); }
int pipe(int fds[2]) { (void)fds; return nosys(); }
int ftruncate(int fd, off_t len) { (void)fd; (void)len; return nosys(); }
int access(const char *path, int mode) { (void)path; (void)mode; return nosys(); }
int chown(const char *path, uid_t uid, gid_t gid) { (void)path; (void)uid; (void)gid; return nosys(); }
int link(const char *from, const char *to) { (void)from; (void)to; return nosys(); }
int symlink(const char *from, const char *to) { (void)from; (void)to; return nosys(); }
ssize_t readlink(const char *path, char *buf, size_t n) { (void)path; (void)buf; (void)n; return nosys(); }
int chmod(const char *path, mode_t mode) { (void)path; (void)mode; return nosys(); }
int fchmod(int fd, mode_t mode) { (void)fd; (void)mode; return nosys(); }
int utime(const char *path, const struct utimbuf *t) { (void)path; (void)t; return nosys(); }
int fileno(FILE *fp) { (void)fp; return nosys(); }

FILE *fdopen(int fd, const char *mode)
{
    (void)fd;
    (void)mode;
    errno = ENOSYS;
    return 0;
}

mode_t umask(mode_t mask)
{
    mode_t old = g_umask;

    g_umask = mask & 0777;
    return old;
}
