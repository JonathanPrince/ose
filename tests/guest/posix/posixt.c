/* POSIXT - OSE-102 guest test client for the POSIX file layer (src/libose).
** SINGLE-USER LAB ONLY (ADR 0009). Test program only.
**
** Authorizes itself through RAKF SVC 244 with libc370 clib_apf_setup, as
** UFSTEST (OSE-006) does, but goes on when that fails, so that the layer's
** own refusal (EPERM) is what the test sees for an unauthorized user. Then
** it runs the commands in SYSIN, one per line, calling only the layer's
** POSIX functions, and prints one line per result to SYSPRINT, each
** starting "PSXT ". Results carry the errno NAME (err=ENOENT), so the host
** oracle (tests/guest/posix/posixcheck.py) never depends on libc370's
** numbers; err=0 means success. The expected sha256 values are computed on
** the host from the same patterns (tests/guest/ufsd/ufsdtest.py).
**
** Commands (paths are relative to the layer's cwd unless absolute):
**   ID text
**   OPEN path flags                 open, print fd>=0 or errno, close
**       flags: R W B(=O_RDWR) then any of C(reat) T(runc) X(excl) A(ppend)
**   WRITE path flags pat seed size chunk
**                                   open, write size bytes in chunks, close
**   READ path chunk                 open O_RDONLY, read to EOF; bytes, sha
**   SEEK path ops                   open O_RDONLY; ops separated by ',':
**       Rn read n bytes (SHA line follows), S<off>:<S|C|E> lseek
**   WSEEK path ops                  open O_WRONLY|O_CREAT|O_TRUNC; ops:
**       Wn write n bytes of pattern B, S<off>:<S|C|E> lseek
**   STAT path | FSTAT path          (FSTAT: open O_RDONLY, fstat, close)
**   MKDIR path | RMDIR path | UNLINK path | CHDIR path
**   GETCWD size                     getcwd into a buffer of size bytes
**   LIST path                       opendir/readdir/closedir; ENTRY lines
**   NAME dir len                    create dir/NNN..N (len characters)
**   LONGPATH len                    stat a path of len characters
**   FILL dir size chunk max         write files until a write fails or max;
**                                   then stat and read back every file
**   FILLN dir max                   create 1-byte files until open fails
**   MANY dir n                      hold up to n files open at once
**   BADFD fd                        close, read, write, lseek, fstat on fd
**   STUBS path                      every ENOSYS stub; creat(path), fsync,
**                                   isatty, umask (review R102-2)
**   RMTREE dir                      remove a tree with the layer's calls
**   TERM                            ose_fs_term(); ACTIVE line
** Patterns: B (byte i = i mod 256), R (xorshift32 from seed), Z (zeros).
** Before each command it prints "PSXT CMD n=<k>" (k from 1), so the host
** pairs every result with its command by position.
** Exit 0 if every command was understood, 16 otherwise. PARM: a label.
*/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <mvs/apf.h>
#include <fcntl.h>
#include <unistd.h>
#include <dirent.h>
#include <sys/stat.h>
#include <utime.h>
#include <ose/fs.h>

#define MAXBUF 8192U
#define MAXFILL 400

static unsigned char g_buf[MAXBUF];
static char g_path[600];

/* ------------------------------------------------------------ errno names */
static const char *ename(int e)
{
    static char other[16];

    switch (e) {
    case 0: return "0";
    case EPERM: return "EPERM";
    case ENOENT: return "ENOENT";
    case EIO: return "EIO";
    case EBADF: return "EBADF";
    case ENOMEM: return "ENOMEM";
    case EACCES: return "EACCES";
    case EBUSY: return "EBUSY";
    case EEXIST: return "EEXIST";
    case ENOTDIR: return "ENOTDIR";
    case EISDIR: return "EISDIR";
    case EINVAL: return "EINVAL";
    case EMFILE: return "EMFILE";
    case ENOSPC: return "ENOSPC";
    case EROFS: return "EROFS";
    case ERANGE: return "ERANGE";
    case EAGAIN: return "EAGAIN";
    case ENAMETOOLONG: return "ENAMETOOLONG";
    case ENOSYS: return "ENOSYS";
    case ENOTEMPTY: return "ENOTEMPTY";
    case ENOTTY: return "ENOTTY";
    default: sprintf(other, "E#%d", e); return other;
    }
}

