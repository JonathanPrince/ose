# Architecture decision records

- Files are named `NNNN-short-title.md` and numbered sequentially. A number is never reused.
- Status is one of `Proposed`, `Accepted`, `Rejected`, `Superseded by NNNN` or `Deprecated`. Only the human maintainer sets `Accepted`.
- Once an ADR is Accepted it is immutable. To change it, write a new ADR that supersedes it.
- Per spec §8, approved ADRs outrank the specification. A Proposed ADR has no authority over the spec.
- Every new interface or dependency decision needs an ADR (spec §7).
- Each ADR cites its evidence (research notes, test IDs) and labels its confidence as `observed`, `documented` or `hypothesis`.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-repository-as-shared-memory.md) | Repository as shared memory; task protocol | Proposed |
| [0002](0002-evidence-and-provenance.md) | Evidence, provenance and confidence labels | Proposed |
| [0003](0003-m0-build-host.md) | M0 build host on a Windows workstation | Proposed (open options) |
| [0004](0004-dependency-pinning.md) | Dependency pinning and upstream patch policy | Proposed |
| [0005](0005-pins-for-components-sysgen-does-not-pin.md) | Pins for components Sysgen does not pin (toolchain, Hercules, MVP) | Proposed |
| [0006](0006-hercules-direct-build-and-debian-package-pins.md) | Build Hercules directly at its pinned commit; pin build-host Debian packages (supersedes part of 0005 §2) | Accepted |
| [0007](0007-mvp-package-workflow-for-the-platform.md) | MVP package workflow for the M0a platform (offline UPDATE patch, MVSCE01 installs, two C examples) | Proposed |
| [0008](0008-platform-version-and-ose-consumption.md) | Platform foundation version, ownership and OSE consumption (semver; OSE canonical until cut-over, then the platform repository; OSE vendors pinned releases checked against the manifest) | Proposed |
| [0009](0009-process-model-direction.md) | Process model direction: single-user PM-C lab first (shell authorized via SVC 244); multi-user via PM-B or launcher + M-5, gated by M2 measurements and M3 | Accepted 2026-12-02 |
| [0010](0010-ufsd-reuse-with-trusted-entry.md) | UFSD reuse: keep UFSD, never trust its client-asserted identity, put the M-5 trusted entry in front | Accepted 2026-12-02 |
| [0011](0011-identity-approach-m5-trusted-entry.md) | Identity approach: M-5 OSE user SVC, fail closed on no ACEE; no implementation while P-4..P-6 are open | Accepted 2026-12-02 |
| [0012](0012-reuse-of-public-software.md) | Reuse before building: lightweight/full checks, R0 first then evidence-based candidate choice, MVS 3.8j fit, trusted-surface and licence obligations | Accepted 2026-12-03 (OSE-018) |
| [0013](0013-process-prototype-spawn-wait-exit.md) | Process prototype: spawn, wait and exit as subtasks of the lab shell (PM-C); verified copy via libc370 `CTHREAD`; no SVC 244 window while a child lives | Accepted |
| [0014](0014-functionality-led-utilities.md) | Functionality-led delivery: keep the native shell, deliver small utilities as interfaces mature, retain M-5/security/review gates | Accepted |
| [0015](0015-m2-result-process-model-and-m3-entry.md) | M2 result: PM-C (address space per user, subtask per process) is the process model for the lab and M3; PM-A rejected, PM-B not the base; M3 entry needs M-5 (OSE-017), UFSD fixes and cross-address-space tests | Accepted 2026-12-12 (OSE-205) |
| [0016](0016-identity-svc-trusted-entry.md) | M-5 trusted entry: a type 3 SVC that reads the ACEE and copies only in the caller's key (`MVCK`; replaces P-4..P-6), one OSE server `OSED` in front of UFSD with polled hand-off, a resource manager; gated on E-1, E-2, E-6a, E-6b | Proposed 2026-12-17 (OSE-017) |

Architecture ADRs 0009–0011 (process model, UFSD reuse, identity) were proposed by OSE-010 from M0 evidence and accepted at the M0b gate. The service ABI follows OSE-017; its design and implementation gates remain separate.

## Template

```
# NNNN — Title
Status: Proposed
Date:
Deciders:
Supersedes / superseded by:

## Context (with evidence links and confidence)
## Decision
## Alternatives considered
## Consequences (incl. what would make us revisit)
```
