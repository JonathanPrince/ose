/* OSE-104 host test: the shell's word splitting (omvsargs.c), its variable
** table and environment block (omvsenv.c), and the command-side block
** reader (src/cmds/oseenvw.c). OSE-209: pipeline stages and the `&` rule
** (sh_stages, the table of design note 2026-12-13 §2), the job checks
** (sh_jobchk, §4) and LINE_PIPE (omvsline.c). OSE-212: the output
** redirection scan (sh_redir, design note 2026-12-15 §3). Pure C; built by
** tests/host/test_omvscmd.py. */
#include <stdio.h>
#include <string.h>
#include "omvs.h"
#include "oseenv.h"

static int g_ok, g_fail;

#define CHECK(c, ...) do { if (c) g_ok++; else { g_fail++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

static void split_is(const char *line, int want, const char *w0, const char *w1, const char *w2)
{
    char buf[300], *argv[SH_ARGS_MAX + 1];
    int n;

    strcpy(buf, line);
    n = sh_split(buf, argv, SH_ARGS_MAX);
    CHECK(n == want, "split [%s]: %d words, want %d", line, n, want);
    if (n != want || n < 0)
        return;
    if (w0) CHECK(strcmp(argv[0], w0) == 0, "split [%s] word 0 [%s]", line, argv[0]);
    if (w1) CHECK(strcmp(argv[1], w1) == 0, "split [%s] word 1 [%s]", line, argv[1]);
    if (w2) CHECK(strcmp(argv[2], w2) == 0, "split [%s] word 2 [%s]", line, argv[2]);
    CHECK(argv[n] == 0, "split [%s]: argv[%d] is not NULL", line, n);
}

static void test_split(void)
{
    char buf[400], *argv[4];
    int i;

    split_is("", 0, 0, 0, 0);
    split_is("   \t ", 0, 0, 0, 0);
    split_is("ls", 1, "ls", 0, 0);
    split_is("  cp  a\tb  ", 3, "cp", "a", "b");
    split_is("echo 'a  b' c", 3, "echo", "a  b", "c");
    split_is("echo \"x y\"z w", 3, "echo", "x yz", "w");
    split_is("echo a\"b c\"d", 2, "echo", "ab cd", 0);
    split_is("echo '' x", 3, "echo", "", "x");
    split_is("echo \"it's\"", 2, "echo", "it's", 0);
    split_is("echo 'open", SH_SPLIT_QUOTE, 0, 0, 0);
    split_is("echo \"open", SH_SPLIT_QUOTE, 0, 0, 0);
    split_is("echo $HOME", 2, "echo", "$HOME", 0);   /* no expansion */
    /* too many words */
    buf[0] = '\0';
    for (i = 0; i < 5; i++)
        strcat(buf, "w ");
    CHECK(sh_split(buf, argv, 4) == SH_SPLIT_TOOMANY, "5 words into 4");
    strcpy(buf, "a b c d");
    CHECK(sh_split(buf, argv, 4) == 4, "4 words into 4");
}

/* ---- OSE-209: stages */

/* want: stage count or SH_PIPE_*; then bg and up to 5 expected stages
** (exact text, blanks included; 0 = do not check) */
static void stages_is(const char *line, int want, int wbg, const char *s0, const char *s1,
                      const char *s2, const char *s3, const char *s4)
{
    char buf[300], *st[SH_STAGES_MAX + 1];
    const char *w[5];
    int n, bg = 9, i;

    w[0] = s0; w[1] = s1; w[2] = s2; w[3] = s3; w[4] = s4;
    strcpy(buf, line);
    n = sh_stages(buf, st, SH_STAGES_MAX, &bg);
    CHECK(n == want, "stages [%s]: %d, want %d", line, n, want);
    if (n != want || n < 0)
        return;
    CHECK(bg == wbg, "stages [%s]: bg %d, want %d", line, bg, wbg);
    for (i = 0; i < n && i < 5; i++)
        if (w[i])
            CHECK(strcmp(st[i], w[i]) == 0, "stages [%s] stage %d [%s], want [%s]", line, i, st[i], w[i]);
}

/* stage k's words after sh_split */
static void words_are(const char *line, int k, int want, const char *w0, const char *w1)
{
    char buf[300], *st[SH_STAGES_MAX], *argv[SH_ARGS_MAX + 1];
    int n, bg, c;

    strcpy(buf, line);
    n = sh_stages(buf, st, SH_STAGES_MAX, &bg);
    CHECK(n > k, "words [%s]: %d stages", line, n);
    if (n <= k)
        return;
    c = sh_split(st[k], argv, SH_ARGS_MAX);
    CHECK(c == want, "words [%s] stage %d: %d words, want %d", line, k, c, want);
    if (c != want || c < 1)
        return;
    if (w0) CHECK(strcmp(argv[0], w0) == 0, "words [%s] stage %d word 0 [%s]", line, k, argv[0]);
    if (w1 && c > 1) CHECK(strcmp(argv[1], w1) == 0, "words [%s] stage %d word 1 [%s]", line, k, argv[1]);
}

