/* utlib.h - shared runtime of the OSE stream utilities cat, wc and head
** (OSE-211; design note docs/research/2026-12-14-stream-only-utilities-design.md
** §4-§5). SINGLE-USER LAB ONLY (ADR 0009). Unauthorized programs: no SVC
** 244, no APF, no files.
**
** I/O goes only through libose read(0)/write(1)/write(2)/close(1); libc370
** stdio is TSO TPUT and never reaches a pipe (design U-E1, U-E2). Data are
** CP037 bytes; the newline is X'15' on every build, so the same source counts
** the same bytes when host-compiled for tests (UT_HOST_TEST).
**
** External names are unique in their first 8 characters, upper-cased (MVS):
** UT_NAME, UT_SPACE, UT_ISSP, UT_FMT, UT_MSG, UT_MSGB, UT_GET, UT_PUT,
** UT_END, UT_USAGE, UT_BADOP, UT_OPND, UT_WCFED, UT_HDTAK, UT_CTMAI, UT_WCMAI,
** UT_HDMAI (tests/host/test_utils.py checks them). */
#ifndef OSE_UTLIB_H
#define OSE_UTLIB_H
#include <stddef.h>
#include <stdint.h>

#define UT_NL       0x15            /* CP037 newline */
#define UT_BUF      4096            /* bytes per read (design §4.1) */

/* Exit statuses (design §4.2) */
#define UT_ST_OK    0
#define UT_ST_ERR   1               /* I/O or operand error */
#define UT_ST_USAGE 2               /* command-line error */
#define UT_ST_INTR  130             /* interrupt (EINTR, short tty write) */
#define UT_ST_PIPE  141             /* EPIPE */

#ifndef INT64_MAX
#define INT64_MAX   0x7FFFFFFFFFFFFFFFLL
#endif

/* POSIX getopt(), from musl 1.2.5 src/misc/getopt.c, compiled unchanged from
** the pinned cache (ose.lock.json "musl", ADR 0004; upstream/musl/MANIFEST.md).
** libc370 has none. Utilities pass a leading ':' and set opterr = 0, so musl's
** stdio message routine is never reached. optind = 0 restarts a scan. */
extern char *optarg;
extern int   optind, opterr, optopt;
int getopt(int argc, char * const argv[], const char *optstring);

extern const char *ut_name;         /* the utility's name, for diagnostics */

/* CP037 white space in the POSIX locale: X'05' X'0B' X'0C' X'0D' X'15' X'40',
** exactly libc370's isspace at fcde4e8 (design U-E5, §5). */
extern const unsigned char ut_space[32];
#define ut_issp(c)  ((ut_space[((unsigned char)(c)) >> 3] >> (((unsigned char)(c)) & 7)) & 1)

/* Decimal digits of v >= 0 into buf (at least 20 bytes); returns the length. */
int ut_fmt(char *buf, int64_t v);

/* "<ut_name>: <a><b><c>" and X'15' to fd 2, in one write; NULL parts are
** skipped; a failed write is ignored (design §4.2). */
void ut_msg(const char *a, const char *b, const char *c);
/* The same with the message's bytes given by a buffer (used for one option
** letter). */
void ut_msgb(const char *a, const char *b, size_t blen, const char *c);

/* read(fd): bytes read (0 at EOF) into *got. Returns UT_ST_OK, UT_ST_INTR on
** EINTR (no message) or UT_ST_ERR after "read error: <text>". */
int ut_get(int fd, void *buf, size_t n, size_t *got);

/* Write all n bytes to fd. Returns UT_ST_OK; UT_ST_INTR on EINTR or on a
** short count from a descriptor for which isatty() is 1 (F1, design §4.3);
** UT_ST_PIPE on EPIPE (a short count on a pipe is retried and the next call
** gives EPIPE); UT_ST_ERR after "write error: <text>". */
int ut_put(int fd, const void *buf, size_t n);

/* close(1) and the final status: a failed close turns UT_ST_OK into
** UT_ST_ERR with "write error: <text>"; any other status is kept and the
** close result is ignored (no I/O after an interrupt or EPIPE, §4.3). */
int ut_end(int st);

/* "<ut_name>: <why>" (if why is not NULL), then the usage line (no name
** prefix) to fd 2. Returns UT_ST_USAGE. */
int ut_usage(const char *why, const char *usage);

/* A getopt() '?' or ':' return: "invalid option -- 'x'" or "option
** requires an argument -- 'x'", then the usage line. Returns UT_ST_USAGE. */
int ut_badop(int c, const char *usage);

/* Every operand from argv[first] must be "-": otherwise "<op>: file operands
** are not supported yet" and UT_ST_ERR (design §4.2). Returns the number of
** "-" operands through *dashes. */
int ut_opnd(int argc, char **argv, int first, int *dashes);

/* ---- the pure parts of wc and head, host-tested (design §8.1) ---- */
typedef struct {
    int64_t lines, words, bytes;
    int     inword;                 /* the last byte seen was a word byte */
} UT_WC;
/* Count n bytes. Returns 0, or -1 if a counter would pass INT64_MAX; then
** nothing is counted (design §4.6: never wrapped). */
int ut_wcfed(UT_WC *s, const unsigned char *b, size_t n);

typedef struct {
    int32_t want, got;              /* lines wanted (1..2147483647), lines copied */
} UT_HD;
/* How many of the n bytes to copy: up to and including the X'15' that ends
** line `want`; s->got == s->want afterwards means stop reading. */
size_t ut_hdtak(UT_HD *s, const unsigned char *b, size_t n);

int ut_ctmai(int argc, char **argv);   /* cat  */
int ut_wcmai(int argc, char **argv);   /* wc   */
int ut_hdmai(int argc, char **argv);   /* head */

#ifdef UT_HOST_TEST
/* tests/host/c-utils: scripted descriptor calls instead of libose's */
#include <sys/types.h>
ssize_t ut_t_read(int fd, void *buf, size_t n);
ssize_t ut_t_write(int fd, const void *buf, size_t n);
int     ut_t_close(int fd);
int     ut_t_isatty(int fd);
const char *ut_t_strerror(int e);
#define UT_READ   ut_t_read
#define UT_WRITE  ut_t_write
#define UT_CLOSE  ut_t_close
#define UT_ISATTY ut_t_isatty
#define UT_STRERR ut_t_strerror
#else
#define UT_READ   read
#define UT_WRITE  write
#define UT_CLOSE  close
#define UT_ISATTY isatty
#define UT_STRERR ose_strerror
#endif

#endif
