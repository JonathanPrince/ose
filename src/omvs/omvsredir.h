/* omvsredir.h - the redirection target's open (OSE-212, omvsredir.c).
** SINGLE-USER LAB ONLY (ADR 0009). No MVS dependency. */
#ifndef OMVSREDIR_H
#define OMVSREDIR_H

/* open modes for RD_OPS.open */
#define RD_READ   0                         /* read                        */
#define RD_TRUNC  1                         /* write: create or truncate   */
#define RD_EXCL   2                         /* write: create, fail if it exists */

/* RD_OPS.kind results */
#define RD_KIND_NONE 0                      /* does not exist              */
#define RD_KIND_FILE 1
#define RD_KIND_DIR  2

/* Every call returns a negative errno value on failure. */
typedef struct {
    int (*kind)(const char *path, long *size);  /* RD_KIND_*; size if a file */
    int (*open)(const char *path, int mode);    /* descriptor                */
    int (*read)(int fd, char *buf, int n);      /* bytes, 0 at the end       */
    int (*write)(int fd, const char *buf, int n); /* bytes written           */
    int (*close)(int fd);
    int (*unlink)(const char *path);
} RD_OPS;

#define RD_BACKUPS 10                       /* backup names tried: .ose0-.ose9 */

/* rd_open results */
#define RD_OK       0   /* *fd open for writing (">>": at the end)         */
#define RD_EOPEN    1   /* not opened; the file is unchanged; *e           */
#define RD_EBACKUP  2   /* ">>": no backup could be made; file unchanged; *e */
#define RD_EREWRITE 3   /* ">>": the old content is not fully back; it is in bk; *e */
#define RD_EUNLINK  4   /* ">>": *fd good, but the backup bk is left over; *e */

/* Open path for a redirection: append 0 for ">", 1 for ">>". bk (bksz
** bytes) receives the backup's name when one is left over (RD_EREWRITE,
** RD_EUNLINK), else "". *e: the errno value of a failure. */
int rd_open(const RD_OPS *o, const char *path, int append, char *bk, unsigned bksz, int *fd, int *e);

#endif
