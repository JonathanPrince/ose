/* dirent.h - OSE POSIX file layer. SINGLE-USER LAB ONLY (ADR 0009).
** OSE-102. libc370 has no dirent.h (OSE-012 L-1). */
#ifndef OSE_DIRENT_H
#define OSE_DIRENT_H
#include <sys/types.h>
#include <ose/fsconst.h>

struct dirent {
    ino_t d_ino;
    char  d_name[OSE_NAME_MAX + 1];
};

typedef struct ose_dir DIR;

/* The whole directory is read at opendir() (libufs ufs_diropen), so
** entries removed or added afterwards do not change the listing. "." and
** ".." are returned first, then the names in sorted order. */
DIR           *opendir(const char *path);
struct dirent *readdir(DIR *dir);
int            closedir(DIR *dir);

#endif
