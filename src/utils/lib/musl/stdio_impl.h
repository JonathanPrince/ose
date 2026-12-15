/* stdio_impl.h - OSE stub for musl's internal header (OSE-211). OSE's own
** code, not musl's: it lets musl 1.2.5 src/misc/getopt.c compile unchanged
** from the pinned cache (upstream/musl/MANIFEST.md).
**   FLOCK/FUNLOCK  no-ops: the utilities are single-threaded, and the stdio
**                  path (__getopt_msg) is never reached, because every
**                  caller passes a leading ':' and opterr = 0 (utlib.h).
**   weak_alias     empty: getopt is the only external name of the function
**                  (no optreset, no __posix_getopt). */
#ifndef OSE_MUSL_STDIO_IMPL_H
#define OSE_MUSL_STDIO_IMPL_H
#include <stdio.h>
#define FLOCK(f)   ((void)0)
#define FUNLOCK(f) ((void)0)
#define weak_alias(old, new)
#endif
