# OSE-205 — M2 architecture ADR, measured storage budget and M2 gate review
Status: VERIFIED (2026-12-11; focused review r2 `8dbd46a` closed R205-1..4; ADR 0015 Accepted by the human 2026-12-12; merge instructed)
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
- **Rework r1 (2026-12-11, coordinator; review request r2).** Reworks review r1 (`c76ef15`). Range `c76ef15..` this commit. Documentation only; no guest, no code.
  - **R205-1:** the under-150 KiB figure is now called shell bookkeeping and says what it combines and leaves out. "Storage is not the binding limit" is withdrawn from the note (§3), ADR 0015 (decision 6 now says the 512 KiB floor may refuse a spawn before 8 slots, fail-safe, and that measuring it is its own card), the status gate rows and the research index. §4 lists which limit binds first as open.
  - **R205-2:** the spawn-floor extrapolation now uses only the largest-block loss (436 KiB per child, one two-child forced case), about 15 ends, labelled an extrapolation from that case; it cites `room()`'s contiguous GETMAIN (`prspawn.c:320-338`). EXP-004's 280 KiB is described as total-free only, with no second estimate. The budget table row separates the two metrics, and the spawn-threshold bullet no longer claims room for one more forced end.
  - **R205-3:** EXP-002's 1 KiB CSA / 1.6 KiB SQA are now the minimal-STC PM-B comparator only. A TSO user's cost is stated as one ASID with CSA/SQA not measured (note §3, §4; ADR context; status comparison row).
  - **R205-4:** ADR 0015 context, decision 4, the alternatives and the note's reading now say SQA was not fully returned (8 KiB after cycle 1, 60 KiB after cycles 2 and 3, no further decrease in cycle 3; later behaviour unmeasured). "Grows with churn" and "per cycle" are removed.
  - Checks: `python scripts/check_repo.py` RC 0 (`check_repo: OK`); `git diff --cached --check` RC 0. No host or guest test is in scope.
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

### Review r1 — 2026-12-11 (`review/OSE-205-r1`)

Independent high review of `82c3225..6d136fc`: **changes requested. ADR 0015 remains Proposed and M2 remains open.** The PM-A/PM-B/PM-C comparison, the PM-C direction, the M3 entry sequence and the ADR 0014 tranche check are otherwise consistent with the accepted evidence. OSE-208 and OSE-209 are correctly separate BACKLOG cards and name the current M2 interfaces.

- **R205-1 (P2), `docs/research/2026-12-11-m2-comparison-and-storage-budget.md:60,65,74`; `docs/adr/0015-m2-result-process-model-and-m3-entry.md:29`; `docs/status.md:60`: the budget does not establish that storage cannot bind before all eight slots are used.** The figure below 150 KiB sums the slot estimate, an EXP-001 stack estimate from an invalid run, and four pipe objects. The note separately says that the running child module/C-runtime footprint is unmeasured and that no run exercised more than two children. Those missing per-child costs can make the 512 KiB room test refuse a spawn before the eight-slot or module-name limits. Keep the static-bookkeeping figure, but withdraw or qualify “storage is not the binding limit” until the full eight-child steady state or the missing footprint is measured.
- **R205-2 (P2), `docs/research/2026-12-11-m2-comparison-and-storage-budget.md:62,66`; `docs/status.md:60`; `docs/research/README.md:31`: the “15–24 forced ends to the 512 KiB spawn floor” range mixes incompatible probes.** `room()` succeeds only if one contiguous 512 KiB GETMAIN succeeds (`src/process/prspawn.c:320-338`), so the relevant extrapolation is the observed largest-block loss (436 KiB per child when two were forced), giving about 15 ends and still only as an extrapolation from that two-child case. EXP-004's 280 KiB figure is total-free residue; it cannot predict when the largest block crosses the contiguous threshold. Do not present 24 as the other endpoint of the same spawn-floor estimate.
- **R205-3 (P2), `docs/research/2026-12-11-m2-comparison-and-storage-budget.md:69`: the note assigns STARTed-STC common-storage measurements to additional TSO users.** EXP-002 measured 25 instances of `OSEXP2` started as STCs: about 1 KiB CSA and 1.6 KiB SQA each. It did not measure TSO logon cost, as the same sentence acknowledges. PM-C users do consume ASIDs, but the CSA/SQA numbers must remain an STC/PM-B comparator rather than a quantified TSO-user cost.
- **R205-4 (P2), `docs/adr/0015-m2-result-process-model-and-m3-entry.md:17,23,33`: the ADR overstates the SQA evidence as a cost that grows with process churn or occurs “per cycle.”** EXP-002 observed 8 KiB missing after cycle 1 and 60 KiB after cycles 2 **and 3**, explicitly noting no further decrease in cycle 3 and leaving ownership and later behaviour unmeasured. The decision can cite non-return and the observed 8–60 KiB level, but not continuing growth or a per-cycle charge.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 82c3225..6d136fc` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK (16 skipped); changed-added-line password-value scan found 0 values. Saved OSE-201..204 evidence and the accepted experiment notes were checked; no guest run, lease, authorized execution, merge or push.

### Review r2 — 2026-12-11 (`review/OSE-205-r2`)

Focused high review of `c76ef15..ed9d135`: **VERIFIED. R205-1 through R205-4 are closed. ADR 0015 remains Proposed; the human's M2 decision is next.**

- **R205-1 closed:** the sub-150 KiB figure is now explicitly static bookkeeping assembled from a design estimate, an invalid-run stack figure and constants. The note, ADR decision 6 and gate table all leave the running child module/runtime footprint and the first binding limit open; no run beyond two children is implied.
- **R205-2 closed:** the spawn-floor forecast now uses only the largest-block loss relevant to the contiguous 512 KiB GETMAIN. About 15 ends is clearly an extrapolation from one two-child forced case. EXP-004's total-free figure is separated and supplies no second floor estimate.
- **R205-3 closed:** EXP-002's CSA/SQA figures are identified as measurements of minimal started tasks and retained only as a PM-B comparator. A TSO user's common-storage cost is explicitly unmeasured; only its ASID use is asserted.
- **R205-4 closed:** the note and ADR give the observed sequence—8 KiB missing after cycle 1, 60 KiB after cycles 2 and 3, no further cycle-3 decrease—and leave later behaviour and ownership unmeasured. No current claim says the loss grows with each churn or is a per-cycle charge.
- No unrelated meaning changed. The rework is confined to the ADR, budget note/index, gate/status records and task ledger; the accepted PM-C direction, M3 entry requirements and OSE-208/209 cards are unchanged.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check c76ef15..ed9d135` RC 0; `python -I -m unittest discover -s tests/host -p "test_*.py"` RC 0, 409 tests OK (16 skipped); changed-added-line password-value scan found 0 values. No guest run, lease, authorized execution, merge or push.

### Human decision — 2026-12-12

After review r2 VERIFIED, the human instructed: merge OSE-205, mark ADR 0015 Accepted, and release OSE-208 and OSE-209. ADR 0015 status and index set to Accepted; OSE-208 set to READY; OSE-209 released, READY once OSE-208 is VERIFIED or MERGED (tasks/README.md). M2 itself is not declared by this record; that remains the human's decision.
