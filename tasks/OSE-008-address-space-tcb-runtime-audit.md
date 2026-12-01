# OSE-008 — Address-space/TCB mechanisms and C runtime audit
Status: BACKLOG
Milestone: M0b (after reusable platform gate)
Dependencies: OSE-014 (M0a independently accepted with human gate approval); OSE-002, OSE-004 (needs the toolchain facts)
Owner:
Risk: high
Model tier: high
Reviewer tier: high
Budget: local-only
Branch: task/OSE-008-execution-model-audit
Guest resources: none for the audit. The experiments are designed here and run in M2.
Baseline commit:

## Goal and non-goals
Goal: list the mechanisms that **actually exist on MVS 3.8j** for creating and supervising units of work (ATTACH and subtasks, started tasks and address spaces via START/MGCR, ESTAE/ESTAI/STAE, WAIT/POST/ECB, ENQ, storage keys and subpools, any cross-memory facility). Assess how reentrant and isolatable the CC/370 and LIBC/370 runtime is. Turn each candidate into a runnable experiment design for M2 (spec §3.1).
Non-goals: implementation, privileged code, fork, any claim that a mechanism works before the experiment runs.

## Inputs and primary references
MVS 3.8j macro sources (SYS1.MACLIB and SYS1.AMODGEN on the pinned guest, or upstream copies) and historical IBM manuals for MVS 3.8, cited by form number. **Availability of cross-memory services (PC/PT and similar) on 3.8j is a hypothesis to verify, not an assumption.** libc370 source for global and static state, the atexit, stdio and heap implementations, and the ESTAE use. The OSE-004 toolchain note.

## Allowed files / interfaces
`docs/research/YYYY-MM-DD-execution-model-audit.md`, `docs/research/experiments/EXP-NNN-*.md` (design only: purpose, JCL/C sketch, measurements, pass/fail criteria, cleanup), this card.

## Acceptance tests (commands and expected outcomes)
The reviewer checks that:
1. Each mechanism lists the macro or source evidence at a pinned location, platform `MVS 3.8j`, and confidence. Any modern z/OS-only facility is explicitly excluded.
2. The runtime audit lists every piece of global mutable state in libc370 (with file:line) and how it behaves under ATTACH and when two programs share an address space.
3. There are at least two competing process models (for example a TCB per process within one address space, and an address space per process via START), each with isolation properties, storage-key behavior, cleanup on ABEND and disconnect, and identity propagation.
4. Experiment designs measure what spec §5 M2 requires: common and private storage, task creation time, concurrent capacity and resource recovery. Each design has explicit pass/fail criteria and runs only on disposable images.
5. Unknowns are listed together with the experiment that resolves each one.

## Escalation triggers
Conflicting sources about 3.8j behavior → record both and ask for human review. A design that needs a new SVC or authorized code → mark it as needing human approval (spec §3.2).

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result

### EXP-007 round r3 — 2026-12-01, independent security review

