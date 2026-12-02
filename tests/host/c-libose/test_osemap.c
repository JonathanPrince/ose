/* Host unit test of src/libose/osemap.c (OSE-102 acceptance 1). Compiled
** with the host C compiler by tests/host/test_libose.py, against libc370's
** errno.h and UFSD's ufsdrc.h from the pinned sources (through OSE's
** errno.h wrapper). Prints one line per failed check and "SUMMARY n m". */
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <ose/fs.h>
#include "ufsdrc.h"
#include "osemap.h"

static int checks, fails;

#define CHECK(cond, ...) do { checks++; if (!(cond)) { fails++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

static void t_rc(void)
{
    static const struct { int rc, e; } m[] = {
        {UFSD_RC_OK, 0}, {UFSD_RC_NOREQ, EAGAIN}, {UFSD_RC_CORRUPT, EIO}, {UFSD_RC_BADFUNC, ENOSYS},
        {UFSD_RC_BADSESS, EIO}, {UFSD_RC_INVALID, EINVAL}, {UFSD_RC_NOTIMPL, ENOSYS},
        {UFSD_RC_NOFILE, ENOENT}, {UFSD_RC_EXIST, EEXIST}, {UFSD_RC_NOTDIR, ENOTDIR},
        {UFSD_RC_ISDIR, EISDIR}, {UFSD_RC_NOSPACE, ENOSPC}, {UFSD_RC_NOINODES, ENOSPC},
        {UFSD_RC_IO, EIO}, {UFSD_RC_BADFD, EBADF}, {UFSD_RC_NOTEMPTY, ENOTEMPTY},
        {UFSD_RC_NAMETOOLONG, ENAMETOOLONG}, {UFSD_RC_ROFS, EROFS}, {UFSD_RC_EACCES, EACCES},
        {-1, EIO}, {999, EIO}};
    unsigned i;
    for (i = 0; i < sizeof m / sizeof m[0]; i++)
        CHECK(ose_map_rc(m[i].rc) == m[i].e, "rc %d -> %d, want %d", m[i].rc, ose_map_rc(m[i].rc), m[i].e);
}

static void resolve(const char *cwd, const char *path, int want_e, const char *want, int want_dir)
{
    char out[OSE_PATH_MAX + 1];
    int dir = -1, e;
    strcpy(out, "?");
    e = ose_path_resolve(cwd, path, out, sizeof out, &dir);
    CHECK(e == want_e, "resolve(%s, %s) errno %d, want %d", cwd, path ? path : "NULL", e, want_e);
    if (!want_e && !e) {
        CHECK(strcmp(out, want) == 0, "resolve(%s, %s) = %s, want %s", cwd, path, out, want);
        CHECK(dir == want_dir, "resolve(%s, %s) must_dir %d, want %d", cwd, path, dir, want_dir);
    }
}

static void t_path(void)
{
    char long59[60], long60[61], big[300], out[8];
    int i, dir;
    memset(long59, 'a', 59); long59[59] = 0;
    memset(long60, 'a', 60); long60[60] = 0;

    resolve("/", "/", 0, "/", 1);
    resolve("/", "tmp", 0, "/tmp", 0);
    resolve("/tmp", "a/b", 0, "/tmp/a/b", 0);
    resolve("/tmp", "/u//x///y", 0, "/u/x/y", 0);
    resolve("/tmp", "./a/./b/.", 0, "/tmp/a/b", 1);
    resolve("/tmp/a", "..", 0, "/tmp", 1);
    resolve("/tmp/a", "../..", 0, "/", 1);
    resolve("/tmp/a", "../../../..", 0, "/", 1);        /* .. of / is / */
    resolve("/", "..", 0, "/", 1);
    resolve("/tmp", "x/../y", 0, "/tmp/y", 0);
    resolve("/tmp", "dir/", 0, "/tmp/dir", 1);
    resolve("/tmp", "...", 0, "/tmp/...", 0);            /* only . and .. are special */
    resolve("/tmp", ".hidden", 0, "/tmp/.hidden", 0);
    resolve("/tmp", "", ENOENT, 0, 0);
    resolve("/tmp", 0, EINVAL, 0, 0);
    resolve("tmp", "x", EINVAL, 0, 0);                   /* cwd must be absolute */
    big[0] = '/';
    strcpy(big + 1, long59);
    resolve("/", long59, 0, big, 0);
    resolve("/", long60, ENAMETOOLONG, 0, 0);
    /* 251 characters accepted, 252 refused */
    strcpy(big, "/");
    for (i = 0; i < 4; i++) { strcat(big, long59); strcat(big, "/"); }   /* 241 */
    strcat(big, "bbbbbbbbbb");                                           /* 251 */
    resolve("/", big, 0, big, 0);
    strcat(big, "c");
    resolve("/", big, ENAMETOOLONG, 0, 0);
    /* a long input that resolves short is fine */
    strcpy(big, "/");
    for (i = 0; i < 60; i++) strcat(big, "a/../");
    strcat(big, "z");
    resolve("/", big, 0, "/z", 0);
    /* out too small: EINVAL, never an overflow */
    CHECK(ose_path_resolve("/", "abcdefghij", out, sizeof out, &dir) == EINVAL, "small out");
    CHECK(ose_path_resolve("/", "a", out, sizeof out, 0) == 0 && strcmp(out, "/a") == 0, "NULL must_dir");
}

