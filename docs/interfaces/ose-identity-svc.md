# OSE identity SVC — interface contract (draft)

- Kind: **OSE-owned contract, draft** (`ose-*`, drafted after OSE-010 as `README.md` requires). Not accepted; an accepted contract has ADR authority (spec §8).
- ABI version: **1**. Contract revision: draft 0.1, 2026-12-17 (OSE-017).
- Design and evidence: [docs/research/2026-12-17-identity-svc-design.md](../research/2026-12-17-identity-svc-design.md); decision: [ADR 0016 (Proposed)](../adr/0016-identity-svc-trusted-entry.md).
- Encoding: every field fixed width, **big-endian**, no padding; character fields EBCDIC, blank-padded on the right; "A" fields are 4-byte addresses whose high byte must be 0 (24-bit addressing). Reserved fields and flag bits must be 0 and are checked.

## 1. Call

| Item | Value |
|---|---|
| Instruction | `SVC 245` (proposal; the number is fixed at implementation approval) |
| R0 on entry | 0 (reserved; nonzero → `EINVAL`) |
| R1 on entry | address of the request descriptor (§2), in the caller's own storage |
| R15 on return | SVC result (§6): 0 = a reply was written (the operation's own result is in the reply header) |
| R0 on return | bytes stored into the reply buffer (0 if R15 ≠ 0) |
| R1–R14 on return | unchanged |
| Caller state | any; unauthorized callers are the intended users. Authorized callers are served and audited as authorized; no claim is made against them |

Every address in a descriptor is used only by the SVC, in the caller's address space and under the caller's storage key; none is passed to any other address space.

**Presence check.** Without OSE installed, SVC 245 is a placeholder that returns R15 = 0 and stores nothing. A client must treat a reply without the `OSER` eye catcher and its own correlation ID as "not installed" (`ENOSYS`).

## 2. Request descriptor (40 bytes, read once)

| Off | Len | Field | Rule |
|---|---|---|---|
| 0 | 4 | `eye` | `'OSEQ'` |
| 4 | 2 | `version` | 1 |
| 6 | 2 | `op` | operation (§4) |
| 8 | 4 | `hdrlen` | 40 |
| 12 | 4 | `flags` | 0 (no flags in version 1) |
| 16 | 4 | `corr` | caller's correlation ID, echoed in the reply |
| 20 | 4 | `req_len` | 0–4096: bytes of request payload |
| 24 | 4 | `req_addr` | address of the payload; 0 when `req_len` is 0 |
| 28 | 4 | `rep_cap` | 16–4112: size of the reply buffer |
| 32 | 4 | `rep_addr` | address of the reply buffer |
| 36 | 4 | `reserved` | 0 |

Shape checks before any data moves: every length within its range; for each (address, length) pair, `address + length` does not wrap and is ≤ X'01000000'. Data moves only under the caller's key (design §5); a range the caller could not itself fetch (request) or store (reply) gives `EFAULT`.

## 3. Reply buffer

| Off | Len | Field | Rule |
|---|---|---|---|
| 0 | 4 | `eye` | `'OSER'` |
| 4 | 2 | `version` | 1 |
| 6 | 2 | `op` | echoed |
| 8 | 4 | `corr` | echoed |
| 12 | 4 | `result` | the operation's errno value (§6), 0 on success |
| 16 | n | payload | 0–4096 bytes, by operation |

R0 = 16 + n. If `rep_cap` is too small for the operation's reply, nothing is moved and R15 = `EMSGSIZE`.

## 4. Operations (version 1)

| op | Name | Request payload | Reply payload | Who may call |
|---|---|---|---|---|
| 1 | `PING` | none | 8 bytes: server generation (4), pool slots free (4) | anyone |
| 2 | `WHOAMI` | none | 28 bytes: user (8), group (8), ASID (2), reserved (2) = 0, OSE generation (4), flags (4: X'80000000' caller authorized) — exactly what the SVC stamped | anyone |
| 16 | `FILE` | a file operation, encoded per the later file contract (M3 card); not defined here | per that contract | anyone; the server applies OSE permissions |
| 255 | `REGISTER` | 8 bytes: server ECB address (4, in the server's own key-0 storage), reserved (4) = 0 | 8 bytes: anchor generation (4), slots (4) | authorized **and** ACEE user = the configured server user **and** no live server; else `EPERM` or `EBUSY`-equivalent `EAGAIN` |

Unknown `op`: `EINVAL`. The server-side protocol for taking slots, replying and deregistering is internal to the trusted pieces (design §6) and not part of this contract.

## 5. What the server receives (internal, for review)

The slot holds the descriptor fields `version`, `op`, `corr`, the request payload (copied once), and fields written **only by the SVC**:

| Field | Source |
|---|---|
| user (CL8), group (CL8), ACEE flags (1) | the caller's ACEE through `ASXBSENV` (design §3) |
| ASID (2), ASCB address (4) | R7 on entry, `ASCBASID` |
| OSE generation (4) | the anchor's generation table for that ASID |
| caller TCB address (4) | R4 on entry |
| caller key (4 bits), problem state (1 bit), authorized (1 bit) | the caller's RB old PSW; `TESTAUTH` |
| slot sequence (4) | anchor counter |

Nothing the caller supplies can set these.

## 6. Result values (R15 and the reply's `result`)

Numeric values are libc370's (`include/errno.h` at `fcde4e88`) and OSE's `ENOSYS` (`src/libose/include/errno.h`).

| Name | Value | R15 (SVC) meaning |
|---|---|---|
| — | 0 | reply written |
| `EPERM` | 1 | no valid ACEE; or `REGISTER` refused |
| `EIO` | 5 | the server ended or failed while handling the request (a write may have taken effect) |
| `EFAULT` | 14 | a descriptor, request or reply range the caller cannot access in its own key |
| `EINVAL` | 22 | bad eye catcher, version, `hdrlen`, op, flags, reserved field, or a length out of range |
| `EAGAIN` | 35 | quota for this address space, or the pool, is exhausted; or a server is already registered |
| `EMSGSIZE` | 40 | `rep_cap` too small for the reply |
| `ENOSYS` | 134 | no OSE server is registered (or, seen by the client, OSE is not installed) |

An interrupted caller (cancel, attention, ABEND while waiting) does not return; its request is abandoned, and the server may still complete it.

## 7. Limits (version 1, proposals)

| Item | Value |
|---|---|
| Request payload | 4096 bytes |
| Reply payload | 4096 bytes |
| Slots in the pool | 32 (fetch-protected key-0 CSA, subpool 231) |
| Slots in use per address space | 4 |
| Timeout | none (design §6.4, open item O-3) |

## 8. Versioning

A new field or operation is a new `version`; the SVC serves every version it knows and refuses others with `EINVAL`. Layouts of a version never change after the contract is accepted.
