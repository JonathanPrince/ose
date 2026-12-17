# OSE identity SVC — interface contract (draft)

- Kind: **OSE-owned contract, draft** (`ose-*`, drafted after OSE-010 as `README.md` requires). Not accepted; an accepted contract has ADR authority (spec §8).
- ABI version: **1**. Contract revision: draft 0.2, 2026-12-17 (OSE-017 rework r3; draft 0.1 at `f01203a`).
- Design and evidence: [docs/research/2026-12-17-identity-svc-design.md](../research/2026-12-17-identity-svc-design.md); decision: [ADR 0016 (Proposed)](../adr/0016-identity-svc-trusted-entry.md).
- Encoding: every field fixed width, **big-endian**, no padding; character fields EBCDIC, blank-padded on the right; "A" fields are 4-byte addresses whose high byte must be 0 (24-bit addressing). Reserved fields and flag bits must be 0 and are checked.

## 1. Call

| Item | Value |
|---|---|
| Instruction | `SVC 245` (proposal; the number is fixed at implementation approval) |
| R0 on entry | 0 (reserved; nonzero → `EINVAL`) |
| R1 on entry | address of the request descriptor (§2), in the caller's own storage |
| R15 on return | SVC result (§6). 0 = a reply was written; the operation's own result is in the reply header |
| R0 on return | bytes written into the reply buffer (16 + payload) when R15 = 0; 0 otherwise |
| R1–R14 on return | unchanged |
| Caller state | any; unauthorized callers are the intended users. Authorized callers are served and stamped as authorized; no claim is made against them |

**Caller addresses** are exactly three: R1, `req_addr`, `rep_addr`. Each is used only by the SVC, in the caller's address space and under the caller's storage key, and none is passed to any other address space. The trusted pieces use internal addresses (slots, ECBs, anchor, ASCB, TCB) that no caller supplies or can name.

## 2. Request descriptor (40 bytes, read once)

| Off | Len | Field | Rule |
|---|---|---|---|
| 0 | 4 | `eye` | `'OSEQ'` |
| 4 | 2 | `version` | 1 |
| 6 | 2 | `op` | operation (§4) |
| 8 | 4 | `hdrlen` | 40 |
| 12 | 4 | `flags` | 0 (no flags in version 1) |
| 16 | 4 | `corr` | caller's correlation ID, nonzero, echoed in the reply |
| 20 | 4 | `req_len` | 0–4096: bytes of request payload |
| 24 | 4 | `req_addr` | address of the payload; 0 when `req_len` is 0 |
| 28 | 4 | `rep_cap` | 16–4112: size of the reply buffer |
| 32 | 4 | `rep_addr` | address of the reply buffer |
| 36 | 4 | `reserved` | 0 |

**Order of checks.** (1) The descriptor range (R1, 40) passes the range rule; (2) the descriptor is copied in once under the caller's key; (3) only the copy is checked and used from then on.

**Range rule** (for R1/40, `req_addr`/`req_len`, `rep_addr`/`rep_cap`): accepted if the length is 0, or if `address + length` does not wrap and `address + length` ≤ X'01000000' (end-exclusive: the last byte is below 16 MB). A range that fails the rule, or a length outside its field's limits, gives `EINVAL` and **no data moves**. A range that passes but that the caller could not itself fetch (descriptor, request) or store into (reply) gives `EFAULT`.

## 3. Reply buffer

| Off | Len | Field | Rule |
|---|---|---|---|
| 0 | 4 | `eye` | `'OSER'` |
| 4 | 2 | `version` | 1 |
| 6 | 2 | `op` | echoed |
| 8 | 4 | `corr` | echoed |
| 12 | 4 | `result` | the operation's result (§6), 0 on success |
| 16 | n | payload | 0–4096 bytes, by operation |

- The SVC writes the payload first and the 16-byte header **last**.
- **If R15 ≠ 0 the reply buffer's contents are undefined**: a copy-out fault can leave a written prefix. The caller must not read it.
- **Client validation.** Before the call, the client clears bytes 0–15 of the reply buffer and uses a fresh nonzero `corr`. After the call it accepts the reply only if R15 = 0, `eye` = `'OSER'`, `version` = 1, `op` and `corr` equal the request's, and 16 ≤ R0 ≤ `rep_cap`. R15 = 0 without such a header means OSE is not installed (the placeholder SVC returns R15 = 0 and stores nothing): `ENOSYS` in libose.
- If `rep_cap` is too small for the reply, nothing is written and R15 = `EMSGSIZE`.