/* review R102-1: "a/.." only when a exists and is a directory. A fake tree:
** /tmp and /tmp/d are directories, /tmp/f is a file, nothing else exists. */
static int calls;

static int fake_check(const char *prefix, void *ctx)
{
    (void)ctx;
    calls++;
    if (strcmp(prefix, "/tmp") == 0 || strcmp(prefix, "/tmp/d") == 0)
        return 0;
    if (strcmp(prefix, "/tmp/f") == 0)
        return ENOTDIR;
    return ENOENT;
}

static void chk(const char *cwd, const char *path, int want_e, const char *want, int want_calls)
{
    char out[OSE_PATH_MAX + 1];
    int dir, e;
    calls = 0;
    e = ose_resolve_chk(cwd, path, out, sizeof out, &dir, fake_check, 0);
    CHECK(e == want_e, "chk(%s, %s) errno %d, want %d", cwd, path, e, want_e);
    if (!want_e && !e)
        CHECK(strcmp(out, want) == 0, "chk(%s, %s) = %s, want %s", cwd, path, out, want);
    CHECK(calls == want_calls, "chk(%s, %s) %d checks, want %d", cwd, path, calls, want_calls);
}

static void t_dotdot(void)
{
    chk("/", "/tmp/d/../x", 0, "/tmp/x", 1);
    chk("/", "/tmp/missing/../x", ENOENT, 0, 1);
    chk("/", "/tmp/f/../x", ENOTDIR, 0, 1);
    chk("/tmp", "f/../d", ENOTDIR, 0, 1);
    chk("/tmp", "d/../../tmp/d", 0, "/tmp/d", 2);    /* /tmp/d, then /tmp */
    chk("/", "/..", 0, "/", 0);                       /* ".." of "/" needs no check */
    chk("/", "/tmp/./d", 0, "/tmp/d", 0);             /* "." needs none */
    chk("/", "/tmp/f/x", 0, "/tmp/f/x", 0);           /* no "..": UFSD resolves it (ENOTDIR via the layer) */
    /* the unchecked resolver keeps the lexical result */
    {
        char out[OSE_PATH_MAX + 1];
        int dir;
        CHECK(ose_path_resolve("/", "/tmp/missing/../x", out, sizeof out, &dir) == 0
              && strcmp(out, "/tmp/x") == 0, "unchecked lexical");
    }
    CHECK(ose_last_is_dot("x/.") && ose_last_is_dot("x/..") && ose_last_is_dot("..")
          && ose_last_is_dot(".") && ose_last_is_dot("x/../"), "last is dot");
    CHECK(!ose_last_is_dot("x") && !ose_last_is_dot("x/.y") && !ose_last_is_dot("...")
          && !ose_last_is_dot("") && !ose_last_is_dot(0) && !ose_last_is_dot("/"),
          "last is not dot");
}

static void plan(int flags, int exists, int isdir, unsigned long size, int want_e, int want_w)
{
    int w = -1, e = ose_open_plan(flags, exists, isdir, size, &w);
    CHECK(e == want_e, "plan(%#x, exists=%d, dir=%d, size=%lu) errno %d, want %d", flags, exists, isdir,
          size, e, want_e);
    if (!want_e && !e)
        CHECK(w == want_w, "plan(%#x) write %d, want %d", flags, w, want_w);
}

static void t_open(void)
{
    plan(O_RDONLY, 1, 0, 10, 0, 0);
    plan(O_RDONLY, 0, 0, 0, ENOENT, 0);
    plan(O_RDONLY, 1, 1, 0, EISDIR, 0);
    plan(O_RDONLY | O_TRUNC, 1, 0, 10, ENOSYS, 0);
    plan(O_RDONLY | O_CREAT, 0, 0, 0, ENOSYS, 0);
    plan(O_RDONLY | O_CREAT, 1, 0, 10, 0, 0);
    plan(O_RDONLY | O_CREAT | O_EXCL, 1, 0, 10, EEXIST, 0);
    plan(O_WRONLY | O_CREAT | O_TRUNC, 0, 0, 0, 0, 1);
    plan(O_WRONLY | O_CREAT | O_TRUNC, 1, 0, 10, 0, 1);
    plan(O_WRONLY | O_CREAT, 0, 0, 0, 0, 1);
    plan(O_WRONLY | O_CREAT, 1, 0, 10, ENOSYS, 0);       /* would truncate silently */
    plan(O_WRONLY | O_CREAT, 1, 0, 0, 0, 1);             /* empty: nothing to lose */
    plan(O_WRONLY, 1, 0, 10, ENOSYS, 0);
    plan(O_WRONLY, 0, 0, 0, ENOENT, 0);
    plan(O_WRONLY | O_TRUNC, 1, 0, 10, 0, 1);
    plan(O_WRONLY | O_CREAT | O_EXCL, 1, 0, 0, EEXIST, 0);
    plan(O_WRONLY | O_CREAT | O_EXCL, 0, 0, 0, 0, 1);
    plan(O_WRONLY | O_CREAT | O_TRUNC, 1, 1, 0, EISDIR, 0);
    plan(O_WRONLY | O_CREAT | O_EXCL, 1, 1, 0, EEXIST, 0);
    plan(O_WRONLY | O_APPEND, 1, 0, 10, ENOSYS, 0);
    plan(O_WRONLY | O_CREAT | O_APPEND, 0, 0, 0, ENOSYS, 0);
    plan(O_RDWR, 1, 0, 10, ENOSYS, 0);
    plan(O_RDWR | O_CREAT, 0, 0, 0, ENOSYS, 0);
    plan(O_ACCMODE, 1, 0, 10, EINVAL, 0);
    plan(O_RDONLY | 0x10000, 1, 0, 10, EINVAL, 0);
}

