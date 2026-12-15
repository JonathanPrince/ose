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
    rc = cmd_out(line);
    if (rc) {
        sprintf(g_msg, "echo: write error (TPUT rc=%d)", rc);
        cmd_out(g_msg);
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
    cmd_out(cwd);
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
        cmd_out(g_msg);
    }
    for (i = 0; i < n; i++)
        cmd_out(g_names[i]);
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
                cmd_out("");
            r = ls_dir(argv[i], seen['a'], header);
            if (r > rc)
                rc = r;
        } else {
            cmd_out(argv[i]);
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
    while ((n = read(fd, buf, sizeof buf)) > 0) {
        for (i = 0; i < n; i++) {
            unsigned char c = (unsigned char)buf[i];
            if (buf[i] == '\n') {
                line[len] = '\0';
                cmd_out(line);
                len = 0;
                pending = 0;
                continue;
            }
            line[len++] = (c < 0x40 || c == 0xFF) ? '.' : (char)c;
            pending = 1;
            if (len == OMVS_OUT_MAX) {
                line[len] = '\0';
                cmd_out(line);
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
        cmd_out(line);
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
            cmd_out(g_msg);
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
