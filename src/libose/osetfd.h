/* osetfd.h - OSE-208: the terminal descriptors of the OSE POSIX file layer.
** SINGLE-USER LAB ONLY (ADR 0009, ADR 0013, ADR 0014).
**
** Design: docs/research/2026-12-12-libose-terminal-descriptors-design.md
** (phase 1, review r4 VERIFIED; phase 2 approved 2026-12-12). Pure C,
** host-tested (tests/host/c-libose/test_osetfd.c); the MVS operations are
** in osetfdw.c and are installed by osefs.c.
**
** A descriptor 0-2 is a terminal descriptor only when the descriptor map
** (word 3 of the parameter list, src/ipc/osepipe.h) is valid and its
** entry is OSE_FDK_TERM. No map (batch, a direct TSO CALL): 0-2 stay
** closed (design §7, R208-4).
**   - fd 0 reads one TGET EDIT line per line, with the D1 rule (§2):
**     1. a final X'4A' (the escape character) is removed: no newline;
**     2. then a final X'4A' 'd'/'D' is removed: Ctrl-D;
**     3. then X'15' is appended unless step 1 removed it.
**     Ctrl-D with no bytes before it reads 0 (end of file, not sticky);
**     with bytes, they are returned without X'15'; a newline after Ctrl-D
**     is returned by the next read with no TGET. A line that is empty and
**     has no newline (the escape character alone) delivers nothing and the
**     read issues the next TGET. RC 8 -> EINTR (H-T1); OTFD_RC_LONG with
**     a full buffer: the part without X'15', the next TGET continues the
**     line (H-T2); any other RC -> EIO.
**   - fds 1 and 2 are line-buffered (255 bytes each); each X'15' ends a
**     line, sent as one TPUT EDIT,WAIT,HOLD without it; an empty line is
**     one blank; 255 bytes without X'15' are sent as a line when the next
**     byte arrives. Partial lines are flushed before every TGET (fd 1,
**     then fd 2), on close and by the terminator, registered with reg
**     (atexit) on the first buffered byte; while reg fails, each write
**     call sends its partial line at its end (write-through).
**   - TPUT failure (§3 table): in write, POSIX partial write (the bytes of
**     this call before the failed line, else -EIO); before a read, a
**     pending error on that descriptor, reported by its next write (-EIO,
**     nothing consumed, then cleared) or close (EIO); at the terminator,
**     not reportable. The bytes of a failed line are discarded.
** Not thread-safe: one task uses the layer at a time, as for osefs.c.
*/
#ifndef OSE_OSETFD_H
#define OSE_OSETFD_H

#define OTFD_LINE     255               /* TGET buffer and TPUT line size  */
#define OTFD_NL       0x15              /* EBCDIC NL, cc370's '\n' (E-10)  */
#define OTFD_ESC      0x4A              /* the escape character, cp037 ¢  */
#define OTFD_LOW_D    0x84              /* EBCDIC 'd'                      */
#define OTFD_UP_D     0xC4              /* EBCDIC 'D'                      */
#define OTFD_BLANK    0x40
#define OTFD_RC_ATTN  8                 /* TGET ended by attention (E-7)   */
#define OTFD_RC_LONG  12                /* H-T2: more of the line follows  */

typedef struct {
    int         (*reg)(void (*fn)(void));       /* atexit                  */
    const void *(*map)(void);                   /* word 3, or 0            */
    /* TGET EDIT,WAIT into buf (max bytes): RC, *len the bytes received */
    int         (*tget)(unsigned char *buf, int max, int *len);
    /* TPUT EDIT,WAIT,HOLD of len bytes (1..255): RC */
    int         (*tput)(const unsigned char *buf, int len);
} OTFD_ENV;

void otfd_env(const OTFD_ENV *e);
/* 1 if fd (0-2) is an open terminal descriptor. Takes the map on first use. */
int  otfd_is(int fd);
long otfd_read(int fd, void *buf, unsigned long n);          /* or -errno */
long otfd_write(int fd, const void *buf, unsigned long n);   /* or -errno */
int  otfd_close(int fd);                                      /* 0 or errno */
void otfd_term(void);                   /* flush fds 1 and 2 (atexit)      */
int  otfd_lastrc(void);                 /* last nonzero TGET/TPUT RC       */
void otfd_reset(void);                  /* host tests only                 */
void otfd_mvsops(OTFD_ENV *e);          /* osetfdw.c: tget and tput (MVS)  */
#ifdef OSE_TFD_SEAM
/* Test programs and host tests only (T-F1): the next otfd_failput TPUTs
** fail with RC 99 without reaching the terminal. */
extern int otfd_failput;
/* Test programs and host tests only (T-B1 output, R208-8): while
** otfd_tron is nonzero, each TPUT handed to the terminal is recorded
** (descriptor, length, byte sum, first bytes); at most OTFD_NTRACE. */
#define OTFD_NTRACE   16
typedef struct {
    int           fd;
    int           len;
    unsigned long sum;
    unsigned char head[8];
} OTFD_TRACE;
extern int otfd_tron;
extern int otfd_ntrace;
extern OTFD_TRACE otfd_trace[OTFD_NTRACE];
#endif

#endif
