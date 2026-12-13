# OSE-209 — Production foreground pipelines in the native shell
Status: IMPLEMENTED (phase 1 design, 2026-12-13: `docs/research/2026-12-13-foreground-pipelines-design.md`; decision P1 (a) by the human 2026-12-13; awaiting independent high review)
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

## Independent review and gate result
