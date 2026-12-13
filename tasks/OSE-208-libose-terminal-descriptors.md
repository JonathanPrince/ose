# OSE-208 — libose terminal descriptors: fds 0–1 to TGET/TPUT when they are not pipes
Status: IMPLEMENTED (phase 2 rework r6, 2026-12-13: R208-10..12 addressed; TTYT reports every traced TPUT byte and every byte of long reads; toolchain note edit reverted; rework run `20261213T115719Z-20462` 23/23; awaiting focused review)
Milestone: post-M2 functionality track (ADR 0014; single-user lab)
Dependencies: OSE-203, OSE-204 (merged); ADR 0013, ADR 0014, ADR 0015 (Accepted 2026-12-12)
Owner: coordinator
Risk: medium (terminal I/O in children; attention handling; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-208-libose-terminal-descriptors
Guest resources: lease required (see tasks/README.md)
Baseline commit: 764e81a

## Goal and non-goals
Goal: a child program that uses `read(0, …)` and `write(1, …)` works the same whether the shell gave it the terminal or a pipe end. Today a `TERM` entry leaves fds 0–2 `EBADF` in libose (OSE-204 design §5), so a stream utility would need two code paths. Two phases, each reviewed:
- **Phase 1 (design note, no code):**
  - how libose maps a `TERM` fd 0 to TGET and fd 1 to TPUT in an unauthorized child (pinned maclib370 `TGET`/`TPUT`; the shell's own `omvsterm.c` as R0);
  - line and byte semantics: one TGET line as a `read` (with or without a trailing newline), partial reads of a long line, the TPUT line limit, how bytes without a newline are flushed, EBCDIC newline (X'15') versus X'25', and what `read` returns at end of input (there is none on a terminal: state it);
  - attention while a child is in TGET (the shell's STAX exit is `CVTBRET`; OSE-203 R203-4, its "attention during wait" finding);
  - two children reading the terminal at once (hypothesis H-I1, OSE-203; open in ADR 0015 item 7): refuse, serialize, or give fd 0 only to the foreground child;
  - interleaving with libc370 stdio, which still writes to the terminal (`printf`): ordering rules, or a documented "do not mix" limit;
  - whether fd 2 is in scope (ADR 0014 names fds 0–1).
- **Phase 2 (only after review and the human's approval):** the smallest implementation in `src/libose/` and guest tests.

Non-goals: a bridge to libc370 `FILE` streams; pipeline syntax (OSE-209); termios, raw mode, job control, signals; any change inside the shell's SVC 244 window; UFSD access for children (M-5).

## Interface versions this card builds on (from M2)
- **Process contract:** ADR 0013 decision 3 as extended by OSE-204: `ose_spawn(pid, path, argv, envp, cwd, fds)` with `fds[i]` the terminal (0) or a pipe handle for fds 0–1, `fds[2]` the terminal (`src/process/process.h:186-192`, `prspawn.c:369-379`). Unchanged by this card.
- **Descriptor map `OSEFDM01`:** word 3 of the child's parameter list, `A(map)+X'80'`, three entries `{kind, A(pipe)}` with kinds `TERM`, `PIPE_R`, `PIPE_W` (OSE-204 design §5; `src/ipc/osepipe.h`). This card gives `TERM` a meaning in libose; a new kind or entry layout would need a new eye (`OSEFDM02`) and a review.
- **libose pipe descriptors:** `src/libose/osepfd.h` (`opfd_kind`, `opfd_read`, `opfd_write`, `opfd_close`, the terminator latch). Pipe behaviour is unchanged.

## Inputs and primary references
Spec §3.1, §3.5; ADRs 0012–0015; OSE-203 and OSE-204 design notes and cards; `docs/research/2026-12-11-m2-comparison-and-storage-budget.md`; `src/omvs/omvsterm.c`; `docs/research/2026-11-26-tso-terminal-audit.md`; pinned maclib370 `TGET`, `TPUT`, `STAX`; libc370 `fcde4e88` stdio.

## Allowed files / interfaces
Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: `src/libose/`, test programs and the guest suite under `tests/guest/`, host tests, `docs/compatibility.md` rows. `src/omvs/` only where the reviewed design names it. Nothing else without asking.

## Reuse check
Full evaluation at phase 1 (it defines user-visible I/O semantics). R0: `omvsterm.c` `term_get`/`term_put`, libc370's TSO stdio path. Record any public candidate searched and why it does or does not fit (ADR 0012 item 4: TGET/TPUT, EBCDIC, 24-bit).

## Acceptance tests (commands and expected outcomes)
1. Phase 1 note reviewed; the human approves phase 2.
2. Host tests for the mapping logic (TERM, pipe and closed fds; partial reads; long lines) pass: `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0.
3. Guest, under a lease: one test program run (a) with fds 0–1 the terminal and (b) with fd 1 a pipe end through the test-build `_pipe`, producing the same bytes; attention during a child's `read(0)` behaves as the design says; the H-I1 decision is tested.
4. OSE-203 and OSE-204 guest suites and the M1 suite still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED.

## Escalation triggers
- The design needs authorized code, a change to the STAX exit, or a terminal call inside an SVC 244 window.
- H-I1 shows concurrent TGET can hang or corrupt the session and no refusal rule is safe.

## Handoff
### Phase 1 — 2026-12-12 (coordinator)
- Changed files: `docs/research/2026-12-12-libose-terminal-descriptors-design.md` (new), `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`.
- Design: a `TERM` fd 0 reads one TGET EDIT line per line (bytes plus X'15', partial reads, no stripping); fds 1–2 are line-buffered and written with TPUT EDIT,WAIT,HOLD (255-byte lines, partial line flushed before a terminal read, on close and at exit); attention ends a terminal read with `EINTR` if H-T1 holds; libose installs no STAX exit; only a foreground child gets the terminal as fd 0, so libose never needs H-I1; libc370 stdio is not bridged and must not be mixed within one line.
- Decisions for the human (note, last section): D1 end of input (recommended: a line of exactly `/*`); D2 fd 0 of a background child (recommended: a `NULL` kind under a new eye `OSEFDM02`, which touches `src/ipc/` and `src/process/`, outside this card's listed files; alternative: a closed pipe in `omvs.c` only); D3 fd 2 in scope (recommended, write only).
- Hypotheses with their guest tests: H-T1 (attention ends a child's TGET, T-A1), H-T2 (long input line, T-L1), H-T3 (attention during TPUT, T-A2), H-T4 (TPUT HOLD from a subtask, T-E1); byte editing recorded by T-B1.
- Sources: pinned maclib370 `e85286a7` macros, libc370 `fcde4e88` stdio, `omvsterm.c`/`omvs.c`, OSE-101/OSE-203 guest observations. The IBM TSO programming manual for TGET/TPUT/STAX is not cached and bitsavers returned HTTP 403 (2026-12-12); statements it would settle are labelled hypothesis.
- Commands run: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. No code changed; no host or guest test run (phase 1 is a design note). No lease, guest mutation or authorized execution.
- Next action: independent high review of phase 1; then the human's phase 2 approval.

### Human decisions — 2026-12-12
- D1–D3 accepted ("the proposed solutions sound ok"), with the rule: align with POSIX and z/OS UNIX as closely as possible.
- Applying that rule, D1 was revised from libc370's `/*` line to the z/OS OMVS form. A final `¢d`/`¢D` is Ctrl-D: end of file on an empty line; after text, the text is sent without a newline. End of file is not sticky (POSIX VEOF). A final `¢` suppresses the newline. Source: the z/OS 3.1.0 OMVS command reference, read through a text extraction; the default escape character for cp037 is still to be confirmed. *(Superseded by rework r2, R208-6: in z/OS `¢d` still gets a newline and `¢d¢` is Ctrl-D alone.)*
- D2 (a) accepted: `NULL` kind under `OSEFDM02`. The acceptance covers the phase 2 changes in `src/ipc/` and `src/process/` that the note's §5 names.
- D3 accepted: fd 2, write only.
- The human also asked for the z/OS OMVS full screen (an input line at the bottom, PF keys) at the most logical point. Card OSE-210 (BACKLOG) was proposed for it. The note gains a "Forward compatibility" section: TGET/TPUT stay behind the ops table, so a screen owner can later replace them without changing programs.

### Rework r1 — 2026-12-12 (coordinator)
- Review r1 (`c1df4d8`) covered `764e81a..ff6332a`. `dc04ae4` (the D1–D3 record and OSE-210) was committed after the reviewed range; it is merged with the review as `de464cc`. The re-review range therefore includes the D1 revision to the z/OS OMVS Ctrl-D form.
- **R208-1:** HOLD's effect is now hypothesis H-T5. Cross-layer line order is H-T6, settled by T-E1 and T-M1. The pinned sources establish only the option bit and libc370's use of it, with its return code discarded. If H-T6 fails, the mixing rule widens to "do not mix the layers on one descriptor".
- **R208-2:** a test-build hook `_fg "cmd args"` spawns with fds `{0, 1, 2}` and waits. T-E1 (a) uses `_fg`; (b) uses `_pipe`, whose writer `{TERM, PIPE_W, TERM}` reads the same terminal input. T-A1 uses `_fg`.
- **R208-3:** full D2 (a) contract:
  - caller sentinel `OSE_SPAWN_NULL` (-2), accepted in `fds[0]` only;
  - `OSE_FDK_NULL` 3 with pipe 0, under `OSEFDM02`, written only when an entry is `NULL`;
  - `osp_mapget` validation for both eyes, and backward compatibility (an old libose sees no map and fails safe);
  - `do_pclose` acts only on `PIPE_R`/`PIPE_W`; no pipe-table use; the libose `NULL` semantics;
  - host tests, and guest tests for refusal, normal return, ABEND (U42), S13E and a refused spawn.
- **R208-4:** no map now keeps fds 0–2 closed, as today. Only a valid map `TERM` entry, which only the shell builds, selects TGET/TPUT. A TSO-context test is not adopted. Guest test T-N1 covers batch and direct TSO `CALL`.
- **R208-5:** a TPUT-failure table covers in-`write` failures (POSIX partial write), the pre-read flush (the read goes on, a pending error is kept per descriptor, fd 1 then fd 2), `close` (freed, `EIO`), the next `write` (`EIO` once), and the terminator (unreportable). ABEND/S13E lose a held partial line (documented limit). Host tests cover every row; guest test T-F1 uses a test seam.
- Commands: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. No code changed; no host or guest test run (design only). No lease, guest mutation or authorized execution.
- Next action: focused re-review of `de464cc..` this commit (and of `dc04ae4`); then the human's phase 2 approval.

### Rework r2 — 2026-12-12 (coordinator)
- Review r2 (`979ec8e`) fast-forwarded onto the task branch.
- **R208-6:** for the Ctrl-D and newline forms in the note's D1 table, D1 now matches the cited z/OS rule; the differences that remain are listed below and in the note. The z/OS 3.1 UNIX System Services User's Guide (SA23-2279, `bpxa400_v3r1.pdf`) was downloaded and its printed pages 18–20 extracted with `pdftotext`; the quotes in the note are from that text. *(The two-step order given here was corrected in rework r3, R208-7.)* Delivery follows POSIX canonical input. The note's D1 table gives the first and next `read` for `abc`, `¢d`, `¢d¢`, `abc¢d`, `abc¢d¢` and `abc¢`. The appended newline after Ctrl-D is delivered by the next `read` as an empty line. If the program never reads it, it is discarded at `close(0)` or program end; on z/OS the shell would get it as an empty command line.
- Two differences are recorded in the note. First, `abc¢` returns `abc` at once instead of holding it until the next line: the bytes are the same and only the `read` boundary differs. Second, `¢` in the middle of a line is an ordinary byte (OSE-210 owns general escape conversion).
- Escape character: the guide says the default "depends on the character conversion table specified with the CONVERT keyword"; its example shows `ESC=` with one character, which review r2 read as `¢` (our text extraction lost the glyph). OSE uses `¢` X'4A' without claiming that it is the default for every table. New hypothesis H-T7 (TGET EDIT returns `¢` as X'4A') and guest test T-D1; the host tests cover every row of the D1 table.
- Commands: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. No code changed; no host or guest test run (design only). No lease, guest mutation or authorized execution.
- Next action: focused re-review of `979ec8e..` this commit; then the human's phase 2 approval.

### Rework r3 — 2026-12-12 (coordinator)
- Review r3 (`7a85f67`) fast-forwarded onto the task branch.
- **R208-7:** the D1 rule is now three ordered steps that produce the table: (1) a trailing `¢` is removed and "no newline" remembered; (2) a remaining trailing `¢d`/`¢D` is removed as Ctrl-D; (3) X'15' is appended unless step 1 suppressed it. The newline is added after the Ctrl-D test, so it cannot hide `¢d`. Only one suppression level is checked (`¢d¢¢` is not Ctrl-D).
- Wording narrowed: only the Ctrl-D/newline forms in the D1 table match the cited z/OS rule exactly. The pending newline stays local to the process, `abc¢` ends its `read` at a different point, and general escape conversion is deferred to OSE-210, as the note lists.
- Commands: `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. No code changed; no host or guest test run (design only). No lease, guest mutation or authorized execution.
- Next action: focused re-review of `7a85f67..` this commit; then the human's phase 2 approval.

### Human decision — 2026-12-12
- Phase 2 approved ("Approve phase 2 and start 210 phase 1").

### Phase 2 — 2026-12-12 (coordinator)
- **Changed files:**
  - `src/libose/osetfd.c`/`osetfd.h` (new, pure C): the terminal layer of design §2–§3. It has the ops table `{reg, map, tget, tput}`, the D1 rule in its three steps, the H-T2 continuation (`OTFD_RC_LONG` 12, an assumption until T-L1), the 255-byte line buffers, the flush before TGET, write-through while `atexit` fails, the §3 failure table, and the `OSE_TFD_SEAM` test seam `otfd_failput`.
  - `src/libose/osetfdw.c` (new): the two SVC 93 sequences from `omvsterm.c`, with TPUT option X'08' (HOLD).
  - `src/libose/osefs.c`: `read`, `write`, `close`, `isatty`, `fstat` and `lseek` ask the pipe layer first and the terminal layer second. A `NULL` fd 0 gives `S_IFCHR`.
  - `src/libose/osepfd.c`/`.h`: the `NULL` kind (`read` 0, `write` `EBADF`, `close` frees it, no terminator, size 0).
  - `src/libose/include/ose/fsconst.h`: `S_IFCHR`, `S_ISCHR`.
  - `src/ipc/osepipe.c`/`.h`: `OSE_FDK_NULL`, `OSEFDM02`, `osp_mapnull`, the validation of §5 in `osp_mapget`, and `osp_mapend` (the pure filter `do_pclose` now uses, so that it is host-tested).
  - `src/process/process.h`, `prspawn.c`: `OSE_SPAWN_NULL` (-2), accepted in `fds[0]` only and checked before the `OSP_HBASE` test; `do_pclose` goes through `osp_mapend`.
  - `src/omvs/omvs.c`: `&` passes `{OSE_SPAWN_NULL, 1, 2}`, and so does the writer of `_pipe -b`. Test-build hooks `_fg 'cmd args'` (§7) and `_spawnnull` (the R208-3 refusal test).
  - `src/omvs/omvsreg.c`: test registry `/bin/ttyt`, `/bin/ttyr`.
  - `tests/guest/tty/` (new): `ttyt.c` (TTYT/TTYR), `tty_guest.py` and `run.sh`.
  - `tests/guest/omvs/build.sh`: the new files, TTYT/TTYR, and the seam only in those two modules.
  - Host tests: `tests/host/c-libose/test_osetfd.c` (new, 86 checks), `test_tty_guest.py` (new), and additions to `test_libose.py`, `c-ipc/test_osepipe.c`, `test_ipc.py`, `test_omvscmd.py` and `c-omvs/test_omvsreg.c`.
  - `docs/compatibility.md`: the OSE-208 notes on `close`, `read`, `write`, `lseek`, `fstat` and `isatty`.
- **Found in phase 2, outside the reviewed note (for the reviewer):**
  1. **The map is now word 3 for every child.** At the baseline, `ose_spawn` wrote word 3 only when a child was given a pipe end (`prspawn.c`, "if (m->pipes)"). A child given the terminal on fds 0–2 therefore had no map. libose would then keep its fds closed (R208-4), and `_fg`/T-E1 (a) could not work as designed. The shell now always passes `A(map)+X'80'`. `m->pipes` still means "a pipe end", so `pr_thread`'s second `try()`, `pclose` and the reap fallback are unchanged for terminal-only and `NULL` children. The environment import ignores word 3 (OSE-204 §5, host-tested). A program built with the old libose sees a terminal-only map exactly as before (no pipe end, fds `EBADF`). The host test `test_map_is_word_3_only_with_pipes` becomes `test_map_is_word_3`.
  2. **H-T2's return code** is assumed to be 12 with a full buffer; any other RC still gives `EIO`. T-L1 measures it, and the constant is changed if the guest shows another value.
  3. **`_spawnnull`**, a test-build hook not named in the note, is the only way to call `ose_spawn` with `OSE_SPAWN_NULL` in `fds[1]` (R208-3's refusal test).
- **Commands so far:** host C drivers `test_osetfd` (86/0) and `test_osepipe` (147/0) built with `gcc -std=gnu99 -Wall -Werror`; `osetfd.c` also builds without the seam. Python suites `test_libose`, `test_ipc`, `test_omvscmd`, `test_omvsreg` and `test_tty_guest` OK. Full host suite `python -I -m unittest discover -s tests/host -p "test_*.py"`: Ran 421, 1 failure, RC 1: `test_platform_vendor` R16_4 ran `check_repo` and rejected this card's Status word `IN` (it must be one of the card statuses); Status changed to `CLAIMED`, then `check_repo` RC 0 and `test_platform_vendor` alone Ran 20 OK, RC 0 (the other 420 tests passed in the full run). **Not run:** the cc370 build (`tests/guest/omvs/build.sh`) and every guest test (`tests/guest/tty/run.sh`, and the OSE-203, OSE-204 and M1 suites rerun), because Docker Desktop was not running. No lease was taken, no guest was changed and no authorized code was executed.
- **Guest runs** (`sh tests/guest/tty/run.sh`, lease on the disposable `ose-g208-a`, baseline `h009-base-20261127t165549z-1614` restored each time; evidence `artifacts/evidence/ose-208/guest/runs/<run>/`, passwords redacted; every lease released and no container left):
  - The cc370 build inside `run.sh` (`tests/guest/omvs/build.sh`) had no warning or error line; OMVS `158db952…`, OMVST `ceb13cad…` (`artifacts/evidence/ose-101/build/sha256.txt`).
  - Run `20261212T184011Z-1897`: `ok=False`. The code behaved as designed in the saved screens, but **three driver/test-program defects** hid it: (1) `field()` matched `^…$` without `re.M`, so every `[pid] status` was `null`; (2) `drain_text()` used `ig.flush`, which keeps only output after its first `_echo`, while a `_fg` child's lines were already shown; (3) TSO CALL upper-cases the parameter (`PROBE`), so TTYT printed its usage in T-N1 (b). Fixed in `tty_guest.py` and `ttyt.c` (case-insensitive mode) with host regression tests in `test_tty_guest.py` (`Oracle`).
  - Run `20261212T185236Z-4478`: `ok=False`, 21/22: only `null_forced`. **Driver defect (4):** `_endall` prints only `OMVST ENDALL n` (`omvs.c` `end_children`), not a `[pid]` line; the check now uses `_pstatus` as OSE-203's `p_s13e` does (no child, DETACH RC 0, completion `13E000`, no PCLOSE line). That run's own `_pstatus` already showed `CH=0 DRC=0 COMP=13E000`.
  - **Run of record `20261212T190137Z-4664`: `ok=True`, 22/22 required, driver RC 0.**
- **Hypotheses (run of record):** H-T1 true (attention ends a child's TGET: `read` -1 `EINTR`); **H-T2 true with RC 12** (a 301-byte line read as 255 then 46 bytes, last RC 12: finding 2's constant stands); **H-T3 false** (finding 4); H-T4 true; H-T5 true; H-T6 true (P1 W1 P2 W2 P3 W3 in order); H-T7 true (typed `¢` arrives as X'4A'). Measured: T-B1 input and output recorded; free private area 7368 KiB before and after a `NULL` child that returns (no loss).
- **Found in the guest run (for the reviewer):**
  4. **H-T3 is false.** Attention during a stream of TPUT WAIT,HOLD made one TPUT fail: the flood wrote 59 lines and one `write` returned -1 `EIO` (design §3 failure rule); the child then ended with status 0 and the shell took the next command (`a2_alive` true). The TPUT return code was not captured. Options: keep `EIO` (as built and as §3 says for a failed TPUT), or map that RC to `EINTR` like attention in TGET (H-T1) once a run records it. No code changed for this.
- **Regression suites** (each under its own lease and disposable volume, same baseline): OSE-203 `tests/guest/process/run.sh` run `20261212T191001Z-4821` `ok=True` RC 0; OSE-204 `tests/guest/ipc/run.sh` run `20261212T192207Z-4965` `ok=True` RC 0; M1 `tests/guest/m1/run.sh` run `20261212T193547Z-5106` phase 1 and phase 2 `ok=True` RC 0.
- **Not run:** nothing planned for phase 2 remains unrun. No authorized code was added; no shared guest was changed.
- **Next action:** independent high review of phase 2 (`2ead642..` this commit), including findings 1–4.

### Rework r5 — 2026-12-12 (coordinator)
Review r5 (`2ef0835`) fast-forwarded into the branch.
- **R208-8 (P2), the T-B1 output oracle:**
  - `src/libose/osetfd.c`/`.h`: a test seam beside `otfd_failput`, only under `-DOSE_TFD_SEAM`. While `otfd_tron` is nonzero, each TPUT handed to the terminal is recorded in `otfd_trace` (at most `OTFD_NTRACE` 16) with its descriptor, length, byte sum and first 8 bytes. A seam-failed TPUT is not recorded. Without the seam, `send()` makes the same single `tput` call as before; the `#else` branch is the old statement.
  - `tests/guest/tty/ttyt.c`, `ttyt lines`: tracing is on for the lines before `PART`. TTYT then reports each call as `TTYT P<i> F=<fd> L=<len> S=<sum> H=<hex>`, then `TTYT PUTS N=<n>`, all through `term_put`, which is not traced.
  - `tests/guest/tty/tty_guest.py`: `b1_output` is now **required**. It passes only if the report equals `B1_PUTS` exactly and the child exits 0. `B1_PUTS` is six calls: `L1`; the empty line as one X'40'; 255 then 45 `k`; `C125C2` as one 3-byte line; `E2` on fd 2. The k runs and the lines shown on screen are only recorded.
  - Host regressions: `test_tty_guest.B1Output` has 10 tests. The exact report passes. Each of these fails: a k run alone on the screen; an omitted empty line; chunkings 300, 254+46, 255+44 and 80×3+60; X'25' as a line delimiter; X'25' dropped; the wrong descriptor; a count mismatch. `B1_PUTS` is checked against the design, and `b1_output` is checked to be in REQUIRED.
  - `test_osetfd.c` `t_trace`: 16 checks, now 102/0 in total; the floor in `test_libose` is raised to 100. They cover: trace off; the six calls; a seam failure not recorded; agreement with the recording TPUT; the bound; reset.
  - `test_libose.ExternalNames` now also scans file-scope data objects for 8-character external-name clashes (see the build failure below).
- **Found with the strict oracle (for the reviewer):**
  5. **The X'25' case never sent X'25'.**
     - Guest run `20261212T223052Z-15245` (`ok=False`, only `b1_output`) traced the TTYT line `"A\x25" "B\n"` as two 1-byte TPUTs, `C1` and `C2`.
     - `cc370 -O1 -S` in the pinned toolchain image shows why. The escape `\x25` inside a string literal is emitted as `DC X'15'`, the newline. An initializer, an assignment or an integer 0x25 keeps X'25'.
     - libose behaved as designed: it ended the line at X'15'. So the earlier runs, including the run of record `20261212T190137Z-4664` and the review repeat `20261212T220617Z-10241`, tested a newline in this case, not X'25'. That is why `A` and `B` were on separate display lines.
     - TTYT now writes `static const unsigned char g_x25[4] = { 0xC1, 0x25, 0xC2, 0x15 }`.
     - Host test `test_x25_is_not_a_string_literal` rejects the escape in string literals in all `src/` and `tests/guest/` C sources; none are left.
     - Recorded in `docs/research/2026-11-26-toolchain.md` (Character set table).
     - With real X'25', the line is one 3-byte TPUT, and the terminal shows `A:B` on one line.
  6. **H-T2's measurement was timing-dependent.** In run `-15245`, `TTYT DUMP DONE RC=12` was first shown on the child's end screen, which the driver did not read, so `h_t2` reported false although the screen shows RC 12. The driver now takes the RC from this child's part of the end screen (`before_end`), with host test `test_before_end_takes_only_this_childs_lines`. Applied to that run's saved screen `t-87-l1_end.txt`, it returns 12.
- **R208-9 (P3):** the `close`, `read` and `write` rows of `docs/compatibility.md` now name the guest runs: `20261212T190137Z-4664` and the review repeat `20261212T220617Z-10241`, 22/22; rework run `20261212T224123Z-15477`, 23/23.
- **Guest runs** (`sh tests/guest/tty/run.sh`, lease on the disposable `ose-g208-a`, baseline restored each time, leases released, no container left):
  - First attempt: the cc370 build failed before any lease or guest step. `otfd_trace` and `otfd_traceon` both map to the MVS name `OTFD@TRA` (IFOX00 IFO196). The flag was renamed `otfd_tron`, and the 8-character name test now covers data objects.
  - Run `20261212T223052Z-15245`: `ok=False`, 22/23; only `b1_output` failed, which is finding 5. `h_t2` false is finding 6.
  - **Run `20261212T224123Z-15477`: `ok=True`, 23/23 required, driver RC 0, clean shutdown.**
    - `b1_output` equals `B1_PUTS`.
    - H-T1, H-T2 (RC 12, 255 then 46), H-T4–H-T7 true. H-T3 false, as in finding 4: the flood gave 59 lines, then 1 `EIO`.
    - Free private area 7368 KiB before and after.
    - Hashes: OMVST `7e6b1edf…`, TTYT `a0233d93…`. Evidence `summary.txt` SHA-256 `0c77b5951c1e880cb872a432760ca6ae67875dde614ae0ab8611cc748540c33e`.
- **Host:** `test_osetfd` 102/0; `osetfd.c` also builds without the seam (`-Wall -Werror`); `test_tty_guest` 19 OK; `test_libose` 12 OK; full host suite `python -I -m unittest discover -s tests/host -p "test_*.py"` Ran 437 OK, RC 0; `check_repo` RC 0; `git diff --check` clean.
- **Not run:** the OSE-203, OSE-204 and M1 suites were not rerun. The production path changed only in `send()`: the same one `tput` call, with its arguments in locals. Everything else is under `-DOSE_TFD_SEAM`, which only TTYT/TTYR and the host tests build. No authorized code was added; no shared guest was changed.
- **Next action:** focused review of `2ef0835..` this commit (R208-8, R208-9, findings 5–6).

### Rework r6 — 2026-12-13 (coordinator)
Review r6 (`967dd4f`) fast-forwarded into the branch.
- **R208-10 (P2), lossy trace:** `OTFD_TRACE` now keeps every byte of each traced TPUT (`b[OTFD_LINE]`, with fd and length); the sum and 8-byte head are gone.
  - TTYT prints `TTYT P<i> F=<fd> L=<len>`, then `TTYT P<i> X=<hex>` rows of 32 bytes (75 columns).
  - `b1_puts()` rebuilds each call's bytes. It reads from the last `TTYT P1` (a kept page may show it twice). It returns None if a row is out of order or stray, if the rows do not hold exactly `L` bytes, or if the count differs. `b1_output_ok()` compares `(fd, bytes)` with `B1_PUTS`.
  - Host regressions (`B1Output`, 12 tests): the review's equal-sum case fails (X'91'/X'93' for two X'92' at bytes 100 and 200, with length, sum and head shown to be unchanged); a 1-bit change at the first and last byte of every call fails; short, dropped and stray rows fail; plus the earlier omission, chunking, X'25' and descriptor cases.
  - `test_osetfd` `t_trace` now compares every traced byte with the recording TPUT and checks that an equal-sum change at bytes 100 and 200 is recorded; 103/0.
- **R208-11 (P2), H-T2:** `ttyt dump` now reports a read of more than 24 bytes with `X=` empty and every byte in `TTYT D<i> R=<hex>` rows of 32. Shorter reads keep `X=`, so the D1 table, `b1_input` and T-A1 are unchanged.
  - `dump_read()` joins the rows and requires exactly `N` bytes. `h_t2_ok()` requires all of: D1 = 255 bytes of the typed `z` with no error; D2 = the other 45 and X'15' with no error; last RC 12; child status `exit status 0`.
  - The driver reads D2 and `DUMP DONE` from the D1, D2 and end-screen text of this child (`before_end`).
  - Host regressions (`HT2`, 8 tests): missing, short, corrupted and EIO continuations fail; a corrupted first part, RC 0 and an ABEND status fail; rows split by a page are joined; short reads keep `X=`.
- **R208-12 (P3):** the line added to `docs/research/2026-11-26-toolchain.md` in rework r5 is reverted; the file now equals the baseline. The finding stays on this card and in the two code comments, worded as observed: `cc370 -O1 -S` emitted the escape `\x25` inside a string literal as X'15'. Only that escape was probed; no claim is made about other spellings. Recording it in the toolchain note needs the human's scope approval; proposed as a follow-up.
- **Guest run** (`sh tests/guest/tty/run.sh`, lease on the disposable `ose-g208-a`, baseline restored, lease released, no container left): **`20261213T115719Z-20462`: `ok=True`, 23/23 required, driver RC 0, clean shutdown.**
  - `b1_output` equals `B1_PUTS` byte for byte.
  - H-T2 true on every byte: 255 + 46, RC 12, status 0.
  - H-T1 and H-T4–H-T7 true; H-T3 false, as in finding 4.
  - Hashes: OMVST `7e6b1edf…` (unchanged from r5), TTYT `384efd47…`. Evidence `summary.txt` SHA-256 `ab685fe257679c5ddda13c49ed0bf5317456810fb0f5eccc60448c79c62c7db2`.
- **Host:** `test_osetfd` 103/0; `osetfd.c` also builds without the seam (`-Wall -Werror`); `test_tty_guest` 32 OK; full host suite `python -I -m unittest discover -s tests/host -p "test_*.py"` Ran 449 OK, RC 0; `check_repo` RC 0; `git diff --check` clean.
- **Not run:** the OSE-203, OSE-204 and M1 suites. This rework changes only code under `-DOSE_TFD_SEAM` (the trace record) and the test program and driver; OMVST's hash is unchanged from r5. No authorized code; no shared guest changed.
- **Next action:** focused review of `967dd4f..` this commit (R208-10..12).

## Independent review and gate result

### Review r1 — 2026-12-12 (`review/OSE-208-r1`)

Independent high review of `764e81a..ff6332a`: **changes requested; phase 2 remains closed.** The line-buffering direction, use of unauthorized TGET/TPUT, foreground-only terminal input, explicit hypotheses and reuse decisions are otherwise suitable for the single-user lab, but five interface and test gaps must be settled before implementation.

- **R208-1 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:54,91`: HOLD and cross-layer ordering are stated as established semantics although the cached sources establish only that the option is encoded and used.** `TPUT.macro:62-65,123-131` sets the HOLD option bit; libc370 `@@fflush.c:273-303` uses WAIT|HOLD but discards the service return. With the primary TSO programming manual unavailable and H-T4 still open, neither source proves that HOLD waits until display nor that libc370 and libose lines necessarily appear in call order. Label those effects as hypotheses and make T-E1/T-M1 settle the claims.
- **R208-2 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:124`; this card:44: the T-E1 terminal half cannot be invoked through the specified `_pipe` path.** Current `run_pipe()` gives the reader `{PIPE_R, TERM, TERM}` and the writer `{TERM, PIPE_W, TERM}` (`src/omvs/omvs.c:694-703`); no stage has fds 0 and 1 both terminal, and `-b` changes only whether the shell waits. Define a test-build foreground-spawn hook/path that supplies `{TERM, TERM, TERM}` and waits, or change the acceptance method to a path that actually provides those descriptors.
- **R208-3 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:77-82,98-100`: D2(a)'s new `NULL` map kind does not define the complete producer/consumer and cleanup contract.** In the current code, `do_pclose()` skips only `TERM`; every other kind is treated as a pipe and dereferenced (`src/process/prspawn.c:245-265`), so merely accepting `NULL` in `ose_spawn` would pass a null pipe pointer to `osp_setf`. The note also does not define the caller-side `fds[0]` sentinel distinct from the map's kind value. Specify the public sentinel, map validation/backward compatibility, every consumer including `do_pclose`, and refusal/normal-return/ABEND cleanup tests before choosing option (a).
- **R208-4 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:99`: absence of a descriptor map is not evidence that the program has a TSO terminal.** `pipe_map()` returns no map for any parameter list with fewer than three words (`src/libose/osefs.c:91-100`), which includes direct batch invocation as well as TSO CALL/direct shell execution. Automatically issuing SVC 93 in all such callers can send terminal services from a non-TSO address space. Define and source-check a TSO-context discriminator, or keep no-map fds closed; add both direct-TSO and batch guest cases.
- **R208-5 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:49,59-60,128`: delayed TPUT failure semantics are incomplete.** A buffered `write` may already have returned success when TPUT later fails during the pre-TGET flush, `close`, or termination. The note says only “-1 EIO for that call,” without saying whether `read` proceeds after its preflush fails, what `close` returns, what happens when fd 1 and fd 2 both need flushing, or that a partial line is lost on ABEND because `atexit` is not reached. Define these results and add injected nonzero-TPUT tests at each observable flush site; record the unreportable termination/ABEND limit.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 764e81a..ff6332a` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK; changed-added-line password-value scan found 0 values; the five changed files match phase 1's allowed list. The first isolated-worktree host attempt was discarded after its ignored source caches were absent and the sandbox denied Git Bash shared-memory creation; the clean task checkout at the identical `ff6332a` was rerun with its pinned caches and produced the stated passing result. No guest run, lease, authorized execution, code mutation, merge or push.

### Review r2 — 2026-12-12 (`review/OSE-208-r2`)

Focused high review of `c1df4d8..65ccbe0` (the rework itself is `de464cc..65ccbe0`): **changes requested; phase 2 remains closed.** R208-1 through R208-5 are closed. The range also carries the previously unreviewed `dc04ae4` human-decision record and OSE-210 boundary; that carry-over has one new source mismatch.

- **R208-6 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:18,49-52,163,168`; this card:64: D1 conflates Ctrl-D conversion with suppression of the newline and therefore does not match the cited z/OS OMVS input rule.** The current IBM z/OS 3.1 UNIX System Services User's Guide, “Typing escape sequences in the shell” and “Suppressing the newline character” (printed page 19, [PDF page 43](https://www.ibm.com/docs/en/SSLTBW_3.1.0/pdf/bpxa400_v3r1.pdf#page=43)), says that an escape-character sequence such as `¢d` is converted to Ctrl-D **and a newline is still appended**; to enter only Ctrl-D, the user types a trailing escape, shown as `¢d¢`. The note instead makes `¢d` newline-free and treats `¢d¢` under its separate “final `¢`” rule, which would deliver the raw `¢d` bytes rather than EOF. Revise the state machine and host/guest cases to cover `¢d`, `¢d¢`, `abc¢d`, and `abc¢d¢`, including the next `read`, or explicitly document the deliberate divergence and return it to the human under the “align as closely as possible” rule. The same guide confirms `ESC=¢` for the illustrated OMVS session, so the note can replace “still to be confirmed” with the narrower conversion-table qualification.

Closure check: R208-1 now labels HOLD and complete-line ordering H-T5/H-T6; R208-2 provides a test-only foreground `_fg` path with `{TERM,TERM,TERM}`; R208-3 specifies `OSE_SPAWN_NULL`, `OSEFDM02` validation, every baseline map consumer and cleanup/refusal tests; R208-4 keeps no-map descriptors closed and tests batch plus direct TSO CALL; R208-5 defines every flush-site result, pending-error behavior and the unreportable normal-end/ABEND limits. OSE-210 keeps the future screen owner behind the terminal ops boundary and does not change phase 2 here.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check c1df4d8..65ccbe0` and `git diff --check de464cc..65ccbe0` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK; changed-added-line password-value scan found 0 values. The focused rework changes only the design note and three records; the wider range also has the human-authorized research index/status updates and new OSE-210 card. No guest run, lease, authorized execution, code mutation, merge or push.

### Review r3 — 2026-12-12 (`review/OSE-208-r3`)

Focused high review of `979ec8e..df1a8d7`: **changes requested; phase 2 remains closed.** R208-6's required outcomes are now correct: the table distinguishes `¢d`, `¢d¢`, `abc¢d` and `abc¢d¢`, specifies each following read, adds H-T7/T-D1 for X'4A', and records the pending-newline and general-escape limits. One contradictory implementation rule remains.

- **R208-7 (P2), `docs/research/2026-12-12-libose-terminal-descriptors-design.md:51-64`; this card:86-87: the prose algorithm cannot produce its own D1 table.** Step 1 appends a newline to every input not ending in `¢`; step 2 then tests whether “what remains ends in `¢d`”. Thus `¢d` and `abc¢d` end in the newly appended newline when step 2 runs and can never be recognized as Ctrl-D, even though the normative table correctly expects Ctrl-D followed by newline. Define the implementable order explicitly—for example, remember whether a trailing `¢` suppressed newline and remove it, translate a remaining trailing `¢d`/`¢D`, then append the newline unless suppressed. Also narrow the handoff's “follows z/OS exactly” wording: the note deliberately keeps the pending newline process-local, returns `abc¢` at a different read boundary, and defers general escape conversion, so only the listed Ctrl-D/newline forms match the cited rule exactly.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 979ec8e..df1a8d7` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK; changed-added-line password-value scan found 0 values; the five changed files match phase 1's allowed list. No guest run, lease, authorized execution, code mutation, merge or push.

### Review r4 — 2026-12-12 (`review/OSE-208-r4`)

Focused high review of `7a85f67..0f2cb89`: **VERIFIED; R208-7 is closed and phase 1 has independent high review.** The D1 state machine is now implementable and agrees with its outcome table: strip one trailing `¢` while remembering newline suppression, translate a remaining trailing `¢d`/`¢D`, then append X'15' only when not suppressed. `¢d`, `¢d¢`, `abc¢d` and `abc¢d¢` therefore retain the R208-6 outcomes. The handoff now limits exact z/OS agreement to those tabled Ctrl-D/newline forms and keeps the three divergences explicit. The table header still says “after the two steps”; this is a non-blocking editorial remnant because the immediately preceding numbered rule and every row are unambiguous.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 7a85f67..0f2cb89` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK; changed-added-line password-value scan found 0 values; the four changed files are allowed phase-1 documents. No guest run, lease, authorized execution, code mutation, merge or push. Phase 2 still requires the card's explicit human approval.

### Review r5 — 2026-12-12 (`review/OSE-208-r5`)

Independent high review of phase 2, `2ead642..58121cb`: **changes requested; phase 2 is not VERIFIED.** The implementation follows the reviewed design and the independent guest repeat passed all 22 required checks, but one guest measurement can pass without observing the behavior it claims and the compatibility matrix retains a false test-status label.

- **R208-8 (P2), `tests/guest/tty/tty_guest.py:323-326`: the T-B1 output oracle does not establish its stated empty-line, 300-byte-line and X'25' behavior.** `CHECKS["b1_output"]` is only `bool(ks)`, so any run of ten `k` characters passes; it neither requires the empty output line, checks that the wrapped runs account for exactly the intended 255+45 bytes, nor requires the X'25' case. In both the author run and independent run `20261212T220617Z-10241`, `DATA["b1_output"]["x25_line"]` is null while `b1_output` is reported true; the transcript shows `A` and `B` on separate display lines, which cannot distinguish one TPUT containing X'25' from an implementation that wrongly split on X'25'. Make the oracle independently observe the calls/bytes or otherwise distinguish those cases, and add host regressions showing omission, wrong length/chunking and X'25'-as-delimiter each fail.
- **R208-9 (P3), `docs/compatibility.md:37-39`: three OSE-208 rows still say the guest suite was “not yet run”.** Phase 2 records a 22/22 author run and this review repeated it successfully. Update the living compatibility matrix to name the completed guest evidence rather than preserving the pre-run label.

Findings 1–4 in the phase-2 handoff are otherwise acceptable. Passing the map as word 3 for every child is necessary and preserves the pipe-only cleanup gate; the guest confirms long TGET continuation at RC 12; `_spawnnull` is guarded by `OMVS_TEST_HOOKS`; and retaining the design's generic `EIO` for the observed TPUT failure is the defensible choice until a run captures a return code that supports an `EINTR` mapping. The TGET/TPUT wrappers match the pinned macros, the descriptor-map and NULL lifetimes are sound for the accepted single-address-space model, and no new code enters the SVC 244 authorization window.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 2ead642..58121cb` RC 0; `python -I -m unittest discover -s tests/host` RC 0, 425 tests OK; changed-range password-value scan found no values (only credential-variable/JCL placeholders). Independent `DASD_VOLUME=ose-review-208-r5 OSE_TASK=OSE-208-r5 sh tests/guest/tty/run.sh` run `20261212T220617Z-10241` RC 0, 22/22 required checks, clean shutdown, 109 exported evidence files; OMVS/OMVST and package hashes match the handoff. The first two harness starts were discarded before guest mutation: the isolated worktree lacked Docker-visible ignored toolchain/cache/snapshot files; local copies fixed that. The completed run released its lease and left no container. Evidence: `artifacts/evidence/ose-208/guest/runs/20261212T220617Z-10241/` (`summary.txt` SHA-256 `1753377269be35060615ab2233102303ed7e690e9292813df05abc9daa7312b1`). No authorized execution, shared guest mutation, merge or push.

### Review r6 — 2026-12-13 (`review/OSE-208-r6`)

Focused high review of `2ef0835..a05043a`: **changes requested; phase 2 is not VERIFIED.** R208-9 is closed: the compatibility rows name the author, original review and rework guest runs. Finding 5's implementation is also corrected: TTYT now constructs X'25' as a byte, the saved run reports one `C125C2` TPUT and the terminal displays `A:B`. Finding 6's timing fix correctly recovers the RC 12 line from the child's end-screen region. Two measurement gaps and one documentation/scope issue remain.

- **R208-10 (P2), `src/libose/osetfd.c:35-53`; `tests/guest/tty/tty_guest.py:331-359`: the replacement T-B1 trace is lossy and still cannot establish exact output bytes.** Each call records only length, an additive byte sum and its first eight bytes. Equal-and-opposite changes after byte 8 collide: replacing two X'92' bytes in the 255-byte call with X'91'/X'93' leaves the reported `(255, 37230, 9292929292929292)` unchanged, so `b1_output_ok()` still passes corrupted output. Record all bytes or a collision-resistant digest and add an equal-sum mutation regression.
- **R208-11 (P2), `tests/guest/tty/tty_guest.py:431-448`: H-T2 still passes without observing the continuation it claims.** The predicate checks only D1 length 255 and final RC 12; it never requires D2 length 46, success, its expected bytes, or child status. A synthetic D2 of one wrong byte therefore passes. Require the second read and its content/status, and add regressions for missing, short and corrupted continuation data.
- **R208-12 (P3), `docs/research/2026-11-26-toolchain.md:76`; this card:35-36: the rework changes a file outside phase 2's allowed set without recording approval, and its conclusion is broader than its evidence.** The cited compile probe establishes the behavior of the `\x25` escape, not that every possible C string-literal spelling cannot produce X'25'. Either obtain the card-required scope approval and narrow the statement to the observed escape, or keep the finding in an allowed task document.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 2ef0835..a05043a` RC 0; focused `test_tty_guest.py` RC 0, 20 tests OK; `test_libose.py` RC 0, 12 tests OK and 2 skipped; full host suite RC 0, 437 tests OK and 16 skipped. Changed-range password-value scan found 0 values. The saved rework run `20261212T224123Z-15477` was inspected and reports 23/23, clean shutdown and the expected six TPUT summaries; no new guest run was useful because both open gaps are acceptance-oracle false positives reproduced on the host. No lease, authorized execution, guest mutation, merge or push.

### Review r7 — 2026-12-13 (`review/OSE-208-r7`)

Focused high review of `967dd4f..0e608d7`: **VERIFIED; R208-10 through R208-12 are closed and phase 2 has independent high review.** The trace seam now copies all bytes handed to each TPUT, TTYT emits them in bounded hex rows, and the oracle reconstructs and compares the six `(fd, bytes)` calls exactly; the equal-sum mutation and first/last-byte mutations fail. H-T2 now reconstructs every byte from both reads and requires the exact 255-byte first part, exact 45-byte-plus-X'15' continuation, no error, RC 12 and normal child completion; missing, short, corrupt, error, wrong-RC and ABEND cases fail. The unapproved toolchain-note edit is reverted byte-for-byte to the pre-r5 baseline, while the allowed card and code comments limit the claim to the observed `\x25` escape.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 967dd4f..0e608d7` RC 0; `python -I -m unittest discover -s tests/host -p test_tty_guest.py` RC 0, 32 tests OK; unrestricted `python -I -m unittest discover -s tests/host -p test_libose.py` RC 0, 12 tests OK and 2 skipped; unrestricted full host suite RC 0, 449 tests OK and 16 skipped. The first restricted `test_libose.py` attempt was discarded after Windows refused both compiler processes with WinError 623; the unrestricted repeat passed. Changed-range password-value scan found 0 values. Saved guest run `20261213T115719Z-20462` was inspected: 23/23, driver RC 0, clean shutdown, byte-exact TPUT and 255+46 H-T2 evidence; `summary.txt` SHA-256 `ab685fe257679c5ddda13c49ed0bf5317456810fb0f5eccc60448c79c62c7db2`. No new guest run, lease, authorized execution, mutation, merge or push.
