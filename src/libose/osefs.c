/* osefs.c - OSE POSIX file layer over UFSD's libufs. SINGLE-USER LAB ONLY
** (ADR 0009, ADR 0010). OSE-102.
**
** open close read write lseek stat fstat mkdir rmdir unlink opendir
** readdir closedir getcwd chdir, mapped onto one libufs session per
** program (ufsd 1.5.2, 1a63bf52). Errors set errno with libc370's names
** (osemap.c); every call returns -1 (NULL for opendir/getcwd) on error.
**
** The caller must be APF-authorized while it calls in (libufs requires it,
** OSE-005 U-1.4): the OSE-101 shell sets JSCBAUTH through RAKF SVC 244
** around these calls; a test program uses clib_apf_setup(). This layer
** contains no authorized code. Unauthorized, the first call fails with
** EPERM and no session is opened.
**
** Session: opened on first use (ufsnew), closed by ose_fs_term(), which is
** also registered with atexit(). A program that ABENDs leaves its session
** in UFSD until the operator prunes it or UFSD restarts (OSE-006 T008,
** gaps G-4/G-14); this layer cannot change that.
**
** What libufs cannot do, and what the layer does instead:
** - open: libufs opens for read, or for write from offset 0 (creating or
**   truncating). O_RDWR and O_APPEND give ENOSYS, and so does O_WRONLY
**   without O_TRUNC on a non-empty file, so no file is truncated silently
**   (ose_open_plan). open() stats the path first; between that stat and the
**   open another client could create the file (single-user lab: accepted).
** - lseek: UFSD has no seek (libufs ufs_fseek always -1). On a read
**   descriptor the layer reads forward to the target, or reopens the file
**   and reads forward when the target is behind; a target past the end
**   reads 0 bytes. On a write descriptor only a seek to the current
**   position succeeds; any other gives ENOSYS.
** - paths: UFSD does not interpret "." or ".." (OSE-005 U-8), so the layer
**   resolves every path against its own cwd (osemap.c) and sends UFSD
**   absolute paths only. A missing intermediate component that is a file
**   gives ENOTDIR (UFSD says NOFILE; the layer checks the ancestors).
** - create under a file: UFSD would add a directory entry to the regular
**   file (UFSD defect, see parent_is_dir()); mkdir() and a creating open()
**   check that the parent is a directory first (ENOTDIR).
** - stat: st_uid/st_gid 0 (UFSD keeps names), st_dev 0, one time for all
**   three; mode as UFSD reports it (files 0644, directories 0755).
** - descriptors 0-2 are not UFS files: every call on them gives EBADF,
**   unless the program was started with pipe ends for them (OSE-204) or
**   with the terminal (OSE-208, below).
** Pipes (OSE-204, osepfd.c, src/ipc/osepipe.c): read, write, close, isatty,
** lseek and fstat on a pipe end, and pipe(), never open a UFSD session, so
** an unauthorized program can use them. lseek gives ESPIPE, isatty 0 with
** ENOTTY, fstat S_IFIFO and the bytes in the pipe.
** Terminal (OSE-208, osetfd.c; design docs/research/2026-12-12-libose-
** terminal-descriptors-design.md): a descriptor 0-2 whose entry in a valid
** descriptor map is TERM reads TGET lines (fd 0) or writes TPUT lines
** (fds 1-2); isatty 1, fstat S_IFCHR, lseek ESPIPE. Only the shell builds
** a map; with none (batch, a direct CALL) 0-2 stay EBADF. A NULL fd 0 (a
** background child, osepfd.c) reads 0 at once; isatty 0 with ENOTTY,
** fstat S_IFCHR (as /dev/null). The pipe layer is asked first.
** TTY (OSE-210, osettyf.c; design docs/research/2026-12-12-omvs-full-
** screen-design.md §7): under the full-screen shell a descriptor 0-2 whose
** entry is TTY reads records from the session's input slot (fd 0) or
** writes into the child's output ring (fds 1-2); isatty 1, fstat
** S_IFCHR, lseek ESPIPE. Asked after the pipe and terminal layers.
** Not thread-safe: one task uses the layer at a time.
*/
#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <mvs/apf.h>
#include <mvs/crt.h>
#include <ext/array.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <sys/stat.h>
#include <ose/fs.h>
#include "libufs.h"
#include "osemap.h"
#include "osepfd.h"
#include "osetfd.h"
#include "osettyf.h"

