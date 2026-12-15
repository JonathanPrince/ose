# OSE-211 — First stream-only utilities (ADR 0014 tranche 1)
Status: MERGED (2026-12-15 as `56be535`; phase 2 VERIFIED r6 `606f292`; R211-10 closed; phase 1 VERIFIED in review r4 `4ab739f`; the human approved U1–U5, U2b yes with the authorized-code change, and U4b on 2026-12-15)
Milestone: post-M2 functionality track (ADR 0014 decision 3, first tranche; single-user lab)
Dependencies: OSE-208 (terminal descriptors), OSE-209 (foreground pipelines), OSE-210 (full-screen terminal): all MERGED; ADR 0012, 0013, 0014, 0015 (Accepted)
Owner: coordinator
Risk: medium (first external user commands; process lifecycle, EBCDIC byte handling and a new pinned third-party source consumed under ADR 0004. The utilities run unauthorized. Phase 2 changes the shell's routing into the SVC 244 window, and with U2b yes the built-in `cat` option parsing that runs inside it; both need an independent privileged-code review, and U2b yes needs separate human authorized-code approval: design note §3.6)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-211-stream-only-utilities
Guest resources: phase 1 none; phase 2 lease required (see tasks/README.md)
Baseline commit: 7469064 (main, OSE-210 merged)

## Why here
ADR 0014 decision 3 plans at least one user-visible consumer for each new substrate capability. Its tranche table says that after M2, once (1) libose terminal descriptors and (2) production foreground pipelines pass review, "plan stream-only filters and process/status utilities on their own cards". Both enabling cards are merged (OSE-208 `9380717`, OSE-209 `400d229`), and OSE-210 (`18e1f1e`) gives their output a screen. `docs/status.md` item 4 names these utility cards as the next step. Path-aware utilities (`cat FILE`, `cmp`, `wc FILE`) stay excluded until M-5 and an unauthorized libose/UFSD client path (ADR 0014 tranche 2).

## Goal and non-goals
Goal: a small first set of external utilities that read fd 0 and write fd 1 (and fd 2 for diagnostics) through libose, so they work alone on the terminal (line mode and full screen) and as stages of a foreground pipeline. Two phases, each reviewed:
- **Phase 1 (design note and reuse evaluation, no code):**
  - **The first set**, chosen by evidence, not by this list. Candidates: `cat` (stdin only), `wc` (`-l`, `-w`, `-c`), `head -n N`, `tail -n N` (bounded memory), `tr` (EBCDIC sets and ranges), `true`, `false`, `sleep N`. Name what is in, what waits, and why. One card per utility in phase 2 if the set is large (ADR 0014 "each on its own card"); this card may carry a first group of two or three.
  - **Built-in collision.** The shell already has a built-in `cat` (OSE-104, file paths, runs in the SVC 244 window; `src/omvs/omvscmd.c:550`), and built-ins are refused in pipelines (`src/omvs/omvs.c:1952`). So `x | cat` fails today, and an external `cat` would share the built-in's name. Decide: rename one, let a pipeline stage resolve to `/bin/<word>` while a bare command keeps the built-in, retire the built-in's stdin case, or another rule. Check against POSIX and z/OS UNIX (human direction 2026-12-12: align as closely as possible) and state any divergence for `docs/compatibility.md`.
  - **Runtime contract for a utility:** I/O only through libose `read`/`write` on fds 0–2 (libc370 stdio is a TSO line-mode TPUT and bypasses pipes and the full-screen scrollback: OSE-210 note §16, H-S11); exit status and the shell's report; diagnostics on fd 2 with the utility name; argument parsing within `PR_ARGS_MAX` 49 words and the parameter length limit (`src/process/process.h:24-35`), and the case of TSO CALL operands; `EINTR` and the short write from an interrupt (OSE-210 F1 as refined 2026-12-14); `EPIPE` when a later stage ends; EOF from the terminal (`¢d`, OSE-208 D1).
  - **Character model:** EBCDIC CP037 (OSE-210 F2 (b)); newline X'15' for line counting; what `wc -w` treats as white space; `tr` ranges over EBCDIC (non-contiguous letters) and how POSIX character classes map; no locale.
  - **Process and loading limits:** one running instance per module (ADR 0013 decision 4), so `cat | cat` is refused; keep and document it, or name the loading change as a separate card. Module names within 8 characters and their registry rows (`src/omvs/omvsreg.c`); 24-bit storage per module and per pipeline (OSE-205 budget); `tail`'s buffer bound.
  - **Packaging and build:** one load module per utility or one module under several names (as PROCT/PROCU), cc370 build in `tests/guest/omvs/build.sh` or a new production build script, the OSELOAD deployment, and whether utilities live under `src/utils/` (note: `src/utils/hello` is not changed without asking).
  - **Test plan:** host tests (byte-exact behaviour on EBCDIC input, option errors, exit status) and guest tests: each utility alone in line mode and in full screen, in a two-stage and a five-stage pipeline with a sha256 or count oracle, at EOF from the terminal, under PA1 (one affected call), and `_pstatus` back to its level after each case.
- **Phase 2 (only after review and the human's approval of the set and the collision rule):** the utilities, registry rows, build and deployment, host and guest tests, `docs/compatibility.md` rows. **Authorized surface (R211-9):** the shell changes are classified in design note §3.6. The `cat` routing guards entry to the SVC 244 window. U2b yes changes code that runs inside it, so it needs separate human approval before it is written. Phase 2 review must include an independent privileged-code review of the `omvs.c`/`omvscmd.c` diff. **Parser source (R211-8):** consumed under ADR 0004 from a pinned, hash-checked cache, not vendored (design note §4.5.1).

Non-goals: any file operand or path access (M-5; ADR 0014 tranche 2); running a utility inside the SVC 244 window or as a built-in; job control, signals, locale; changing ADR 0013's one-instance rule or OSE-204's pipe protocol on this card; `sort`, `grep`/regex, `sed`, `awk` (each a parser or algorithm that needs its own full reuse evaluation and card); changing libc370.

## Inputs and primary references
Spec §3.1, §3.5, §7–8; ADR 0012 (reuse), 0013 (process contract), 0014 (tranches), 0015; design notes OSE-208 (`docs/research/` terminal descriptors: D1, §2–§7), OSE-209 (`2026-12-13-foreground-pipelines-design.md`), OSE-210 (`2026-12-12-omvs-full-screen-design.md` §3, §6, §7, §16, §17); `docs/research/2026-12-11-m2-comparison-and-storage-budget.md`; `docs/research/reuse-candidates.md` (rows deferred by OSE-018/OSE-105: sbase, toybox, BSD userland, BusyBox, Heirloom); `docs/compatibility.md`; R0 code: `src/omvs/omvscmd.c` (built-in `cat`), `tests/guest/ipc/pipet.c` and `tests/guest/tty/ttyt.c` (stream test programs on libose fds), `src/omvs/omvsreg.c`; POSIX.1-2017 utility pages for each candidate; IBM z/OS UNIX System Services Command Reference for the same utilities.

## Allowed files / interfaces
Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/research/reuse-candidates.md` (rows for this evaluation), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: what the reviewed design names (expected: new utility sources, `src/omvs/omvsreg.c`, the shell's command resolution only if the collision rule needs it, the build and deployment scripts, host and guest tests, `docs/compatibility.md`). If U4 picks an R2 parser, also as named in design note §4.5.1 and §10:
- `ose.lock.json` (one new entry);
- `upstream/<component>/MANIFEST.md` and its licence copy;
- `THIRD-PARTY.md`;
- `scripts/upstream/fetch.py` and its host test;
- `scripts/check_repo.py` (the lock `files` key and the no-vendored-copy check);
- `upstream/README.md` (schema). Nothing else without asking.

## Reuse check
Full evaluation required at phase 1 (ADR 0012 item 1: non-trivial user-facing utilities, and `tr`/`wc` character handling).
- **R0:** the built-in `cat`'s stream loop and the stream test programs (`pipet.c`, `ttyt.c`); factor rather than copy.
- **Serious candidates to evaluate from pinned primary sources** (the OSE-018/OSE-105 rows deferred them only because path access was missing; stream-only use removes that reason): toybox (project publishes 0BSD), sbase (MIT), a BSD userland (OpenBSD or FreeBSD, BSD), BusyBox (GPL-2.0: copyleft, the human decides, ADR 0012 item 6), Heirloom (mixed licences). For each: licence text at a pin, item 4 fit (stdio use, `getopt`, locale and `ctype` assumptions, EBCDIC, 8-character external names, binary size, libc370 symbols), and a cc370 compile probe for any that survives desk review.
- Record the outcome per utility; R4 (new OSE code) only where no R1–R3 candidate has a better overall result. Register rows in `docs/research/reuse-candidates.md`.

## Acceptance tests (commands and expected outcomes)
1. Phase 1 note and reuse evaluation independently reviewed; the human approves the first set, the built-in collision rule and any copyleft or R3 choice.
2. Host: each utility's byte behaviour on EBCDIC input (line, word and byte counts at X'15' boundaries; `head`/`tail` at 0, 1, N and more lines; `tr` ranges), option errors (message on fd 2, exit status as designed). `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0.
3. Guest, under a lease, in line mode and in full screen: each utility alone on the terminal (input typed, EOF by `¢d`); in a two-stage and a five-stage pipeline with a sha256 or count oracle; PA1 during a blocked write affects exactly one call; `EPIPE` when a later stage ends first; `_pstatus` live pipes 0 and storage back to its level after each case.
4. The OSE-101, 203, 204, 208, 209, 210 and M1 guest suites still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED.

## Escalation triggers
- A utility needs a file path, the SVC 244 window or authorized code.
- The best candidate is copyleft or has an unclear licence (ADR 0012 item 6), or needs R3 patches beyond a small reviewable set.
- The collision rule changes how the shell resolves existing commands, or the design needs a change to ADR 0013's one-instance rule, OSE-204's protocol or libc370.
- A utility's 24-bit storage cost threatens the OSE-205 spawn floor in a five-stage pipeline.

## Handoff
### Proposal — 2026-12-14 (coordinator)
- **Changed files:** this card (new), `docs/status.md` (this card's row), `tasks/usage.jsonl`.
- **Sources read:** ADR 0012 decision, ADR 0014 decision 3 and its tranche table, `docs/status.md` (planned order item 4, open cards), `docs/research/reuse-candidates.md` (deferred utility rows), `tasks/TEMPLATE.md`, `tasks/README.md`, the OSE-209 card's shape, `src/omvs/omvsreg.c`, `src/omvs/omvscmd.c:550`, `src/omvs/omvs.c:1952`, `src/process/process.h:24-35`, the OSE-210 note §16.
- **Commands run:** `python scripts/check_repo.py`, `git diff --check` (results in the commit message).
- **Tests not run:** none applicable; documentation only, no guest.
- **Decisions for the human:** release phase 1 to READY; later, the set and the collision rule (phase 1 outcome).
- **Next action:** the human releases phase 1, or changes the scope.

### Released — 2026-12-14
- **Human decision:** phase 1 released ("Release"). Phase 1 (design note and full reuse evaluation, no code) is READY; phase 2 waits for the reviewed note and the human's approval of the set and the built-in collision rule.
- **Usage/cost:** see `tasks/usage.jsonl`.

### Phase 1 — 2026-12-14 (coordinator)
- **Changed files:**
  - `docs/research/2026-12-14-stream-only-utilities-design.md` (new);
  - `docs/research/README.md` (index row);
  - `docs/research/reuse-candidates.md` (new section, 8 rows);
  - `docs/status.md` (this card's row);
  - this card;
  - `tasks/usage.jsonl`.
- **Sources read:**
  - OSE: `src/omvs/omvscmd.c` (`options`, `cat_file`, `b_cat`, built-in table); `src/omvs/omvs.c` (`job_builtin`, pipeline check, simple-command dispatch); `src/omvs/omvsreg.c`; `src/process/process.h`; `src/libose/include/{unistd,stdio}.h`; `tests/guest/ipc/pipet.c`; `tests/guest/omvs/build.sh`; the OSE-204, 208, 209 and 210 design notes; the OSE-205 storage budget.
  - libc370 `fcde4e8` `src/stdio/@@isbuf.c`, `src/ctype/isspace.c`; the cc370 headers.
  - Candidates, cloned read-only into a scratch directory at the pins in note §9.2: toybox, sbase, OpenBSD (sparse), BusyBox, Heirloom (read with `git show`).
  - POSIX.1-2017 pages for `cat`, `wc`, `head`, `tail`, `tr`, `true`, `false` and `sleep`, and the IBM z/OS 3.1 `tr` page. The IBM `cat`, `wc`, `head`, `tail` and `sleep` pages were **not** read: the fetch failed because the response exceeded 10 MiB.
- **Commands run:**
  - Compile-only probe with `ose-toolchain:ose004-6ed1c08956ec` (cc370 1.6.3 `802dde1`): `cc370 -O1 -I src/libose/include -I <dir> -c -o x.o <file>` for 8 sbase and 6 OpenBSD sources.
    - sbase `true.c`/`false.c` RC 0. The other six RC 1, each only from `regex.h`, then RC 0 with a one-line stub.
    - Every OpenBSD file RC 1 (missing names in note §9.3).
  - Nothing was linked or run; no guest and no lease.
  - `python scripts/check_repo.py` and `git diff --check`: results in the commit message.
- **Tests not run:** none applicable (documentation only).
- **Outcome:** R4 (new OSE code on R0 loops) for `cat`, `wc` and `head`. No copyleft code and no R3 code proposed.
- **Decisions for the human (note, "Decisions for the human"):**
  - U1: the first set, `cat`, `wc`, `head`;
  - U2: the built-in collision rule, (b) dispatch by operands, which changes how the shell resolves the word `cat` without a file operand (card escalation trigger);
  - U3: `EPIPE` 141 and interrupt 130 without messages; U3b: the shell omits `exit status 141` for a non-last stage;
  - U4: confirm R4, no copyleft and no R3;
  - U5: build next to HELLO in `tests/guest/omvs/build.sh`.
- **Next action:** independent high review of this note, recorded on `review/OSE-211-r1`; then the human decides U1–U5.

### Rework r1 — 2026-12-14 (coordinator)
- **Review:** `review/OSE-211-r1` `5e16360`, fast-forwarded into this branch. Changes requested: R211-1..5.
- **Changed files:**
  - `docs/research/2026-12-14-stream-only-utilities-design.md` (revised; a "Rework r1" table maps each finding to its change);
  - `docs/research/reuse-candidates.md` (7 appended rows: two corrections, five option-parser rows);
  - `docs/research/README.md` (index row);
  - `docs/status.md` (row);
  - this card;
  - `tasks/usage.jsonl`.
- **Per finding:**
  - **R211-1:** exact predicate and a table of every `cat` form (note §3.2). The `cat -` meaning change (today the file named `-`) and the built-in's non-byte-preserving display semantics are stated (§3.3–3.4). Built-in `-u` proposed.
  - **R211-2:** `int64_t` counters with a pre-add overflow check, giving an error and status 1 instead of wrapping. `libcc370rt.a` has `@@DIVDI3`/`@@MODDI3`, and a compile-only probe passed. Boundary host tests start near `INT64_MAX`.
  - **R211-3:** the review's z/OS facts are recorded as U-Z1..5 and adopted: usage status 2; `head -n 0` an error; extra z/OS options rejected. `wc` order is decision U3c (POSIX order recommended).
    - **Not closed by the author:** my fetch of the IBM `cat`/`wc`/`head` pages through the IBM content API was **denied by this session's tool permissions**. Quoting them is a phase 2 precondition (§8.3).
  - **R211-4:** parser evaluation (§9.3):
    - sbase `arg.h` proposed as R2 (MIT, compiles with cc370);
    - OpenBSD `getopt_long.c` (the real file; 513 lines, ISC + BSD-2) rejected;
    - toybox `lib/args.c` and BusyBox `getopt32.c` rejected;
    - musl not obtained (git.musl-libc.org timed out; mirror name not found).

    Summary and register corrected for sbase `cat` (fd-based). The OpenBSD trigger is now concrete.
  - **R211-5:** the MVP install deletes and recreates its target library, and the shell trusts only `<hlq>.OSE.LOAD`. So `OSEUTIL` is defined as a separable unit: `.ini` metadata, member-only XMIT, sha256 manifest, removal, and a reproducibility check. The MVP install route is a later gating card before `supported` (U5 restated).
- **Commands run:**
  - `strings` on `artifacts/toolchain/cc370/lib/libcc370rt.a`;
  - a cc370 compile-only probe (`-S` and `-c`, RC 0) of a 15-line OSE `int64_t` counter/formatter source in `ose-toolchain:ose004-6ed1c08956ec`;
  - `git show` of OpenBSD `lib/libc/stdlib/getopt_long.c` at `d2e424d`;
  - musl clone attempts (failed, as above);
  - `python scripts/check_repo.py` and `git diff --check` (results in the commit message).
- **Tests not run:** none applicable (documentation only). No guest and no lease.
- **Decisions for the human:** U1–U5 as restated in the note, now including U3c (`wc` order) and the vendored `arg.h` (U4).
- **IBM pages (later the same day):** the human approved the fetch ("Go ahead and fetch the ibm docs"). Read through the IBM content API: `cat` z/OS 3.1; `wc`, `head`, `tail`, `sleep` z/OS 2.5; POSIX `head` re-read. They confirm review r1's report. The note's U-Z1..U-Z6 now quote them, name the extra z/OS options (`cat -B -s -v -e -t -W`, `wc -B -W`, `head -B -W -b -c -k -l -m -num`), and record the ambiguous `cat` 1/2 split. §8.3's precondition is met.
- **Next action:** independent high review r2 on `review/OSE-211-r2`.

### Rework r2 — 2026-12-14 (coordinator)
- **Review:** `review/OSE-211-r2` `a6dcef4`. It was based on `ca22b32`, so it was merged (`3ee66a1`) after the IBM-quote commit `3037f46`, which r2 did not review. Changes requested: R211-6, R211-7.
- **Changed files:** the design note (rework r2 table at its end); `docs/research/reuse-candidates.md` (musl row replaced with the evaluation, triggers for the R0 and sbase-`cat` rows, `arg.h` row marked alternative); `docs/status.md`; this card; `tasks/usage.jsonl`.
- **R211-6:** built-in `-u` is now its own decision U2b (accept and ignore, recommended; or keep refusing), independent of the U2 option. The dispatch table, compatibility entry and tests state both outcomes.
- **R211-7:**
  - musl 1.2.5 was obtained as the release tarball from `https://musl.libc.org/releases/`, sha256 `a9a118bbe84d8764da0ea0d28b3ab3fae8477fc7e4085d90102b8596fc7c75e4`. The `.asc` signature download timed out, so authenticity is not verified.
  - `getopt.c` (106 lines, MIT) was read. It compiled with cc370 unchanged, given two OSE stub headers (RC 0, `-Wall` clean).
  - It is now the recommended parser (standard `getopt()` API), with sbase `arg.h` as the alternative.
  - The R0 and sbase-`cat` register rows have real reconsideration triggers.
- **Commands run:**
  - `curl` of the musl tarball (RC 0) and its `.asc` (RC 28, timeout);
  - `sha256sum`;
  - `tar -x` of four files;
  - cc370 compile-only probe in `ose-toolchain:ose004-6ed1c08956ec` (RC 0);
  - `python scripts/check_repo.py` and `git diff --check` (results in the commit message).
- **Tests not run:** none applicable (documentation only). No guest and no lease.
- **Decisions for the human:** U1–U5, now with U2b, and U4 proposing musl `getopt` (a vendored file and a new source pin).
- **Next action:** independent high review r3 on `review/OSE-211-r3`, covering `3037f46` (IBM quotes) and this rework.

### Rework r3 — 2026-12-15 (coordinator)
- **Review:** `review/OSE-211-r3` `ef3bdd7` (fast-forward). Changes requested: R211-8, R211-9.
- **Changed files:**
  - the design note: new §3.6 and §4.5.1; edits to the Summary, §3.4, §4.5, §6, §7, §9.3, §10 and Decisions; a rework r3 table;
  - `docs/research/reuse-candidates.md`: musl and `arg.h` rows;
  - `docs/status.md`; this card (Status, Risk, phase-2 scope, allowed files); `tasks/usage.jsonl`.
- **R211-8:**
  - The parser is no longer copied into `src/`. It is pinned in `ose.lock.json` and fetched by a new `scripts/upstream/fetch.py` into `artifacts/cache/`, with asset and per-file sha256 enforcement and a safe extractor.
  - The build takes it only from the cache and re-checks its hash.
  - It comes with `upstream/musl/MANIFEST.md` and `COPYRIGHT`, a root `THIRD-PARTY.md`, the notice in `OSEUTIL.manifest.json`, `check_repo.py` checks and host tests.
  - The musl commit is now obtained: tag `v1.2.5` = `0784374d561435f7c787a555aeab8ede699ed298` (lightweight tag; commit "release 1.2.5", 2024-02-29). Its `getopt.c`, `COPYRIGHT` and `VERSION` blobs are byte-identical to the tarball's (sha256 `6b027d40…`, `f9bc4423…`, `fe2b7c23…`).
  - `arg.h` uses the same route.
  - A vendored copy becomes decision U4b. It is not recommended, and would need a new ADR exception to ADR 0004 decision 4.
- **R211-9:**
  - §3.6 classifies every shell change. The built-in's option parsing runs inside the SVC 244 window (`omvs.c:489-501`, `auth_begin` before `cmd_call`).
  - U2b yes therefore needs separate human authorized-code approval, and an independent privileged-code review.
  - The routing predicate and pipeline check run outside the window but decide entry to it, so they get the same review.
  - U2b no leaves the code that runs in the window unchanged.
  - The Risk line's "no authorized code expected" is corrected.
- **Commands run:**
  - `git merge --ff-only review/OSE-211-r3` (RC 0);
  - `git ls-remote https://git.musl-libc.org/git/musl refs/tags/v1.2.5` (RC 0);
  - `git fetch --depth 1` of that commit into a scratch repository (RC 0);
  - `git cat-file blob … | sha256sum` compared with the earlier tarball extraction (all three equal);
  - `python scripts/check_repo.py` and `git diff --check` (results in the commit message).
- **Not done:**
  - The `.asc` signature is still not verified by OSE; phase 2 records it, or the human's acceptance of the hash and commit agreement.
  - No `ose.lock.json` or script change on this card's phase 1: those are phase-2 files.
  - No guest, no lease, no authorized execution.
- **Decisions for the human:** U1–U5, with U2b (now marked as an authorized-code change) and U4b (cache route or ADR exception).
- **Next action:** independent high review r4 on `review/OSE-211-r4`.

### Human decisions — 2026-12-15
The human accepted every recommendation of the phase-1 design note ("Accept all recommendations; U2b yes, authorized change approved"):
- **U1:** the first set is `cat` (standard input only), `wc` and `head`. `tail` and `tr` get their own cards. `true`, `false` and `sleep` wait for shell control operators.
- **U2:** dispatch by operands (§3.2). This includes `cat -` reading standard input.
- **U2b:** yes. The built-in `cat` accepts and ignores `-u`.
  - **The authorized-code change to `omvscmd.c` is approved.**
  - The independent privileged-code review of the `omvs.c`/`omvscmd.c` diff remains required (§3.6).
- **U3:** status 141 for `EPIPE` and 130 for an interrupt, with no message.
- **U3b:** the shell omits `exit status 141` for a stage that is not the last.
- **U3c:** `wc` uses POSIX output order.
- **U4:** R4 utilities. The option parser is musl 1.2.5 `getopt.c` (R2), unchanged, with two OSE stub headers.
- **U4b:** the pinned-cache route of §4.5.1. No copy goes into `src/`, and no ADR exception is needed.
- **U5:** `OSEUTIL` is a separate small package deployed in `<hlq>.OSE.LOAD`. The MVP install route is a later gating card.
- **Still open, as a phase-2 precondition:** musl authenticity. The human accepted the recommendation, which is to verify the signature or record the human's acceptance of the hash and commit agreement. Phase 2 attempts the signature verification first.

### Phase 2 — 2026-12-15 (coordinator)
- **Precondition closed: musl authenticity.**
  - `musl-1.2.5.tar.gz.asc` verifies: `gpg --verify` gives "Good signature from musl libc <musl@libc.org>", RC 0.
  - Key fingerprint `836489290BB6B70F99FFDA0556BCDB593020450F`.
  - The key from `musl.libc.org/musl.pub` is byte-identical to Debian musl 1.2.5-3 `debian/upstream/signing-key.asc` (sha256 `bf6baaa6…57be`); the signature also verifies with the Debian copy.
  - Recorded in `ose.lock.json` `signature` and `upstream/musl/MANIFEST.md`.
- **Commits:**
  - `f48f889` step 1: `ose.lock.json` musl entry; `scripts/upstream/fetch.py`; `check_repo.py` checks for the lock `files` key and the no-vendored-copy rule; `upstream/musl/{MANIFEST.md,COPYRIGHT}`; `THIRD-PARTY.md`.
  - `9a51728` step 2: `src/utils/{lib,cat,wc,head}`, the musl stub headers, `src/utils/oseutil.ini`, the registry rows `/bin/cat`, `/bin/wc`, `/bin/head`; host harness `tests/host/c-utils` (79 checks) and `tests/host/test_utils.py`.
  - `a79e159` step 3: shell U2 (`sh_catext` in `omvsargs.c`; routing in `run_line`/`run_job`), U2b (`b_cat` option set `"u"` in `omvscmd.c`), U3b (`stage_end` quiet for a non-last stage).
  - `cc14364` step 4: `tests/guest/omvs/build.sh` reads `oseutil.ini`, links `CAT`, `WC`, `HEAD` with the cached `getopt.c`, packs `OSEUTIL.xmit`, adds the members to `OSELOAD`; `tests/guest/omvs/oseutil_manifest.py` writes `OSEUTIL.manifest.json`.
  - `f872151` step 5: LinkMap host test over the file370 CESD listings (musl names present, unique, in one section; entry names present; no test seams linked).
  - `0289eed` step 6: `OMVST JOBRC` hook line (per-stage statuses; the `JOB` line unchanged, so existing oracles keep working); `tests/guest/utils/{utils_guest.py,run.sh}`; OSE-101 built-in `cat` steps updated for U2/U2b.
  - `2d290e2` step 7: `tests/guest/omvs/deploy.jcl` staging space; UFSD start/stop and an s3270 watchdog in the utils driver; `docs/compatibility.md` rows.
- **Deviations from the design note:**
  - §4.5.1: `upstream/README.md` is a vendored platform file (ADR 0008), so the new lock keys are documented in `upstream/musl/MANIFEST.md`.
  - §3.5: the predicate is `sh_catext` in `omvsargs.c`, not `cmd_cat_external` in `omvscmd.c`, because `omvscmd.c` is not host-compilable.
  - Not covered by the design: `cat &` stays refused (background built-in rule unchanged).
  - `tests/guest/omvs/deploy.jcl` (shared by every OSE guest suite): STAGE space `(TRK,(20,10))` to `(TRK,(150,50))`. With OSEUTIL, `OSELOAD.xmit` is 2 775 520 bytes and STAGE ended SB37 (run `20261215T071424Z-51791`).
- **Authorized surface (design §3.6), for the privileged-code review:**
  - Runs inside the SVC 244 window: `src/omvs/omvscmd.c` `b_cat` option set `"u"` (U2b; human approval 2026-12-15).
  - Decides entry to the window: `sh_catext` (`omvsargs.c`), `run_line` (a `cat` simple command goes to `run_job` when `sh_catext` is true) and `run_job` (a `cat` stage with a file operand is refused before `sh_jobchk`), `job_builtin` (`cat` not a pipeline built-in).
  - The utilities run unauthorized: no SVC 244, no APF, no files (the link-map test checks that no test seam names, such as `OPFD@SEA`, are linked).
- **Host:**
  - `python -m unittest discover -s tests/host`: RC 0, 514 tests OK, 13 skipped (after step 6; baseline 481/16).
  - `tests/host/c-utils/test_utils.c`: 79 checks, 0 failures. `getopt.c` is compiled separately with `-w`: host gcc warns on an unused value in that unchanged upstream file.
  - cc370 `-Wall` of `utlib.c`, `cat.c`, `wc.c`, `head.c`, `getopt.c`: RC 0, no diagnostics.
- **Build:** `sh tests/guest/omvs/build.sh` RC 0, twice with identical `sha256.txt` (reproducible). CAT `a866f793…` (158 261 bytes), WC `f238bdcf…` (158 889), HEAD `fd3e4008…` (158 825), `OSEUTIL.xmit` `8be90b59…` (484 560), `OSELOAD.xmit` `0ba7d3e9…` (2 775 520).
- **Guest, under the OSE-211 lease on disposable `ose-g211-a`, baseline `h009-base-20261127t165549z-1614`, snapshots from the main checkout (`OSE_SNAPSHOT_DIR`):**
  - Command: `DASD_VOLUME=ose-g211-a OSE_TASK=OSE-211 OSE_SNAPSHOT_DIR=…/artifacts/guest/snapshots sh tests/guest/<suite>/run.sh`.
  - Utilities, run `20261215T092623Z-52695`: driver rc 0, 27/27 required checks, 685 s. U-1 (`cat`, `wc`, `head` on typed input, line mode and full screen); U-2 (`pipew | wc -c` 65536, `wc -l`, `pipew | cat | piper` sha256 equal); U-5 (five stages, wait 99 400 µs); U-P (`pipew | cat | head -n 1 | piper`: statuses `[2, 141, 0, 0]`, no `cat:` line, no `exit status 141` line); U-I (PA1: 130 on a read, and in full screen on a write held by MORE..., statuses `[0, 130]`); U-B (built-in `cat f1` and `cat -u f1`, `cat -` reads the terminal, `cat ./-` the file, `/bin/cat x` status 1, refusals 2/126/2/2); U-M (HEAD deleted: `not started: module not in the OSE library`, 126); after every case no child or pipe and storage lost 0/0 KiB; RPA 0; JSCBAUTH clear; clean shutdown.
  - Earlier utilities runs, no result: `20261215T071424Z-51791` (deploy SB37, fixed above); `20261215T071744Z-51971` (driver blocked 1 h 40 min in s3270 `Ascii()` on a screen of PIPEW's binary bytes; container stopped by the coordinator; the case now uses printable `ttyt flood` and every s3270 action has a 180 s watchdog); `20261215T091359Z-52224` (21/26: UFSD not started, so U-B's `/tmp` setup failed; the driver now starts and stops UFSD as OSE-101 does). A first attempt found no snapshot in the worktree and stopped before restore.
  - Regressions (acceptance 4), all driver rc 0 with every check true: OSE-101 omvs `20261215T093950Z-53178` (61 checks, 662 s); OSE-203 process `20261215T095235Z-53493` (34, 671 s); OSE-204 ipc `20261215T100545Z-53806` (31, 761 s); OSE-208 tty `20261215T102034Z-54079` (23, 456 s); OSE-209 pipe `20261215T103038Z-54295` (27, 842 s; forced-end residue 488/264 KiB, as in OSE-210); OSE-210 full screen `20261215T104636Z-54550` (22, 1099 s); M1 `20261215T110631Z-54828` (phase 1 rc 0, 375 s; phase 2 rc 0, 179 s; 26 checks).
  - Each run took and released its own lease; no lease remains.
- **IBM pages rechecked 2026-12-15** (design §8.3) before the compatibility rows: `cat` (3.1), `wc`, `head` (2.5) formats, exit values, `wc` option order and `head -n` text unchanged from U-Z1..U-Z5; no revision date shown.
- **Docs:** `docs/compatibility.md` (built-in `cat` row with the changed meaning of `cat -`; external `cat`, `wc`, `head` rows; common utility contract; U3b and pipeline rows).
- **Not done / limits:** no file operands (M-5); one instance per module (`cat | cat` refused); `head -c` and the z/OS extra options not provided; the s3270 watchdog is in the utils driver only, other drivers can still block on a silent s3270.
- **Next action:** independent high review including the privileged-code review of `a79e159` (U2b and the routing into the SVC 244 window). Human owns merge.

### Rework r5 — 2026-12-15 (coordinator; review `review/OSE-211-r5`, `95287c2`)
- **R211-10 (P2), closed:**
  - `src/omvs/omvs.c` `run_line`: the routing copy of a `cat` simple command is split as `run_job` splits it, `cv[PR_ARGS_MAX + 3]` and `sh_split(cp, cv, PR_ARGS_MAX + 2)`, not with the built-in's `SH_ARGS_MAX` (32). A stream-only `cat` of 33..51 words now goes to the process path, which runs up to 49 words after `argv[0]` and refuses more with E2BIG. Over 51 words the split says TOOMANY and the command stays the built-in, which refuses it: unchanged, fail closed.
  - Nothing else in the authorized surface changes: the copy is still split before `run_builtin`, and the built-in path still splits `stage[0]` with `SH_ARGS_MAX`.
- **Tests:**
  - `tests/host/c-omvs/test_omvsenv.c` `test_catext_bounds`: 33 words external (and TOOMANY under the old 32-word split); the largest accepted form `cat -x` plus 48 `-` (50 words, PARM 98 characters) external; 51 words external (E2BIG in the process path); 52 words TOOMANY.
  - `tests/host/test_omvscmd.py` CatRouting: `run_line` splits the copy with `PR_ARGS_MAX + 2` into `PR_ARGS_MAX + 3` slots, not `SH_ARGS_MAX`; `run_job` uses the same; `PR_ARGS_MAX` is 49.
  - `tests/guest/utils/utils_guest.py` new required check `ub_argmax`: `cat -x` with 33 and 50 words runs `/bin/cat` (its usage error, status 2, no "more than 32 words"); 51 words gives `omvs: cat: not started: more than 49 words or 100 characters`, status 126.
- **Docs:** `docs/compatibility.md` external `cat` row: the argument limit and that the shell routes by it.
- **Commands and results:**
  - `python -m unittest discover -s tests/host`: RC 0, 514 tests OK, 13 skipped.
  - `sh tests/guest/omvs/build.sh` (by the runner): RC 0; OMVS `a1c67424…`, OMVST `1e52cdc3…`, `OSELOAD.xmit` `09b49fe6…`; CAT, WC, HEAD and `OSEUTIL.xmit` unchanged.
  - Utilities, run `20261215T121007Z-60170` on `ose-g211-a` (OSE-211 lease, baseline `h009-base-20261127t165549z-1614`): driver rc 0, 28/28 required checks, 723 s; `ub_argmax` 33 → 2, 50 → 2, 51 → 126.
  - OSE-101 omvs, run `20261215T122434Z-60658` on the same volume: driver rc 0, all 61 checks true, 663 s (built-in `cat` steps included). The other regression suites were not rerun: the change is confined to the simple-command `cat` routing split.
  - Each run took and released its own lease; no lease remains.
- **Next action:** independent high review r6 of the rework (the changed routing split is on the authorized-surface list). Human owns merge.

## Independent review and gate result

### Review r1 — 2026-12-14 (`review/OSE-211-r1`)

Independent high-tier review of `7469064..445f1c2`: **changes requested; phase 1 is not VERIFIED and U1–U5 are not ready for the human's decision.** The proposed first set (`cat`, `wc`, `head`), unauthorized execution and broad R4 conclusion are sound, but five design/record gaps must close:

1. **R211-1 (P2), `docs/research/2026-12-14-stream-only-utilities-design.md:23`, `:98`, `:108-118`, `:214-220` — the U2 compatibility claim is too strong and the dispatch rule is not complete.** The existing built-in treats `-` as a pathname (`src/omvs/omvscmd.c:91-106,299-313`), so a working `cat -` against a file named `-` changes to standard input. More importantly, built-in `cat FILE` is not a POSIX byte-preserving `cat`: it substitutes bytes below X'40'/X'FF' and cuts terminal lines (`omvscmd.c:254-296`). Therefore “no command that works today changes its meaning” and “all behave as POSIX says except the pipeline-with-file case” are false. Define the option/operand state after `--` precisely (including `cat -- --`), record the intentional `-` change and the built-in's byte/display limitations, and cover them in the predicate/compatibility tests.
2. **R211-2 (P2), design note `:178-183`, `:224-255` — `wc` silently wraps valid streams.** The proposed 32-bit `unsigned long` counters wrap beyond 4 GiB, although a pipe/terminal stream has no such hard bound. ADR 0014 decision 5 requires large-input behavior and says unsupported behavior must not be silently approximated. Use a sufficiently wide supported representation or detect overflow and return a documented error; add boundary host tests without needing a multi-gigabyte fixture.
3. **R211-3 (P2), design note `:10-13`, `:131-138`, `:178-189`, `:214-220`, `:354-358` — the required z/OS comparison was deferred even though it changes the proposed contract.** IBM's command pages were obtainable and show material differences: z/OS `wc` and `head` use status 2 for command-line errors; z/OS `cat` documents a richer 1/2 failure split; z/OS `wc` emits selected counts in option order, while POSIX fixes line/word/byte order; and all three expose additional options. POSIX specifies a positive `head -n` argument, so `-n 0` is definitively an extension, not an open question. The note need not implement every z/OS extension, but it must record these conflicts, choose the intended OSE behavior, and make the compatibility/test plan match before the human approves U1/U3. Primary sources checked: IBM z/OS 3.1 `cat`, IBM z/OS 2.5 `wc`/`head`, and POSIX.1-2017 `cat`/`wc`/`head`.
4. **R211-4 (P2), design note `:38-48`, `:162-170`, `:293-331`; `docs/research/reuse-candidates.md:92-97` — the record calls the evaluation full while leaving the shared option parser unevaluated and contains source overstatements.** The named OpenBSD path `lib/libc/stdlib/getopt.c` does not exist at `d2e424d`; the implementation is in the substantially larger `getopt_long.c`. Neither that source nor musl was pinned/read, so the R4 `ut_getopt` decision does not yet satisfy either the full form or ADR 0012's lightweight form. Also, the summary's “every candidate” stdio/UTF-8 statement is false for sbase `cat`, whose `concat.c` uses `read`/`writeall`, and the OpenBSD register row has no actual reconsideration trigger. Pin/read the real parser candidates or provide a complete lightweight rationale, then correct the summary and register. The independent cc370 replay did confirm the sbase probe exactly: `true`/`false` compile; the other six fail only on `regex.h`; all six compile with the one-line stub.
5. **R211-5 (P2), design note `:206-220`, `:333-345`; ADR 0014 decision 2 — the package boundary is not defined.** Building three modules into the existing omnibus `OSELOAD` through `tests/guest/omvs/build.sh` describes a test/build path, but it does not say how the utilities are an MVP package or clearly separable members of a small utility package as ADR 0014 requires. U5 currently chooses only a script. Define the production/package boundary, metadata and reproducible artifact (or explicitly justify the separable-package interpretation and its later packaging gate) before phase 2.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 7469064..445f1c2` RC 0; full host suite RC 0, 481 tests OK (16 skipped); changed-added-line password-value scan found no values. Five pinned candidate commits and their licence/source claims were checked independently; the sbase cc370 probe was replayed offline in `ose-toolchain:ose004-6ed1c08956ec`. No guest run, lease, authorized execution, code mutation, merge or push.

### Review r2 — 2026-12-14 (`review/OSE-211-r2`)

Focused independent high-tier review of `5e16360..ca22b32`: **changes requested; phase 1 is not VERIFIED and U1–U5 remain closed.** R211-2, R211-3 and R211-5 are closed. R211-1's dispatch predicate and compatibility accounting are substantially closed, and the proposed `arg.h` choice plus the corrected OpenBSD/sbase facts address most of R211-4. Two design/control inconsistencies remain:

1. **R211-6 (P2), `docs/research/2026-12-14-stream-only-utilities-design.md:159-161,466` — U2 gives two incompatible contracts for built-in `cat -u FILE`.** Section 3.4 first says it “stays an invalid-option error”, then says accepting it is proposed; the decision text says U2 includes accepting it. Choose one proposed U2 contract and make the dispatch table, compatibility entry and phase-2 tests agree. If acceptance is optional independently of dispatch option (b), split it into its own explicit human choice.
2. **R211-7 (P2), `docs/research/2026-12-14-stream-only-utilities-design.md:417-426`; `docs/research/reuse-candidates.md:91,99,105` — the parser reuse record still does not satisfy ADR 0012 decision 3/7(e).** The named musl candidate remains “not obtained”/“not read”, although r1 required the real candidates to be read or a complete lightweight rationale and ADR 0012 says “Not looked” is not allowed. Obtain and pin/read it, or remove it as a candidate with a source-backed reason that establishes why it is not serious for this capability. Also replace the em dashes in the R0 built-in-loop and sbase-`cat` correction rows with actual reconsideration triggers, as ADR 0012 decision 7(e) requires for every register row.

The independent review accepts the adopted z/OS facts and choices for phase 1; the note's primary-page quotation remains an explicit phase-2 precondition. Checks: `python scripts/check_repo.py` RC 0; `git diff --check 5e16360..ca22b32` RC 0; full host suite RC 0, 481 tests OK (16 skipped); changed-added-line password-value scan found no values. No guest run, lease, authorized execution, source mutation, merge or push.

### Review r3 — 2026-12-15 (`review/OSE-211-r3`)

Focused independent high-tier review of `a6dcef4..4366fd4`, explicitly including the previously unreviewed IBM-source commit `3037f46`: **changes requested; phase 1 is not VERIFIED and U1–U5 remain closed.** R211-6 and R211-7 are closed. The separate U2b decision is internally consistent; the IBM `cat`/`wc`/`head`/`tail`/`sleep` facts and proposed divergences match the cited primary material; both missing register triggers are now concrete. The official musl 1.2.5 tarball and detached signature downloaded independently, the tarball SHA-256 matches the note and independent Debian/Buildroot records, its source/licence/106-line claims check, and independent cc370 compile and libc370 link probes pass. Two architecture/routing gaps remain:

1. **R211-8 (P2), `docs/research/2026-12-14-stream-only-utilities-design.md:216-229,296-307,431,454-480`; ADR 0004 decisions 1–6; ADR 0008 decision 3 and clarification; `ose.lock.json:3` — the recommended R2 parser has no conforming dependency-consumption plan.** The design copies musl source into `src/utils/lib/getopt.c`, although ADR 0004 says upstream source is not vendored, and its phase-2 file list omits OSE's authoritative `ose.lock.json`, an upstream manifest/fetch enforcement path and a release-level third-party notice. The `OSEUTIL` metadata/manifest notice does not pin or fetch the source and does not resolve the repository-wide provenance control. Either build unchanged `getopt.c` from a release asset pinned and verified through `ose.lock.json`/the external cache under ADR 0004, or explicitly ask the human to approve and record an ADR exception for this vendored file; in either case define the lock, fetch/hash enforcement, manifest and notice files in phase 2. Do the same for `arg.h` if it remains a selectable vendored alternative.
2. **R211-9 (P2), card `:6,16-18`; design note `:161-163,465` — U2b is an authorized-code change but the card says no authorized code is expected.** Accepting `cat -u FILE` changes the built-in command parser whose `cat` runs in the shell's SVC 244 window. The existing high tier and human U2b decision are appropriate, but the phase-2 scope/handoff must identify the authorized surface and require the independent privileged-code review; alternatively choose U2b=no and leave `omvscmd.c` unchanged.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check a6dcef4..4366fd4` RC 0; full host suite RC 0, 481 tests OK (16 skipped); changed-added-line password-value scan found no values. Independent musl compile and link probes used `ose-toolchain:ose004-6ed1c08956ec`, cc370 1.6.3 and pinned libc370; no guest run, lease, authorized execution, merge or push.

### Review r4 — 2026-12-15 (`review/OSE-211-r4`)

Focused independent high-tier review of `ef3bdd7..7327646`: **VERIFIED; phase 1 passes and R211-8..9 are closed.** The parser is no longer vendored: the design now specifies OSE's authoritative lock, an external hash-checked cache, build-time rechecking, upstream manifest and licence copy, release notice, repository enforcement and offline host tests. The alternative `arg.h` follows the same route; copying either parser into `src/` is correctly separated as U4b and requires a human-approved ADR exception. The musl `v1.2.5` tag independently resolves to the recorded commit `0784374d561435f7c787a555aeab8ede699ed298`; review r3 already matched the release, commit blobs and hashes. The unverified detached signature is explicitly left for phase 2 or human acceptance of the independent hash/commit agreement.

The authorization classification matches the current shell: `run_builtin` calls `auth_begin()` before `cmd_call()`, so U2b=yes changes code executed with JSCBAUTH set and requires separate human approval plus independent privileged-code review. The routing predicate runs before the window but controls whether it opens, so applying the same review is appropriate. U2b=no leaves the code executed inside the window unchanged.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check ef3bdd7..7327646` RC 0; full host suite RC 0, 481 tests OK (16 skipped); changed-added-line password-value scan found no values. `git ls-remote https://git.musl-libc.org/git/musl refs/tags/v1.2.5` RC 0 and returned the recorded commit; a redundant shallow blob fetch later timed out and is not used as evidence. No guest run, lease, authorized execution, merge or push. Phase 1 is ready for the human's U1–U5 decisions (including U2b and U4b); phase 2 remains closed until those decisions and any required authorized-code approval.

### Review r5 — 2026-12-15 (`review/OSE-211-r5`)

Independent high-tier review of phase 2, `062820e..faaa3d6`, including the privileged-code review of `a79e159`: **changes requested; phase 2 is not VERIFIED.** The authorized surface is otherwise sound. `sh_catext` is pure and runs before `run_builtin`; file-backed `cat` remains in the SVC 244 built-in path; stream-only `cat` goes through `run_job`; a file-backed pipeline stage is refused before `sh_jobchk`, `auth_end` or any spawn; and `auth_end` remains immediately before job setup. The `-u` change only expands the built-in parser's accepted option set and does not widen file access or the authorization window. Refusals fail closed, and no child starts while JSCBAUTH is set.

1. **R211-10 (P2), `src/omvs/omvs.c:2174-2180`; `src/process/process.h:24,28-35`; card `:22`; `docs/compatibility.md:108` — a valid stream-only `cat` stops routing externally above the built-in's 32-word limit.** `run_line` classifies `cat` with `cv[SH_ARGS_MAX + 1]` and `sh_split(..., SH_ARGS_MAX)`, so `cat` plus 32 `-` operands (33 words total, only 63 PARM characters) returns `SH_SPLIT_TOOMANY`, leaves `b` as the authorized built-in and reports "more than 32 words." The external process contract accepts 49 words after `argv[0]`, and `run_job` already splits with `PR_ARGS_MAX + 2`; therefore this command and the remaining accepted range never reach `/bin/cat`. This is fail-closed for privilege but violates the recorded argv/compatibility contract. Size the routing copy for the external process limit, and add boundary coverage showing the largest accepted stream-only form routes externally and the first process-limit violation is refused by the process path.

Checks and evidence: `python scripts/check_repo.py` RC 0; `git diff --check 062820e..faaa3d6` RC 0; changed-added-line password-value scan found no values. Full host suite RC 0, 514 tests OK (14 skipped before the independent build); focused utility tests after the build RC 0, 14 OK with no skips. `tests/guest/omvs/build.sh` RC 0 and every module/XMIT hash matches the author record. Independent leased guest run `20261215T114044Z-57600` on fresh volume `ose-review-211-r5` RC 0: all 27 checks true, zero storage loss, no reap POST ABEND, JSCBAUTH clear at READY, clean shutdown; evidence exported and verified (186 files). The review made no source change, merge or push; the disposable review volume is retained.

### Review r6 — 2026-12-15 (`review/OSE-211-r6`)

Focused independent high-tier review of `95287c2..107cb79`: **VERIFIED; R211-10 is closed and phase 2 passes independent review.** `run_line` now sizes and splits the `cat` routing copy exactly as `run_job` does. The 33- and 50-word forms reach the external path; the 51-word form reaches `pr_argv_parm`, which deterministically returns `E2BIG` on the valid 50th argument before it could inspect the following unterminated slot. The 52-word form remains fail-closed in the built-in refusal. Boundary host tests cover 33/50/51/52, the required guest check covers 33/50/51, and the compatibility row matches the implementation.

The focused privileged-surface check found no regression from r5: classification remains pure and before `run_builtin`; file-backed `cat` remains the authorized built-in; stream-only `cat` remains the unauthorized child path; the file-backed pipeline refusal is still before checks/spawn; and `auth_end` remains before job setup. No authorized window was widened and no child can start with JSCBAUTH set.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 95287c2..107cb79` RC 0; changed-added-line password-value scan found no values. Focused `test_omvscmd.py` RC 0, 16 tests OK (1 unrelated cache-dependent skip); focused `test_process.py` RC 0, 10 OK. The full host invocation ran 514 tests with 20 cache-dependent skips and one infrastructure failure: TDM GCC exited `0xC0000005` while compiling `test_process_pure_parts`; that exact test passed immediately before and after the suite, so this is not a product failure. Author guest evidence inspected: utilities run `20261215T121007Z-60170` RC 0, 28/28 including the new boundary oracle; OSE-101 run `20261215T122434Z-60658` RC 0, 61/61. No independent guest rerun, source mutation, merge or push. Human owns merge.
