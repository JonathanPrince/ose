# OSE identity SVC — interface contract (draft)

- Kind: **OSE-owned contract, draft** (`ose-*`, drafted after OSE-010 as `README.md` requires). Not accepted; an accepted contract has ADR authority (spec §8).
- ABI version: **1**. Contract revision: draft 0.4, 2026-12-18; the design was capped by the human on 2026-12-19 with open limits (design §13), and this draft is not to be implemented until they are dealt with (OSE-017 rework r5: reply sizes for local calls, `EMSGSIZE` for every reply, saved entry registers, ticket lifetime; draft 0.3 at `c67ba38`, 0.2 at `e7285cf`, 0.1 at `f01203a`).
- Design and evidence: [docs/research/2026-12-17-identity-svc-design.md](../research/2026-12-17-identity-svc-design.md); decision: [ADR 0016 (Proposed)](../adr/0016-identity-svc-trusted-entry.md).
- Encoding: every field fixed width, **big-endian**, no padding; character fields EBCDIC, blank-padded on the right; "A" fields are 4-byte addresses whose high byte must be 0 (24-bit addressing). Reserved fields, flag bits and fields a call does not use must be 0 and are checked.

## 1. Call

| Item | Value |
|---|---|
| Instruction | `SVC 245` (proposal; the number is fixed at implementation approval) |
| R0 on entry | 0 (reserved; nonzero → `EINVAL`) |
| R1 on entry | address of the request descriptor (§2), in the caller's own storage |
| R15 on return | SVC result (§6) |
| R0 on return | `SUBMIT`: the ticket. `RESULT`, `WHOAMI`, `REGISTER`: bytes written into the reply buffer (16 + payload) when R15 = 0; the required reply size when R15 = `EMSGSIZE`. Otherwise 0 |
| R1–R14 on return | unchanged (the SVC saves the entry registers before any macro or service it uses, and restores R1 from that copy) |
| Blocking | **non-blocking**: no call waits for the server and the SVC sets no timer; every call returns after a bounded amount of work. A page fault on the caller's own storage during a copy can suspend the task until the page is in. The client waits between `RESULT` calls on its own task's timer |
| Caller state | any; unauthorized callers are the intended users. Authorized callers are served and stamped as authorized; no claim is made against them |

**Caller addresses** are exactly three: R1, `req_addr`, `rep_addr`. Each is used only by the SVC, in the caller's address space and under the caller's storage key; none is passed to any other address space. A **ticket** is not an address: byte 0 is a slot index, bytes 1–3 a slot generation. It is valid only in the address space instance that received it (same ASID and OSE address-space generation), only from the task that received it and with its `corr`, and only until the slot is freed. A ticket never names a different request within an IPL (slot generations do not wrap). The address-space check is the intended security boundary, with open limits L-1 and L-2 (design §13); the task and `corr` checks only keep one address space's tasks from mixing up their requests, because a TCB address can be reused by a later task of the same address space (design §6.2).

## 2. Request descriptor (48 bytes, read once)

| Off | Len | Field | Rule |
|---|---|---|---|
| 0 | 4 | `eye` | `'OSEQ'` |
| 4 | 2 | `version` | 1 |
| 6 | 2 | `call` | 1 `SUBMIT`, 2 `RESULT`, 3 `CANCEL`, 4 `WHOAMI`, 255 `REGISTER` |
| 8 | 4 | `hdrlen` | 48 |
| 12 | 4 | `flags` | 0 (no flags in version 1) |
| 16 | 2 | `op` | `SUBMIT`: the operation (§4); other calls: 0 |
| 18 | 2 | `reserved` | 0 |
| 20 | 4 | `corr` | nonzero. `SUBMIT`, `WHOAMI`, `REGISTER`: the caller's fresh ID, echoed in the reply. `RESULT`, `CANCEL`: the `corr` of the `SUBMIT` the ticket came from |
| 24 | 4 | `ticket` | `RESULT`, `CANCEL`: the ticket; others: 0 |
| 28 | 4 | `req_len` | `SUBMIT`: 0–4096; others: 0 |
| 32 | 4 | `req_addr` | `SUBMIT` with `req_len` > 0: payload address; otherwise 0 |
| 36 | 4 | `rep_cap` | `RESULT`, `WHOAMI`, `REGISTER`: 16–4112 (outside → `EINVAL`); less than the call's reply size (§3) → `EMSGSIZE`; others: 0 |
| 40 | 4 | `rep_addr` | with `rep_cap`: reply buffer address; otherwise 0 |
| 44 | 4 | `reserved` | 0 |

