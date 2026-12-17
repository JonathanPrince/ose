/* omvsargs.c - split a command line into words for the built-ins.
** SINGLE-USER LAB ONLY (ADR 0009). OSE-104. No MVS dependency: host-tested.
**
** Words are separated by blanks or tabs. '...' and "..." quote: what is
** inside is taken as it is, blanks included; quoted and unquoted parts
** next to each other make one word (a"b c"d is the word ab cd). There is
** no backslash escape and no $ expansion. The line is split in place.
** OSE-209: every command line is first cut into pipeline stages
** (sh_stages), and each stage's words are then split here; an external
** command's words become its argv (ose_spawn), no longer an unsplit PARM.
*/
#include <string.h>
#include "omvs.h"

int sh_split(char *line, char **argv, int max)
{
    char *in = line, *out;
    int argc = 0;
    char q;

    for (;;) {
        while (*in == ' ' || *in == '\t')
            in++;
        if (*in == '\0')
            break;
        if (argc >= max)
            return SH_SPLIT_TOOMANY;
        argv[argc++] = out = in;
        while (*in && *in != ' ' && *in != '\t') {
            if (*in == '\'' || *in == '"') {
                q = *in++;
                while (*in && *in != q)
                    *out++ = *in++;
                if (*in != q)
                    return SH_SPLIT_QUOTE;
                in++;
            } else {
                *out++ = *in++;
            }
        }
        if (*in)
            in++;                           /* the blank after the word */
        *out = '\0';
    }
    if (argc < max)
        argv[argc] = 0;
    return argc;
}

/* ---- OSE-209: pipeline stages (design note 2026-12-13 §2) */

int sh_haspipe(const char *line)
{
    char q = 0;

    for (; *line; line++) {
        if (q) {
            if (*line == q)
                q = 0;
        } else if (*line == '\'' || *line == '"') {
            q = *line;
        } else if (*line == '|') {
            return 1;
        }
    }
    return 0;
}

static int blank_only(const char *a, const char *e)
{
    for (; a < e; a++)
        if (*a != ' ' && *a != '\t')
            return 0;
    return 1;
}

int sh_stages(char *line, char **stage, int max, int *bg)
{
    char *p, *last = 0, *start, q = 0;
    int pipes = 0, amps = 0, n = 0;

    *bg = 0;
    for (p = line; *p; p++) {               /* one scan: quotes, `|`, `&` */
        if (q) {
            if (*p == q)
                q = 0;
        } else if (*p == '\'' || *p == '"') {
            q = *p;
        } else if (*p == '|') {
            pipes++;
        } else if (*p == '&') {
            amps++;
            last = p;
        }
    }
    if (q)
        return SH_PIPE_QUOTE;
    if (amps) {
        /* only one `&`, and it is the last non-blank character */
        if (amps > 1 || !blank_only(last + 1, p))
            return SH_PIPE_AMP;
        if (pipes)
            return SH_PIPE_BGPIPE;
        *last = '\0';
        *bg = 1;
    }
    start = line;
    q = 0;
    for (p = line;; p++) {
        if (q) {
            if (*p == q)
                q = 0;
            continue;
        }
        if (*p == '\'' || *p == '"') {
            q = *p;
            continue;
        }
        if (*p != '|' && *p != '\0')
            continue;
        if (blank_only(start, p))
            return SH_PIPE_EMPTY;
        if (n >= max)
            return SH_PIPE_TOOMANY;
        stage[n++] = start;
        if (*p == '\0')
            break;
        *p = '\0';
        start = p + 1;
    }
    return n;
}

int sh_jobchk(int n, char *const word[], int (*builtin)(const char *),
              const char *(*resolve)(const char *), int free_slots, int free_pipes, int *bad)
{
    const char *mod[SH_STAGES_MAX];
    int k, j;

    *bad = -1;
    if (n < 1 || n > SH_STAGES_MAX)
        return SH_JOB_ROOM;
    for (k = 0; k < n; k++)                 /* check 2 */
        if (builtin(word[k])) {
            *bad = k;
            return SH_JOB_BUILTIN;
        }
    for (k = 0; k < n; k++) {               /* check 3 */
        mod[k] = resolve(word[k]);
        if (!mod[k]) {
            *bad = k;
            return SH_JOB_NOTFOUND;
        }
    }
    for (k = 1; k < n; k++)                 /* check 4: one instance per module */
        for (j = 0; j < k; j++)
            if (strcmp(mod[j], mod[k]) == 0) {
                *bad = k;
                return SH_JOB_DUP;
            }
    if (free_slots < n || free_pipes < n - 1)   /* check 5 */
        return SH_JOB_ROOM;
    return SH_JOB_OK;
}

