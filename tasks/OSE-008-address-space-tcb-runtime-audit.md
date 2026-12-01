# OSE-008 — Address-space/TCB mechanisms and C runtime audit
Status: IMPLEMENTED (2026-12-01; independent high-tier review next; two items for human review: X-6 conflict, EXP-007 approval)
Milestone: M0b (after reusable platform gate)
Dependencies: OSE-014 (M0a independently accepted with human gate approval); OSE-002, OSE-004 (needs the toolchain facts)
Owner: coordinator
Risk: high
Model tier: high
Reviewer tier: high
Budget: local-only
Branch: task/OSE-008-execution-model-audit
Guest resources: none for the audit. The experiments are designed here and run in M2.
Baseline commit: b4e90f1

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
- **Changed files / commits:**
  - `docs/research/2026-12-01-execution-model-audit.md`: X-1 mechanisms, X-2 runtime model, X-3 libc370 global state G-1..G-9, X-4 process models PM-A/B/C, X-5 address-space creation, X-6 conflicting sources, X-7 `ASXBPSWD`, X-8 unknowns, X-9 implications;
  - `docs/research/experiments/EXP-001` to `EXP-007` (designs only);
  - `docs/research/README.md` index row; this card; `docs/status.md`; `tasks/usage.jsonl`.
- **Commands run, RC, evidence paths:**
  - Source reading at the pins (maclib370 `e85286a7`, libc370 `fcde4e88`, cc370 `802dde1c`, Sysgen `4746195d`, RAKF `941b07dc`) with grep/awk over `artifacts/cache/src/`.
  - libc370 static-storage scan: `python -I artifacts/evidence/ose-008/libc370-static-scan.py .` run in `artifacts/cache/src/libc370`, RC 0, 183 items, 93 not `const`. Local evidence (not committed; `artifacts/` is ignored): `libc370-static-scan.py` sha256 `0cf67204…3a4cfd`, `libc370-static-scan.json` sha256 `28d3a627…b1fdbe`. Every non-`const` item was then checked by hand (X-3).
  - Dual-address-space opcode check: awk over all 1,035 maclib370 members, no hit.
  - `python scripts/check_repo.py` and `git diff --check`: see the commit.
- **Tests not run and why:** no guest run and no experiment: the card designs experiments for M2 on disposable images. The host suite was not rerun for a documents-only change.
- **Decisions / ADRs:** none taken. For the human:
  1. **X-6 conflicting sources** (card escalation trigger): Sysgen's setup notes say a TSO-SUBMITted job has no RAKF user; OSE-007 M-8 reads ZP60034 as supplying the submitter's identity. OSE-007 E-5 decides.
  2. **EXP-007** is a negative test (can an ordinary user START a procedure, which would run as STC/STCGROUP with SVC244). Design only; running it needs approval. A positive result meets OSE-007's escalation trigger.
  3. **PM-B and a multi-user PM-C need new authorized code** (a launcher that replaces the STC identity before user code runs), in addition to the M-5 SVC (spec §3.2).
  4. EXP-002 and EXP-004 step 5 change a disposable image (`SYS2.PROCLIB`, a cancelled address space) and need approval when scheduled.
- **Known defects / blockers:** none blocking. Found by reading, upstream libc370 (no upstream contact from OSE): G-5 `inet_ntoa` buffer per process, G-6 socket `error` word and G-7 `@@IDCAMS` save areas are shared between threads without serialization; `signal()`/`raise()` store through NULL when there is no GRT. `ASXBPSWD` (X-7) is unknown until EXP-005; a readable, filled field would be reported privately first.
- **Next action:** independent high-tier review; then OSE-010 with PM-C as the proposed M2 starting point.
- **Usage/cost if available:** not measured.
## Independent review and gate result

### Scheduling amendment — 2026-11-27
Human direction: prioritize the reusable MVP development platform. This task remains BACKLOG until M0a acceptance recorded in OSE-014. Existing technical acceptance criteria and security requirements are unchanged; reuse the accepted platform when work starts.
