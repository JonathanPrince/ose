# EXP-006 — What the guest reports about cross-memory facilities

Run: OSE-201, `docs/research/2026-12-05-m2-experiments-unprivileged.md` (run `20261205T135938Z-332`): none found in the inspected structures; the facility table lists the ASN-and-LX-Reuse Facility, not enabled (review R201-2).

Resolves: execution-model audit U-6 (X-1: cross-memory services absent from the macros). Platform: MVS/CE guest, disposable image, lease held. Authorized code: none. **No dual-address-space instruction is issued.**

## Sketch
1. Host side: record the Hercules configuration of the guest (`ARCHMODE`, and the facility list Hercules prints at start-up) from the guest's console log.
2. Source side, before the run: list every CVT, ASCB and ASXB field in maclib370 whose description names a linkage table, entry table or authorization index (none is expected). Guest side, an unauthorized program prints those fields, if any, from the running system.
3. Record the operator `D` displays that describe the system (for example `D A,L`), read-only.

## Outcomes
This experiment inspects a few control blocks and displays. It cannot prove that the operating system lacks a service, because a service need not appear in the structures it reads (review R08-1).
- **No contrary evidence found:** none of the inspected fields or displays shows a cross-memory structure. X-1 stays as it is: macro-level absence documented, OS-level absence a hypothesis. The result is recorded as "none found in the inspected structures", never as "confirmed absent".
- **Contrary evidence:** any inspected field or display shows a cross-memory linkage structure. Record both sources and ask for human review (card escalation trigger).

## Cleanup
None (read-only). Discard the image.