/* ------------------------------------------------------------ sha256
** Same code as src/utils/ufstest/ufstest.c (OSE-006), copied because the
** test programs are built separately. */
typedef struct { unsigned h[8]; unsigned char blk[64]; unsigned n; unsigned lo, hi; } SHA;

static const unsigned K[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U, 0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U, 0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU, 0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U, 0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U, 0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U, 0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U, 0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U, 0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U};

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha_block(SHA *s)
{
    unsigned w[64], a, b, c, d, e, f, g, h, t1, t2;
    int i;
    for (i = 0; i < 16; i++)
        w[i] = ((unsigned)s->blk[4 * i] << 24) | ((unsigned)s->blk[4 * i + 1] << 16)
             | ((unsigned)s->blk[4 * i + 2] << 8) | (unsigned)s->blk[4 * i + 3];
    for (i = 16; i < 64; i++)
        w[i] = (ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10)) + w[i - 7]
             + (ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3)) + w[i - 16];
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3];
    e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (i = 0; i < 64; i++) {
        t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i];
        t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d;
    s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}

static void sha_init(SHA *s)
{
    static const unsigned iv[8] = {0x6a09e667U, 0xbb67ae85U, 0x3c6ef372U, 0xa54ff53aU,
                                   0x510e527fU, 0x9b05688cU, 0x1f83d9abU, 0x5be0cd19U};
    memcpy(s->h, iv, sizeof iv);
    s->n = 0; s->lo = 0; s->hi = 0;
}

static void sha_add(SHA *s, const unsigned char *p, unsigned len)
{
    while (len--) {
        s->blk[s->n++] = *p++;
        if (++s->lo == 0) s->hi++;
        if (s->n == 64) { sha_block(s); s->n = 0; }
    }
}

static void sha_hex(SHA *s, char *out)
{
    unsigned bits_hi = (s->hi << 3) | (s->lo >> 29), bits_lo = s->lo << 3;
    unsigned char pad = 0x80;
    unsigned char zero = 0, len[8];
    int i;
    sha_add(s, &pad, 1);
    while (s->n != 56) sha_add(s, &zero, 1);
    for (i = 0; i < 4; i++) {
        len[i] = (unsigned char)(bits_hi >> (24 - 8 * i));
        len[4 + i] = (unsigned char)(bits_lo >> (24 - 8 * i));
    }
    memcpy(s->blk + 56, len, 8);
    sha_block(s);
    for (i = 0; i < 8; i++) sprintf(out + 8 * i, "%08x", s->h[i]);
    out[64] = 0;
}

/* ------------------------------------------------------------ patterns */
typedef struct { char kind; unsigned state; unsigned off; } PAT;

static void pat_init(PAT *p, char kind, unsigned seed)
{
    p->kind = kind; p->state = seed ? seed : 1U; p->off = 0;
}

static void pat_fill(PAT *p, unsigned char *b, unsigned n)
{
    unsigned i, s;
    for (i = 0; i < n; i++, p->off++) {
        if (p->kind == 'B') b[i] = (unsigned char)(p->off & 0xffU);
        else if (p->kind == 'R') {
            s = p->state;
            s ^= s << 13; s ^= s >> 17; s ^= s << 5;
            p->state = s;
            b[i] = (unsigned char)(s & 0xffU);
        } else b[i] = 0;
    }
}

/* ------------------------------------------------------------ helpers */
static unsigned num(const char *s) { return s ? (unsigned)strtoul(s, NULL, 10) : 0U; }

static int flags_of(const char *f)
{
    int fl = 0;
    if (!f) return -1;
    switch (*f) {
    case 'R': fl = O_RDONLY; break;
    case 'W': fl = O_WRONLY; break;
    case 'B': fl = O_RDWR; break;
    default: return -1;
    }
    for (f++; *f; f++) {
        if (*f == 'C') fl |= O_CREAT;
        else if (*f == 'T') fl |= O_TRUNC;
        else if (*f == 'X') fl |= O_EXCL;
        else if (*f == 'A') fl |= O_APPEND;
        else return -1;
    }
    return fl;
}

