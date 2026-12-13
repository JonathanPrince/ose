/* osepfd.c - OSE-204: the pipe descriptors of the OSE POSIX file layer.
** SINGLE-USER LAB ONLY (ADR 0009, ADR 0013). See osepfd.h and the design
** note docs/research/2026-12-10-bounded-pipe-design.md (§3-§5).
**
** No ENQ and no lock is taken here. The one registration with reg (atexit
** on MVS) is the only call that can take one: libc370's atexit holds an
** ENQ/DEQ pair for each call (design §4, R204-9). Not thread-safe: one
** task uses the layer at a time, as for osefs.c.
*/
#include <errno.h>
#include <string.h>
#include "osepfd.h"

typedef struct {
    int       kind;                     /* 0, OSE_FDK_PIPER, _PIPEW, _NULL */
    int       own;                      /* an end of this program's pipe() */
    OSE_PIPE *p;
} PFD;

static const OPFD_ENV *g_env;
static int  g_latch;                    /* reg(opfd_term) returned 0       */
static int  g_taken;                    /* the descriptor map was read     */
static PFD  g_fd[OPFD_FDS];
#ifdef OSE_PFD_SEAM
void (*opfd_seam)(void);
#endif

void opfd_env(const OPFD_ENV *e)
{
    g_env = e;
}

int opfd_latch(void)
{
    return g_latch;
}

void opfd_reset(void)
{
    g_env = 0;
    g_latch = g_taken = 0;
    memset(g_fd, 0, sizeof g_fd);
}

/* Register the terminator once; 0 or ENOMEM. */
static int registered(void)
{
    if (g_latch)
        return 0;
    if (!g_env || !g_env->reg || g_env->reg(opfd_term) != 0)
        return ENOMEM;                  /* the latch stays clear: retried */
    g_latch = 1;
    return 0;
}

/* Take the inherited ends of 0-2 from the descriptor map, once. */
static void take(void)
{
    const void *map;
    OSE_PIPE *p[OSE_FDM_COUNT];
    int k[OSE_FDM_COUNT], fd, any = 0;

    if (g_taken || !g_env || !g_env->map)
        return;
    map = g_env->map();
    for (fd = 0; fd < OSE_FDM_COUNT; fd++) {
        k[fd] = osp_mapget(map, fd, &p[fd]);
        if (k[fd] == OSE_FDK_PIPER || k[fd] == OSE_FDK_PIPEW)
            any = 1;
        else if (k[fd] == OSE_FDK_NULL && !g_fd[fd].kind)
            g_fd[fd].kind = OSE_FDK_NULL;   /* no object, no terminator */
    }
    if (!any) {
        g_taken = 1;                    /* no map, terminal or NULL only */
        return;
    }
    if (registered() != 0)
        return;                         /* not taken: EBADF now, retried later */
    for (fd = 0; fd < OSE_FDM_COUNT; fd++)
        if (k[fd] == OSE_FDK_PIPER || k[fd] == OSE_FDK_PIPEW) {
            g_fd[fd].kind = k[fd];
            g_fd[fd].own = 0;
            g_fd[fd].p = p[fd];
        }
    g_taken = 1;
}

static PFD *pfd(int fd)
{
    if (fd < 0 || fd >= OPFD_FDS)
        return 0;
    if (fd < OSE_FDM_COUNT)
        take();
    return g_fd[fd].kind ? &g_fd[fd] : 0;
}

int opfd_kind(int fd)
{
    PFD *e = pfd(fd);

    return e ? e->kind : 0;
}

long opfd_read(int fd, void *buf, unsigned long n)
{
    PFD *e = pfd(fd);

    if (e && e->kind == OSE_FDK_NULL)
        return 0;                       /* end of file at once */
    if (!e || e->kind != OSE_FDK_PIPER)
        return -EBADF;
    return osp_read(e->p, buf, n, g_env->ops);
}

long opfd_write(int fd, const void *buf, unsigned long n)
{
    PFD *e = pfd(fd);

    if (!e || e->kind != OSE_FDK_PIPEW)
        return -EBADF;
    return osp_write(e->p, buf, n, g_env->ops);
}

int opfd_close(int fd)
{
    PFD *e = pfd(fd);
    OSE_PIPE *p;
    int own, end;

    if (!e)
        return EBADF;
    if (e->kind == OSE_FDK_NULL) {
        memset(e, 0, sizeof *e);        /* nothing shared to close */
        return 0;
    }
    p = e->p;
    own = e->own;
    end = e->kind == OSE_FDK_PIPEW ? OSP_WRITE : OSP_READ;
    /* osp_close in its two steps: the flag, then the wake and DONE. An
    ** ABEND between them leaves the end closed without DONE, and
    ** pr_thread's cleanup or the reap completes it (R204-10). */
    if (osp_setf(p, end == OSP_WRITE ? OSP_WCLOSED : OSP_RCLOSED, g_env->ops)) {
#ifdef OSE_PFD_SEAM
        if (opfd_seam)
            opfd_seam();
#endif
        osp_finish(p, end, g_env->ops);
    }
    memset(e, 0, sizeof *e);
    if (own && (osp_load(&p->flags, g_env->ops) & (OSP_WCLOSED | OSP_RCLOSED))
               == (OSP_WCLOSED | OSP_RCLOSED)) {
        memset(p->eye, 0, 8);
        g_env->release(p);              /* both ends of this program's pipe closed */
    }
    return 0;
}

int opfd_pipe(int fds[2], int (*busy)(int fd))
{
    int got[2], n = 0, fd;
    OSE_PIPE *p;

    if (registered() != 0)
        return ENOMEM;                  /* nothing allocated or entered */
    for (fd = OSE_FD_FIRST; fd < OPFD_FDS && n < 2; fd++)
        if (!g_fd[fd].kind && !(busy && busy(fd)))
            got[n++] = fd;
    if (n < 2)
        return EMFILE;
    p = (OSE_PIPE *)g_env->alloc(sizeof(OSE_PIPE));
    if (!p)
        return ENOMEM;
    osp_init(p);
    g_fd[got[0]].kind = OSE_FDK_PIPER;
    g_fd[got[0]].own = 1;
    g_fd[got[0]].p = p;
    g_fd[got[1]].kind = OSE_FDK_PIPEW;
    g_fd[got[1]].own = 1;
    g_fd[got[1]].p = p;
    fds[0] = got[0];
    fds[1] = got[1];
    return 0;
}

unsigned opfd_size(int fd)
{
    PFD *e = pfd(fd);

    return e && e->p ? osp_avail(e->p, g_env->ops) : 0;
}

void opfd_term(void)
{
    int fd;

    for (fd = 0; fd < OPFD_FDS; fd++)
        if (g_fd[fd].kind)
            opfd_close(fd);
}