typedef struct {
    UFSFILE *fp;                    /* NULL: slot free */
    int      write;                 /* opened with libufs "w" */
    int      broken;                /* a reopen for lseek failed: EIO */
    long     pos;                   /* the layer's offset */
    char     path[OSE_PATH_MAX + 1];
} OFILE;

struct ose_dir {
    char          eye[8];           /* "OSEDIR  " */
    UFSDDESC     *d;
    struct dirent ent;
};

static UFS  *g_ufs;
static int   g_atexit;
static char  g_cwd[OSE_PATH_MAX + 1] = "/";
static OFILE g_files[OSE_OPEN_MAX];
static char  g_skip[4096];

static int fail(int e)
{
    errno = e;
    return -1;
}

/* ---------------------------------------------------------------- pipes */

/* The descriptor map: word 3 of the R1 list this program was called with
** (libc370 keeps the words in grt->grtptrs, src/cmds/oseenv.c), or 0. */
static const void *pipe_map(void)
{
    CLIBGRT *grt = __grtget();

    if (!grt || !grt->grtptrs || arraycount(&grt->grtptrs) < 3)
        return 0;
    return arrayget(&grt->grtptrs, 3);
}

static void *pipe_alloc(unsigned long n)
{
    return malloc(n);
}

static void pipe_release(void *p)
{
    free(p);
}

static OPFD_ENV g_penv;
static OTFD_ENV g_tenv;
static OTTF_ENV g_yenv;

/* Install the MVS hooks once; then fd's pipe kind (osepfd.h), 0 if none. */
static int pipe_kind(int fd)
{
    if (!g_penv.ops) {
        g_penv.reg = atexit;
        g_penv.map = pipe_map;
        g_penv.alloc = pipe_alloc;
        g_penv.release = pipe_release;
        g_penv.ops = osp_mvsops();
        opfd_env(&g_penv);
        g_tenv.reg = atexit;            /* OSE-208: the terminal layer */
        g_tenv.map = pipe_map;
        otfd_mvsops(&g_tenv);
        otfd_env(&g_tenv);
        g_yenv.map = pipe_map;          /* OSE-210: the TTY layer */
        g_yenv.ops = osp_mvsops();
        ottf_env(&g_yenv);
    }
    return opfd_kind(fd);
}

/* OSE-208: 1 if fd is a terminal descriptor (asked after pipe_kind). */
static int term_fd(int fd)
{
    pipe_kind(-1);                      /* hooks only */
    return otfd_is(fd);
}

/* OSE-210: 1 if fd is a TTY descriptor (asked after term_fd). */
static int tty_fd(int fd)
{
    pipe_kind(-1);                      /* hooks only */
    return ottf_is(fd);
}

/* 1 if fd is a UFS file of this layer (pipe() must not take it). */
static int file_busy(int fd)
{
    return g_files[fd - OSE_FD_FIRST].fp != 0 || g_files[fd - OSE_FD_FIRST].broken;
}

static ssize_t pipe_rc(long r)
{
    return r < 0 ? (ssize_t)fail((int)-r) : (ssize_t)r;
}

int pipe(int fds[2])
{
    int e;

    if (!fds)
        return fail(EINVAL);
    pipe_kind(-1);                  /* hooks only */
    e = opfd_pipe(fds, file_busy);
    return e ? fail(e) : 0;
}

/* Open the session on first use; 0 or an errno value. */
static int session(void)
{
    if (g_ufs)
        return 0;
    if (!__isauth())
        return EPERM;
    g_ufs = ufsnew();
    if (!g_ufs)
        return EIO;
    if (!g_atexit) {
        atexit(ose_fs_term);
        g_atexit = 1;
    }
    return 0;
}

int ose_fs_active(void)
{
    return g_ufs != 0;
}

void ose_fs_term(void)
{
    int i;

    for (i = 0; i < OSE_OPEN_MAX; i++)
        if (g_files[i].fp)
            ufs_fclose(&g_files[i].fp);
    memset(g_files, 0, sizeof g_files);
    if (g_ufs)
        ufsfree(&g_ufs);
    g_ufs = 0;
    strcpy(g_cwd, "/");
}

