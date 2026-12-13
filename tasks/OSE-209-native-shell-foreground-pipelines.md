# OSE-209 — Production foreground pipelines in the native shell
Status: MERGED (2026-12-13 as `400d229`; phase 1 VERIFIED r3 `e8af96b`, phase 2 VERIFIED r7 `c03196c`; guest run `20261213T185026Z-46648` 27/27)
Milestone: post-M2 functionality track (ADR 0014; single-user lab)
Dependencies: OSE-208 (terminal descriptors); OSE-203, OSE-204 (merged); ADR 0013, ADR 0014, ADR 0015 (Accepted 2026-12-12)
Owner: coordinator
Risk: medium (shell syntax and process lifecycle; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-209-native-shell-foreground-pipelines
Guest resources: lease required (see tasks/README.md)
Baseline commit: 67233f5

## Goal and non-goals
Goal: `a | b` (and longer foreground pipelines within the limits) in the production OMVS shell, replacing the test-build `_pipe` built-in as the way users connect programs. ADR 0014 decision 1 moves this before M4, as to timing only; OSE-204's pipe protocol, limits and safety decisions are unchanged. Two phases, each reviewed:
- **Phase 1 (design note, no code):**
  - syntax: `|` in the OSE-104 tokenizer, its interaction with quoting, `&`, `wait`, `$!` and built-ins (a built-in in a pipeline: refuse, or define);
  - spawn order and failure handling, generalised from `_pipe` (spawn the reader first; on a refused stage close the handles so started stages see EOF or `EPIPE`; OSE-204 design §5);
  - reaping as each stage ends, status of the pipeline (the last stage's, as POSIX without `pipefail`), and what the shell prints for an ABENDed stage;
  - attention during a foreground pipeline (absorbed as for `wait`, OSE-203 §3), and `exit` with a pipeline running;
  - **the one-instance-per-module rule** (ADR 0013 decision 4): `cat | cat` is refused today. Keep and document it, or propose the loading change it would need (its own review);
  - limits: 8 slots and 4 shell pipes give at most 5 stages; the message when exceeded;
  - stages whose fd 0 or fd 1 is the terminal rely on OSE-208.
- **Phase 2 (only after review and the human's approval):** the shell changes and guest tests. Remove or keep `_pipe` as a test-build tool, as the design decides.

Non-goals: redirection to files (needs M-5 for child file access; a separate card); background pipelines and job control; `pipefail`; signals; any SVC 244 window while a stage is unreaped (ADR 0013 rule 1 applies unchanged).

## Interface versions this card builds on (from M2)
- **Process contract:** ADR 0013 decision 3 with OSE-204's descriptor extension: `ose_spawn(…, fds)` consumes a pipe handle passed in `fds[0]` (read end) or `fds[1]` (write end), `fds[2]` the terminal; `ose_waitpid(-1, …)` to reap as each ends (`src/process/process.h:186-200`).
- **Shell pipe API:** `ose_pipnew(&rd, &wr)` and `ose_pipcls(h)`, at most 4 live pipes, `EMFILE` beyond (`src/process/process.h:193-197`); the shell pipe table and object `OSEPIPE1`, 4096-byte ring, in `src/ipc/osepipe.h` (unchanged).
- **Descriptor map `OSEFDM01`** (word 3), as OSE-204 defined it; the terminal mapping from OSE-208.

## Inputs and primary references
Spec §3.1, §3.5; ADRs 0012–0015; OSE-104 tokenizer (`src/omvs/omvsline.c`, `omvsargs.c`); OSE-203/204 design notes; `run_pipe` in `src/omvs/omvs.c` as R0; `docs/research/2026-12-11-m2-comparison-and-storage-budget.md`.

## Allowed files / interfaces
Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: `src/omvs/`, `src/process/` and `src/ipc/` only where the reviewed design names them, guest and host tests, `docs/compatibility.md`. Nothing else without asking.

## Reuse check
Full evaluation at phase 1 (a shell parser feature). R0: the OSE-104 tokenizer and `_pipe`. ADR 0014 decision 7 keeps `mrsh` as a later frontend experiment, not a candidate here; record the parsers looked at and the decisive reason.
- **Done (phase 1, rework r1):** full evaluation in the design note §11; R0 + R4 (`sh_stages`) selected; mrsh, dash, BusyBox `ash`, OpenBSD `ksh` rejected at desk review from pinned primary sources (licence text, parser includes, size, 8-character names); register section "Shell pipeline syntax (OSE-209 phase 1)" in `docs/research/reuse-candidates.md`.

## Acceptance tests (commands and expected outcomes)
1. Phase 1 note reviewed; the human approves phase 2.
2. Host tests: tokenizer cases (quoted `|`, empty stage, trailing `|`, too many stages), spawn-failure cleanup order. `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0.
3. Guest, under a lease: a two-stage and the maximum-stage pipeline move a 64 KiB pattern intact (sha256 on both ends); a refused stage leaves no live pipe and the started stages end with EOF or `EPIPE`; an ABENDed stage; attention during the pipeline; `_pstatus` shows live pipes 0 and pipe bytes 0 after each case, and free storage back to its level apart from documented abnormal-end residue.
4. OSE-203, OSE-204 and M1 guest suites still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED.

## Escalation triggers
- The design needs to change ADR 0013's binding or one-instance rule, OSE-204's protocol, or the authorization rule.
- A pipeline stage can run while the shell holds JSCBAUTH.

## Handoff
### Phase 1 — 2026-12-13 (coordinator)
- **Changed files:** `docs/research/2026-12-13-foreground-pipelines-design.md` (new), `docs/research/README.md`, `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`.
- **Sources read:**
  - Shell at baseline `67233f5`: `src/omvs/omvs.c` (all), `omvsline.c`, `omvsargs.c`, `omvsexec.c` (steps 1–4); `src/process/process.h`, `prtab.c`, `prspawn.c` (`room`, `ose_waitpid`).
  - Design notes OSE-203 (§1, §3–§5), OSE-204 (§3–§5, "Not settled here"), OSE-208 (D2, §7), the storage budget, and OSE-210's verified note (`task/OSE-210-omvs-style-full-screen-terminal`, review r3 `d2fa9a7`).
  - ADR 0013.
  - GC28-0683-3 txt:1790-1877 (LOAD of a non-reusable module; DELETE and the responsibility count).
  - POSIX Issue 7 2018 (IEEE Std 1003.1-2017) Shell Command Language page, opened 2026-12-13. The §2.9.2/§2.12 part came back only as a summary, so the note labels its four POSIX rules "not quoted", and phase 2 quotes them.
- **Design in brief:**
  - An unquoted `|` splits stages under OSE-104 quoting. Every external command line without `&` is a foreground job; decision P1 (a) makes simple commands one-stage jobs.
  - Checks come before any spawn: syntax, built-ins, registry, duplicate modules, free slots and pipes.
  - Stages are spawned right to left. A refused stage closes the shell's handles: the stages to its right get EOF, and those to its left are not started.
  - A new `ose_waitset` reaps only the job's pids, as each ends, so background children stay for `wait`.
  - Exit status is the last stage's. M1's messages are printed per abnormal or nonzero stage.
  - Attention is absorbed, and the first stage's terminal `read` gets `EINTR`. At most 5 stages.
  - The one-instance rule is kept. The LOAD-based change is described and left to its own card (H-L1).
  - The job is defined as OSE-210's generations expect. Every stage has a `TTY` fd 2, so OSE-210's interrupt reaches every stage.
- **Found while designing (for the reviewer):**
  1. **P-7:** commands typed without `&` still run through M1's on-task `ext_run`, although OSE-203 §3 said "spawn plus wait". So libose fds 0–1 are `EBADF` for them, and OSE-210's RUNNING state cannot poll them. This is decision P1.
  2. `_pipe` reaps with `ose_waitpid(-1)`, which would steal background children from `wait $!` if copied into a production foreground loop. Hence `ose_waitset`.
  3. MVS gives a new copy for every LOAD of a non-reusable module (GC28-0683-3 txt:1851). The one-instance limit comes from OSE's own checks, not from MVS. Which copy a DELETE by name affects with two copies is not documented (H-L1).
- **Commands run:** `python scripts/check_repo.py` and `git diff --check` (results in the commit). Documentation only; no host or guest test in phase 1.
- **Tests not run:** none planned for phase 1. H-F1 (5 concurrent children) and H-F2 (latency) are phase 2 guest measurements.
- **Decisions for the human:** P1, simple commands as one-stage jobs. (a) is recommended.
- **Escalation triggers:** none reached. No change to ADR 0013's binding or one-instance rule, OSE-204's protocol or the authorization rule. No stage can run while JSCBAUTH is held.
- **Next action:** independent high review of the note; then the human's approval of phase 2 and decision P1.
- **Usage/cost:** see `tasks/usage.jsonl`.
### Human decision — 2026-12-13
- **P1: (a).** Every external command line without `&` is a foreground job; a simple command is a one-stage job (spawned with fds 0–2 the terminal, then waited for). The costs stated in the note §7 are accepted: one slot and the 512 KiB floor per command, `EINVAL` for a word containing a double quote, and M1 guest oracles updated in phase 2 with the reason for each.

### Rework r1 — 2026-12-13 (coordinator)
Review r1 (`c62f53e`) merged into the branch. It was based on `83b5912`, before the P1 commit `d85407e`; the `docs/status.md` conflict was resolved to the review's row.
- **R209-1 (`&` in a pipeline):**
  - `sh_stages` now recognises every unquoted `&`. A trailing `&` on a one-stage line is the background command, as today. A trailing `&` on a line with `|` is `SH_PIPE_BGPIPE`. Every other unquoted `&` is `SH_PIPE_AMP`, a syntax error: leading, middle, adjacent (`a&|b`, `a|&b`, `a&b`), doubled (`&&`), or anywhere in a line with `|`. A quoted `&` is a word character.
  - The scan applies to every line except `_` hooks, built-ins included. `echo a&b` is now refused, where M1 printed `a&b`; this is a listed divergence.
  - The table in note §2 has all those rows; phase 2's host tests take them. The guest suites type `&` only at the end of a line, so no guest oracle changes.
- **R209-2 (bounded start-up failure):**
  - After a refused spawn, the shell polls the started stages (`ose_waitset` with `PR_WNOHANG`, plus `usleep`) for at most `T_end` = 5 s. Then it ends only this job's live stages with a new `ose_end_set(pids, n)` and reaps them. The status is 126/127.
  - `ose_end_set` sets `FORCED` only on the pipes given to the listed children (a new `spt_force_set`). It first checks that no end of those pipes is held outside the list; if one is, it ends nothing (`EBUSY`).
  - This keeps OSE-204's force rationale: no live holder of a forced pipe remains, so no POST is needed. Background children are untouched. **It is raised for the reviewer under the card's escalation trigger "OSE-204's protocol"**; the note argues the protocol itself (flags, CS, wake) is unchanged.
  - The limit is now explicit (note §5): the peers of an ended or ABENDed stage are not made to end. A writer that ignores `EPIPE` runs on, because there is no `SIGPIPE`.
  - OSE-210 F1's forced end should use `ose_end_set` over the job, not `ose_end_all`.
  - New guest case F-E: a started right stage that does not read (`piper r sleep=600`), with a background child that must survive.
- **R209-3 (reuse):**
  - Full ADR 0012 evaluation in note §11. The evidence was read from shallow clones of each primary repository, made 2026-12-13 outside the repository (the web hosts for dash and BusyBox refused automated fetches): mrsh `4c815987`, dash `0a896bfc`, BusyBox `cbd1f58e`, OpenBSD `src` `8ce620f9`.
  - The note records for each: licence text at the pin, parser separability (its includes), size and fit. mrsh's parser is separable and MIT-licensed, but its 103 `mrsh_` externals collide at 8 characters (groups of up to 20). It is the named first candidate for M4.
  - The register is updated (`docs/research/reuse-candidates.md`, ADR 0012 decision 7(e)). That file is not in phase 1's allowed list; ADR 0012 decision 7(e) and R209-3 require it.
- **Commands run:** `git clone --depth 1` of the four repositories into the session scratchpad (text read with `sed`/`grep`/`wc`; nothing built or executed); `python scripts/check_repo.py` and `git diff --check` (results in the commit).
- **Not run:** no host or guest test (documentation only).
- **Next action:** focused review of the rework, including the `ose_end_set` escalation question.
### Review r2 range — 2026-12-13 (coordinator)
- Review r2 (`baccd3e`) examined `67233f5..d85407e`, which ends before rework r1 (`d9ac89f`); its R209-1..3 text repeats r1's. It was merged to keep the record (conflicts in `docs/status.md`, this card's Status line and `tasks/usage.jsonl` resolved in favour of the rework; usage attempts renumbered so the author's rework entry is attempt 4).
- No design change in response: rework r1 already addresses each point (note §2 `&` rule and table; §4 `T_end` and `ose_end_set`, §5 limits, guest case F-E; §11 full evaluation and the register section).
- **Next action:** focused review of `d85407e..` this commit, i.e. the rework itself.
### Human decisions — 2026-12-13 (after review r3)
- **Phase 2 approved** ("I approve 209 phase 2").
- **OSE-204 protocol extension approved** explicitly, as review r3 required: `ose_end_set`/`spt_force_set`, a second forced-end path for live children, limited to one foreground job. The conditions are review r3's: check the live job set before any change; if an end of a selected pipe is held outside the set, refuse before any change; set `FORCED` on every selected pipe before the first DETACH; treat a nonzero DETACH as fatal; host and guest tests prove that no target is left and no background child is ended or reaped.
### Phase 2 — 2026-12-13 (coordinator)
- **Changed files** (`e8af96b..` this commit):
  - Shell: `src/omvs/omvs.c`, `omvs.h`, `omvsargs.c`, `omvsline.c`, `omvsreg.c`.
  - Process and IPC: `src/process/process.h`, `prtab.c`, `prspawn.c`; `src/ipc/osepipe.h`, `osepipe.c`.
  - Tests: `tests/guest/pipe/` (new: `pipe_guest.py`, `run.sh`); `tests/guest/ipc/pipet.c`, `tests/guest/omvs/build.sh`, `omvs_guest.py`; `tests/host/c-ipc/test_osepipe.c`, `c-omvs/test_omvsenv.c`, `test_omvsreg.c`, `c-process/test_process.c`; `tests/host/test_ipc.py`, `test_omvscmd.py`, `test_omvsreg.py`, `test_process.py`, `test_pipe_guest.py` (new).
  - Docs: `docs/compatibility.md`, `docs/status.md` (this row), this card, `tasks/usage.jsonl`.
- **Names.** cc370 keeps external names unique only in 8 characters, so the design's names are shortened: `ose_waitset` → `ose_wset`, `ose_end_set` → `ose_endset`, `spt_force_set` → `spt_fset`. The design note keeps the long names; the code comments give both.
- **What was built** (design note §2–§10):
  - `sh_stages` (one scan: quotes, the `&` rule, `|` split, at most 5 stages) and `sh_jobchk` (built-in, not found, duplicate module, room), both pure and host-tested on the full §2 table.
  - `run_job`: checks before any spawn; `auth_end`, then stages spawned right to left (fds `{rd|0, hold|1, 2}`); on a refusal the shell closes its handles, polls `ose_wset(WNOHANG)` for `T_end` = 50 × 100 ms, then `ose_endset` on the job's live pids; a blocking `ose_wset` loop; M1 messages per stage; status of the last stage, 126/127 after a refusal.
  - Every typed external command without `&` is a one-stage job (P1 a); the shell no longer calls M1's `ext_run`.
  - `ose_wset` reaps only the listed pids. `ose_endset` follows review r3's conditions in this order: validate every pid (`ECHILD`), `spt_fset` checks every end of every selected pipe and refuses with `EBUSY` before any change, `FORCED` on all of them, then DETACH per stage (`end_one`, shared with `ose_end_all`); a nonzero DETACH makes the shell call `proc_fatal`.
  - Test hook `_job` prints the last job's record (`OMVST JOB N= REF= END= T= ST= SP= WT= PIDS …`). Copier mode `c` in `pipet.c` (modules PIPEC1–3) for middle stages.
- **Guest oracle changes caused by P1 (a)** (`tests/guest/omvs/omvs_guest.py`), each because the command now goes through `ose_spawn` instead of `ext_run`:
  - br14: `br14: not started: module not in the OSE library`, refusal errno `EACCES` (step 1 of OSE-103's check, reached through the spawn path).
  - The preloaded-module case: `hello: not started: a module of that name is already loaded`, `EACCES`.
  - `envt`: one more imported variable (`PWD`, added by `ose_spawn`), so IMPORTED/CHANGED 3 and status 3; 2 in the unset case.
  - REFUSED words are compared with their quotes removed (the job prints the split word).
- **Commands run** (snapshots from the main checkout, `OSE_SNAPSHOT_DIR`; leases taken and released by each `run.sh`):
  - `tests/guest/pipe/run.sh` run `20261213T161935Z-38034`: RC 1, 25/27. Two driver faults fixed: the F-P duplicate-module message wraps at 80 columns (regex), and F-I judged by stage report lines that were not shown (now judged by the job record and `_pstatus`; the lines are a measured item).
  - Chain, all RC 0, `ok=True`: pipe `20261213T163729Z-38248` (27/27 required); omvs (OSE-101) `20261213T165227Z-38386`; process (OSE-203) `20261213T170438Z-38524`; ipc (OSE-204) `20261213T171717Z-38662`; tty (OSE-208) `20261213T173055Z-38800`; m1 (OSE-105) `20261213T173920Z-38938`. Evidence is in `artifacts/evidence/ose-*/guest/runs/<id>/` of the main checkout.
  - Host: `python -I -m unittest discover -s tests/host -p "test_*.py"` with the worktree's partial `artifacts/` moved aside (it holds a copied toolchain and `ufsd` cache for the build, which made cache-dependent tests run against an incomplete tree): RC 0, 460 tests, OK, 16 skipped.
  - `python scripts/check_repo.py` and `git diff --check` (results in the commit).
- **Results against the acceptance tests:**
  - (2) host: done, above.
  - (3) guest (storage: see the F-E finding below): F-2 and F-5 move 64 KiB intact (sha256 at both ends and of the pattern); F-R left, middle and last; F-E (the shell ends only the started stage after `T_end`; the background child survives and `wait $!` reaps it); F-A first, middle and last stage ABEND; F-B; F-I pipe-only and terminal reader (`EINTR`); F-S; after every case no child, no live pipe, no pipe bytes; storage back to its level apart from the F-E residue.
  - (4) OSE-203, OSE-204, OSE-208, M1 and OSE-101 suites pass.
- **Measured (for the reviewer and OSE-210):**
  - H-F1 holds: 5 concurrent stages; 5-stage 64 KiB job waited 182713 µs (241937 µs in run 1).
  - H-F2: one-stage `hello` spawn about 12.4–13.0 ms, wait about 12.3–13.2 ms. The first sample's 2.0 s wait includes a full-screen `MORE` hold (`ft0-more` screen), not the job.
  - `T_end` was never reached by cooperative stages: they ended in 1 tick (100 ms) in both runs.
  - F-E residue: TOTALK 264 KiB, FREEK (largest free block) 480 KiB lost. **Finding, open for the reviewer:** the storage budget gives 436 KiB per forced end, as a largest-block figure. The driver compared the TOTALK loss (264) with 436, so `storage` passed; compared like for like, the largest block lost 44 KiB more than the budget documents. Acceptance 3 ("apart from documented abnormal-end residue") is therefore met for TOTALK only. The budget is outside this card's files and was not changed; the driver comparison is left as is so the record matches the run.
  - **Finding (F-I):** the stages' terminal lines written after an attention, until the next prompt, were lost in run 1 and shown in run 2. The job itself ends correctly in both. Recorded as a limit in `docs/compatibility.md` (Attention row); same cause class as OSE-208 finding 4.
- **Escalation triggers:** the OSE-204 extension was raised and approved (above); nothing else. No change to ADR 0013's binding or one-instance rule or to the authorization rule. Every typed command runs after `auth_end`, and F-S checks JSCBAUTH clear inside a command.
- **Next action:** independent high review of phase 2, including the approved `ose_endset`/`spt_fset` extension against review r3's conditions. Then OSE-210 phase 2 can follow the merge.
- **Usage/cost:** see `tasks/usage.jsonl`.
### Human decision — 2026-12-13 (after review r4)
- **Revise the forced-end largest-block figure to 480 KiB** ("Revise to 480"), in the storage budget note and this card's design note, both outside phase 2's allowed files; the guest check is gated on it.
### Rework r4 — 2026-12-13 (coordinator)
Review r4 (`d899d40`) fast-forwarded into the branch.
- **R209-4 (storage oracle compared unlike metrics):**
  - The budget's 436 KiB was the average of one event in which two children were forced together (largest block 872 KiB lower). One forced end measured 480 KiB in all four runs (`20261213T161935Z-38034`, `20261213T163729Z-38248`, review `20261213T182511Z-43240`, and `20261213T185026Z-46648` below): from one free block of 7288 KiB to 7024 KiB total and 6808 KiB largest. The residue is 264 KiB, and it splits off a further 216 KiB fragment. So the largest-block loss is not proportional to the number of children ended.
  - `docs/research/2026-12-11-m2-comparison-and-storage-budget.md`: new §2 row for one forced end (264 / 480, runs listed); §3 residue row now gives 480 KiB as the bound the spawn floor depends on; the exhaustion estimate becomes about **14** forced ends ((7372 − 512) / 480), was 15; the spawn threshold text names both cases. 512 KiB is still above every measured largest-block loss.
  - `docs/research/2026-12-13-foreground-pipelines-design.md` §4 (cost of `ose_endset`) and §9 (residue, acceptance 3) now say 480 KiB of the largest block and 280 KiB total, with both figures checked.
  - `tests/guest/pipe/pipe_guest.py`: `after_case(s, label, before, allow=(TOTALK, FREEK))` checks the total-free loss and the largest-block loss each against its own bound. `END_RESIDUE = (280, 480)` for F-E and the three F-A cases; `(0, 0)` for every other case, so a largest-block loss now fails a normal case too.
  - `tests/host/test_pipe_guest.py`: `test_storage_gates_total_and_largest_block_separately` runs `after_case` with stub probes on the F-E figures. It passes at (264, 480), and fails at 481 largest, at 281 total, and under the pre-r4 bound pair (280, 436). Any loss fails a normal case. `test_residue_bounds_are_the_budgets` ties the constants to the budget text and the four residue cases.
- **Commands run:**
  - `tests/guest/pipe/run.sh` run `20261213T185026Z-46648` (lease taken and released by the script): RC 0, 27/27, `storage_ok` true for all 13 cases under the new rule; F-E lost 264 total and 480 largest; F-A cases lost 0 and 0.
  - `python -I -m unittest discover -s tests/host -p "test_*.py"` with the worktree's partial `artifacts/` moved aside (results in the commit message); `python scripts/check_repo.py`; `git diff --check`.
- **Not rerun:** the OSE-101/203/204/208/105 suites. No source under `src/` changed in this rework, only the guest driver, host tests and documents.
- **Next action:** focused review of R209-4.
### Rework r5 — 2026-12-13 (coordinator)
Review r5 (`c45f1a7`) fast-forwarded into the branch. It closes R209-4 for F-E.
- **R209-5 (caught ABENDs got the forced-end allowance):** rework r4 gave `(280, 480)` to F-E and to the three F-A cases. A caught ABEND (`try()` returns into the shell) lost 0 KiB on both figures in every measured run (budget §2), and the human's decision covered forced ends only. Now there are two policies in `tests/guest/pipe/pipe_guest.py`: `FORCED_RESIDUE = (280, 480)` for F-E, and `CAUGHT_RESIDUE = (0, 0)` for F-A1–3. Every other case keeps the default `(0, 0)`.
  - `tests/host/test_pipe_guest.py`: `test_caught_abend_allows_no_residue` checks that F-A fails on the F-E residue, on fragmentation alone (largest block lower, total unchanged) and on 1 KiB of total. `test_residue_bounds_are_the_budgets` ties each policy to its budget row and checks that only F-E has an allowance.
  - Design note §9 states the two policies.
- **Commands run:**
  - Host tests (results in the commit message); `python scripts/check_repo.py`; `git diff --check`.
  - The new rule applied offline to the saved `result.json` of run `20261213T185026Z-46648` (`totalk_loss`/`freek_loss`): all 13 cases pass (F-E 264/480, F-A 0/0).
- **Not run:** no new guest run. Only the oracle got stricter, no source changed, and the saved run already shows the F-A cases at 0/0.
- **Next action:** focused review of R209-5.
### Rework r6 — 2026-12-13 (coordinator)
Review r6 (`52d1939`) fast-forwarded into the branch. It closes R209-5 in the code and the oracle.
- **R209-6 (design note §9 contradicted the acceptance rule):** the sentence that gave a caught stage ABEND "0–280 KiB per abnormal end, EXP-004" now says what the budget §2 says. A caught ABEND left 0 KiB on both figures in every measured run, and acceptance 3 requires 0/0. EXP-004's 280 KiB is for an uncaught end, which in the prototype is only an ABEND outside `try()` and ends the shell (OSE-203 `p_abend_outside`), so it does not apply to a stage. The forced-end figures (480 KiB largest block, 280 KiB total) are unchanged.
- **Commands run:** full host suite with the worktree's partial `artifacts/` moved aside (results in the commit message); `python scripts/check_repo.py`; `git diff --check`. Documentation only; no guest run.
- **Next action:** focused review of R209-6.

## Independent review and gate result

### Review r1 — 2026-12-13 (`review/OSE-209-r1`)

Independent high review of `67233f5..83b5912`: **changes requested; phase 2 remains closed.** P1 option (a), making simple external commands one-stage foreground jobs, is the right direction: it gives standalone programs the same terminal descriptors and process lifecycle as pipeline stages and supplies the foreground-job object OSE-210 needs. The right-to-left construction, job-scoped wait set, last-stage status, five-stage limit and retained one-instance rule otherwise fit the accepted OSE-203/204/208 contracts. Three gaps must be resolved before the human decides P1 and opens phase 2.

- **R209-1 (P2), `docs/research/2026-12-13-foreground-pipelines-design.md:42-65`: the stated `a & | b` syntax error has no rule that can produce it.** `sh_stages` is specified to recognize only quotes and unquoted `|`, while `sh_split` treats `&` as an ordinary word; the separate rejection covers only an `&` at the end of the whole line. Thus `a & | b` becomes stage argv `{"a", "&"}` and can be spawned, contradicting the table. Define rejection of every unquoted `&` anywhere in a pipeline and add leading, middle, trailing, adjacent and quoted-ampersand host cases.
- **R209-2 (P2), `docs/research/2026-12-13-foreground-pipelines-design.md:107-117,139-149`; this card:43-46: refused-spawn cleanup assumes EOF/EPIPE makes every already-started stage terminate.** Closing the shell's retained handles wakes pipe operations, but an arbitrary registered stage may ignore its input, loop after EOF, or continue after `EPIPE`. The design then enters an unbounded `ose_waitset`, explicitly has no forced end in line mode, and may never return from a failure caused by the shell's partial startup. Define a job-scoped cancellation/end policy (without reaping or ending unrelated background children), or preclude partial startup failures strongly enough to prove the wait terminates. Test a started right-hand stage that does not read its pipe, not only cooperative filters. The same limitation should be explicit for peers after an ABEND.
- **R209-3 (P2), `docs/research/2026-12-13-foreground-pipelines-design.md:201-204`; this card:39-40: the required ADR-0012 full parser evaluation was not completed.** The note names mrsh, dash, BusyBox ash and pdksh/OpenBSD ksh but says they were not evaluated in code, provides no primary-source URLs or licence evidence, does not assess their parser separability/audit and patch surface against the fit criteria, and adds no entry to `docs/research/reuse-candidates.md` despite ADR 0012 decision 7(e). A desk rejection needs no compile probe, but it still needs the full recorded primary-source evaluation and register update required by ADR 0012 decisions 3, 4 and 7.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 67233f5..83b5912` RC 0; unrestricted `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 449 tests OK and 16 skipped. The initial restricted suite was discarded because sandboxed compiler processes failed with WinError 623 and local Git-clone tests could not access their temporary repositories; the unrestricted repeat passed. Changed-range password-value scan found 0 values, and the five changed files match phase 1's allowed list. GC28-0683-3 lines 1851-1853 and 1868-1875 support P-11/P-12; the public Issue 7 pipeline text independently supports connection, wait and last-stage-status rules. No guest run, lease, authorized execution, code mutation, merge or push.
### Review r2 — 2026-12-13 (`review/OSE-209-r2`)

Independent high review of `67233f5..d85407e`: **changes requested; phase 2 remains closed.** The human's P1(a) decision is clear and consistent with the foreground-job model: simple external commands become one-stage jobs with terminal descriptors and the same lifecycle as pipeline stages. The decision-only delta after `83b5912` does not, however, resolve the three independently reproduced design gaps below.

- **R209-1 (P2), `docs/research/2026-12-13-foreground-pipelines-design.md:42-65`: the stated `a & | b` syntax error still has no rule that can produce it.** `sh_stages` recognizes quotes and unquoted `|`, `sh_split` treats `&` as an ordinary word, and the separate rejection covers only an `&` at the end of the whole line. Thus the specified parser can form stage argv `{"a", "&"}` instead of rejecting the line. Define rejection of every unquoted `&` in a pipeline and cover leading, middle, trailing, adjacent and quoted ampersands in host tests.
- **R209-2 (P2), `docs/research/2026-12-13-foreground-pipelines-design.md:107-117,121-149`; this card:43-46: partial-start cleanup still assumes EOF/EPIPE makes every started stage terminate.** Closing retained handles wakes pipe operations, but an arbitrary registered program may ignore input, loop after EOF, or continue after `EPIPE`. The shell then enters an unbounded `ose_waitset`, while the design expressly has no forced end in line mode. Define a job-scoped cancellation/end policy that cannot affect unrelated background children, or preclude partial-start failures strongly enough to prove termination. Test a started right-hand stage that does not read its pipe, and state the corresponding limit for peers after an ABEND.
- **R209-3 (P2), `docs/research/2026-12-13-foreground-pipelines-design.md:201-204`; this card:39-40: the required ADR-0012 full parser evaluation remains incomplete.** The note names mrsh, dash, BusyBox ash and pdksh/OpenBSD ksh while explicitly saying they were not evaluated in code. It gives no primary-source and licence evidence or fit assessment of parser separability, audit surface and patch burden, and it does not add the required result to `docs/research/reuse-candidates.md`. A desk rejection need not compile the candidates, but it must satisfy ADR 0012 decisions 3, 4 and 7(e).

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 67233f5..d85407e` RC 0; unrestricted `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 449 tests OK and 16 skipped. The five changed files match the phase-1 allowed list. The changed-range password-value scan found no values. No guest run, lease, authorized execution, code mutation, merge or push.

### Review r3 — 2026-12-13 (`review/OSE-209-r3`)

Focused independent high review of `d85407e..2d364b6`: **VERIFIED; R209-1..3 are closed.** Phase 1 is technically complete, but phase 2 remains closed at the separate escalation gate below.

- **R209-1 closed.** One quote-aware scan now owns `|` and `&` classification for every non-hook line. It accepts only a trailing unquoted `&` on a one-stage line, distinguishes a trailing background-pipeline request, rejects every other unquoted placement, preserves quoted ampersands and gives phase 2 a complete host-test table.
- **R209-2 closed.** A refused partial start closes retained handles, gives cooperative stages five seconds to finish, then ends and reaps only the job set. F-E covers a non-cooperative started stage and a concurrent background child that must survive; the peer-after-ABEND limitation is explicit.
- **R209-3 closed.** The ADR-0012 full evaluation now records pinned primary sources, licence evidence, parser coupling, target fit, rejection reasons and reconsideration triggers, and updates `docs/research/reuse-candidates.md`. An independent shallow clone confirmed mrsh's pin, MIT licence, parser/AST sizes and separation of the parser from the fork calls in the executor; mrsh remains the first M4 candidate but is disproportionate for this scanner.

**Escalation ruling — OSE-204 protocol change: yes.** OSE-204's accepted stale-waiter proof states that only `ose_end_all` DETACHes live children, that it ends every child, and that every live pipe is marked `FORCED` before the first DETACH. `ose_end_set`/`spt_force_set` add another live-child DETACH path and replace that global invariant with a checked ownership-set invariant. The byte-ring flags, CS operations and wake algorithm are unchanged, but the forced-end lifecycle protocol and its safety proof are extended; the card's OSE-204 escalation trigger is therefore reached.

The proposed replacement invariant is sound at design level: validate the live job set before mutation; reject the operation before mutation if any end of a selected pipe is held outside that set; mark every selected pipe `FORCED` before the first DETACH; treat any nonzero DETACH result fatally; and prove through host and guest tests that no target remains and no background child is ended or reaped. **Reviewer approval is granted for implementing this reviewed design, conditional on explicit separate human approval of the OSE-204 protocol extension.** Until that approval is recorded, OSE-209 phase 2 remains closed and OSE-210 phase 2 continues to wait.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check d85407e..2d364b6` RC 0; unrestricted `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 449 tests OK and 16 skipped. The five changed files are the design, reuse register and project records; the register exception is required by ADR 0012 decision 7(e). The changed-range password-value scan found no values. Primary remote pins for mrsh, dash and BusyBox matched; no guest run, lease, authorized execution, code mutation, merge or push.

### Review r4 — 2026-12-13 (`review/OSE-209-r4`)

Independent high review of phase 2, `e8af96b..aa8e6da`: **changes requested; phase 2 is not VERIFIED.** The implementation otherwise follows the approved design and the separately approved OSE-204 protocol extension. `spt_fset` validates the complete ownership set before mutation and forces every selected pipe before a DETACH; `ose_endset` validates and de-duplicates the complete job set before mutation, ends and reaps only that set, and treats a failed DETACH as fatal. `run_job` closes retained handles before its bounded grace period, invokes the job-scoped end path only after the latch opens, never opens an authorized window while a child exists, and checks JSCBAUTH at the required boundaries. Background children survived and were reaped independently in both author and reviewer runs.

- **R209-4 (P2), `tests/guest/pipe/pipe_guest.py:84,179-190`; `docs/research/2026-12-11-m2-comparison-and-storage-budget.md:62,66-68`: the storage acceptance oracle compares unlike metrics and passes a result outside the documented bound.** `FORCED_MAX_K = 436` is explicitly the largest-free-block loss on which the contiguous 512 KiB spawn-floor analysis depends, but `after_case` applies it only to `TOTALK`; `FREEK` is recorded and ignored. The author run and independent run both measured TOTALK loss 264 KiB and FREEK loss 480 KiB, so `storage` reports true even though the like-for-like largest-block loss exceeds the documented bound by 44 KiB. Acceptance 3 is therefore not established. Gate FREEK against a justified largest-block bound (and TOTALK against its own bound), or revise the budget from reviewed evidence, then make the acceptance result and claims use those same metrics.

Independent guest run `20261213T182511Z-43240` on fresh leased volume `ose-review-209-r4`: RC 0, 27/27 checks, clean shutdown, 837 seconds; all build hashes match the author run. It independently reproduced `fe_residue = {totalk: 264, freek: 480}`. The lease was released and no container remains; the disposable volume is retained. Unrestricted `py -3.10 -I -m unittest discover -s tests/host -p "test_*.py"` RC 0 (460 tests, 16 skipped); `python scripts/check_repo.py` RC 0; `git diff --check e8af96b..aa8e6da` RC 0. The changed-range scan found no password values (one ADMIN username reference only). No merge, push or shared guest mutation.

### Review r5 — 2026-12-13 (`review/OSE-209-r5`)

Focused high review of `d899d40..ccddbfc`: **changes requested; R209-4 is closed for F-E, but phase 2 is not VERIFIED.** `after_case` now computes TOTALK and FREEK losses independently, gates each against the corresponding tuple member, and the negative host cases fail at 281/481 and under the former 436 KiB FREEK limit. The human-approved 480 KiB forced-end figure is supported by four identical F-E measurements, and the budget's 14-end extrapolation is labelled as such. Saved guest run `20261213T185026Z-46648` is internally consistent: RC 0, 27/27, clean shutdown, F-E 264/480, all normal and caught-ABEND cases 0/0.

- **R209-5 (P2), `tests/guest/pipe/pipe_guest.py:340-371`; `docs/research/2026-12-13-foreground-pipelines-design.md:207-208`; `docs/research/2026-12-11-m2-comparison-and-storage-budget.md:43,49,63`: the rework also gives the forced/uncaught-end `(280, 480)` allowance to all three caught-ABEND F-A cases.** The budget distinguishes these paths: every measured caught ABEND returned through `try()` with 0 KiB loss in both metrics, while 480 KiB is measured only when a task is forcibly ended and 280 KiB comes from uncaught ends. The human decision revised the **forced-end** largest-block figure; it did not establish 480 KiB as a caught-ABEND allowance. As written, a new 480 KiB fragmentation regression in F-A would pass acceptance 3, and the new host test requires that weakening. Use a separately justified caught-ABEND tuple (0/0 matches all current evidence), keep `(280, 480)` for F-E, and test the two policies independently; alternatively record and obtain an explicit human decision to weaken the caught-ABEND gate despite the evidence.

Checks: focused `py -3.10 -I -m unittest discover -s tests/host -p test_pipe_guest.py` RC 0, 10 tests; unrestricted full host suite RC 0, 462 tests OK and 16 skipped; `python scripts/check_repo.py` RC 0; `git diff --check d899d40..ccddbfc` RC 0; changed-range password-value scan found none. No new guest run was needed because no production source changed and the saved run exercises the revised oracle. No lease, merge or push.

### Review r6 — 2026-12-13 (`review/OSE-209-r6`)

Focused high review of `c45f1a7..3d73927`: **changes requested; R209-5 is closed in the code and oracle, but phase 2 is not yet VERIFIED.** `FORCED_RESIDUE = (280,480)` is now used only by F-E; `CAUGHT_RESIDUE = (0,0)` is used by F-A1–3, and every other case retains the default 0/0. Independent boundary replay confirms that the forced measurement passes only its policy and that a caught case fails on the F-E residue, fragmentation alone, or 1 KiB total loss. The saved run's 13 cases therefore pass the stricter rule without a new guest run.

- **R209-6 (P3), `docs/research/2026-12-13-foreground-pipelines-design.md:207-208`: the design still says a stage whose ABEND is caught by `try()` may leave 0–280 KiB, citing EXP-004, immediately before correctly requiring 0/0 for that path.** EXP-004's 280 KiB is an **uncaught** end, while the budget records every caught ABEND as 0/0. This sentence both contradicts the corrected acceptance rule on the next line and overstates its cited evidence. Make it distinguish caught 0/0 from uncaught/forced residue, consistent with the budget and oracle.

Checks: focused `py -3.10 -I -m unittest discover -s tests/host -p test_pipe_guest.py` RC 0, 11 tests; unrestricted full host suite RC 0, 463 tests OK and 16 skipped; `python scripts/check_repo.py` RC 0; `git diff --check c45f1a7..3d73927` RC 0; changed-range password-value scan found none. No guest, lease, merge or push.

### Review r7 — 2026-12-13 (`review/OSE-209-r7`)

Focused high review of `52d1939..e389e0c`: **VERIFIED; R209-6 is closed and phase 2 has independent high review.** Design §9 now states the three paths consistently with the budget and oracle: a stage ABEND caught by `try()` measured and requires 0/0; EXP-004's 280 KiB total-free result is an uncaught end and does not apply to a stage; a forced F-E uses the separately approved 280/480 allowance. The repository-wide wording scan found no remaining current claim that assigns the uncaught or forced allowance to a caught stage; matches outside the corrected design are historical review/usage records.

Checks: `py -3.10 -I -m unittest discover -s tests/host -p test_pipe_guest.py` RC 0, 11 tests; `python scripts/check_repo.py` RC 0; `git diff --check 52d1939..e389e0c` RC 0; changed-range password-value scan found none. The r6 independent full-host result (463 OK, 16 skipped) remains applicable because this range changes only documentation and project records. No guest, lease, merge or push.