Reviewed `c7e7ee1..de80c5b` on `review/OSE-008-EXP-007-r3`: **VERIFIED**. R08-E7-3 is closed. Identity audit A-10 calls START of the fixed `IEFBR14` procedure observed, leaves user-chosen UFS/data-set access a hypothesis, and now labels JES2 command-authority and STC-identity mitigation as untested. Threat model T-13 uses “might” and carries the same qualification. The EXP-007 note continues to say the active JES2 parameters were not read and other commands or code execution were not tested. No new claim exceeds run 2.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check c7e7ee1..de80c5b` RC 0. Documents only; no guest run, negative test, profile change, merge, push, or upstream contact. The two disposable volumes were already removed after r1.

### EXP-007 round r2 — 2026-12-01, independent security review

Reviewed `da55681..70cedec` on `review/OSE-008-EXP-007-r2`: **changes requested**. R08-E7-1 is closed: `prompts.new_prompts` uses absolute console positions, so a reused reply ID is answered as a new occurrence; the driver still sends N only. The four E-7 host tests pass. R08-E7-2 is closed as to the tested access: A-10 now calls START of the fixed `IEFBR14` procedure observed and user-chosen UFS/data-set access a hypothesis. The saved run 2 supports that split; no guest test was repeated.

- **R08-E7-3/P2 — the proposed site restriction is stated as established.** `docs/research/2026-11-30-identity-audit.md:306` says a site *can restrict* A-10 through JES2 internal-reader command authority and a non-default STC identity. The EXP-007 note says the active JES2 authority was not read, while the pinned setup's `AUTH=0` statement did not predict run 2's accepted command. No alternative setting or resulting denial was tested. Treat command-authority restriction as a mitigation hypothesis pending verification; a less privileged STC identity limits the consequence but does not itself stop an ordinary user from issuing START.

Checks: E-7 `python -I -m unittest discover -s tests/experiments/e7 -p "test_*.py"` RC 0, 4 OK; E-5 `python -I -m unittest discover -s tests/experiments/e5 -p "test_*.py"` with Git Bash on PATH outside the sandbox RC 0, 8 OK. The first sandboxed E-5 run skipped 3 shell tests; an attempt to enable Git Bash inside the sandbox failed with DLL initialization error, so the suite was rerun outside it. Evidence: ignored `artifacts/evidence/review-ose-008-exp007-r2/{e7,e5}-tests.txt`. `python scripts/check_repo.py` RC 0; `git diff --check da55681..70cedec` RC 0. No guest run, volume mutation, profile change, merge, push, or upstream contact.

### Scheduling amendment — 2026-11-27
Human direction: prioritize the reusable MVP development platform. This task remains BACKLOG until M0a acceptance recorded in OSE-014. Existing technical acceptance criteria and security requirements are unchanged; reuse the accepted platform when work starts.
### EXP-007 rework after review r2 — 2026-12-01 (coordinator)

- **R08-E7-3.** The JES2 and STC site restriction is now labelled "hypothesis, not tested" in identity audit A-10 and threat model T-13, with the reason (not tried; active JES2 parameters not read). The note records the revision. A sweep of the EXP-007 note, UD-5, T-13 and the status entries found no other untested mitigation stated as fact; the issue summary's "Suggested checks" are already framed as suggestions.
- **Checks.** See the commit. No guest run.

### EXP-007 rework after review — 2026-12-01 (coordinator)

- **R08-E7-1.** `tests/experiments/e7/prompts.py` identifies each `IEF166D` by its console index. `e7-driver.py` answers each occurrence once, always with N. `test_e7_prompts.py` has 4 tests (a reused reply ID, the window start, non-prompt lines, each occurrence once); they pass, and the 8 E-5 tests still pass.
- **R08-E7-2.** Identity audit A-10 separates the observed part (START of the fixed `IEFBR14` procedure `OSEXP7` under STCGROUP, which accessed nothing) from the hypothesis (user-chosen access through a procedure that accepts a program, library, exec or target). The note and T-13 already stated it this way; the note records the revision.
- **Checks.** See the commit. No guest run.

### EXP-007 independent security review — 2026-12-01

Reviewed `8e03533..d92ff65` on `review/OSE-008-EXP-007`: **changes requested**. The second run's saved result and console support the central observation: the internal-reader `/*$VS` card issued `S OSEXP7`, and the procedure started under the default STC account. The stop rule ran no further case or positive control after 7e. The driver answered the two observed `IEF166D` prompts with N. The exported evidence's password counts are zero, its raw-output trap and analyzer remove host raw output, and the five harness hashes and four cited evidence hashes match the note. No guest or negative test was run for this review.

- **R08-E7-1/P2 — reply IDs are remembered for the whole IPL.** `tests/experiments/e7/e7-driver.py:75-84` uses `replied` keyed only by the two-digit reply ID. If MVS reuses an ID for a later `IEF166D`, `answer_prompts` skips it, leaving the job pending, as happened for a different reason in run 1. Track prompt occurrences or their console positions and answer each prompt once, while retaining the N-only rule.
- **R08-E7-2/P2 — A-10 states a reachability result that was not tested.** `docs/research/2026-11-30-identity-audit.md:302` says *any* UFS or data-set access a started procedure can perform is reachable by an ordinary user and calls the path open. Run 2 established that MVSCE02 could start the fixed `IEFBR14` procedure `OSEXP7`; it did not establish that a shipped procedure accepts a user-selected program, library, exec, or access target. Label this broader reachability as a hypothesis and distinguish it from the observed START path. The note's and T-13's explicit code-execution caveats are appropriately limited.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 8e03533..d92ff65` RC 0; `python -I -m py_compile` on the three new Python files RC 0. No literal guest password was added. The two requested disposable volumes were inspected with no attached containers or active leases, removed under leases, and the leases released; Docker now lists neither volume. No merge, push, profile change, or upstream contact.