static OFILE *ofile(int fd)
{
    if (fd < OSE_FD_FIRST || fd >= OSE_FD_FIRST + OSE_OPEN_MAX)
        return 0;
    if (!g_files[fd - OSE_FD_FIRST].fp && !g_files[fd - OSE_FD_FIRST].broken)
        return 0;
    return &g_files[fd - OSE_FD_FIRST];
}

static int lookup(const char *abs, UFSDLIST *st);

/* ose_dircheck for "name/..": name must exist and be a directory. */
static int dotdot_check(const char *prefix, void *ctx)
{
    UFSDLIST st;
    int e;

    (void)ctx;
    e = lookup(prefix, &st);
    if (e)
        return e;
    return st.attr[0] == 'd' ? 0 : ENOTDIR;
}

/* Open the session and resolve path into abs; 0 or an errno value. The
** session comes first: resolving "name/.." asks UFSD about name. */
static int prepare(const char *path, char *abs, int *must_dir)
{
    int e = session();

    if (e)
        return e;
    return ose_resolve_chk(g_cwd, path, abs, OSE_PATH_MAX + 1, must_dir, dotdot_check, 0);
}

/* After UFSD said NOFILE for abs: ENOTDIR if the nearest existing ancestor
** is not a directory, else ENOENT. */
static int nofile_errno(const char *abs)
{
    char  up[OSE_PATH_MAX + 1];
    char *slash;
    UFSDLIST st;

    strcpy(up, abs);
    while ((slash = strrchr(up, '/')) != 0 && slash != up) {
        *slash = '\0';
        if (ufs_stat(g_ufs, up, &st) == UFSD_RC_OK)
            return st.attr[0] == 'd' ? ENOENT : ENOTDIR;
    }
    return ENOENT;
}

static int rc_errno(int rc, const char *abs)
{
    if (rc == UFSD_RC_NOFILE && abs)
        return nofile_errno(abs);
    return ose_map_rc(rc);
}

/* ufs_stat of abs: 0 (found), or an errno value */
static int lookup(const char *abs, UFSDLIST *st)
{
    int rc = ufs_stat(g_ufs, abs, st);

    return rc == UFSD_RC_OK ? 0 : rc_errno(rc, abs);
}

/* Before anything that creates abs: its parent must exist and be a
** directory; 0 or ENOENT/ENOTDIR. UFSD does not check this: asked to
** create "file/x" it adds a directory entry to the regular file "file"
** (ufsd#fil.c do_mkdir and do_fopen do not check the parent's type;
** ufsd#dir.c ufsd_dir_add treats the file's blocks as directory blocks).
** OSE-102 guest run 1 saw mkdir("f1/x") succeed. */
static int parent_is_dir(const char *abs)
{
    char up[OSE_PATH_MAX + 1];
    char *slash;
    UFSDLIST st;
    int e;

    strcpy(up, abs);
    slash = strrchr(up, '/');
    if (!slash || slash == up)
        return 0;                   /* parent is "/" */
    *slash = '\0';
    e = lookup(up, &st);
    if (e)
        return e;
    return st.attr[0] == 'd' ? 0 : ENOTDIR;
}

/* ---------------------------------------------------------------- files */

