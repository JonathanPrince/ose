# OSE-205 — M2 architecture ADR, measured storage budget and M2 gate review
Status: IMPLEMENTED (2026-12-11; claimed at the human's instruction; independent high review next, then the human's M2 decision)
Milestone: M2 (gate)
Dependencies: OSE-201, OSE-202, OSE-203, OSE-204, OSE-206 (EXP-008); ADR 0014 (accepted 2026-12-11, OSE-207)
Owner: coordinator
Risk: medium (decision document; it sets the direction for M3)
Model tier: high
Reviewer tier: high (independent) and human (M2 gate)
Budget: local-only
Branch: task/OSE-205-m2-architecture-adr-and-gate
Guest resources: none (uses the evidence of OSE-201..204)
Baseline commit: `82c3225`

## Goal and non-goals
Goal: close the spec §5 M2 row with what was measured.
- **Comparison** of the TCB and address-space models from EXP-001..004 and EXP-008: task creation time, private and common storage per process, concurrent capacity, resource recovery on each end type. Every number cites its run id and evidence path.
- **Storage budget:** per process, per pipe, per session, against the guest's private area and CSA/SQA as measured; how many concurrent processes the single-user lab supports.
- **Architecture ADR** (new number) that accepts, revises or supersedes ADR 0009 for M2's result, and states what M3 needs: whether multi-user requires PM-B or PM-C with an authorized launcher, what OSE-017 (M-5 entry) must provide, and which hypotheses (OSE-008 X-1, U-8) remain open.
- **M2 gate table** in `docs/status.md`, like the M1 table: each spec item, its owning task and evidence.
- **ADR 0014 tranche check (item 8):** record that stream-only utilities are blocked on (1) libose terminal descriptors (fds 0–1 mapped to TGET/TPUT when they are not pipes) and (2) production native-shell foreground-pipeline syntax; state the interface versions each needs from M2's process and pipe contracts; and propose each as its own BACKLOG card. No utility card is proposed before both pass their gates.

Non-goals: new experiments or code (open a card if a gap appears); M3 work.

## Inputs and primary references
Spec §3.1, §5; ADRs 0009–0014; OSE-201..204 findings notes, cards and reviews; `docs/research/2026-12-01-execution-model-audit.md`.

## Allowed files / interfaces
The new ADR under `docs/adr/` (and a status line in ADR 0009 if superseded), a findings or budget note under `docs/research/`, `docs/research/README.md`, `docs/status.md` (M2 gate table, this card's row, risks), this card, the two enabling BACKLOG cards under `tasks/` (ADR 0014 item 8), `tasks/usage.jsonl`.

## Reuse check
Lightweight note (documentation): R0 is the OSE-201..204 evidence, linked, not copied; no external candidate applies to a project decision record.

## Acceptance tests (commands and expected outcomes)
1. Every number in the comparison and the budget traces to a run id and evidence file; nothing measured on a host mock alone (spec §5).
2. Each spec M2 item has a gate row with an owning task and evidence, or is marked not met with the reason.
2a. The ADR 0014 tranche check names both blockers and links the two proposed enabling cards.
3. `python scripts/check_repo.py` RC 0; `git diff --check` clean.
4. Independent high review VERIFIED; the human accepts the ADR and declares M2.

## Escalation triggers
- The measurements contradict ADR 0009 (for example EXP-003 shows isolation between tasks, or EXP-004 shows resources that cannot be recovered): the ADR records it and the human decides the direction before M3 cards open.
- A spec M2 item cannot be met in the single-user lab: report; the human decides whether M2 closes with it open.

## Handoff
- **Implementation (2026-12-11, coordinator; review request r1).** Range `82c3225..` this commit, on `task/OSE-205-m2-architecture-adr-and-gate`.
- Changed files / commits:
  - `docs/research/2026-12-11-m2-comparison-and-storage-budget.md` (new): §1 comparison of PM-A/PM-B/PM-C on isolation, creation time, capacity, private and common storage, recovery and identity; §2 the PM-C prototype's measured figures; §3 storage budget; §4 gaps; §5 ADR 0014 tranche check. Every figure names its run id; labels observed / documented / by construction / inference / invalid-run.
  - `docs/adr/0015-m2-result-process-model-and-m3-entry.md` (new, **Proposed**): PM-C for the lab and as the M3 base; no isolation claimed between one user's processes; PM-A rejected and the EXP-008 key-switching alternative not pursued; PM-B not the base; M3 entry order (OSE-017/M-5 with four added requirements, UFSD G-6/G-15 fixes, cross-address-space negative tests, no launcher for TSO users); lab limits confirmed; open hypotheses listed. It settles ADR 0009 decision 3 and does **not** supersede ADR 0009, so ADR 0009 is not edited.
  - `tasks/OSE-208-libose-terminal-descriptors.md`, `tasks/OSE-209-native-shell-foreground-pipelines.md` (new, BACKLOG): the two ADR 0014 enabling cards, each naming the M2 interface versions it builds on (ADR 0013 decision 3 with OSE-204's `fds`, `OSEFDM01`, `osepfd`, `ose_pipnew`/`ose_pipcls`, `ose_waitpid(-1)`, `OSEPIPE1`).
  - `docs/adr/README.md` (0015 row); `docs/research/README.md` (rows for this note and for OSE-204's design note, which had no index row); `docs/status.md` (M2 gate table rewritten with evidence; OSE-205 row; OSE-208/209 rows; decisions; next actions; the stale "OSE-203 phase 2 awaits approval" open item removed, resolved 2026-12-09); `tasks/usage.jsonl`.
- Commands run, RC, evidence paths:
  - Figures read from the merged notes and cards and from saved guest results: `artifacts/evidence/ose-204/guest/runs/*/run/result.json` (`data.throughput`, `a_freek_0`, `a_forced_freek`, `freek_loss`, `a_backpressure_cpu_us`, `no_pipe_left`) and `artifacts/evidence/ose-203/guest/runs/20261211T155416Z-1019/run/result.json` (`p_pstatus_two`). No guest was started; no lease.
  - `python scripts/check_repo.py` RC 0 (`check_repo: OK`); `git diff --cached --check` RC 0.
- Tests not run and why: no guest or host test is in scope (documentation only; non-goal "new experiments or code").
- Decisions / ADRs: ADR 0015 Proposed. Escalation triggers checked: the measurements **do not contradict** ADR 0009 (H-3b and P8-1 are what it expected; CSA-after-cancel and SQA residue constrain future authorized and PM-B designs and are recorded in ADR 0015). Spec M2 items: all have a gate row; two carry labelled limits (EXP-001/EXP-002 invalid-run figures; budget note §4 gaps), put to the human as a decision rather than marked met without qualification.
- Known defects / blockers: none in this card. Open evidence gaps are listed in budget note §4.
- Next action: independent high review (acceptance 4), then the human accepts or revises ADR 0015 and declares M2. OSE-208/209 wait for the human's release.
- Usage/cost if available: not recorded by the tool.

## Independent review and gate result
