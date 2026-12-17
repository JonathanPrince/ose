# OSE-212 — Output redirection `>` and `>>` for shell built-ins
Status: MERGED (2026-12-17 as `2d520b1`; independent high review r4 2026-12-17, including privileged code: R212-6 closed; r2 findings R212-1/3/4/5 closed; R212-2 closed in r2; phases 1 and 2 implemented 2026-12-15; phase 2 was implemented before the phase 1 review at the human's instruction; the human accepted A (A1), G, W, O and S, including the authorized-code change; scope "built-ins now")
Milestone: post-M2 functionality track (ADR 0014 decision 1: "descriptor mappings, redirection and foreground pipelines"; single-user lab)
Dependencies: OSE-101/102/104 (shell, file layer, built-ins), OSE-209 (pipelines), OSE-211 (built-in/external `cat` routing): all MERGED; ADR 0009, 0012, 0013, 0014, 0015 (Accepted). Full redirection for external commands waits for M-5 (OSE-017) and is not this card.
Owner: coordinator
Risk: high (changes authorized shell code: the redirect target is opened and written inside the SVC 244 window; UFSD truncation is on the G-15 path)
Model tier: high
Reviewer tier: high (independent; privileged-code review)
Budget: local-only
Branch: task/OSE-212-builtin-output-redirection
Guest resources: phase 1 none; phase 2 lease required (see tasks/README.md)
Baseline commit: `d0a12ae`

## Why here
The human asked for `>` and `>>` (2026-12-15) and chose the scope **"built-ins now"** over buffered external output and over waiting for M-5. The reasons for that limit:
- An external command cannot open a UFSD file: libose's file layer needs the caller to be APF-authorized (`src/libose/osefs.c:9-13`), and the unauthorized client path is M-5 (OSE-017, BACKLOG). OSE-209 already lists "redirection to files (needs M-5 for child file access; a separate card)" as a non-goal.
- The shell cannot write a file on a running child's behalf: ADR 0013 decision 2 forbids any SVC 244 window while a child is not reaped.
- Built-ins already run in the shell's task and, for file built-ins, inside the window (`src/omvs/omvs.c:485-518`). Redirecting their output adds no new process or authorization path, only new code in the window.

## Goal and non-goals
Goal: `cmd ... > file` and `cmd ... >> file` for the shell's built-ins (`echo`, `pwd`, `ls`, `cat FILE`, `export`/`unset` listing if any, and the test hooks), in line mode and full screen. Two phases, each reviewed:
- **Phase 1 (design note, no code):**
  - **Append.** UFSD 1.5.2 has no append and no seek; every write open truncates, and `"a"` truncates too (`docs/research/2026-11-26-ufsd-audit.md:19, 130`, gap G-7). libose gives `ENOSYS` for `O_APPEND` (`src/libose/osemap.h:47-56`). Choose: (a) read the old content into bounded storage, then rewrite old + new (the old file is lost if the rewrite fails; size bound against the OSE-205 24-bit budget); (b) write to a temporary name and copy back (no rename in UFSD, so it is still a truncate-and-rewrite of the target); (c) implement `>` only and refuse `>>` with a clear message until UFSD can append (upstream change, the human's approval for outreach, OSE-005 route); (d) another way found in the UFSD source. State the failure window for each and its relation to G-15 (blocks handed out twice after a failed truncate, `docs/runbooks/ufsd-operator-rules.md`).
  - **Output versus diagnostics.** Every built-in writes both its output and its error messages through `cmd_out` (`src/omvs/omvscmd.c:67-77`), so today there is no fd 1/fd 2 split. Define per built-in which lines are standard output (go to the file) and which are diagnostics (stay on the terminal), as POSIX and z/OS UNIX do. Same for the shell's own messages (`say`).
  - **Bytes written.** `cmd_out` sends lines; the file gets each line followed by X'15' (CP037 newline, OSE-211 character model). `cat FILE > f2` must copy bytes exactly, including a last line without X'15' and binary content: decide whether `cat` uses a byte path instead of lines, and compare with `cp`.
  - **Authorization window.** `echo`, `pwd`, `export` and `unset` run outside the window today (`files` 0, `src/omvs/omvscmd.c:549-560`). With a redirect they must run inside it. Define the exact order: refuse while children exist (ADR 0013 decision 2), `auth_begin`, open the target, run the built-in, close, `auth_end`; an open failure runs nothing; an ABEND inside `try()` still closes the file and ends the window (`fs_fatal` rules, review R104-1). List the new code that runs authorized.
  - **Grammar.** Recognise `>` and `>>` outside quotes, with or without blanks (`>f`, `> f`); `'>'` and `">"` stay literal words. Decide: several redirections on one line (POSIX: each is performed in order); `2>`, `>&`, `>|`, `<` and digit-prefixed forms (refuse with status 2, or treat as words); a missing target; a target with `|` or `&`. Today `>` is an ordinary word and `echo a > f` prints `a > f` (`src/omvs/omvsargs.c`); record that change.
  - **External commands and pipelines.** A redirect on an external command, a pipeline stage or a background command is refused before anything starts, with status 2 and a message that names M-5. The routed `cat` (OSE-211 U2): `cat > f` and `cat - > f` would route to `/bin/cat`; decide whether they are refused or keep the built-in.
  - **POSIX and z/OS UNIX comparison** (human direction 2026-12-12): POSIX.1-2017 XCU 2.7.2 (`>`), 2.7.3 (`>>`), 2.8.1 (redirection errors); the IBM z/OS UNIX `sh` redirection page. Each divergence goes into `docs/compatibility.md`.
  - **Test plan:** host tests for the grammar, the window order and append; guest tests under a lease in line mode and full screen: `echo a > f`, `echo b >> f`, `pwd > f`, `ls > f`, `cat f1 > f2` byte-exact (sha256), a failed open (directory, missing parent), the refusals (external, pipeline, background, other operators), no SVC 244 window while a child exists, JSCBAUTH clear at the prompt, UFSD session count unchanged.
- **Phase 2 (only after review and the human's approval of the append choice and the authorized-code change):** shell grammar and built-in changes, host and guest tests, `docs/compatibility.md`.

Non-goals: redirection for external commands or pipeline stages (M-5); input redirection `<`, here-documents, `2>`, `>&`, noclobber; changing UFSD or libufs on this card (an upstream append is a separate decision); `;`, `&&`, `||`; changing ADR 0013 decision 2.

## Inputs and primary references
Spec §3.1, §3.3, §3.5, §7–8; ADR 0009 (authorization in the lab), 0012, 0013 decision 2, 0014 decision 1 and 6, 0015; `docs/research/2026-11-26-ufsd-audit.md` (G-7, G-15, U-7.6a); `docs/runbooks/ufsd-operator-rules.md`; `docs/compatibility.md` (shell command lines, built-ins); R0 code: `src/omvs/omvs.c` (`run_builtin`, `run_line`), `src/omvs/omvscmd.c` (`cmd_out`, `cp_one`, built-in table), `src/omvs/omvsargs.c` (`sh_split`, `sh_stages`), `src/libose/osefs.c`, `src/libose/osemap.c` (`ose_open_plan`); POSIX.1-2017 XCU 2.7; IBM z/OS UNIX System Services Command Reference, `sh` (redirection).

## Allowed files / interfaces
Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/research/reuse-candidates.md` (rows for this evaluation), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: what the reviewed design names (expected: `src/omvs/omvs.c`, `src/omvs/omvscmd.c`, `src/omvs/omvsargs.c`, `src/omvs/omvs.h`, host tests under `tests/host/`, guest tests under `tests/guest/`, `docs/compatibility.md`). libose and UFSD only if the append choice needs them, and then with the human's approval. Nothing else without asking.

## Reuse check
Full evaluation (ADR 0012 item 1: a shell parser change and authorized code), in the design note §9:
- **R0 result:** the `sh_stages`/`sh_haspipe` quote scan, `cp_one`'s copy loop, `same_path`, and `run_builtin`'s window order are reused; new code (R4) is the redirection scan, `cmd_put`/`cmd_err` and the `>>` backup rewrite.
- **R1:** no MVS-ecosystem shell grammar among the pins (OSE-209 §11 search).
- **R2/R3:** mrsh `4c81598721bc5eeb28f9faa818b3102d0471b7f6` (MIT): rejected for OSE-209's reasons (8-character name collisions, C99, a grammar OSE cannot execute), and it would run in the SVC 244 window (item 5); dash, BusyBox `ash`, OpenBSD `ksh`: parsers bound to their runtimes (OSE-209 §11). No new clone.
- **Selected:** R0 + R4; register section "Shell output redirection (OSE-212 phase 1)" in `docs/research/reuse-candidates.md`.

## Acceptance tests (commands and expected outcomes)
1. Phase 1 note independently reviewed; the human approves the append choice and the authorized-code change.
2. Host: grammar (operators, quotes, blanks, refusals), window order, append behaviour; `python -m unittest discover -s tests/host` RC 0.
3. Guest, under a lease, line mode and full screen: the cases in the phase 1 test plan, with sha256 oracles for file content; JSCBAUTH clear at every prompt; UFSD session count unchanged; no storage loss.
4. The OSE-101, 203, 204, 208, 209, 210, 211 and M1 guest suites still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED, including privileged-code review.

## Escalation triggers
- The append choice needs a UFSD or libufs change, or risks losing the old file on a failed rewrite.
- Any new code would run in the SVC 244 window beyond what the reviewed design lists, or the window would open while a child exists.
- The grammar change alters how existing command lines run beyond `>`/`>>` (for example a word that used to pass `>` to an external command).
- A truncate failure is observed on the guest (G-15 path).

## Handoff
### Proposal — 2026-12-15 (coordinator)
- **Changed files:** this card (new), `docs/status.md` (this card's row), `tasks/usage.jsonl`.
- **Sources read:** `src/omvs/omvs.c:485-518, 2160-2205`, `src/omvs/omvscmd.c:46-135, 299-320, 401-445, 549-560`, `src/omvs/omvsargs.c:40-130`, `src/libose/osefs.c:1-40`, `src/libose/osemap.h:44-56`, ADR 0013 decisions 1–4, ADR 0014, the OSE-209 card's non-goals, `docs/research/2026-11-26-ufsd-audit.md:19, 130, 149`.
- **Commands run:** `python scripts/check_repo.py`, `git diff --check` (results in the commit message).
- **Tests not run:** none applicable; documentation only, no guest.
- **Decisions for the human:** scope "built-ins now" (taken 2026-12-15); release phase 1 to READY; later, the append choice and the authorized-code change.
- **Next action:** the human releases phase 1, or changes the scope.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Phase 1 — 2026-12-15 (coordinator)
- **Changed files / commits:** `docs/research/2026-12-15-builtin-output-redirection-design.md` (new), `docs/research/README.md`, `docs/research/reuse-candidates.md` (new section), this card, `docs/status.md` (row), `tasks/usage.jsonl`. Branch `task/OSE-212-builtin-output-redirection`, worktree `artifacts/worktrees/OSE-212`, from `d0a12ae`.
- **Sources read:** POSIX.1-2017 XCU §2.7, §2.8.1–2.8.2, §2.9.1 and IBM z/OS 3.1 `sh` "File descriptors and redirection" (both read 2026-12-15 through the fetch agent; quotes in the note §1); UFSD `1a63bf52` `src/ufsd#fil.c:17, 770-860`, `include/ufsd.h:471-478` (`UFSD_FD_APPEND` defined, unused); libose `osefs.c:1-40`, `osemap.h:44-56`; shell `omvs.c:219-230, 485-518, 2160-2205`, `omvscmd.c` (all built-ins, `cmd_out`, `cp_one`, `same_path`, table), `omvsargs.c`, `tests/guest/omvs/omvsth.c`; OSE-209 note §11 (mrsh and others).
- **Main findings:** UFSD has no append (every write open truncates), so `>>` must rewrite the file (decision A, recommendation A1: backup copy first); built-ins have no output/diagnostic split (`cmd_out` for both); the built-in `cat` is a display and must copy bytes when redirected; every redirected built-in has to run in the SVC 244 window, including `echo`, `pwd`, `export`, `unset` (authorized-code change, decision S).
- **Commands run:** `python scripts/check_repo.py`, `git diff --check` (results in the commit message).
- **Tests not run:** none applicable; documentation only, no guest.
- **Decisions for the human (note §10):** A (`>>` on a file system without append), G (grammar and refusals), W (where accepted), O (output split, `cat` byte copy), S (the authorized-code change).
- **Next action:** independent high review of phase 1; then the human's decisions A, G, W, O, S; phase 2 only after both.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Decisions — 2026-12-15 (human)
"I accept the recommendations for A, G, W, O and S": A = A1 (backup rewrite for `>>`); G = grammar as proposed (one redirection; `<`, `2>`, `>|`, `>&` refused); W = built-ins and the empty command only, everything else refused until M-5; O = output/diagnostic split, `cat` byte copy when redirected, `cat f >> f` refused; S = the authorized-code change of note §7 approved. Phase 2 starts only after phase 1 is VERIFIED; a review finding that changes one of these goes back to the human.

### Phase 2 — 2026-12-15 (coordinator)
- **Order deviation:** the human asked to go on while the reviewer's weekly allowance was used up ("Can we work through a big chunk of work to be reviewed later?"). Phase 2 was therefore built on the unreviewed phase 1 design. One review r1 must cover both; a design finding comes back to the human and may mean rework of the code. Nothing merges before VERIFIED.
- **Changed files / commits:** `4cd6292` — `src/omvs/omvsargs.c` (`sh_redir`), `src/omvs/omvs.c` (`run_line` refusals and routing, `run_builtin` window order, `do_redir_abort`), `src/omvs/omvscmd.c` (`cmd_put`, `sink_write`, the `RD_OPS` binding to libose, `cmd_null`, `cmd_rdbegin`, `cmd_rdend`, `cat_file` byte copy, `cmd_put` for standard output in `echo`, `pwd`, `ls`, `export`), `src/omvs/omvsredir.{c,h}` (new: `rd_open`, decision A1), `src/omvs/omvs.h`, `tests/guest/omvs/build.sh` (`omvsredir.c` in the shell's sources), `tests/host/c-omvs/test_omvsenv.c` (`test_redir`), `tests/host/c-omvs/test_omvsredir.c` (new), `tests/host/test_omvscmd.py` (`RedirTarget`, `Redirection`; the OSE-211 routing test follows the new `run_builtin` call), `tests/guest/redir/{redir_guest.py,run.sh}` (new), `docs/compatibility.md` ("Output redirection" section, two rows amended), the design note (backup name `.oseN`, backup removed before the built-in, hooks stay on the terminal, phase 2 names).
- **Authorized surface (for the privileged-code review):** in the SVC 244 window now: `cmd_rdbegin` (the `cat f >> f` check, `rd_open` and its six file calls), `cmd_put`/`sink_write`, `cat_file`'s byte copy, `cmd_rdend`, `do_redir_abort`, `b_null`, and `echo`, `pwd`, `export`, `unset` when redirected. No new SVC, no APF change, no change to who may enter the window. Order in `run_builtin`: child check, `auth_begin`, `try(do_builtin)` (open, built-in, close), `try(do_redir_abort)` only if the target is still open, `auth_end`. Every refusal (grammar, M-5) is in `run_line` before `sh_stages`, spawn or window.
- **Commands run and results:**
  - `python -m unittest discover -s tests/host`: RC 0, 520 tests OK, 19 skipped (cache-dependent; the worktree has no libc370/ufsd source caches for the collision test). New: `test_redir` (`test_omvsenv.c` SUMMARY 512 0), `test_omvsredir.c` (SUMMARY 88 0: every call of a `>>` failed, then made a short write, in turn; the old content is always in the target or the named backup), `Redirection` (window order, refusals first, output split, `cat f >> f`).
  - The 8-character name test caught `cmd_redir_begin`/`cmd_redir_active` both as `CMD@REDI`; renamed `cmd_rdbegin`, `cmd_rdend`, `cmd_rdactive`.
  - `sh tests/guest/omvs/build.sh`: RC 0, `wall.log` empty (both builds, every OSE source with `-Wall`). OMVS `495102ea…`, OMVST `fe5262d6…`, OSELOAD.xmit `b1a65b8e…`; CAT, WC, HEAD and OSEUTIL.xmit unchanged from OSE-211 (`a866f793…`, `f238bdcf…`, `fd3e4008…`, `8be90b59…`).
  - Guest, `DASD_VOLUME=ose-g212-a OSE_TASK=OSE-212 OSE_SNAPSHOT_DIR=…/artifacts/guest/snapshots sh tests/guest/redir/run.sh`, baseline `h009-base-20261127t165549z-1614`, OSE-212 lease (released after each run):
    - `20261215T173343Z-64105`: driver rc 1, 21/24. Test defect: `export > e` with no variables in the session gives an empty file (correct), so the `cat e` oracle timed out and ended the case; the two per-case aggregates then had too few entries. Fixed by `export V212=one` first.
    - `20261215T175325Z-1115`: driver rc 1, 23/24. Test defect: the `rw_export` "nothing shown" filter matched the echoed command line `export > e`; the file held `export V212='one'` and nothing was shown. Filter narrowed to `export NAME=` lines.
    - `20261215T181144Z-1301`: **driver rc 0, 24/24**, 996 s, clean shutdown; storage back to level after every case (0/0 KiB), no child or pipe left, JSCBAUTH clear at READY.
  - Regressions (acceptance 4), same volume and lease, all driver rc 0 with no false or missing check: OSE-101 omvs `20261215T183058Z-1477` (785 s); OSE-203 process `20261215T184403Z-1636` (784 s); OSE-204 ipc `20261215T185707Z-1790` (849 s); OSE-208 tty `20261215T191116Z-1949` (534 s); OSE-209 pipe `20261215T192011Z-2103` (965 s); OSE-210 full screen `20261215T193616Z-2260` (1169 s); OSE-211 utilities `20261215T195545Z-2414` (813 s); M1 `20261215T200919Z-2571` (phase 1 rc 0, 375 s; phase 2 rc 0, 178 s).
  - Evidence: `artifacts/evidence/ose-212/guest/runs/<run>/` and each suite's own evidence directory in this worktree (not committed, as for earlier cards). `python scripts/check_repo.py` OK and `git diff --check` clean before each commit.
- **Tests not run and why:** no guest test injects a UFSD failure in the middle of a `>>` rewrite (the host fault-injection test covers each step; a guest fault would need a full file system or a UFSD fault hook); the UFSD session count is not compared before and after (recorded by `ufsd_stop` in DATA only); no independent review yet.
- **Known limits:** (superseded by rework r1, R212-1) an ABEND inside `rd_open` itself (not in the built-in) can leave a `.oseN` backup and descriptors in the layer until the UFSD session closes; the backup then still holds the old content. A file larger than the free space cannot be appended to (`cannot append, no backup copy`, file unchanged).
- **Next action:** one combined independent high review r1 of `7469064..HEAD` (phase 1 note and phase 2 code, privileged-code review of the window changes). Human owns merge.
- **Usage/cost:** see `tasks/usage.jsonl`.

## Independent review and gate result

### Review r1 — 2026-12-15

Combined independent high-tier design, code and privileged-code review of
`7469064..5c00dbf` on `review/OSE-212-r1`: **changes requested; OSE-212 is not
VERIFIED.** The range includes the already merged and independently reviewed
OSE-211 dependency; the OSE-212 commits are `d0a12ae..5c00dbf` (phase-2 code
`9ef2933..4cd6292`). The accepted A1 normal and returned-error paths preserve
the previous content in the target or named backup. `run_builtin` has the
required normal-path order: child check, `auth_begin`, target open/built-in/
close in `try`, ABEND cleanup attempt, then `auth_end`. Grammar, M-5 and
pipeline/background refusals in `run_line` precede a process start or window.
Two mismatches with accepted decisions S and W remain:

1. **R212-1 (P2, privileged), `src/omvs/omvscmd.c:724-770`,
   `src/omvs/omvsredir.c:45-138`, `src/omvs/omvs.c:489-550`; design note
   §7 steps 3-6 — an ABEND during `rd_open` can leak every descriptor it has
   already opened, and the post-ABEND cleanup cannot detect that state.**
   `rd_open` keeps the backup, input and target descriptors in its local
   variables. `cmd_rdbegin` assigns the returned target to global `g_sink`
   only after `rd_open` returns. If any file-layer call ABENDs after an open
   has succeeded, `try(do_builtin)` catches it, but `cmd_rdactive()` is false,
   so `do_redir_abort` is skipped; backup/input descriptors and, after the
   truncate at `omvsredir.c:108`, the target descriptor can remain open until
   the whole UFSD session is closed. The card records this as a known limit,
   but accepted decision S says an ABEND inside the target open is followed by
   a second `try()` that closes a still-open target before `auth_end`. Make the
   A1 operation's acquired resources visible to cleanup as soon as each open
   returns, verify the cleanup result/state before continuing, and add an
   ABEND-seam test distinct from the returned-error fault table. If immediate
   cleanup cannot be guaranteed, revise decision S through the human rather
   than treating the implementation limit as the approved design.

2. **R212-2 (P2), `src/omvs/omvs.c:2394-2424`,
   `src/omvs/omvsline.c:24-53`, design note §4/§11 — `exit > f` and test-hook
   shell words bypass the accepted W refusal.** The shell calls
   `line_classify` before `run_line`; `exit > f` therefore becomes
   `LINE_BADEXIT` and prints the old numeric-operand diagnostic instead of the
   M-5 refusal/status 2. In the test build, `_job > f` and other hooks are sent
   to `run_hook` and become unknown-hook diagnostics rather than the same
   refusal. `docs/compatibility.md:142` documents the `exit` behavior as an
   implementation fact, but the human-approved W table explicitly requires
   `exit`, `_job` and the other pre-table shell words to be refused, and the
   phase-2 guest plan explicitly names `exit > f`. Route redirection through
   the refusal before these handlers (without changing ordinary `exit`/hook
   behavior), restore the approved compatibility statement, and add the
   omitted host and guest cases.

Evidence inspection: retained run `20261215T181144Z-1301` has driver RC 0,
24/24 true checks, clean shutdown, zero per-case storage deltas, no child or
pipe left and JSCBAUTH clear. The eight retained regressions named in the
phase-2 handoff all have driver RC 0: OSE-101 `20261215T183058Z-1477`, OSE-203
`20261215T184403Z-1636`, OSE-204 `20261215T185707Z-1790`, OSE-208
`20261215T191116Z-1949`, OSE-209 `20261215T192011Z-2103`, OSE-210
`20261215T193616Z-2260`, OSE-211 `20261215T195545Z-2414`, and M1
`20261215T200919Z-2571` (both phases RC 0). No fresh guest or authorized
execution was performed.

Reviewer commands/results: `python scripts/check_repo.py` RC 0;
`git diff --check 7469064..5c00dbf` RC 0; targeted OSE-212 host command
`python -m unittest test_omvscmd.PureParts.test_split_env_block
test_omvscmd.RedirTarget test_omvscmd.Redirection` RC 0, 7 tests, when rerun
outside the sandbox after the sandboxed C compiler failed with Windows error
623. A full `python -m unittest discover -s tests/host` attempt returned RC 1
for environment/baseline failures (Windows error 623 launching compiled test
programs, denied junction creation and sandbox-local clone paths); it is not
claimed as a product failure or a pass. No source, guest volume, merge or push
was changed by the reviewer.

### Rework r1 — 2026-12-15/16 (coordinator)
Review `review/OSE-212-r1` (`7fcba39`) fast-forwarded into the task branch; both findings fixed within decisions S and W as accepted (no decision revised).
- **R212-1 (ABEND inside `rd_open`):**
  - `src/omvs/omvsredir.{c,h}`: `rd_open(o, st, path, append, &e)` records every descriptor in an `RD_STATE` (`fd` target, `b` backup, `in` input) as soon as the open returns, and clears a slot only after its close. It also records the stage (`BACKUP` / `REWRITE` / `UNLINK`) and the backup name.
  - New `rd_abort`:
    - moves each held descriptor to a check list before closing it;
    - closes again any listed descriptor that `fstat` (new `isopen` op) shows still open, which covers a close that ABENDed in an earlier pass;
    - removes the backup in stage `BACKUP`;
    - keeps a backup name only if that file exists;
    - returns the number of listed descriptors still open.
  - `src/omvs/omvscmd.c`:
    - `cmd_rdbegin` uses the shared state.
    - `cmd_rdabort` (new) ends the redirection only when nothing is open. It reports where the old content is: `omvs: f: the previous content is in f.oseN` in stage `REWRITE`, otherwise `the backup copy … may have been left`.
    - `cmd_rdactive` stays 1 until then.
    - `cmd_rdforget` (new) gives up without a file call.
  - `src/omvs/omvs.c` `run_builtin`: after `try(do_builtin)`, `try(do_redir_abort)` runs while `cmd_rdactive()`, at most 4 times. If it is still active, the shell says `omvs: the redirection target could not be released` and calls `cmd_rdforget`. All of this happens before `auth_end`.
  - Host test `test_omvsredir.c` `test_abend` (an ABEND seam, separate from the returned-error fault table): a longjmp at every file call of a `>>` on a 9000-byte file, with and without a second ABEND in `rd_abort`'s first close, and at the first calls of a `>`. Each case then checks:
    - no descriptor open, and `rd_abort`'s own count is 0;
    - every listed descriptor is closed;
    - the old content is in the target, or (stage `REWRITE`) in the named backup;
    - a backup left in another stage is complete or empty.
- **R212-2 (`exit` and hooks bypassed W):**
  - `src/omvs/omvsline.c` `line_redir_pre` (new) runs in `shell()` right after `line_classify` and before `switch (kind)`. It covers `LINE_EXIT`, `LINE_BADEXIT`, and `LINE_HOOK` unless the hook is a table built-in (`_mkfile`, `_mkbin`, `_sha` go on to `run_line`).
  - Any redirection on those lines gets `run_line`'s messages (shared `redir_say`) and status 2. `exit > f` neither exits nor checks its operand.
  - Ordinary `exit` and hooks are unchanged. `exit>f` is one word and `run_line` refuses it.
  - Host tests: `test_omvsenv.c` `test_redir_pre` (19 lines). Guest: `exit > r12` and `_job > r13` added to R-R, and `r1`–`r13` must stay missing.
  - `docs/compatibility.md`: the `exit` row now gives the M-5 refusal (divergence from §2.9.1); the "Where" row names `exit` and the hooks; new "After an ABEND" row. The design note §4, §5, §7 step 6 and §11 are updated.
- **Commands run and results:**
  - Host: `python -m unittest discover -s tests/host` RC 0, 522 tests OK, 13 skipped.
    - `test_omvsredir` SUMMARY 283 0; `test_omvsenv` SUMMARY 531 0.
    - New source tests `Redirection.test_abend_cleanup` and `test_shell_refuses_exit_and_hooks_before_their_handlers`.
    - The 8-character collision test against libc370/libufs ran this time: pinned libc370 `fcde4e88` cache copied into the worktree; OK.
  - `sh tests/guest/omvs/build.sh`: RC 0, `wall.log` empty. OMVS `93177835…`, OMVST `b096e21f…`, OSELOAD.xmit `9307c1e6…`. CAT, WC, HEAD and OSEUTIL.xmit are unchanged.
  - Guest redir (same command, volume `ose-g212-a`, OSE-212 lease, baseline `h009-base-20261127t165549z-1614`):
    - `20261215T211542Z-7734`: driver rc 1, setup failure before any shell session. OSEODEP steps all ended with the expected codes, but the member list read from the job's printout came back empty, so `deploy` was false and every case MISSING; clean shutdown. Cause not found (harness or printout capture); not a shell result.
    - `20261215T211911Z-7918`: **driver rc 0, 24/24**, 1034 s. `exit > r12` and `_job > r13` rc 2 with the M-5 message; `r1`–`r13` missing; storage, pipes and JSCBAUTH clean.
  - Regressions (same volume and lease, run one after another), all driver rc 0 with no false or missing check:

    | Suite | Run | Time |
    |---|---|---|
    | OSE-101 omvs | `20261215T213840Z-8077` | 764 s |
    | OSE-203 process | `20261215T215125Z-8235` | 717 s |
    | OSE-204 ipc | `20261215T220322Z-8389` | 852 s |
    | OSE-208 tty | `20261215T221735Z-8543` | 538 s |
    | OSE-209 pipe | `20261215T222633Z-8697` | 951 s |
    | OSE-210 full screen | `20261215T224225Z-8851` | 1159 s |
    | OSE-211 utilities | `20261215T230145Z-9005` | 817 s |
    | M1 | `20261215T231522Z-9159` | 672 s (phase 1 rc 0, phase 2 rc 0) |

  - `python scripts/check_repo.py` OK and `git diff --check` clean.
- **Authorized surface added (for the privileged-code review):** `rd_abort` (closes, `fstat`, one `unlink`, one `stat`), `cmd_rdabort`, `cmd_rdforget` (no file call) and the bounded retry loop, all inside the window before `auth_end`. `line_redir_pre` runs outside the window (no file access).
- **Tests not run and why:** no guest test can raise an ABEND inside the UFSD client mid-`>>`; the ABEND paths are covered by the host seam only.
- **Known limits:**
  - If a close ABENDs on every one of the 4 passes, the descriptors are reported and forgotten; they stay in the layer until the UFSD session closes.
  - An ABEND inside the open of a backup name may leave an empty `f.oseN`. It is reported if it exists and is not removed, because nothing shows that it is ours.
- **Next action:** independent high review r2 of `7fcba39..HEAD` (privileged code). Human owns merge.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Review r2 — 2026-12-16

Independent high-tier review, including the privileged SVC 244 window, of
`7fcba39..2644f97` on `review/OSE-212-r2`: **changes requested; not VERIFIED.**
R212-2 is closed: `line_redir_pre` runs before `LINE_EXIT`, `LINE_BADEXIT`
and non-built-in hook handlers, while table hooks still reach `run_line`.
The host table and retained guest cases cover `exit > r12` and `_job > r13`
with status 2 and no file. A1's stage labels correctly identify the complete
backup as holding the old bytes during `REWRITE`. Leaving an uncertain
`.oseN` alone after an ABEND in its exclusive open is appropriate; the
promised report is not reached in the case below.

1. **R212-1 remains open (P2, privileged), `src/omvs/omvsredir.c:109-119,
   137-150`, `src/omvs/omvscmd.c:125-132`, `src/omvs/omvs.c:537-548` —
   stage-only ABENDs skip cleanup and reporting.** `rd_open` sets `st->bk`
   before the exclusive backup open. If that open ABENDs after creating an
   empty `.oseN` but before returning a descriptor, all three state slots
   remain -1 and `g_rdab` is 0. `cmd_rdactive()` is false, so `rd_abort` never
   checks whether the name exists and `rdabort_say` never reports it. There
   is another descriptor-free interval after the complete backup has been
   closed and `stage` becomes `REWRITE`, while the target's truncate-open is
   in progress. An ABEND there likewise skips the report that the old bytes
   are in `.oseN`; the target may already have been truncated. The host
   `test_abend` calls `rd_abort` directly even in these cases and raises its
   ABEND before a fake file operation has side effects. It does not prove
   the shell's `cmd_rdactive` gate or the stated post-side-effect case. Make
   pending stage/name state trigger cleanup and reporting, then test the
   actual shell gate and a created backup whose open does not return.

2. **R212-3 (P2, privileged), `src/omvs/omvscmd.c:839-848` — the ordinary
   target close still loses its descriptor on an ABEND.** `cmd_rdend` sets
   `g_sink = -1` before calling `close(fd)`, while `g_rd.fd` was cleared when
   the target moved to `g_sink`. If the close ABENDs while the file-layer
   descriptor remains live, `try(do_builtin)` returns an ABEND, but
   `cmd_rdactive()` is false and no cleanup pass runs. Keep the descriptor
   recorded until close returns and test that seam through `run_builtin`.

3. **R212-4 (P2, privileged), `src/omvs/omvs.c:544-553`,
   `src/omvs/omvscmd.c:827-835`; accepted decision S §7 step 6 — four
   attempts are a reasonable bound, but forgetting a still-open descriptor
   and continuing is not.** If `cmd_rdabort` ABENDs on each pass (or an
   `isopen` check cannot complete), the loop calls `cmd_rdforget`, clears
   its only descriptor list, ends authorization and returns to the shell.
   A later prompt or file command may run with a descriptor still held by
   the layer. The warning cannot make the lost handle recoverable; decision
   S explicitly requires the layer not to keep a descriptor the shell no
   longer knows. After the bound, preserve the known state and fail closed
   rather than resume normal shell operation.

4. **R212-5 (P2, privileged), `src/omvs/omvscmd.c:178-185`,
   `src/omvs/omvsredir.c:184-204`, `src/libose/osefs.c:564-597` —
   `fstat` failure is incorrectly treated as proof that a descriptor was
   closed.** `op_isopen` returns 0 for every `fstat` failure. Libose's
   `fstat` first finds the local descriptor, then calls UFSD `lookup` on its
   saved path; that lookup can fail although the descriptor is still in the
   local table (for example after `rm f > f` removes the path, or on a UFSD
   error). `rd_abort` then counts it as closed and `cmd_rdabort` discards
   its state. Distinguish a definite local `EBADF` from lookup failure, or
   use a local descriptor-presence check that does not depend on the path;
   an indeterminate check must keep the shell from normal continuation.
   Add a host case with a live descriptor whose `fstat` lookup fails.

Evidence checked in the author's worktree: redirection run
`20261215T211911Z-7918` has 24 true checks, driver RC 0, clean shutdown,
zero per-case storage loss, no remaining child/pipe and JSCBAUTH clear.
The eight regression summaries have driver RC 0 and no false/missing check:
OSE-101 `20261215T213840Z-8077` (61 checks), OSE-203
`20261215T215125Z-8235` (34), OSE-204 `20261215T220322Z-8389` (31),
OSE-208 `20261215T221735Z-8543` (23), OSE-209
`20261215T222633Z-8697` (27), OSE-210 `20261215T224225Z-8851`
(22), OSE-211 `20261215T230145Z-9005` (28), and M1
`20261215T231522Z-9159` (both phases RC 0). The earlier
`20261215T211542Z-7734` setup failure was not counted as a pass. No fresh
guest or authorized execution was run.

Reviewer commands: `python -m unittest
test_omvscmd.PureParts.test_split_env_block test_omvscmd.RedirTarget
test_omvscmd.Redirection` from `tests/host`, RC 0 (9 tests); `python
scripts/check_repo.py`, RC 0; `git diff --check 7fcba39..2644f97`, RC 0.
The focused host command ran outside the sandbox because the prior r1
sandbox run could not start the Windows C compiler (error 623). No source,
guest volume, merge or push was changed by the reviewer.

### Rework r2 — 2026-12-16 (coordinator)
Review `review/OSE-212-r2` (`192bfbd`) fast-forwarded into the task branch. All four findings are fixed within decision S as accepted; no decision was revised.
- **R212-1 (an ABEND with no descriptor held skipped the cleanup):**
  - `RD_STATE.active` (`src/omvs/omvsredir.{c,h}`) is set by `rd_open` before its first file call. It is cleared only by a close of the target that returned (`rd_end`, new) or by an `rd_abort` that proved every listed descriptor closed.
  - `cmd_rdactive` now returns exactly `rd_active(&g_rd)`, so the shell's test is the state's own flag.
  - An ABEND in the backup's exclusive open, or in the target's truncate-open (stage `REWRITE`), now triggers the cleanup and the report.
  - `rd_abort` keeps a backup name in stage `NONE` or `UNLINK` only if the file exists. After a returned failure, `cmd_rdbegin` reports and calls `rd_init`.
- **R212-3 (the target's close lost its descriptor on an ABEND):** `g_rd.fd` stays recorded while the built-in writes (`g_sink` is only its alias). `cmd_rdend` closes through `rd_end`, which clears the slot only after the close has returned.
- **R212-4 (forgetting a descriptor and going on):**
  - `cmd_rdforget` is removed.
  - After 4 passes with the redirection still active, `run_builtin` calls `cmd_rdfail` (reports what is held, no file call) and then `proc_fatal("omvs: the redirection target could not be released; the shell ends.")`.
  - This is the existing fatal path for a child the shell cannot end: authorization cleared by `auth_end` (no child exists: the child check came first), `g_proc_fatal`, so `fs_close`'s window never opens, then "LOGOFF now".
  - The state is kept, not forgotten.
- **R212-5 (an `fstat` failure counted as closed):**
  - `op_isopen` uses `isatty(fd)`. libose answers it from its own table (`ofile(fd)`) without the path lookup that `fstat` makes.
  - The answer is classified by `rd_tty_held` (new, pure): `ENOTTY` held (1), `EBADF` not held (0), anything else unknown (-1).
  - `rd_abort` closes again and counts as not closed any descriptor that is not proven closed, so an unknown answer keeps the redirection active and ends in R212-4's fatal path.
- **Host tests:**
  - `test_omvsredir.c` `test_abend` runs the shell's whole redirection (`rd_open`, three writes, `rd_end`) for `>>` and `>`:
    - with an ABEND at every file call, before the call's effect and after it (an open that created or truncated a file but returned and allocated no descriptor; a write that wrote; a close that closed; an unlink that removed);
    - with and without a second ABEND in the cleanup's first close;
    - checking the shell's test `rd_active`, that nothing is open afterwards, and where the old content is.
  - It also covers the reviewer's two named cases: the backup's open creates `/f.ose0` and does not return (reported, target unchanged); the truncate-open truncates and does not return (stage `REWRITE`, old content in the reported backup).
  - `test_unknown`: an unknown `isopen` keeps the redirection active through 4 passes, and it ends once the answer is known.
  - `rd_tty_held` cases.
  - Mutation checks, made and reverted:
    - `active` not set in `rd_open`: SUMMARY 263 287;
    - `rd_end` forgetting the target before its close: SUMMARY 714 4.
  - `test_omvscmd.py`: `test_abend_cleanup` rewritten (gate, `rd_end`, fatal end before `auth_end`, no `cmd_rdforget`); new `test_isopen_without_path_lookup`, which also checks that libose's `isatty` makes no `lookup(` call.
- **Docs:** design note §7 step 6; the `docs/compatibility.md` "After an ABEND" row (now including the fatal end).
- **Commands run and results:**
  - `python -m unittest discover -s tests/host`: RC 0, 523 tests OK, 13 skipped. `test_omvsredir` SUMMARY 730 0; `test_omvsenv` 531 0.
  - `sh tests/guest/omvs/build.sh`: RC 0, `wall.log` empty. OMVS `8bfed6c0…`, OMVST `d4153f6f…`, OSELOAD.xmit `5e992344…`; CAT and OSEUTIL.xmit unchanged.
  - Guest (volume `ose-g212-a`, OSE-212 lease, baseline `h009-base-20261127t165549z-1614`, run one after another): redir `20261216T053542Z-11898` **driver rc 0, 24/24**, 1033 s.
  - Regressions:

    | Suite | Run | Result |
    |---|---|---|
    | OSE-101 omvs | `20261216T055505Z-12050` | rc 0 |
    | OSE-203 process | `20261216T060748Z-12204` | rc 0 |
    | OSE-204 ipc | `20261216T062031Z-12358` | rc 1 (see below) |
    | OSE-204 ipc rerun | `20261216T095156Z-13373` | **rc 0, 31/31, 760 s** |
    | OSE-208 tty | `20261216T084327Z-12512` | rc 0 |
    | OSE-209 pipe | `20261216T085227Z-12666` | rc 0 |
    | OSE-210 full screen | `20261216T090802Z-12820` | rc 0 |
    | OSE-211 utilities | `20261216T092721Z-12989` | rc 0 |
    | M1 | `20261216T094100Z-13143` | rc 0 (both phases) |

  - The first IPC run: session A lost its `[_echo C018]` marker (45 s timeout) after five passing cases, and its later cases were MISSING; session H passed. The run took 8576 s against about 850 s normally. Windows logged Modern Standby events (Kernel-Power 506/507) at 07:39 and 09:24 local (06:39 and 08:24 UTC), inside the run; the human reported being offline then. Likely cause: the host sleeping (inferred, not proven). Not counted as a pass.
  - `python scripts/check_repo.py` OK; `git diff --check` clean.
- **Authorized surface changed (for the privileged-code review):**
  - `rd_end` replaces `cmd_rdend`'s direct `close`.
  - `op_isopen` now calls `isatty` (local table, no UFSD call).
  - The fatal end after 4 passes (`cmd_rdfail`, `proc_fatal`) replaces `cmd_rdforget`.
  - No new SVC, no APF change.
- **Tests not run and why:** no guest test can ABEND inside the UFSD client mid-redirection; the ABEND paths and the fatal end are covered by the host seam and source tests only.
- **Known limits:**
  - An ABEND inside libose's `open` after it has filled its table entry but before it returns leaves a descriptor the shell never learned. It is closed when the UFSD session ends; the window has no other opener.
  - An ABEND in the backup's open may leave an empty `f.oseN`; it is reported, not removed.
- **Next action:** independent high review r3 of `192bfbd..HEAD` (privileged code). The human owns the merge.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Independent review r3 — 2026-12-17

Range `192bfbd..9bb7cca` on `review/OSE-212-r3`; independent high-tier design, code and privileged-window review. **Changes requested; phase 2 is not VERIFIED.** R212-1 and R212-3..5 from r2 are closed for descriptors returned to and recorded by `RD_STATE`. R212-2 remains closed.

1. **R212-6 (P2, privileged), `src/libose/osefs.c:349-355`, `src/omvs/omvsredir.c:75-81, 209-230`, `src/omvs/omvs.c:546-552` — an unlearned open descriptor can survive cleanup while the shell continues.** `open` assigns `g_files[i].fp` before it returns the fd. If it ABENDs after that assignment, `rd_openslot` never records the fd. The new `active` flag correctly invokes `rd_abort`, but with no recorded fd `nchk` is zero, so `rd_abort` sets `active=0` and `run_builtin` skips the fatal path. The file layer retains an open descriptor until its session ends. This contradicts decision S's fail-closed condition. The host seam explicitly deletes the descriptor for an open ABEND after effect (`test_omvsredir.c:189-194`), so the 730 checks do not cover this case. Track an in-progress open and end fatally when its descriptor cannot be accounted for, or provide an equivalent table-level reconciliation; test the after-registration case. The backup open's possibly empty `.oseN` should continue to be reported without deletion because ownership is unproven.

The other requested checks pass by source inspection: `rd_active` is set before the first file call and remains set through `rd_end`'s close; `cmd_rdactive` returns it unchanged. The four-pass cleanup is bounded and `proc_fatal` precedes ordinary `auth_end`, retaining state when a recorded descriptor is not proven closed. `isatty` consults libose's local table without a path lookup; `ENOTTY` means held, `EBADF` closed, and all other answers keep cleanup active. Stage `REWRITE` reports the backup as the old content; stage `BACKUP` leaves the target untouched and removes its owned backup; stage `NONE` after an interrupted backup open reports an existing name without deleting it. Four passes followed by fatal end are acceptable under S once the unlearned descriptor is also handled. The message in the no-recorded-descriptor fatal case currently says `1 of 0 descriptors`; that wording can be corrected with R212-6.

Evidence inspected in the author worktree: redirection `20261216T053542Z-11898` driver RC 0, 24/24; OSE-101/203/208/209/210/211 and M1 summaries driver RC 0; OSE-204 first run `20261216T062031Z-12358` driver RC 1, 12/31, followed by rerun `20261216T095156Z-13373` driver RC 0, 31/31. Host standby is a plausible explanation for the first IPC run, not proven and not counted as a pass. Reviewer's `python -m unittest tests.host.test_omvscmd`: RC 0, 25 tests, 1 skipped (outside sandbox; sandbox attempt RC 1 from WinError 623). `python scripts/check_repo.py`: RC 0. `git diff --check 192bfbd..9bb7cca`: RC 0. A reviewer full-host attempt was interrupted after prolonged progress, RC 1; no full-host pass is claimed. No fresh guest run, lease, source edit, merge or push.

### Rework r3 — 2026-12-17 (coordinator)
Review `review/OSE-212-r3` (`401f7b3`) fast-forwarded into the task branch. R212-6 is fixed within decision S as accepted; no decision was revised.
- **R212-6 (an open that did not return left a descriptor nobody recorded, and the cleanup could end the redirection):**
  - `RD_STATE.opening` (`src/omvs/omvsredir.{c,h}`) is set by `rd_openslot` before `o->open` and cleared only after the open has returned and its result is in the slot. Every open of `rd_open` goes through `rd_openslot`.
  - While `opening` is set, `rd_abort` still closes and checks every recorded descriptor and handles the backup by stage, but it counts the interrupted open as one descriptor not proven closed and never clears `opening`. So the redirection stays active through the 4 passes and `run_builtin` ends the shell through `cmd_rdfail` and `proc_fatal`, as for any descriptor it cannot account for.
  - No table scan replaces the unknown descriptor: an ABEND inside `ufs_fopen` may leave a UFSD handle that no table shows, so only the shell's end (which ends the UFSD session) releases it. This makes every ABEND inside an open fatal, also one before the open had any effect; the shell cannot tell those apart.
  - The backup open's possibly empty `f.oseN` is still reported and not removed (stage `NONE`); stage `REWRITE` still reports the old content in the backup.
  - Report wording: `rd_abort` keeps `nleft` (recorded descriptors not proven closed at the last check, -1 if never checked). `cmd_rdfail` reports `n of m descriptors are still open` only for recorded ones, and `omvs: f: an open was interrupted by the ABEND; its descriptor is not known` for the interrupted open, or `the cleanup after the ABEND did not complete` if neither applies. The `1 of 0 descriptors` wording is gone.
- **Host tests:**
  - `test_omvsredir.c`: the fake's open now ABENDs in three ways: before its effect; after it with the descriptor in the table and not returned (the reviewer's case, as libose `open` fills `g_files[i]` before it returns); after it with no descriptor (an ABEND inside UFSD). The lifecycle (`life`) runs all three with and without a second ABEND in the cleanup. After an ABEND in an open it requires the redirection to stay active through 4 passes, every recorded descriptor closed, only the unlearned one left in the table (or none), and the old content's place reported; after any other ABEND, as before, the redirection ends with nothing open.
  - Named cases: the backup open (`/f.ose0` reported and kept, shell must end); the truncate-open (stage `REWRITE`, old content in the reported backup, shell must end); the target's `>` open with its descriptor in the table and nothing recorded (`nchk` 0): `rd_abort` returns 1 on every pass. An open that fails and returns is not marked interrupted.
  - Mutation checks, made and reverted (restoration verified with `cmp`): no extra count for `opening` in `rd_abort`: SUMMARY 1016 33; `opening` never set: SUMMARY 1016 33.
  - `test_omvscmd.py`: new `test_interrupted_open_is_fatal` (order of `opening` around `o->open`, `rd_abort` never clears it and counts it before ending, the new report, no `nchk ? nchk : 1`, and libose `open` filling its entry before it returns).
- **Docs:** design note §7 step 6; the `docs/compatibility.md` "After an ABEND" row.
- **Commands run and results:**
  - `python -m unittest discover -s tests/host`: RC 0, 524 tests OK, 13 skipped. `test_omvsredir` SUMMARY 1049 0; `tests.host.test_omvscmd` 26 OK.
  - `sh tests/guest/omvs/build.sh`: RC 0, `wall.log` empty. OMVS `08d8ee35…`, OMVST `a41b19f2…`, OSELOAD.xmit `e9891861…`; CAT `a866f793…` and OSEUTIL.xmit `8be90b59…` unchanged.
  - Guest (volume `ose-g212-a`, OSE-212 lease, baseline `h009-base-20261127t165549z-1614`, run one after another), all driver rc 0 with no false or missing check:

    | Suite | Run | Result |
    |---|---|---|
    | OSE-212 redir | `20261217T143907Z-18171` | **rc 0, 24/24**, 1172 s |
    | OSE-101 omvs | `20261217T145840Z-18527` | rc 0 |
    | OSE-203 process | `20261217T151202Z-18822` | rc 0 |
    | OSE-204 ipc | `20261217T152514Z-19082` | rc 0, 851 s |
    | OSE-208 tty | `20261217T153925Z-19350` | rc 0 |
    | OSE-209 pipe | `20261217T154827Z-19579` | rc 0 |
    | OSE-210 full screen | `20261217T160359Z-19859` | rc 0 |
    | OSE-211 utilities | `20261217T162320Z-20172` | rc 0 |
    | M1 | `20261217T163702Z-20436` | rc 0 (both phases) |

  - `python scripts/check_repo.py` OK; `git diff --check` clean.
- **Authorized surface changed (for the privileged-code review):** `rd_openslot` marks the open in progress; `rd_abort` keeps such a redirection active, which leads to the existing fatal end; `cmd_rdfail`'s report (no file call). No new SVC, no APF change, libose and UFSD unchanged.
- **Tests not run and why:** no guest test can ABEND inside libose's `open` mid-redirection; the paths are covered by the host seam and source tests only.
- **Known limits:** every ABEND inside an open now ends the shell, also one that had no effect; an empty `f.oseN` left by an interrupted backup open is reported, not removed.
- **Next action:** independent high review r4 of `401f7b3..HEAD` (privileged code). The human owns the merge.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Independent review r4 — 2026-12-17

Range `401f7b3..bf31b13` on `review/OSE-212-r4`; independent high-tier review including privileged code. **VERIFIED; R212-6 is closed and phase 2 has independent high review.** `rd_openslot` sets `opening` before every `o->open` and clears it only after storing the returned descriptor or failure in its slot. An ABEND during the call, including after libose registers a descriptor but before returning it, leaves `opening` set. `rd_abort` closes and checks every recorded descriptor, never clears `opening`, counts it before deciding whether `active` may clear, and therefore keeps `cmd_rdactive()` true. The unchanged four-pass loop reaches `cmd_rdfail` and `proc_fatal` before ordinary `auth_end`; the shell does not continue with an unaccounted handle. `rdfail_say` distinguishes recorded descriptors still unproven from the interrupted open and makes no file-layer call. No new SVC, APF rule, or window entrant was introduced.

The conservative cost is accepted under decision S: an ABEND during `open` ends the shell even when that open had no effect, because the shell cannot prove whether libose or UFSD acquired a handle. The stage report still names the backup holding old content after an interrupted rewrite, and an existing possibly empty `.oseN` from an interrupted backup open is reported without deletion. The host seam covers before-effect, after-effect with an unreturned table descriptor, and after-effect without a table descriptor; the targeted test was run independently. A guest mid-open ABEND was not injected.

Reviewer's commands: `python -m unittest tests.host.test_omvscmd` RC 0, 26 tests OK, 1 skipped (outside sandbox to start the Windows C compiler); `python scripts/check_repo.py` RC 0; `git diff --check 401f7b3..bf31b13` RC 0. Saved author evidence inspected: redirection `20261217T143907Z-18171` driver RC 0, 24/24; OSE-101/203/204/208/209/210/211 and M1 summaries all RC 0. Author's full-host 524 OK/13 skipped and cc370 build are recorded above, not rerun by this reviewer. No fresh guest run, lease, source edit, merge or push.
