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

/* ---- omvsreg.c (no MVS dependency): the path-to-module registry, OSE-103 */
#define REG_PATH_MAX 255
const char *reg_resolve(const char *word, char *path_out); /* member, or 0: not registered */
const char *reg_split(const char *line, char *word);      /* first word into word; returns the rest */
int  reg_count(void);
const char *reg_entry(int i, const char **member);

/* ---- omvsexec.c: LINK a registered module from the OSE library, OSE-103 */
#define EXT_PARM_MAX 100                    /* as a batch PARM                    */
void *ext_library_dcb(void);                /* TCBJLB: the CALLed library, or 0   */
int  ext_in_library(const char *member, void *dcb); /* BLDL: 1 in that library, 0 not, -1 error */
/* try() code (0, or the ABEND code of the module); *rc the module's return
** code, or -1 if LINK failed, with LINK's completion code in *link_code */
int  ext_run(const char *member, void *dcb, const char *args, int *rc, unsigned *link_code);

/* ---- omvsline.c (no MVS dependency) */
enum { LINE_EMPTY, LINE_EXIT, LINE_BADEXIT, LINE_HOOK, LINE_OTHER };
int  line_classify(const char *line, int *exit_code, const char **arg);

#endif
