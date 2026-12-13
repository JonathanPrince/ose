/* PIPEW / PIPER - OSE-204 test command for the bounded pipe. SINGLE-USER
** LAB ONLY (ADR 0009). Test library and the OMVST test registry only
** (/bin/pipew, /bin/piper: one source linked under two names, because one
** module runs at most once at a time, OSE-203 design §4). OSE-209: also
** linked as PIPEC1, PIPEC2 and PIPEC3 (/bin/pipec1..3), so that a 5-stage
** foreground job has 5 distinct modules (design note 2026-12-13 §6). Linked with the
** OSE file layer (src/libose), so read(0), write(1), close and pipe() are
** libose's; output goes through TPUT (src/omvs/omvsterm.c), never through
** the pipe. Design: docs/research/2026-12-10-bounded-pipe-design.md §8.
**
**   pipew w [n=BYTES] [seed=S] [chunk=C] [abend=K] [hold=S]
**     writes BYTES (default 65536) of a seeded pattern to fd 1 in writes of
**     C bytes (default 1000), then closes fd 1 and prints
**       <T> SHA=<sha256 of the bytes written>
**       <T> W DONE BYTES=n US=<microseconds from the first write to the close>
**     or, when a write fails, <T> W ERR=<errno> AT=<bytes written>.
**     abend=K: ABEND U0204 once at least K bytes are written.
**     cseam=K: once at least K bytes are written, sleeps 2 s (the reader
**       drains the pipe and waits), prints <T> W CSEAM AT=n and closes fd 1
**       with libose's test seam armed: ABEND U3909 after the closed flag,
**       before the reader is woken (R204-10).
**   piper r [chunk=C] [sleep=S] [close=K] [abend=K] [hold=S]
**     reads fd 0 in reads of C bytes (default 700) until read returns 0,
**     then prints <T> SHA=... and <T> R EOF BYTES=n (or R ERR=<errno>).
**     sleep=S: before the first read, sleeps S seconds, printing ASCBEJST
**       before and after (<T> EJST0= / EJST1=, 16 hex digits; ASCB+X'40',
**       maclib370 IHAASCB) and the elapsed time (<T> SLEPT US=n).
**     close=K: after K bytes, closes fd 0, sleeps 3 s and returns.
**     abend=K: ABEND U0204 once at least K bytes are read.
**     cseam=K: once at least K bytes are read, sleeps 2 s (the writer fills
**       the pipe and waits), prints <T> R CSEAM AT=n and closes fd 0 with
**       the seam armed: ABEND U3909 before the writer is woken (R204-10).
**   hold=S (both): after the first pipe call, prints <T> GRT=<address of
**     this program's grt->grtexit, the atexit lock, hex> and sleeps S s, so
**     that the shell can testlock() it while this program runs (EXP-004
**     oracle). GRT= is printed after the first pipe call in every mode.
**   pipew self: the in-program pipe (design §8): pipe(), write 4096 bytes,
**     read them back, close the write end: read 0; a second pipe(), close
**     the read end: write fails EPIPE. Prints <T> SELF ... OK=0|1.
**   pipew own end=ret|exit|abend [nopipe=1]: pipe() and leave both ends
**     open, then return 0, exit(3) or ABEND U0204 (R204-4). nopipe=1: the
**     same without the pipe() (the residue control).
**   pipec c [id=N] [chunk=C] [abend=K]  (OSE-209, any of the names)
**     copies fd 0 to fd 1 in reads of C bytes (default 900) until read
**     returns 0, then closes fd 1 and prints <T> SHA=<sha256 of the bytes
**     that passed> and <T> C EOF BYTES=n; a failed read or write prints
**     <T> C ERR=<errno> AT=n OP=R|W. abend=K: ABEND U0204 once at least K
**     bytes have passed.
** <T> is the role tag: PIPEW for w, self and own; PIPER for r; PIPEC<N>
** for c (N from id=, default 1).
*/
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include <mvs/crt.h>
#include <mvs/recovery.h>
#include "omvs.h"
#include "osepfd.h"                   /* opfd_seam (-DOSE_PFD_SEAM) */

static char g_msg[OMVS_LINE_MAX + 40];
static const char *g_tag = "PIPEW";
static unsigned char g_buf[8192];

