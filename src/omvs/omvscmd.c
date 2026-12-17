/* omvscmd.c - OSE-104 built-in commands. SINGLE-USER LAB ONLY (ADR 0009).
**
**   echo [word...]        the words, one blank between them
**   pwd                   the working directory
**   cd [dir]              change it; without dir: $HOME, else /
**   ls [-a] [path...]     names in a directory, sorted; or the file's name
**   cat file...           a file's text on the terminal
**   cp src... dst         copy files; dst may be a directory
**   mkdir dir...          make directories
**   rm file...            remove files (not directories)
**   export [NAME=value]   set a variable for external commands; no
**                         operand: list them
**   unset NAME...         remove variables
**
** Files are reached through the OSE-102 layer (src/libose). The shell runs
** cd, ls, cat, cp, mkdir and rm inside its SVC 244 window (omvs.c
** run_builtin): libufs needs an authorized caller. Access to a file is
** what UFSD allows on that object (human decision 2026-12-02); UFSD 1.5.2
** checks only that a mount is writable (OSE-005 G-3), so in this lab the
** ADMIN user reaches every file. These commands add no access check of
** their own.
**
** Messages and exit codes follow GNU coreutils and POSIX shells:
** "cmd: 'path': reason" style texts with libc370's strerror() words, exit 1
** for a failure, 2 for ls when an operand cannot be read, as GNU ls does.
** Options: only ls -a. Any other option is refused ("invalid option",
** exit 1, ls 2); "--" ends the options.
**
** The terminal is line mode (TPUT): cat writes each line of the file as
** one terminal line, cut every OMVS_OUT_MAX characters, and shows bytes
** that are EBCDIC control characters (below X'40', and X'FF') as '.'. It
** does not read the terminal when it has no operand.
*/
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <sys/stat.h>
#include <ose/fs.h>
#include "osemap.h"
#include "omvs.h"
#include "omvsredir.h"

#define OMVS_OUT_MAX  160
#define LS_MAX        512

typedef int (*CMDFN)(int argc, char **argv);

typedef struct {
    const char *name;
    CMDFN       fn;
    int         files;                  /* needs the file layer (SVC 244 window) */
} BUILTIN;

static char g_msg[OMVS_LINE_MAX + 200];
#ifdef OMVS_TEST_HOOKS
static int g_putfail;                   /* _putfail: the next out() fails */

void cmd_test_putfail(void)
{
    g_putfail = 1;
}
#endif

/* One terminal line; 0 or the TPUT RC. An empty line is sent as a blank. */
int cmd_out(const char *text)
{
#ifdef OMVS_TEST_HOOKS
    if (g_putfail) {
        g_putfail = 0;
        return 8;
    }
#endif
    return term_put(text[0] ? text : " ");
}

static const char *why(int e)
{
    return ose_strerror(e);
}

/* ---- OSE-212: standard output and its redirection (design note
** 2026-12-15 §5-§7). g_sink is the target's descriptor while a redirected
** built-in runs, inside the SVC 244 window; diagnostics stay on the
** terminal (cmd_out). The first failed write is kept and reported once by
** cmd_rdend; later lines are dropped. */
static int  g_sink = -1;
static int  g_sinkerr;
static char g_sinkpath[OMVS_LINE_MAX + 1];

static int sink_write(const char *b, int n)
{
    int w;

    if (g_sinkerr)
        return 1;
    w = write(g_sink, b, n);
    if (w != n) {
        g_sinkerr = w < 0 ? errno : ENOSPC;
        return 1;
    }
    return 0;
}

/* A line of standard output: the terminal, or the line and X'15' to the
** redirection target. 0, or nonzero after a failure. */
int cmd_put(const char *text)
{
    char line[sizeof g_msg + 1];
    int n;

    if (g_sink < 0)
        return cmd_out(text);
    n = strlen(text);
    if (n + 1 > (int)sizeof line)
        return sink_write(text, n) || sink_write("\n", 1);
    memcpy(line, text, n);
    line[n] = '\n';
    return sink_write(line, n + 1);
}