## 4. Operations (version 1)

| op | Name | Request payload | Reply payload | Who may call |
|---|---|---|---|---|
| 1 | `PING` | none | 16 bytes: server generation (4), slots free (4), slots retired (4), server ECBs allocated (4) | anyone |
| 2 | `WHOAMI` | none | 28 bytes: user (8), group (8), ASID (2), reserved (2) = 0, OSE generation (4), flags (4: X'80000000' caller authorized, X'40000000' caller in supervisor state) — exactly what the SVC stamped | anyone |
| 16 | `FILE` | a file operation, encoded per the later file contract (M3 card); not defined here | per that contract | anyone; the server applies OSE permissions |
| 255 | `REGISTER` | none | 8 bytes: new server generation (4), slots in the pool (4) | handled by the SVC itself, with no server and no slot (design §7.3): the step is authorized (`TESTAUTH` APF) **and** the ACEE user is `OSED` in group `OSEDGRP` **and** no server is registered or dying. Else R15 = 0 with reply `result` `EPERM` (not authorized, wrong user) or `EAGAIN` (a server exists or is ending) |

Unknown `op`: R15 = `EINVAL`. `PING`, `WHOAMI` and `FILE` go to the server; with no server registered they give R15 = `ENOSYS`. How the server takes slots, replies and deregisters is internal to the trusted pieces (design §6) and not part of this contract.

## 5. What the server receives (internal, for review)

The slot holds the descriptor fields `version`, `op`, `corr`, the request payload (copied once), and fields written **only by the SVC**:

| Field | Source |
|---|---|
| user (CL8), group (CL8), ACEE flags (1) | the caller's ACEE through `ASXBSENV` (design §3) |
| ASID (2), ASCB address (4) | R7 on entry (checked against `PSAAOLD`), `ASCBASID` |
| OSE generation (4) | the anchor's generation table for that ASID |
| caller TCB address (4) | R4 on entry |
| caller key (4 bits), problem state (1 bit), authorized (1 bit) | the caller's RB old PSW; `TESTAUTH` |
| server generation (4) | the registration the SVC queued against |
| slot sequence (4) | anchor counter |

Nothing the caller supplies can set these.

## 6. Result values

Numeric values are libc370's (`include/errno.h` at `fcde4e88`) and OSE's `ENOSYS` (`src/libose/include/errno.h`).

| Name | Value | As R15 (from the SVC; no reply written) | As reply `result` (R15 = 0) |
|---|---|---|---|
| — | 0 | reply written | success |
| `EPERM` | 1 | no valid ACEE, ASXB or ASCB | `REGISTER` refused (not authorized or wrong user); later, an OSE permission refusal |
| `EIO` | 5 | **transport failure**: the server ended while the request was queued or taken (a write may have taken effect) | the server failed while handling the request and recovered (a write may have taken effect) |
| `EFAULT` | 14 | a descriptor, request or reply range the caller cannot access in its own key | — |
| `EINVAL` | 22 | bad eye catcher, version, `hdrlen`, op, flags, reserved field, R0, a length out of range, or a range that fails the range rule | operation-specific |
| `EAGAIN` | 35 | quota for this address space, or the pool, is exhausted | `REGISTER`: a server is registered or ending |
| `EMSGSIZE` | 40 | `rep_cap` too small for the reply | — |
| `ENOSYS` | 134 | no OSE server is registered (or, seen by the client, OSE is not installed) | — |

An interrupted caller (cancel, attention, ABEND while waiting) does not return; its request is abandoned, and the server may still complete it.

## 7. Limits (version 1, proposals)

| Item | Value |
|---|---|
| Request payload | 4096 bytes |
| Reply payload | 4096 bytes |
| Slots in the pool | 32 (fetch-protected key-0 CSA, subpool 231) |
| Slots in use per address space | 4 |
| Timeout | none (design §6.5, open item O-3) |

## 8. Versioning

A new field or operation is a new `version`; the SVC serves every version it knows and refuses others with `EINVAL`. Layouts of a version never change after the contract is accepted.
