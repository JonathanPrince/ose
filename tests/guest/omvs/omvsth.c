/* omvsth.c - OSE-104 file hooks of the OMVST test build only. SINGLE-USER
** LAB ONLY (ADR 0009). Test code: linked into OMVST, never into OMVS.
**
** The shell has no redirection, so the guest test makes its input files
** with these hooks, which run like built-ins inside the shell's SVC 244
** window and use only the OSE-102 layer:
**   _mkfile path n   n text lines "line 1" ... "line n", each ended by '\n'
**   _mkbin path n    n bytes, byte i = i mod 256 (pattern B of OSE-006/102:
**                    every byte value, X'00', X'15' and X'25' included)
**   _sha path        OMVST SHA path BYTES=n, then OMVST H=sha256 hex, of
**                    the file's bytes
** The host computes the expected sha256 of pattern B itself.
*/
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <ose/fs.h>
#include "omvs.h"

static char g_msg[OMVS_LINE_MAX + 120];

/* sha256: the same code as tests/guest/posix/posixt.c (OSE-102), copied
** because the test programs are built separately. */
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
        out[2 * i] = hexd[byte >> 4];
        out[2 * i + 1] = hexd[byte & 15];
    }
    out[64] = '\0';
}

static int fail(const char *hook, const char *path)
{
    sprintf(g_msg, "OMVST %s %.200s ERR=%s", hook, path, ose_strerror(errno));
    cmd_out(g_msg);
    return 1;
}

int th_mkfile(int argc, char **argv)
{
    char line[40];
    int fd, i, n;

    if (argc != 3)
        return 2;
    n = atoi(argv[2]);
    fd = open(argv[1], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return fail("MKFILE", argv[1]);
    for (i = 1; i <= n; i++) {
        sprintf(line, "line %d\n", i);
        if (write(fd, line, strlen(line)) != (int)strlen(line)) {
            close(fd);
            return fail("MKFILE", argv[1]);
        }
    }
    if (close(fd) != 0)
        return fail("MKFILE", argv[1]);
    sprintf(g_msg, "OMVST MKFILE %.200s LINES=%d", argv[1], n);
    cmd_out(g_msg);
    return 0;
}

int th_mkbin(int argc, char **argv)
{
    static unsigned char buf[4096];
    long n, done = 0;
    int fd, k, i;

    if (argc != 3)
        return 2;
    n = atol(argv[2]);
    fd = open(argv[1], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return fail("MKBIN", argv[1]);
    while (done < n) {
        k = n - done > (long)sizeof buf ? (int)sizeof buf : (int)(n - done);
        for (i = 0; i < k; i++)
            buf[i] = (unsigned char)((done + i) & 0xFF);
        if (write(fd, buf, k) != k) {
            close(fd);
            return fail("MKBIN", argv[1]);
        }
        done += k;
    }
    if (close(fd) != 0)
        return fail("MKBIN", argv[1]);
    sprintf(g_msg, "OMVST MKBIN %.200s BYTES=%ld", argv[1], n);
    cmd_out(g_msg);
    return 0;
}

int th_sha(int argc, char **argv)
{
    static unsigned char buf[4096];
    char hex[65];
    SHA s;
    long total = 0;
    int fd, n;

    if (argc != 2)
        return 2;
    fd = open(argv[1], O_RDONLY);
    if (fd < 0)
        return fail("SHA", argv[1]);
    sha_init(&s);
    while ((n = read(fd, buf, sizeof buf)) > 0) {
        sha_add(&s, buf, n);
        total += n;
    }
    close(fd);
    if (n < 0)
        return fail("SHA", argv[1]);
    sha_hex(&s, hex);
    /* two lines: a 3270 line holds 80 characters */
    sprintf(g_msg, "OMVST SHA %.60s BYTES=%ld", argv[1], total);
    cmd_out(g_msg);
    sprintf(g_msg, "OMVST H=%s", hex);
    cmd_out(g_msg);
    return 0;
}
