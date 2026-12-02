/* omvs.c - OSE-101 OMVS shell skeleton. SINGLE-USER LAB ONLY (ADR 0009).
**
** CALLed from TSO. Shows a prompt, reads lines with TGET, runs the built-in
** `exit [n]`, and returns to READY cleanly, also after attention or an
** ABEND inside the shell. Any other command word is an external command
** (OSE-103): only a module named in the compiled-in registry (omvsreg.c),
** LINKed only from the library OMVS was CALLed from (omvsexec.c), never
** while JSCBAUTH is set. No file access yet (OSE-102/104): at start it only checks whether this user can obtain
** SVC 244 authorization, which libufs needs (ADR 0009 decision 2), and says
** so. It is not a multi-user or a secure system, and says that too.
**
** Authorization lifetime: see omvsauth.c. Every way out of main() passes
** finish() first, except the deliberate unrecovered ABEND of the test
** build's _abendx hook, which exists to measure that case (card 2a).
** finish() clears JSCBAUTH and cancels the attention exit, then checks both
** results (OSE-101 review R101-1, R101-2). If the bit is still set, or the
** STAX cancel failed, the shell does not return normally to READY: it says
** why, tells the user to LOGOFF (JSCBAUTH belongs to the TSO session's job
** step, which LOGOFF ends), and ABENDs U3903 (bit still set) or U3904 (exit
** not cancelled) so that TSO reports a failure instead of a clean end. The
** start-up grant check gets the same treatment.
**
** If the attention exit cannot be set, the shell does not start (review
** R101-6): without it, attention would not reach finish(). The test build
** simulates that failure when CALLed with the parameter _nostax.
**
** Built twice (tests/guest/omvs/build.sh): OMVS, and OMVST with
** -DOMVS_TEST_HOOKS, which adds the `_` hooks used by the guest tests:
**   _jscb      print JSCBAUTH, TESTAUTH and whether the shell holds it
**   _auth      obtain and release authorization, printing the state each time
**   _abend     obtain authorization, then ABEND U3901 inside the shell's
**              recovery (try()); recovery must clear it
**   _abendx    leave the shell, obtain authorization, then ABEND U3902 with
**              no shell recovery active; the state after it is measured
**   _echo text print the line exactly as TGET returned it (length, text)
**   _status    LINKs issued so far, the last module's RC, ABEND and LINK
**              completion code, and TCBJLB (OSE-103)
**   _clearfail leave the shell holding authorization with the SVC 244 clear
**              skipped, as if RAKF refused it; finish() must catch it (U3903)
**   _staxfail  leave the shell with the STAX cancel skipped and reported as
**              failed (RC 99), the exit still queued; finish() must catch
**              it (U3904); the test then presses PA1 at READY
** The OMVS build treats `_` lines as unknown commands.
*/
#include <stdio.h>
#include <string.h>
#include <mvs/recovery.h>
#include "omvs.h"

#define BANNER1 "OMVS (OSE-101 skeleton) - SINGLE-USER LAB ONLY."
#define BANNER2 "Not a multi-user or secure system. Type exit to return to TSO."
#define PROMPT  "$"
#define EXIT_ATTN 130
#define EXIT_ABEND 134
#define EXIT_NOSTAX 1
#define MAX_READ_ERRORS 3

typedef struct {
    int exit_code;
    int raw_abend;
} SHELLCTX;

/* Last external command (OSE-103), for the test build's _status hook. */
static int      g_links;            /* LINKs issued since the shell started */
static int      g_last_rc;          /* module return code, -1 if LINK failed */
static int      g_last_abend;       /* try() code of the module, 0 if none */
static unsigned g_last_link_code;   /* LINK's completion code (0x806 ...) */

static void say(const char *text)
{
    term_put(text);
}

static void sayn(const char *fmt, int a, int b, int c)
{
    char msg[160];

    sprintf(msg, fmt, a, b, c);
    term_put(msg);
}

#ifdef OMVS_TEST_HOOKS
static void hook_state(const char *tag)
{
    char msg[120];

    sprintf(msg, "OMVST %s JSCBAUTH=%d TESTAUTH=%d HELD=%d JSCB=%06X", tag,
            auth_jscb(), auth_testauth(), auth_held(), jscb_addr());
    term_put(msg);
}