static void t_mode(void)
{
    CHECK(ose_mode_from_attr("drwxr-xr-x") == (S_IFDIR | 0755), "dir 0755: %o", ose_mode_from_attr("drwxr-xr-x"));
    CHECK(ose_mode_from_attr("-rw-r--r--") == (S_IFREG | 0644), "file 0644: %o", ose_mode_from_attr("-rw-r--r--"));
    CHECK(ose_mode_from_attr("----------") == S_IFREG, "file 0");
    CHECK(ose_mode_from_attr("-rwxrwxrwx") == (S_IFREG | 0777), "file 0777");
    CHECK(S_ISDIR(ose_mode_from_attr("drwx------")) && !S_ISREG(ose_mode_from_attr("drwx------")), "ISDIR");
    CHECK(ose_mode_from_attr("") == S_IFREG && ose_mode_from_attr(0) == S_IFREG, "short attr");
}

static void t_time(void)
{
    /* 1764633600000 ms = 2025-12-02T00:00:00Z = 0x19ADC5BE000 */
    CHECK(ose_ms_to_sec(0x19AUL, 0xDC5BE000UL) == 1764633600UL, "2025: %lu", ose_ms_to_sec(0x19AUL, 0xDC5BE000UL));
    CHECK(ose_ms_to_sec(0, 999) == 0 && ose_ms_to_sec(0, 1000) == 1 && ose_ms_to_sec(0, 0xFFFFFFFFUL) == 4294967UL,
          "small");
    /* 2^32 ms = 4294967.296 s; (2^32 * 999 + 4294967295) / 1000 = 4294967295.999 */
    CHECK(ose_ms_to_sec(1, 0) == 4294967UL, "2^32");
    CHECK(ose_ms_to_sec(999, 0xFFFFFFFFUL) == 0xFFFFFFFFUL, "max 32-bit result");
}

static void seek(long pos, long size, long off, int wh, int want_e, long want)
{
    long t = -7;
    int e = ose_seek_target(pos, size, off, wh, &t);
    CHECK(e == want_e, "seek(%ld,%ld,%ld,%d) errno %d, want %d", pos, size, off, wh, e, want_e);
    if (!want_e && !e)
        CHECK(t == want, "seek(%ld,%ld,%ld,%d) = %ld, want %ld", pos, size, off, wh, t, want);
}

static void t_seek(void)
{
    seek(10, 100, 5, 0, 0, 5);
    seek(10, 100, 5, 1, 0, 15);
    seek(10, 100, -10, 1, 0, 0);
    seek(10, 100, -11, 1, EINVAL, 0);
    seek(10, 100, -1, 2, 0, 99);
    seek(10, 100, 50, 2, 0, 150);                       /* past the end is allowed */
    seek(10, 100, -1, 0, EINVAL, 0);
    seek(10, 100, 0, 3, EINVAL, 0);
    seek(0x7FFFFFF0L, 0, 0x20, 1, EINVAL, 0);           /* overflow */
}

static void t_errno(void)
{
    /* ENOSYS is OSE's (libc370 has it only in #if 0) and must not collide */
    CHECK(ENOSYS == 134, "ENOSYS %d", ENOSYS);          /* human decision 2026-12-02 */
    CHECK(ENOSYS != ENOTSOCK && ENOSYS != EOPNOTSUPP && ENOSYS != EAGAIN, "ENOSYS collides");
    CHECK(ENAMETOOLONG == 63 && ENOTEMPTY == 66, "libc370 values %d %d", ENAMETOOLONG, ENOTEMPTY);
    CHECK(strcmp(ose_strerror(ENOSYS), "Function not implemented") == 0, "ose_strerror");
}

int main(void)
{
    t_rc(); t_path(); t_dotdot(); t_open(); t_mode(); t_time(); t_seek(); t_errno();
    printf("SUMMARY %d %d\n", checks, fails);
    return fails ? 1 : 0;
}