static void print_stat(const char *op, const char *path, int r, int e, struct stat *st)
{
    if (r == 0)
        printf("PSXT %s ret=0 err=0 type=%s mode=%o size=%ld ino=%u nlink=%u mtime=%lu path=%s\n",
               op, S_ISDIR(st->st_mode) ? "d" : S_ISREG(st->st_mode) ? "f" : "?",
               (unsigned)(st->st_mode & 0777), (long)st->st_size, (unsigned)st->st_ino,
               (unsigned)st->st_nlink, (unsigned long)st->st_mtime, path);
    else
        printf("PSXT %s ret=%d err=%s path=%s\n", op, r, ename(e), path);
}

/* ------------------------------------------------------------ commands */
static void do_open(const char *path, const char *fs)
{
    int fl = flags_of(fs), fd, e;
    errno = 0;
    fd = open(path, fl, 0644);
    e = errno;
    printf("PSXT OPEN ret=%s err=%s flags=%s path=%s\n", fd >= 0 ? "fd" : "-1",
           fd >= 0 ? "0" : ename(e), fs, path);
    if (fd >= 0) close(fd);
}

static unsigned do_write(const char *op, const char *path, const char *fs, char kind,
                         unsigned seed, unsigned size, unsigned chunk, int quiet)
{
    PAT p;
    SHA s;
    char hex[65];
    unsigned done = 0, want, calls = 0;
    int fd, r = 0, e = 0, c;
    if (chunk == 0 || chunk > MAXBUF) chunk = MAXBUF;
    errno = 0;
    fd = open(path, flags_of(fs), 0644);
    if (fd < 0) {
        printf("PSXT %s open=-1 err=%s path=%s\n", op, ename(errno), path);
        return 0;
    }
    pat_init(&p, kind, seed);
    sha_init(&s);
    while (done < size) {
        unsigned off = 0;
        want = size - done;
        if (want > chunk) want = chunk;
        pat_fill(&p, g_buf, want);
        /* a short write is followed by a write of the rest, which must then
        ** report the error (POSIX: -1 and errno) */
        while (off < want) {
            errno = 0;
            r = (int)write(fd, g_buf + off, want - off);
            e = errno;
            calls++;
            if (r <= 0) break;
            sha_add(&s, g_buf + off, (unsigned)r);
            off += (unsigned)r;
            done += (unsigned)r;
        }
        if (off < want) break;
    }
    c = close(fd);
    sha_hex(&s, hex);
    if (!quiet || done != size)
        printf("PSXT %s open=fd req=%u wr=%u calls=%u lastret=%d err=%s close=%d path=%s\n",
               op, size, done, calls, r, done == size ? "0" : ename(e), c, path);
    if (!quiet) printf("PSXT SHA256 %s\n", hex);
    return done;
}

static unsigned do_read(const char *path, unsigned chunk, char *hexout, int quiet)
{
    SHA s;
    char hex[65];
    unsigned total = 0, calls = 0;
    int fd, r, e = 0;
    if (chunk == 0 || chunk > MAXBUF) chunk = MAXBUF;
    errno = 0;
    fd = open(path, O_RDONLY);
    if (fd < 0) {
        if (!quiet) printf("PSXT READ open=-1 err=%s path=%s\n", ename(errno), path);
        if (hexout) strcpy(hexout, "-");
        return 0;
    }
    sha_init(&s);
    for (;;) {
        errno = 0;
        r = (int)read(fd, g_buf, chunk);
        e = errno;
        calls++;
        if (r <= 0) break;
        sha_add(&s, g_buf, (unsigned)r);
        total += (unsigned)r;
    }
    close(fd);
    sha_hex(&s, hex);
    if (hexout) strcpy(hexout, hex);
    if (!quiet) {
        printf("PSXT READ open=fd bytes=%u calls=%u lastret=%d err=%s path=%s\n",
               total, calls, r, r < 0 ? ename(e) : "0", path);
        printf("PSXT SHA256 %s\n", hex);
    }
    return total;
}

static int whence_of(char c)
{
    return c == 'S' ? SEEK_SET : c == 'C' ? SEEK_CUR : c == 'E' ? SEEK_END : 99;
}

