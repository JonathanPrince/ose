# M-5 identity SVC: design, copy rule and threat model (OSE-017)

Task: OSE-017. Status: **design, for independent high review and the human**. Nothing here is approved for implementation; no SVC, exit or authorized code is written, assembled or installed by this card. Written 2026-12-17 by the coordinator.

ADR: [0016 (Proposed)](../adr/0016-identity-svc-trusted-entry.md). Draft contract: [ose-identity-svc.md](../interfaces/ose-identity-svc.md). Decisions this rests on: ADR 0009 (single-user lab until M3), ADR 0011 (M-5), ADR 0015 decision 5.1 (OSE-017 is the first M3-entry step).

Confidence labels follow ADR-0002: `observed` (run or read at a pin), `documented` (a primary source states it, not exercised), `hypothesis`.

## 0. Sources and pins

| Source | Pin | Used for |
|---|---|---|
| IBM GC28-0628-3, *OS/VS2 System Programming Library: Supervisor*, Release 3.8 (Aug 1979, TNL GN28-4978) | local copy `artifacts/cache/ibm-docs/` (not committed), as in the EXP-008 note | SVC types and conventions, the SVC table, integrity rules for user addresses, MODESET `RBT234`, subpools, cross-memory POST, installation resource managers |
| maclib370 `maclib/`, `amodgen/` | `e85286a7` | `IHAPSA`, `IHAASCB`, `IHAASXB`, `IHAACEE`, `IKJRB`, `IKJTCB`, `MODESET`, `POST`, `IHARMPL`, `IEFJSCVT`, `CVT` |
| Hercules (SDL hyperion) | `ee86c4de` | `MVCK` in S/370 mode (`feat370.h`, `opcode.c`, `control.c`) |
| MVS/CE Sysgen | `4746195d` | the SVC table at the pin (`jcl/sysgen01.jcl`), the dummy user SVC modules (`jcl/sysgen00.jcl`), the started-task identities (`mvslovers.py`) |
| RAKF | `941b07dc` (v2.1.0) | SVC 244 (`USERMODS/RAK0001.jcl`), RACINIT/RACHECK (`SRCLIB/ICHSFR00.hlasm`), started-task user IDs (`README.md`) |
| UFSD | `1a63bf52` (v1.5.2) | transport and gaps (`docs/interfaces/ufsd-observed.md`, OSE-005 audit) |
| OSE evidence | identity audit (OSE-007), threat model draft, EXP-005/006/008, ADR 0015 | ACEE location, P-1..P-7, residency under PGFIX |

Page numbers are the printed pages of GC28-0628-3.

## 1. Summary of the design

