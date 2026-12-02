/* ose/fs.h - OSE POSIX file layer control. SINGLE-USER LAB ONLY (ADR 0009).
** OSE-102. The layer opens its libufs session on first use. */
#ifndef OSE_FS_H
#define OSE_FS_H

/* 1 while the layer holds a UFSD session. */
int  ose_fs_active(void);

/* Close every descriptor and the UFSD session; the cwd returns to "/".
** Registered with atexit() when the session opens; safe to call twice.
** The caller must still be authorized (the session close is a request). */
void ose_fs_term(void);

/* strerror() that also knows OSE's ENOSYS (see the OSE errno.h). */
const char *ose_strerror(int e);

#endif
