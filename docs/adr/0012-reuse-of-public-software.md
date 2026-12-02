# 0012 — Reuse of public software before building
Status: Proposed (2026-12-02; for independent evaluation under OSE-018, then the human)
Date: 2026-12-02
Deciders: project owner (human), after independent review
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- **Today's reuse rules cover named MVS components only.** Spec §2 lists them (UFSD, libc370, UFS370, FTPD, HTTPD, mvsMF) and says "Audit existing POSIX functions before extending". ADR 0004 governs how a reused component is pinned and patched. ADR 0010 decided to reuse UFSD. Nothing asks, for a *new* utility, library function or tool, whether public software already does the job. (Documented; read from the spec and ADRs on 2026-12-02.)
- **Spec §63 already sets a direction for utilities:** "Use spawn-first shell rather than port fork-dependent Bourne shell prematurely. Later evaluate V7/BSD/sbase utilities by license, dependency count and actual compile/test outcomes … Avoid GNU/BusyBox blanket port commitments." No task, card section or check carries it out. (Documented.)
- **OSE-104 wrote its own `ls`, `cat`, `cp`, `mkdir`, `rm`, `echo`, `pwd`, `cd` and word splitting** (`src/omvs/omvscmd.c`, `omvsargs.c`) without a recorded reuse check. The human asked on 2026-12-02 whether a control exists against rebuilding public components (the example given: the bash shell). It does not. (Observed.)
- **Code is already duplicated inside the repository.** There are three sha256 implementations: `src/utils/ufstest/ufstest.c`, `tests/guest/posix/posixt.c` and `tests/guest/omvs/omvsth.c`. (Observed by grep, 2026-12-02.)
- **Target constraints decide whether reused code fits.** Each is backed by evidence in the repository:
  - **No fork.** The process model is spawn-first and the shell is a single process (ADR 0009, spec §51).
  - **Files need authorization.** libufs requires an authorized caller (OSE-102). Today only the shell, inside its SVC 244 window, can reach files; external commands run unauthorized (OSE-103/104). A reused utility built as an external command therefore cannot open a file until an unauthorized file path exists: the M-5 trusted entry, ADR 0011. (Observed in OSE-102/104 guest runs; confidence high.)
  - **Compiler and C library.** The code must build with the cc370 dialect and libc370 2.25.1 (inventory: OSE-012; `docs/compatibility.md`).
  - **Character set.** The target is EBCDIC: `'\n'` is X'15', and the letters are not contiguous (OSE-104 `omvsenv.c`).
  - **Linking and storage.** External names must be unique in their first 8 characters, and storage is 24-bit (OSE-103/104 name checks).
  - **File layer.** libose has no rename, chmod or write after seek (`docs/compatibility.md`).
  - **Terminal.** Output is line-mode TPUT.
- **Licensing.** Spec §2 says "public accessibility is not proof of permission". ADR 0004 requires `license_spdx` to be read from the LICENSE file at the pinned commit. OSE's own licence is not yet decided (spec §9).

## Decision
1. **Scope.** Before a task adds any of the following, it must check for reuse and record what it found:
   - a new utility or command;
   - a library function;
   - a parser, format or algorithm (examples: word splitting, sha256, regex, sort);
   - a test or host tool of more than about 100 lines.

   Glue that exists only because of OSE is exempt: SVC 244 handling, TSO terminal code, the registry, the environment block and MVS control blocks.
2. **Order of preference.** Take the first option that fits. Record why each earlier option was rejected.
   - **R0. Code already in OSE or the pinned platform.** Use it or factor it out. Do not copy it.
   - **R1. A pinned MVS-ecosystem component:** mvslovers, MVS-sysgen, or an MVP package. Pin it under ADR 0004.
   - **R2. Portable public source, unchanged,** compiled with cc370 against libc370 and libose. Pin it under ADR 0004. OSE shims go in OSE files, not in the copy.
   - **R3. Portable public source with small patches** in `upstream/<component>/patches/` (ADR 0004). Patches stay small enough to review. Changes of general value are offered upstream, through the human.
   - **R4. New OSE code.** Only after R0–R3 are recorded as not fitting.
3. **A "Reuse check" section on every card in scope.** It is completed before the card moves to IMPLEMENTED. For each serious candidate it records:
   - name;
   - source URL and pinned commit (or "not pinned: rejected at desk review");
   - SPDX licence read from the LICENSE file at that commit;
   - fit against the criteria in item 4;
   - effort evidence: compile result, missing libc370 symbols, patch size, binary size;
   - decision and reason.

   "Not looked" is not an allowed entry. "No candidate exists" must name the places searched.
