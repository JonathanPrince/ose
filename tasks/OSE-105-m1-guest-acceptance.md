# OSE-105 — M1 acceptance suite: persistence across IPL, binary roundtrip, failures (single-user lab)
Status: CLAIMED (2026-12-03)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101..OSE-104
Owner: coordinator
Risk: medium
Model tier: standard
Reviewer tier: high and human (M1 gate)
Budget: local-only
Branch: task/OSE-105-m1-guest-acceptance
Guest resources: lease required (disposable images; snapshot baseline as OSE-006)
Baseline commit: 9af2eb8

## Goal and non-goals
Goal: one guest suite that demonstrates the spec M1 row: `OMVS` starts and exits cleanly; `hello` and the basic commands work; files survive an IPL; binary data round-trips; failure cases (full disk, UFSD stopped, command ABEND) are reported, not silent. The evidence is labelled single-user lab only.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- Spec §5 M1 row; the OSE-006 harness pattern (two phases around an IPL, evidence export); OSE-101..104.

## Allowed files / interfaces
`tests/guest/m1/`, `docs/status.md` (M1 gate rows), this card, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `sh tests/guest/m1/run.sh` on a disposable volume returns 0 with every test PASS, clean shutdowns and no UFSD ABEND except deliberate ones.
2. Phase 2, after an IPL, reads back phase 1's files byte for byte.
3. An independent repeat on a fresh volume passes.
4. The M1 gate rows in `docs/status.md` point to the evidence; the human decides M1.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- Any result that suggests another user's data is reachable through OSE → stop and report privately (OSE-007 trigger).

## Reuse retrospective (ADR 0012 item 8)
Due before M1 closes. It records what would be done differently and proposes follow-up work; it does not reopen merged work (item 8). Desk review only: nothing was compiled.

**sha256, three copies.**
- The copies are in `src/utils/ufstest/ufstest.c` (OSE-006) and `tests/guest/posix/posixt.c` (OSE-102); the latter says it copied the former. `tests/guest/omvs/omvsth.c` (OSE-104) says it copied posixt.c.
- All three are test code. omvsth.c runs inside the OMVST test build's SVC 244 window, never in the production OMVS.
- **R0 (searched: the OSE tree, pinned libc370 `fcde4e8`, ufsd `1a63bf5`, MVP):** no digest in the platform libraries. Inside OSE, the first copy should have been factored into one shared test source instead of being copied twice.
- **R1 candidate found:** `mvslovers/crypto370`, the library that the pinned httpd 4.5.1 already declares (`httpd/mbt.toml`: `"mvslovers/crypto370" = ">=1.0.1"`).
  - Version: tag v1.0.1, commit `f05595d7baa0cb2f44cbda535fee4a6639c032a5`.
  - Licence: MIT (`LICENSE`). Its sha256 sources say "Based on Brad Conte's crypto-algorithms (public domain)" (`src/sha256*.c`, README "Origin and licenses").
  - It has an MVS test (`test/mvs/tstsha.c`) and 8-character external names (`asm("SHA256I")` etc.).
  - It is not in `dependencies.lock.json`.
- **What would be done differently:** run the reuse check before the second copy. That would most likely have chosen crypto370 (R1), or else one R0 source.
- **Follow-up (proposed, not started):** a card that pins crypto370 under ADR 0004 and replaces the three copies. Adding the pin is a dependency change, so the human decides. Until then the three copies stay; they are test code, and every guest suite that uses one compares its output with a sha256 the host computes itself.

**OSE-101..104 command code.** The OSE-018 first pass (its "retrospective sample") stands, checked again here:
- `omvscmd.c` file built-ins: public userlands (sbase, toybox, BSD) were rejected for now. An external form cannot reach UFSD before M-5, and a built-in puts the code in the SVC 244 window (item 5); libose also lacks the `stat`/`lstat`/`chmod`/`utimes` they need. Reconsider them as external commands after M-5.
- `omvsargs.c` word splitting (46 lines): R4 justified. A full shell grammar (pipes, redirection, `$`) needs a full evaluation before it is written (M2 planning).
- `echo`, `pwd`, `cd`, `export`, `unset`, the environment table and block, SVC 244 and terminal code: shell built-ins or OSE glue, exempt under item 1 apart from R0. No duplication was found in them.
- **Would be done differently:** nothing in the command code, apart from recording this check on the card at the time.

These entries belong in the candidate register `docs/research/reuse-candidates.md` once OSE-019 creates it.

## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