static void out(void)
{
    term_put(g_msg);
}

/* ---- sha256: the same code as tests/guest/omvs/omvsth.c (OSE-104),
** copied because the test programs are built separately. */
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

static void sha_hex(SHA *s, char *hex)
{
    static const char hexd[] = "0123456789abcdef";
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
    sha_add(s, len, 8);
    for (i = 0; i < 32; i++) {
        unsigned char byte = (unsigned char)(s->h[i / 4] >> (24 - 8 * (i % 4)));
        hex[2 * i] = hexd[byte >> 4];
        hex[2 * i + 1] = hexd[byte & 15];
    }
    hex[64] = '\0';
}

static void sha_out(SHA *s)
{
    char hex[65];

    sha_hex(s, hex);
    sprintf(g_msg, "%s SHA=%s", g_tag, hex);
    out();
}

/* ---- options "key=value" */
static long opt(int argc, char **argv, const char *key, long dflt)
{
    unsigned n = strlen(key);
    int i;

    for (i = 2; i < argc; i++)
        if (strncmp(argv[i], key, n) == 0 && argv[i][n] == '=')
            return atol(argv[i] + n + 1);
    return dflt;
}

static const char *sopt(int argc, char **argv, const char *key)
{
    unsigned n = strlen(key);
    int i;

    for (i = 2; i < argc; i++)
        if (strncmp(argv[i], key, n) == 0 && argv[i][n] == '=')
            return argv[i] + n + 1;
    return "";
}

/* ---- the machine */

/* Microseconds of the TOD clock, mod 2^32 (bit 51 = 1 microsecond). */
static unsigned tod_us(void)
{
    unsigned tod[2];

    __asm__("STCK\t0(%0)" : : "r"(tod) : "memory");
    return (tod[0] << 20) | (tod[1] >> 12);
}

static int read_ejst(unsigned *v)
{
    unsigned char *ascb = (unsigned char *)(*(unsigned *)0x224 & 0x00FFFFFFU);   /* PSAAOLD */

    v[0] = *(unsigned *)(ascb + 0x40);                                          /* ASCBEJST */
    v[1] = *(unsigned *)(ascb + 0x44);
    return 0;
}

static void ejst(const char *at)
{
    unsigned v[2] = {0, 0};
    int code = try(read_ejst, v);

    sprintf(g_msg, "%s EJST%s=%08X%08X TRY=%06X", g_tag, at, v[0], v[1], (unsigned)code & 0xFFFFFFU);
    out();
}

static void abend(void)
{
    __asm__("ABEND\t204" : : : "0", "1", "14", "15", "memory");
}

/* R204-10: libose's close seam (built with -DOSE_PFD_SEAM). */
static void seam_abend(void)
{
    __asm__("ABEND\t3909" : : : "0", "1", "14", "15", "memory");
}

static void seam_close(int fd, const char *what, long done)
{
    sleep(2);
    sprintf(g_msg, "%s %s CSEAM AT=%ld", g_tag, what, done);
    out();
    opfd_seam = seam_abend;
    close(fd);
    opfd_seam = 0;                      /* not reached */
}

static int g_held;

/* After the first pipe call: the atexit lock's address, then the hold. */
static void first_use(int argc, char **argv)
{
    CLIBGRT *grt = __grtget();
    long hold = opt(argc, argv, "hold", 0);

    if (g_held)
        return;
    g_held = 1;
    sprintf(g_msg, "%s GRT=%08X HOLD=%ld", g_tag, grt ? (unsigned)&grt->grtexit : 0U, hold);
    out();
    if (hold > 0)
        sleep((unsigned)hold);
}

/* The test pattern: a linear congruential generator, byte = bits 16-23. */
static unsigned g_seed;

static void pattern(unsigned char *p, unsigned n)
{
    while (n--) {
        g_seed = g_seed * 1103515245U + 12345U;
        *p++ = (unsigned char)(g_seed >> 16);
    }
}

