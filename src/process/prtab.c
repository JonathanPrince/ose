/* prtab.c - the process table. SINGLE-USER LAB ONLY (ADR 0009). OSE-203,
** design §4. No MVS dependency: host-tested.
**
** PR_SLOTS slots. A pid is taken from a counter that starts at 2 (1 names the
** shell) and is never reused within the shell session; at PR_PID_LAST spawn
** is refused. One live instance per module name (OSE-103 step 1 would
** refuse a second copy anyway). States: FREE (= REAPED) -> NEW -> RUNNING
** -> EXITED -> FREE; NEW -> FREE when the create fails.
*/
#include <string.h>
#include "process.h"

void prt_init(PR_TAB *t)
{
    memset(t, 0, sizeof *t);
    t->next_pid = 2;
}

int prt_alloc(PR_TAB *t, const char *module, int *err)
{
    int i, free_i = -1;

    *err = 0;
    if (!module || !module[0] || strlen(module) > 8) {
        *err = EINVAL;
        return -1;
    }
    for (i = 0; i < PR_SLOTS; i++) {
        if (t->slot[i].state == PR_FREE) {
            if (free_i < 0)
                free_i = i;
        } else if (strcmp(t->slot[i].module, module) == 0) {
            *err = EAGAIN;              /* already running */
            return -1;
        }
    }
    if (free_i < 0 || t->next_pid <= 1 || t->next_pid == PR_PID_LAST) {
        *err = EAGAIN;
        return -1;
    }
    memset(&t->slot[free_i], 0, sizeof t->slot[free_i]);
    t->slot[free_i].state = PR_NEW;
    t->slot[free_i].pid = t->next_pid++;
    strcpy(t->slot[free_i].module, module);
    return free_i;
}

int prt_set(PR_TAB *t, int i, int state)
{
    int from;

    if (i < 0 || i >= PR_SLOTS)
        return -1;
    from = t->slot[i].state;
    if (!((from == PR_NEW && (state == PR_RUNNING || state == PR_FREE))
          || (from == PR_RUNNING && state == PR_EXITED)
          || (from == PR_EXITED && state == PR_FREE)))
        return -1;
    t->slot[i].state = state;
    if (state == PR_FREE) {
        t->slot[i].module[0] = '\0';
        t->slot[i].mvs = 0;
    }
    return 0;
}

int prt_find(const PR_TAB *t, int pid)
{
    int i;

    for (i = 0; i < PR_SLOTS; i++)
        if (t->slot[i].state != PR_FREE && t->slot[i].pid == pid)
            return i;
    return -1;
}

int prt_exited(const PR_TAB *t, int pid)
{
    int i, best = -1;

    for (i = 0; i < PR_SLOTS; i++)
        if (t->slot[i].state == PR_EXITED && (pid == -1 || t->slot[i].pid == pid)
            && (best < 0 || t->slot[i].pid < t->slot[best].pid))
            best = i;
    return best;
}

int prt_count(const PR_TAB *t, int state)
{
    int i, n = 0;

    for (i = 0; i < PR_SLOTS; i++)
        if (state == -1 ? t->slot[i].state != PR_FREE : t->slot[i].state == state)
            n++;
    return n;
}

static int listed(const int *pids, int n, int pid)
{
    int j;

    for (j = 0; j < n; j++)
        if (pids[j] > 0 && pids[j] == pid)
            return 1;
    return 0;
}

int prt_xset(const PR_TAB *t, const int *pids, int n)
{
    int i, best = -1;

    for (i = 0; i < PR_SLOTS; i++)
        if (t->slot[i].state == PR_EXITED && listed(pids, n, t->slot[i].pid)
            && (best < 0 || t->slot[i].pid < t->slot[best].pid))
            best = i;
    return best;
}

int prt_nset(const PR_TAB *t, const int *pids, int n, int state)
{
    int i, c = 0;

    for (i = 0; i < PR_SLOTS; i++)
        if ((state == -1 ? t->slot[i].state != PR_FREE : t->slot[i].state == state)
            && listed(pids, n, t->slot[i].pid))
            c++;
    return c;
}