int open(const char *path, int flags, ...)
{
    char abs[OSE_PATH_MAX + 1];
    UFSDLIST st;
    int must_dir, e, exists, isdir, wr, i;
    UFSFILE *fp;

    e = prepare(path, abs, &must_dir);
    if (e)
        return fail(e);
    e = lookup(abs, &st);
    if (e && e != ENOENT)
        return fail(e);
    exists = e == 0;
    isdir = exists && st.attr[0] == 'd';
    if (must_dir && exists && !isdir)
        return fail(ENOTDIR);
    /* "new/": a trailing slash never names a file to create (review
    ** R102-1); POSIX gives EISDIR for O_CREAT, else ENOENT */
    if (must_dir && !exists)
        return fail((flags & O_CREAT) ? EISDIR : ENOENT);
    e = ose_open_plan(flags, exists, isdir, exists ? (unsigned long)st.filesize : 0UL, &wr);
    if (e)
        return fail(e);
    if (!exists && (e = parent_is_dir(abs)) != 0)
        return fail(e);
    for (i = 0; i < OSE_OPEN_MAX; i++)
        if (!g_files[i].fp && !g_files[i].broken && !pipe_kind(OSE_FD_FIRST + i))
            break;
    if (i == OSE_OPEN_MAX)
        return fail(EMFILE);
    fp = ufs_fopen(g_ufs, abs, wr ? "w" : "r");
    if (!fp)
        return fail(rc_errno(ufs_last_rc(g_ufs), abs));
    memset(&g_files[i], 0, sizeof g_files[i]);
    g_files[i].fp = fp;
    g_files[i].write = wr;
    strcpy(g_files[i].path, abs);
    return OSE_FD_FIRST + i;
}

int close(int fd)
{
    OFILE *o;

    if (pipe_kind(fd)) {
        int e = opfd_close(fd);
        return e ? fail(e) : 0;
    }
    if (term_fd(fd)) {
        int e = otfd_close(fd);
        return e ? fail(e) : 0;
    }
    if (tty_fd(fd)) {
        int e = ottf_close(fd);
        return e ? fail(e) : 0;
    }
    o = ofile(fd);
    if (!o)
        return fail(EBADF);
    if (o->fp)
        ufs_fclose(&o->fp);         /* libufs: best effort, no RC */
    memset(o, 0, sizeof *o);
    return 0;
}

ssize_t read(int fd, void *buf, size_t n)
{
    OFILE *o;
    UINT32 got;

    if (pipe_kind(fd))
        return pipe_rc(opfd_read(fd, buf, n));
    if (term_fd(fd))
        return pipe_rc(otfd_read(fd, buf, n));
    if (tty_fd(fd))
        return pipe_rc(ottf_read(fd, buf, n));
    o = ofile(fd);
    if (!o || o->write)
        return fail(EBADF);
    if (o->broken)
        return fail(EIO);
    if (n == 0)
        return 0;
    if (n > 0x7FFFFFFFU)
        n = 0x7FFFFFFFU;
    got = ufs_fread(buf, 1, (UINT32)n, o->fp);
    if (got == 0 && o->fp->error)
        return fail(ose_map_rc(o->fp->error));
    o->pos += (long)got;
    return (ssize_t)got;
}

/* Writes are synchronous (libufs sends each one; ufs_fsync only empties a
** buffer the layer never fills), so there is nothing left to flush. */
int fsync(int fd)
{
    OFILE *o = ofile(fd);

    if (!o)
        return fail(EBADF);
    if (o->broken)
        return fail(EIO);
    ufs_fsync(o->fp);
    return 0;
}

/* A UFS file, a pipe end and a NULL fd 0 are never a terminal; a TERM
** descriptor is (OSE-208). Other 0-2: EBADF, as for every call on them. */
int isatty(int fd)
{
    if (pipe_kind(fd))
        errno = ENOTTY;
    else if (term_fd(fd) || tty_fd(fd))
        return 1;
    else if (!ofile(fd))
        errno = EBADF;
    else
        errno = ENOTTY;
    return 0;
}

int creat(const char *path, mode_t mode)
{
    return open(path, O_WRONLY | O_CREAT | O_TRUNC, mode);
}

ssize_t write(int fd, const void *buf, size_t n)
{
    OFILE *o;
    UINT32 got;

    if (pipe_kind(fd))
        return pipe_rc(opfd_write(fd, buf, n));
    if (term_fd(fd))
        return pipe_rc(otfd_write(fd, buf, n));
    if (tty_fd(fd))
        return pipe_rc(ottf_write(fd, buf, n));
    o = ofile(fd);
    if (!o || !o->write)
        return fail(EBADF);
    if (n == 0)
        return 0;
    if (n > 0x7FFFFFFFU)
        n = 0x7FFFFFFFU;
    got = ufs_fwrite((void *)buf, 1, (UINT32)n, o->fp);
    o->pos += (long)got;
    if (got > 0)
        return (ssize_t)got;        /* short: the next write reports the error */
    return fail(o->fp->error ? ose_map_rc(o->fp->error) : EIO);
}