static int writer(int argc, char **argv)
{
    long total = opt(argc, argv, "n", 65536), at = opt(argc, argv, "abend", -1);
    long chunk = opt(argc, argv, "chunk", 1000), done = 0, k, cs = opt(argc, argv, "cseam", -1);
    unsigned t0 = 0, t1;
    ssize_t w;
    SHA s;

    if (chunk < 1 || chunk > (long)sizeof g_buf)
        chunk = 1000;
    g_seed = (unsigned)opt(argc, argv, "seed", 1);
    sha_init(&s);
    while (done < total) {
        k = total - done < chunk ? total - done : chunk;
        pattern(g_buf, (unsigned)k);
        if (done == 0)
            t0 = tod_us();
        w = write(1, g_buf, (size_t)k);
        first_use(argc, argv);
        if (w < 0) {
            sprintf(g_msg, "%s W ERR=%d AT=%ld", g_tag, errno, done);
            out();
            sha_out(&s);
            return 2;
        }
        sha_add(&s, g_buf, (unsigned)w);
        done += w;
        if (w < k) {
            sprintf(g_msg, "%s W SHORT=%ld AT=%ld", g_tag, (long)w, done);
            out();
        }
        if (at >= 0 && done >= at) {
            sprintf(g_msg, "%s W ABEND AT=%ld", g_tag, done);
            out();
            abend();
        }
        if (cs >= 0 && done >= cs)
            seam_close(1, "W", done);
    }
    close(1);
    t1 = tod_us();
    sha_out(&s);
    sprintf(g_msg, "%s W DONE BYTES=%ld US=%u", g_tag, done, t1 - t0);
    out();
    return 0;
}

static int reader(int argc, char **argv)
{
    long chunk = opt(argc, argv, "chunk", 700), sl = opt(argc, argv, "sleep", 0);
    long cl = opt(argc, argv, "close", -1), at = opt(argc, argv, "abend", -1), done = 0;
    long cs = opt(argc, argv, "cseam", -1);
    unsigned t0, t1;
    ssize_t r;
    SHA s;

    g_tag = "PIPER";
    if (chunk < 1 || chunk > (long)sizeof g_buf)
        chunk = 700;
    sha_init(&s);
    if (sl > 0) {
        ejst("0");
        t0 = tod_us();
        sleep((unsigned)sl);
        t1 = tod_us();
        ejst("1");
        sprintf(g_msg, "%s SLEPT US=%u", g_tag, t1 - t0);
        out();
    }
    for (;;) {
        r = read(0, g_buf, (size_t)chunk);
        first_use(argc, argv);
        if (r < 0) {
            sprintf(g_msg, "%s R ERR=%d AT=%ld", g_tag, errno, done);
            out();
            sha_out(&s);
            return 2;
        }
        if (r == 0)
            break;
        sha_add(&s, g_buf, (unsigned)r);
        done += r;
        if (cl >= 0 && done >= cl) {
            sprintf(g_msg, "%s R CLOSE AT=%ld RC=%d", g_tag, done, close(0));
            out();
            sleep(3);
            return 0;
        }
        if (at >= 0 && done >= at) {
            sprintf(g_msg, "%s R ABEND AT=%ld", g_tag, done);
            out();
            abend();
        }
        if (cs >= 0 && done >= cs)
            seam_close(0, "R", done);
    }
    sha_out(&s);
    sprintf(g_msg, "%s R EOF BYTES=%ld", g_tag, done);
    out();
    return 0;
}

/* OSE-209: a filter stage (fd 0 -> fd 1). */
static int copier(int argc, char **argv)
{
    static char tag[12];
    long chunk = opt(argc, argv, "chunk", 900), at = opt(argc, argv, "abend", -1), done = 0;
    ssize_t r, w;
    SHA s;

    sprintf(tag, "PIPEC%.4s", sopt(argc, argv, "id")[0] ? sopt(argc, argv, "id") : "1");
    g_tag = tag;
    if (chunk < 1 || chunk > (long)sizeof g_buf)
        chunk = 900;
    sha_init(&s);
    for (;;) {
        r = read(0, g_buf, (size_t)chunk);
        if (r < 0) {
            sprintf(g_msg, "%s C ERR=%d AT=%ld OP=R", g_tag, errno, done);
            out();
            sha_out(&s);
            return 2;
        }
        if (r == 0)
            break;
        w = write(1, g_buf, (size_t)r);
        if (w != r) {
            sprintf(g_msg, "%s C ERR=%d AT=%ld OP=W", g_tag, w < 0 ? errno : 0, done);
            out();
            sha_out(&s);
            return 2;
        }
        sha_add(&s, g_buf, (unsigned)r);
        done += r;
        if (at >= 0 && done >= at) {
            sprintf(g_msg, "%s C ABEND AT=%ld", g_tag, done);
            out();
            abend();
        }
    }
    close(1);
    sha_out(&s);
    sprintf(g_msg, "%s C EOF BYTES=%ld", g_tag, done);
    out();
    return 0;
}

