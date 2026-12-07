/* m2util.h - OSE-201 helpers shared by the M2 experiment programs
** (EXP-001, EXP-003, EXP-005). Test programs only: unauthorized, problem
** state, never installed outside a disposable guest. SINGLE-USER LAB ONLY.
*/
#ifndef M2UTIL_H
#define M2UTIL_H

/* the low 24 bits of an address (MVS 3.8j control blocks are 24-bit) */
unsigned char *m2_a24(const void *p);

/* this address space's ASCB (PSAAOLD, PSA+X'224') and ASXB (ASCBASXB,
** ASCB+X'6C'); 0 when the eye catcher does not match */
unsigned char *m2_ascb(void);
unsigned char *m2_asxb(void);

/* ASXBTCBS (ASXB+X'0C', halfword): TCBs in this address space; -1 if the
** ASXB was not found */
int m2_tcbs(void);

/* ASCBASID (ASCB+X'24') */
unsigned m2_asid(void);

/* time of day clock (STCK) as microseconds since the TOD epoch */
unsigned long long m2_tod_us(void);

/* the largest block of subpool 0 a conditional GETMAIN can obtain, in KiB
** (4 KiB steps; every block obtained is freed at once); -1 when a FREEMAIN
** failed */
long m2_largest_free_k(void);

/* diagnostic (not in the EXP-001 design): the total of subpool 0 obtainable
** in 4 KiB steps, taking the largest block and holding it, at most 64 times,
** then freeing them all (as src/omvs/osejscb.c TOTALK); pieces under 4 KiB
** are not counted; -1 when a FREEMAIN failed */
long m2_total_free_k(void);

/* OSE-202: the same two probes for any subpool (the functions above are
** these with subpool 0; the names differ in their first 8 characters, the
** MVS external name), and a conditional GETMAIN / FREEMAIN of one block
** (GETMAIN: the address or 0; FREEMAIN: its return code) */
long m2_splarge_k(unsigned sp);
long m2_sptotal_k(unsigned sp);
void *m2_getmain(unsigned sp, unsigned len);
int m2_freemain(unsigned sp, void *addr, unsigned len);

/* one result line: to stdout (SYSPRINT in batch), flushed; or, when
** m2_wto_mode is set, as one WTO (at most 120 characters). Programs that run
** as several tasks of one job step, or under TSO, set m2_wto_mode, so that
** their lines do not share one SYSPRINT DCB; WTO lines reach the job log
** and the console. */
extern int m2_wto_mode;
void m2_out(const char *fmt, ...);

#endif