/* Read and discard n bytes; 0 or an errno value. Stops early at EOF. */
static int skip(OFILE *o, long n)
{
    while (n > 0) {
        UINT32 want = n > (long)sizeof g_skip ? (UINT32)sizeof g_skip : (UINT32)n;
        UINT32 got = ufs_fread(g_skip, 1, want, o->fp);

        if (got == 0 && o->fp->error)
            return ose_map_rc(o->fp->error);
        o->pos += (long)got;
        n -= (long)got;
        if (got < want)
            break;                  /* EOF */
    }
    return 0;
}

off_t lseek(int fd, off_t offset, int whence)
{
    OFILE *o;
    UFSDLIST st;
    long size = 0, target;
    int e;

    if (pipe_kind(fd) || term_fd(fd) || tty_fd(fd))
        return fail(ESPIPE);
    o = ofile(fd);
    if (!o)
        return fail(EBADF);
    if (o->broken)
        return fail(EIO);
    if (whence == SEEK_END) {
        e = lookup(o->path, &st);
        if (e)
            return fail(e);
        size = (long)st.filesize;
    }
    e = ose_seek_target(o->pos, size, offset, whence, &target);
    if (e)
        return fail(e);
    if (target == o->pos)
        return target;
    if (o->write)
        return fail(ENOSYS);
    if (target < o->pos) {
        ufs_fclose(&o->fp);
        o->pos = 0;
        o->fp = ufs_fopen(g_ufs, o->path, "r");
        if (!o->fp) {
            o->broken = 1;
            return fail(rc_errno(ufs_last_rc(g_ufs), o->path));
        }
    }
    e = skip(o, target - o->pos);
    if (e)
        return fail(e);
    o->pos = target;                /* also past the end: reads then give 0 */
    return target;
}

/* ---------------------------------------------------------------- metadata */

static void fill_stat(const UFSDLIST *l, struct stat *st)
{
    memset(st, 0, sizeof *st);
    st->st_ino = l->inode_number;
    st->st_mode = ose_mode_from_attr(l->attr);
    st->st_nlink = l->nlink;
    st->st_size = (off_t)l->filesize;
    st->st_mtime = (time_t)ose_ms_to_sec(l->mtime.u32[0], l->mtime.u32[1]);
    st->st_atime = st->st_mtime;
    st->st_ctime = st->st_mtime;
}

int stat(const char *path, struct stat *st)
{
    char abs[OSE_PATH_MAX + 1];
    UFSDLIST l;
    int must_dir, e;

    if (!st)
        return fail(EINVAL);
    e = prepare(path, abs, &must_dir);
    if (e)
        return fail(e);
    e = lookup(abs, &l);
    if (e)
        return fail(e);
    if (must_dir && l.attr[0] != 'd')
        return fail(ENOTDIR);
    fill_stat(&l, st);
    return 0;
}

int fstat(int fd, struct stat *st)
{
    OFILE *o;
    UFSDLIST l;
    int e;

    if (pipe_kind(fd)) {
        if (!st)
            return fail(EINVAL);
        memset(st, 0, sizeof *st);
        /* OSE-208: a NULL fd 0 is a character device, as /dev/null */
        st->st_mode = (pipe_kind(fd) == OSE_FDK_NULL ? S_IFCHR : S_IFIFO) | 0600;
        st->st_nlink = 1;
        st->st_size = (off_t)opfd_size(fd);
        return 0;
    }
    if (term_fd(fd) || tty_fd(fd)) {    /* OSE-208, OSE-210 */
        if (!st)
            return fail(EINVAL);
        memset(st, 0, sizeof *st);
        st->st_mode = S_IFCHR | 0600;
        st->st_nlink = 1;
        return 0;
    }
    o = ofile(fd);
    if (!o)
        return fail(EBADF);
    if (!st)
        return fail(EINVAL);
    e = lookup(o->path, &l);
    if (e)
        return fail(e);
    fill_stat(&l, st);
    return 0;
}

