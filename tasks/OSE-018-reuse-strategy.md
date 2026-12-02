# OSE-018 — Strategy for reusing public software (ADR 0012)
Status: IMPLEMENTED (2026-12-02; proposal only, for independent evaluation and then the human; no code or control changed)
Milestone: cross-cutting (applies from M1 onwards)
Dependencies: none. It does not wait for, and does not touch, the OSE-104 review.
Owner: coordinator
Risk: low (documents only). The decision it proposes affects licensing and privileged review.
Model tier: standard
Reviewer tier: high (licence and security-boundary content)
Budget: local-only. No paid API or new dependency. Compile probes of candidates are a later task.
Branch: task/OSE-018-reuse-strategy
Guest resources: none
Baseline commit: `2510846` (main)
Origin: on 2026-12-02 the human asked whether a control prevents OSE from building components that could be reused from public sources, for example a shell like bash. None exists. The human then asked for a reuse strategy for the reviewer to evaluate.

## Goal and non-goals
**Goal:** a proposed decision, ADR 0012, that does four things:
- states when a task must look for reusable public software;
- sets the order of preference;
- sets how candidates are judged against the MVS 3.8j / OSE constraints, and how licences are handled;
- names the controls that make the check happen.

The reviewer evaluates it, and the human accepts, changes or rejects it.

**Non-goals:**
- Changing `tasks/TEMPLATE.md` or `scripts/check_repo.py`. Those are the ADR's controls 7(a) and 7(c) and come after acceptance.
- Pinning or evaluating a candidate by compiling it.
- Reopening OSE-101..104.
- Deciding OSE's licence.

## Inputs and primary references
- Spec §2 (reuse and licensing), §51 (process model), §63 (shell and utilities: "evaluate V7/BSD/sbase utilities by license, dependency count and actual compile/test outcomes"; "Avoid GNU/BusyBox blanket port commitments"), §9 (licence and redistribution decisions belong to the project owner).
- ADR 0002 (evidence), 0004 (pinning and patches), 0009 (process model), 0010 (UFSD reuse), 0011 (M-5).
- OSE-012 libc370 inventory; `docs/compatibility.md`.
- OSE-102/103/104 cards, for the authorization and file-access facts.

## Allowed files / interfaces
`docs/adr/0012-reuse-of-public-software.md` (new), `docs/adr/README.md` (index row), this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `python scripts/check_repo.py` and `git diff --check`: RC 0.
2. **Independent evaluation.** The reviewer answers each question below on a `review/OSE-018-*` branch. "Verified" means checked against the named source; "judgement" means the reviewer's opinion. Say which.
   - **E1. Grounding.**
     - Is each fact in ADR 0012's Context true at `2510846`?
     - In particular: libufs requires an authorized caller, so external commands cannot reach files before M-5.
     - Are there three sha256 copies?
     - Does spec §63 say what is quoted?
   - **E2. Scope.** Is item 1 of the Decision too wide (paperwork on every small helper) or too narrow (misses something that matters, such as test tools or build scripts)? Is the 100-line threshold for tools sensible?
   - **E3. Order R0–R4.** Is the order right for this target? In particular: should R1 (MVS ecosystem) come before R2 (portable source), given that ecosystem components often have `UNRESOLVED` licences in `dependencies.lock.json` while some portable candidates are permissive?
   - **E4. Fit criteria.** Are the item-4 criteria complete for MVS 3.8j? Is any criterion wrong, or not backed by evidence in the repository?
   - **E5. Authorized code (item 5).** Is "prefer small OSE code on authorized paths" the right trade-off, or does it simply excuse writing everything ourselves while file utilities must be built-ins?
   - **E6. Licences (item 6).** Is the copyleft rule ("separate program, not linked, human decision") enough for OSE's undecided licence and its future Sysgen distribution? Is anything missing, for example notices, patent clauses or attribution in binaries?
   - **E7. Controls (item 7).** Will controls (a)–(e) catch a skipped check? Is the `check_repo` rule enforceable, given that it can check only that the section exists, not that it is honest? What should the review checklist contain?
   - **E8. Cost.** Is the cost reasonable for a small, single-maintainer project? Suggest a cheaper form if not.
   - **E9. Retrospective sample.** Judge the author's first pass below. Is each rejection reasoned well enough, and is any listed candidate misjudged?
   - **E10. Verdict:** recommend accept / accept with changes (list them) / reject.
