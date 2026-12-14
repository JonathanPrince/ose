/* osetty.h - OSE-210 terminal channel between the full-screen shell and its
** children's TTY descriptors. SINGLE-USER LAB ONLY (ADR 0009, ADR 0013).
**
** Design: docs/research/2026-12-12-omvs-full-screen-design.md §7 (phase 1,
** review r3 VERIFIED; phase 2 approved 2026-12-13). Three parts, each word
** with one writer and each ECB with one waiter and one poster (R210-1):
**   - the session object (one per session): the input slot with its own
**     state word (R210-6), the current foreground generation, hangup, and
**     the input reader's ECB;
**   - one output ring per child with a TTY fd 1 or 2: an OSE-204 pipe
**     object (src/ipc/osepipe.h) whose only writer is the child and only
**     reader the shell, which never WAITs on it (it reads only what
**     osp_avail shows), so OSE-204's protocol applies unchanged;
**   - one attachment per child with a TTY fd: pid, generation, interrupt
**     flag, its ring and the session object (R210-7).
** Pure C: compare-and-swap, WAIT and POST come in through OSP_OPS, as for
** the pipe (host-tested, tests/host/c-ipc/test_osetty.c). No ENQ, no lock.
*/
#ifndef OSE_OSETTY_H
#define OSE_OSETTY_H

#include "osepipe.h"

#define OTTY_SEYE      "OSETTYS1"
#define OTTY_SLOT      256              /* a converted line, X'15' included */

/* sstate */
#define OTTY_EMPTY     0U
#define OTTY_FULL      1U
/* sflags: the D1 outcome of the line (OSE-208 §2, design §7) */
#define OTTY_CTRLD     0x01U            /* a Ctrl-D was entered             */
#define OTTY_NONL      0x02U            /* the newline was suppressed       */
/* attachment flags (written by the shell only) */
#define OTTY_AREADER   0x01U            /* this process has the TTY fd 0    */
#define OTTY_AFORCED   0x02U            /* being DETACHed: never POST it    */

typedef struct {
    char          eye[8];               /* "OSETTYS1"                       */
    unsigned      gen;                  /* shell: current foreground gen, 0 none */
    unsigned      hangup;               /* shell: CS 0 -> 1 once (leave, L1) */
    unsigned      sstate;               /* OTTY_EMPTY / OTTY_FULL (CS)      */
    unsigned      slotgen;              /* the record's generation   } shell, */
    unsigned      len;                  /* its bytes, 0..OTTY_SLOT   } only   */
    unsigned      sflags;               /* OTTY_CTRLD, OTTY_NONL     } while  */
    unsigned      iecb;                 /* the reader waits, shell posts      */
    unsigned      rwait;                /* the reader: 1 while it waits       */
    unsigned      rforced;              /* shell: the reader is being DETACHed */
    unsigned      posts;                /* POSTs of iecb (diagnostic)         */
    unsigned char bytes[OTTY_SLOT];     /*                           } EMPTY  */
} OSE_TTYS;

typedef struct {
    char          eye[8];               /* "OSETTYA1" (OSE_TTYA_EYE)        */
    int           pid;
    unsigned      gen;                  /* spawned in this foreground gen, 0 bg */
    unsigned      intr;                 /* shell CS 0 -> 1, child CS 1 -> 0  */
    OSE_PIPE     *ring;                 /* 0: no TTY output fd              */
    OSE_TTYS     *sess;                 /* every attachment (R210-7)        */
    unsigned      flags;                /* OTTY_AREADER, OTTY_AFORCED       */
} OSE_TTYA;

/* 32 bytes on the guest (design §7); not pinned for a 64-bit host. */
typedef char otty_a_check[sizeof(void *) != 4 || sizeof(OSE_TTYA) == 32 ? 1 : -1];