**Order of checks.** (1) The descriptor range (R1, 48) passes the range rule; (2) the descriptor is copied in once under the caller's key; (3) only the copy is checked and used. A bad request or reply range is therefore reported only after the descriptor has been read.

**Range rule** (for R1/48, `req_addr`/`req_len`, `rep_addr`/`rep_cap`): accepted if the length is 0, or if `address + length` does not wrap and `address + length` ≤ X'01000000' (end-exclusive). A range that fails, or a length outside its limits, gives `EINVAL` and no data of that range moves. A range that passes but that the caller could not itself fetch (descriptor, request) or store into (reply) gives `EFAULT`.

## 3. Reply buffer (`RESULT`, `WHOAMI`, `REGISTER`)

| Off | Len | Field | Rule |
|---|---|---|---|
| 0 | 4 | `eye` | `'OSER'` |
| 4 | 2 | `version` | 1 |
| 6 | 2 | `op` | `RESULT`: the submitted `op`; `WHOAMI`, `REGISTER`: the `call` |
| 8 | 4 | `corr` | echoed |
| 12 | 4 | `result` | the operation's result (§6), 0 on success |
| 16 | n | payload | 0–4096 bytes |

- The SVC writes the payload first and the 16-byte header **last**.
- **If R15 ≠ 0 the reply buffer is undefined.** In particular, after `EFAULT` some bytes may have changed although no usable reply was written. The caller must not read it.
- **Client validation.** Before each call the client clears bytes 0–15 and, for `SUBMIT`/`WHOAMI`/`REGISTER`, uses a fresh nonzero `corr`. It accepts a reply only if R15 = 0, `eye` = `'OSER'`, `version` = 1, `op` and `corr` match, and 16 ≤ R0 ≤ `rep_cap`.
- **Presence vs protocol failure.** libose establishes presence once per task with `WHOAMI`. If that returns R15 = 0 without a valid header, OSE is **not installed** (the placeholder stores nothing): `ENOSYS`. After presence is established, R15 = 0 without a valid header is a **protocol failure**: `EIO`.
- **Reply sizes:** `WHOAMI` 44 bytes, `REGISTER` 24 bytes, `RESULT` 16 + the reply payload. With `rep_cap` below that size: nothing is written, nothing changes state, R15 = `EMSGSIZE` and R0 = the required size. `RESULT`: the reply stays collectable with a larger buffer. `REGISTER`: the check is made before anything is claimed, so no registration is started or published. libose's presence check uses `rep_cap` ≥ 44.

## 4. Calls and operations (version 1)

| Call | What it does | Reply payload |
|---|---|---|
| `SUBMIT` | queue operation `op` with the payload; R0 = ticket | — (no reply buffer) |
| `RESULT` | non-blocking: the reply if done (then the ticket is spent); `EINPROGRESS` if not yet | the operation's reply |
| `CANCEL` | abandon the request; if the server already took it, the operation may still take effect | — |
| `WHOAMI` | local: what the SVC stamps for this caller | 28 bytes: user (8), group (8), ASID (2), reserved (2) = 0, address-space generation (4), flags (4: X'80000000' authorized, X'40000000' supervisor state) |
| `REGISTER` | local: register the calling server (design §6.4, §7.3) | 8 bytes: new server generation (4), slots in the pool (4) |

