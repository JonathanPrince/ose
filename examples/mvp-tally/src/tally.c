/* TALLY: MVP package example 2 of the reusable MVS/CE development platform.
 * Counts the blank-separated words in its PARM, prints them as
 * "TALLY WORDS=<n>", and returns <n> as the return code (0 without PARM). */
#include <stdio.h>

int
main(int argc, char **argv)
{
    int words = argc > 1 ? argc - 1 : 0;

    printf("TALLY WORDS=%d\n", words);
    return words;
}
