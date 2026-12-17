/* omvsline.c - OSE-101 line classification. SINGLE-USER LAB ONLY (ADR 0009).
**
** No MVS dependency. The skeleton knows only:
**   (blank)        ignored
**   exit [n]       leave the shell with exit code n (0..255, default 0);
**                  any other operand is LINE_BADEXIT
**   _name ...      a test hook (only acted on in the OMVST test build)
**   a | b ...      OSE-209: LINE_PIPE, any other line with an unquoted `|`
**                  (tested before `exit`, so `exit | x` is a pipeline with
**                  a built-in in it, refused by the shell)
**   anything else  LINE_OTHER: an external command (omvsreg.c, OSE-103)
** OSE-212 (R212-2): line_redir_pre finds a redirection on the words the
** shell handles before run_line (exit, test hooks that are not built-ins),
** so that they get run_line's refusal instead of their own handling.
*/
#include <ctype.h>
#include <stdlib.h>
#include <string.h>
#include "omvs.h"

static const char *skip_blanks(const char *p)
{
    while (*p == ' ' || *p == '\t')
        p++;
    return p;
}

int line_classify(const char *line, int *exit_code, const char **arg)
{
    const char *p = skip_blanks(line);
    const char *q;
    long n;
    char *end;

    *exit_code = 0;
    *arg = p;
    if (*p == '\0')
        return LINE_EMPTY;
    if (*p != '_' && sh_haspipe(p))
        return LINE_PIPE;
    /* Case-insensitive until the guest shows whether TGET EDIT folds case. */
    if (tolower((unsigned char)p[0]) == 'e' && tolower((unsigned char)p[1]) == 'x'
        && tolower((unsigned char)p[2]) == 'i' && tolower((unsigned char)p[3]) == 't'
        && (p[4] == '\0' || p[4] == ' ' || p[4] == '\t')) {
        q = skip_blanks(p + 4);
        if (*q == '\0')
            return LINE_EXIT;
        n = strtol(q, &end, 10);
        end = (char *)skip_blanks(end);
        if (*end != '\0' || n < 0 || n > 255 || !isdigit((unsigned char)*q))
            return LINE_BADEXIT;
        *exit_code = (int)n;
        return LINE_EXIT;
    }
    if (*p == '_')
        return LINE_HOOK;
    return LINE_OTHER;
}

/* OSE-212 R212-2 (design note §4, decision W): exit and the test-hook words
** that are not built-ins are handled before run_line, so a redirection on
** them must be refused here. kind is line_classify's answer for line.
** Returns SH_REDIR_NONE (not such a line, or no redirection operator), or
** what sh_redir found: SH_REDIR_OUT/_APPEND (the caller refuses it as M-5)
** or a negative SH_REDIR_* (the caller gives its grammar message), with
** *bad as sh_redir sets it. builtin(word): 1 if word is in the built-in
** table (the test built-ins _mkfile, _mkbin, _sha reach run_line). */
int line_redir_pre(int kind, const char *line, int (*builtin)(const char *), const char **bad)
{
    char buf[OMVS_LINE_MAX + 1], word[OMVS_LINE_MAX + 1], file[OMVS_LINE_MAX + 1];
    const char *p = skip_blanks(line);
    size_t n;

    *bad = "";
    if (kind != LINE_EXIT && kind != LINE_BADEXIT && kind != LINE_HOOK)
        return SH_REDIR_NONE;
    if (kind == LINE_HOOK) {
        n = strcspn(p, " \t");
        memcpy(word, p, n);
        word[n] = '\0';
        if (builtin(word))
            return SH_REDIR_NONE;           /* run_line refuses or redirects it */
    }
    strncpy(buf, p, OMVS_LINE_MAX);
    buf[OMVS_LINE_MAX] = '\0';
    return sh_redir(buf, file, sizeof file, bad);
}