static void test_stages(void)
{
    /* plain lines: one stage, nothing changed */
    stages_is("hello", 1, 0, "hello", 0, 0, 0, 0);
    stages_is("  cp a b  ", 1, 0, "  cp a b  ", 0, 0, 0, 0);
    /* table row 1: a | b, a|b, a |b */
    stages_is("a | b", 2, 0, "a ", " b", 0, 0, 0);
    stages_is("a|b", 2, 0, "a", "b", 0, 0, 0);
    stages_is("a |b", 2, 0, "a ", "b", 0, 0, 0);
    /* row 2: a quoted | is a word character */
    stages_is("echo 'x|y' | b", 2, 0, "echo 'x|y' ", " b", 0, 0, 0);
    stages_is("a \"|\" | b", 2, 0, "a \"|\" ", " b", 0, 0, 0);
    words_are("echo 'x|y' | b", 0, 2, "echo", "x|y");
    words_are("a \"|\" | b", 0, 2, "a", "|");
    stages_is("a '|' b", 1, 0, "a '|' b", 0, 0, 0, 0);
    /* row 3: empty stages */
    stages_is("| a", SH_PIPE_EMPTY, 0, 0, 0, 0, 0, 0);
    stages_is("a |", SH_PIPE_EMPTY, 0, 0, 0, 0, 0, 0);
    stages_is("a |   ", SH_PIPE_EMPTY, 0, 0, 0, 0, 0, 0);
    stages_is("a | | b", SH_PIPE_EMPTY, 0, 0, 0, 0, 0, 0);
    stages_is("|", SH_PIPE_EMPTY, 0, 0, 0, 0, 0, 0);
    /* row 4: || */
    stages_is("a || b", SH_PIPE_EMPTY, 0, 0, 0, 0, 0, 0);
    /* row 5: a background pipeline */
    stages_is("a | b &", SH_PIPE_BGPIPE, 0, 0, 0, 0, 0, 0);
    stages_is("a | b&", SH_PIPE_BGPIPE, 0, 0, 0, 0, 0, 0);
    stages_is("a|b & ", SH_PIPE_BGPIPE, 0, 0, 0, 0, 0, 0);
    /* row 6: & next to | */
    stages_is("a & | b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a | & b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a&|b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a|&b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    /* row 7: a trailing & on one stage: background, removed */
    stages_is("a &", 1, 1, "a ", 0, 0, 0, 0);
    stages_is("a&", 1, 1, "a", 0, 0, 0, 0);
    stages_is("proct 5 0 x &  ", 1, 1, "proct 5 0 x ", 0, 0, 0, 0);
    stages_is("&", SH_PIPE_EMPTY, 1, 0, 0, 0, 0, 0);
    /* row 8: leading & */
    stages_is("& a", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("  &a", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    /* row 9: middle, adjacent and doubled & */
    stages_is("a & b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a&b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a && b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a &&", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a & &", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a | b & c", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    stages_is("a & b | c", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    /* row 10: a quoted & is a word character */
    stages_is("echo 'a&b'", 1, 0, "echo 'a&b'", 0, 0, 0, 0);
    stages_is("x \"&\"", 1, 0, "x \"&\"", 0, 0, 0, 0);
    stages_is("a '&' | b", 2, 0, "a '&' ", " b", 0, 0, 0);
    stages_is("a '|&' b", 1, 0, "a '|&' b", 0, 0, 0, 0);
    stages_is("a \"a&b\" | b", 2, 0, 0, 0, 0, 0, 0);
    stages_is("a '&' &", 1, 1, "a '&' ", 0, 0, 0, 0);
    words_are("echo 'a&b'", 0, 2, "echo", "a&b");
    /* row 11: a built-in line is scanned too: echo a&b is refused */
    stages_is("echo a&b", SH_PIPE_AMP, 0, 0, 0, 0, 0, 0);
    /* row 12: 5 stages fit, 6 do not */
    stages_is("a|b|c|d|e", 5, 0, "a", "b", "c", "d", "e");
    stages_is("a | b | c | d | e | f", SH_PIPE_TOOMANY, 0, 0, 0, 0, 0, 0);
    /* quotes */
    stages_is("echo 'open | b", SH_PIPE_QUOTE, 0, 0, 0, 0, 0, 0);
    stages_is("a | b \"x", SH_PIPE_QUOTE, 0, 0, 0, 0, 0, 0);
    stages_is("a '' | b", 2, 0, "a '' ", " b", 0, 0, 0);
    stages_is("'' | b", 2, 0, "'' ", " b", 0, 0, 0);
    /* sh_haspipe agrees with the scan */
    CHECK(sh_haspipe("a|b") && sh_haspipe("x 'y' | z") && !sh_haspipe("a '|' b") && !sh_haspipe("a \"|\"")
          && !sh_haspipe("") && !sh_haspipe("a 'b|"), "sh_haspipe");
}

/* ---- OSE-209: the job checks */

static int g_bi_calls, g_res_calls;

static int t_builtin(const char *w)
{
    g_bi_calls++;
    return strcmp(w, "cd") == 0 || strcmp(w, "echo") == 0 || strcmp(w, "wait") == 0 || strcmp(w, "exit") == 0;
}

static const char *t_resolve(const char *w)
{
    g_res_calls++;
    if (strcmp(w, "cat") == 0 || strcmp(w, "/bin/cat") == 0)
        return "CAT";
    if (strcmp(w, "pipew") == 0) return "PIPEW";
    if (strcmp(w, "piper") == 0) return "PIPER";
    if (strcmp(w, "pipec1") == 0) return "PIPEC1";
    if (strcmp(w, "pipec2") == 0) return "PIPEC2";
    if (strcmp(w, "pipec3") == 0) return "PIPEC3";
    return 0;
}

/* OSE-211 U2: sh_catext over every form of design note §3.2 and §8.1 */
static void catext_is(const char *line, int want)
{
    char buf[200], *argv[40];
    int argc;

    strcpy(buf, line);
    argc = sh_split(buf, argv, 39);
    CHECK(argc > 0 && sh_catext(argc, argv) == want, "sh_catext [%s] want %d", line, want);
}

/* R211-10: run_line splits the routing copy as run_job does, with
** PR_ARGS_MAX + 2 = 51 words (src/process/process.h: 49 after argv[0]),
** not with the built-in's SH_ARGS_MAX (32). (words) is the count of
** "cat", then (opts), then "-" operands up to (words). */
#define ROUTE_MAX 51
static void route_line(int words, const char *opts, char *line)
{
    int i, n = 1;

    strcpy(line, "cat");
    if (opts) {
        strcat(line, " ");
        strcat(line, opts);
        n++;
    }
    for (i = n; i < words; i++)
        strcat(line, " -");
}

/* sh_split cuts its input, so each split gets a fresh copy of (line) */
static int split_copy(const char *line, char *buf, char **argv, int max)
{
    strcpy(buf, line);
    return sh_split(buf, argv, max);
}

static void test_catext_bounds(void)
{
    char line[400], buf[400], *argv[ROUTE_MAX + 1];
    int c;

    CHECK(SH_ARGS_MAX == 32, "SH_ARGS_MAX %d", SH_ARGS_MAX);
    /* cat and 32 "-": 33 words; the old split (SH_ARGS_MAX) said TOOMANY,
    ** so the command stayed the built-in */
    route_line(33, 0, line);
    c = split_copy(line, buf, argv, ROUTE_MAX);
    CHECK(c == 33 && sh_catext(c, argv) == 1, "33 words: %d, external", c);
    CHECK(split_copy(line, buf, argv, SH_ARGS_MAX) == SH_SPLIT_TOOMANY, "33 words over SH_ARGS_MAX");
    /* the largest accepted form: cat -x and 48 "-": 49 words after argv[0],
    ** PARM text (after "cat ") at most 100 characters */
    route_line(50, "-x", line);
    c = split_copy(line, buf, argv, ROUTE_MAX);
    CHECK(c == 50 && sh_catext(c, argv) == 1, "50 words: %d, external", c);
    CHECK(strlen(line) - 4 <= 100, "50 words: PARM %d characters", (int)strlen(line) - 4);
    /* the first process-limit violation: 50 after argv[0], still routed to
    ** the process path, which refuses it with E2BIG */
    route_line(51, "-x", line);
    c = split_copy(line, buf, argv, ROUTE_MAX);
    CHECK(c == 51 && sh_catext(c, argv) == 1, "51 words: %d, external (E2BIG there)", c);
    /* beyond the routing split: TOOMANY, the built-in refuses it */
    route_line(52, 0, line);
    CHECK(split_copy(line, buf, argv, ROUTE_MAX) == SH_SPLIT_TOOMANY, "52 words");
}

static void test_catext(void)
{
    catext_is("cat", 1);                /* reads fd 0 */
    catext_is("cat -u", 1);
    catext_is("cat -", 1);              /* meaning changes: standard input */
    catext_is("cat -- -", 1);
    catext_is("cat -- --", 0);          /* operand "--" is a file */
    catext_is("cat ./-", 0);            /* the way to name the file "-" */
    catext_is("cat FILE", 0);
    catext_is("cat -- FILE", 0);
    catext_is("cat -x", 1);             /* external usage error, status 2 */
    catext_is("cat -x FILE", 0);
    catext_is("cat -u FILE", 0);        /* built-in (U2b: -u accepted) */
    catext_is("cat -u -", 1);
    catext_is("cat -uu", 1);
    catext_is("cat - -", 1);
    catext_is("cat -- -- -", 0);
    catext_is("cat - FILE", 0);
    catext_is("cat FILE -", 0);
    catext_is("cat --", 1);
    catext_is("cat -u -- -", 1);
    catext_is("cat \"-\"", 1);         /* quotes are removed before the test */
    catext_is("cat 'x y'", 0);
    catext_is("cat \"\"", 0);           /* an empty operand is a file name */
    test_catext_bounds();
}

static void test_jobchk(void)
{
    char *w2[] = {"pipew", "piper"};
    char *w5[] = {"pipew", "pipec1", "pipec2", "pipec3", "piper"};
    char *wb[] = {"pipew", "cd"};
    char *wx[] = {"exit", "piper"};
    char *wn[] = {"nosuch", "piper"};
    char *wd[] = {"cat", "/bin/cat"};
    char *wnb[] = {"nosuch", "echo"};
    char *wnd[] = {"cat", "cat", "nosuch"};
    char *w1[] = {"cat"};
    int bad;

    CHECK(sh_jobchk(2, w2, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_OK && bad == -1, "2 stages ok");
    CHECK(sh_jobchk(5, w5, t_builtin, t_resolve, 5, 4, &bad) == SH_JOB_OK, "5 stages ok in 5 slots, 4 pipes");
    CHECK(sh_jobchk(1, w1, t_builtin, t_resolve, 1, 0, &bad) == SH_JOB_OK, "one stage needs no pipe");
    CHECK(sh_jobchk(1, w1, t_builtin, t_resolve, 0, 4, &bad) == SH_JOB_ROOM, "one stage needs a slot");
    CHECK(sh_jobchk(2, wb, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_BUILTIN && bad == 1, "built-in");
    CHECK(sh_jobchk(2, wx, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_BUILTIN && bad == 0, "exit in a pipeline");
    CHECK(sh_jobchk(2, wn, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_NOTFOUND && bad == 0, "not found");
    CHECK(sh_jobchk(2, wd, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_DUP && bad == 1,
          "the same module under two spellings");
    CHECK(sh_jobchk(5, w5, t_builtin, t_resolve, 4, 4, &bad) == SH_JOB_ROOM, "4 free slots for 5 stages");
    CHECK(sh_jobchk(5, w5, t_builtin, t_resolve, 8, 3, &bad) == SH_JOB_ROOM, "3 free pipes for 5 stages");
    CHECK(sh_jobchk(2, w2, t_builtin, t_resolve, 8, 0, &bad) == SH_JOB_ROOM, "no free pipe");
    CHECK(sh_jobchk(6, w5, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_ROOM, "6 stages");
    CHECK(sh_jobchk(0, w5, t_builtin, t_resolve, 8, 4, &bad) == SH_JOB_ROOM, "0 stages");
    /* the order of §4: built-ins (2), then the registry (3), then duplicates
    ** (4), then room (5) */
    CHECK(sh_jobchk(2, wnb, t_builtin, t_resolve, 0, 0, &bad) == SH_JOB_BUILTIN && bad == 1,
          "a built-in is found before an earlier unknown word");
    CHECK(sh_jobchk(3, wnd, t_builtin, t_resolve, 0, 0, &bad) == SH_JOB_NOTFOUND && bad == 2,
          "not found before a duplicate, before room");
    CHECK(sh_jobchk(2, wd, t_builtin, t_resolve, 0, 0, &bad) == SH_JOB_DUP, "a duplicate before room");
    /* no side effect: only the two callbacks are called */
    g_bi_calls = g_res_calls = 0;
    sh_jobchk(5, w5, t_builtin, t_resolve, 8, 4, &bad);
    CHECK(g_bi_calls == 5 && g_res_calls == 5, "each word checked once: %d %d", g_bi_calls, g_res_calls);
}

/* ---- OSE-209: LINE_PIPE before `exit` */
static void test_line(void)
{
    const char *arg;
    int code;

    CHECK(line_classify("a | b", &code, &arg) == LINE_PIPE, "a | b");
    CHECK(line_classify("  exit | cat", &code, &arg) == LINE_PIPE && strcmp(arg, "exit | cat") == 0,
          "exit | cat is a pipeline");
    CHECK(line_classify("exit 3", &code, &arg) == LINE_EXIT && code == 3, "exit 3");
    CHECK(line_classify("exit x|", &code, &arg) == LINE_PIPE, "exit x| is a pipeline (refused later)");
    CHECK(line_classify("exit '|'", &code, &arg) == LINE_BADEXIT, "a quoted | is not a pipeline");
    CHECK(line_classify("_pipe 'a' 'b|c'", &code, &arg) == LINE_HOOK, "hooks keep their own quoting");
    CHECK(line_classify("_x | y", &code, &arg) == LINE_HOOK, "a hook line is never a pipeline");
    CHECK(line_classify("echo 'a|b'", &code, &arg) == LINE_OTHER, "quoted |");
    CHECK(line_classify("hello", &code, &arg) == LINE_OTHER, "simple command");
}

static int count_cb(const char *name, const char *value, void *ctx)
{
    char *out = (char *)ctx;
    strcat(out, name);
    strcat(out, "=");
    strcat(out, value);
    strcat(out, ";");
    return 0;
}

static void test_env(void)
{
    static unsigned char blk[OSE_ENVBLK_MAX];
    char got[OSE_ENVBLK_MAX], big[SH_ENV_VALUE_MAX + 2], name[40];
    const char *v;
    unsigned len, cnt;
    int n, i;

    sh_env_reset();
    CHECK(sh_env_valid("A") && sh_env_valid("_x9") && sh_env_valid("OSE104A"), "valid names");
    CHECK(!sh_env_valid("") && !sh_env_valid("9a") && !sh_env_valid("a-b") && !sh_env_valid("a=b")
          && !sh_env_valid("a b") && !sh_env_valid(0), "invalid names");
    memset(name, 'N', 32); name[32] = '\0';
    CHECK(sh_env_valid(name), "32-character name");
    name[32] = 'N'; name[33] = '\0';
    CHECK(!sh_env_valid(name), "33-character name");

    CHECK(sh_env_set("A", "1") == 0 && sh_env_set("B", "two words") == 0 && sh_env_set("C", "") == 0, "set");
    CHECK(sh_env_set("A", "one") == 0, "set again");
    v = sh_env_get("A");
    CHECK(v && strcmp(v, "one") == 0, "A=one");
    CHECK(sh_env_get("Z") == 0, "Z unset");
    CHECK(sh_env_count() == 3, "3 variables");
    CHECK(strcmp(sh_env_entry(0, &v), "A") == 0 && strcmp(v, "one") == 0, "order: A first, updated in place");
    CHECK(sh_env_entry(3, 0) == 0 && sh_env_entry(-1, 0) == 0, "entry out of range");
    CHECK(sh_env_set("1x", "v") == SH_ENV_EINVAL, "set invalid");
    memset(big, 'v', SH_ENV_VALUE_MAX + 1); big[SH_ENV_VALUE_MAX + 1] = '\0';
    CHECK(sh_env_set("BIG", big) == SH_ENV_ETOOLONG, "value too long");
    big[SH_ENV_VALUE_MAX] = '\0';
    CHECK(sh_env_set("BIG", big) == 0, "value of %d", SH_ENV_VALUE_MAX);
    CHECK(sh_env_unset("B") == 0 && sh_env_get("B") == 0 && sh_env_count() == 3, "unset B");
    CHECK(sh_env_unset("B") == 0, "unset twice");
    CHECK(sh_env_unset("-") == SH_ENV_EINVAL, "unset invalid");
    CHECK(strcmp(sh_env_entry(1, 0), "C") == 0 && strcmp(sh_env_entry(2, 0), "BIG") == 0, "order after unset");

    /* the block, and the command side reading it back */
    n = sh_env_block(blk, sizeof blk);
    CHECK(n > OSE_ENVBLK_HDR, "block built, %d bytes", n);
    CHECK(memcmp(blk, OSE_ENVBLK_EYE, 8) == 0, "eye");
    memcpy(&len, blk + 8, 4); memcpy(&cnt, blk + 12, 4);
    CHECK((int)len == n && cnt == 3, "len %u count %u", len, cnt);
    got[0] = '\0';
    CHECK(ose_envwalk(blk, sizeof blk, count_cb, got) == 3, "walk 3");
    CHECK(strncmp(got, "A=one;C=;BIG=vvv", 16) == 0, "walk order [%.30s]", got);
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == 3, "walk without fn");

    /* bad blocks: nothing delivered */
    blk[0] = 'X';
    got[0] = '\0';
    CHECK(ose_envwalk(blk, sizeof blk, count_cb, got) == -1 && got[0] == '\0', "bad eye");
    blk[0] = 'O';
    CHECK(ose_envwalk(blk, OSE_ENVBLK_HDR - 1, 0, 0) == -1, "maxlen below the header");
    CHECK(ose_envwalk(blk, len - 1, 0, 0) == -1, "len beyond maxlen");
    CHECK(ose_envwalk(0, sizeof blk, 0, 0) == -1, "NULL block");
    cnt = 4; memcpy(blk + 12, &cnt, 4);
    got[0] = '\0';
    CHECK(ose_envwalk(blk, sizeof blk, count_cb, got) == -1 && got[0] == '\0', "count beyond the strings");
    cnt = OSE_ENVBLK_COUNT + 1; memcpy(blk + 12, &cnt, 4);
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == -1, "count too big");
    cnt = 3; memcpy(blk + 12, &cnt, 4);
    blk[len - 1] = 'v';                                  /* last string not ended */
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == -1, "string not ended inside len");
    blk[len - 1] = '\0';
    blk[OSE_ENVBLK_HDR + 1] = 'x';                       /* "Axone": no '=' */
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == -1, "no =");
    blk[OSE_ENVBLK_HDR + 1] = '=';
    blk[OSE_ENVBLK_HDR] = '=';                           /* "==one": empty name */
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == -1, "empty name");
    blk[OSE_ENVBLK_HDR] = 'A';
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == 3, "repaired block reads again");

    /* a copy: changing the block does not change the table */
    memset(blk + OSE_ENVBLK_HDR + 2, 'X', 3);
    v = sh_env_get("A");
    CHECK(v && strcmp(v, "one") == 0, "table unchanged by a store into the block");

    /* too small a buffer */
    CHECK(sh_env_block(blk, 20) == -1, "buffer too small");
    CHECK(sh_env_block(blk, OSE_ENVBLK_MAX + 1) == -1, "buffer above the maximum");

    /* full table: the largest block still fits */
    sh_env_reset();
    for (i = 0; i < SH_ENV_MAX; i++) {
        memset(name, 'N', 32); name[32] = '\0';
        sprintf(name + 28, "%04d", i);
        CHECK(sh_env_set(name, big) == 0, "set %d", i);
    }
    CHECK(sh_env_set("ONEMORE", "x") == SH_ENV_EFULL, "full");
    n = sh_env_block(blk, sizeof blk);
    CHECK(n > 0 && n <= OSE_ENVBLK_MAX, "full block %d bytes", n);
    CHECK(ose_envwalk(blk, sizeof blk, 0, 0) == SH_ENV_MAX, "full block reads");
    CHECK(SH_ENV_MAX <= OSE_ENVBLK_COUNT, "table fits the block count");
    sh_env_reset();
    CHECK(sh_env_block(blk, sizeof blk) == OSE_ENVBLK_HDR && ose_envwalk(blk, sizeof blk, 0, 0) == 0, "empty block");
}

/* ---- OSE-212: sh_redir (design note 2026-12-15 §3) */

/* want: the result; file: the target (for OUT/APPEND); rest: the line after
** the operator and its word are blanked, compared word by word through
** sh_split; bad: the refused operator (NOTSUP) */
static void redir_is(const char *line, int want, const char *file, const char *rest, const char *bad)
{
    char buf[300], f[64], rb[300], wb[300], *av[SH_ARGS_MAX + 1], *wv[SH_ARGS_MAX + 1];
    const char *b = "?";
    int r, i, n, m;

    strcpy(buf, line);
    r = sh_redir(buf, f, sizeof f, &b);
    CHECK(r == want, "redir [%s]: %d, want %d", line, r, want);
    if (r != want)
        return;
    if (r == SH_REDIR_NOTSUP)
        CHECK(strcmp(b, bad) == 0, "redir [%s]: bad [%s], want [%s]", line, b, bad);
    if (r == SH_REDIR_NONE)
        CHECK(strcmp(buf, line) == 0, "redir [%s]: line changed to [%s]", line, buf);
    if (r != SH_REDIR_OUT && r != SH_REDIR_APPEND)
        return;
    CHECK(strcmp(f, file) == 0, "redir [%s]: file [%s], want [%s]", line, f, file);
    CHECK(strlen(buf) == strlen(line), "redir [%s]: length changed", line);
    strcpy(rb, buf);
    strcpy(wb, rest);
    n = sh_split(rb, av, SH_ARGS_MAX);
    m = sh_split(wb, wv, SH_ARGS_MAX);
    CHECK(n == m, "redir [%s]: rest [%s] has %d words, want %d ([%s])", line, buf, n, m, rest);
    for (i = 0; i < n && i < m; i++)
        CHECK(strcmp(av[i], wv[i]) == 0, "redir [%s]: rest word %d [%s], want [%s]", line, i, av[i], wv[i]);
}

static void test_redir(void)
{
    char buf[300], f[8];
    const char *b;
    int i;

    /* none: the line is untouched */
    redir_is("echo a b", SH_REDIR_NONE, 0, 0, 0);
    redir_is("echo '>' \">>\" a'>'b", SH_REDIR_NONE, 0, 0, 0);
    redir_is("echo 'a < b'", SH_REDIR_NONE, 0, 0, 0);
    redir_is("echo '2>f'", SH_REDIR_NONE, 0, 0, 0);
    redir_is("", SH_REDIR_NONE, 0, 0, 0);
    redir_is("echo 'open > f", SH_REDIR_NONE, 0, 0, 0);    /* left to sh_stages */
    /* > and >>, blanks or none, quoted words */
    redir_is("echo a > f", SH_REDIR_OUT, "f", "echo a", 0);
    redir_is("echo a >f", SH_REDIR_OUT, "f", "echo a", 0);
    redir_is("echo a>f", SH_REDIR_OUT, "f", "echo a", 0);
    redir_is("echo a >\tf b", SH_REDIR_OUT, "f", "echo a b", 0);
    redir_is("> f", SH_REDIR_OUT, "f", "", 0);
    redir_is(">f", SH_REDIR_OUT, "f", "", 0);
    redir_is("echo a >> f", SH_REDIR_APPEND, "f", "echo a", 0);
    redir_is("echo a>>f", SH_REDIR_APPEND, "f", "echo a", 0);
    redir_is(">> f", SH_REDIR_APPEND, "f", "", 0);
    redir_is("> f echo a", SH_REDIR_OUT, "f", "echo a", 0);
    redir_is("echo > f a", SH_REDIR_OUT, "f", "echo a", 0);
    redir_is("echo a > 'x y'", SH_REDIR_OUT, "x y", "echo a", 0);
    redir_is("echo a > \"/tmp/a b\"c", SH_REDIR_OUT, "/tmp/a bc", "echo a", 0);
    redir_is("echo a > /u/x/f.txt", SH_REDIR_OUT, "/u/x/f.txt", "echo a", 0);
    redir_is("echo 'a > b' > f", SH_REDIR_OUT, "f", "echo 'a > b'", 0);
    redir_is("echo a2>f", SH_REDIR_OUT, "f", "echo a2", 0);        /* not all digits */
    redir_is("echo '2'>f", SH_REDIR_OUT, "f", "echo '2'", 0);      /* quoted: not a descriptor */
    redir_is("echo 2x>f", SH_REDIR_OUT, "f", "echo 2x", 0);
    /* a pipeline or & stays in the line (refused later by run_line, §4) */
    redir_is("echo a > f | cat", SH_REDIR_OUT, "f", "echo a | cat", 0);
    redir_is("echo a > f &", SH_REDIR_OUT, "f", "echo a &", 0);
    redir_is("echo a > f|cat", SH_REDIR_OUT, "f", "echo a |cat", 0);
    redir_is("hello 1 > f", SH_REDIR_OUT, "f", "hello 1", 0);
    /* refused operators */
    redir_is("echo a < f", SH_REDIR_NOTSUP, 0, 0, "<");
    redir_is("cat <f", SH_REDIR_NOTSUP, 0, 0, "<");
    redir_is("echo a <> f", SH_REDIR_NOTSUP, 0, 0, "<");
    redir_is("echo a 2> f", SH_REDIR_NOTSUP, 0, 0, "n>");
    redir_is("echo a 2>f", SH_REDIR_NOTSUP, 0, 0, "n>");
    redir_is("echo a 1>f", SH_REDIR_NOTSUP, 0, 0, "n>");
    redir_is("echo a 12>>f", SH_REDIR_NOTSUP, 0, 0, "n>");
    redir_is("2>f", SH_REDIR_NOTSUP, 0, 0, "n>");
    redir_is("echo a|2>f", SH_REDIR_NOTSUP, 0, 0, "n>");
    redir_is("echo a >| f", SH_REDIR_NOTSUP, 0, 0, ">|");
    redir_is("echo a >& f", SH_REDIR_NOTSUP, 0, 0, ">&");
    redir_is("echo a >&2", SH_REDIR_NOTSUP, 0, 0, ">&");
    redir_is("echo a >>> f", SH_REDIR_NOTSUP, 0, 0, ">>>");
    redir_is("echo a >>| f", SH_REDIR_NOTSUP, 0, 0, ">|");
    redir_is("echo a ><f", SH_REDIR_NOTSUP, 0, 0, "<");
    redir_is("echo a > f < g", SH_REDIR_NOTSUP, 0, 0, "<");
    /* two redirections */
    redir_is("echo a > f > g", SH_REDIR_TWO, 0, 0, 0);
    redir_is("echo a >f>g", SH_REDIR_TWO, 0, 0, 0);
    redir_is("echo a >> f > g", SH_REDIR_TWO, 0, 0, 0);
    redir_is("> f > g", SH_REDIR_TWO, 0, 0, 0);
    redir_is("echo a > f | cat > g", SH_REDIR_TWO, 0, 0, 0);
    /* no file word */
    redir_is("echo a >", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is("echo a >   ", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is("echo a >>", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is(">", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is("echo a > | cat", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is("echo a > &", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is("echo a > ''", SH_REDIR_NOFILE, 0, 0, 0);
    redir_is("echo a > \"\"", SH_REDIR_NOFILE, 0, 0, 0);
    /* an open quote in the file word */
    redir_is("echo a > 'f", SH_REDIR_QUOTE, 0, 0, 0);
    redir_is("echo a >\"f g", SH_REDIR_QUOTE, 0, 0, 0);
    /* too long for the buffer: 7 characters fit in f[8], 8 do not */
    strcpy(buf, "echo > abcdefg");
    CHECK(sh_redir(buf, f, sizeof f, &b) == SH_REDIR_OUT && strcmp(f, "abcdefg") == 0, "redir: 7 fit");
    strcpy(buf, "echo > abcdefgh");
    CHECK(sh_redir(buf, f, sizeof f, &b) == SH_REDIR_LONG, "redir: 8 do not fit");
    strcpy(buf, "echo > 'abcdefgh'");
    CHECK(sh_redir(buf, f, sizeof f, &b) == SH_REDIR_LONG, "redir: 8 quoted do not fit");
    /* every unquoted > and < is seen, wherever it is in a 255-character line */
    for (i = 0; i < 250; i += 7) {
        char line[300];
        memset(line, 'a', 250);
        line[250] = '\0';
        line[i] = '<';
        strcpy(buf, line);
        CHECK(sh_redir(buf, f, sizeof f, &b) == SH_REDIR_NOTSUP, "redir: < at %d", i);
    }
}

/* ---- OSE-212 R212-2: exit and test hooks are refused before their own handling */
static int fake_builtin(const char *w)
{
    return strcmp(w, "_mkfile") == 0 || strcmp(w, "_sha") == 0;
}

static void pre_is(const char *line, int want)
{
    int code, kind, r;
    const char *arg, *bad;

    kind = line_classify(line, &code, &arg);
    r = line_redir_pre(kind, line, fake_builtin, &bad);
    CHECK(r == want, "line_redir_pre [%s] (kind %d): %d, want %d", line, kind, r, want);
}

static void test_redir_pre(void)
{
    pre_is("exit > f", SH_REDIR_OUT);
    pre_is("exit >> f", SH_REDIR_APPEND);
    pre_is("exit 3 > f", SH_REDIR_OUT);
    pre_is("  exit>f", SH_REDIR_NONE);           /* LINE_OTHER: run_line refuses it (not a table built-in) */
    pre_is("exit 2>f", SH_REDIR_NOTSUP);
    pre_is("exit < f", SH_REDIR_NOTSUP);
    pre_is("exit >", SH_REDIR_NOFILE);
    pre_is("_job > f", SH_REDIR_OUT);
    pre_is("_job a >> f", SH_REDIR_APPEND);
    pre_is("_pipe 'a' 'b' > f", SH_REDIR_OUT);
    pre_is("_mkfile x 1 > f", SH_REDIR_NONE);    /* a built-in hook: run_line decides */
    pre_is("_sha x > f", SH_REDIR_NONE);
    pre_is("exit", SH_REDIR_NONE);
    pre_is("exit 3", SH_REDIR_NONE);
    pre_is("exit '>'", SH_REDIR_NONE);           /* quoted: exit's own message */
    pre_is("_job", SH_REDIR_NONE);
    pre_is("echo a > f", SH_REDIR_NONE);         /* LINE_OTHER: run_line handles it */
    pre_is("echo a | cat > f", SH_REDIR_NONE);   /* LINE_PIPE: run_line refuses it */
    pre_is("", SH_REDIR_NONE);
}

int main(void)
{
    test_split();
    test_env();
    test_stages();
    test_jobchk();
    test_catext();
    test_line();
    test_redir();
    test_redir_pre();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
