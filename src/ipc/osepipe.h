/* osepipe.h - OSE-204 bounded pipe between two tasks of the OMVS shell's
** address space. SINGLE-USER LAB ONLY (ADR 0009, ADR 0013).
**
** Design: docs/research/2026-12-10-bounded-pipe-design.md (phase 1, review
** r4 VERIFIED, phase 2 approved 2026-12-11). Three parts:
**   - the pipe object and its protocol (osepipe.c, pure C): a single-reader
**     single-writer ring, EOF, EPIPE, idempotent close and wake, with the
**     compare-and-swap, WAIT and POST injected (OSP_OPS) so that every
**     interleaving is host-tested (tests/host/c-ipc/test_osepipe.c);
**   - the descriptor map, word 3 of a child's parameter list (§5);
**   - the shell's pipe table (§4 "Storage", §5 "Shell API"): handles, who
**     holds each end, and when an object may be freed.
** The MVS operations are in osepipw.c (CS by libc370 __cas, WAIT and POST
** macros). No ENQ and no lock anywhere in the protocol (§4, R204-6).
*/
#ifndef OSE_OSEPIPE_H
#define OSE_OSEPIPE_H

#include <stddef.h>

#define OSE_PIPE_EYE   "OSEPIPE1"
#define OSE_PIPE_SIZE  4096U            /* ring bytes, a power of 2 (approved) */
#define OSE_PIPE_BUF   512U             /* POSIX PIPE_BUF                       */

/* flags */
#define OSP_WCLOSED    0x01U            /* the write end is closed              */
#define OSP_RCLOSED    0x02U            /* the read end is closed               */
#define OSP_FORCED     0x04U            /* the shell is DETACHing: never POST   */
#define OSP_WDONE      0x08U            /* the write end's close woke its peer  */
#define OSP_RDONE      0x10U            /* the read end's close woke its peer   */
/* R204-10: an end CLOSED without its DONE bit is a close interrupted
** between the flag and the wake (an ABEND); osp_finish completes it. */

/* ends */
#define OSP_READ       1
#define OSP_WRITE      2

/* ECB bits (GC28-0683-3: bit 0 wait, bit 1 post) */
#define OSP_ECB_WAIT   0x80000000U
#define OSP_ECB_POSTED 0x40000000U

typedef struct {
    char          eye[8];               /* +0  "OSEPIPE1"                       */
    unsigned      size;                 /* +8  OSE_PIPE_SIZE                    */
    unsigned      wpos;                 /* +12 bytes ever written (writer, CS)  */
    unsigned      rpos;                 /* +16 bytes ever read (reader, CS)     */
    unsigned      flags;                /* +20 OSP_* (either side, CS loop)     */
    unsigned      recb;                 /* +24 the reader waits, writer posts   */
    unsigned      wecb;                 /* +28 the writer waits, reader posts   */
    unsigned      rwaits;               /* +32 WAITs of the reader              */
    unsigned      wwaits;               /* +36 WAITs of the writer              */
    int           rpid;                 /* +40 pid holding the read end, or 0   */
    int           wpid;                 /* +44 pid holding the write end, or 0  */
    unsigned char ring[OSE_PIPE_SIZE];  /* +48                                  */
} OSE_PIPE;

#define OSP_HDR_SIZE   48U
#define OSP_OBJ_SIZE   (OSP_HDR_SIZE + OSE_PIPE_SIZE)  /* 4144 (design §1)   */

/* The layout is pinned (design §1): a negative array size if it differs. */
typedef char osp_hdr_check[offsetof(OSE_PIPE, ring) == OSP_HDR_SIZE ? 1 : -1];
typedef char osp_obj_check[sizeof(OSE_PIPE) == OSP_OBJ_SIZE ? 1 : -1];

/* The machine operations. cas: S/370 CS, the __cas() contract (0 swapped;
** 1 not swapped and *expect updated). wait: WAIT ECB=ecb. post: POST ecb. */
typedef struct {
    int  (*cas)(unsigned *mem, unsigned *expect, unsigned value, void *ctx);
    void (*wait)(unsigned *ecb, void *ctx);
    void (*post)(unsigned *ecb, void *ctx);
    void  *ctx;
} OSP_OPS;