/* OSE-211 decision U2 (design note 2026-12-14 §3.2): whether a command whose
** first word is "cat" runs the external /bin/cat (1) or the built-in (0).
** Words from argv[1] are options while they begin with "-" and are not
** exactly "-"; "--" ends them and is consumed; option letters are not
** judged (either cat reports them). External if every remaining word is
** exactly "-", or there is none. SECURITY: the answer decides whether the
** command opens the shell's SVC 244 window (built-in) or starts an
** unauthorized child, so it is pure and host-tested over every form. */
int sh_catext(int argc, char *const argv[])
{
    int i;

    for (i = 1; i < argc; i++) {
        if (argv[i][0] != '-' || argv[i][1] == '\0')
            break;                          /* an operand, "-" included */
        if (argv[i][1] == '-' && argv[i][2] == '\0') {
            i++;                            /* "--" ends the options */
            break;
        }
    }
    for (; i < argc; i++)
        if (strcmp(argv[i], "-") != 0)
            return 0;
    return 1;
}

/* ---- OSE-212: one output redirection (design note 2026-12-15 §3)
** SECURITY: what this finds decides whether a built-in runs with a file
** opened in the SVC 244 window, and every refusal must come before any
** process or window; so it is pure and host-tested over every form.
** A word is "all digits" while every character of it so far is an
** unquoted digit: `2>f` is the refused descriptor form, `'2'>f` and `a2>f`
** are not (POSIX XCU 2.7). The file word ends at an unquoted blank, `|`,
** `&`, `<` or `>`. */
static int word_end(char c)
{
    return c == '\0' || c == ' ' || c == '\t' || c == '|' || c == '&' || c == '<' || c == '>';
}

int sh_redir(char *line, char *file, unsigned fsz, const char **bad)
{
    char *p, *op, *w, q = 0, qq;
    int kind = SH_REDIR_NONE, k, inword = 0, alldig = 0;
    unsigned n;

    *bad = "";
    file[0] = '\0';
    for (p = line; *p; p++) {
        if (q) {
            if (*p == q)
                q = 0;
            continue;
        }
        if (*p == '\'' || *p == '"') {
            q = *p;
            inword = 1;
            alldig = 0;
            continue;
        }
        if (*p == ' ' || *p == '\t' || *p == '|' || *p == '&') {
            inword = 0;
            continue;
        }
        if (*p == '<') {
            *bad = "<";
            return SH_REDIR_NOTSUP;
        }
        if (*p != '>') {
            if (!inword) {
                inword = 1;
                alldig = 1;
            }
            if (*p < '0' || *p > '9')
                alldig = 0;
            continue;
        }
        if (inword && alldig) {
            *bad = "n>";
            return SH_REDIR_NOTSUP;
        }
        if (kind != SH_REDIR_NONE)
            return SH_REDIR_TWO;
        op = p;
        k = SH_REDIR_OUT;
        if (p[1] == '>') {
            k = SH_REDIR_APPEND;
            p++;
        }
        if (p[1] == '>' || p[1] == '|' || p[1] == '&' || p[1] == '<') {
            *bad = p[1] == '>' ? ">>>" : p[1] == '|' ? ">|" : p[1] == '&' ? ">&" : "<";
            return SH_REDIR_NOTSUP;
        }
        for (w = p + 1; *w == ' ' || *w == '\t'; w++)
            ;
        if (word_end(*w))
            return SH_REDIR_NOFILE;
        n = 0;
        while (!word_end(*w)) {
            if (*w == '\'' || *w == '"') {
                qq = *w++;
                while (*w && *w != qq) {
                    if (n + 1 >= fsz)
                        return SH_REDIR_LONG;
                    file[n++] = *w++;
                }
                if (*w != qq)
                    return SH_REDIR_QUOTE;
                w++;
            } else {
                if (n + 1 >= fsz)
                    return SH_REDIR_LONG;
                file[n++] = *w++;
            }
        }
        file[n] = '\0';
        if (n == 0)
            return SH_REDIR_NOFILE;         /* '' or "": no name */
        memset(op, ' ', (size_t)(w - op));  /* the operator and its word */
        kind = k;
        p = w - 1;
        inword = 0;
    }
    return kind;
}
