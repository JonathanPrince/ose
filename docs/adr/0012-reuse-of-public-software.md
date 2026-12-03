# 0012 — Reuse of public software before building
Status: Accepted (2026-12-03, by the project owner, after the OSE-018 independent evaluation and its eight changes)
Date: 2026-12-02
Deciders: project owner (human), 2026-12-03, after independent review
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- **Today's reuse rules cover named MVS components only.** Spec §2 lists them (UFSD, libc370, UFS370, FTPD, HTTPD, mvsMF) and says "Audit existing POSIX functions before extending". ADR 0004 governs how a reused component is pinned and patched. ADR 0010 decided to reuse UFSD. Nothing asks, for a *new* utility, library function or tool, whether public software already does the job. (Documented; read from the spec and ADRs on 2026-12-02.)
- **Spec §63 already sets a direction for utilities:** "Use spawn-first shell rather than port fork-dependent Bourne shell prematurely. Later evaluate V7/BSD/sbase utilities by license, dependency count and actual compile/test outcomes … Avoid GNU/BusyBox blanket port commitments." No task, card section or check carries it out. (Documented.)
- **The OSE-104 task branch wrote its own `ls`, `cat`, `cp`, `mkdir`, `rm`, `echo`, `pwd`, `cd` and word splitting** (`src/omvs/omvscmd.c`, `omvsargs.c` at `d8160c3`) without a recorded reuse check. Those files are not in this ADR branch's `2510846` baseline; they are evidence from the separate OSE-104 branch. The human asked on 2026-12-02 whether a control exists against rebuilding public components (the example given: the bash shell). It does not. (Observed at the named commit.)
- **Code is duplicated across the baseline and the OSE-104 task branch.** At `2510846` there are two sha256 implementations, `src/utils/ufstest/ufstest.c` and `tests/guest/posix/posixt.c`. OSE-104 `d8160c3` adds a third in `tests/guest/omvs/omvsth.c`, whose comment says that it was copied from `posixt.c`. (Observed at the named commits.)
- **Target constraints decide whether reused code fits.** Each is backed by evidence in the repository:
  - **No fork.** The process model is spawn-first and the shell is a single process (ADR 0009, spec §51).
  - **The OSE/UFSD file path needs authorization.** libufs requires an authorized caller (OSE-102). In the current production shell command path, file built-ins use libose inside the shell's SVC 244 window and external commands run unauthorized (OSE-103 and OSE-104 `d8160c3`). A reused external utility therefore cannot open an OSE/UFSD file through libose/libufs until an unauthorized client path exists: the M-5 trusted entry, ADR 0011. This does not claim that an external command cannot use native MVS data-set services. (Observed in OSE-102 and OSE-104 guest runs; confidence high.)
  - **Compiler and C library.** The code must build with the cc370 dialect and libc370 2.25.1 (inventory: OSE-012; `docs/compatibility.md`).
  - **Character set.** The target is EBCDIC: `'\n'` is X'15', and the letters are not contiguous (OSE-104 `omvsenv.c`).
  - **Linking and storage.** External names must be unique in their first 8 characters, and storage is 24-bit (OSE-103/104 name checks).
  - **File layer.** libose has no rename, chmod or write after seek (`docs/compatibility.md`).
  - **Terminal.** Output is line-mode TPUT.
- **Licensing.** Spec §2 says "public accessibility is not proof of permission". ADR 0004 requires `license_spdx` to be read from the LICENSE file at the pinned commit. OSE's own licence is not yet decided (spec §9).

## Decision
1. **Two levels of reuse check.** Line count alone does not determine the cost or risk.
   - A **full evaluation** is required before adding a non-trivial user-facing utility or command, a third-party dependency, a parser/format/algorithm beyond a trivial helper (for example regex, sort, hashing, compression or a protocol), security-sensitive or authorized code, or a maintained build/release tool that affects reproducibility or security.
   - A **lightweight note** is enough for a small helper and ordinary test/host code: check R0, name the obvious candidate sources considered, and say why a dependency or compile probe would cost more than the helper. It becomes a full evaluation if a serious candidate appears.
   - Target-only glue remains exempt from the public-candidate search: SVC 244 handling, TSO terminal code, the registry, the environment block and MVS control blocks. It still gets the R0 duplication check.
