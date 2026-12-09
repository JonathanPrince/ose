/* prargv.c - argv[1..] -> the text of an EXEC PARM. SINGLE-USER LAB ONLY
** (ADR 0009). OSE-203, design §3 (review R203-3). No MVS dependency:
** host-tested.
**
** The child splits the PARM with libc370's own tokenizer (libc370
** src/mvs/crt/@@start.c:212-235 at fcde4e88): words are separated by blanks
** (only X'40'/' '), a word starting with '"' runs to the next '"', and there
** is no escape. It keeps at most MAXPARMS - 1 = 49 words after argv[0]
** (@@start.c:44, 215) and drops the rest without a word, so more than 49 is
** refused here.
*/
#include <string.h>
#include "process.h"

int pr_argv_parm(char *const argv[], char *text, unsigned *len)
{
    unsigned n = 0, w, words = 0;
    int i, quote;

    *len = 0;
    if (!argv || !argv[0])
        return 0;
    for (i = 1; argv[i]; i++) {
        if (++words > PR_ARGS_MAX)
            return E2BIG;
        if (strchr(argv[i], '"'))
            return EINVAL;
        w = strlen(argv[i]);
        quote = w == 0 || strchr(argv[i], ' ') != 0;
        if (n + (n ? 1 : 0) + w + (quote ? 2 : 0) > PR_PARM_MAX)
            return E2BIG;
        if (n)
            text[n++] = ' ';
        if (quote)
            text[n++] = '"';
        memcpy(text + n, argv[i], w);
        n += w;
        if (quote)
            text[n++] = '"';
    }
    *len = n;
    return 0;
}