static RD_STATE g_rd;                   /* R212-1: what rd_open holds, for cmd_rdabort */

int cmd_rdactive(void)
{
    return rd_active(&g_rd);            /* R212-1, R212-3: from rd_open's first call to the end */
}

/* the file layer under rd_open (omvsredir.c); negative errno on failure */
static int op_kind(const char *path, long *size)
{
    struct stat st;

    if (stat(path, &st) != 0)
        return errno == ENOENT ? RD_KIND_NONE : -errno;
    *size = (long)st.st_size;
    return S_ISDIR(st.st_mode) ? RD_KIND_DIR : RD_KIND_FILE;
}

static int op_open(const char *path, int mode)
{
    int fd;

    if (mode == RD_READ)
        fd = open(path, O_RDONLY);
    else if (mode == RD_EXCL)
        fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0644);
    else
        fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    return fd < 0 ? -errno : fd;
}

static int op_read(int fd, char *buf, int n)
{
    int r = read(fd, buf, n);

    return r < 0 ? -errno : r;
}

static int op_write(int fd, const char *buf, int n)
{
    int w = write(fd, buf, n);

    return w < 0 ? -errno : w;
}

static int op_close(int fd)
{
    return close(fd) != 0 ? -errno : 0;
}

static int op_unlink(const char *path)
{
    return unlink(path) != 0 ? -errno : 0;
}

/* R212-5: from libose's own descriptor table, without fstat's path lookup
** (which fails for a live descriptor whose path was removed): isatty gives
** ENOTTY for a UFS file it holds, EBADF for a descriptor it does not hold.
** Anything else is unknown (-1), which the shell treats as held. */
static int op_isopen(int fd)
{
    int t;

    errno = 0;
    t = isatty(fd);
    return rd_tty_held(t, errno);
}

static const RD_OPS g_rdops = {op_kind, op_open, op_read, op_write, op_close, op_unlink, op_isopen};

/* "cmd: invalid option -- 'x'" for an argument starting with "-" (not "-"
** alone); stops at "--". Returns the index of the first operand, or -1
** after the message. allowed: option letters accepted (may be ""). */
static int options(int argc, char **argv, const char *allowed, char *seen)
{
    int i, j;

    for (i = 1; i < argc; i++) {
        if (argv[i][0] != '-' || argv[i][1] == '\0')
            break;
        if (strcmp(argv[i], "--") == 0)
            return i + 1;
        for (j = 1; argv[i][j]; j++) {
            if (!strchr(allowed, argv[i][j])) {
                sprintf(g_msg, "%s: invalid option -- '%c'", argv[0], argv[i][j]);
                cmd_out(g_msg);
                return -1;
            }
            if (seen)
                seen[(unsigned char)argv[i][j]] = 1;
        }
    }
    return i;
}

/* ------------------------------------------------------------ echo, pwd, cd */

static int b_echo(int argc, char **argv)
{
    char line[OMVS_LINE_MAX + 1];
    int i, n = 0, rc;

    line[0] = '\0';
    for (i = 1; i < argc; i++) {
        int l = strlen(argv[i]);
        if (n + (i > 1) + l > OMVS_LINE_MAX)
            break;                          /* cannot happen: the line was shorter */
        if (i > 1)
            line[n++] = ' ';
        memcpy(line + n, argv[i], l);
        n += l;
        line[n] = '\0';
    }
    rc = cmd_put(line);
    if (rc && g_sink < 0) {                 /* a target's error: cmd_rdend */
        sprintf(g_msg, "echo: write error (TPUT rc=%d)", rc);
        cmd_out(g_msg);
        rd_init(&g_rd);                 /* nothing held: reported */
        return 1;
    }
    return 0;
}

