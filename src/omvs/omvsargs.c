/* omvsargs.c - split a command line into words for the built-ins.
** SINGLE-USER LAB ONLY (ADR 0009). OSE-104. No MVS dependency: host-tested.
**
** Words are separated by blanks or tabs. '...' and "..." quote: what is
** inside is taken as it is, blanks included; quoted and unquoted parts
** next to each other make one word (a"b c"d is the word ab cd). There is
** no backslash escape and no $ expansion. The line is split in place.
** External commands are not split here: they get the rest of the line as
** their PARM, as in OSE-103.
*/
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
