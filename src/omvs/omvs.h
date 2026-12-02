/* omvs.h - OSE-101 OMVS shell skeleton. SINGLE-USER LAB ONLY (ADR 0009).
**
** Terminal: TSO line mode through TPUT/TGET (SVC 93) and an attention exit
** (STAX, SVC 96), per the OSE-011 terminal audit A-5. Authorization: RAKF
** SVC 244 sets or clears JSCBAUTH for the whole job step, i.e. the TSO
** session (identity audit UD-3); see omvsauth.c for the lifetime rules.
*/
#ifndef OSE_OMVS_H
#define OSE_OMVS_H

#define OMVS_LINE_MAX 255

/* ---- omvsterm.c */
int  term_put(const char *text);            /* TPUT EDIT,WAIT; returns TPUT RC     */
int  term_get(char *buf, int max, int *len); /* TGET EDIT,WAIT; returns TGET RC     */
int  attn_on(void);                    /* STAX: establish the attention exit */
int  attn_off(void);                   /* STAX: cancel it; 0 = cancelled     */
int  attn_seen(void);                  /* 1 if the last TGET got RC 8 (attention) */

/* ---- omvsauth.c */
int  auth_jscb(void);                       /* JSCBAUTH bit: 1 set, 0 clear       */
int  auth_testauth(void);                   /* TESTAUTH FCTN=1 RC: 0 = authorized */
int  auth_begin(void);                      /* SVC 244 on; 0 if now authorized    */
int  auth_end(void);                        /* SVC 244 off if set; returns JSCBAUTH after */
unsigned jscb_addr(void);                   /* TCBJSCB, 24-bit                   */
unsigned jstcb_addr(void);                  /* TCBJSTCB, 24-bit                  */
int  auth_held(void);                       /* this shell set it and has not cleared */

#ifdef OMVS_TEST_HOOKS
void thook_badcancel(void);           /* _staxfail: skip the cancel, RC 99 */
void ahook_noclear(void);            /* _clearfail: skip the SVC 244 clear   */
#endif

/* ---- omvsline.c (no MVS dependency) */
enum { LINE_EMPTY, LINE_EXIT, LINE_BADEXIT, LINE_HOOK, LINE_OTHER };
int  line_classify(const char *line, int *exit_code, const char **arg);

#endif
