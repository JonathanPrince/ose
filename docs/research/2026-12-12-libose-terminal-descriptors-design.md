# libose terminal descriptors: fds 0–2 to TGET/TPUT (OSE-208 phase 1)

- **Task:** OSE-208, phase 1: design only, no code. Phase 2 (code, host and guest tests) starts only after an independent high review and the human's approval.
- **Scope:** ADR 0014 enabling card 1; PM-C as accepted in ADR 0015; **single-user lab only.** A child is a subtask of the shell (ADR 0013). No authorized code, no change to the shell's STAX exit, no terminal call inside an SVC 244 window.
- **Inputs:** OSE-208 card; spec §3.1, §3.3, §3.5; ADRs 0012–0015; the OSE-203 design note `docs/research/2026-12-07-process-prototype-design.md` ("OSE-203 §n") and the OSE-204 note `docs/research/2026-12-10-bounded-pipe-design.md` ("OSE-204 §n"); the TSO terminal audit `docs/research/2026-11-26-tso-terminal-audit.md` ("audit A-n"); `src/omvs/omvsterm.c`, `src/omvs/omvs.c`, `src/libose/osepfd.[ch]`, `src/libose/osefs.c`, `src/ipc/osepipe.h`, `src/process/prspawn.c`.
- **Pins:** maclib370 `e85286a7` (`TGET.macro`, `TPUT.macro`, `STAX.macro`, `IKJTAXE.macro`); libc370 `fcde4e88` (`src/stdio/@@fflush.c`, `@@fgetc.c`, `@@fputc.c`).
- **z/OS reference (alignment rule):** the human's direction of 2026-12-12 is to align with POSIX and z/OS UNIX as closely as possible. z/OS OMVS command reference, "OMVS - Invoke the z/OS shell", z/OS 3.1.0, https://www.ibm.com/docs/en/zos/3.1.0?topic=commands-omvs-invoke-zos-shell, read 2026-12-12 through a text extraction ("ZOS-OMVS"); and z/OS 3.1 UNIX System Services User's Guide, SA23-2279 (`bpxa400_v3r1.pdf`, https://www.ibm.com/docs/en/SSLTBW_3.1.0/pdf/bpxa400_v3r1.pdf), printed pages 18–20 (PDF pages 42–44), read 2026-12-12 with `pdftotext` ("ZOS-UG"; R208-6).
- **Labels:** **documented** (a pinned source says it), **observed** (an OSE run measured it, with its run id), **hypothesis** (neither; the phase 2 test that settles it is named).
- **Primary manual not available.** The IBM manual that defines TGET/TPUT/STAX semantics for programs (the TSO guide to writing a terminal monitor program or command processor) is not in the cache, and the bitsavers directory returned HTTP 403 on 2026-12-12. Every statement below about TGET/TPUT return codes, attention routing between tasks and editing is therefore taken from the pinned macros, from OSE's own guest runs, or labelled hypothesis. Reading the manual remains an open item of audit A-5 and of this note.

## Summary of the design

1. **A `TERM` entry of fds 0–2 gets a meaning in libose:** fd 0 reads lines with TGET; fds 1 and 2 write lines with TPUT. Pipe ends are unchanged (OSE-204 §3). A program uses the same `read(0)`/`write(1)` code for a terminal and a pipe.
2. **fd 0 is line-at-a-time.** One TGET gives one line; `read` returns its bytes followed by a newline (X'15'), across as many `read` calls as needed. A line is never merged with the next.
3. **fds 1 and 2 are line-buffered.** Bytes are held until a newline; each line goes out as one TPUT without the newline. A partial line is flushed before a terminal `read`, on `close`, at program end and when the 255-byte buffer fills.
4. **Only a foreground child gets the terminal as fd 0** (decision D2, recommended option (a)): a child started with `&` gets an fd 0 that reads end of file at once, as POSIX shells do for asynchronous lists without job control. So two tasks never issue a libose TGET at the same time, and H-I1 is not needed for libose.
5. **Attention ends a terminal `read` with `EINTR`** if the child's TGET ends with RC 8 (hypothesis H-T1, guest test T-A1). libose installs no STAX exit.
6. **End of input, as z/OS OMVS enters Ctrl-D:** the escape character (`¢`, X'4A') followed by `d` or `D` at the end of an input line is Ctrl-D, and, as in z/OS, the newline is still appended unless the line ends in a further escape character (`¢d¢`). Ctrl-D has its POSIX canonical meaning: with nothing before it `read` returns 0 (end of file); after text, the text is delivered without a newline; an appended newline is then delivered by the next `read` as an empty line (decision D1, accepted 2026-12-12 and aligned with z/OS OMVS; revised for R208-6; §2).
7. **libc370 stdio is not bridged** (unchanged non-goal). Do not mix the two layers within one line; whether complete lines keep program order across the layers is hypothesis H-T6 (§6).
8. **Only the shell's map gives fds 0–2 a terminal.** A program with no descriptor map (batch, a direct TSO CALL) keeps fds 0–2 closed, as today (§7, R208-4).
9. **A failed TPUT is reported** by the call that caused it, or, when it happens at a later flush, by the next `write` or `close` of that descriptor; a partial line still held at an ABEND is lost (§3).

## 1. What exists today

| # | Fact | Evidence | Label |
|---|---|---|---|
| E-1 | A `TERM` entry leaves fds 0–2 `EBADF` in libose: `read`, `write`, `close`, `isatty`, `fstat` on 0–2 reach only pipe ends. | `src/libose/osefs.c:40, 338-402, 375-386`; `osepfd.c` `take()` | documented |
| E-2 | The descriptor map `OSEFDM01` has three entries `{kind, A(pipe)}`, kinds `TERM` 0, `PIPE_R` 1, `PIPE_W` 2; `TERM` has pipe address 0. | `src/ipc/osepipe.h:103-116` | documented |
| E-3 | `ose_spawn` is given `fds[0]`/`fds[1]` as the terminal (the fd number itself) or a pipe handle; `fds[2]` must be the terminal. | `src/process/prspawn.c:366-379` | documented |
| E-4 | Today every spawned child is either a background `cmd &` child (the shell returns to its prompt and TGETs) or a stage of the test-build `_pipe` built-in (the shell waits in `ose_waitpid`, not in TGET; with `-b` it returns to the prompt). Foreground external commands of M1 run on the shell's own task, not as children. | `src/omvs/omvs.c:16-23, 87-90, 645-668` | documented |
| E-5 | The shell reads with TGET EDIT,WAIT (option byte X'80', no ASIS, no NOWAIT) into a 255-byte buffer and writes with TPUT EDIT,WAIT (option X'00', no HOLD). RC and input length come back in R15 and R1. | `src/omvs/omvsterm.c:1-12, 54-86`; `omvs.h:11` (`OMVS_LINE_MAX 255`) | documented (register use observed in OSE-101 runs) |
| E-6 | TGET and TPUT take a buffer size up to 32767 (`MNOTE` above it); TGET options X'80' base, +1 ASIS, +16 NOWAIT; TPUT options +1 ASIS, +2 CONTROL, +8 HOLD, +4 BREAKIN, +16 NOWAIT. | `TGET.macro:24, 64, 75, 105`; `TPUT.macro:82, 87, 124, 137, 221` | documented |
| E-7 | The shell's STAX exit is `CVTBRET` (a `BR 14`). A shell TGET interrupted by attention returned RC 8 in every run. Attention while the shell is in `wait` stays pending and the next shell TGET returns RC 8 at once. | `omvsterm.c:16-29`; OSE-101 runs 2 and 3; `omvs.c:521-528` (runs `20261209T224140Z-131`, `20261209T225632Z-987`) | observed |
| E-8 | A TAXE (the queued attention element) belongs to the TCB that issued STAX (`TAXETCB`). | `IKJTAXE.macro` | documented |
| E-9 | libc370 terminal streams: output is flushed at each newline (`__fflnl`) and written with TPUT EDIT,WAIT,**HOLD**; input is TGET EDIT,WAIT with leading and trailing blanks stripped, and `/*`, `//`, `<eof>`, `<EOF>` read as end of file. | libc370 `@@fputc.c:46-53`, `@@fflush.c:76-87, 272-303`, `@@fgetc.c:60-75, 157-200` | documented |
| E-10 | cc370 emits `\n` as X'15' (NEL), not X'25'. | `docs/research/2026-11-26-toolchain.md:75` | observed |

## 2. Reading fd 0 from the terminal

**Call:** TGET EDIT,WAIT, as the shell does (E-5), into a 256-byte line buffer owned by libose (one per program; libose is used by one task at a time, `osepfd.c` header). EDIT rather than ASIS: it is the form OSE has observed working in every shell run; ASIS (audit A-5, item 1) is not observed and would change what the user sees between the shell's prompt and a child. ASIS is deferred to the OMVS-style terminal card (OSE-210).

| Case | Result |
|---|---|
| A line of k bytes (0 ≤ k ≤ 255) | libose holds the k bytes plus X'15'. `read(0, buf, n)` returns min(n, bytes held) and keeps the rest for the next `read`. No TGET is issued while bytes are held. |
| An empty line (Enter alone) | `read` returns 1 byte, X'15'. |
| A line longer than the buffer | **Hypothesis H-T2:** TGET returns the first 255 bytes with a nonzero RC and keeps the rest for the next TGET. Design: if the guest confirms it, the first part is returned **without** X'15' and the next TGET continues the same line; if TGET instead discards the rest, the line is returned truncated with X'15' and the loss is documented. Test T-L1 (a 300-byte input line). |
| TGET RC 8 (attention) | `read` returns -1, `errno` `EINTR`; nothing held (H-T1, §4). |
| Any other nonzero RC not explained by H-T2 | -1, `errno` `EIO`; the RC is kept for the test build's diagnostics. |
| A line ending in `¢d`/`¢D`, `¢d¢`/`¢D¢` or `¢` (**D1**) | See the D1 input rule below. |

**D1 input rule (R208-6, R208-7).** For the forms in the table below, ZOS-UG's rule is: a trailing escape sequence is converted, and a newline is appended unless the input ends in a further escape character. libose applies it to the line TGET returned in this order:
1. **Suppression.** If the line ends in `¢`, remove that `¢` and remember "no newline"; otherwise remember "newline".
2. **Ctrl-D.** If what remains now ends in `¢d` or `¢D`, remove those two bytes and remember "Ctrl-D" (POSIX VEOF, XBD 11.1.9). Only one level is checked: `¢d¢¢` is not Ctrl-D.
3. **Newline.** Append X'15' unless step 1 remembered "no newline". The newline is appended only after step 2, so it never hides a trailing `¢d`.

Delivery then follows POSIX canonical input, where Ctrl-D ends the current line without being passed on and a newline that follows it is a line of its own:

| Typed line | Bytes after the two steps | First `read` | Next `read` |
|---|---|---|---|
| `abc` | `abc` + NL | `abc` X'15' | new TGET |
| `¢d` | Ctrl-D + NL | 0 (end of file) | X'15' (an empty line), no TGET |
| `¢d¢` | Ctrl-D | 0 (end of file) | new TGET |
| `abc¢d` | `abc` + Ctrl-D + NL | `abc`, no X'15' | X'15', no TGET |
| `abc¢d¢` | `abc` + Ctrl-D | `abc`, no X'15' | new TGET |
| `abc¢` | `abc` | `abc`, no X'15' | new TGET |

- End of file is not sticky, as with POSIX canonical input: after a 0, a program that reads again gets the pending newline, if any, and then waits for more input.
- The pending newline belongs to the process's `TERM` fd 0. It is discarded on `close(0)` and at program end. On z/OS it would stay in the terminal and reach the next reader, typically the shell, as an empty command line; the OSE shell reads with its own TGET and does not see it. The two differ only by that empty command line, which the shell ignores.
- `abc¢` (no Ctrl-D): POSIX canonical input would hold `abc` until the next newline or Ctrl-D and deliver it together with the next line. libose returns `abc` at once instead, because joining lines would need a second line buffer and would interact with H-T2. The bytes a program receives are the same; only where one `read` ends and the next begins differs, and a program that loops until a newline, as stdio does, sees no difference. If the guest shows a program that needs the canonical boundary, OSE-210, which owns the input line, can hold the line.
- Recognised only at the end of the line. `¢` anywhere else, including `¢d` in the middle of a line, is an ordinary byte (general escape conversion is OSE-210's).

- **D1 source and limits.** ZOS-OMVS: an escape character is "the first character in a two-character sequence that is the EBCDIC equivalent of an ASCII control character"; "To enter Ctrl-D, for example, type [escape character]d or D in the input area". ZOS-UG printed page 20, "Suppressing the newline character": "if you use an escape character to input an escape sequence, a <newline> character is appended to the sequence. To suppress the <newline> character, add an escape character at the end of the input and press <Enter>", and "To enter only an <EscChar-D> with no final <newline>, type the string <EscChar-D-EscChar>". ZOS-UG printed page 18: "The default escape character depends on the character conversion table specified with the CONVERT keyword." The User's Guide's example screens show `ESC=` with one escape character; the review r2 reading of the rendered page is `¢`; the text extraction lost the glyph. OSE uses `¢` (X'4A'), which matches the illustrated session; whether it is the default for every conversion table is not claimed. Only Ctrl-D and the final escape are converted here; general escape conversion of other letters (Ctrl-C, Ctrl-Z, …), a settable escape character and a literal `¢¢` belong to the OMVS-style terminal card (OSE-210). libc370's `/*` convention (E-9) is not adopted. All of this applies only to a `TERM` fd 0, never to a pipe.
- **Bytes are not stripped** (unlike libc370, E-9). What TGET EDIT itself changes (character deletion, case, trailing blanks) is the terminal's editing and is recorded by test T-B1, not corrected.
- **Before every TGET**, a partial line held for fd 1 or fd 2 is written out (§3), so `write(1, "name? ", 6); read(0, …)` shows the prompt first.
- `isatty(0)` returns 1; `fstat(0)` gives `S_IFCHR`; `lseek(0)` `ESPIPE`; `close(0)` frees the descriptor and drops held input, later `read(0)` `EBADF`.

## 3. Writing fds 1 and 2 to the terminal

**Call:** TPUT EDIT,WAIT,HOLD (option X'08'), the options libc370 uses (E-9). What the pinned sources establish is only that the option bit exists and is encoded (`TPUT.macro:62-65, 123-131`) and that libc370 sets it (it discards the TPUT return code, `@@fflush.c:273-303`). **Hypothesis H-T5:** HOLD makes the issuing task wait until the line has been written to the terminal. It is chosen because it is libc370's choice and gives the best chance of the ordering of §6; T-E1 and T-M1 settle it, and if HOLD shows no effect or a cost (for example a slower child), the phase 2 handoff records the result and the option is reconsidered at review. The shell's own TPUT has no HOLD (E-5); that is not changed.

- **Line buffer:** 255 bytes per descriptor (fds 1 and 2 separately). `write` copies bytes in; each X'15' ends a line, which is sent as one TPUT without the X'15'. X'25' is an ordinary byte.
- **Empty line:** a TPUT of length 0 is not observed; libose sends one blank (X'40'). Test T-B1 checks both.
- **Full buffer:** 255 bytes without a newline are sent as one line. TSO line mode cannot continue a line on the next TPUT, so a long line appears broken into 255-byte lines. Documented limit.
- **Partial line flushed:** before a terminal `read(0)`, on `close(1)`/`close(2)`, and at program end by an `atexit` terminator (registered on the first buffered byte; if `atexit` fails, that descriptor writes each call through at once instead of buffering, so nothing can be lost at the end).
- **Result of `write`:** n once all n bytes are copied into the buffer or sent. **Hypothesis H-T3:** attention during TPUT WAIT,HOLD does not end the TPUT with an error; test T-A2.
- **TPUT failure** (any nonzero RC; the RC is kept for the test build's diagnostics). The bytes of the failed line, including bytes buffered by earlier calls, are discarded: TSO line mode has no way to resend part of a line, and a retry could show a line twice. Then, by the place where the TPUT was issued:

| Flush site | Result |
|---|---|
| Inside `write` (a newline or a full buffer) | Bytes of this call after the failed line are not consumed. The call returns the number of this call's bytes consumed **before** the failed line, if any; otherwise -1 `EIO`. This is POSIX's partial-write rule. |
| Before a terminal `read(0)` (fd 1, then fd 2, each flushed independently) | The `read` goes on and issues its TGET: input does not depend on output. The failure is kept as a **pending error** on that descriptor. |
| `close(1)`/`close(2)` | The descriptor is freed in any case. `close` returns -1 `EIO` if this flush or an earlier pending error failed, else 0. POSIX leaves the descriptor's state unspecified after `EIO`; libose frees it. |
| The next `write` on a descriptor with a pending error | Returns -1 `EIO` and consumes nothing; the pending error is cleared, so the call after it proceeds normally. |
| The `atexit` terminator (normal program end) | Fds 1 and 2 are flushed in that order. A failure cannot be reported: there is no caller left. Documented limit. |
| ABEND, or an end that skips `atexit` (S13E from the shell) | Nothing is flushed. A partial line held in the buffer is lost. Documented limit: a program that must not lose its last line ends it with a newline, which sends it at once. |
- `isatty(1)`/`isatty(2)` 1; `fstat` `S_IFCHR`; `read(1)` `EBADF`.

**fd 2 (decision D3).** ADR 0014 names fds 0–1. `ose_spawn` always passes `fds[2]` as the terminal (E-3), so giving fd 2 the same write path costs one more 255-byte buffer and no format change. **Recommended:** include fd 2, write only. The alternative is to leave `write(2)` `EBADF`, which forces utilities to use libc370 `stderr` for errors and `write` for data.

## 4. Attention while a child is in TGET

- libose installs **no STAX exit**: the card forbids changing the shell's exit, and a second exit in the child would add a TAXE owned by the child's TCB (E-8) whose lifetime would have to be proven at every child end (the R101-2 problem again).
- **Hypothesis H-T1:** with the shell's `CVTBRET` exit established and a child's TGET outstanding, attention ends the child's TGET with RC 8, as it ends the shell's (E-7). Then `read(0)` returns `EINTR`. A utility that does not retry ends, which is the intended effect of PA1.
- **Then the shell:** the shell is in `ose_waitpid` (foreground child). After the child ends, its existing `g_after_wait` rule absorbs RC 8 from the first prompt TGET if TSO still holds the attention pending (E-7). Whether the attention is consumed by the child's TGET or stays pending is part of T-A1; both outcomes leave the shell at its prompt.
- **If H-T1 is false** (the child's TGET keeps waiting): attention is absorbed by `CVTBRET`, the child keeps reading, and the user must enter a line; no hang beyond that. This is the same limit as `wait` (OSE-203 R203-4) and is recorded, not escalated. The card's escalation applies only if T-A1 shows the session hanging or corrupted.
- **Test T-A1:** a child started with the test-build `_fg` hook (§7) in `read(0)`; PA1; record the child's `read` result and errno, the shell's next TGET RC and the prompt.

## 5. Two children and the terminal (H-I1)

H-I1 (OSE-203) asks whether two tasks issuing TGET at once corrupt the session. It is untested, and libose need not depend on it: **only a foreground child gets the terminal as fd 0.** While a foreground child runs, the shell is in `ose_waitpid`, not in TGET (E-4), and a pipeline gives the terminal to at most its first stage.

**Decision D2** (human), for a child started with `&` (and the test-build `_pipe -b`), whose fd 0 is the terminal today:

| Option | What fd 0 is | Cost | Files |
|---|---|---|---|
| (a) **recommended** | A new kind `NULL` (3): `read` returns 0 at once, `write` `EBADF`. This is POSIX's rule for an asynchronous list without job control (stdin from `/dev/null`). | A new map eye `OSEFDM02` (same entry layout, one more kind value), as the card requires for a new kind; the reader of word 3 accepts both eyes. No storage. | `src/ipc/osepipe.h` (kind, eye), `src/process/prspawn.c` (accept `OSE_FD_NULL` in `fds[0]`), `src/libose/osepfd.c`/`osefs.c`, `src/omvs/omvs.c` (`&` passes it) |
| (b) | A pipe whose write end the shell closes right after the spawn: `read` returns 0. | One of the shell's 4 live pipes (4144 bytes, OSE-204) per background child until it is reaped, so at most 4 background children and then no `_pipe`. No format change. | `src/omvs/omvs.c` only |
| (c) | Unchanged: the terminal, and H-I1 must be tested and its result accepted first. | A guest test (background child reading while the shell prompts) whose failure mode may be session corruption. | none |

**D2 (a) contract** (accepted by the human; review R208-3 asked for it in full before phase 2):
- **Caller sentinel.** `process.h` gains `#define OSE_SPAWN_NULL (-2)`. It is accepted in `fds[0]` only. In `fds[1]` it gives `ENOTSUP` (a null output is outside this card), and `fds[2]` stays the terminal (`2`), as today (E-3). The sentinel is distinct from the map's kind value (`OSE_FDK_NULL` 3) and from every fd number and pipe handle (`OSP_HBASE` 1000 and up). The existing check `fds[k] < OSP_HBASE` → `ENOTSUP` runs after the sentinel test, so no other negative value is accepted.
- **Map format.** `osepipe.h` gains `OSE_FDK_NULL = 3`, whose `pipe` is always 0, and the eye `OSEFDM02`. The shell writes `OSEFDM02` **only** when an entry is `NULL`; every other map stays `OSEFDM01`, byte for byte as today. A map can therefore never be an `OSEFDM01` with kind 3.
- **Validation (`osp_mapget`).** Under `OSEFDM01`, kinds 0–2 are read exactly as today and kind 3 gives -1. Under `OSEFDM02`, kinds 0–3 are accepted; kind 3 requires `pipe == 0` (otherwise -1) and is never passed to `osp_check`. Any other eye or count gives -1, as today.
- **Backward compatibility.** A program linked with the current libose, given an `OSEFDM02` map, rejects the eye and sees no map: fds 0–2 are `EBADF`. That is safe: no pointer is followed. Its fd 1 is still the terminal for libc370 `printf`, but `write(1)` fails, whereas today it reaches a pipe. Programs are rebuilt with the new libose. In the repository these are the guest test programs and the OSE-104 commands, all rebuilt by `make`. The phase 2 handoff lists any program not rebuilt.
- **Every consumer of the map:**
  - `do_pclose` (`prspawn.c:245-265`) changes from "skip `TERM`" to "act only on `PIPE_R`/`PIPE_W`". A `NULL` entry, and any value it does not recognise, is skipped, so `osp_setf` is never given a null pointer. `do_pclose` is the only loop that reads `fdmap.ent` at the baseline. The only other use is the map build at `:444-453`, which writes `OSE_FDK_NULL` with pipe 0 and the `OSEFDM02` eye for a `NULL` `fds[0]`. Phase 2 lists any new use by line.
  - The shell's pipe table is not touched: a `NULL` entry takes no `spt` entry, and refusal, normal return, ABEND and reap have nothing to release for it.
  - libose `take()` (`osepfd.c`) enters a `NULL` fd 0 as its own kind: `read` returns 0 at once, `write` gives `EBADF`, `close` frees it and returns 0, `isatty` gives 0 with `ENOTTY`, `fstat` gives `S_IFCHR` (as `/dev/null`), and `lseek` gives `ESPIPE`. A `NULL` entry alone needs no terminator, so `atexit` is not registered for it.
- **Tests.**
  - Host: map round trips under both eyes; kind 3 refused under `OSEFDM01`; kind 3 with a non-zero pipe refused; the libose `NULL` semantics above; `do_pclose`'s kind filter with a fake ops table (it is factored so that it can be host-tested).
  - Guest (test build): spawn refused with `OSE_SPAWN_NULL` in `fds[1]`; a `NULL` child that returns normally; one that ABENDs (the test program `proct`'s U42 mode, `tests/guest/process/proct.c:11, 53`) and one ended by the shell (S13E): each is reaped with no pipe operation and no residue beyond the OSE-203 baseline; a refused spawn (for example an unknown module) with `fds[0]` `NULL` leaves the process and pipe tables unchanged.
- A background child's fds 1 and 2 stay the terminal under every option: its lines and the shell's lines interleave by line, as background `printf` output does today.
- **Residual, not removed by any option:** a background child that reads **libc370 `stdin`** (`fgets`) still issues its own TGET concurrently with the shell (E-9). libose cannot see it. Documented as a limit of the no-bridge non-goal; programs for OSE use `read(0)`.
- **Test T-I1:** a background child calls `read(0)` while the shell prompts: under (a) or (b) it returns 0 at once and the shell's next command works.

## 6. Interleaving with libc370 stdio

- libc370's terminal `stdout` writes one TPUT per completed line (E-9); libose writes one TPUT per completed line (§3); both use WAIT,HOLD. **Hypothesis H-T6:** complete lines therefore appear in program order, whichever layer wrote them. It rests on H-T5 and on TSO not reordering lines of one task. Neither is established by the pinned sources; T-M1 settles it. If it fails, the rule below widens to "do not mix the layers on one descriptor".
- **Rule (documented limit):** do not mix the two layers within one line. `printf("a"); write(1, "b\n", 2);` shows `b` before `a`, because libc370 holds `a` until its own newline. `fflush(stdout)` before switching layers within a line avoids it.
- libc370 `stdin` and libose fd 0 do not share input: a line read by one is gone for the other. Use one of them per program.
- **Test T-M1:** a program that alternates complete lines from `printf` and `write(1)`; the transcript shows whether they are in order (H-T6).

## 7. Where it goes (phase 2, if approved)

- **`src/libose/osetfd.c`/`osetfd.h`** (new, pure C, host-tested): line buffers and the state above, driven through an ops table `{tget, tput, reg}` like `OPFD_ENV` (`osepfd.h`). The MVS ops are SVC 93 sequences copied from `omvsterm.c:54-86` with HOLD added for TPUT (libose is linked into children; the shell's module is not a library).
- **`osefs.c`:** `read`, `write`, `close`, `isatty`, `fstat`, `lseek` on fds 0–2 try the pipe layer first (unchanged), then the terminal layer **only when a valid map's entry is `TERM`**. With no map, fds 0–2 stay closed (`EBADF`), exactly as today. This covers a batch step, a direct TSO `CALL` and every parameter list of fewer than three words (`osefs.c:91-100`).
  - **Why no TSO test (review R208-4).** A missing map does not show that the address space has a TSO terminal, and issuing SVC 93 in a batch address space is not something this card has evidence for. A map is built only by the shell, which runs under TSO and issues the same SVC 93 itself (E-5). So a `TERM` entry means "the terminal the shell is using", and no new context is exposed.
  - **What a no-map program loses:** a program run outside the shell has no terminal through libose and uses libc370 stdio. A TSO-context test (for example, the ASCB's TSO pointer) is not adopted: it would need its own source check and gives nothing the shell's map does not.
  - Terminal state uses about 1 KiB of static storage; no GETMAIN.
- **Test build, `src/omvs/omvs.c` (review R208-2):** a hook `_fg "cmd args"` spawns `cmd` with `fds = {0, 1, 2}` (all terminal), then waits for that pid with `ose_waitpid` (blocking, as `wait` does), reports how it ended and sets `g_after_wait`. It is the only path that gives a child fds 0 and 1 both as the terminal before OSE-209's production foreground commands; `_pipe` gives the writer `{TERM, PIPE_W, TERM}` and the reader `{PIPE_R, TERM, TERM}` (`omvs.c:694-703`). `&` passes `OSE_SPAWN_NULL` in `fds[0]` (D2), and so does `_pipe -b` for its writer.
- **D2 (a)** adds the files in §5's table and its contract.
- **Not changed:** `omvsterm.c` and the STAX exit; `OSEFDM01` entry layout; pipe behaviour; anything inside the SVC 244 window.

## 8. Reuse check (ADR 0012, full evaluation)

| Candidate | Fit | Decision |
|---|---|---|
| R0: `src/omvs/omvsterm.c` `term_get`/`term_put` | The observed TGET/TPUT register sequences (E-5, E-7). Lives in the shell module, not linkable into children. | **Reuse the sequences** (copied, cited); add TPUT HOLD. |
| libc370 `tso_getline`/`tso_putline` (`@@fgetc.c`, `@@fflush.c`) | `static`, not exported; strips blanks, discards the RC, magic EOF strings (E-9). | Rejected as code; its HOLD choice is adopted; its `/*` end-of-file convention is not (D1 follows z/OS OMVS). |
| libc370 `*GETLINE`/`*PUTLINE` streams | Need a TMP (ECT via LWA), `ENODEV` otherwise; GETLINE under a batch TMP not measured (audit L-3). | Rejected: adds a TMP dependency the subtask path does not need. |
| BREXX/370 `rxtso.c`, FSS | Full-screen TGET ASIS/TPUT FULLSCR with STFSMODE (audit E-1). | Not needed for line mode; reference for M4. |
| Public software outside the pinned ecosystem | No POSIX-to-TGET/TPUT layer for MVS 3.8j / 24-bit / EBCDIC is known; none was found in the pinned repositories (libc370, BREXX/370, UFSD, MVP). No web search beyond the failed bitsavers listing. | None. |

## 9. Hypotheses and phase 2 tests

| Id | Hypothesis | Test |
|---|---|---|
| H-T1 | Attention ends a child's outstanding TGET with RC 8 while the shell's `CVTBRET` exit is established. | T-A1 |
| H-T2 | A line longer than the TGET buffer returns the first part with a nonzero RC and keeps the rest. | T-L1 |
| H-T3 | Attention during TPUT WAIT,HOLD does not fail the TPUT. | T-A2 |
| H-T4 | TPUT HOLD from a subtask with the shell idle in `ose_waitpid` writes the line and returns 0. | T-E1 |
| H-T5 | HOLD makes the issuing task wait until the line has been written to the terminal (R208-1). | T-E1, T-M1 |
| H-T6 | Complete lines from libc370 stdio and libose appear in program order (R208-1). | T-M1 |
| H-T7 | TGET EDIT returns a typed `¢` as X'4A' (the emulator's code page is cp037), so the D1 rule sees it (R208-6). | T-D1, T-B1 |
| — | What TGET/TPUT EDIT change in bytes (blanks, case, control characters, length 0). | T-B1 |

Guest tests (test build, under a lease), with acceptance test 3 of the card:
- **T-E1 equivalence:** one test program, which reads lines from fd 0 and writes them to fd 1, run twice with the same typed input (printable test text only, so EDIT does not change it). (a) `_fg "ttyt"`: fds 0–2 are the terminal. (b) `_pipe "ttyt" "pipechk"`: the writer has `{TERM, PIPE_W, TERM}`, so it reads the same terminal input and writes to the pipe, and the checker reports the bytes it received. The checker's bytes equal the lines the transcript shows in (a), each followed by X'15'.
- **T-N1 no map (R208-4):** the same program run (a) as a batch step and (b) by a direct TSO `CALL` outside the shell. In both, `read(0)` and `write(1)` give `EBADF`, and its libc370 `printf` report says so. In (a) no TSO service is reached (the job's RC and SYSOUT show the report and no terminal error).
- **T-F1 TPUT failure (R208-5), test build:** a libose test seam makes the next TPUT fail at each flush site: in `write`, before `read(0)`, in `close`, and in the terminator. The program reports each call's result. Host tests cover every row of §3's table; the guest run shows that the seam reaches the real path.
- **T-D1 Ctrl-D (R208-6):** under `_fg`, a test program reports each `read(0)` result (length, bytes in hex, or 0) for typed `abc`, `¢d`, `¢d¢`, `abc¢d`, `abc¢d¢`, `abc¢`, and the line after each. Expected: the D1 table. It also records the byte TGET EDIT returns for `¢` (part of T-B1).
- **T-A1, T-A2, T-L1, T-B1, T-M1, T-I1** as above.
- OSE-203, OSE-204 and M1 guest suites rerun unchanged.

Host tests: partial reads across one line; empty line; exact-buffer and over-buffer lines (both H-T2 outcomes); RC 8 → `EINTR`; D1: every row of the D1 table, each followed by its next `read` (`¢d`, `¢d¢`, `abc¢d`, `abc¢d¢`, `abc¢`, and `¢D`/`¢D¢`), a pending newline discarded by `close(0)`, `¢d` in the middle of a line and `¢` elsewhere as ordinary bytes; flush of fd 1 and fd 2 before TGET, on close and in the terminator; 255-byte chunking; `atexit` failure → write-through; every row of §3's TPUT-failure table, including both descriptors failing before one `read`, a pending error then a clean write, and `close` after a pending error; no map → `EBADF` and no TGET/TPUT op called; pipe ends unchanged; the `NULL` tests of §5; closed descriptors `EBADF`.

## Decisions (the human, 2026-12-12)

The human accepted the proposed solutions with the rule "align with POSIX and z/OS UNIX as closely as possible". Phase 2 still needs the independent review of this note and the human's phase 2 approval.
- **D1 end of input:** accepted, aligned with z/OS OMVS: `¢d`/`¢D` at the end of the line is Ctrl-D with its POSIX canonical meaning; as in z/OS the newline is still appended unless the line ends in a further `¢`, so `¢d¢` enters Ctrl-D alone (revised for R208-6 from ZOS-UG; the earlier text, in which `¢d` suppressed the newline, did not match z/OS). This replaces the `/*` line first proposed, which is libc370's convention, not z/OS's.
- **D2 background fd 0:** option (a) accepted: a `NULL` kind under a new eye `OSEFDM02`. The human's acceptance covers the phase 2 changes in `src/ipc/` and `src/process/` named in §5, which the card's allowed files did not list.
- **D3 fd 2:** accepted, write only.

## Forward compatibility with an OMVS-style full-screen terminal (OSE-210)

z/OS OMVS owns the 3270 screen (output area, input line at the bottom, PF keys) and the shell and its processes reach it through a terminal device, not through TGET/TPUT. When OSE has such a screen (OSE-210), a child that issues TPUT or TGET itself would write over the screen or take input meant for it. So the line-mode TGET/TPUT of §2–§3 is one implementation behind the ops table of §7, not part of the interface: under a full-screen owner, a `TERM` fd would be connected to the screen owner's channel instead (a pseudo-terminal-like pair, likely built on the OSE-204 pipe object, with a map kind that keeps `isatty` 1). Programs see the same `read`/`write`/`isatty` behaviour and the same Ctrl-D rule. That change is OSE-210's to design; this card must not add anything that assumes the child owns the terminal beyond the ops table.

## Not settled here

- TGET ASIS, full screen, PF keys, the input line at the bottom, escape conversion beyond Ctrl-D, terminal width (`GTSIZE`) and any translation policy of spec §3.3: OSE-210.
- The IBM manual's statements on attention routing between tasks and on TGET/TPUT return codes: to be read when a copy is available; until then H-T1..H-T4 stand on guest tests.
