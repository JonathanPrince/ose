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
    int (*isopen)(int fd);                      /* 1 if the layer still holds fd */
} RD_OPS;

#define RD_BACKUPS 10                       /* backup names tried: .ose0-.ose9 */
#define RD_BKMAX   264                      /* a 255-character path, ".oseN", NUL */

/* R212-1: what rd_open holds at any moment, so that the cleanup after an
** ABEND inside it (rd_abort) finds every descriptor it opened and knows
** where the old content is. A descriptor is recorded as soon as its open
** returns and forgotten only after its close returned. */
#define RD_ST_NONE    0                     /* the target is untouched     */
#define RD_ST_BACKUP  1                     /* bk exists; the target is untouched */
#define RD_ST_REWRITE 2                     /* the target may be truncated; the old content is in bk */
#define RD_ST_UNLINK  3                     /* bk is being removed (target complete) */
typedef struct {
    int  fd;                                /* the target, or -1           */
    int  b;                                 /* the backup being written, or -1 */
    int  in;                                /* the file being read, or -1  */
    int  stage;                             /* RD_ST_*                     */
    char bk[RD_BKMAX];                      /* the backup's name, or ""    */
    int  chk[3];                            /* rd_abort: descriptors it closed, to verify */
    int  nchk;
} RD_STATE;

void rd_init(RD_STATE *st);
int  rd_held(const RD_STATE *st);           /* 1 if a descriptor is recorded */

/* rd_open results */
#define RD_OK       0   /* st->fd open for writing (">>": at the end)      */
#define RD_EOPEN    1   /* not opened; the file is unchanged; *e           */
#define RD_EBACKUP  2   /* ">>": no backup could be made; file unchanged; *e */
#define RD_EREWRITE 3   /* ">>": the old content is not fully back; it is in st->bk; *e */
#define RD_EUNLINK  4   /* ">>": st->fd good, but the backup st->bk is left over; *e */

/* Open path for a redirection: append 0 for ">", 1 for ">>". st must be
** rd_init'ed. On return no descriptor but st->fd is held; st->bk names a
** backup that is left over (RD_EREWRITE, RD_EUNLINK), else "". *e: the errno
** value of a failure. */
int rd_open(const RD_OPS *o, RD_STATE *st, const char *path, int append, int *e);

/* After an ABEND inside rd_open (or in the built-in): close every recorded
** descriptor, each forgotten before its close so that an ABEND in the close
** cannot repeat it; remove a backup made while the target was untouched.
** Then check each with isopen. Returns the number still held by the layer.
** Afterwards: st->stage RD_ST_REWRITE means the old content is in st->bk
** (the target may be truncated); any other stage with a non-empty st->bk
** means that backup is left over and the target is complete. Called
** again after an ABEND in a close, it closes only what is left and checks
** every descriptor it closed in either call. */
int rd_abort(const RD_OPS *o, RD_STATE *st, int *closed);

#endif
