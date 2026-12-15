/* omvsreg.c - OSE-103 path-to-module registry. SINGLE-USER LAB ONLY (ADR
** 0009). No MVS dependency (host-tested: tests/host/test_omvsreg.py).
**
** The registry is this table, compiled into the shell (spec 3.1: "immutable
** path-to-module registry; only trusted installation can change registry or
** load libraries"). It is const data in the OMVS load module, so nothing the
** shell reads at run time can add, change or redirect an entry: not command
** text, not arguments, not an environment (the shell has none yet). To change
** it, an administrator changes this file, rebuilds and installs OMVS into the
** OSE load library, which RAKF lets only ADMIN-class users update (pinned
** profiles: DATASET * READ; ADMIN ALTER). TRUST BOUNDARY (card, R10-2): the
** lab shell user is such an ADMIN, so that user CAN change the registry; the
** registry protects against command input and against unprivileged users.
**
** Resolution (reg_resolve):
**   - a command word without "/" means /bin/<word> (a fixed search path; no
**     PATH variable exists);
**   - a word with "/" is resolved lexically ("." and ".." and repeated "/"),
**     relative to "/" (the shell has no working directory yet, OSE-104);
**   - the result must equal a registered path exactly (case-sensitive).
** Characters other than A-Z a-z 0-9 . _ - / make the word unknown, so no
** text in a command word is ever interpreted as a data set or member name.
** Only the member name from the table is ever given to LINK.
*/
#include <string.h>
#include "omvs.h"

typedef struct {
    const char *path;
    const char *member;             /* 1-8 characters, upper case */
} REGENT;

static const REGENT registry[] = {
    {"/bin/hello", "HELLO"},        /* OSE-004 hello: prints a line, returns its PARM */
    /* OSE-211: the stream utilities of package OSEUTIL (src/utils/oseutil.ini).
    ** The rows ship with the shell, the members with the package: without a
    ** member the command is refused before LOAD (EXT_NOT_IN_LIBRARY). */
    {"/bin/cat", "CAT"},            /* cat [-u] [-]...: fd 0 to fd 1 (U2: no file operand) */
    {"/bin/wc", "WC"},              /* wc [-c|-m] [-lw] */
    {"/bin/head", "HEAD"},          /* head [-n number] */
#ifdef OMVS_TEST_HOOKS
    /* test build only (OMVST): never in the OMVS registry */
    {"/bin/osejscb", "OSEJSCB"},    /* reads JSCBAUTH while it runs (acceptance 6) */
    {"/bin/abendt", "ABENDT"},      /* ABENDs U0042 (acceptance 3) */
    {"/bin/br14", "IEFBR14"},       /* a system module, not in the OSE library: refused, no LINK */
    {"/bin/envt", "ENVT"},          /* prints getenv() results; OSE-104 acceptance 4 */
    {"/bin/proct", "PROCT"},        /* OSE-203: waits, prints argv/env, ends by mode */
    {"/bin/procu", "PROCU"},        /* OSE-203: the same, a second module name */
    {"/bin/pipew", "PIPEW"},        /* OSE-204: pipe writer, self and own tests */
    {"/bin/piper", "PIPER"},        /* OSE-204: pipe reader */
    {"/bin/ttyt", "TTYT"},          /* OSE-208: terminal descriptor tests */
    {"/bin/ttyr", "TTYR"},          /* OSE-208: the same, a second name */
    {"/bin/pipec1", "PIPEC1"},      /* OSE-209: pipet.c as a filter stage, */
    {"/bin/pipec2", "PIPEC2"},      /* three more names, so a 5-stage job  */
    {"/bin/pipec3", "PIPEC3"},      /* has 5 distinct modules (§6)         */
#endif
    {0, 0}
};

static int name_char(int c)
{
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')
        || c == '.' || c == '_' || c == '-' || c == '/';
}

/* Lexical resolution of word into out (size REG_PATH_MAX + 1); 0 or -1. */
static int resolve(const char *word, char *out)
{
    char tmp[REG_PATH_MAX + 7];
    const char *p, *end;
    unsigned len = 1, clen;

    if (strchr(word, '/') == 0) {
        if (strcmp(word, ".") == 0 || strcmp(word, "..") == 0)
            return -1;
        if (strlen(word) > REG_PATH_MAX - 5)
            return -1;
        strcpy(tmp, "/bin/");
        strcat(tmp, word);
    } else {
        if (strlen(word) > REG_PATH_MAX)
            return -1;
        strcpy(tmp, word);
    }
    out[0] = '/';
    for (p = tmp; *p; p = end) {
        while (*p == '/')
            p++;
        if (!*p)
            break;
        for (end = p; *end && *end != '/'; end++)
            ;
        clen = (unsigned)(end - p);
        if (clen == 1 && p[0] == '.')
            continue;
        if (clen == 2 && p[0] == '.' && p[1] == '.') {
            while (len > 1 && out[len - 1] != '/')
                len--;
            if (len > 1)
                len--;
            continue;
        }
        if ((len > 1 ? len + 1 : len) + clen > REG_PATH_MAX)
            return -1;
        if (len > 1)
            out[len++] = '/';
        memcpy(out + len, p, clen);
        len += clen;
    }
    out[len] = '\0';
    /* a word ending in "/", "/." or "/.." names a directory, never a command */
    {
        unsigned n = strlen(tmp);
        if (tmp[n - 1] == '/' || (n >= 2 && strcmp(tmp + n - 2, "/.") == 0)
            || (n >= 3 && strcmp(tmp + n - 3, "/..") == 0))
            return -1;
    }
    return 0;
}

const char *reg_resolve(const char *word, char *path_out)
{
    char path[REG_PATH_MAX + 1];
    const char *c;
    int i;

    if (path_out)
        path_out[0] = '\0';
    if (!word || !*word)
        return 0;
    for (c = word; *c; c++)
        if (!name_char((unsigned char)*c))
            return 0;
    if (resolve(word, path) != 0)
        return 0;
    if (path_out)
        strcpy(path_out, path);
    for (i = 0; registry[i].path; i++)
        if (strcmp(registry[i].path, path) == 0)
            return registry[i].member;
    return 0;
}

int reg_count(void)
{
    int i;

    for (i = 0; registry[i].path; i++)
        ;
    return i;
}

const char *reg_entry(int i, const char **member)
{
    if (i < 0 || i >= reg_count())
        return 0;
    if (member)
        *member = registry[i].member;
    return registry[i].path;
}

/* Split a command line into its first word (into word, at most
** OMVS_LINE_MAX characters) and the rest after the blanks that follow it. */
const char *reg_split(const char *line, char *word)
{
    unsigned n = 0;

    while (*line == ' ' || *line == '\t')
        line++;
    while (*line && *line != ' ' && *line != '\t' && n < OMVS_LINE_MAX)
        word[n++] = *line++;
    word[n] = '\0';
    while (*line == ' ' || *line == '\t')
        line++;
    return line;
}