- **One small type 3 SVC** (working name `OSESVC`) is the only way an unauthorized OSE program reaches an OSE server. It runs in the caller's address space, in key 0 and supervisor state, enabled, with no locks.
- **Identity is read by the SVC, never taken from the caller:** `PSAAOLD` (R7 on entry) → `ASCBASXB` → `ASXBSENV` → ACEE. No ACEE, or a block that is not an ACEE: the request is refused (fail closed).
- **The copy rule replaces P-4..P-6.** The SVC never computes whether a caller address is accessible. It moves the caller's data with `MVCK`, whose source operand is checked by the hardware against the **caller's key**, at the moment of each access. The caller's key comes from the caller's RB old PSW (`MODESET KEYADDR=RBT234`'s rule), not from the caller. Results go back with `MVCK` under the caller's key as the PSW key. This is IBM's documented integrity convention for system-key routines (GC28-0628-3 pp. 42–43). No `LRA`, `ISK` or `PGFIX` is needed, so swap-time key changes cannot matter (§5).
- **One OSE server address space (`OSED`)** receives requests from a fixed pool of request slots in **fetch-protected, key-0 CSA** (subpool 231). The SVC copies the request into a slot, stamps the identity and the caller's address-space binding, queues it, posts the server, and waits. The server writes the reply into the same slot and posts back. The SVC copies the reply to the caller. **No pointer crosses an address space**; the server never touches the caller's private storage.
- **UFSD stays behind the server** (§8): `OSED` is OSE's only UFSD client. UFSD session tokens never leave `OSED`, each UFSD session belongs to one (ASID, OSE generation) pair, and its owner is set from the stamped identity.
- **A resource manager** in `IEAVTRML` (documented installation interface, GC28-0628-3 pp. 64–65) cleans up at task and address-space end: it abandons the ended caller's slots, retires its generation, and tells the server to close the UFSD sessions of that address space (the OSE-006 leak). If the server's address space ends, it fails every waiting request.
- **Untrusted START is assumed** (UD-5, T-13): the server is accepted only if it is authorized, runs under its own RAKF started-task user, and no live instance is registered. A START parameter is ignored entirely.

## 2. SVC type, number, residency and installation (acceptance 1)

### 2.1 Type 3, no locks, unrestricted

| Property | Choice | Evidence | Confidence |
|---|---|---|---|
| Type | **3** (one load module in the link pack area, `IGC00nnn`) | Types 3 and 4 are in the LPA; type 3 is one module; naming `IGC00nnn`, nnn the signed decimal number (GC28-0628-3 pp. 100–102) | documented |
| Entry state | key 0, supervisor state, **enabled**, **no locks** | "If no locks are held or obtained … the SVC routine executes in supervisor state, key zero, enabled mode" (p. 101) | documented |
| WAIT allowed | yes, with no locks held | reference note 9 (p. 102) | documented |
| Page faults | allowed (enabled, unlocked); this is what lets the copy touch pageable caller storage | p. 101 ("SVCs may not take disabled page faults", which applies only to disabled routines) | documented |
| Recovery | **ESTAE** (no locks are held, so no FRR) | "If no locks are acquired for or by an SVC routine, then an ESTAE may be used" (p. 102); SCB space in the 224-byte SVRB (p. 102, note 6) | documented |
| Authorization | **unrestricted** (`FC00`): unauthorized callers must reach it. Every function that needs an authorized caller (server registration, §7) checks with `TESTAUTH` itself | FCOI/`FC01` restricts to authorized callers with S047 (p. 25) | documented |
| Reentrancy | reentrant and refreshable (pageable LPA) | reference notes 1–2 (p. 101) | documented |

Type 4 is not needed: the routine is small (about 2–4 KB of code is expected; hypothesis until written).

### 2.2 Number: free on the pinned Sysgen

- The pinned Sysgen defines user SVCs 240–255 in `SVCTABLE` (`sysgen/jcl/sysgen01.jcl:647-664`): odd numbers type 3, even type 4, all `FC00` (unrestricted). 255 additionally takes the local lock (`T3-L1`). The comments mark 244 `AUTHORIZATION` (RAKF) and 248 `FSE`; the others `OPEN`. (documented)
- Each of 240–255 has a placeholder module `IGC0024{`…`IGC0025E` link-edited from `IEFBR14` into `SYS2.LOCAL.LPALIB` (`sysgen/jcl/sysgen00.jcl:222-260`), and Sysgen copies them into `SYS1.LPALIB` (`sysgen01.jcl:584-600`, `DATASET LPALIB … PDS=SYS2.LOCAL.LPALIB, MEMBERS=`). Only 244 is replaced (RAK0001, `++MOD(IGC0024D)`). (documented)
- No other pinned package claims 240–255: a search of Sysgen, MVP packages, UFSD, FTPD, HTTPD, mvsMF, libc370 and BREXX found only 244; three MVP packages mention `IGC00240` for an optional MODJFCB SVC that they set to 0 (unused) (`MVP/packages/ESPMAC:24859`, `PRINTALL:3760`, `SHOWDSCB:3975`). (observed, by search)
- **Proposal: SVC 245** (`IGC0024E`, type 3, no lock, `FC00`). Alternatives with the same attributes: 241, 243, 247, 249, 251, 253. The choice is the human's, at implementation approval.
- **Check at install time (implementation card):** the installer verifies, before replacing the member, that `IGC0024E` in `SYS1.LPALIB` is still the `IEFBR14` placeholder (length and content), and that the SVC table entry for 245 has type 3, no locks, `FC00` (a read of the SVC table through `CVTABEND`'s SVC table pointer or a dump; field layout GC28-0628-3 p. 104). A mismatch stops the installation.

### 2.3 Presence check by the client

On a system without OSE, SVC 245 is `IEFBR14`: R15 = 0 and nothing else changes. A client therefore never trusts R15 alone. Every call passes an output buffer, and a successful reply always carries the reply header with eye catcher `OSER`, the request's correlation ID and the ABI version (contract §4). A reply without it means "OSE entry not installed" (`ENOSYS` in libose).

### 2.4 Installation: trusted installation only

- The module is installed as an SMP USERMOD (`++MOD(IGC0024E) DISTLIB(ALPALIB)`), the way RAK0001 installs SVC 244 (`rakf/USERMODS/RAK0001.jcl:1-20`), into `SYS1.LPALIB`, which is an APF library at IPL. A type 3 SVC is loaded from the LPA libraries at nucleus initialization (p. 100, "Authorization"); it takes effect at the next **IPL with CLPA**.
- The resource manager module (§6) is assembled into `IEAVTRML` in `IGC0001C` and its module placed in `SYS1.LPALIB` (pp. 64–65). Also an IPL with CLPA.
- The server program lives in an APF library; its procedure `OSED` in `SYS1.PROCLIB`; RAKF gets a started-task user `OSED` (§7).
- None of this is done by this card, and none of it is done to a shared guest (card non-goals; spec §3.2).

## 3. Identity source (acceptance 2)

| Step | Field | Source | Confidence |
|---|---|---|---|
| Current ASCB | R7 on entry (= `PSAAOLD`) | GC28-0628-3 p. 101 (register contents); `amodgen/IHAPSA.macro:195-197` | documented |
| ASCB check | `ASCBASCB` = `'ASCB'` | `amodgen/IHAASCB.macro:29` | documented |
| ASXB | `ASCBASXB` | `IHAASCB.macro:120` | documented |
| ACEE | `ASXBSENV` (ASXB+X'C8') | `amodgen/IHAASXB.macro:82` | documented; observed for batch (EXP-005, E-5) |
| ACEE check | `ACEEACEE` = `'ACEE'`; `ACEELEN` ≥ the fields used | `maclib/IHAACEE.macro:44, 47` | documented |
| User | `ACEEUSRL` (1–8), `ACEEUSRI` | `IHAACEE.macro:54-55` | documented |
| Group | `ACEEGRPN` | `IHAACEE.macro:58` | documented |
| RAKF-defined | `ACEEFLG1` bit `ACEERACF` | `IHAACEE.macro:59, 70` | documented |
| ASID | `ASCBASID` | `IHAASCB.macro:47` | documented |

Rules:
1. The SVC reads these **at every call**, in key 0, from the system chain. Nothing in the request names a user, group or ASID; a field that did would be ignored (NEG-ID-01). ADR 0015 decision 5.1 ("identity read from the caller's own address space at every call, never from a session").
2. **No ACEE (`ASXBSENV` = 0), a bad eye catcher, a length too short, `ACEEUSRL` outside 1–8, or `ACEERACF` off: refuse with `EPERM`**, and the request never reaches the server. This is the opposite of RAKF RACHECK's no-ACEE "allow" (UD-4); OSE never inherits it.
3. Identity is **per address space**: every task of the address space has the same identity (no TCB-level ACEE at the pin, identity audit table). This matches PM-C (ADR 0015): a user is an address space.
4. **Stated limit (ADR 0011 decision 2):** any caller that is already authorized, including every SVC 244 holder (UD-3: ADMIN, STARTED, STCGROUP, UFSROOT), can change its own `ASXBSENV` or build an ACEE, and so present any identity. OSE claims nothing against authorized code. The SVC does **not** refuse authorized callers (they could bypass it anyway); the audit record notes that the caller was authorized (`TESTAUTH` result, caller PSW state and key), so the claim boundary is visible.
5. **Depends on E-2 / NEG-ID-02 (pre-implementation experiment):** that a problem-state program cannot store into its own ACEE or ASXB. The ACEE is in subpool 255 (observed for batch, EXP-005), which is LSQA; that its key is 0 is a hypothesis until E-1 reads it (identity audit E-1). If E-2 showed a writable ACEE, the design is void and goes back to the human.

## 4. Request ABI (acceptance 3)

The full layout is the draft contract [ose-identity-svc.md](../interfaces/ose-identity-svc.md). The rules it follows (spec §3.2):

- **Fixed-width, big-endian fields, no padding**, every offset stated. Version field first after the eye catcher; operation ID; total header length; flags; correlation ID; explicit lengths and maximums.
- **Registers on the call:** R1 = address of the caller's request descriptor (the only register input; R0 must be 0, reserved). Return: R15 = OSE return code (0 OK, else an errno value from the contract's list), R0 = reply length moved, R1 unchanged. This keeps the SVC's own errors (malformed request, bad address) apart from the server's result, which is in the reply header.
- **The descriptor** (40 bytes, in the caller's storage) names the request buffer and the reply buffer **in the caller's own address space**. These are not cross-address-space pointers: the SVC runs in the caller's address space and uses them only under the caller's key (§5). They never reach the server.
- **Maximums:** request ≤ 4096 bytes of payload, reply ≤ 4096 bytes of payload (one UFSD 4 K buffer; libose already chunks reads and writes). Header lengths are fixed and checked exactly.
- **Version:** 1. An unknown version, operation, flag bit or a nonzero reserved field is refused with `EINVAL` (NEG-MR-03).
- **What the server receives** is the slot (contract §5): the copied header and payload, plus fields only the SVC writes: identity (user, group, flags), ASID, ASCB address, OSE generation, caller TCB address (for task-end cleanup), caller's key and state, authorized flag, and a server-assigned slot sequence number. The server never reads a caller address.

## 5. Copy boundary: the rule that replaces P-4..P-6 (acceptance 4)

### 5.1 Why P-4..P-6 were open

The threat model's candidate (P-4: `LRA` + `ISK` per 2 KB block; P-5: `PGFIX` to keep the check valid until the copy; P-6: copy once) failed on residency: "PGFIX does not prevent pages from being paged out when an entire virtual address space is swapped out … the user of PGFIX cannot assume a constant real address mapping" (GC28-0628-3 p. 85, Real Storage Management, and the PGFIX macro description, p. 183; EXP-008 P8-3). Any rule that checks a key first and copies later has a window in which the page can change frame and key.

### 5.2 The rule: let the hardware check the caller's key at the access

IBM's own integrity guidance for system-key routines: "system-key routines always verify that the entire area to be stored into, or fetched from, is accessible (for storing or fetching) to the user in question. The primary validation technique is the generally established MVS convention that system-key routines obtain the protection key of the user before accessing the user-specified area" (GC28-0628-3 pp. 42–43; documented).

The SVC follows that convention exactly:

- **C-1 The caller's key** is taken from the PSW saved in the caller's RB: on entry R5 = SVRB, `RBLINK` = the caller's RB, `RBOPSW` byte 1 bits 0–3 = the key, bit 7 of byte 1 = problem state. This is the documented `MODESET KEYADDR=RBT234` rule: "Key is to be obtained from the RBOPSW field of the RB preceding SVRB of type 2, 3, or 4 SVC routine" (GC28-0628-3 pp. 173–174; `maclib/MODESET.macro:173-181`, which loads `RBLINK` then `RBOPSW+1`). (documented) The key is never read from the request.
- **C-2 Copy in** (caller → slot): PSW key 0 (the slot is key 0), `MVCK` with the **source key = the caller's key** in R3. Hercules at the pin moves with the second operand checked in the R3 key and the first operand in the PSW key (`control.c:2790-2845`, `move_chars(…, regs->psw.pkey, …, k, …)`). At most 256 bytes per `MVCK` (cc 3 above 256; `control.c:2818-2825`); the SVC loops. (documented from source)
- **C-3 Copy out** (slot → caller): `MODESET`/`SPKA` to the **caller's key**, then `MVCK` with **source key 0** in R3: the slot is fetched in key 0, the caller's buffer is stored under the caller's key. Then back to key 0. (documented from source)
- **C-4 Each access is checked when it happens.** A store into a 2 KB block whose key differs from the caller's, or a fetch from a fetch-protected block of another key, is a protection exception (0C4) at that instruction. A page fault is resolved by the system and the instruction is retried, and the key check happens again on the frame actually used. So there is **no time between check and use**, swapping cannot change the result, and no page fixing is needed. (documented: architecture; Hercules source)
- **C-5 Fetch semantics are exactly the caller's own.** A fetch in the caller's key succeeds for the caller's own storage, and for storage of another key that is **not** fetch-protected, which the caller could read itself in problem state (review R07-2). So the server can only ever receive bytes the caller could have copied into its own buffer itself. This is why the old P-4 "key must equal" requirement for read buffers is not needed for safety. It was stricter than the caller's own capability, and the copy grants nothing more than that capability. (documented by the protection rule; reasoning)
- **C-6 Store semantics are exactly the caller's own.** A store under the caller's key succeeds only into storage of the caller's key (or, for a key-0 caller, anywhere; such a caller is authorized, §3 rule 4). (documented)
- **C-7 Copy once** (old P-6): the server and the SVC's own checks read only the slot copy, never the caller's storage again. The request is validated after it is in the slot. (design)
- **C-8 Recovery** (old P-7): the SVC's ESTAE catches the 0C4 (or 0C5, or a 0C1/0C3 on a system without `MVCK`, §5.3) during C-2/C-3, retries to a point that frees the slot and returns `EFAULT`. The server and other callers are not affected. (documented: ESTAE in a type 3 SVC, p. 102)
- **C-9 Shape checks before any move** (old P-1, kept): length ≤ the maximum; `address + length` does not wrap and stays below 16 MB (24-bit addressing); length 0 needs no address. These prevent loops and wraps; they are not the protection.
- **Old P-2/P-3** (private area only) are **dropped as a safety requirement** by C-5: a read of non-fetch-protected common storage gives the caller nothing it cannot already read, and a store there under a user key is refused by the hardware. They can be kept as a cheap sanity filter (refuse PSA page 0), not as protection.

Status: **P-4..P-6 are resolved in the design by C-1..C-8**, on documented evidence (IBM manual, pinned macros, pinned Hercules source). Two things are not observed and are pre-implementation experiments (§10): E-6, that `MVCK` executes on the MVS/CE guest in supervisor state with the documented key behaviour; and the C-1 key source on a live SVC (E-6 reads it together). If E-6 fails, the fallback in §5.3 applies, and the reviewer and the human decide whether the gate is met.

### 5.3 If `MVCK` is not available on the guest

`MVCK` belongs to the dual-address-space family. At the pin it is built into the S/370 instruction table (`feat370.h:35` `FEATURE_DUAL_ADDRESS_SPACE`; `opcode.c:3872` `GENx370x390x900 ("MVCK" …)`) with no run-time facility check (`control.c:2790-2845`). EXP-006 read the facility table (z/Architecture facility bits) and issued no DAS instruction, so it neither confirms nor refutes this (observed, OSE-201). Fallback, **not part of the approved design unless the reviewer and the human accept it**: copy in two steps through a staging area the SVC obtains in the caller's key (`GETMAIN` subpool 229, `KEY=` caller key, which is fetch-protected and private; GC28-0628-3 p. 82), first in the caller's key, then in key 0 into the slot. Whether an unauthorized task can free or rekey subpool 229 storage while the SVC holds it is open; until answered, the fallback is not claimed safe.

## 6. Hand-off to the server, ownership, cancellation, recovery (acceptance 5, 6)

### 6.1 Shared structures (all key 0, CSA)

- **Anchor** (subpool 241, key 0, not fetch-protected: no user data in it), found through the subsystem control table entry `OSE1`'s `SSCTSUSE` (`maclib/IEFJSCVT.macro:29`), as UFSD anchors through `UFS1` (`ufsd-observed.md` §1). The `OSE1` entry is defined by the trusted installation in `IEFSSNxx`. Holds: eye catcher, layout version, the registered server (ASCB address, ASID, server generation, ECB address), the pool address, the generation table, counters.
- **Slot pool** (subpool **231**: CSA, key 0, **fetch-protected**; p. 82), allocated once by the first server registration and **never freed** (so a stale slot address in a dying caller can never point at reused storage). N slots (proposal 32), each with a header and a 4 KB data area. Fetch protection means an unauthorized program cannot read another user's request or reply in flight (the UFSD A-6/G-11 exposure, avoided).
- **Generation table** (in the anchor): one entry per ASID (`ASVTMAXU`, 32 on this image; EXP-002) holding the ASCB address and an OSE generation number. The SVC fills the entry on the first call of an address space (CS); the resource manager clears it at memory termination. A reused ASID with a new ASCB address or after clearing gets a new generation, so the server can tell a new user of the ASID from the old one (T-5, NEG-ID-04).

### 6.2 Slot states and who owns a slot

Every transition is a `CS` on the slot's state word; nothing takes a lock.

| State | Owner | Set by | Next |
|---|---|---|---|
| FREE | pool | SVC, server, resource manager | CLAIMED |
| CLAIMED | SVC (caller's task) | SVC | QUEUED, FREE (copy-in failed) |
| QUEUED | queue | SVC | TAKEN (server), ABANDONED (caller gone) |
| TAKEN | server | server | DONE, ABANDONED |
| DONE | SVC | server (then cross-memory POST) | FREE (SVC after copy-out) |
| ABANDONED | whoever sees it last | SVC's ESTAE or resource manager | FREE: by the server when it was TAKEN or QUEUED-and-dequeued; by the ESTAE/resource manager when it was DONE |

Rules: the server writes only into slots it holds TAKEN; the SVC writes only into slots it holds CLAIMED or DONE; the ABANDONED transition is a single CS from QUEUED, TAKEN or DONE, so exactly one party frees.

### 6.3 One call, step by step

1. ESTAE (the SVRB's SCB). Read the caller key and state (C-1). `TESTAUTH` result recorded.
2. Identity (§3). Refuse `EPERM` without a valid ACEE.
3. Copy the 40-byte descriptor in (C-2) into the SVC's work area (key 0, subpool 253 LSQA, freed at return). Shape checks (C-9). Unknown version, op, flags: `EINVAL`.
4. Find the anchor; no anchor, or no registered live server: `ENOSYS`/`EAGAIN` (contract).
5. **Quota (T-7):** at most Q slots per address space in CLAIMED..DONE (proposal Q = 4, from the generation table's per-ASID counter, CS). Over quota: `EAGAIN`. Pool empty: `EAGAIN`.
6. Claim a slot (CS FREE→CLAIMED). Copy the request header and payload in (C-2). Write the stamped fields (§4).
7. Validate the copied request (C-7). Queue it (CS push, LIFO; the server reverses it, as UFSD does). Cross-memory POST the server's ECB (`POST … ASCB=,ERRET=`; GC28-0628-3 p. 31; the SVC is authorized to use it). An ERRET (server address space gone) marks the slot ABANDONED and returns `ENOSYS`.
8. WAIT on the slot's ECB (in CSA, so the server can POST it with `ASCB=` the caller's ASCB from the slot; this is UFSD's own pattern, `ufsd#que.c:288`).
9. DONE: copy the reply out (C-3), slot → FREE, R0 = reply length, R15 = 0 (the server's result is in the reply header).

### 6.4 Timeout, cancellation and server absence

- **Server not registered or gone:** `ENOSYS` before anything is queued. If the server's address space ends while requests are queued or taken, the resource manager (memory termination of the server) marks each such slot DONE with the reply result `EIO`, reason "server ended", and POSTs each waiting caller (contract §6).
- **The caller is cancelled or ABENDs while waiting** (attention, CANCEL, a timer): the SVC's ESTAE runs; it CSes the slot to ABANDONED and does not retry. If the task's end comes without the ESTAE (it should not), the resource manager's task-termination pass does the same for every slot whose caller TCB is the ending task.
- **Side effects:** a request that the server already TAKEN may complete after the caller is gone (a write may have happened). The caller sees an interruption, as with `EINTR` after an operation that may have taken effect. The contract states it.
- **No overall timeout in version 1** (as UFSD today): a hung but live server makes callers wait until cancelled. Open item O-3.

### 6.5 Recovery

- **SVC:** ESTAE for the whole routine (no locks, so ESTAE suffices; p. 102). Any error in copy-in/out → `EFAULT` with the slot freed; any other error → the slot ABANDONED or FREE by state, then percolate (the caller's task ABENDs with the original code; nothing is left held: no lock, no CSA owned by the caller except the slot, whose state says who frees it). The work area is LSQA of the SVRB's task and goes with it.
- **No CSA or lock can stay held by an ABEND in the SVC:** the SVC holds no lock, and its only CSA claim is one slot, always in a state that names its next owner (§6.2).
- **Server:** per-request ESTAE; an error in one request completes that slot with `EIO`, the server continues.
- **Resource manager:** its own ESTAE (p. 64, "establishing a recovery environment when first entered"); return code 4 on a failed clean-up.

### 6.6 The resource manager

One module named in `IEAVTRML` (three installation entries are available; the pinned stage 2 links IBM's `IEAVTRML` unchanged, `sysgen/jcl/stage2.jcl:2966`, so none is in use; documented). Interface `IHARMPL` (`maclib/IHARMPL.macro:37-67`): `RMPLTERM` (memory termination), `RMPLASID`, `RMPLASCB`, `RMPLTCBA`. It runs in key 0, supervisor state, no locks, and for memory termination in the master scheduler's address space with only common storage accessible (pp. 64–65), which is all it needs:
- **Task end:** abandon every slot whose caller TCB is `RMPLTCBA` and ASID `RMPLASID`.
- **Address-space end of a client:** abandon its slots, clear its generation entry, queue a "session end" notice for the server (a slot from a reserved part of the pool, so it never fails for want of a slot), POST the server. The server closes that (ASID, generation)'s UFSD sessions. This is the OSE-006 session leak, closed for OSE's sessions.
- **Address-space end of the server:** deregister (CS on the anchor), complete every QUEUED/TAKEN slot with `EIO` and POST its caller (cross-memory POST from the resource manager, `ASCB=` the caller's).

## 7. Untrusted START (acceptance 5a; UD-5, T-13)

The design assumes **anyone can START any OSE procedure**, and that a started procedure runs as STC/STCGROUP (SVC 244 READ, `DATASET * ALTER`) unless the site maps it (`sysgen/profiles.conf:6, 38`; EXP-007).

- **The server's identity.** The trusted installation gives `OSED` its own RAKF started-task user, the way Sysgen maps `UFSD` to `UFSROOT` (`sysgen/mvslovers.py:1557` `STC_USERS`; RAKF `README.md:644-646`: "STCs can be defined in … The UserID is same as the STC procedure name"). With no password, nobody can log on as it (`mvslovers.py:1554-1556`).
- **Registration** is an SVC function, accepted only when **all** hold: the caller is authorized (`TESTAUTH` APF), its ACEE user is the configured server user `OSED` (read by the SVC, §3), and the anchor has no live server (CS on the anchor; a registered server whose ASCB is no longer valid is first cleared by the resource manager). A second instance is refused and ends. A hostile START of the **real** `OSED` procedure while one runs gets a refused duplicate; while none runs, it starts the real server from the trusted library, which is no gain to the starter.
- **What a hostile START can do:** start some other procedure as STC/STCGROUP. That address space can authorize itself with SVC 244 and do anything: it is authorized, and OSE claims nothing against authorized code (§3 rule 4). Unprivileged, it can call the SVC like any user, as user STC, and is subject to quotas.
- **No start parameter is used.** The server takes no program, library, exec, configuration member or access target from `PARM` or the START command; it reads its configuration from a fixed member of a trusted data set (`SYS1.PARMLIB(OSEDPRM)`, proposal) and ignores `PARM`. No OSE procedure is parameterized.
- **"I was started" is never evidence of operator intent.** The server does nothing at start beyond registering; it never acts on a START or MODIFY as an operator request in version 1.
- **Against the queues and CSA:** an unprivileged caller is limited to Q slots (quota) and N in total (pool); it cannot read slots (fetch-protected), forge the stamped fields (SVC-written), or post the server except through the SVC. A storm of calls from one user exhausts at most its quota plus pool contention (`EAGAIN` for others while the pool is full: open item O-4, per-user fairness).

## 8. Relation to UFSD (acceptance 7)

**Kept behind the server, wrapped, not replaced or duplicated** (spec §3.2: "avoid duplicating it without evidence").

- `OSED` is an authorized UFSD client through libufs (`ufsd-observed.md` §1, §4), as FTPD is today. Unprivileged OSE programs never reach UFSD: they never hold SVC 244 (NEG-ID-03), and they never see a UFSD token.
- **One UFSD session per (ASID, generation)**, opened on that address space's first file request, its owner set with `SETUSER` from the stamped user and group (UFSD's only identity input; M-1 is no longer client-asserted, because only `OSED` asserts it, from the SVC's stamp). Tokens live only in `OSED` (T-4: UFSD tokens are predictable and unbound, U-5.1/U-5.2; harmless when no untrusted code holds or can present one).
- Closed at the address space's end through the resource manager notice (§6.6), or when the server ends (UFSD's own cleanup of a client's sessions is not relied on: U-5.5, U-5.6).
- `OSED` passes UFSD only its own key-0 buffers, so UFSD's raw `buf_ptr` dereference in key 0 (U-2.3) only ever sees server storage.
- **What stays UFSD's problem and limits OSE claims:** UFSD makes no read-permission check (U-4) and has no permission bits beyond mount `OWNER`. Multi-user confidentiality therefore needs OSE's own permission check in `OSED` before forwarding (an M3 card, not this one), and it holds only where the site closes A-1..A-8 (unchanged). G-6 and G-15 remain open defects to fix before any multi-user milestone (human decision 2026-12-04).
- **Evidence against replacing the transport:** the SVC already gives what UFSD's router lacks (identity, validation, ASID binding); a second server-side SSI or a new file service would duplicate UFSD's storage engine with no evidence of need. Replacing UFSD's own transport would mean patching upstream code (human decision; not proposed).

## 9. Negative tests (acceptance 8)

New and changed designs are added to `tests/security/PLAN.md` as **NEG-SVC-01..12** (design only; each needs human approval and a disposable leased image to run). They cover: a request whose payload names another user (with NEG-ID-01); copy-in from the caller's own key-0 storage (its ACEE: allowed only if not fetch-protected, and then it is the caller's own data, C-5) and from fetch-protected CSA (the slot pool itself: refused); another user's private storage cannot be named at all (§5); copy-out into the caller's key-0 storage, into common storage and into the PSA; a length over the maximum, a wrap, a range across 16 MB; a descriptor in fetch-protected storage; no ACEE (a key-0 test program clears `ASXBSENV` on a disposable image: authorized, so it shows the refusal path, not a threat); a reused ASID presenting the old generation; quota and pool exhaustion; cancellation in each slot state; server absence and server ABEND; a duplicate server registration, a registration by an authorized non-`OSED` user and by an unauthorized user; an untrusted START of `OSED` with a crafted `PARM` and while an instance runs; an IEFBR14 SVC (not installed) seen by the client.

## 10. Experiments required before an implementation card (each needs its own human approval and a disposable leased image)

| ID | What | Why | Kind |
|---|---|---|---|
| E-1 | The TSO session's ACEE and its storage key (identity audit E-1; key read with `LRA` + `ISK` in a test-only authorized helper, per 2 KB block) | §3 rule 5: the ACEE is key 0 | read-only probe (authorized helper) |
| E-2 / NEG-ID-02 | A problem-state program tries to store into its own ACEE and ASXB | §3 rule 5: identity cannot be forged without authorization | **negative security test** |
| E-6 (new) | A test-only authorized program on a disposable image runs `MVCK` in supervisor state, key 0: (a) source key 8 from key-8 storage: moves; (b) source key 8 from a fetch-protected key-0 block (subpool 231): 0C4; (c) PSW key 8, destination key-0 storage: 0C4; (d) after the source pages are paged out (a large touch loop), (a)–(c) give the same results. A type 3 SVC cannot be installed without an IPL, so the `RBT234` key source (C-1) is first read by the same program from its own RB chain as a stand-in, and the real SVC confirms it at implementation | §5: `MVCK` on the guest, key source | test-only authorized code (human approval, as EXP-008 Phase B) |
| E-3 | Non-APF load in an SVC 244-authorized step (identity audit E-3) | only for the server's own authorization: `OSED` must run APF-authorized from its library, not through SVC 244 | read-only experiment |

## 11. Open questions and escalations for the human (acceptance 9)

1. **Approve the copy rule (§5) as resolving P-4..P-6**, subject to E-6. This is the gate of ADR 0011 decision 3 and the card's non-goals. If not accepted, the design stays blocked.
2. **The SVC number** (proposal 245) and the change to `SYS1.LPALIB` (IPL with CLPA) on OSE's guests: a platform change by trusted installation (card escalation trigger "any proposal to change the platform's SVC table or install code"). The SVC table itself needs **no** change (245 is already type 3, unrestricted).
3. **The resource manager entry** in `IEAVTRML` (`IGC0001C`, IPL with CLPA): authorized code that runs at every task and address-space end on the system. A bug there affects every job, not only OSE's. Needs its own review at implementation.
4. **A new started task `OSED`** with its own RAKF user and group, APF library, a parmlib member, and an `IEFSSNxx` entry `OSE1`.
5. **O-3: timeouts.** None in version 1. Accept, or require a server-side per-request time limit?
6. **O-4: fairness.** Per-address-space quota Q = 4 and pool N = 32. A user with many address spaces (batch jobs) gets more. Accept for M3 entry?
7. **Experiments E-1, E-2, E-6** (and E-3 for the server) before any implementation card.
8. **Out of scope, restated:** UFSD read permissions (U-4), G-6, G-15, alternate paths A-1..A-10, and all authorized callers.

## 12. Gate status

| Card gate | State |
|---|---|
| Acceptance 1–9 | addressed in §2–§11 (for review) |
| P-4..P-6 | **resolved in the design** by the copy rule (§5), on documented evidence; **not observed**: E-6 required. The design is **not ready for implementation** until E-1, E-2 and E-6 have run and the human accepts §11 item 1 |
| Implementation | not proposed. A separate card per piece (SVC, resource manager, server, libose client), each with independent security review and human approval |
