/* omvs.c - OSE-101 OMVS shell skeleton. SINGLE-USER LAB ONLY (ADR 0009).
**
** CALLed from TSO. Shows a prompt, reads lines with TGET, runs the built-in
** `exit [n]`, and returns to READY cleanly, also after attention or an
** ABEND inside the shell. No external commands yet (OSE-103) and no file
** access yet (OSE-102): at start it only checks whether this user can obtain
** SVC 244 authorization, which libufs needs (ADR 0009 decision 2), and says
** so. It is not a multi-user or a secure system, and says that too.
**
** Authorization lifetime: see omvsauth.c. Every way out of main() passes
** auth_end() first, except the deliberate unrecovered ABEND of the test
** build's _abendx hook, which exists to measure that case (card 2a).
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
#define MAX_READ_ERRORS 3

typedef struct {
    int exit_code;
    int raw_abend;
} SHELLCTX;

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

    sprintf(msg, "OMVST %s JSCBAUTH=%d TESTAUTH=%d HELD=%d", tag,
            auth_jscb(), auth_testauth(), auth_held());
    term_put(msg);
}

/* Returns 1 if the shell must leave (for _abendx). */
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
    } else if (strncmp(arg, "_abendx", 7) == 0 && arg[7] == '\0') {
        ctx->raw_abend = 1;
        return 1;
    } else if (strncmp(arg, "_abend", 6) == 0 && arg[6] == '\0') {
        sayn("OMVST ABEND BEGIN rc=%d", auth_begin(), 0, 0);
        hook_state("ABEND-HELD");
        __asm__("ABEND\t3901" : : : "0", "1", "14", "15", "memory");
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

static int shell(SHELLCTX *ctx)
{
    char line[OMVS_LINE_MAX + 1];
    const char *arg;
    char msg[OMVS_LINE_MAX + 80];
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
            sprintf(msg, "omvs: %.200s: command not found", arg);
            say(msg);
            break;
        }
    }
}

int main(int argc, char **argv)
{
    SHELLCTX ctx;
    int rc, attn_rc;

    (void)argc;
    (void)argv;
    ctx.exit_code = 0;
    ctx.raw_abend = 0;

    say(BANNER1);
    say(BANNER2);
    attn_rc = attn_on();
    if (attn_rc != 0)
        sayn("omvs: warning: attention exit not set (STAX rc=%d)", attn_rc, 0, 0);

    /* Can this user obtain the authorization libufs needs? Released at once. */
    if (auth_begin() == 0) {
        auth_end();
        say("omvs: file access available (this user holds the SVC 244 grant).");
    } else {
        auth_end();
        say("omvs: file access refused: this user has no SVC 244 grant.");
        say("omvs: the lab shell needs an ADMIN-class user for files (ADR 0009).");
    }

    rc = try(shell, &ctx);
    if (rc != 0) {
        auth_end();
        sayn("omvs: recovered from ABEND S%03X U%04d - authorization cleared",
             (rc >> 12) & 0xFFF, rc & 0xFFF, 0);
        ctx.exit_code = EXIT_ABEND;
    }
    auth_end();
    attn_off();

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