/* The in-program pipe (design §8 "in-program"). */
static int self(int argc, char **argv)
{
    int fds[2], ok = 1, rc, e;
    long n;
    struct stat st;
    unsigned i;

    if (pipe(fds) != 0) {
        sprintf(g_msg, "%s SELF PIPE ERR=%d OK=0", g_tag, errno);
        out();
        return 2;
    }
    first_use(argc, argv);
    g_seed = 7;
    pattern(g_buf, 4096);
    n = (long)write(fds[1], g_buf, 4096);
    ok &= n == 4096;
    rc = fstat(fds[0], &st);
    sprintf(g_msg, "%s SELF FDS=%d,%d W=%ld FSTAT=%d FIFO=%d SIZE=%ld", g_tag, fds[0], fds[1], n, rc,
            S_ISFIFO(st.st_mode) ? 1 : 0, (long)st.st_size);
    out();
    ok &= rc == 0 && S_ISFIFO(st.st_mode) && st.st_size == 4096;
    n = (long)read(fds[0], g_buf + 4096, 4096);
    for (i = 0; i < 4096 && n == 4096; i++)
        if (g_buf[i] != g_buf[4096 + i])
            break;
    ok &= n == 4096 && i == 4096;
    e = lseek(fds[0], 0, SEEK_SET) < 0 ? errno : 0;
    ok &= e == ESPIPE;
    close(fds[1]);
    n = (long)read(fds[0], g_buf, 100);
    sprintf(g_msg, "%s SELF R=%ld SAME=%d SEEK=%d EOF=%ld", g_tag, (long)4096, i == 4096, e, n);
    out();
    ok &= n == 0;
    close(fds[0]);
    if (pipe(fds) != 0) {
        sprintf(g_msg, "%s SELF PIPE2 ERR=%d OK=0", g_tag, errno);
        out();
        return 2;
    }
    close(fds[0]);
    n = (long)write(fds[1], g_buf, 10);
    e = n < 0 ? errno : 0;
    close(fds[1]);
    ok &= n == -1 && e == EPIPE;
    sprintf(g_msg, "%s SELF EPIPE W=%ld ERRNO=%d OK=%d", g_tag, n, e, ok);
    out();
    return ok ? 0 : 1;
}

/* A pipe() left open at the program's end (R204-4). */
static int own(int argc, char **argv)
{
    const char *end = sopt(argc, argv, "end");
    int fds[2] = {-1, -1};

    if (!opt(argc, argv, "nopipe", 0)) {
        if (pipe(fds) != 0) {
            sprintf(g_msg, "%s OWN PIPE ERR=%d", g_tag, errno);
            out();
            return 2;
        }
        first_use(argc, argv);
        write(fds[1], "abc", 3);
    }
    sprintf(g_msg, "%s OWN FDS=%d,%d END=%.8s", g_tag, fds[0], fds[1], end);
    out();
    if (strcmp(end, "exit") == 0)
        exit(3);
    if (strcmp(end, "abend") == 0)
        abend();
    return 0;
}

int main(int argc, char **argv)
{
    const char *role = argc > 1 ? argv[1] : "";

    if (strcmp(role, "w") == 0)
        return writer(argc, argv);
    if (strcmp(role, "r") == 0)
        return reader(argc, argv);
    if (strcmp(role, "self") == 0)
        return self(argc, argv);
    if (strcmp(role, "own") == 0)
        return own(argc, argv);
    if (strcmp(role, "c") == 0)
        return copier(argc, argv);
    sprintf(g_msg, "%s USAGE w|r|self|own|c", g_tag);
    out();
    return 2;
}