/* ---- the object (osepipe.c) */
void     osp_init(OSE_PIPE *p);                 /* empty, open, eye set      */
int      osp_check(const OSE_PIPE *p);          /* 1 if p is a pipe object   */
unsigned osp_load(unsigned *mem, const OSP_OPS *o);  /* serialized fetch (CS) */
unsigned osp_avail(OSE_PIPE *p, const OSP_OPS *o);   /* bytes in the pipe    */
/* read: >0 bytes, 0 EOF, or minus an errno value (EBADF bad object). Blocks
** while empty and the writer is open. n 0 returns 0 at once. */
long     osp_read(OSE_PIPE *p, void *buf, unsigned long n, const OSP_OPS *o);
/* write: n, or the bytes written before the reader closed, or -EPIPE when
** none were; blocks while the ring is full and the reader is open. */
long     osp_write(OSE_PIPE *p, const void *buf, unsigned long n, const OSP_OPS *o);
/* OSE-210 (design 2026-12-12 §7 "libose"): osp_write with an optional
** abort test. abort(actx) returns 0 or an errno value; it is called after
** the writer has cleared wecb and before it would WAIT (with the room
** check), and after every wake, never before the first byte (the caller
** checks that). If it fires: the bytes written so far, or minus its value
** when none were. abort 0 is exactly osp_write. */
long     osp_wrabt(OSE_PIPE *p, const void *buf, unsigned long n, const OSP_OPS *o,
                    int (*abort)(void *actx), void *actx);
/* Set flag (OSP_WCLOSED, OSP_RCLOSED or OSP_FORCED) with a CS loop: 1 if this
** call set it, 0 if it was already set. Wakes nobody. */
int      osp_setf(OSE_PIPE *p, unsigned flag, const OSP_OPS *o);
/* Wake the peer of an end: the reader for OSP_WRITE, the writer for
** OSP_READ. CS the ECB 0 -> posted; POST only if its wait bit is set;
** nothing if it is already posted, or if the pipe is FORCED (H-P1). */
void     osp_peer(OSE_PIPE *p, int end, const OSP_OPS *o);
/* Close an end: osp_setf, and only the call that set the flag wakes the
** peer, then sets the end's DONE bit. Returns 1 if this call closed it, 0
** if it was already closed. */
int      osp_close(OSE_PIPE *p, int end, const OSP_OPS *o);
/* Complete an interrupted close (R204-10): if the end is closed but not
** DONE, wake its peer and set DONE; 1 if it did, else 0. Called on the
** child's own task (pr_thread's cleanup), whose peer is live or ended. */
int      osp_finish(OSE_PIPE *p, int end, const OSP_OPS *o);
/* The end's DONE bit is set. */
int      osp_done(OSE_PIPE *p, int end, const OSP_OPS *o);

/* ---- the descriptor map, word 3 of a child's parameter list (§5).
** OSE-208 (design docs/research/2026-12-12-libose-terminal-descriptors-
** design.md §5, D2 (a)): the kind OSE_FDK_NULL (fd 0 of a background
** child: reads end of file) exists only under the eye OSEFDM02, which the
** shell writes only when an entry is NULL; every other map stays OSEFDM01,
** byte for byte as in OSE-204. The entry layout is the same under both.
** OSE-210 (design 2026-12-12 §7 "Descriptor map"): the kind OSE_FDK_TTY
** (a descriptor of the full-screen shell's terminal channel; the entry's
** pointer is the child's attachment, src/ipc/osetty.h, eye OSETTYA1)
** exists only under the eye OSEFDM03, which also allows NULL. The shell
** writes OSEFDM03 only in full-screen mode; line-mode maps are unchanged. */
#define OSE_FDM_EYE    "OSEFDM01"
#define OSE_FDM_EYE2   "OSEFDM02"
#define OSE_FDM_EYE3   "OSEFDM03"
#define OSE_TTYA_EYE   "OSETTYA1"
#define OSE_FDM_COUNT  3
enum { OSE_FDK_TERM = 0, OSE_FDK_PIPER = 1, OSE_FDK_PIPEW = 2, OSE_FDK_NULL = 3,
       OSE_FDK_TTY = 4 };
typedef struct {
    unsigned  kind;                     /* OSE_FDK_*                            */
    OSE_PIPE *pipe;                     /* 0 for OSE_FDK_TERM and OSE_FDK_NULL;
                                           the attachment for OSE_FDK_TTY      */
} OSE_FDMENT;
typedef struct {
    char       eye[8];                  /* "OSEFDM01", or "OSEFDM02" with NULL  */
    unsigned   count;                   /* OSE_FDM_COUNT                        */
    OSE_FDMENT ent[OSE_FDM_COUNT];
} OSE_FDMAP;
void osp_mapinit(OSE_FDMAP *m);                 /* every fd TERM, OSEFDM01    */
/* fd 0 reads end of file: kind OSE_FDK_NULL, pipe 0, eye OSEFDM02
** (OSEFDM03 kept if already set). */
void osp_mapnull(OSE_FDMAP *m);
/* OSE-210: fd is a channel descriptor: kind OSE_FDK_TTY, the attachment
** att, eye OSEFDM03. */
void osp_maptty(OSE_FDMAP *m, int fd, void *att);
/* The attachment of a TTY entry of a valid map (as osp_mapget), or 0. */
void *osp_mapatt(const void *map, int fd);
/* The kind of fd (0-2) in map: OSE_FDK_*, and *pipe for a pipe end; -1 if
** map is 0, its eye or count is wrong, fd is out of range, the kind is
** unknown (OSE_FDK_NULL under OSEFDM01 included), a NULL entry has a
** nonzero pipe, or the pipe object fails osp_check. A NULL entry is never
** given to osp_check. OSE-210: OSE_FDK_TTY only under OSEFDM03 and only
** with an attachment whose eye is OSETTYA1 (*pipe stays 0; osp_mapatt
** gives the attachment). */
int  osp_mapget(const void *map, int fd, OSE_PIPE **pipe);
/* The cleanup's filter (prspawn.c do_pclose, R208-3): 1 and *pipe, *end
** (OSP_READ or OSP_WRITE) if entry fd of a map the shell built is a pipe
** end; 0 for TERM, NULL and any other value. Reads the entry only. */
int  osp_mapend(const OSE_FDMAP *m, int fd, OSE_PIPE **pipe, int *end);

