# OSE-021 — UFSD operator runbook: unmount and I/O-error rules for the single-user lab (G-6/G-15, option (a))
Status: IMPLEMENTED (2026-12-04: claimed and implemented by the coordinator; opened on the human's M1 decision, option (a), after OSE-020 merged; prerequisite to closing M1)
Milestone: M1 (prerequisite to closing; single-user lab)
Dependencies: OSE-020 (MERGED, `ebd80c5`)
Owner: coordinator (Claude Opus 5.5)
Risk: low (documentation only)
Model tier: economy → standard
Reviewer tier: standard (independent)
Budget: local-only
Branch: task/OSE-021-ufsd-operator-runbook
Guest resources: none
Baseline commit: 38bed80

## Goal and non-goals
Goal: write the operator rules that the human chose for M1 (option (a)) as a runbook, `docs/runbooks/ufsd-operator-rules.md`, and link it where operators and users will find it. Every rule cites the OSE-020 evidence that motivates it.
- **G-6:**
  - Do not run `F UFSD,UNMOUNT` while `F UFSD,SESSIONS` shows any active session.
  - Do not mount file systems from the console while OSE is in use.
  - Background: console mounts get uppercase paths, and only those can be unmounted; the baseline's parmlib mounts cannot be.
  - Symptoms if the rule was broken: reads, writes and creates silently landing on another file system, all with RC 0.
- **G-15:**
  - After any `UFSD063E I/O ERROR`, stop writing to that disk.
  - Run `F UFSD,REBUILD` before anything allocates on it again. OSE-020 observed that this prevents the cross-link.
  - Say what to do if space was already reused: the two files share blocks. There is no fsck (G-9), so the runbook says how to find and preserve the affected files and that the disk should be restored from a backup or a snapshot. It must not invent a repair procedure.
- **Scope statement:** these rules are for the single-user lab M1 only. Both gaps stay open defects; a fix is required before any multi-user milestone (human decision, 2026-12-04).
- **Links:** the runbook index (`docs/runbooks/README.md`), and one line in `docs/compatibility.md` or the user-facing M1 notes if such a page exists, pointing to the runbook.

Non-goals:
- No code, no guard in OSE, no UFSD change, no upstream outreach; the human sends the OSE-020 drafts.
- No new tests on the guest. The rules rest on the OSE-020 evidence.

## Inputs and primary references
- `docs/research/2026-12-04-ufsd-integrity.md` (OSE-020 findings and options).
- `tasks/OSE-020-ufsd-integrity-g6-g15.md` (handoff, upstream drafts).
- `docs/research/2026-11-26-ufsd-audit.md` U-7.5, U-7.6, U-7.6a, G-9.
- `docs/runbooks/README.md` and an existing runbook for the format.

## Allowed files / interfaces
`docs/runbooks/ufsd-operator-rules.md` (new), `docs/runbooks/README.md` (index row), `docs/compatibility.md` (one pointer line, if appropriate), `docs/status.md` (this card's row, M1 gate row), this card, `tasks/usage.jsonl`.

## Reuse check
Lightweight note (ADR 0012 item 1: documentation).
- **R0:** the OSE-020 findings note already has the rules and the evidence. The runbook links to it rather than copying the evidence.
- **Upstream:** the UFSD user guide at the pin (`docs/books/` in `mvslovers/ufsd`, `1a63bf5`) covers MOUNT, UNMOUNT and REBUILD. The runbook cites it for command syntax rather than restating it. No other candidate applies to site-specific operator rules.

## Acceptance tests (commands and expected outcomes)
1. `python scripts/check_repo.py` returns 0, which includes the link check for the runbook index.
2. `git diff --check` is clean.
3. The reviewer checks each rule against the OSE-020 evidence, and checks that no repair step is claimed that OSE-020 did not observe.

## Escalation triggers
- A rule would need code or a UFSD change to be enforceable → stop and ask the human; that is option (b), not (a).
- The evidence does not support a rule as written → stop and report.

## Handoff
- Changed files / commits:
  - `docs/runbooks/ufsd-operator-rules.md` (new): Rule 1 (G-6), Rule 2 (G-15), "Keep the evidence and restore".
  - `docs/runbooks/README.md`: index row.
  - `docs/compatibility.md`: one pointer line in the OSE file layer limits.
  - `docs/status.md`: this card's row. This card. `tasks/usage.jsonl`.
  - Commits: claim `87c0cf5`; implementation on this branch (see `git log 38bed80..`).
- Commands run, RC, evidence paths:
  - `python scripts/check_repo.py`: RC 0 (`check_repo: OK`; includes the relative-link check for the new runbook and the index).
  - `git diff --check`: RC 0.
  - `python -m unittest discover -s tests/host`: RC 0, `Ran 335 tests`, `OK` (2026-12-04).
- Tests not run and why: no guest run, by design (non-goal). Every rule rests on the OSE-020 runs `20261204T200442Z-1612`, `20261204T201052Z-913` and review run `20261204T205718Z-1411`. The runbook is marked "not run as a procedure".
- Decisions / ADRs: none. The rules are the human's option (a) of 2026-12-04.
- How each rule maps to evidence (for acceptance test 3):
  - Rule 1 (no unmount while `SESSIONS` > 0; no console mounts while OSE is in use): OSE-020 G-6 table (all four redirections, `rc=0`); `UFSD133E` for `/tmp` (parmlib mounts cannot be unmounted). The upstream guide's own sentence "Unmount a file system only when no client has a file open on it" (`ug-ops.typ`) is quoted. `SESSIONS PRUNE` is cited from upstream `ref-cmd.typ` only; OSE-020 did not exercise it.
  - Rule 2 (stop writes, REBUILD before allocation): OSE-020 `/G15B` (REBUILD before reuse → intact, also after restart) and `/G15A` (no REBUILD → `cross-linked 8/16`, persistent). "Once for each mounted file system" is from upstream `apx-messages.typ`. The early `rc=0`/EOF read is OSE-020's "Before" observation.
  - No repair step is claimed. Recovery is: stop writing, snapshot the stopped guest (existing OSE-009 runbook), restore from an earlier backup or snapshot, recover files from outside copies. REBUILD is stated **not** to fix files after reuse (observed on `/G15A`; upstream `ug-ops.typ`).
  - Paths (b)/(c) of G-15 are stated as not observed.
- Known defects / blockers: G-6 and G-15 remain open UFSD defects (by decision). Not verified: `SESSIONS PRUNE` behaviour on this guest; the `(WRITE)` form of `UFSD063E`; restore of single UFSD data sets (the runbook points to whole-guest snapshot restore, which OSE-009 verified).
- Next action: independent review (standard tier). After merge, the human declares M1.
- Usage/cost if available: not available (see `tasks/usage.jsonl`).

## Independent review and gate result
