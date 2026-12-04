# OSE-NNN — title
Status: BACKLOG
Milestone:
Dependencies:
Owner:
Risk: low / medium / high
Model tier:
Reviewer tier:
Budget: local-only unless explicitly approved
Branch: task/OSE-NNN-slug
Guest resources: none / lease required (see tasks/README.md)
Baseline commit:

## Goal and non-goals
## Inputs and primary references
## Allowed files / interfaces
## Reuse check
ADR 0012 item 3. Complete before IMPLEMENTED; `scripts/check_repo.py` requires this section on cards created after 2026-12-03. Use one form. "Not looked" is not an allowed entry; "no candidate exists" names the places searched.

Lightweight note (a small helper, ordinary test or host code):
- **R0:** what in OSE or the pinned platform already does this, and whether it is reused or factored instead of copied.
- **Places and candidates searched:**
- **Why no full evaluation:** why a dependency or compile probe would cost more than the helper. If a serious candidate appears, switch to the full form.

Full evaluation (a non-trivial user-facing utility or command, a third-party dependency, a parser/format/algorithm beyond a trivial helper, security-sensitive or authorized code, a maintained build/release tool):
- **R0 result:**
- For each serious candidate (R1 pinned MVS-ecosystem component, R2 portable source unchanged, R3 with small patches):
  - name; source URL; pinned commit, or "not pinned: rejected at desk review";
  - licence evidence from the LICENSE file at the pin (ADR 0012 item 6; copyleft or `UNRESOLVED` → the human);
  - fit against ADR 0012 item 4 (process model, authorization, cc370/libc370 ABI, EBCDIC, 8-character names and 24-bit storage, libose and TPUT, security, build and maintenance);
  - compile/test evidence if it survived desk review; missing symbols, patch and binary sizes where relevant;
  - authorized audit surface, if it would run in the SVC 244 window (item 5);
  - decision and the decisive reason.
- **Selected:** R0–R4 and why; register row added to `docs/research/reuse-candidates.md`.

Target-only glue (SVC 244 handling, TSO terminal code, the registry, the environment block, MVS control blocks) is exempt from the public-candidate search (item 1); still record the R0 duplication check.

## Acceptance tests (commands and expected outcomes)
## Escalation triggers
## Handoff
- Changed files / commits:
- Commands run, RC, evidence paths:
- Tests not run and why:
- Decisions / ADRs:
- Known defects / blockers:
- Next action:
- Usage/cost if available:
## Independent review and gate result
