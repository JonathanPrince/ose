/* prenv.c - the caller's envp and cwd -> an OSE environment block
** (src/cmds/oseenv.h). SINGLE-USER LAB ONLY (ADR 0009). OSE-203, design §3
** (review R203-9). No MVS dependency: host-tested.
**
** Same layout as the shell's sh_env_block (src/omvs/omvsenv.c), which
** serializes the shell's table; this one serializes what the caller passes.
** Every input is checked before buf is written (rules in process.h).
*/
#include <string.h>
#include "process.h"
#include "../cmds/oseenv.h"

static int alpha(int c)
{
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_';
}

static int digit(int c)
{
    return c >= '0' && c <= '9';
}

/* Length of a valid name ending at '=', or 0. */
static unsigned name_len(const char *s)
{
    unsigned i;

    if (!alpha((unsigned char)s[0]))
        return 0;
    for (i = 1; s[i] && s[i] != '='; i++)
        if (!alpha((unsigned char)s[i]) && !digit((unsigned char)s[i]))
            return 0;
    if (s[i] != '=' || i > OSE_ENV_NAME_MAX)
        return 0;
    return i;
}

static int is_pwd(const char *s, unsigned n)
{
    return n == 3 && memcmp(s, "PWD", 3) == 0;
}

int pr_env_build(void *buf, unsigned size, char *const envp[], const char *cwd)
{
    unsigned char *b = (unsigned char *)buf;
    unsigned off = OSE_ENVBLK_HDR, count = 0, n, v, cw = 0, j;
    int i, k, pwd_at = -1;

    if (size < OSE_ENVBLK_HDR || size > OSE_ENVBLK_MAX)
        return -E2BIG;
    if (cwd) {
        cw = strlen(cwd);
        if (cw == 0 || cwd[0] != '/')
            return -EINVAL;
        if (cw > PR_CWD_MAX)
            return -E2BIG;
    }
    /* pass 1: check everything and size it */
    for (i = 0; envp && envp[i]; i++) {
        n = name_len(envp[i]);
        if (n == 0)
            return -EINVAL;
        for (k = 0; k < i; k++)
            if (name_len(envp[k]) == n && memcmp(envp[k], envp[i], n) == 0)
                return -EINVAL;
        v = strlen(envp[i] + n + 1);
        if (cwd && is_pwd(envp[i], n)) {
            pwd_at = i;                 /* replaced: its own value is not used */
            v = cw;
        } else if (v > PR_VALUE_MAX) {
            return -E2BIG;
        }
        off += n + 1 + v + 1;
        count++;
    }
    if (cwd && pwd_at < 0) {
        off += 4 + cw + 1;
        count++;
    }
    if (count > OSE_ENVBLK_COUNT || off > size)
        return -E2BIG;
    /* pass 2: write */
    off = OSE_ENVBLK_HDR;
    for (i = 0; envp && envp[i]; i++) {
        n = name_len(envp[i]);
        memcpy(b + off, envp[i], n + 1);
        off += n + 1;
        if (i == pwd_at) {
            memcpy(b + off, cwd, cw + 1);
            off += cw + 1;
        } else {
            j = strlen(envp[i] + n + 1);
            memcpy(b + off, envp[i] + n + 1, j + 1);
            off += j + 1;
        }
    }
    if (cwd && pwd_at < 0) {
        memcpy(b + off, "PWD=", 4);
        memcpy(b + off + 4, cwd, cw + 1);
        off += 4 + cw + 1;
    }
    memcpy(b, OSE_ENVBLK_EYE, 8);
    memcpy(b + 8, &off, sizeof off);
    memcpy(b + 12, &count, sizeof count);
    return (int)off;
}