4. **Fit criteria.** These are the constraints from the Context, applied to each candidate:
   - **Process model:** does it need fork, signals, pipes or a tty?
   - **Authorization:** does it need file access from an unauthorized command (blocked until M-5)?
   - **Compiler and libc:** does it compile with cc370, and which libc370 symbols are missing?
   - **Character set:** does it assume ASCII ranges or `'\n'` == 0x0A?
   - **Names and storage:** does it fit the 8-character external-name limit and 24-bit storage?
   - **File layer:** does it need rename, chmod or seek-write from libose?
   - **Audit surface** (item 5).

   The evaluation uses actual compile and test results where practical (spec §63). A desk review is enough only to reject a candidate.
5. **Code that runs authorized is judged differently.** Reused code inside the SVC 244 window, or in any future privileged component, carries the same review cost as OSE's own privileged code.
   - Prefer small OSE code on authorized paths.
   - Prefer reuse for code that runs unauthorized.
   - Reusing a large body of code on an authorized path needs a human decision and independent security review.
   - The privileged-code rule in `AGENTS.md` ("Escalate privileged code, security boundaries") applies to reused code exactly as to new code.
6. **Licences.**
   - Prefer permissive licences: 0BSD, MIT, ISC, BSD-2/3-Clause.
   - Copyleft code (GPL, LGPL, MPL) may be used only as a separate program or library that OSE does not link into its own components, and only by human decision. The decision must record what redistribution it implies.
   - Code with an unclear licence, or with `license_spdx: UNRESOLVED`, may be evaluated but not redistributed (ADR 0004).
   - OSE's own licence remains a human decision (spec §9). This ADR does not make it.
7. **Controls,** in force once this ADR is accepted:
   - **(a)** `tasks/TEMPLATE.md` gains a `## Reuse check` section.
   - **(b)** The independent review verifies the reuse check: candidates, licence evidence, and that each rejection is justified.
   - **(c)** `scripts/check_repo.py` requires the section on cards created after acceptance, for any status from IMPLEMENTED onwards. Older cards are exempt; an explicit list keeps them out.
   - **(d)** An unresolved licence, or a proposal to use copyleft code, goes to the human (escalation).
   - **(e)** A candidate register, `docs/research/reuse-candidates.md`, records evaluated candidates and their outcomes so that work is not repeated.
8. **Retrospective.**
   - Before M1 closes (OSE-105), apply the check to the OSE-101..104 command code and to the in-repository sha256 duplication.
   - Before each later milestone's planning, apply it to that milestone's roadmap items: the shell grammar, pipes, grep/wc/sort/head/tail, and ps/id/uname.
   - What the human chose in an earlier task stands. The retrospective records what would be done differently and opens follow-up cards; it does not reopen merged work.

## Alternatives considered
- **No rule; reviewer judgement case by case.** This is what happened in OSE-104: the question was never asked.
- **Port a complete userland or shell** (BusyBox, toybox, a POSIX shell). This is rejected as a blanket commitment, as spec §63 already says. A shell such as dash or mksh relies on fork and job control, which ADR 0009 does not provide. Also, every file utility is blocked as an unauthorized external command until M-5. Individual utilities stay candidates under item 2.
- **Reuse wherever possible, regardless of where the code runs.** Rejected, because importing a large codebase into the SVC 244 window makes privileged review harder (item 5).
- **Ban all reuse except MVS components.** Rejected: it would rebuild well-tested portable code and repeat the bugs that code has already fixed.

## Consequences (incl. what would make us revisit)
- Cards in scope gain a short section. Most tasks will pay for it with a desk review, plus a compile probe for serious candidates.
- **Until M-5,** file utilities can only be built-ins, and built-ins run authorized. So for file utilities R2/R3 becomes useful mainly after M-5, or for code that runs without files, such as the parser, sort and sha256.
- New pins enlarge `dependencies.lock.json` and the third-party notices required for every release (spec §9).
- **Revisit:**
  - if M-5 or a process-model change makes unauthorized external commands able to reach files;
  - if the human decides OSE's licence;
  - if reuse checks on several tasks in a row find nothing usable: then narrow the scope in item 1.