| op (`SUBMIT`) | Name | Request payload | Reply payload | Who may call |
|---|---|---|---|---|
| 1 | `PING` | none | 12 bytes: server generation (4), slots free (4), requests served (4) | anyone |
| 16 | `FILE` | a file operation, per the later file contract (M3 card) | per that contract | anyone; the server applies OSE permissions |

Unknown `call` or `op`: R15 = `EINVAL`. How the server takes slots and replies is internal to the trusted pieces (design §6) and not part of this contract.

## 5. What the server receives (internal, for review)

The slot holds `op`, `corr`, the request payload (copied once), and fields written **only by the SVC**:

| Field | Source |
|---|---|
| user (CL8), group (CL8), ACEE flags (1) | the caller's ACEE through `ASXBSENV` (design §3) |
| ASID (2), ASCB address (4) | R7 on entry (checked against `PSAAOLD`), `ASCBASID` |
| address-space generation (2) | the anchor's generation table for that ASID |
| caller TCB address (4) | R4 on entry |
| caller key (4 bits), problem state (1 bit), authorized (1 bit) | the caller's RB old PSW; `TESTAUTH` |
| server generation (3) | the registration the request was queued against |
| slot sequence (4) | anchor counter |

Nothing the caller supplies can set these.

## 6. Result values

Numeric values are libc370's (`include/errno.h` at `fcde4e88`) and OSE's `ENOSYS` (`src/libose/include/errno.h`).

| Name | Value | As R15 (from the SVC) | As reply `result` (R15 = 0) |
|---|---|---|---|
| — | 0 | success (`SUBMIT`: ticket in R0; `RESULT`/`WHOAMI`/`REGISTER`: reply written; `CANCEL`: done) | success |
| `EPERM` | 1 | no valid ACEE, ASXB or ASCB | `REGISTER` refused (not the job-step task, not authorized, wrong user or group); later, an OSE permission refusal |
| `EIO` | 5 | `RESULT`: the server ended after taking the request (it may have taken effect) | the server failed while handling the request and recovered (it may have taken effect) |
| `EFAULT` | 14 | a descriptor, request or reply range the caller cannot access in its own key; reply bytes may have changed | — |
| `EINVAL` | 22 | bad eye catcher, version, `hdrlen`, call, op, flags, reserved or unused field, R0, length, range; a ticket or `corr` that is not this task's live request | operation-specific |
| `EAGAIN` | 35 | `SUBMIT`: quota for this address space, or the pool, exhausted. Any call: this ASID's address-space generations are exhausted until the next IPL (design §6.2) | `REGISTER`: a live server is registered or registering, or server generations are exhausted until the next IPL |
| `EINPROGRESS` | 36 | `RESULT`: not done yet; call again later | — |
| `EMSGSIZE` | 40 | `RESULT`, `WHOAMI`, `REGISTER`: `rep_cap` smaller than the reply; R0 = the required size; nothing written or changed | — |
| `ENOSYS` | 134 | `SUBMIT`: no live OSE server is registered (design §6.4). `RESULT`: the server ended before taking the request (it did not take effect). Seen by libose: OSE is not installed (§3) | — |

## 7. Limits (version 1, proposals)

| Item | Value |
|---|---|
| Request payload | 4096 bytes |
| Reply payload | 4096 bytes |
| Slots in the pool | 32 (fetch-protected key-0 CSA, subpool 231) |
| Slots in use per address space | 4 |
| Timeout | none in the SVC or server; libose may stop polling and `CANCEL` (design §6.5, O-3) |
| Client polling | proposal 10 ms slices for 100 ms, then 50 ms (design §6.1, O-7) |

## 8. Versioning

A new field, call or operation is a new `version`; the SVC serves every version it knows and refuses others with `EINVAL`. Layouts of a version never change after the contract is accepted.
