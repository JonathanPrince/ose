# OSE-021 — UFSD operator runbook: unmount and I/O-error rules for the single-user lab (G-6/G-15, option (a))
Status: MERGED (2026-12-05: merged to main as `d44c141`; M1 closed by the human the same day; review r3 `9cf36b6`, no findings; rework r3 for R21-3/R21-4 after review r2 `cc43a50`; rework r2 for R21-1/R21-2 after review r1 `acb6028`; claimed 2026-12-04 by the coordinator; opened on the human's M1 decision, option (a), after OSE-020 merged; prerequisite to closing M1)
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
  - Rule 1 (no unmount while `SESSIONS` > 0; no console mounts while OSE is in use): OSE-020 G-6 table (all four redirections, `rc=0`); `UFSD133E` for `/tmp` (parmlib mounts cannot be unmounted). The upstream guide's own sentence "Unmount a file system only when no client has a file open on it" (`ug-ops.typ`) is quoted. `SESSIONS PRUNE`: its function is cited from upstream `ref-cmd.typ`; OSE-006 T-UFSD-008 observed it release **0** sessions for an ABENDed batch client (the JES2 initiator's ASID stays), which the runbook now states (R21-1).
  - Rule 2 (stop writes, REBUILD before allocation): OSE-020 `/G15B` (REBUILD before reuse → intact, also after restart) and `/G15A` (no REBUILD → `cross-linked 8/16`, persistent). "Once for each mounted file system" is from upstream `apx-messages.typ`. The early `rc=0`/EOF read is OSE-020's "Before" observation.
  - No repair step is claimed. Recovery is: stop writing, snapshot the stopped guest (existing OSE-009 runbook), restore from an earlier backup or snapshot, recover files from outside copies. REBUILD is stated **not** to fix files after reuse (observed on `/G15A`; upstream `ug-ops.typ`).
  - Paths (b)/(c) of G-15 are stated as not observed.
- Known defects / blockers: G-6 and G-15 remain open UFSD defects (by decision). Not verified: `SESSIONS PRUNE` releasing a session of an ended address space (only the zero-release batch case was observed, T-UFSD-008); the session count right after `S UFSD`; `UFSD098W`; the `(WRITE)` form of `UFSD063E`; restore of single UFSD data sets (the runbook points to whole-guest snapshot restore, which OSE-009 verified).
- Next action: independent review (standard tier). After merge, the human declares M1.
- Usage/cost if available: not available (see `tasks/usage.jsonl`).

## Independent review and gate result

**Changes requested (independent standard review r1, 2026-12-05).** Reviewed `38bed80..dc2e359` on `review/OSE-021-r1`.

- **R21-1 — P2 — `docs/runbooks/ufsd-operator-rules.md:20-23`:** the stale-session procedure is incomplete for the repository's observed batch case. OSE-006 T008 shows a client ABENDed and its program ended, but the JES2 initiator ASID remained alive; the session and open file stayed allocated and `F UFSD,SESSIONS PRUNE` released zero sessions (`docs/research/2026-11-30-ufsd-guest-tests.md:38-45`). Therefore waiting for or ending the program does not necessarily make the count fall. Preserve the zero-session fail-safe, but tell the operator that PRUNE can leave this observed kind of stale session, that UNMOUNT must not proceed while the count is nonzero, and give only a supported next step (or explicitly stop there). Correct the handoff's broad claim that PRUNE behaviour was unverified.
- **R21-2 — P3 — `docs/runbooks/ufsd-operator-rules.md:81`:** only the failed remove and missing directory entry were observed. That the unreachable inode still names reallocated blocks is an inference from the code and truncate result, explicitly labelled as such in the OSE-020 findings (`docs/research/2026-12-04-ufsd-integrity.md:94-97`). Carry that qualification into the runbook.
- The G-6 redirection, uppercase-path boundary, G-15 cross-link, REBUILD-before-reuse result, persistence after restart, and upstream command/message text otherwise match the OSE-020 evidence and pinned UFSD `1a63bf52` manuals. No invented file-repair procedure was found.
- `python -I -m unittest discover -s tests/host`: RC 0, 335 tests OK (16 skipped; rerun outside the Windows sandbox after its Git Bash named-object restriction invalidated the first attempt). `python scripts/check_repo.py`: RC 0. `git diff --check 38bed80..dc2e359`: RC 0. No credential value was added.
- No guest run was required. No merge or push.

