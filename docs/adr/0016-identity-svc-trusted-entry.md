# 0016 — The M-5 trusted entry: a type 3 SVC that copies in the caller's key, and one OSE server in front of UFSD
Status: Proposed
Date: 2026-12-17
Deciders: the human maintainer, after independent high (security) review
Supersedes / superseded by: — (refines ADR 0011; settles its decision 3 gate in design, subject to experiment E-6)

## Context (with evidence links and confidence)
Design and every citation: `docs/research/2026-12-17-identity-svc-design.md` (OSE-017). Summary:
- ADR 0011 chose M-5 (an OSE user SVC as the only way in) and blocked any implementation while the pointer, key and residency rule P-4..P-6 was open. The candidate rule (check the key per 2 KB block with `LRA` + `ISK`, keep it valid with `PGFIX`) cannot hold: a fixed page can change frame across a swap (GC28-0628-3 p. 85; EXP-008 P8-3; documented).
- IBM's integrity convention for system-key routines is to **assume the user's key before accessing a user-specified area** (GC28-0628-3 pp. 42–43; documented). The caller's key is in the caller's RB old PSW, found from the SVRB (`MODESET KEYADDR=RBT234`, pp. 173–174; `MODESET.macro:173-181`; documented).
- `MVCK` checks its source in a key given in a register and its destination in the PSW key, at each access. The pinned Hercules builds it for S/370 with no run-time facility check (`feat370.h:35`, `opcode.c:3872`, `control.c:2790-2845`; documented from source, **not observed** on the guest).
- The pinned Sysgen already defines user SVCs 240–255, odd numbers type 3, unrestricted, with `IEFBR14` placeholders; only 244 (RAKF) is real (`sysgen01.jcl:647-664`, `sysgen00.jcl:222-260`; documented).
- Installation resource managers (`IEAVTRML`) get control at every task and address-space end (GC28-0628-3 pp. 64–65; documented). Fetch-protected CSA is subpool 231 (p. 82).
- UFSD trusts the client's identity, has predictable unbound tokens and no read checks, and its sessions leak after an ABEND (OSE-005, OSE-006; observed and documented).
- Anyone can START any procedure, which runs as STC/STCGROUP (UD-5, EXP-007; observed).

## Decision
1. **Entry.** OSE's trusted entry is one **type 3 SVC**, unrestricted (callable unauthorized), entered in key 0, enabled, with no locks and an ESTAE. Proposed number 245 (`IGC0024E`); the number is the human's choice at implementation.
2. **Identity** is read by the SVC at every call from `PSAAOLD`/R7 → `ASCBASXB` → `ASXBSENV` → ACEE, with eye-catcher and length checks. No valid ACEE: refuse (`EPERM`). Nothing in a request names an identity or an ASID. The stated limits of ADR 0011 decision 2 stand (identity per address space; nothing claimed against authorized callers).
3. **Copy rule (replaces P-4..P-6).** Caller data moves only with `MVCK`: in, with the source checked in the caller's key; out, with the PSW key set to the caller's key and the source in key 0. The caller's key comes from the caller's RB old PSW, never from the request. Each access is checked by the hardware when it happens, so no prior key check, page fix or residency rule is needed; a protection exception during a move becomes `EFAULT` through the ESTAE. Requests are validated only after they are copied, and never read from the caller again. Shape checks (maximum length, no wrap, below 16 MB) stay.
4. **Hand-off.** The SVC copies a request into a slot of a fixed pool in **fetch-protected key-0 CSA** (subpool 231), stamps identity, ASID, ASCB, OSE generation and caller TCB, queues it, cross-memory POSTs the server, and waits; the server answers in the slot; the SVC copies the reply back. No pointer crosses an address space. Slot ownership moves only by compare-and-swap through stated states, so exactly one party frees each slot. Per-address-space quota and a bounded pool.
5. **Server.** One OSE server address space (`OSED`), APF-authorized, with its own RAKF started-task user. It registers through the SVC, which accepts it only if it is authorized, runs as that user, and no live instance is registered. It takes nothing from START parameters.
6. **UFSD** stays behind `OSED`: `OSED` is OSE's only UFSD client, holds every UFSD token, and opens one UFSD session per (ASID, OSE generation), owner set from the stamped identity.
7. **Cleanup** by an installation resource manager in `IEAVTRML`: at task end, abandon the task's slots; at address-space end, abandon its slots, retire its generation and have the server close its UFSD sessions; at the server's end, fail every waiting request.
8. **Gate.** No implementation card is proposed until experiments **E-1** (ACEE key), **E-2** (problem state cannot store into its ACEE/ASXB) and **E-6** (`MVCK` and the RB-key source on the guest) have run on a disposable leased image with human approval, and the human accepts decision 3 as resolving P-4..P-6. Each piece (SVC, resource manager, server, libose client) is then its own card with independent security review and human approval.

## Alternatives considered
- **P-4..P-6 as drafted (`LRA` + `ISK` under `PGFIX`):** rejected; a swap can change the frame after the check (documented).
- **Two-step copy through a caller-key staging area (no `MVCK`):** kept only as a fallback if E-6 fails; whether an unauthorized task can free or rekey the staging storage is open.
- **The SVC calls UFSD in line (no server):** fewer moving parts, but the SVC would hold UFSD tokens per address space, carry OSE's future permission policy in authorized code that runs in every caller, and still need a resource manager. Rejected in favour of a small SVC.
- **A new file service replacing UFSD, or patching UFSD's router:** duplicates UFSD's storage engine without evidence of need, or changes upstream code; rejected (spec §3.2).
- **M-4 (an authorized broker in the user's address space):** not pursued (ADR 0011).
- **Refuse authorized callers at the SVC:** gives nothing, because they can bypass the SVC; their calls are audited as authorized instead.

## Consequences (incl. what would make us revisit)
- OSE gains three pieces of authorized code (SVC, resource manager, server), each a platform change by trusted installation with an IPL (CLPA), and each needing independent security review. The resource manager runs at every task end on the system.
- Unprivileged OSE programs reach files without SVC 244, which is the step ADR 0015 decision 5.1 requires for M3; until those cards are done, ADR 0009's single-user lab stands.
- Multi-user file confidentiality still needs OSE's own permission checks in `OSED` (UFSD has none for reads) and the site closing A-1..A-10; G-6 and G-15 still need fixes before M3.
- Revisit if: E-6 shows `MVCK` unavailable or behaving otherwise on the guest; E-2 shows a problem-state program can change its ACEE or ASXB; E-1 shows the ACEE is not in key 0; the pool or quota cannot bound CSA under the budget note's limits; or a supported cross-memory facility appears.
