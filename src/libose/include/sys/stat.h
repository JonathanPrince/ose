/* sys/stat.h - OSE POSIX file layer. SINGLE-USER LAB ONLY (ADR 0009).
** OSE-102. Backed by UFSD's libufs (ADR 0010); see src/libose/osefs.c and
** docs/compatibility.md for what each field means here. */
#ifndef OSE_SYS_STAT_H
#define OSE_SYS_STAT_H
#include <sys/types.h>
#include <ose/fsconst.h>

struct stat {
    dev_t   st_dev;     /* always 0: libufs does not say which mount */
    ino_t   st_ino;     /* UFSD inode number (per mounted disk) */
    mode_t  st_mode;    /* S_IFDIR or S_IFREG, and the 9 permission bits UFSD keeps */
    nlink_t st_nlink;
    uid_t   st_uid;     /* always 0: UFSD keeps 8-character owner names, not numbers */
    gid_t   st_gid;     /* always 0: as st_uid */
    off_t   st_size;
    time_t  st_atime;   /* = st_mtime: UFSD keeps one time */
    time_t  st_mtime;   /* seconds since 1970 (UFSD's milliseconds / 1000) */
    time_t  st_ctime;   /* = st_mtime */
};

int stat(const char *path, struct stat *st);
int fstat(int fd, struct stat *st);
/* mode is not used: UFSD creates directories 0755 and files 0644
** (ufsd#fil.c:526, 820 at 1a63bf52); libufs's create_perm is never sent. */
int mkdir(const char *path, mode_t mode);

/* umask keeps and returns the mask, which changes nothing (UFSD ignores the
** creation mode). chmod and fchmod: -1 and ENOSYS (osestub.c). */
mode_t umask(mode_t mask);
int chmod(const char *path, mode_t mode);
int fchmod(int fd, mode_t mode);

#endif
