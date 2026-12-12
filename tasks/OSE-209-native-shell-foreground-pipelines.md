# OSE-209 — Production foreground pipelines in the native shell
Status: BACKLOG (released by the human 2026-12-12; READY when OSE-208 is VERIFIED or MERGED; proposed 2026-12-11 by OSE-205 under ADR 0014 item 8)
Milestone: post-M2 functionality track (ADR 0014; single-user lab)
Dependencies: OSE-208 (terminal descriptors); OSE-203, OSE-204 (merged); ADR 0013, ADR 0014, ADR 0015 (Accepted 2026-12-12)
Owner:
Risk: medium (shell syntax and process lifecycle; no authorized code expected)
Model tier: high
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-209-native-shell-foreground-pipelines
Guest resources: lease required (see tasks/README.md)
Baseline commit:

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
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