static int b_pwd(int argc, char **argv)
{
    char cwd[OSE_PATH_MAX + 1];

    (void)argv;
    if (argc > 1) {
        cmd_out("pwd: too many arguments");
        return 1;
    }
    if (!getcwd(cwd, sizeof cwd)) {
        sprintf(g_msg, "pwd: %s", why(errno));
        cmd_out(g_msg);
        return 1;
    }
    cmd_put(cwd);
    return 0;
}

static int b_cd(int argc, char **argv)
{
    const char *dir;

    if (argc > 2) {
        cmd_out("cd: too many arguments");
        return 1;
    }
    dir = argc == 2 ? argv[1] : sh_env_get("HOME");
    if (!dir || !dir[0])
        dir = "/";
    if (chdir(dir) != 0) {
        sprintf(g_msg, "cd: %.200s: %s", dir, why(errno));
        cmd_out(g_msg);
        return 1;
    }
    return 0;
}

/* ------------------------------------------------------------ ls */

static char g_names[LS_MAX][OSE_NAME_MAX + 1];

static int by_name(const void *a, const void *b)
{
    return strcmp((const char *)a, (const char *)b);
}

static int ls_dir(const char *path, int all, int header)
{
    DIR *d;
    struct dirent *e;
    int n = 0, i, more = 0;

    d = opendir(path);
    if (!d) {
        sprintf(g_msg, "ls: cannot open directory '%.200s': %s", path, why(errno));
        cmd_out(g_msg);
        return 2;
    }
    while ((e = readdir(d)) != 0) {
        if (!all && e->d_name[0] == '.')
            continue;
        if (n >= LS_MAX) {
            more = 1;
            continue;
        }
        strcpy(g_names[n++], e->d_name);
    }
    closedir(d);
    qsort(g_names, n, sizeof g_names[0], by_name);
    if (header) {
        sprintf(g_msg, "%.200s:", path);
        cmd_put(g_msg);
    }
    for (i = 0; i < n; i++)
        cmd_put(g_names[i]);
    if (more) {
        sprintf(g_msg, "ls: '%.200s': more than %d names; the rest are not shown", path, LS_MAX);
        cmd_out(g_msg);
        return 1;
    }
    return 0;
}

static int b_ls(int argc, char **argv)
{
    char seen[256];
    struct stat st;
    int first, i, rc = 0, r, header;

    memset(seen, 0, sizeof seen);
    first = options(argc, argv, "a", seen);
    if (first < 0)
        return 2;
    if (first == argc)
        return ls_dir(".", seen['a'], 0);
    header = argc - first > 1;
    for (i = first; i < argc; i++) {
        if (stat(argv[i], &st) != 0) {
            sprintf(g_msg, "ls: cannot access '%.200s': %s", argv[i], why(errno));
            cmd_out(g_msg);
            rc = 2;
            continue;
        }
        if (S_ISDIR(st.st_mode)) {
            if (header && i > first)
                cmd_put("");
            r = ls_dir(argv[i], seen['a'], header);
            if (r > rc)
                rc = r;
        } else {
            cmd_put(argv[i]);
        }
    }
    return rc;
}

/* ------------------------------------------------------------ cat */

static int cat_file(const char *path)
{
    char buf[1024], line[OMVS_OUT_MAX + 1];
    int fd, n, i, len = 0, pending = 0;

    fd = open(path, O_RDONLY);
    if (fd < 0) {
        sprintf(g_msg, "cat: %.200s: %s", path, why(errno));
        cmd_out(g_msg);
        return 1;
    }
    if (g_sink >= 0) {                  /* OSE-212 §6: to a file, the bytes as they are */
        while ((n = read(fd, buf, sizeof buf)) > 0)
            if (sink_write(buf, n)) {
                close(fd);
                return 1;               /* reported by cmd_rdend */
            }
        if (n < 0) {
            sprintf(g_msg, "cat: %.200s: %s", path, why(errno));
            cmd_out(g_msg);
            close(fd);
            return 1;
        }
        close(fd);
        return 0;
    }
    while ((n = read(fd, buf, sizeof buf)) > 0) {
        for (i = 0; i < n; i++) {
            unsigned char c = (unsigned char)buf[i];
            if (buf[i] == '\n') {
                line[len] = '\0';
                cmd_put(line);
                len = 0;
                pending = 0;
                continue;
            }
            line[len++] = (c < 0x40 || c == 0xFF) ? '.' : (char)c;
            pending = 1;
            if (len == OMVS_OUT_MAX) {
                line[len] = '\0';
                cmd_put(line);
                len = 0;
                pending = 0;
            }
        }
    }
    if (n < 0) {
        sprintf(g_msg, "cat: %.200s: %s", path, why(errno));
        cmd_out(g_msg);
        close(fd);
        return 1;
    }
    if (pending) {
        line[len] = '\0';
        cmd_put(line);
    }
    close(fd);
    return 0;
}

