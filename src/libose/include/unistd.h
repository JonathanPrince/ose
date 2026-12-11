/* unistd.h - OSE POSIX file layer additions. SINGLE-USER LAB ONLY (ADR
** 0009). OSE-102.
**
** libc370's own <unistd.h> declares only sleep() and usleep() (OSE-012
** L-1). This header is found first on the include path (-I src/libose/include)
** and pulls libc370's in with #include_next, then adds the file calls. */
#ifndef OSE_UNISTD_H
#define OSE_UNISTD_H
#include_next <unistd.h>
#include <sys/types.h>

#ifndef SEEK_SET
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#endif

int     close(int fd);
ssize_t read(int fd, void *buf, size_t n);
ssize_t write(int fd, const void *buf, size_t n);
off_t   lseek(int fd, off_t offset, int whence);
int     rmdir(const char *path);
int     unlink(const char *path);
char   *getcwd(char *buf, size_t size);    /* buf must not be NULL */
int     chdir(const char *path);
int     fsync(int fd);                      /* 0: writes are synchronous */
int     isatty(int fd);                     /* 0: ENOTTY on a UFS file or a pipe, EBADF otherwise */
/* OSE-204: fds[0] the read end, fds[1] the write end of a 4096-byte pipe
** in this program (osepfd.c); 0, or -1 with EMFILE or ENOMEM. */
int     pipe(int fds[2]);

/* Declared, not supported: -1 and errno ENOSYS (osestub.c, review R102-2) */
#define F_OK 0
#define X_OK 1
#define W_OK 2
#define R_OK 4
int     dup(int fd);
int     dup2(int fd, int fd2);
int     ftruncate(int fd, off_t len);
int     access(const char *path, int mode);
int     chown(const char *path, uid_t uid, gid_t gid);
int     link(const char *from, const char *to);
int     symlink(const char *from, const char *to);
ssize_t readlink(const char *path, char *buf, size_t n);

#endif
