/* UFSTEST - OSE-006 UFSD guest test client (test program only).
**
** Linked with libufs from the pinned UFSD source (ufsd 1.5.2, 1a63bf52;
** dependencies.lock.json). It authorizes itself through RAKF SVC 244 the
** way upstream's LIBUFTST does (clib_apf_setup), opens one UFSD session,
** then runs the commands in SYSIN, one per line, and prints one line per
** result to SYSPRINT, each starting "UFST ". tests/guest/ufsd/ufsd_guest.py
** builds the decks and parses those lines; the expected sha256 values are
** computed on the host from the same pattern definitions (pattern.py).
**
** Commands (paths are UFS paths, at most 255 characters):
**   ID text                         echo a label
**   STAT path                       ufs_stat
**   MKDIR path | RMDIR path | REMOVE path | CD path
**   WRITE path pat seed size chunk  fopen "w", fwrite size bytes in chunks
**   APPEND path pat seed size       fopen "a" (libufs: any non-r mode truncates)
**   READ path chunk                 fopen "r", fread to EOF; bytes and sha256
**   SEEK path offset whence         fopen "r", ufs_fseek; rc
**   LIST path                       diropen/dirread, one ENTRY line each
**   DEEP base depth namelen         nested mkdir until depth or the first error
**   NAME dir len                    create a file whose name has len characters
**   FILL dir size chunk max         write files until a write fails or max;
**                                   then stat and read back every file
**   LOOP path tag n chunk delayms   one open, n chunks of tag records, sleeps
**   CHECKLOOP path chunk            read back a LOOP file: chunks per tag, bad
**                                   (torn) chunks, misplaced chunks (counter != index)
**   SESSIONS n                      open up to n more sessions, then free them
**   RMTREE dir                      remove a directory tree (files, then dirs)
**   HOLD path                       open for write, write 100 bytes, then ABEND
**   SLEEP seconds
** Kept handles (OSE-020, G-6: a handle that stays open across an operator
** command; slots 0-3):
**   KEEP slot path mode             ufs_fopen with mode r or w, kept open
**   KREAD slot size                 fread up to size bytes from the handle
**   KWRITE slot pat seed size       fwrite size pattern bytes to the handle
**   KCLOSE slot                     ufs_fclose
**   PAUSE seconds                   WTO UFST904I PAUSE, then sleep: the host
**                                   issues its operator command meanwhile
** Patterns: B (byte i = i mod 256, so NULs and every value), R (xorshift32
** from seed, low byte per step), Z (all X'00').
**
** Exit: 0 if every command was understood; 12 when authorization or the
** session failed; 16 on a bad command. PARM: a label, printed first as
** "UFST RUN label" so the host finds this run's lines in the spool. Command results are data, not exit
** codes: a failing UFSD operation is recorded and the program goes on. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <mvs/apf.h>
#include <mvs/wto.h>
#include "libufs.h"
#include "ufsdrc.h"

#define MAXBUF 8192U
#define MAXFILL 400

static unsigned char g_buf[MAXBUF];
static char g_path[512];
static UFS *g_ufs;

/* ------------------------------------------------------------ sha256 */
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

static int lastrc(void) { return ufs_last_rc(g_ufs); }

static void print_stat(const char *what, const char *path, int rc, UFSDLIST *st)
{
    if (rc == 0)
        printf("UFST %s rc=0 attr=%s size=%u ino=%u nlink=%u owner=%s group=%s pathlen=%u path=%.40s\n",
               what, st->attr, st->filesize, st->inode_number, (unsigned)st->nlink,
               st->owner, st->group, (unsigned)strlen(path), path);
    else
        printf("UFST %s rc=%d pathlen=%u path=%.40s\n", what, rc, (unsigned)strlen(path), path);
}