/* ---- the shell's pipe table (§4, §5). A handle names one end of one
** shell pipe: OSP_HANDLE(i, end). Each end is held by the shell (from
** spt_new until a spawn consumes it or the shell closes it), then by one
** child slot (until that slot is reaped), then DONE. An object is freed
** when both ends are DONE. */
#define OSE_PIPES_MAX  4                /* approved shell limit               */
#define OSP_HBASE      1000
#define OSP_HANDLE(i, end) (OSP_HBASE + (i) * 2 + ((end) == OSP_WRITE))
enum { SPT_FREE = 0, SPT_SHELL, SPT_CHILD, SPT_DONE };
typedef struct {
    OSE_PIPE *p;                        /* 0: entry free                      */
    int       st[2];                    /* SPT_* of the read [0], write [1] end */
    int       slot[2];                  /* holding slot index while SPT_CHILD */
} SPT_ENT;
typedef struct {
    SPT_ENT   e[OSE_PIPES_MAX];
    void   *(*alloc)(unsigned long n);
    void    (*release)(void *p);
    unsigned  made, freed;              /* objects ever made and freed        */
    unsigned  last_rwaits, last_wwaits; /* of the last object freed           */
    unsigned  last_bytes;               /* bytes left in it (0 after EOF)     */
} SPT_TAB;
void spt_init(SPT_TAB *t, void *(*alloc)(unsigned long), void (*release)(void *));
/* A new pipe: 0 and the two handles, EMFILE (table full) or ENOMEM. */
int  spt_new(SPT_TAB *t, int *rd, int *wr);
/* 1 if h is a handle the shell still holds; then *p and *end. */
int  spt_held(SPT_TAB *t, int h, OSE_PIPE **p, int *end);
/* A spawn consumed h for slot (spt_held was 1): 0, or EBADF. */
int  spt_give(SPT_TAB *t, int h, int slot);
/* The shell closes a handle it still holds (a refused spawn, the end of
** _pipe): osp_close, then the end is DONE; 0 or EBADF. */
int  spt_drop(SPT_TAB *t, int h, const OSP_OPS *o);
/* Slot is reaped. pclose: 1 if pr_thread closed every inherited end, 0 if
** its cleanup ABENDed or never ran. Every end slot holds is closed if
** still open. Then, when pclose is not 1 or the end has no DONE bit (a
** close interrupted after its flag, R204-5, R204-10), the peer is woken
** even though the end was already closed, but only if the peer end is
** held by a child that alive() says has not ended: nobody else can wait
** on it, and an ended child's ECB may be stale (H-P1). The ends become
** DONE and objects whose ends are both DONE are freed. Returns the number
** of ends slot held. */
int  spt_reap(SPT_TAB *t, int slot, int pclose, int (*alive)(int slot), const OSP_OPS *o);
/* The forced end (§4): FORCED on every live pipe, before the first DETACH. */
void spt_force(SPT_TAB *t, const OSP_OPS *o);
/* OSE-209 (approved OSE-204 extension, design note 2026-12-13 §4,
** "spt_force_set"; 8-character name SPT@FSET): the
** job-scoped forced end. The selected pipes are those with an end held by
** one of the n slots in slots[]. Every end of every selected pipe must be
** held by a listed slot or be DONE; if an end is held by another slot or
** still by the shell, nothing is changed and the result is EBUSY. Otherwise
** FORCED is set on every selected pipe (before the caller's first DETACH)
** and the result is 0; *count, if given, gets the number of pipes forced. */
int  spt_fset(SPT_TAB *t, const int *slots, int n, int *count, const OSP_OPS *o);
/* The ends slot holds are marked closed after its DETACH returned 0; no
** wake (FORCED). */
void spt_detached(SPT_TAB *t, int slot, const OSP_OPS *o);
int  spt_live(SPT_TAB *t);                      /* objects not yet freed      */
unsigned spt_bytes(SPT_TAB *t, const OSP_OPS *o); /* bytes in live pipes      */

/* ---- osepipw.c (MVS only): CS, WAIT and POST */
const OSP_OPS *osp_mvsops(void);

#endif
