# OSE-020 — UFSD integrity: unmount with open handles (G-6) and block double allocation after an I/O failure (G-15)
Status: CLAIMED (2026-12-04 by the coordinator on the human's instruction; prerequisite to closing M1)
Milestone: M1 (prerequisite to closing; single-user lab)
Dependencies: OSE-006 (MERGED, harness and `ufstest`), OSE-009 (snapshot and restore), OSE-105 (MERGED, `96c4ff3`)
Owner: coordinator
Risk: medium (fault injection on a disposable guest; may lead to a privileged-code decision)
Model tier: standard → high for the G-15 fault method and the mitigation proposal
Reviewer tier: high (independent)
Budget: local-only
Branch: task/OSE-020-ufsd-integrity
Guest resources: lease required; disposable volumes restored from the OSE-009 baseline only, never the shared baseline
Baseline commit: 4a75e65

## Goal and non-goals
Goal: turn the two M1-rated UFSD integrity gaps from code-reading hypotheses into guest evidence. Then propose how M1 handles each one. The human decides.

- **G-6 (audit U-7.5).** `F UFSD,UNMOUNT` does not check for open files, and it compacts the disk array. Open handles and session working directories store a disk *index*. So after disk *k* is unmounted, a handle on disk *k+1* may address a different file system by inode number.
  - **Test:** a client holds a file open on a later disk (`ufstest HOLD`, `SLEEP`). The operator unmounts an earlier disk; for example, `/tmp` is index 2 and `/u/ibmuser` is index 3 in the baseline mount order. The client then reads and writes through the same handle.
  - **Oracle:** sha256 patterns record which file system each byte lands on. The same check is applied to a session's working directory.
  - **Result:** the hypothesis is confirmed or refuted, with evidence either way.
- **G-15 (audit U-7.6a).** `blk_free_all` puts blocks in the in-memory free cache before the inode on disk stops referencing them. An I/O failure in any of the three paths the audit names leaves blocks that can be given to another file, cross-linking two inodes. The paths are: (a) the indirect-block read, (b) the inode write in truncate-on-open, and (c) `inode_release` in unlink.
  - **Step 1, method spike:** find a fault-injection method that fails exactly one of these I/Os on a disposable volume without changing UFSD. Candidates to verify against the pinned Hercules and UFSD are:
    - Hercules device commands on the backing DASD, such as `detach` or `devinit` to a short or read-only image, timed with `HOLD`/`SLEEP`;
    - a deliberately damaged indirect block for path (a).
    - Record what was tried, with RC and evidence, including methods that did not work.
  - **Step 2, if a method works:**
    - **Test:** run the failing truncate or unlink, then allocate a new file.
    - **Detect:** whether two files share a block, using distinct sha256 fill patterns and `CHECKLOOP`.
    - **REBUILD:** whether `F UFSD,REBUILD` repairs the disk when it runs before any reuse, and whether it still does after a reuse.
- **Mitigation proposal for each confirmed gap:** options with evidence, for the human to choose. Examples:
  - an OSE operator rule or guard (unmount only with `F UFSD,SESSIONS` at 0; after any UFSD I/O error, stop writes and run `REBUILD` before allocating again);
  - an upstream report (outreach is the human's);
  - a local UFSD patch, which would be privileged code and need an ADR and independent review.
  - State what each option leaves uncovered for the single-user lab M1.

Non-goals:
- No change to UFSD source, the UFSD pin or any authorized module. A patch is an escalation, not part of this card.
- No upstream outreach; drafts only, in the card, for the human.
- No change to the shared baseline snapshot, and no production access.
- G-9 (no fsck or journal, backups) stays later; other gaps (G-4/G-14 session leak, U-5.7) are out of scope.

## Inputs and primary references
- `docs/research/2026-11-26-ufsd-audit.md` U-7.5, U-7.6, U-7.6a, G-6, G-15 (code lines at the UFSD pin `1a63bf52`).
- `docs/research/2026-11-30-ufsd-guest-tests.md` (OSE-006 results; what was not run).
- `docs/adr/0010-ufsd-reuse-with-trusted-entry.md` (known defects and what blocks M1).
- `docs/research/2026-12-01-threat-model-draft.md` T-10.
- `tests/guest/ufsd/` (OSE-006 harness), `src/utils/ufstest/ufstest.c` (`HOLD`, `SLEEP`, `FILL`, `CHECKLOOP`, `SESSIONS`), `tests/guest/m1/m1_guest.py` (`console_cmd`, single-send `S UFSD`).
- Pinned UFSD `1a63bf52`: `src/ufsd#ini.c`, `src/ufsd#fil.c`, `src/ufsd#sbl.c`, `src/ufsd#cmd.c`.

## Allowed files / interfaces
`tests/guest/ufsd-integrity/` (new driver and `run.sh`), `src/utils/ufstest/ufstest.c` (new test ops only, if `HOLD`/`SLEEP` are not enough; this is a test client, not an authorized module), host tests for the new driver under `tests/host/`, `docs/research/2026-12-0x-ufsd-integrity.md` (new findings), `docs/research/README.md` (index row), `docs/research/2026-11-26-ufsd-audit.md` (runtime status of U-7.5/U-7.6a only), `docs/research/2026-12-01-threat-model-draft.md` (T-10 row), `docs/status.md` (this card's row, M1 gate row, risks), this card, `tasks/usage.jsonl`.

## Reuse check
Lightweight note (ADR 0012 item 1: test tooling and investigation).
- **R0:** the OSE-006 harness (`tests/guest/ufsd/`), `ufstest` with `HOLD`/`SLEEP`/`FILL`/`CHECKLOOP`, OSE-009 leases and snapshots, and OSE-105's echo-confirmed operator commands. Extend these; do not write a second harness.
- **Platform:** Hercules' own device commands are the first fault-injection candidates, so no new tool or dependency.
- **Public candidates:** no public UFSD fault-injection or fsck tool exists at the pin (fsck is planned upstream for ufsd-utils, phase 6; audit U-7.6). Any new tool or dependency needs a pin and the human (ADR 0004).

## Acceptance tests (commands and expected outcomes)
1. `sh tests/guest/ufsd-integrity/run.sh` returns 0 when every planned observation was made, whatever the verdict. Evidence is exported under `artifacts/evidence/ose-020/guest/runs/<run>/`. The run starts on a fresh leased volume restored from the baseline, and both shutdowns are clean.
2. **G-6:** the findings state "confirmed" or "refuted" for both handles and working directories. Each verdict cites console and `ufstest` output lines and the sha256 patterns.
3. **G-15:** the findings record every fault method tried, with RC and evidence. If a method worked, they give a verdict for each path, (a), (b) and (c), and the `REBUILD` before/after-reuse result. If none worked, they say so; this is an escalation, not a pass.
4. A mitigation proposal for each confirmed gap is in the findings and in the M1 gate row, and marked as the human's decision.
5. Host tests for the driver's oracles pass: `python -I -m unittest discover -s tests/host`.
6. `python scripts/check_repo.py` passes; `git diff --check` is clean.
7. Redaction: no password value in any saved file (counts only, values never printed).

## Escalation triggers
- Any fix needs UFSD source, an authorized module, an SVC or a new pin → stop and ask the human (privileged code; AGENTS.md).
- No fault-injection method works without changing UFSD → stop and ask the human how M1 treats G-15 (test differently, accept a documented risk, or patch).
- A test corrupts a volume beyond the disposable copy, or would need the shared baseline → stop.
- The confirmed behaviour also affects the OSE-105 M1 evidence (for example, a cross-link on `/tmp`) → report it before continuing.
- Two guest runs fail for the same unexplained reason → stop and report (repeated failures).

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:

## Independent review and gate result