/* write size bytes of a pattern, chunked; one result line */
static unsigned do_write(const char *op, const char *path, const char *mode, char kind,
                         unsigned seed, unsigned size, unsigned chunk, int quiet)
{
    UFSFILE *fp;
    PAT p;
    SHA s;
    char hex[65];
    unsigned done = 0, want, got = 0, calls = 0;
    int err = 0, ferr;
    if (chunk == 0 || chunk > MAXBUF) chunk = MAXBUF;
    fp = ufs_fopen(g_ufs, path, mode);
    if (!fp) {
        printf("UFST %s rc=%d open=fail size=%u path=%s\n", op, lastrc(), size, path);
        return 0;
    }
    pat_init(&p, kind, seed);
    sha_init(&s);
    while (done < size) {
        want = size - done;
        if (want > chunk) want = chunk;
        pat_fill(&p, g_buf, want);
        got = ufs_fwrite(g_buf, 1, want, fp);
        calls++;
        if (got) sha_add(&s, g_buf, got);
        done += got;
        if (got != want) { err = 1; break; }
    }
    ufs_fsync(fp);
    ferr = ufs_ferror(fp);
    {
        int e = fp->error;
        ufs_fclose(&fp);
        sha_hex(&s, hex);
        if (!quiet || err || ferr) {
            printf("UFST %s rc=%d req=%u wr=%u calls=%u short=%d ferr=%d path=%s\n",
                   op, e, size, done, calls, err, ferr, path);
            printf("UFST SHA256 %s\n", hex);
        }
    }
    return done;
}

static unsigned do_read(const char *path, unsigned chunk, char *hexout, int quiet)
{
    UFSFILE *fp;
    SHA s;
    char hex[65];
    unsigned total = 0, got, calls = 0;
    int e;
    if (chunk == 0 || chunk > MAXBUF) chunk = MAXBUF;
    fp = ufs_fopen(g_ufs, path, "r");
    if (!fp) {
        if (!quiet) printf("UFST READ rc=%d open=fail path=%s\n", lastrc(), path);
        if (hexout) strcpy(hexout, "-");
        return 0;
    }
    sha_init(&s);
    for (;;) {
        got = ufs_fread(g_buf, 1, chunk, fp);
        calls++;
        if (got) { sha_add(&s, g_buf, got); total += got; }
        if (got < chunk) break;
    }
    e = fp->error;
    {
        int eof = ufs_feof(fp), ferr = ufs_ferror(fp);
        ufs_fclose(&fp);
        sha_hex(&s, hex);
        if (hexout) strcpy(hexout, hex);
        if (!quiet) {
            printf("UFST READ rc=%d bytes=%u calls=%u eof=%d ferr=%d path=%s\n",
                   e, total, calls, eof, ferr, path);
            printf("UFST SHA256 %s\n", hex);
        }
    }
    return total;
}

static void do_list(const char *path)
{
    UFSDDESC *d = ufs_diropen(g_ufs, path, NULL);
    UFSDLIST *e;
    unsigned n = 0;
    if (!d) { printf("UFST LIST rc=%d path=%s\n", lastrc(), path); return; }
    while ((e = ufs_dirread(d)) != NULL) {
        n++;
        printf("UFST ENTRY attr=%s size=%u ino=%u namelen=%u name=%s\n",
               e->attr, e->filesize, e->inode_number, (unsigned)strlen(e->name), e->name);
    }
    ufs_dirclose(&d);
    printf("UFST LIST rc=0 count=%u path=%s\n", n, path);
}

static void do_deep(const char *base, unsigned depth, unsigned namelen)
{
    unsigned i, len;
    int rc = 0;
    if (namelen < 1) namelen = 1;
    if (namelen > 80) namelen = 80;
    strcpy(g_path, base);
    for (i = 1; i <= depth; i++) {
        len = strlen(g_path);
        if (len + 1 + namelen >= sizeof g_path - 1) { rc = -2; break; }
        g_path[len] = '/';
        memset(g_path + len + 1, 'A' + (i % 26), namelen);
        g_path[len + 1 + namelen] = 0;
        rc = ufs_mkdir(g_ufs, g_path);
        if (rc) break;
    }
    if (rc) {
        printf("UFST DEEP rc=%d made=%u namelen=%u failed_pathlen=%u\n", rc, i - 1, namelen,
               (unsigned)strlen(g_path));
        if (rc != -2) g_path[strlen(g_path) - namelen - 1] = 0;
    } else {
        printf("UFST DEEP rc=0 made=%u namelen=%u pathlen=%u\n", depth, namelen, (unsigned)strlen(g_path));
    }
    /* the deepest directory that exists: stat it, and list its parent */
    {
        UFSDLIST st;
        int src = ufs_stat(g_ufs, g_path, &st);
        print_stat("DEEPSTAT", g_path, src, &st);
    }
}

