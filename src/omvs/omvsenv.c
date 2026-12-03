/* omvsenv.c - the shell's environment variables. SINGLE-USER LAB ONLY
** (ADR 0009). OSE-104 acceptance 4. No MVS dependency: host-tested.
**
** A small table, set by the built-ins `export NAME=value` and `unset NAME`,
** in the order the names were first set. Every variable is exported: the
** shell passes all of them to each external command as an OSE environment
** block (src/cmds/oseenv.h), built afresh for each command, so a command
** can never change this table.
**
** Names: a letter or "_", then letters, digits or "_", at most
** OSE_ENV_NAME_MAX (32). Values: at most SH_ENV_VALUE_MAX characters.
*/
#include <string.h>
#include "omvs.h"
#include "../cmds/oseenv.h"

typedef struct {
    char name[OSE_ENV_NAME_MAX + 1];
    char value[SH_ENV_VALUE_MAX + 1];
} VAR;

static VAR g_var[SH_ENV_MAX];
static int g_nvar;

static int alpha(int c)
{
    return (c >= 'a' && c <= 'i') || (c >= 'j' && c <= 'r') || (c >= 's' && c <= 'z')
        || (c >= 'A' && c <= 'I') || (c >= 'J' && c <= 'R') || (c >= 'S' && c <= 'Z') || c == '_';
}

static int digit(int c)
{
    return c >= '0' && c <= '9';
}

int sh_env_valid(const char *name)
{
    int i;

    if (!name || !alpha((unsigned char)name[0]))
        return 0;
    for (i = 1; name[i]; i++)
        if (!alpha((unsigned char)name[i]) && !digit((unsigned char)name[i]))
            return 0;
    return i <= OSE_ENV_NAME_MAX;
}

static int find(const char *name)
{
    int i;

    for (i = 0; i < g_nvar; i++)
        if (strcmp(g_var[i].name, name) == 0)
            return i;
    return -1;
}

int sh_env_set(const char *name, const char *value)
{
    int i;

    if (!sh_env_valid(name))
        return SH_ENV_EINVAL;
    if (strlen(value) > SH_ENV_VALUE_MAX)
        return SH_ENV_ETOOLONG;
    i = find(name);
    if (i < 0) {
        if (g_nvar >= SH_ENV_MAX)
            return SH_ENV_EFULL;
        i = g_nvar++;
        strcpy(g_var[i].name, name);
    }
    strcpy(g_var[i].value, value);
    return 0;
}

const char *sh_env_get(const char *name)
{
    int i = find(name);

    return i < 0 ? 0 : g_var[i].value;
}

int sh_env_unset(const char *name)
{
    int i;

    if (!sh_env_valid(name))
        return SH_ENV_EINVAL;
    i = find(name);
    if (i >= 0) {
        memmove(&g_var[i], &g_var[i + 1], (g_nvar - i - 1) * sizeof g_var[0]);
        g_nvar--;
    }
    return 0;
}

int sh_env_count(void)
{
    return g_nvar;
}

const char *sh_env_entry(int i, const char **value)
{
    if (i < 0 || i >= g_nvar)
        return 0;
    if (value)
        *value = g_var[i].value;
    return g_var[i].name;
}

void sh_env_reset(void)
{
    g_nvar = 0;
}

int sh_env_block(void *buf, unsigned size)
{
    unsigned char *b = (unsigned char *)buf;
    unsigned off = OSE_ENVBLK_HDR, count = (unsigned)g_nvar, n, v;
    int i;

    if (size < OSE_ENVBLK_HDR || size > OSE_ENVBLK_MAX)
        return -1;
    for (i = 0; i < g_nvar; i++) {
        n = strlen(g_var[i].name);
        v = strlen(g_var[i].value);
        if (off + n + 1 + v + 1 > size)
            return -1;
        memcpy(b + off, g_var[i].name, n);
        b[off + n] = '=';
        memcpy(b + off + n + 1, g_var[i].value, v + 1);
        off += n + 1 + v + 1;
    }
    memcpy(b, OSE_ENVBLK_EYE, 8);
    memcpy(b + 8, &off, sizeof off);
    memcpy(b + 12, &count, sizeof count);
    return (int)off;
}
