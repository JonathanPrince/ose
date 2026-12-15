/* locale_impl.h - OSE stub for musl's internal header (OSE-211). OSE's own
** code, not musl's: it lets musl 1.2.5 src/misc/getopt.c compile unchanged
** from the pinned cache (upstream/musl/MANIFEST.md). OSE has no locale
** (design note §5), so message translation is the identity. */
#ifndef OSE_MUSL_LOCALE_IMPL_H
#define OSE_MUSL_LOCALE_IMPL_H
#define __lctrans_cur(x) (x)
#endif