static void do_name(const char *dir, unsigned len)
{
    UFSFILE *fp;
    UFSDLIST st;
    unsigned n;
    int rc;
    if (len > 200) len = 200;
    n = sprintf(g_path, "%s/", dir);
    memset(g_path + n, 'N', len);
    g_path[n + len] = 0;
    fp = ufs_fopen(g_ufs, g_path, "w");
    if (!fp) { printf("UFST NAME rc=%d namelen=%u\n", lastrc(), len); return; }
    ufs_fputs("x", fp);
    ufs_fclose(&fp);
    rc = ufs_stat(g_ufs, g_path, &st);
    printf("UFST NAME rc=0 namelen=%u stat_rc=%d stat_namelen=%u\n", len, rc,
           rc ? 0U : (unsigned)strlen(st.name));
}

static void do_fill(const char *dir, unsigned size, unsigned chunk, unsigned max)
{
    static unsigned written[MAXFILL];
    unsigned i, n = 0, bad = 0, total = 0;
    char hex[65], want[65], path[300];
    PAT p;
    SHA s;
    UFSDLIST st;
    int src;
    if (max > MAXFILL) max = MAXFILL;
    for (i = 0; i < max; i++) {
        sprintf(path, "%s/F%03u", dir, i);
        written[i] = do_write("FILLW", path, "w", 'R', i + 1, size, chunk, 1);
        n++;
        total += written[i];
        if (written[i] != size) break;
    }
    printf("UFST FILL files=%u total=%u last_written=%u size=%u full=%d\n",
           n, total, n ? written[n - 1] : 0U, size, n ? written[n - 1] != size : 0);
    /* every file: stat size and content must be what the writer was told */
    for (i = 0; i < n; i++) {
        sprintf(path, "%s/F%03u", dir, i);
        src = ufs_stat(g_ufs, path, &st);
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
        /* a create the server refused (written 0, no such file) is not a
        ** truncated file: the writer was told it failed */
        if (written[i] == 0 && src == UFSD_RC_NOFILE) continue;
        if (src || st.filesize != written[i] || strcmp(hex, want)) {
            bad++;
            printf("UFST FILLBAD i=%u written=%u stat_rc=%d stat_size=%u sha_ok=%d\n",
                   i, written[i], src, src ? 0U : st.filesize, strcmp(hex, want) == 0);
        }
    }
    printf("UFST FILLCHECK files=%u bad=%u\n", n, bad);
}

/* LOOP records: chunk bytes, first byte the tag, then the counter in
** decimal, the rest filled with the tag. CHECKLOOP counts them. */
static void do_loop(const char *path, char tag, unsigned n, unsigned chunk, unsigned delayms)
{
    UFSFILE *fp;
    unsigned i, got, done = 0;
    if (chunk < 16) chunk = 16;
    if (chunk > MAXBUF) chunk = MAXBUF;
    fp = ufs_fopen(g_ufs, path, "w");
    if (!fp) { printf("UFST LOOP rc=%d open=fail tag=%c path=%s\n", lastrc(), tag, path); return; }
    wtof("UFST900I LOOP %c STARTED", tag);
    for (i = 0; i < n; i++) {
        memset(g_buf, tag, chunk);
        sprintf((char *)g_buf + 1, "%08u", i);
        g_buf[9] = (unsigned char)tag;
        got = ufs_fwrite(g_buf, 1, chunk, fp);
        done += got;
        if (got != chunk) break;
        if (delayms) usleep(delayms * 1000U);
    }
    {
        int e = fp->error, ferr;
        ufs_fsync(fp);
        ferr = ufs_ferror(fp);
        if (!e) e = fp->error;
        ufs_fclose(&fp);
        printf("UFST LOOP rc=%d tag=%c chunks=%u of=%u bytes=%u ferror=%d path=%s\n",
               e, tag, i, n, done, ferr, path);
        wtof("UFST901I LOOP %c ENDED RC=%d CHUNKS=%u", tag, e, i);
    }
}