/* SEEK (read) and WSEEK (write) op lists */
static void do_seek(const char *path, char *ops, int wr)
{
    char *op;
    int fd;
    PAT p;
    errno = 0;
    fd = wr ? open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644) : open(path, O_RDONLY);
    printf("PSXT %s ret=%s err=%s path=%s\n", wr ? "WSEEK" : "SEEK", fd >= 0 ? "fd" : "-1",
           fd >= 0 ? "0" : ename(errno), path);
    if (fd < 0) return;
    pat_init(&p, 'B', 0);
    for (op = strtok(ops, ","); op; op = strtok(NULL, ",")) {
        long r;
        int e;
        errno = 0;
        if (op[0] == 'R' || op[0] == 'W') {
            unsigned n = num(op + 1);
            if (n > MAXBUF) n = MAXBUF;
            if (op[0] == 'W') { pat_fill(&p, g_buf, n); r = (long)write(fd, g_buf, n); }
            else r = (long)read(fd, g_buf, n);
            e = errno;
            printf("PSXT SEEKOP step=%s ret=%ld err=%s\n", op, r, r < 0 ? ename(e) : "0");
            if (op[0] == 'R') {
                SHA s;
                char hex[65];
                sha_init(&s);
                if (r > 0) sha_add(&s, g_buf, (unsigned)r);
                sha_hex(&s, hex);
                printf("PSXT SHA256 %s\n", hex);
            }
        } else if (op[0] == 'S') {
            char *colon = strchr(op, ':');
            long off = strtol(op + 1, NULL, 10);
            int wh = colon ? whence_of(colon[1]) : 99;
            r = (long)lseek(fd, (off_t)off, wh);
            e = errno;
            printf("PSXT SEEKOP step=%s ret=%ld err=%s\n", op, r, r < 0 ? ename(e) : "0");
        } else {
            printf("PSXT SEEKOP step=%s ret=-1 err=BADOP\n", op);
        }
    }
    close(fd);
}

static void do_list(const char *path)
{
    DIR *d;
    struct dirent *e;
    unsigned n = 0;
    errno = 0;
    d = opendir(path);
    if (!d) { printf("PSXT LIST ret=-1 err=%s path=%s\n", ename(errno), path); return; }
    while ((e = readdir(d)) != NULL) {
        n++;
        printf("PSXT ENTRY ino=%u name=%s\n", (unsigned)e->d_ino, e->d_name);
    }
    printf("PSXT LIST ret=0 err=0 count=%u close=%d path=%s\n", n, closedir(d), path);
}