static int b_cat(int argc, char **argv)
{
    int first, i, rc = 0;

    /* OSE-211 U2b (human decision 2026-12-15, authorized-code change
    ** approved): -u is accepted and ignored, as POSIX allows it with file
    ** operands; every line is written at once anyway. Runs inside the SVC
    ** 244 window (omvs.c run_builtin). */
    first = options(argc, argv, "u", 0);
    if (first < 0)
        return 1;
    if (first == argc) {
        cmd_out("cat: reading the terminal is not supported; name a file");
        return 1;
    }
    for (i = first; i < argc; i++)
        if (cat_file(argv[i]))
            rc = 1;
    return rc;
}

/* ------------------------------------------------------------ cp */

static const char *base_name(const char *p)
{
    const char *s = strrchr(p, '/');

    return s ? s + 1 : p;
}

/* Same file: the two paths resolve to the same absolute path. Inode
** numbers cannot say it: UFSD numbers them per mounted disk and the layer
** has no st_dev (always 0). Links do not exist in UFSD 1.5.2, so the path
** is the identity. */
static int same_path(const char *a, const char *b)
{
    char cwd[OSE_PATH_MAX + 1], ra[OSE_PATH_MAX + 1], rb[OSE_PATH_MAX + 1];

    if (!getcwd(cwd, sizeof cwd))
        return 0;
    if (ose_path_resolve(cwd, a, ra, sizeof ra, 0) != 0 || ose_path_resolve(cwd, b, rb, sizeof rb, 0) != 0)
        return 0;
    return strcmp(ra, rb) == 0;
}