static void do_checkloop(const char *path, unsigned chunk)
{
    UFSFILE *fp;
    unsigned counts[256], got, total = 0, bad = 0, k, chunks = 0, seq, misplaced = 0;
    int c;
    memset(counts, 0, sizeof counts);
    if (chunk < 16) chunk = 16;
    if (chunk > MAXBUF) chunk = MAXBUF;
    fp = ufs_fopen(g_ufs, path, "r");
    if (!fp) { printf("UFST CHECKLOOP rc=%d open=fail path=%s\n", lastrc(), path); return; }
    for (;;) {
        got = ufs_fread(g_buf, 1, chunk, fp);
        total += got;
        if (got == 0) break;
        chunks++;
        c = g_buf[0];
        for (k = 0; k < got; k++)
            if (k >= 1 && k <= 8 ? (g_buf[k] < 0xF0 || g_buf[k] > 0xF9) : g_buf[k] != (unsigned char)c) break;
        if (got != chunk || k != got) bad++;
        else {
            /* chunk i of every LOOP writer carries counter i, so a whole
            ** chunk at the wrong offset is found even with one tag */
            counts[c]++;
            for (seq = 0, k = 1; k <= 8; k++) seq = seq * 10 + (unsigned)(g_buf[k] - 0xF0);
            if (seq != chunks - 1) misplaced++;
        }
        if (got < chunk) break;
    }
    ufs_fclose(&fp);
    printf("UFST CHECKLOOP rc=0 bytes=%u chunks=%u bad=%u misplaced=%u", total, chunks, bad, misplaced);
    for (k = 0; k < 256; k++)
        if (counts[k]) printf(" tag_%c=%u", (char)k, counts[k]);
    printf(" path=%s\n", path);
}

/* remove a directory tree; the listing is read whole at diropen (libufs),
** so removing entries while iterating is safe. Returns failures. */
static unsigned rmtree(const char *dir, unsigned *removed)
{
    UFSDDESC *d = ufs_diropen(g_ufs, dir, NULL);
    UFSDLIST *e;
    char sub[300];
    unsigned bad = 0;
    int rc;
    if (!d) return 1;
    while ((e = ufs_dirread(d)) != NULL) {
        if (!strcmp(e->name, ".") || !strcmp(e->name, "..")) continue;
        if (strlen(dir) + 1 + strlen(e->name) >= sizeof sub) { bad++; continue; }
        sprintf(sub, "%s/%s", dir, e->name);
        if (e->attr[0] == 'd') bad += rmtree(sub, removed);
        else {
            rc = ufs_remove(g_ufs, sub);
            if (rc) bad++; else (*removed)++;
        }
    }
    ufs_dirclose(&d);
    rc = ufs_rmdir(g_ufs, dir);
    if (rc) bad++; else (*removed)++;
    return bad;
}

static void do_sessions(unsigned n)
{
    UFS *extra[80];
    unsigned i, got = 0;
    if (n > 80) n = 80;
    for (i = 0; i < n; i++) {
        extra[i] = ufsnew();
        if (!extra[i]) break;
        got++;
    }
    printf("UFST SESSIONS asked=%u opened=%u\n", n, got);
    for (i = 0; i < got; i++) ufsfree(&extra[i]);
    printf("UFST SESSIONS freed=%u\n", got);
}

static void do_hold(const char *path)
{
    UFSFILE *fp = ufs_fopen(g_ufs, path, "w");
    if (!fp) { printf("UFST HOLD rc=%d open=fail path=%s\n", lastrc(), path); return; }
    memset(g_buf, 'H', 100);
    ufs_fwrite(g_buf, 1, 100, fp);
    ufs_fsync(fp);
    /* SYSPRINT's last block is lost in the ABEND, so the result goes to
    ** the console as well (first full OSE-006 phase 2 run) */
    printf("UFST HOLD rc=%d written=100 abend=U0999 path=%s\n", fp->error, path);
    fflush(stdout);
    wtof("UFST902I HOLD RC=%d WRITTEN=100 ABENDING WITH FILE OPEN", fp->error);
    __asm__("\tABEND\t999,DUMP" : : : "0", "1", "14", "15");
}

