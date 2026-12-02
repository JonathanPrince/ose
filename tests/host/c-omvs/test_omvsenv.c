/* OSE-104 host test: the shell's word splitting (omvsargs.c), its variable
** table and environment block (omvsenv.c), and the command-side block
** reader (src/cmds/oseenvw.c). Pure C; built by tests/host/test_omvscmd.py. */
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

int main(void)
{
    test_split();
    test_env();
    printf("SUMMARY %d %d\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