static void do_name(const char *dir, unsigned len)
{
    unsigned n;
    int fd, e;
    if (len > 200) len = 200;
    n = sprintf(g_path, "%s/", dir);
    memset(g_path + n, 'N', len);
    g_path[n + len] = 0;
    errno = 0;
    fd = open(g_path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    e = errno;
    if (fd >= 0) { write(fd, "x", 1); close(fd); }
    printf("PSXT NAME ret=%s err=%s namelen=%u\n", fd >= 0 ? "fd" : "-1", fd >= 0 ? "0" : ename(e), len);
}

static void do_longpath(unsigned len)
{
    struct stat st;
    unsigned i;
    int r;
    if (len > sizeof g_path - 1) len = sizeof g_path - 1;
    /* "/tmp/" then 40-character components separated by '/' */
    strcpy(g_path, "/tmp");
    for (i = strlen(g_path); i < len; i++)
        g_path[i] = (i % 41 == 4 && i != len - 1) ? '/' : 'L';
    g_path[len] = 0;
    errno = 0;
    r = stat(g_path, &st);
    printf("PSXT LONGPATH ret=%d err=%s len=%u\n", r, r ? ename(errno) : "0", len);
}

static void do_fill(const char *dir, unsigned size, unsigned chunk, unsigned max)
{
    static unsigned written[MAXFILL];
    unsigned i, n = 0, bad = 0, total = 0;
    char hex[65], want[65], path[300];
    PAT p;
    SHA s;
    struct stat st;
    int r;
    if (max > MAXFILL) max = MAXFILL;
    for (i = 0; i < max; i++) {
        sprintf(path, "%s/F%03u", dir, i);
        written[i] = do_write("FILLW", path, "WCT", 'R', i + 1, size, chunk, 1);
        n++;
        total += written[i];
        if (written[i] != size) break;
    }
    printf("PSXT FILL files=%u total=%u last_written=%u size=%u full=%d\n",
           n, total, n ? written[n - 1] : 0U, size, n ? written[n - 1] != size : 0);
    for (i = 0; i < n; i++) {
        sprintf(path, "%s/F%03u", dir, i);
        errno = 0;
        r = stat(path, &st);
        if (r != 0 && errno == ENOENT && written[i] == 0) continue;   /* create refused */
        do_read(path, 4096, hex, 1);
        {
            unsigned left = written[i], w;
            pat_init(&p, 'R', i + 1);
            sha_init(&s);
            while (left) {
                w = left > MAXBUF ? MAXBUF : left;
                pat_fill(&p, g_buf, w);
                sha_add(&s, g_buf, w);
                left -= w;
            }
            sha_hex(&s, want);
        }
        if (r || (unsigned)st.st_size != written[i] || strcmp(hex, want)) {
            bad++;
            printf("PSXT FILLBAD i=%u written=%u stat_ret=%d stat_size=%ld sha_ok=%d\n",
                   i, written[i], r, r ? 0L : (long)st.st_size, strcmp(hex, want) == 0);
        }
    }
    printf("PSXT FILLCHECK files=%u bad=%u\n", n, bad);
}

static void do_filln(const char *dir, unsigned max)
{
    unsigned i;
    int fd = 0, e = 0;
    char path[300];
    for (i = 0; i < max; i++) {
        sprintf(path, "%s/I%03u", dir, i);
        errno = 0;
        fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        e = errno;
        if (fd < 0) break;
        write(fd, "i", 1);
        close(fd);
    }
    printf("PSXT FILLN created=%u lastret=%d err=%s\n", i, fd < 0 ? -1 : 0, fd < 0 ? ename(e) : "0");
}

static void do_many(const char *dir, unsigned n)
{
    int fds[80];
    unsigned i, got = 0;
    int e = 0;
    char path[300];
    if (n > 80) n = 80;
    for (i = 0; i < n; i++) {
        sprintf(path, "%s/M%03u", dir, i);
        errno = 0;
        fds[i] = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (fds[i] < 0) { e = errno; break; }
        got++;
    }
    printf("PSXT MANY asked=%u opened=%u err=%s first=%d last=%d\n", n, got,
           got < n ? ename(e) : "0", got ? fds[0] : -1, got ? fds[got - 1] : -1);
    for (i = 0; i < got; i++) close(fds[i]);
}

/* review R102-2: every declared but unsupported call links and fails with
** ENOSYS; creat, fsync, isatty and umask do what osestub.c/osefs.c say */
#define R2(call, var, err) do { errno = 0; var = (call); err = errno; } while (0)
static void do_stubs(const char *path)
{
    struct utimbuf ut;
    char buf[8];
    int r, e, fds[2], fd;
    mode_t m1, m2;
    FILE *fp;

    memset(&ut, 0, sizeof ut);
    R2(dup(3), r, e); printf("PSXT STUB call=dup ret=%d err=%s\n", r, ename(e));
    R2(dup2(3, 4), r, e); printf("PSXT STUB call=dup2 ret=%d err=%s\n", r, ename(e));
    R2(pipe(fds), r, e); printf("PSXT STUB call=pipe ret=%d err=%s\n", r, ename(e));
    R2(ftruncate(3, 0), r, e); printf("PSXT STUB call=ftruncate ret=%d err=%s\n", r, ename(e));
    R2(access(path, F_OK), r, e); printf("PSXT STUB call=access ret=%d err=%s\n", r, ename(e));
    R2(chown(path, 0, 0), r, e); printf("PSXT STUB call=chown ret=%d err=%s\n", r, ename(e));
    R2(link(path, "/tmp/x"), r, e); printf("PSXT STUB call=link ret=%d err=%s\n", r, ename(e));
    R2(symlink(path, "/tmp/x"), r, e); printf("PSXT STUB call=symlink ret=%d err=%s\n", r, ename(e));
    R2((int)readlink(path, buf, sizeof buf), r, e); printf("PSXT STUB call=readlink ret=%d err=%s\n", r, ename(e));
    R2(chmod(path, 0600), r, e); printf("PSXT STUB call=chmod ret=%d err=%s\n", r, ename(e));
    R2(fchmod(3, 0600), r, e); printf("PSXT STUB call=fchmod ret=%d err=%s\n", r, ename(e));
    R2(utime(path, &ut), r, e); printf("PSXT STUB call=utime ret=%d err=%s\n", r, ename(e));
    R2(fileno(stdout), r, e); printf("PSXT STUB call=fileno ret=%d err=%s\n", r, ename(e));
    errno = 0; fp = fdopen(3, "r"); e = errno;
    printf("PSXT STUB call=fdopen ret=%d err=%s\n", fp ? 1 : -1, ename(e));
    /* the calls that work */
    R2(creat(path, 0644), fd, e); printf("PSXT CREAT ret=%s err=%s\n", fd >= 0 ? "fd" : "-1", fd >= 0 ? "0" : ename(e));
    if (fd >= 0) {
        R2((int)write(fd, "abc", 3), r, e); printf("PSXT CWRITE ret=%d err=%s\n", r, r < 0 ? ename(e) : "0");
        R2(fsync(fd), r, e); printf("PSXT FSYNC ret=%d err=%s\n", r, r ? ename(e) : "0");
        R2(isatty(fd), r, e); printf("PSXT ISATTY fd=file ret=%d err=%s\n", r, ename(e));
        close(fd);
    }
    R2(fsync(99), r, e); printf("PSXT FSYNC99 ret=%d err=%s\n", r, ename(e));
    R2(isatty(1), r, e); printf("PSXT ISATTY fd=1 ret=%d err=%s\n", r, ename(e));
    m1 = umask(077);
    m2 = umask(022);
    printf("PSXT UMASK first=%o second=%o\n", (unsigned)m1, (unsigned)m2);
}

static void do_badfd(int fd)
{
    struct stat st;
    char c;
    int r1, e1, r2, e2, r3, e3, r4, e4, r5, e5;
    errno = 0; r1 = close(fd); e1 = errno;
    errno = 0; r2 = (int)read(fd, &c, 1); e2 = errno;
    errno = 0; r3 = (int)write(fd, "x", 1); e3 = errno;
    errno = 0; r4 = (int)lseek(fd, 0, SEEK_SET); e4 = errno;
    errno = 0; r5 = fstat(fd, &st); e5 = errno;
    printf("PSXT BADFD fd=%d close=%d/%s read=%d/%s write=%d/%s lseek=%d/%s fstat=%d/%s\n", fd,
           r1, ename(e1), r2, ename(e2), r3, ename(e3), r4, ename(e4), r5, ename(e5));
}

static unsigned rmtree(const char *dir, unsigned *removed)
{
    DIR *d = opendir(dir);
    struct dirent *e;
    struct stat st;
    char sub[300];
    unsigned bad = 0;
    if (!d) return 1;
    while ((e = readdir(d)) != NULL) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        sprintf(sub, "%s/%s", dir, e->d_name);
        if (stat(sub, &st) == 0 && S_ISDIR(st.st_mode)) bad += rmtree(sub, removed);
        else if (unlink(sub)) bad++;
        else (*removed)++;
    }
    closedir(d);
    if (rmdir(dir)) bad++; else (*removed)++;
    return bad;
}

