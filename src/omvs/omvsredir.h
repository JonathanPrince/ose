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
    int (*isopen)(int fd);                      /* R212-5: 1 held, 0 not held, -1 unknown;
                                                ** from the layer's own table, no path lookup */
} RD_OPS;

#define RD_BACKUPS 10                       /* backup names tried: .ose0-.ose9 */
#define RD_BKMAX   264                      /* a 255-character path, ".oseN", NUL */

/* R212-1, R212-3: what a redirection holds at any moment, from the first
** file call of rd_open to the end of the target's close (rd_end), so that
** the cleanup after an ABEND anywhere in between (rd_abort) finds every
** descriptor and knows where the old content is. A descriptor is recorded
** as soon as its open returns and forgotten only after its close returned.
** active is set before rd_open's first file call and cleared only by a
** close of the target that returned (rd_end) or by an rd_abort that found
** nothing open: rd_active is the shell's "clean up" test.
** R212-6: opening is 1 while an open call has not returned. An ABEND then
** may leave a descriptor in the layer's table (libose fills its entry
** before it returns) or a handle below it that no table shows, so that
** descriptor cannot be accounted for: rd_abort never ends such a
** redirection and the shell ends fatally (decision S). */
#define RD_ST_NONE    0                     /* the target is untouched     */
#define RD_ST_BACKUP  1                     /* bk exists; the target is untouched */
#define RD_ST_REWRITE 2                     /* the target may be truncated; the old content is in bk */
#define RD_ST_UNLINK  3                     /* bk is being removed (target complete) */
typedef struct {
    int  fd;                                /* the target, or -1           */
    int  b;                                 /* the backup being written, or -1 */
    int  in;                                /* the file being read, or -1  */
    int  active;                            /* a redirection is between rd_open and its end */
    int  stage;                             /* RD_ST_*                     */
    char bk[RD_BKMAX];                      /* the backup's name, or ""    */
    int  chk[3];                            /* rd_abort: descriptors it closed, to verify */
    int  nchk;
    int  opening;                           /* R212-6: an open has not returned */
    int  nleft;                             /* rd_abort: listed ones not proven closed, -1 not checked */
} RD_STATE;

void rd_init(RD_STATE *st);
int  rd_held(const RD_STATE *st);           /* 1 if a descriptor is recorded */
int  rd_active(const RD_STATE *st);         /* 1 until rd_end or a complete rd_abort */

/* R212-5: RD_OPS.isopen's answer from isatty(fd)'s result and errno, which
** libose takes from its own descriptor table only (no path lookup, unlike
** fstat): ENOTTY a UFS file it holds (1), EBADF one it does not (0);
** anything else unknown (-1). */
int  rd_tty_held(int tty, int err);

/* rd_open results */
#define RD_OK       0   /* st->fd open for writing (">>": at the end)      */
#define RD_EOPEN    1   /* not opened; the file is unchanged; *e           */
#define RD_EBACKUP  2   /* ">>": no backup could be made; file unchanged; *e */
#define RD_EREWRITE 3   /* ">>": the old content is not fully back; it is in st->bk; *e */
#define RD_EUNLINK  4   /* ">>": st->fd good, but the backup st->bk is left over; *e */

/* Open path for a redirection: append 0 for ">", 1 for ">>". st must be
** rd_init'ed. On return no descriptor but st->fd is held; st->bk names a
** backup that is left over (RD_EREWRITE, RD_EUNLINK), else "". *e: the errno
** value of a failure. st->active is 1 on every return: after a failure the
** caller reports and calls rd_init; after RD_OK/RD_EUNLINK, rd_end. */
int rd_open(const RD_OPS *o, RD_STATE *st, const char *path, int append, int *e);

/* Close the target. st->fd stays recorded until the close returned; then
** the redirection is over (st->active 0). 0, or a negative errno. */
int rd_end(const RD_OPS *o, RD_STATE *st);

/* After an ABEND while st->active (in rd_open, the built-in or rd_end):
** close every recorded descriptor (moved to a check list first), close
** again any listed one that isopen does not show closed, remove a backup
** made while the target was untouched, drop a backup name whose file does
** not exist. Then check each listed descriptor with isopen (st->nleft: those
** not proven closed, held or unknown). Returns st->nleft, plus 1 if an open
** was interrupted (st->opening, R212-6: its descriptor is unknown and stays
** so); 0 also ends the redirection (st->active 0; stage and bk stay for the
** report until rd_init).
** Afterwards: st->stage RD_ST_REWRITE means the old content is in st->bk
** (the target may be truncated); any other stage with a non-empty st->bk
** means that backup is left over and the target is complete. Called
** again after an ABEND in a close, it closes only what is left and checks
** every descriptor it closed in either call. */
int rd_abort(const RD_OPS *o, RD_STATE *st, int *closed);

#endif
