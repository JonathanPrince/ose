/* Host unit test of src/omvs/omvsreg.c (OSE-103): the registry resolves only
** registered paths, and no command text names any other module. Compiled
** twice by tests/host/test_omvsreg.py: as OMVS (no -DOMVS_TEST_HOOKS) and as
** OMVST. Prints one line per failed check and "SUMMARY n m". */
#include <stdio.h>
#include <string.h>
#include "omvs.h"

static int checks, fails;

#define CHECK(cond, ...) do { checks++; if (!(cond)) { fails++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

static void is(const char *word, const char *member)
{
    const char *m = reg_resolve(word, 0);
    CHECK((m == 0 && member == 0) || (m && member && strcmp(m, member) == 0),
          "reg_resolve(%s) = %s, want %s", word, m ? m : "(none)", member ? member : "(none)");
}

static void t_common(void)
{
    char long_word[400];
    is("hello", "HELLO");
    is("/bin/hello", "HELLO");
    is("/bin/./hello", "HELLO");
    is("/bin/../bin/hello", "HELLO");
    is("//bin///hello", "HELLO");
    is("../../bin/hello", "HELLO");          /* relative to "/" */
    is("bin/hello", "HELLO");                /* relative to "/" */
    /* case, data set and member syntax, other characters: never a module */
    is("HELLO", 0);
    is("Hello", 0);
    is("/BIN/hello", 0);
    is("IEFBR14", 0);
    is("iefbr14", 0);
    is("'SYS1.LINKLIB(IEFBR14)'", 0);
    is("SYS1.LINKLIB(IEFBR14)", 0);
    is("hello(IEFBR14)", 0);
    is("/sys1/linklib/iefbr14", 0);
    is("hello;iefbr14", 0);
    is("PATH=/sys1", 0);
    is("/bin/hello/", 0);
    is("/bin/hello/.", 0);
    is("/bin", 0);
    is("/", 0);
    is(".", 0);
    is("..", 0);
    is("", 0);
    is("/bin/hello ", 0);
    is("hello\t", 0);
    is("/tmp/hello", 0);
    is("/bin/hell", 0);
    is("/bin/helloo", 0);
    is("env", 0);
    memset(long_word, 'a', sizeof long_word - 1);
    long_word[sizeof long_word - 1] = 0;
    is(long_word, 0);
}

static void t_split(void)
{
    char w[OMVS_LINE_MAX + 1];
    const char *rest = reg_split("  hello   a b  ", w);
    CHECK(strcmp(w, "hello") == 0 && strcmp(rest, "a b  ") == 0, "split [%s] [%s]", w, rest);
    rest = reg_split("hello", w);
    CHECK(strcmp(w, "hello") == 0 && *rest == 0, "split no args");
    rest = reg_split("   ", w);
    CHECK(*w == 0 && *rest == 0, "split blank");
}

static void t_path_out(void)
{
    char p[REG_PATH_MAX + 1];
    CHECK(reg_resolve("../bin/./hello", p) && strcmp(p, "/bin/hello") == 0, "path_out %s", p);
    CHECK(!reg_resolve("x;y", p) && p[0] == 0, "bad word path_out empty");
}

static void t_table(void)
{
    int i, n = reg_count();
    for (i = 0; i < n; i++) {
        const char *m = 0, *p = reg_entry(i, &m);
        unsigned k, len = strlen(m);
        CHECK(p && p[0] == '/', "entry %d path", i);
        CHECK(len >= 1 && len <= 8, "entry %d member length %u", i, len);
        for (k = 0; k < len; k++)
            CHECK((m[k] >= 'A' && m[k] <= 'Z') || (m[k] >= '0' && m[k] <= '9') || m[k] == '@' || m[k] == '#'
                  || m[k] == '$', "entry %d member %s", i, m);
        CHECK(reg_resolve(p, 0) == m, "entry %d resolves to itself", i);
    }
    CHECK(reg_entry(n, 0) == 0 && reg_entry(-1, 0) == 0, "out of range");
    is("cat", "CAT");               /* OSE-211: production rows of OSEUTIL */
    is("/bin/wc", "WC");
    is("head", "HEAD");
    is("CAT", 0);
    is("/bin/cat/", 0);
#ifdef OMVS_TEST_HOOKS
    CHECK(n == 17, "OMVST has %d entries", n);
    is("osejscb", "OSEJSCB");
    is("abendt", "ABENDT");
    is("br14", "IEFBR14");
    is("envt", "ENVT");             /* OSE-104 acceptance 4 */
    is("proct", "PROCT");           /* OSE-203 */
    is("procu", "PROCU");
    is("pipew", "PIPEW");           /* OSE-204 */
    is("piper", "PIPER");
    is("ttyt", "TTYT");             /* OSE-208 */
    is("ttyr", "TTYR");
    is("pipec1", "PIPEC1");         /* OSE-209 */
    is("pipec2", "PIPEC2");
    is("/bin/pipec3", "PIPEC3");
#else
    CHECK(n == 4, "OMVS has %d entries", n);    /* hello; OSE-211 cat, wc, head */
    is("osejscb", 0);
    is("abendt", 0);
    is("ttyt", 0);                  /* OSE-208: test build only */
    is("pipec1", 0);                /* OSE-209: test build only */
    is("br14", 0);
    is("envt", 0);
#endif
}

int main(void)
{
    t_common(); t_split(); t_path_out(); t_table();
    printf("SUMMARY %d %d\n", checks, fails);
    return fails ? 1 : 0;
}