static int cp_one(const char *src, const char *dst)
{
    static char buf[4096];
    struct stat ss, ds;
    int in, out, n, w, rc = 0;

    if (stat(src, &ss) != 0) {
        sprintf(g_msg, "cp: cannot stat '%.200s': %s", src, why(errno));
        cmd_out(g_msg);
        return 1;
    }
    if (S_ISDIR(ss.st_mode)) {
        sprintf(g_msg, "cp: -r not specified; omitting directory '%.200s'", src);
        cmd_out(g_msg);
        return 1;
    }
    if (stat(dst, &ds) == 0 && same_path(src, dst)) {
        sprintf(g_msg, "cp: '%.120s' and '%.120s' are the same file", src, dst);
        cmd_out(g_msg);
        return 1;
    }
    in = open(src, O_RDONLY);
    if (in < 0) {
        sprintf(g_msg, "cp: cannot open '%.200s' for reading: %s", src, why(errno));
        cmd_out(g_msg);
        return 1;
    }
    out = open(dst, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (out < 0) {
        sprintf(g_msg, "cp: cannot create regular file '%.200s': %s", dst, why(errno));
        cmd_out(g_msg);
        close(in);
        return 1;
    }
    while ((n = read(in, buf, sizeof buf)) > 0) {
        w = write(out, buf, n);
        if (w != n) {
            sprintf(g_msg, "cp: error writing '%.200s': %s", dst, why(w < 0 ? errno : ENOSPC));
            cmd_out(g_msg);
            rc = 1;
            break;
        }
    }
    if (n < 0) {
        sprintf(g_msg, "cp: error reading '%.200s': %s", src, why(errno));
        cmd_out(g_msg);
        rc = 1;
    }
    close(in);
    if (close(out) != 0 && rc == 0) {
        sprintf(g_msg, "cp: error writing '%.200s': %s", dst, why(errno));
        cmd_out(g_msg);
        rc = 1;
    }
    return rc;
}

static int b_cp(int argc, char **argv)
{
    char path[OSE_PATH_MAX + 2];
    struct stat st;
    const char *dst;
    int first, i, rc = 0, isdir;

    first = options(argc, argv, "", 0);
    if (first < 0)
        return 1;
    if (argc - first < 1) {
        cmd_out("cp: missing file operand");
        return 1;
    }
    if (argc - first < 2) {
        sprintf(g_msg, "cp: missing destination file operand after '%.200s'", argv[first]);
        cmd_out(g_msg);
        return 1;
    }
    dst = argv[argc - 1];
    isdir = stat(dst, &st) == 0 && S_ISDIR(st.st_mode);
    if (argc - first > 2 && !isdir) {
        sprintf(g_msg, "cp: target '%.200s' is not a directory", dst);
        cmd_out(g_msg);
        return 1;
    }
    for (i = first; i < argc - 1; i++) {
        if (isdir) {
            if (strlen(dst) + 1 + strlen(base_name(argv[i])) > OSE_PATH_MAX) {
                sprintf(g_msg, "cp: cannot create regular file '%.120s/%.60s': %s", dst,
                        base_name(argv[i]), why(ENAMETOOLONG));
                cmd_out(g_msg);
                rc = 1;
                continue;
            }
            sprintf(path, "%s%s%s", dst, dst[strlen(dst) - 1] == '/' ? "" : "/", base_name(argv[i]));
            if (cp_one(argv[i], path))
                rc = 1;
        } else if (cp_one(argv[i], dst)) {
            rc = 1;
        }
    }
    return rc;
}

/* ------------------------------------------------------------ mkdir, rm */

static int b_mkdir(int argc, char **argv)
{
    int first, i, rc = 0;

    first = options(argc, argv, "", 0);
    if (first < 0)
        return 1;
    if (first == argc) {
        cmd_out("mkdir: missing operand");
        return 1;
    }
    for (i = first; i < argc; i++)
        if (mkdir(argv[i], 0777) != 0) {
            sprintf(g_msg, "mkdir: cannot create directory '%.200s': %s", argv[i], why(errno));
            cmd_out(g_msg);
            rc = 1;
        }
    return rc;
}

static int b_rm(int argc, char **argv)
{
    struct stat st;
    int first, i, rc = 0;

    first = options(argc, argv, "", 0);
    if (first < 0)
        return 1;
    if (first == argc) {
        cmd_out("rm: missing operand");
        return 1;
    }
    for (i = first; i < argc; i++) {
        if (stat(argv[i], &st) == 0 && S_ISDIR(st.st_mode)) {
            sprintf(g_msg, "rm: cannot remove '%.200s': %s", argv[i], why(EISDIR));
            cmd_out(g_msg);
            rc = 1;
        } else if (unlink(argv[i]) != 0) {
            sprintf(g_msg, "rm: cannot remove '%.200s': %s", argv[i], why(errno));
            cmd_out(g_msg);
            rc = 1;
        }
    }
    return rc;
}

/* ------------------------------------------------------------ export, unset */

static int env_err(const char *cmd, const char *arg, int e)
{
    if (e == SH_ENV_EINVAL)
        sprintf(g_msg, "%s: '%.200s': not a valid identifier", cmd, arg);
    else if (e == SH_ENV_EFULL)
        sprintf(g_msg, "%s: no room for more than %d variables", cmd, SH_ENV_MAX);
    else
        sprintf(g_msg, "%s: '%.40s': value longer than %d characters", cmd, arg, SH_ENV_VALUE_MAX);
    cmd_out(g_msg);
    return 1;
}

static int b_export(int argc, char **argv)
{
    const char *name, *value;
    char *eq;
    int i, e, rc = 0;

    if (argc == 1) {
        for (i = 0; (name = sh_env_entry(i, &value)) != 0; i++) {
            sprintf(g_msg, "export %s='%s'", name, value);
            cmd_put(g_msg);
        }
        return 0;
    }
    for (i = 1; i < argc; i++) {
        eq = strchr(argv[i], '=');
        if (!eq) {                      /* export NAME: every variable is exported already */
            if (!sh_env_valid(argv[i]))
                rc = env_err("export", argv[i], SH_ENV_EINVAL);
            continue;
        }
        *eq = '\0';
        e = sh_env_set(argv[i], eq + 1);
        *eq = '=';
        if (e)
            rc = env_err("export", argv[i], e);
    }
    return rc;
}

static int b_unset(int argc, char **argv)
{
    int i, rc = 0;

    for (i = 1; i < argc; i++)
        if (sh_env_unset(argv[i]) != 0)
            rc = env_err("unset", argv[i], SH_ENV_EINVAL);
    return rc;
}

/* ------------------------------------------------------------ table */

static const BUILTIN builtins[] = {
    {"echo", b_echo, 0},
    {"pwd", b_pwd, 0},
    {"cd", b_cd, 1},
    {"ls", b_ls, 1},
    {"cat", b_cat, 1},
    {"cp", b_cp, 1},
    {"mkdir", b_mkdir, 1},
    {"rm", b_rm, 1},
    {"export", b_export, 0},
    {"unset", b_unset, 0},
#ifdef OMVS_TEST_HOOKS
    {"_mkfile", th_mkfile, 1},
    {"_mkbin", th_mkbin, 1},
    {"_sha", th_sha, 1},
#endif
    {0, 0, 0}
};

const void *cmd_find(const char *name)
{
    int i;

    for (i = 0; builtins[i].name; i++)
        if (strcmp(builtins[i].name, name) == 0)
            return &builtins[i];
    return 0;
}

int cmd_files(const void *b)
{
    return ((const BUILTIN *)b)->files;
}

const char *cmd_name(const void *b)
{
    return ((const BUILTIN *)b)->name;
}

int cmd_call(const void *b, int argc, char **argv)
{
    return ((const BUILTIN *)b)->fn(argc, argv);
}

/* ---- OSE-212: the empty command and the redirection target */

static int b_null(int argc, char **argv)
{
    (void)argc;
    (void)argv;
    return 0;
}

static const BUILTIN g_null = {"omvs", b_null, 1};

/* `> f` and `>> f` with no command word (design note §4): the target is
** opened and closed; the name is only for messages. */
const void *cmd_null(void)
{
    return &g_null;
}

/* Open the target for a redirected built-in; the caller is in the SVC 244
** window. 0, or 1 after the message (the built-in must not run). */
int cmd_rdbegin(const void *b, int argc, char **argv, const char *path, int append)
{
    int e, r, i, opts = 1;

    if (append && b != &g_null && strcmp(cmd_name(b), "cat") == 0) {
        /* §6: cat f >> f would read the file while it is rewritten */
        for (i = 1; i < argc; i++) {
            if (opts && argv[i][0] == '-' && argv[i][1] != '\0') {
                if (strcmp(argv[i], "--") == 0)
                    opts = 0;
                continue;
            }
            opts = 0;
            if (same_path(argv[i], path)) {
                sprintf(g_msg, "cat: %.200s: input file is output file", argv[i]);
                cmd_out(g_msg);
                return 1;
            }
        }
    }
    strncpy(g_sinkpath, path, sizeof g_sinkpath - 1);
    g_sinkpath[sizeof g_sinkpath - 1] = '\0';
    rd_init(&g_rd);
    r = rd_open(&g_rdops, &g_rd, path, append, &e);     /* active from its first call */
    switch (r) {
    case RD_OK:
        break;
    case RD_EUNLINK:
        sprintf(g_msg, "omvs: %.120s: the backup copy %.120s could not be removed: %s", path, g_rd.bk, why(e));
        cmd_out(g_msg);
        break;
    case RD_EBACKUP:
        sprintf(g_msg, "omvs: %.200s: cannot append, no backup copy: %s; the file is unchanged", path, why(e));
        cmd_out(g_msg);
        rd_init(&g_rd);                 /* nothing held: reported */
        return 1;
    case RD_EREWRITE:
        sprintf(g_msg, "omvs: %.120s: append failed: %s; the previous content is in %.120s", path, why(e), g_rd.bk);
        cmd_out(g_msg);
        rd_init(&g_rd);                 /* nothing held: reported */
        return 1;
    default:
        sprintf(g_msg, "omvs: %.200s: %s", path, why(e));
        cmd_out(g_msg);
        return 1;
    }
    g_sinkerr = 0;
    g_sink = g_rd.fd;                   /* written through g_sink, recorded in g_rd until rd_end */
    return 0;
}

/* the report after cmd_rdabort: where the old content is, what is still open */
static void rdabort_say(int left, int closed)
{
    if (g_rd.bk[0]) {
        if (g_rd.stage == RD_ST_REWRITE)
            sprintf(g_msg, "omvs: %.120s: the previous content is in %.120s", g_sinkpath, g_rd.bk);
        else
            sprintf(g_msg, "omvs: %.120s: the backup copy %.120s may have been left", g_sinkpath, g_rd.bk);
        cmd_out(g_msg);
    }
    if (left) {
        sprintf(g_msg, "omvs: %.200s: %d of %d descriptors are still open after the ABEND", g_sinkpath, left, closed);
        cmd_out(g_msg);
    }
}

/* R212-6: what is not accounted for when the shell must end; no file call */
static void rdfail_say(void)
{
    rdabort_say(g_rd.nleft > 0 ? g_rd.nleft : 0, g_rd.nchk);
    if (g_rd.opening) {
        sprintf(g_msg, "omvs: %.200s: an open was interrupted by the ABEND; its descriptor is not known", g_sinkpath);
        cmd_out(g_msg);
    } else if (g_rd.nleft <= 0) {
        sprintf(g_msg, "omvs: %.200s: the cleanup after the ABEND did not complete", g_sinkpath);
        cmd_out(g_msg);
    }
}

/* R212-1, R212-3, R212-4 (design note §7 step 6): after an ABEND while
** the redirection is active (in the target's open, in the built-in or in
** the target's close). Closes the target and every descriptor rd_open
** holds, closes again any that the layer's table does not show closed (a
** close that ABENDed), and checks each in that table. Run in its own try();
** only when every descriptor is proven closed does the redirection end
** (cmd_rdactive 0) and the report where the old content is appear. The
** caller runs it a bounded number of times and otherwise ends the shell
** with the state kept. 0, or the number not proven closed. */
int cmd_rdabort(void)
{
    int closed, left;

    g_sink = -1;                        /* the target stays recorded in g_rd */
    g_sinkerr = 0;
    left = rd_abort(&g_rdops, &g_rd, &closed);
    if (left == 0) {
        rdabort_say(0, closed);
        rd_init(&g_rd);
    }
    return left;
}

/* the caller ends the shell: say what is still held (no file layer call) */
void cmd_rdfail(void)
{
    rdfail_say();
}

/* Close the target. 1 after a write or close error (message unless quiet,
** after an ABEND the shell reports the ABEND instead). */
int cmd_rdend(int quiet)
{
    int r, e = g_sinkerr;

    if (!rd_active(&g_rd))
        return 0;
    g_sink = -1;                        /* R212-3: g_rd.fd stays recorded until the close returned */
    g_sinkerr = 0;
    r = rd_end(&g_rdops, &g_rd);
    rd_init(&g_rd);
    if (r < 0 && !e)
        e = -r;
    if (!e)
        return 0;
    if (!quiet) {
        sprintf(g_msg, "omvs: %.200s: write error: %s", g_sinkpath, why(e));
        cmd_out(g_msg);
    }
    return 1;
}