int mkdir(const char *path, mode_t mode)
{
    char abs[OSE_PATH_MAX + 1];
    int e, rc;

    (void)mode;
    e = prepare(path, abs, 0);
    if (e)
        return fail(e);
    if (strcmp(abs, "/") == 0)
        return fail(EEXIST);
    if ((e = parent_is_dir(abs)) != 0)
        return fail(e);
    rc = ufs_mkdir(g_ufs, abs);
    return rc == UFSD_RC_OK ? 0 : fail(rc_errno(rc, abs));
}

int rmdir(const char *path)
{
    char abs[OSE_PATH_MAX + 1];
    int e, rc;

    e = prepare(path, abs, 0);
    if (e)
        return fail(e);
    if (ose_last_is_dot(path))
        return fail(EINVAL);        /* "x/." or "x/..": never the directory it resolves to */
    if (strcmp(abs, "/") == 0)
        return fail(EBUSY);
    rc = ufs_rmdir(g_ufs, abs);
    return rc == UFSD_RC_OK ? 0 : fail(rc_errno(rc, abs));
}

int unlink(const char *path)
{
    char abs[OSE_PATH_MAX + 1];
    UFSDLIST l;
    int must_dir, e, rc;

    e = prepare(path, abs, &must_dir);
    if (e)
        return fail(e);
    if (must_dir) {                 /* "file/": POSIX ENOTDIR; "dir/": EISDIR */
        e = lookup(abs, &l);
        if (e)
            return fail(e);
        return fail(l.attr[0] == 'd' ? EISDIR : ENOTDIR);
    }
    rc = ufs_remove(g_ufs, abs);
    return rc == UFSD_RC_OK ? 0 : fail(rc_errno(rc, abs));
}

/* ---------------------------------------------------------------- directories */

DIR *opendir(const char *path)
{
    char abs[OSE_PATH_MAX + 1];
    UFSDLIST l;
    DIR *d;
    int e;

    e = prepare(path, abs, 0);
    if (e) {
        errno = e;
        return 0;
    }
    e = lookup(abs, &l);
    if (!e && l.attr[0] != 'd')
        e = ENOTDIR;
    if (e) {
        errno = e;
        return 0;
    }
    d = (DIR *)calloc(1, sizeof *d);
    if (!d) {
        errno = ENOMEM;
        return 0;
    }
    d->d = ufs_diropen(g_ufs, abs, 0);
    if (!d->d) {
        e = rc_errno(ufs_last_rc(g_ufs), abs);
        free(d);
        errno = e ? e : EIO;
        return 0;
    }
    memcpy(d->eye, "OSEDIR  ", 8);
    return d;
}

struct dirent *readdir(DIR *d)
{
    UFSDLIST *e;

    if (!d || memcmp(d->eye, "OSEDIR  ", 8) != 0) {
        errno = EBADF;
        return 0;
    }
    e = ufs_dirread(d->d);
    if (!e)
        return 0;                   /* end of directory: errno unchanged */
    d->ent.d_ino = e->inode_number;
    strncpy(d->ent.d_name, e->name, OSE_NAME_MAX);
    d->ent.d_name[OSE_NAME_MAX] = '\0';
    return &d->ent;
}

int closedir(DIR *d)
{
    if (!d || memcmp(d->eye, "OSEDIR  ", 8) != 0)
        return fail(EBADF);
    ufs_dirclose(&d->d);
    memset(d->eye, 0, 8);
    free(d);
    return 0;
}

char *getcwd(char *buf, size_t size)
{
    if (!buf || size == 0) {
        errno = EINVAL;
        return 0;
    }
    if (strlen(g_cwd) + 1 > size) {
        errno = ERANGE;
        return 0;
    }
    strcpy(buf, g_cwd);
    return buf;
}

int chdir(const char *path)
{
    char abs[OSE_PATH_MAX + 1];
    UFSDLIST l;
    int e, rc;

    e = prepare(path, abs, 0);
    if (e)
        return fail(e);
    e = lookup(abs, &l);
    if (e)
        return fail(e);
    if (l.attr[0] != 'd')
        return fail(ENOTDIR);
    rc = ufs_chgdir(g_ufs, abs);    /* keeps UFSD's session cwd in step */
    if (rc != UFSD_RC_OK)
        return fail(rc_errno(rc, abs));
    strcpy(g_cwd, abs);
    return 0;
}