/* ---- the shell (the screen owner's task) */
void ott_sinit(OSE_TTYS *s);                    /* empty, gen 0, eye set   */
int  ott_scheck(const OSE_TTYS *s);             /* 1 if s is a session     */
void ott_ainit(OSE_TTYA *a, OSE_TTYS *s, int pid, unsigned gen, OSE_PIPE *ring, int reader);
int  ott_acheck(const OSE_TTYA *a);             /* 1 if a is an attachment */
/* Generation step 1 (design §7): before a foreground spawn, gen != 0 and
** never reused. Requires the slot EMPTY (an earlier generation's record
** was discarded at its end): 0, or EBUSY. No reader is alive, so iecb,
** rwait and rforced are reset here. */
int  ott_newgen(OSE_TTYS *s, unsigned gen, const OSP_OPS *o);
/* Publish one record for the current generation (design §7 "Publish"):
** 0; EBUSY if the slot is FULL (NOT ACCEPTED); ESRCH if no foreground
** generation; EINVAL if len > OTTY_SLOT. Payload first, then CS EMPTY ->
** FULL, then the reader is woken (POST only if it waits, never forced). */
int  ott_publish(OSE_TTYS *s, const unsigned char *b, unsigned len, unsigned flags,
                 const OSP_OPS *o);
/* Generation step 4: after every process of the generation was reaped.
** gen -> 0; a FULL record of that generation is discarded (CS FULL ->
** EMPTY). Returns 1 if a record was discarded. */
int  ott_endgen(OSE_TTYS *s, const OSP_OPS *o);
/* Interrupt (F1): set a's flag (CS 0 -> 1), then wake a where it may wait:
** its ring's writer (osp_peer: never a FORCED ring) and, for the input
** reader, iecb. 1 if this call set the flag, 0 if it was set already. */
int  ott_intr(OSE_TTYA *a, const OSP_OPS *o);
/* Leave, L1 (design §7 cleanup, §9a): CS hangup 0 -> 1; then wake the
** reader once. 1 if this call set it. The caller then calls ott_hupw for
** every live attachment. */
int  ott_hangup(OSE_TTYS *s, const OSP_OPS *o);
void ott_hupw(OSE_TTYA *a, const OSP_OPS *o);   /* wake a's ring writer */
/* Before a's task is DETACHed (forced end): FORCED on its ring and, if it
** is the reader, rforced on the session, so that nothing is POSTed to its
** ECBs afterwards (OSE-204 H-P1). */
void ott_force(OSE_TTYA *a, const OSP_OPS *o);
/* Move up to max bytes of ring into buf without any WAIT: osp_avail, then
** osp_read of at most that many. Returns the bytes moved (0: none). */
unsigned ott_drain(OSE_PIPE *ring, unsigned char *buf, unsigned max, const OSP_OPS *o);
int  ott_rwaiting(OSE_TTYS *s, const OSP_OPS *o);   /* the reader waits    */

/* ---- the child (libose) */
/* The abort check (design §7 "libose"): EINTR (the flag is cleared here),
** EIO (hangup; for a read also a generation that is no longer the
** session's), or 0. forread: 1 for read. */
int  ott_check(OSE_TTYA *a, int forread, const OSP_OPS *o);
/* One record for a's process (design §7 "Consume"): copy, then CS FULL ->
** EMPTY. Blocks while the slot is EMPTY. 0 and *len, *flags, bytes in b
** (OTTY_SLOT bytes); or EINTR, EIO from the abort check. */
int  ott_read(OSE_TTYA *a, unsigned char *b, unsigned *len, unsigned *flags,
              const OSP_OPS *o);
/* write: the abort check before any byte, then osp_wrabt into a's ring
** with the abort test (no flag cleared there; an EINTR returned clears
** it, and so does a partial count while it is set: one interrupt, one
** short or failed write). n, a partial count, or minus EINTR, EIO, EPIPE,
** EBADF. */
long ott_write(OSE_TTYA *a, const void *buf, unsigned long n, const OSP_OPS *o);

#endif