2. **Candidate order and selection.** R0 is always first. R1 and R2 are candidate classes, not a categorical preference: MVS-native fit does not override unclear rights, and a permissive portable candidate does not override poor target fit. Record why each serious option was rejected.
   - **R0. Code already in OSE or the pinned platform.** Reuse or factor the reviewed source instead of copying it. Record provenance and licence when code crosses the platform/OSE repository boundary.
   - **R1. A pinned MVS-ecosystem component:** mvslovers, MVS-sysgen, or an MVP package. Pin it under ADR 0004.
   - **R2. Portable public source, unchanged,** compiled with cc370 against libc370 and libose. Pin it under ADR 0004. OSE shims go in OSE files, not in the copy.
   - **R3. Portable public source with small patches** in `upstream/<component>/patches/` (ADR 0004). R3 carries an explicit maintenance cost; patches stay small enough to review and changes of general value are offered upstream through the human.
   - **R4. New OSE code.** Use it when R0 has no answer and no R1–R3 candidate has a better overall result.

   A candidate must have rights and provenance suitable for the intended use before it can be selected for distribution. Among eligible candidates, compare target fit, privileged audit surface, test evidence, patch burden, binary/storage cost and maintenance prospects.
3. **A "Reuse check" section on every card in scope.** It is completed before the card moves to IMPLEMENTED.
   - A lightweight note records the R0 result, places/candidates searched and why a full evaluation was not warranted.
   - For each serious candidate a full evaluation records its name; source URL and pinned commit (or "not pinned: rejected at desk review"); licence evidence; fit against item 4; compile/test evidence if it survived desk review; missing symbols, patch and binary sizes where relevant; and the decision.

   "Not looked" is not an allowed entry. "No candidate exists" must name the places searched. A candidate rejected from primary evidence at desk review needs no pin or compile probe; record the decisive reason and source instead.
4. **Fit criteria.** Apply what is relevant to each serious candidate:
   - **Process model and runtime:** fork, signals, pipes, tty/job control, static/global state and runtime reentrancy.
   - **Authorization:** whether it needs the OSE/UFSD file path from an unauthorized command (blocked until M-5), and the trusted audit surface if it would run authorized.
   - **Compiler, ABI and libc:** cc370 dialect, missing libc370 symbols, MVS startup/linkage conventions, integer/pointer sizes, alignment and byte order.
   - **Character and data model:** EBCDIC ranges/newline, locale or character-class assumptions, and record-oriented versus byte-stream I/O.
   - **Names, memory and load module:** 8-character external-name limit, 24-bit storage, working-set and binary size.
   - **File and terminal layers:** missing libose operations and line-mode TPUT assumptions.
   - **Security and provenance:** untrusted-input/memory-safety exposure, source and bundled-component provenance, and audit surface (item 5).
   - **Build and maintenance:** reproducible offline build, patch burden, upstream maintenance and acceptance tests on MVS 3.8j.

   Use actual compile and guest-test results for a candidate that remains viable where practical (spec §63). Primary-source desk review is enough to reject one.
5. **Authorized code minimizes the trusted computing base.** Reused code inside the SVC 244 window, or in any future privileged component, carries the same review cost as OSE's own privileged code.
   - Choose the option with the smallest independently reviewable authorized audit surface. This may be small OSE code or a small, well-understood part of public code; custom code is not safer merely because it is local.
   - Prefer reuse outside the authorized boundary when target fit and licence permit it.
   - A large reused body on an authorized path needs a human decision and independent security review.
   - The privileged-code rule in `AGENTS.md` ("Escalate privileged code, security boundaries") applies to reused code exactly as to new code.
