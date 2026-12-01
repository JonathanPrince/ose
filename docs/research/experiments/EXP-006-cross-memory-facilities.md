# EXP-006 — What the guest reports about cross-memory facilities

Resolves: execution-model audit U-6 (X-1: cross-memory services absent from the macros). Platform: MVS/CE guest, disposable image, lease held. Authorized code: none. **No dual-address-space instruction is issued.**

## Sketch
1. Host side: record the Hercules configuration of the guest (`ARCHMODE`, and the facility list Hercules prints at start-up) from the guest's console log.
2. Source side, before the run: list every CVT, ASCB and ASXB field in maclib370 whose description names a linkage table, entry table or authorization index (none is expected). Guest side, an unauthorized program prints those fields, if any, from the running system.
3. Record the operator `D` displays that describe the system (for example `D A,L`), read-only.

## Pass/fail
- **Confirmed absent:** no OS structure for PC/PT linkage exists, whatever the emulator offers. X-1 stands.
- **Contradiction:** any OS structure for cross-memory linkage is found. Record both sources and ask for human review (card escalation trigger).

## Cleanup
None (read-only). Discard the image.