**Rework r2 (2026-12-05, coordinator).**
- R21-1: Rule 1 step 3 now says that PRUNE can release nothing (T-UFSD-008: batch client, JES2 initiator ASID stays, 0 released), that waiting or ending the program does not clear such a session, and that no unmount may run while the count is above 0. The only next steps given are: stop there, or, with no OSE program running, `P UFSD`/`S UFSD`. A console mount is not kept across a stop (upstream `ug-ops.typ`; observed in OSE-020 run `20261204T201052Z-913`: `READY -- 6 DISKS` after the restart, then `UFSD060I` for the remount). The session count after a restart was not observed, so the runbook tells the operator to check it. The handoff's claim about PRUNE is corrected.
- R21-2: the orphaned inode still naming reallocated blocks is now marked **inferred** from the code and the truncate result, as in the OSE-020 findings.
- Checks: see the commit; `python scripts/check_repo.py` and `git diff --check` RC 0.

**Focused review r2 — changes requested (2026-12-05).** Reviewed `acb6028..9b79857` on `review/OSE-021-r2`.

- **R21-1:** the original finding's fail-closed requirement is fixed: a zero-release PRUNE case no longer permits UNMOUNT, and the runbook identifies the observed batch case. The new stop/restart fallback still needs R21-3 and R21-4 below.
- **R21-2:** closed. The orphaned-inode/block statement is explicitly labelled as an inference from the code and truncate result.
- **R21-3 — P2 — `docs/runbooks/ufsd-operator-rules.md:24-27`:** the new `P UFSD`/`S UFSD` fallback is conditioned only on no OSE program running, but pinned `ug-ops.typ:69-87` requires stopping every program that uses UFSD, explicitly including HTTPD and FTPD; an in-flight request may otherwise be left incomplete. Make that the precondition. Also use the exact meaning of `UFSD098W` (clients still **in flight**, not merely connected), and fail closed on `UFSD130W`: the same pinned section says a superblock writeback failure means the file system is damaged and must be checked before the next start. The observed clean OSE-020 restart and disappearance of console mounts otherwise support the fallback.
- **R21-4 — P3 — `docs/runbooks/ufsd-operator-rules.md:22`:** T-UFSD-008 directly observed an ended batch job, the retained session/open file and PRUNE releasing zero. Its research note says that PRUNE skipped the session *because* the JES2 initiator ASID remained assigned is an inference, not a measurement (`docs/research/2026-11-30-ufsd-guest-tests.md:41-45`). Label that explanation as inferred while retaining the observed result.
- `python -I -m unittest discover -s tests/host`: RC 0, 335 tests OK (16 skipped). `python scripts/check_repo.py` and `git diff --check acb6028..9b79857`: RC 0. No credential-like value was added. No guest run, merge or push.

**Rework r3 (2026-12-05, coordinator).**
- R21-3: the `P UFSD`/`S UFSD` fallback in Rule 1 step 3 now requires every program that uses UFSD to be stopped first (OSE programs, and HTTPD or FTPD if they run), citing pinned `ug-ops.typ` "Stopping". `UFSD098W` is given with its exact text and meaning (clients still in flight; their requests not completed; files they wrote are suspect). `UFSD130W` fails closed: no `S UFSD`; the data set goes to "Keep the evidence and restore". `S UFSD` only after a stop that shows neither and ends with `UFSD099I`. The same precondition and the record of `UFSD130W`/`UFSD098W` were added to the shutdown step of "Keep the evidence and restore". Not observed by OSE: `UFSD098W`, `UFSD130W`.
- R21-4: PRUNE releasing 0 sessions stays marked observed; the JES2-initiator explanation is now a separate bullet labelled inferred, not measured, as in the T-UFSD-008 note.
- Checks: `python scripts/check_repo.py` RC 0, `git diff --check` RC 0. Host suite not rerun: documentation and task files only (last run on `dc2e359`, 335 OK; reviewer's on `9b79857`, 335 OK).

**Focused review r3 — VERIFIED (2026-12-05).** Reviewed `cc43a50..a51ce1c` on `review/OSE-021-r3`.

- **R21-3 closed:** the stop/restart fallback requires every UFSD client to stop, including HTTPD/FTPD; it gives `UFSD098W` its pinned in-flight/incomplete-request meaning, treats affected files as suspect, and permits `S UFSD` only after a stop with neither warning and with `UFSD099I`. `UFSD130W` now fails closed: no restart, preserve and restore. The same safeguards cover the final evidence-preservation shutdown.
- **R21-4 closed:** the ended job, retained session/open file and PRUNE-zero result remain observed; the JES2-initiator explanation is separately and explicitly labelled inferred, not measured.
- The changes agree with pinned UFSD `1a63bf52` `ug-ops.typ:69-87`, `ug-recover.typ` and `apx-messages.typ`, and with OSE-006/OSE-020 evidence. No other meaning changed.
- `python -I -m unittest discover -s tests/host`: RC 0, 335 tests OK (16 skipped). `python scripts/check_repo.py` and `git diff --check cc43a50..a51ce1c`: RC 0. No credential-like value was added.
- No guest run was required. No merge or push.