6. **Licences and distribution obligations.** This is a project control, not legal advice and not a claim that one rule covers every licence family.
   - Verify the applicable licence text at the pinned source, including bundled, generated and linked components. Prefer candidates whose rights and obligations are clear; permissive licences commonly reduce integration cost but still may require notices and attribution.
   - Before selection, record compatibility with OSE's intended licence and distribution form; copyright/licence/NOTICE retention; attribution; source-provision, modification-marking or relinking obligations; patent grants or retaliation clauses; and compiler-runtime or linked-library terms where applicable.
   - Copyleft components (including GPL, LGPL and MPL) require a human decision based on their actual terms and the proposed linking and distribution model. Running a separate program does not by itself remove redistribution obligations, and the licence families are not treated as interchangeable.
   - Code with an unclear licence, or with `license_spdx: UNRESOLVED`, may be evaluated locally but not redistributed (ADR 0004).
   - OSE's own licence remains a human decision (spec §9). This ADR does not make it.
7. **Controls,** in force from acceptance (2026-12-03); (a), (c) and (e) still have to be built (follow-up card):
   - **(a)** `tasks/TEMPLATE.md` gains a `## Reuse check` section with lightweight and full forms.
   - **(b)** Independent review verifies that the search fits the capability; obvious candidates were not omitted; licence evidence is from pinned primary source; rejection reasons match target constraints; viable candidates have compile/test evidence; privileged surface and patch burden were compared; and the candidate register was updated.
   - **(c)** `scripts/check_repo.py` requires the section on cards created after acceptance, for any status from IMPLEMENTED onwards. Older cards are exempt by an explicit list. This proves presence only; reviewer judgement proves substance.
   - **(d)** An unresolved licence, any copyleft proposal, or reused code on an authorized/privileged path goes to the human.
   - **(e)** `docs/research/reuse-candidates.md` records capability, candidate/version, evaluation date, licence evidence, outcome, evidence path and a trigger for reconsideration, so work is not repeated or allowed to go silently stale.
8. **Retrospective.**
   - Before M1 closes (OSE-105), apply the check to the OSE-101..104 command code and to the in-repository sha256 duplication.
   - Before each later milestone's planning, apply it to that milestone's roadmap items: the shell grammar, pipes, grep/wc/sort/head/tail, and ps/id/uname.
   - What the human chose in an earlier task stands. The retrospective records what would be done differently and opens follow-up cards; it does not reopen merged work.

## Alternatives considered
- **No rule; reviewer judgement case by case.** This is what happened in OSE-104: the question was never asked.
- **Port a complete userland or shell** (BusyBox, toybox, a POSIX shell). This is rejected as a blanket commitment, as spec §63 already says. A shell such as dash or mksh relies on fork and job control, which ADR 0009 does not provide. Also, an unauthorized external file utility cannot use the OSE/UFSD path until M-5. Individual utilities stay candidates under item 2.
- **Reuse wherever possible, regardless of where the code runs.** Rejected, because importing a large codebase into the SVC 244 window makes privileged review harder (item 5).
- **Ban all reuse except MVS components.** Rejected: it would rebuild well-tested portable code and repeat the bugs that code has already fixed.

## Consequences (incl. what would make us revisit)
- Cards in scope gain a short section. Small helpers pay for a lightweight R0/search note; full evaluations use compile probes only for candidates that survive desk review.
- **Until M-5,** file utilities using the OSE/UFSD path can only be built-ins in the current production shell command path, and those built-ins run authorized. So external R1–R3 file utilities become useful mainly after M-5; public code can still be considered for a small reviewed built-in or for code that needs no OSE file access, such as the parser, sort and sha256.
- New pins enlarge `dependencies.lock.json` and the third-party notices required for every release (spec §9).
- **Revisit:**
  - if M-5 or a process-model change makes unauthorized external commands able to reach files;
  - if the human decides OSE's licence;
  - if reuse checks on several tasks in a row find nothing usable: then narrow the scope in item 1.