/* ------------------------------------------------- kept handles (OSE-020) */
#define NKEEP 4
static UFSFILE *g_keep[NKEEP];

static UFSFILE *kept(const char *op, const char *a)
{
    unsigned n = num(a);
    if (!a || n >= NKEEP || !g_keep[n]) {
        printf("UFST %s rc=-1 slot=%s handle=none\n", op, a ? a : "-");
        return NULL;
    }
    return g_keep[n];
}

static void do_keep(const char *slot, const char *path, const char *mode)
{
    unsigned n = num(slot);
    if (n >= NKEEP || g_keep[n] || (strcmp(mode, "r") && strcmp(mode, "w"))) {
        printf("UFST KEEP rc=-1 slot=%u bad=1 path=%s\n", n, path);
        return;
    }
    g_keep[n] = ufs_fopen(g_ufs, path, mode);
    if (!g_keep[n]) { printf("UFST KEEP rc=%d slot=%u open=fail path=%s\n", lastrc(), n, path); return; }
    printf("UFST KEEP rc=0 slot=%u mode=%s path=%s\n", n, mode, path);
}

static void do_kread(const char *slot, unsigned size)
{
    UFSFILE *fp = kept("KREAD", slot);
    SHA s;
    char hex[65];
    unsigned total = 0, want, got;
    if (!fp) return;
    sha_init(&s);
    while (total < size) {
        want = size - total;
        if (want > MAXBUF) want = MAXBUF;
        got = ufs_fread(g_buf, 1, want, fp);
        if (got) { sha_add(&s, g_buf, got); total += got; }
        if (got < want) break;
    }
    sha_hex(&s, hex);
    printf("UFST KREAD rc=%d slot=%s bytes=%u eof=%d ferr=%d\n", fp->error, slot, total,
           ufs_feof(fp), ufs_ferror(fp));
    printf("UFST SHA256 %s\n", hex);
}

static void do_kwrite(const char *slot, char kind, unsigned seed, unsigned size)
{
    UFSFILE *fp = kept("KWRITE", slot);
    PAT p;
    SHA s;
    char hex[65];
    unsigned done = 0, want, got;
    if (!fp) return;
    pat_init(&p, kind, seed);
    sha_init(&s);
    while (done < size) {
        want = size - done;
        if (want > MAXBUF) want = MAXBUF;
        pat_fill(&p, g_buf, want);
        got = ufs_fwrite(g_buf, 1, want, fp);
        if (got) sha_add(&s, g_buf, got);
        done += got;
        if (got != want) break;
    }
    ufs_fsync(fp);
    sha_hex(&s, hex);
    printf("UFST KWRITE rc=%d slot=%s req=%u wr=%u ferr=%d\n", fp->error, slot, size, done, ufs_ferror(fp));
    printf("UFST SHA256 %s\n", hex);
}

static void do_kclose(const char *slot)
{
    UFSFILE *fp = kept("KCLOSE", slot);
    int e;
    if (!fp) return;
    e = fp->error;
    ufs_fclose(&g_keep[num(slot)]);
    printf("UFST KCLOSE rc=%d slot=%s last=%d\n", lastrc(), slot, e);
}

static void do_pause(unsigned secs)
{
    printf("UFST PAUSE start=%u\n", secs);
    fflush(stdout);
    wtof("UFST904I PAUSE %u", secs);
    sleep(secs);
    printf("UFST PAUSE done=%u\n", secs);
}