/* Returns 1 if the shell must leave (_abendx, _clearfail, _staxfail). */
static int run_hook(const char *arg, SHELLCTX *ctx, int len)
{
    char msg[OMVS_LINE_MAX + 40];

    if (strncmp(arg, "_jscb", 5) == 0 && arg[5] == '\0') {
        hook_state("JSCB");
    } else if (strncmp(arg, "_auth", 5) == 0 && arg[5] == '\0') {
        sayn("OMVST AUTH BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("AUTH-HELD");
        auth_end();
        hook_state("AUTH-ENDED");
    } else if (strcmp(arg, "_clearfail") == 0) {
        sayn("OMVST CLEARFAIL BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("CLEARFAIL-HELD");
        ahook_noclear();
        return 1;
    } else if (strcmp(arg, "_staxfail") == 0) {
        thook_badcancel();
        return 1;
    } else if (strncmp(arg, "_abendx", 7) == 0 && arg[7] == '\0') {
        ctx->raw_abend = 1;
        return 1;
    } else if (strncmp(arg, "_abend", 6) == 0 && arg[6] == '\0') {
        sayn("OMVST ABEND BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("ABEND-HELD");
        __asm__("ABEND\t3901" : : : "0", "1", "14", "15", "memory");
    } else if (strcmp(arg, "_status") == 0) {
        sprintf(msg, "OMVST STATUS LINKS=%d RC=%d ABEND=%06X LINKCODE=%03X JLB=%06X",
                g_links, g_last_rc, (unsigned)g_last_abend & 0xFFFFFFU, g_last_link_code & 0xFFFU,
                (unsigned)ext_library_dcb());
        term_put(msg);
    } else if (strncmp(arg, "_echo", 5) == 0) {
        sprintf(msg, "OMVST ECHO len=%d [%s]", len, arg);
        term_put(msg);
    } else {
        sprintf(msg, "omvs: %.200s: unknown test hook", arg);
        term_put(msg);
    }
    return 0;
}
#endif

/* The failure end (R101-1, R101-2): never returns. */
static void fatal_end(int auth_set, int stax_rc)
{
    if (auth_set)
        say("omvs: SECURITY: JSCBAUTH is still set after the SVC 244 clear.");
    if (stax_rc)
        sayn("omvs: the attention exit was not cancelled (STAX rc=%d).", stax_rc, 0, 0);
    say("omvs: not returning to READY normally. LOGOFF now to end this TSO session.");
#ifdef OMVS_TEST_HOOKS
    hook_state("FATAL");
#endif
    if (auth_set)
        __asm__("ABEND\t3903" : : : "0", "1", "14", "15", "memory");
    __asm__("ABEND\t3904" : : : "0", "1", "14", "15", "memory");
}

/* Clear authorization and cancel the attention exit; return only if both
** are proven done. */
static void finish(void)
{
    int auth_set = auth_end();
    int stax_rc = attn_off();

    if (auth_set || stax_rc)
        fatal_end(auth_set, stax_rc);
}

/* An external command (OSE-103): only a registered module, only from the
** OSE library, never authorized. */
static void run_external(const char *line)
{
    char word[OMVS_LINE_MAX + 1];
    char msg[OMVS_LINE_MAX + 120];
    const char *args = reg_split(line, word);
    const char *member = reg_resolve(word, 0);
    void *dcb;
    int rc, trc;
    unsigned code;

    if (!member) {
        sprintf(msg, "omvs: %.200s: command not found", word);
        say(msg);
        return;
    }
    if (strlen(args) > EXT_PARM_MAX) {
        sprintf(msg, "omvs: %.200s: arguments longer than %d characters", word, EXT_PARM_MAX);
        say(msg);
        return;
    }
    /* never run a command authorized (acceptance 6); the shell holds no
    ** authorization here, and a clear that fails ends the shell (R101-1) */
    if (auth_end())
        fatal_end(1, attn_off());
    dcb = ext_library_dcb();
    if (!dcb) {
        sprintf(msg, "omvs: %.200s: no OSE load library (CALL OMVS from its library)", word);
        say(msg);
        return;
    }
    rc = ext_in_library(member, dcb);
    if (rc != 1) {
        sprintf(msg, "omvs: %.200s: module %s is not in the OSE library%s", word, member,
                rc < 0 ? " (BLDL failed)" : "");
        say(msg);
        return;
    }
    g_links++;
    trc = ext_run(member, dcb, args, &rc, &code);
    g_last_rc = rc;
    g_last_abend = trc;
    g_last_link_code = code;
    if (auth_jscb())                        /* a module must not leave it set */
        fatal_end(1, attn_off());
    if (trc != 0) {
        if ((trc >> 12) & 0xFFF)
            sprintf(msg, "omvs: %.200s: ended by ABEND S%03X", word, (trc >> 12) & 0xFFF);
        else
            sprintf(msg, "omvs: %.200s: ended by ABEND U%04d", word, trc & 0xFFF);
        say(msg);
    } else if (rc == -1 && code != 0) {
        sprintf(msg, "omvs: %.200s: module %s could not be loaded from the OSE library (S%03X)",
                word, member, code & 0xFFF);
        say(msg);
    } else if (rc != 0) {
        sprintf(msg, "omvs: %.200s: exit status %d", word, rc);
        say(msg);
    }
}

static int shell(SHELLCTX *ctx)
{
    char line[OMVS_LINE_MAX + 1];
    const char *arg;
    int len, rc, code, errors = 0;

    for (;;) {
        say(PROMPT);
        memset(line, 0, sizeof line);
        rc = term_get(line, OMVS_LINE_MAX, &len);
        if (attn_seen()) {
            sayn("omvs: attention (TGET rc=%d) - leaving the shell", rc, 0, 0);
            ctx->exit_code = EXIT_ATTN;
            return 0;
        }
        if (rc != 0) {
            sayn("omvs: terminal read failed, TGET rc=%d length=%d", rc, len, 0);
            if (++errors >= MAX_READ_ERRORS) {
                ctx->exit_code = 1;
                return 0;
            }
            continue;
        }
        errors = 0;
        line[len] = '\0';
        switch (line_classify(line, &code, &arg)) {
        case LINE_EMPTY:
            break;
        case LINE_EXIT:
            ctx->exit_code = code;
            return 0;
        case LINE_BADEXIT:
            say("omvs: exit: operand must be a number 0-255");
            break;
#ifdef OMVS_TEST_HOOKS
        case LINE_HOOK:
            if (run_hook(arg, ctx, len))
                return 0;
            break;
#endif
        default:
            run_external(arg);
            break;
        }
    }
}

int main(int argc, char **argv)
{
    SHELLCTX ctx;
    int rc, attn_rc, granted;

    ctx.exit_code = 0;
    ctx.raw_abend = 0;

    say(BANNER1);
    say(BANNER2);
#ifdef OMVS_TEST_HOOKS
    if (argc > 1 && (strcmp(argv[1], "_nostax") == 0 || strcmp(argv[1], "_NOSTAX") == 0))
        attn_rc = 99;
    else
#else
    (void)argc;
    (void)argv;
#endif
        attn_rc = attn_on();
    if (attn_rc != 0) {
        sayn("omvs: attention exit could not be set (STAX rc=%d) - not starting", attn_rc, 0, 0);
        finish();
        sayn("omvs: exit %d", EXIT_NOSTAX, 0, 0);
        return EXIT_NOSTAX;
    }

    /* Can this user obtain the authorization libufs needs? Released at once,
    ** and proven released before the prompt. */
    granted = auth_begin() == 0;
    if (auth_end())
        fatal_end(1, attn_off());
    if (granted) {
        say("omvs: file access available (this user holds the SVC 244 grant).");
    } else {
        say("omvs: file access refused: this user has no SVC 244 grant.");
        say("omvs: the lab shell needs an ADMIN-class user for files (ADR 0009).");
    }

    rc = try(shell, &ctx);
    if (rc != 0) {
        sayn("omvs: recovered from ABEND S%03X U%04d", (rc >> 12) & 0xFFF, rc & 0xFFF, 0);
        ctx.exit_code = EXIT_ABEND;
    }
    finish();
    if (rc != 0)
        say("omvs: authorization cleared (JSCBAUTH checked)");

#ifdef OMVS_TEST_HOOKS
    if (ctx.raw_abend) {
        sayn("OMVST ABENDX BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("ABENDX-HELD");
        __asm__("ABEND\t3902" : : : "0", "1", "14", "15", "memory");
    }
    hook_state("END");
#endif
    sayn("omvs: exit %d", ctx.exit_code, 0, 0);
    return ctx.exit_code;
}