/* ------------------------------------------------------------ main */
int main(int argc, char **argv)
{
    char line[400], *cmd, *a1, *a2, *a3, *a4, *a5, cwd[300];
    int rc, bad = 0, r;
    unsigned ncmd = 0;
    struct stat st;

    printf("PSXT RUN %s\n", argc > 1 ? argv[1] : "-");
    rc = clib_apf_setup(argv[0]);
    printf("PSXT AUTH rc=%d isauth=%d\n", rc, __isauth());

    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\n")] = 0;
        cmd = strtok(line, " ");
        if (!cmd || *cmd == '*') continue;
        printf("PSXT CMD n=%u\n", ++ncmd);      /* the host pairs results with commands */
        a1 = strtok(NULL, " "); a2 = strtok(NULL, " "); a3 = strtok(NULL, " ");
        a4 = strtok(NULL, " "); a5 = strtok(NULL, " ");
        errno = 0;
        if (!strcmp(cmd, "ID")) printf("PSXT ID %s\n", a1 ? a1 : "");
        else if (!strcmp(cmd, "OPEN") && a2) do_open(a1, a2);
        else if (!strcmp(cmd, "WRITE") && a5) do_write("WRITE", a1, a2, *a3, num(a4), num(a5),
                                                       num(strtok(NULL, " ")), 0);
        else if (!strcmp(cmd, "READ") && a1) do_read(a1, num(a2), NULL, 0);
        else if (!strcmp(cmd, "SEEK") && a2) do_seek(a1, a2, 0);
        else if (!strcmp(cmd, "WSEEK") && a2) do_seek(a1, a2, 1);
        else if (!strcmp(cmd, "STAT") && a1) { r = stat(a1, &st); print_stat("STAT", a1, r, errno, &st); }
        else if (!strcmp(cmd, "FSTAT") && a1) {
            int fd = open(a1, O_RDONLY);
            if (fd < 0) printf("PSXT FSTAT ret=-1 err=%s open=-1 path=%s\n", ename(errno), a1);
            else { r = fstat(fd, &st); print_stat("FSTAT", a1, r, errno, &st); close(fd); }
        }
        else if (!strcmp(cmd, "MKDIR") && a1) { r = mkdir(a1, 0755); printf("PSXT MKDIR ret=%d err=%s path=%s\n", r, r ? ename(errno) : "0", a1); }
        else if (!strcmp(cmd, "RMDIR") && a1) { r = rmdir(a1); printf("PSXT RMDIR ret=%d err=%s path=%s\n", r, r ? ename(errno) : "0", a1); }
        else if (!strcmp(cmd, "UNLINK") && a1) { r = unlink(a1); printf("PSXT UNLINK ret=%d err=%s path=%s\n", r, r ? ename(errno) : "0", a1); }
        else if (!strcmp(cmd, "CHDIR") && a1) { r = chdir(a1); printf("PSXT CHDIR ret=%d err=%s path=%s\n", r, r ? ename(errno) : "0", a1); }
        else if (!strcmp(cmd, "GETCWD") && a1) {
            unsigned n = num(a1);
            char *p;
            if (n > sizeof cwd) n = sizeof cwd;
            p = getcwd(cwd, n);
            printf("PSXT GETCWD ret=%s err=%s size=%u cwd=%s\n", p ? "ok" : "null", p ? "0" : ename(errno), n, p ? cwd : "-");
        }
        else if (!strcmp(cmd, "LIST") && a1) do_list(a1);
        else if (!strcmp(cmd, "NAME") && a2) do_name(a1, num(a2));
        else if (!strcmp(cmd, "LONGPATH") && a1) do_longpath(num(a1));
        else if (!strcmp(cmd, "FILL") && a4) do_fill(a1, num(a2), num(a3), num(a4));
        else if (!strcmp(cmd, "FILLN") && a2) do_filln(a1, num(a2));
        else if (!strcmp(cmd, "MANY") && a2) do_many(a1, num(a2));
        else if (!strcmp(cmd, "BADFD") && a1) do_badfd(atoi(a1));
        else if (!strcmp(cmd, "STUBS") && a1) do_stubs(a1);
        else if (!strcmp(cmd, "RMTREE") && a1) {
            unsigned removed = 0, failed = rmtree(a1, &removed);
            printf("PSXT RMTREE removed=%u failed=%u path=%s\n", removed, failed, a1);
        }
        else if (!strcmp(cmd, "TERM")) { ose_fs_term(); printf("PSXT TERM active=%d\n", ose_fs_active()); }
        else { printf("PSXT BADCMD %s\n", cmd); bad = 1; }
        fflush(stdout);
    }
    printf("PSXT ACTIVE active=%d\n", ose_fs_active());
    ose_fs_term();
    printf("PSXT END bad=%d\n", bad);
    return bad ? 16 : 0;
}
