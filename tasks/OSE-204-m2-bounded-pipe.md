# OSE-204 — M2 bounded pipe between two concurrent programs: EOF, backpressure and ABEND cleanup
Status: MERGED (2026-12-11 at the human's instruction; phase 2 VERIFIED review r6; R204-10..12 closed. Phase 2 implemented and guest suite passed; phase 1 VERIFIED r4. 2026-12-10: phase 1 design note written. Was BACKLOG 2026-12-05: after OSE-203 phase 1 is VERIFIED and approved)
Milestone: M2
Dependencies: OSE-203 (design VERIFIED and approved; prototype for the guest tests); OSE-202 (EXP-004 cleanup results)
Owner: coordinator
Risk: high (shared storage and synchronization between tasks of the authorized shell's address space)
Model tier: high
Reviewer tier: high (independent) and human
Budget: local-only
Branch: task/OSE-204-m2-bounded-pipe
Guest resources: lease required; disposable volumes restored from `h009-base-20261127t165549z-1614`
Baseline commit: `c76f964` (main, OSE-203 phase 2 merged)

## Goal and non-goals
Goal: the spec §5 M2 items "two concurrent compiled programs transfer data through bounded pipe; EOF/backpressure/ABEND cleanup", single-user lab only, built on OSE-203's process table and descriptor inheritance.
- **Design first** (a section of OSE-203's design note or its own note, reviewed before code): buffer location and size limit, ownership, serialization (`WAIT`/`POST`, `ENQ`, or compare-and-swap, with pinned-source citations), descriptor semantics (`pipe`, `read`, `write`, `close`), EOF when every writer closes, blocking when full or empty, `EPIPE` when every reader closes, and what happens to the pipe and the peer when either end ABENDs or is DETACHed.
- **Prototype** in `src/ipc/` and libose's descriptor layer; `pipe()` leaves the `ENOSYS` stub list (`src/libose/osestub.c`) only when its tests pass.
- **Measurements** for OSE-205: storage per pipe, throughput for a fixed transfer, and cleanup results.

Non-goals: named pipes, `select`/`poll`, signals (`SIGPIPE` is reported as `EPIPE` only), shell pipelines and redirection (M4), anything between address spaces.

## Inputs and primary references
- Spec §3.1, §5; ADR 0009; OSE-203 design and ADR; OSE-201/202 findings (EXP-003 shared storage, EXP-004 cleanup).
- `src/libose/` descriptor table and `osestub.c`; `docs/compatibility.md` rows for `pipe`, `dup`, `dup2`.
- Pinned maclib370 `WAIT`, `POST`, `ENQ`/`DEQ`, `ESTAE`; libc370 `fcde4e88` lock support.

## Allowed files / interfaces
`src/ipc/`, `src/libose/` (descriptor layer and stubs), the OSE-203 process files only where the reviewed design requires, guest tests under `tests/guest/ipc/`, host tests, `docs/compatibility.md` rows, the design note, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`.

## Reuse check
Full evaluation at design time (a synchronization algorithm and buffer format beyond a trivial helper): R0 OSE and the pinned platform (libc370 lock, MVP packages), public ring-buffer implementations that compile with cc370; register rows.

**Full evaluation (2026-12-11, rework r1, R204-3):** design note §7; register section "Bounded pipe ring" in `docs/research/reuse-candidates.md`.
- **R0, selected:** libc370 `__cas` with the `WAIT`/`POST` macros.
- **R0, rejected:** libc370 `lock()`, an ENQ that is not needed.
- **R0, not suitable:** MVP packages; none provides an in-address-space pipe.
- **R1:** none in the 58 mvslovers repositories. `rohr370` (concept stage) is deferred.
- **R2/R3, rejected at desk review** from each project's primary source, not pinned:
  - PortAudio `pa_ringbuffer`: no S/370 barrier branch, and exported names not unique in 8 characters.
  - Concurrency Kit `ck_ring`: no S/370 `ck_pr` port.
  - JACK2 ringbuffer: LGPL, and its fences are silently empty on other compilers.
  - Linux kfifo: GPL and bound to kernel headers.
  - FreeRTOS stream buffer: needs the FreeRTOS kernel.
- **R4:** an OSE ring, proposed.
- No candidate survived desk review, so there is no compile probe.

## Acceptance tests (commands and expected outcomes)
1. Guest: a writer and a reader, compiled with the pinned toolchain and spawned through OSE-203, transfer a fixed binary stream of at least 10× the pipe's limit; the reader's sha256 equals the writer's.
2. Backpressure: the writer blocks when the pipe is full and resumes; the guest test shows the writer waited (not spun) by its recorded wait count or CPU time.
3. EOF: when the writer closes, the reader gets 0 after the last byte. `EPIPE`: a write after every reader closed fails with `EPIPE`.
4. ABEND: the writer ABENDs mid-stream → the reader gets EOF (or a stated error) and does not hang; the reader ABENDs → the writer gets `EPIPE`; afterwards the pipe's storage and any ENQ are released (EXP-004 method).
5. OSE-105 M1 suites and OSE-203 tests still pass; `check_repo` RC 0; `git diff --check`; host suite.

## Escalation triggers
- A design that needs storage or serialization outside the shell's address space, or authorized code: human approval first.
- A reader or writer that can hang forever after its peer's ABEND, with no supported fix: stop and report.
- Two failed reviews: escalate to the human.

## Human decision (phase 1 proposals)
On 2026-12-11 the human approved the four proposals of the phase 1 design note:
1. Ring size 4096 bytes.
2. A shell limit of 4 pipes.
3. A test-build `_pipe` built-in instead of pipeline syntax (pipeline syntax stays M4).
4. A reader whose writer ABENDs gets EOF; the ABEND shows only in the writer's wait status.

This does not approve phase 2. Phase 2 still needs the independent review of phase 1 and the human's approval.

## Handoff
- **Rework r5 (2026-12-11, coordinator; review request r6).** Reworks review r5 (`252de50`). Range `252de50..` this commit.
  - **R204-10 (interrupted close):**
    - Two flag bits, `WDONE` X'08' and `RDONE` X'10', are set only after an end's close has woken its peer (`osp_close`). An end closed without its DONE bit is a close interrupted between flag and wake.
    - `osp_finish` completes such an end: wake, then DONE; nothing for an open or DONE end. libose's `close()` is now explicitly flag, (test seam), `osp_finish`. `pr_thread`'s cleanup sets the flag if needed and calls `osp_finish`, so the case is completed on the child's own task and `pclose` stays 1.
    - The reap wakes the peer when `pclose` is not 1 **or** the end lacks DONE, and only if the peer end is held by a child whose slot is RUNNING and whose end ECB is not posted (`reap_alive`): an ended child, also one ended in WAIT by an asynchronous ABEND, is never posted. The reap's `POST` itself runs inside `try()` (`reap_post`), counted in `_pstatus` PS6 `RPA=`.
    - Test seam: `opfd_seam`, compiled only with `-DOSE_PFD_SEAM`, which only PIPEW/PIPER and the host test use (source rule: not in OMVS or OMVST). PIPEW/PIPER `cseam=K`: ABEND U3909 inside `close()` after the flag, before the wake.
    - Host: 122 checks, 0 FAIL, including both libose seams (longjmp standing for the caught ABEND), `osp_finish`, the reap with an undone end and with an ended peer. Mutations each caught: the old reap rule (2 FAIL), no live-peer check (1), no DONE bit (3), `osp_finish` never waking (6).
    - Guest run `20261211T152912Z-1141`: `a_close_seam_w` PIPEW U3909 at 8000 bytes, PIPER EOF at exactly 8000 (pattern sha256), PIPEW `PCL=1`; `a_close_seam_r` PIPER U3909 after 4700 bytes, PIPEW `EPIPE` (errno 32); `PCF` unchanged; `RPA=0` for the session; TOTALK unchanged after both.
  - **R204-11:** `kept(before, after)` requires FREEK **and** TOTALK at least as before; `a_own_return` and `a_own_exit` use it. Host regression: a 4 KiB TOTALK loss with the largest block intact fails.
  - **R204-12:** `hp1_result` requires the wait bit, the same ECB after the DETACH with RCLOSED and FORCED set, `POST TRY=202000` of that ECB, `CLOSE RC=0 LIVE=0` and a live shell; the check is renamed `h_hp1_s202`. Host regression: a successful POST, another ABEND, no wait bit, no FORCED, another ECB, a live pipe, a missing close line or an ended shell each fail. Run `20261211T152912Z-1141`: true (flags now `16`, RDONE included).
  - **Driver fixes found on the way** (no product change): run `20261211T145733Z-961` and `20261211T151159Z-661` lost the ENQ case's GRT lines (a child's lines come with the next input, before the shell's `[_echo]` reply; `flush` now starts at its input line, and `enq_case` also reads every screen since its `_pipe`), and `20261211T151159Z-661` sent `exit` into a `***` page (`clear_more` before every exit). Both runs had R204-10..12 true.
  - **Design note:** §1 flags, §4 completed closes, the live-peer and `try()` rules for the reap (replacing "only DETACH ends a task in WAIT"), the close seam, §8 rows for R204-10..12.
  - **Checks:** `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK; `python scripts/check_repo.py` RC 0; `git diff --check` RC 0; `sh tests/guest/omvs/build.sh` RC 0, no warnings. Guest `sh tests/guest/ipc/run.sh` run `20261211T152912Z-1141` ok=True, RC 0. Acceptance 5 after the change: M1 `OSE_TASK=OSE-204 sh tests/guest/m1/run.sh` run `20261211T154333Z-802` phase 1 and phase 2 ok, RC 0; OSE-203 `OSE_TASK=OSE-204 sh tests/guest/process/run.sh` run `20261211T155416Z-1019` ok=True, RC 0.
- **Phase 2 (2026-12-11, coordinator; review request r5).** Range `e934af2..` this commit. Approved by review r4 under the user's instruction.
  - **Code, as the design note §2–§5:**
    - `src/ipc/osepipe.[ch]`: the 4144-byte object (48-byte header, 4096-byte ring; layout pinned by compile-time checks), the CS/WAIT/POST protocol through an ops table, the word-3 descriptor map, and the shell's pipe table (`spt_*`, limit 4). `src/ipc/osepipw.c`: the MVS ops (`__cas`, `WAIT ECB=`, `POST`).
    - `src/libose/osepfd.[ch]`: libose's pipe descriptors, the `atexit` terminator with the registration latch (R204-6), import of inherited ends for fds 0–2. `osefs.c`: `pipe()` and pipe dispatch in `read`, `write`, `close`, `isatty`, `lseek` (`ESPIPE`), `fstat` (`S_IFIFO`); `pipe` left the stub list.
    - `src/process/`: `ose_spawn` takes pipe-end handles in `fds[0]`/`fds[1]` and passes the map as word 3; `pr_thread`'s second `try()` records `pclose`/`pclose_code`; the reap fallback with the R204-5 wake; `FORCED` before `ose_end_all`'s first DETACH; status fields (`_pstatus` PS5/PS6).
  - **Outside the card's allowed files (for the reviewer):** `src/omvs/omvs.c` and `omvsreg.c` (test-build only: `_pipe`, `_pipehook`, `_testlock`, `_hp1`, `OMVST PCLOSE` lines, PS5/PS6, `/bin/pipew` and `/bin/piper`; `quoted()` also accepts `'`, because s3270 `String()` breaks on embedded `"`), `tests/guest/omvs/build.sh` (builds PIPEW/PIPER and adds `src/ipc` to the shell), and the OSE-203 driver `tests/guest/process/process_guest.py`: its `pstatus()` matched an earlier `_pstatus` still on screen once PS5/PS6 moved the paging (run `20261211T131806Z-569`, `q_calibration`/`q_hc4_differs` False on stale values; the real values on the next screens were correct), and its attention step sent `wait` into a `***` page (run `20261211T133301Z-1188`). Now anchored on the last `_pstatus` input line, with no extra command (an extra mark delayed it past a 6 s child), and `***` cleared before `wait`. No product change.
  - **Guest, leased disposable volumes restored from `h009-base-20261127t165549z-1614`:**
    - `sh tests/guest/ipc/run.sh` (volume `ose-g204-a`): run `20261211T125421Z-1940` **ok=True**, driver RC 0, every required check True. Earlier runs `20261211T120953Z-1255`, `20261211T121725Z-628`, `20261211T122352Z-83` and `20261211T124022Z-1947` failed on driver defects (quoting, page anchors, `re.M`, the exit path, the abnormal-case count, the self test's capture), each fixed in the driver; no product failure was found.
    - Acceptance 1: 64 KiB (16× the ring), sha256 equal on both sides. Throughput measured 0.62–1.11 MiB/s across runs (STCK, 64 KiB).
    - Acceptance 2: with the reader asleep 5 s the writer WAITed 3 times; the address space's CPU (ASCBEJST) grew 9821 µs over the sleep (bound 1 s).
    - Acceptance 3: EOF after 65536 bytes; `EPIPE` (errno 32) after the reader closed; in-program `pipe()`: data, EOF, `EPIPE`, `fstat` `S_IFIFO` size 4096, `lseek` `ESPIPE`.
    - Acceptance 4: writer U0204 at 20000 bytes → reader EOF at 20000; reader U0204 → writer `EPIPE`; `_endall` with both blocked → S13E, both reaped; the four U3908 seams (R204-1/R204-5) → `PCL=0 PCC=000F44`, the peer's EOF/`EPIPE`, `PCF=4`. After every case live pipes 0 and pipe bytes 0. Free subpool 0 (TOTALK) unchanged after every case but the forced one: 524 KiB lower after `_endall` of two children (bound 280 KiB per abnormal end, EXP-004), largest block 872 KiB lower. ENQ: `testlock` on each child's `grtexit` 0 during and after, for normal, ABEND and failed-cleanup cases.
    - R204-4: a `pipe()` left open at return and at `exit(3)`: FREEK and TOTALK unchanged. A caught ABEND with and without an open `pipe()`: 0 KiB difference (one run).
    - **H-P1 observed:** a POST of the DETACHed reader's ECB (wait bit still set, flags `6`) ended in ABEND S202, caught (`TRY=202000`); the shell continued. Same in four runs. Design note §4 updated.
    - JSCBAUTH clear at READY; shutdown clean.
  - **Acceptance 5:** M1 `OSE_TASK=OSE-204 sh tests/guest/m1/run.sh` run `20261211T130751Z-343` phase 1 and phase 2 ok, RC 0. OSE-203 `OSE_TASK=OSE-204 sh tests/guest/process/run.sh` run `20261211T134829Z-1238` ok=True, RC 0 (the recorded `p_abend_outside` DEVIATION unchanged).
  - **Host:** `test_osepipe` 106 checks 0 FAIL (stub WAIT/POST, CS interleavings, registration failure; mutations of the re-check, the R204-5 wake and the latch each caught). `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 404 tests OK. `python scripts/check_repo.py` RC 0; `git diff --check` RC 0. Build `sh tests/guest/omvs/build.sh` with no warnings.
  - **Not done:** pipeline syntax (M4, human decision 3); the storage budget is OSE-205's.
  - **Next:** independent high review of phase 2, then the human.
- **Rework r2 (2026-12-11, coordinator; review request r3).** After review r2's escalation (the second failed phase-1 review), the human chose on 2026-12-11 to continue with rework r2. Range `26c553a..` this commit: documents only.
  - **R204-5 (wake after the flag):** design note §4.
    - With `pclose` 0, the reap closes every inherited end still open and then wakes its peer **whether or not the end was already closed**. That covers a failure after the flag was set and before the wake.
    - A spurious wake is absorbed by §2's re-check, and the peer is alive or normally ended, so the POST cannot meet a stale waiter.
    - The guest test now injects U3908 at both seams (before the flag; after the flag, before the wake) for both ends, four cases. The host tests cover the reap rule.
  - **R204-6 (atexit ENQ):**
    - Pinned libc370 `atexit` locks `grtexit` through `lock`, which is an ENQ (`src/stdlib/atexit.c:14, 21`; `src/mvs/lock/@@lk.c:12-22`), and libc370's exit processing takes no lock. The note now states this ENQ/DEQ pair (one per registration attempt, normally one per child; corrected in rework r3, R204-9), and the no-ENQ source rule covers direct use only.
    - Guest check by the EXP-004 oracle: the shell's `testlock()` on each child's reported `grtexit` reads 0 while the child runs and after its reap.
    - Registration happens once, before any pipe end is entered or allocated, and the latch is set only on return 0. On failure `pipe()` returns `ENOMEM` with nothing allocated, and the inherited ends are not taken; `pr_thread` and the reap still close them.
  - **R204-7 (URLs):** exact file URLs in §7 and in the register rows, each marked "not pinned: rejected at desk review".
  - **Tests:** none run (documents only). `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
- **Rework r1 (2026-12-11, coordinator; review request r2).** Range `7e2965a..` this commit: documents only.
  - **R204-1 (cleanup ABEND):** design note §4.
    - `pr_thread` records the result of its close in the slot (`pclose`, `pclose_code`).
    - Every reap closes every inherited end still open, idempotently: only the call that sets the closed flag wakes the peer. The peer is then alive or ended, so the shell's POST never meets a stale waiter.
    - `_pipe` reaps each child as it ends, so the fallback is not left waiting for a reap.
    - New guest fault-injection test: hook U3908 in `pr_thread`'s close, for both the writer and the reader. It requires `pclose` 0, the peer's EOF or `EPIPE`, `PCF=1` and live pipes 0.
  - **R204-2 (layout):** `rpid` and `wpid` added. The header is 8 + 10 × 4 = 48 bytes and the object 4144 bytes. A host test and a cc370 compile-time check pin the layout.
  - **R204-3 (reuse):** full evaluation in §7 and the "Reuse check" section above; nine register rows.
  - **R204-4 (child-local pipes):**
    - A libose `atexit` terminator closes every pipe end in the child's table at `exit` or return, and frees a `pipe()` object whose ends are then closed.
    - After a caught ABEND the object stays in the abandoned heap. The note no longer claims that it adds no residue; phase 2 measures the difference.
    - Tests: return and `exit(3)` with a `pipe()` open (`FREEK` unchanged), and a caught ABEND with and without one (difference reported).
  - **Tests:** none run (documents only). `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
- **Phase 1 (2026-12-10, coordinator; review request r1).** Range `c76f964..` this commit: documents only.
  - **Design note:** `docs/research/2026-12-10-bounded-pipe-design.md`.
    - One 4144-byte object per pipe, with one reader end and one writer end, serialized by CS (libc370 `__cas`) and WAIT/POST. No ENQ, no authorized code, nothing outside the address space, so no escalation trigger applies.
    - Each side waits only on its own ECB. The protocol is clear, then re-check, then WAIT, and the GC28-0683-3 "one WAIT per ECB" rule holds by construction.
    - On every end of a child, `pr_thread` closes the child's pipe ends after `try()`, inside a second `try()`. For a child ended by S13E, the shell closes its ends after DETACH RC 0.
    - Children find their pipe ends through a third parameter-list word holding a descriptor map; existing commands are unaffected. `pipe()` is implemented in libose.
  - **Hypothesis H-P1:** the manual does not say what POST does to an ECB whose waiting task was DETACHed. The design avoids that POST (`FORCED` is set before `ose_end_all`'s first DETACH, and only `ose_end_all` DETACHes a live child), and phase 2 measures it once.
  - **Proposals** for the human and the reviewer: ring size 4096, shell limit 4 pipes, a test-build `_pipe` built-in instead of pipeline syntax (M4), EOF (not an error) for a reader whose writer ABENDed.
  - **Tests:** none run; phase 1 is documents only. `python scripts/check_repo.py` RC 0; `git diff --check` RC 0.
  - **Next:** independent high review of phase 1, then the human's approval before any code.

## Independent review and gate result

### Review r1 — 2026-12-11 (`review/OSE-204-r1`)

Reviewed `c76f964..84bf0e5` at the high tier. **Changes requested; phase 2 remains closed.** The one-reader/one-writer counter model, clear/re-check/WAIT sequence, third parameter-list word and normal EOF/EPIPE behavior are consistent with the pinned sources, but the cleanup contract and reuse record are not yet complete enough to implement.

- **R204-1 (P1/high), `docs/research/2026-12-10-bounded-pipe-design.md:14,81,86-91,124-136`: a caught ABEND in the proposed second `try()` can leave the peer blocked forever.** The design says that `pr_thread` catches an ABEND while closing inherited pipe ends, but does not publish that failure or give the shell a fallback on ordinary reap. If the writer's cleanup fails before `WCLOSED` is set or its reader ECB is posted, the reader remains in WAIT; the symmetric reader failure strands the writer instead of producing `EPIPE`. Merely preventing the ABEND from escaping `pr_thread` does not meet acceptance 4 or the card's no-hang escalation trigger. Record the cleanup result in the slot and make ordinary reap close every still-open inherited end idempotently (or specify another fail-closed fallback), with a fault-injection test that makes the first cleanup fail and proves the peer and storage still finish.
- **R204-2 (P2), `docs/research/2026-12-10-bounded-pipe-design.md:34` and this card's handoff line 57: the proposed object size does not match the listed layout.** The table contains an 8-byte eye plus eight 4-byte words, a 40-byte header; with a 4096-byte ring that is 4136 bytes, not 48/4144. Add the omitted fields/padding to the format or correct every size and the OSE-205 measurement premise, then pin the layout with a compile-time or host assertion.
- **R204-3 (P2), `docs/research/2026-12-10-bounded-pipe-design.md:116-120`, `docs/research/reuse-candidates.md`: the card's required ADR-0012 full evaluation was not completed.** The note reduces public SPSC rings to “textbook code” without naming the places or serious candidates searched, source/version/licence evidence, target-fit decision or compile evidence, and the append-only candidate register has no pipe/ring entry. “None is among the pins” covers only R0/R1, not the card's explicit public-candidate search. Complete the full evaluation and add the required register rows before selecting R4.
- **R204-4 (P2), `docs/research/2026-12-10-bounded-pipe-design.md:67,75,79-84,101,137`: child-local `pipe()` objects have no process-end cleanup path.** `pr_thread` can close only the inherited slot descriptor map; a pipe created later inside the child's private libose table is not in that map. The design frees such an object only when the program explicitly closes both ends, while its sole test does so, yet the summary promises cleanup on every child end and line 101 says pipes add nothing to abnormal-end residue. Specify normal termination cleanup (for example a registered libose terminator), state the unavoidable caught-ABEND behavior against OSE-203's measured residue, and test return/exit with unclosed local ends; do not claim zero additional residue unless an ABEND path can actually reclaim it.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check c76f964..84bf0e5` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 391 tests OK; changed-file password-value scan found 0 values. The WAIT/POST and parameter-list claims were checked against pinned libc370 `fcde4e88`, maclib370 `e85286a7` and GC28-0683-3. No guest, lease, authorized execution, mutation, merge or push.

### Review r2 — 2026-12-11 (`review/OSE-204-r2`)

Focused review of `7e2965a..5f19c72` at the high tier. **Changes requested; phase 2 remains closed. This is the second failed phase-1 review and is escalated to the human under the card's explicit rule.** R204-2 is closed. R204-1's pre-close failure case and R204-4's normal-end/residue distinction are substantially addressed, and the public candidates' technical rejection reasons check out, but three implementation-contract gaps remain.

- **R204-5 (P1/high), `docs/research/2026-12-10-bounded-pipe-design.md:87,93-98,166,176`: the reap fallback still cannot recover a cleanup failure after the closed flag is set but before the peer is woken.** The new rule says only the call that changes `WCLOSED`/`RCLOSED` wakes and reap closes only an end “still open.” If `pr_thread` sets the flag and then ABENDs during or immediately before `wake`, `pclose` is 0 but reap observes an already-closed end and does nothing; the peer remains in WAIT. The proposed U3908 test injects only before `WCLOSED`, so it cannot expose this seam. On `pclose == 0`, reap must also complete or verify the peer wake even when the flag is already closed (safe under the design's own live-or-normally-ended peer argument), or the object needs a separate wake-completed state. Add symmetric post-flag/pre-wake fault tests.
- **R204-6 (P2), `docs/research/2026-12-10-bounded-pipe-design.md:89,114-122,139,164,179`: the proposed `atexit` terminator contradicts the no-ENQ design and has no registration-failure rule.** Pinned libc370 `src/stdlib/atexit.c` calls `lock(&grt->grtexit,0)` and `unlock`; pinned `src/mvs/lock/@@lk.c` implements that lock with ENQ. Therefore “no ENQ is taken,” the `src/ipc/`-only source rule and the assertion that libc370 `lock()` is not used are false once a pipe end registers the terminator indirectly. State the transient ENQ/DEQ, test that none remains after normal and abnormal paths using the EXP-004 oracle, and specify that a failed `atexit` registration makes `pipe()` roll back/fail (or provide another cleanup mechanism); do not set a registered latch after a nonzero return as current `osefs.c` does.
- **R204-7 (P3), `docs/research/2026-12-10-bounded-pipe-design.md:141-159` and `docs/research/reuse-candidates.md:57-71`: the full-evaluation records still omit the exact source URLs required by ADR 0012 item 3.** Candidate/project/path/default-branch names are enough to locate likely repositories, and this review confirmed the PortAudio, Concurrency Kit, JACK2, Linux and FreeRTOS technical claims against their current primary files, but the record itself does not identify those repositories unambiguously. Add exact repository/file URLs (and keep “not pinned: rejected at desk review” explicit) so the evaluation is reproducible. The substantive R204-3 search is otherwise closed.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 7e2965a..5f19c72` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 391 tests OK; changed-file password-value scan found 0 values. Upstream desk-review claims were independently checked against the named projects' current primary files. No guest, lease, authorized execution, mutation, merge or push.

### Review r3 — 2026-12-11 (`review/OSE-204-r3`)

Focused high review of `26c553a..7127fe2`. **Changes requested; phase 2 remains closed.** R204-5 is closed: on `pclose == 0`, reap now closes if necessary and performs an idempotent wake even for an already-closed end, and the four proposed seam tests cover both directions. The pinned libc370 sources support R204-6's transient-ENQ and failed-registration treatment, but its count wording needs one correction. The substantive candidate evaluation remains sound.

- **R204-8 (P3), `docs/research/2026-12-10-bounded-pipe-design.md:159-167` and `docs/research/reuse-candidates.md:63-69`: the records still do not provide an exact URL for every source they say was read.** PortAudio's second file, Concurrency Kit's second and third files, and the mvslovers second page use `…` abbreviations; the register repeats the file abbreviations. These strings are not usable URLs and do not close R204-7/ADR 0012 item 3. Spell out each URL in full (including the second organisation page), while retaining the explicit not-pinned/desk-rejected status.
- **R204-9 (P3), `docs/research/2026-12-10-bounded-pipe-design.md:90-96,128-130,157` and this card's handoff: the stated ENQ count contradicts the specified retry path.** A failed `atexit` call still enters and leaves libc370's `lock(&grt->grtexit, 0)`, and the design deliberately leaves the latch clear so the next pipe use retries. Therefore the design can issue more than one ENQ/DEQ pair for a child. Say one pair per registration attempt (normally one successful attempt), and keep the no-held-ENQ oracle; no protocol change is required.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 26c553a..7127fe2` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 391 tests OK (16 skipped); changed-file password-value scan found 0 values. Pinned libc370 `src/stdlib/atexit.c`, `src/mvs/lock/@@lk.c`, its lock-name helper and EXP-004's `testlock` oracle were checked. No guest, lease, authorized execution, mutation, merge or push.

### Handoff — rework r3, 2026-12-11

Reworks review r3 (`35f4c08`). Documents only; no tests run.

- **R204-8:** every source the evaluation says was read now has a full URL, with no ellipses: the second mvslovers page (`https://github.com/orgs/mvslovers/repositories?page=2`), PortAudio `pa_memorybarrier.h`, Concurrency Kit `ck_pr.h`, `LICENSE` and `src/ck_hp.c` (cited for its Apache-2.0 notice), in the design note §7 and the reuse register. Each stays "not pinned: rejected at desk review". The manual's cache filename in the note's pins is also spelled out.
- **R204-9:** the ENQ count is now one ENQ/DEQ pair per `atexit` registration attempt, normally one successful attempt per child; a failed attempt leaves the latch clear and the retry takes another pair. None is held after `atexit` returns. Corrected in the note §4, the ENQ test section, §7 R0, the register row and this card's rework r2 handoff. The no-held-ENQ oracle is unchanged; no protocol change.

Checks: `python scripts/check_repo.py`, `git diff --check`. Review r4 requested of `35f4c08..` this commit.

### Review r4 — 2026-12-11 (`review/OSE-204-r4`)

Focused high review of `35f4c08..2dbeadd`: **VERIFIED. Phase 1 has independent high review. Under the user's explicit instruction that phase 2 opens when r4 passes and the reviewer approves it, the reviewer approves phase 2 to proceed.** Human ownership of merges and releases, the lease rules and every card limit remain unchanged.

- **R204-8 closed:** every source named as read now has a complete URL in the design note and candidate register, including mvslovers page 2 and the additional PortAudio and Concurrency Kit files. The raw source URLs resolve to the cited files; the two GitHub HTML URLs not handled by the browser checker returned HTTP 200. The records retain the not-pinned/desk-rejected qualification required by ADR 0012.
- **R204-9 closed:** the design consistently states one libc370 ENQ/DEQ pair per `atexit` registration attempt, normally one successful attempt per child, with another pair on a retry after failure. This matches pinned `src/stdlib/atexit.c` and the latch/retry contract. The no-held-ENQ oracle remains appropriate.
- No other meaning changed. The range is documents only and contains exactly the five expected files.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 35f4c08..2dbeadd` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 391 tests OK (16 skipped); changed-line password-value scan found 0 values. No guest, lease, authorized execution, mutation, merge or push.

### Review r5 — 2026-12-11 (`review/OSE-204-r5`)

Independent high review of phase 2, `e934af2..aa60069`: **changes requested; phase 2 is not verified.** The ring protocol, inherited descriptor mapping, normal EOF/EPIPE paths, forced-end ordering, and the saved successful evidence are otherwise consistent with the reviewed design and pinned interfaces.

- **R204-10 (P1/high), `src/process/prspawn.c:254-255`, `src/libose/osepfd.c:127`, `src/ipc/osepipe.c:108-113`: an ABEND in an explicit inherited-end `close()` after the closed flag is set but before the peer is posted can still strand the peer.** `opfd_close()` uses the same flag-then-wake `osp_close()` sequence as process cleanup. If the program ABENDs at that seam, `do_call` catches it; `do_pclose()` then sees the flag already set and skips the wake, records `pclose=1`, and `spt_reap()` deliberately does no fallback wake for a successful cleanup. A reader or writer already in WAIT can therefore remain blocked, contrary to acceptance 4 and the card's no-hang rule. Preserve enough state to distinguish a completed explicit close from this partial close (or otherwise make the transition recoverable), and add symmetric fault tests at the libose-close seam. Unconditionally re-waking every already-closed end is not sufficient because the peer may already have ended and left a stale ECB.
- **R204-11 (P2), `tests/guest/ipc/ipc_guest.py:423-432`: the normal-return and `exit(3)` storage checks do not enforce the claimed TOTALK result.** Each pass criterion compares only tuple element 0 (FREEK/largest block), even though the handoff claims both FREEK and TOTALK unchanged and EXP-004 established that the largest block alone cannot distinguish release from loss/fragmentation. The saved run happened to record both values unchanged (`[6504,6852]` before and after), but a future 4144-byte leak can pass this oracle. Require the reviewed EXP-004 total-free condition as well and cover it in a host regression.
- **R204-12 (P2), `tests/guest/ipc/ipc_guest.py:459-477`: the H-P1 pass criterion does not require the observation that resolves H-P1.** It accepts any `OMVST HP1 POST` line and does not require `TRY=202000`, the expected end/flags and close state, or `shell_alive_after`. Thus POST success, a different ABEND, or a dead shell can still make `h_hp1_measured` true while the note and handoff continue to state S202 with continuation. Parse and require the stated outcome. The saved run itself does contain `TRY=202000`, flags 6, `RC=0 LIVE=0`, and a live shell, so this is an oracle gap rather than a contradiction in the recorded observation.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check e934af2..aa60069` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 404 tests OK (16 skipped); changed-added-line password-value scan found 0 values. Saved guest run `20261211T125421Z-1940` and its `result.json` were inspected; no guest rerun, lease, authorized execution, merge or push. Two sandboxed Python attempts were invalid environment runs (MSYS/Windows process creation was denied); the full suite was repeated outside that sandbox and is the recorded result.

### Review r6 — 2026-12-11 (`review/OSE-204-r6`)

Focused high review of `252de50..929431a`: **VERIFIED. R204-10, R204-11 and R204-12 are closed; phase 2 has independent high review.**

- **R204-10 closed:** `WDONE`/`RDONE` distinguish a completed close from the post-flag/pre-wake seam. Both libose and process cleanup finish an incomplete close. Reap performs the fallback wake only for a peer whose process slot is still running and whose termination ECB is not posted; the actual `POST` is inside libc370 `try()`, so the live-check race cannot escape into the shell. The new C and host regressions cover live and ended peers, and the test-build-only U3909 seams cover both directions. Saved run `20261211T152912Z-1141` shows exact-prefix EOF and `EPIPE`, `PCL=1`, live pipes 0 and `RPA=0`.
- **R204-11 closed:** the return and `exit(3)` storage criterion now requires both `FREEK` and `TOTALK` not to fall, with a regression that rejects a total-free loss. The saved run records `[6500,6848]` before and after both cases.
- **R204-12 closed:** `hp1_result` requires the waiter bit, the same ECB, `RCLOSED|FORCED`, `TRY=202000`, close RC 0, live pipes 0 and a still-live shell. Its regressions reject each weakened observation independently. Saved run `20261211T152912Z-1141` meets the criterion with flags `16` (`RCLOSED|FORCED|RDONE`).
- The saved M1 run `20261211T154333Z-802` passes both phases. Saved process run `20261211T155416Z-1019` passes its required checks; its sole false `p_abend_outside` is the recorded expected deviation and is not new to this range. New build hashes agree across all three runs.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 252de50..929431a` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK (16 skipped); changed-added-line password-value scan found 0 values. No guest rerun, lease, authorized execution, merge or push.
