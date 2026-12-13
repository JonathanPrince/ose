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
*/
#include <ctype.h>
#include <stdlib.h>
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