/* ------------------------------------------------------------ main */
int main(int argc, char **argv)
{
    char line[400], *cmd, *a1, *a2, *a3, *a4, *a5;
    int rc, bad = 0;
    UFSDLIST st;

    printf("UFST RUN %s\n", argc > 1 ? argv[1] : "-");
    rc = clib_apf_setup(argv[0]);
    printf("UFST AUTH rc=%d isauth=%d\n", rc, __isauth());
    if (rc) return 12;
    g_ufs = ufsnew();
    if (!g_ufs) { printf("UFST SESSION open=fail\n"); return 12; }
    printf("UFST SESSION open=ok\n");

    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\n")] = 0;
        cmd = strtok(line, " ");
        if (!cmd || *cmd == '*') continue;
        a1 = strtok(NULL, " "); a2 = strtok(NULL, " "); a3 = strtok(NULL, " ");
        a4 = strtok(NULL, " "); a5 = strtok(NULL, " ");
        if (!strcmp(cmd, "ID")) printf("UFST ID %s\n", a1 ? a1 : "");
        else if (!strcmp(cmd, "STAT") && a1) { rc = ufs_stat(g_ufs, a1, &st); print_stat("STAT", a1, rc, &st); }
        else if (!strcmp(cmd, "MKDIR") && a1) printf("UFST MKDIR rc=%d path=%s\n", ufs_mkdir(g_ufs, a1), a1);
        else if (!strcmp(cmd, "RMDIR") && a1) printf("UFST RMDIR rc=%d path=%s\n", ufs_rmdir(g_ufs, a1), a1);
        else if (!strcmp(cmd, "REMOVE") && a1) printf("UFST REMOVE rc=%d path=%s\n", ufs_remove(g_ufs, a1), a1);
        else if (!strcmp(cmd, "CD") && a1) printf("UFST CD rc=%d path=%s\n", ufs_chgdir(g_ufs, a1), a1);
        else if (!strcmp(cmd, "WRITE") && a5) do_write("WRITE", a1, "w", *a2, num(a3), num(a4), num(a5), 0);
        else if (!strcmp(cmd, "APPEND") && a4) do_write("APPEND", a1, "a", *a2, num(a3), num(a4), 0, 0);
        else if (!strcmp(cmd, "READ") && a1) do_read(a1, num(a2), NULL, 0);
        else if (!strcmp(cmd, "SEEK") && a3) {
            UFSFILE *fp = ufs_fopen(g_ufs, a1, "r");
            if (!fp) printf("UFST SEEK rc=%d open=fail path=%s\n", lastrc(), a1);
            else {
                rc = ufs_fseek(fp, (INT32)atoi(a2), (INT32)atoi(a3));
                printf("UFST SEEK result=%d offset=%s whence=%s path=%s\n", rc, a2, a3, a1);
                ufs_fclose(&fp);
            }
        }
        else if (!strcmp(cmd, "LIST") && a1) do_list(a1);
        else if (!strcmp(cmd, "DEEP") && a3) do_deep(a1, num(a2), num(a3));
        else if (!strcmp(cmd, "NAME") && a2) do_name(a1, num(a2));
        else if (!strcmp(cmd, "FILL") && a4) do_fill(a1, num(a2), num(a3), num(a4));
        else if (!strcmp(cmd, "LOOP") && a5) do_loop(a1, *a2, num(a3), num(a4), num(a5));
        else if (!strcmp(cmd, "CHECKLOOP") && a2) do_checkloop(a1, num(a2));
        else if (!strcmp(cmd, "SESSIONS") && a1) do_sessions(num(a1));
        else if (!strcmp(cmd, "RMTREE") && a1) {
            unsigned removed = 0, failed = rmtree(a1, &removed);
            printf("UFST RMTREE removed=%u failed=%u path=%s\n", removed, failed, a1);
        }
        else if (!strcmp(cmd, "HOLD") && a1) do_hold(a1);
        else if (!strcmp(cmd, "SLEEP") && a1) { sleep(num(a1)); printf("UFST SLEEP done=%u\n", num(a1)); }
        else if (!strcmp(cmd, "KEEP") && a3) do_keep(a1, a2, a3);
        else if (!strcmp(cmd, "KREAD") && a2) do_kread(a1, num(a2));
        else if (!strcmp(cmd, "KWRITE") && a4) do_kwrite(a1, *a2, num(a3), num(a4));
        else if (!strcmp(cmd, "KCLOSE") && a1) do_kclose(a1);
        else if (!strcmp(cmd, "PAUSE") && a1) do_pause(num(a1));
        else { printf("UFST BADCMD %s\n", cmd); bad = 1; }
        fflush(stdout);
    }
    ufsfree(&g_ufs);
    printf("UFST END bad=%d\n", bad);
    return bad ? 16 : 0;
}
