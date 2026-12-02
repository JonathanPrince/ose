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

#endif