3. **The human** accepts, changes or rejects ADR 0012. Status changes only on the human's word.

## Author's first pass: retrospective sample (for E9)
These are desk reviews only. Nothing was compiled. Licences are as projects usually publish them and are **not verified** against a LICENSE file at a pinned commit, which item 3 would require.

| OSE code | Size | Candidates (licence unverified) | Author's assessment |
|---|---|---|---|
| sha256 ×3: `src/utils/ufstest/ufstest.c`, `tests/guest/posix/posixt.c`, `tests/guest/omvs/omvsth.c` (its comment says it was copied from posixt.c) | ~100 lines each | **R0:** one shared OSE test source. R1: does libc370 or the platform already provide a digest? Not checked. R2: public-domain implementations (e.g. Brad Conte's crypto-algorithms) | Test code only, so it runs unauthorized. **R0 would apply now:** three copies should be one file. Low risk. |
| Word splitting `src/omvs/omvsargs.c` | 46 lines | the lexer of a POSIX shell (dash: BSD-style; mksh: MirOS) | The shell lexers are bound into their parsers and expand variables, globs and here-docs. R4 looks justified at this size. A full shell grammar later (pipes, redirection, `$`) should be checked properly before it is written. |
| File built-ins `ls`/`cat`/`cp`/`mkdir`/`rm` in `src/omvs/omvscmd.c` | ~590 lines with the table and messages | sbase (suckless; MIT), toybox (0BSD), BSD userland (BSD), BusyBox (GPL-2.0), Heirloom (mixed) | **R2/R3 is blocked today.** As external commands they cannot reach files before M-5. As built-ins they would put a third party's code inside the SVC 244 window (item 5). sbase/toybox `ls`/`cp` also need `stat` fields, `lstat`, `chmod` and `utimes`, which libose lacks. **After M-5** these are the first candidates to re-check, as external commands. |
| `echo`, `pwd`, `cd`, `export`, `unset` | a few lines each | — | Shell built-ins by nature. Trivial. Exempt in practice. |
| Environment table `src/omvs/omvsenv.c`, block `src/cmds/oseenv*.c` | 139 + ~150 | — | OSE's own format, passed across the R1 list: OSE glue, exempt under item 1. |
| The shell itself (example raised by the human: bash) | — | bash (GPL-3.0), dash, mksh, a Thompson/V6 shell | A POSIX shell is fork-based. ADR 0009 and spec §63 already rule out porting one before the process model allows it. Re-evaluate together with the process-manager milestone. |

## Escalation triggers
- Any proposal to bring in copyleft code, or to redistribute an `UNRESOLVED` component.
- Any proposal to place reused code in an authorized or privileged path.
- The reviewer finding a Context fact false: stop and correct before the human decides.

## Handoff

### Proposal — 2026-12-02
- **Changed files:** `docs/adr/0012-reuse-of-public-software.md` (new, Status Proposed), `docs/adr/README.md` (row), this card (new), `docs/status.md` (board row and entry), `tasks/usage.jsonl` (attempt 1).
- **Commands run:** `python scripts/check_repo.py`, `git diff --check` (see the commit). No guest, no build, no compile probes.
- **Tests not run and why:** no candidate was compiled. That is item 4's evaluation and belongs to a later card once the ADR is accepted.
- **Decisions:** none taken. ADR 0012 is Proposed.
- **Known gaps:**
  - Candidate licences are unverified.
  - It is not checked whether libc370 or the platform has a digest routine.
  - The candidate register, control 7(e), does not exist yet.
- **Next action:** independent evaluation (E1–E10), then the human. If accepted, a follow-up card implements controls 7(a)–(e) and the OSE-104 R0 sha256 clean-up.
- **Usage/cost:** not measured (local only).

## Independent review and gate result
