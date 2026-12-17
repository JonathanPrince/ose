# M-5 identity SVC: design, copy rule and threat model (OSE-017)

Task: OSE-017. Status: **design, rework r3 for independent high review and the human**. Nothing here is approved for implementation; no SVC, exit or authorized code is written, assembled or installed by this card. Written 2026-12-17 by the coordinator; reworked the same day for review r3 (R17-4..R17-8, card "Round r3").

ADR: [0016 (Proposed)](../adr/0016-identity-svc-trusted-entry.md). Draft contract: [ose-identity-svc.md](../interfaces/ose-identity-svc.md). Decisions this rests on: ADR 0009 (single-user lab until M3), ADR 0011 (M-5), ADR 0015 decision 5.1 (OSE-017 is the first M3-entry step).

Confidence labels follow ADR-0002: `observed` (run or read at a pin), `documented` (a primary source states it, not exercised), `hypothesis`. A source reading is documented evidence for this design; it does not establish behaviour on the running guest.

## 0. Sources and pins

| Source | Pin | Used for |
|---|---|---|
| IBM GC28-0628-3, *OS/VS2 System Programming Library: Supervisor*, Release 3.8 (fourth edition Aug 1979, updated 30 Sep 1981 by TNL GN28-4978) | local copy `artifacts/cache/ibm-docs/` (not committed), PDF SHA-256 `bc315bc00499bbdf28625c4b661f5e5903418d1107557ea04b0be42d65271e7b` | SVC types and conventions, the SVC table, integrity rules for user addresses, MODESET `RBT234`, subpools, ESTAE, cross-memory POST and SPOST, TESTAUTH, installation resource managers |
| maclib370 `maclib/`, `amodgen/` | `e85286a7` | `IHAPSA`, `IHAASCB`, `IHAASXB`, `IHAACEE`, `IKJRB`, `MODESET`, `TESTAUTH`, `IHARMPL`, `IEFJSCVT`, `CVT`, `IHASCVT` |
| Hercules (SDL hyperion) | `ee86c4de` | `MVCK` in S/370 mode (`feat370.h`, `opcode.c`, `control.c`) and the access checks it uses (`vstore.h`, `inline.h`) |
| MVS/CE Sysgen | `4746195d` | the SVC table (`jcl/sysgen01.jcl`), the user SVC modules (`jcl/sysgen00.jcl`), `IEAVTRML` link (`jcl/stage2.jcl`), started-task identities (`mvslovers.py`), default grants (`profiles.conf`) |
| MVP | `4c004a59` | package use of user SVC numbers (`packages/SUPERGEN`, `ESPMAC`, `PRINTALL`, `SHOWDSCB`) |
| RAKF | `941b07dc` (v2.1.0) | SVC 244 (`USERMODS/RAK0001.jcl`), RACINIT and ACEE construction (`SRCLIB/ICHSFR00.hlasm`), started-task user IDs (`README.md`) |
| UFSD | `1a63bf52` (v1.5.2) | transport, POST pattern, session limits (`src/ufsd#que.c`, `src/ufsd#ses.c`; `docs/interfaces/ufsd-observed.md`; UFSD audit) |
| OSE evidence | identity audit (OSE-007), threat model draft, EXP-002/005/006/007/008, ADR 0015, OSE-006 guest tests | ACEE location, P-1..P-7, residency under PGFIX, ASID count, hostile START |

Page numbers are the printed pages of GC28-0628-3.

## 1. Summary of the design

- **One small type 3 SVC** (working name `OSESVC`) is the only way an unauthorized OSE program reaches an OSE server. It runs in the caller's address space, in key 0 and supervisor state, enabled, with no locks.
- **Identity is read by the SVC, never taken from the caller:** R7 on entry (the ASCB) → `ASCBASXB` → `ASXBSENV` → ACEE. No ASXB, no ACEE, or a block that is not an ACEE: the request is refused (fail closed).
- **The copy rule replaces P-4..P-6** (§5): the SVC never computes whether a caller address is accessible. It moves the caller's data with `MVCK`, which the hardware checks against the **caller's key** at each access, in the caller's own address space. The caller's key comes from the caller's RB old PSW, not from the caller. This is IBM's integrity convention for system-key routines (GC28-0628-3 pp. 42–43). The rule is **gated on experiment E-6**, including evidence from the real SVC entry path (§10); if E-6 fails, decision 3 is reopened, with no fallback.
- **One OSE server address space (`OSED`)** serves requests from a fixed pool of slots in **fetch-protected, key-0 CSA** (subpool 231). Slots carry a generation number; every state change is a compare-double-and-swap on (state, generation), so a party with a stale view cannot act (§6). There is no queue chain: the server scans the pool. **No pointer crosses an address space**; the server never touches the caller's private storage.
- **Cross-memory POST is a hint, not a fact** (§6.4): every posted ECB is in CSA, and a slot is not reused until its previous post has been delivered. The SVC trusts only the slot state.
- **UFSD stays behind the server** (§8): `OSED` is OSE's only UFSD client. One UFSD session per (ASID, OSE generation); every open session is recorded in a bounded session journal in CSA, so a restarted server can close the sessions of a crashed one.
- **A resource manager** in `IEAVTRML` (GC28-0628-3 pp. 64–65) cleans up at task and address-space end, including the server's.
- **Untrusted START is assumed** (§7). Registration needs an APF-authorized step running as the RAKF user `OSED`, and only one instance. That proves the step is authorized, not how it became authorized; the program's provenance is a **site prerequisite** stated in §7.2.

## 2. SVC type, number, residency and installation (acceptance 1)

### 2.1 Type 3, no locks, unrestricted

| Property | Choice | Evidence | Confidence |
|---|---|---|---|
| Type | **3** (one load module in the link pack area, `IGC00nnn`) | types 3/4 are LPA-resident and found by NIP (p. 100); naming and conventions table (p. 101) | documented |
| Entry state | key 0, supervisor state, **enabled**, **no locks** | conventions table (p. 101); "If no locks are held or obtained … supervisor state, key zero, enabled mode" (p. 102) | documented |
| Entry registers | R3 CVT, R4 TCB, R5 SVRB, R6 entry point, R7 ASCB, R14 return | p. 102 (communication pointers; "Register 7 contains the address of the address space control block") | documented |
| WAIT allowed | yes, with no locks held | reference note 9 (p. 103) | documented |
| Page faults | allowed (enabled, unlocked); this lets the copy touch pageable caller storage | p. 102 (only disabled routines may not take page faults) | documented |
| Recovery | **ESTAE** (no locks are held, so no FRR); the SVRB has the SCB | reference notes 6 and 8 and "If no locks are acquired … an ESTAE may be used" (p. 103) | documented |
| Authorization | **unrestricted** (`FC00`): unauthorized callers must reach it. REGISTER checks authorization itself (§7.3) | `FC01` restricts to authorized callers with S047 (p. 25) | documented |
| Reentrancy | reentrant and refreshable (pageable LPA) | reference notes 1–2 (pp. 101–102) | documented |

Type 4 is not needed: the routine is small (about 2–4 KB of code is expected; hypothesis until written).

### 2.2 Number: the pinned inventory

- The pinned Sysgen defines user SVCs 240–255 in `SVCTABLE` (`sysgen/jcl/sysgen01.jcl:647-664`): odd numbers type 3, even type 4, all `FC00` (unrestricted). 255 also takes the local lock. The comments mark 244 `AUTHORIZATION` and 248 `FSE`, the others `OPEN`. (documented)
- Modules: Sysgen link-edits `IEFBR14` placeholders for the user SVCs into `SYS2.LOCAL.LPALIB`, **except 244**, which is built from the assembled `SYSGO` (`sysgen/jcl/sysgen00.jcl:222-260`, 244 at lines 237–238). So 244 is real before RAKF's RAK0001 replaces it (`++MOD(IGC0024D)`). Sysgen copies the members into `SYS1.LPALIB` (`sysgen01.jcl:584-601`, the `MEMBERS=` list through line 601). (documented)
- Package use in the pinned trees: MVP's `SUPERGEN` issues **SVC 247** to switch authorization on and off (`MVP@4c004a59:packages/SUPERGEN:2161,2173`). Three MVP packages carry an optional MODJFCB SVC number set to 0, unused (`ESPMAC:24859`, `PRINTALL:3760`, `SHOWDSCB:3975`). A bounded search of the pinned Sysgen, MVP, UFSD, FTPD, HTTPD, mvsMF, libc370 and BREXX trees found **only the Sysgen placeholder** for 245. (observed, by search; **this does not certify the LPA of an installed guest**: a site may have installed anything since.)
- **Proposal: SVC 245** (`IGC0024E`, type 3, no lock, `FC00`). Alternatives with the same Sysgen attributes: 241, 243, 249, 251, 253. 247 is excluded because MVP's SUPERGEN uses it. The choice is the human's, at implementation approval.

### 2.3 Install-time checks (implementation card)

The SVC table cannot prove type 3 by itself: the entry has one combined flag, `SVCTP34` = "Type 3 or 4 SVC" (table layout, p. 104). The installer therefore checks **all** of:
1. the Sysgen definition at the pin (`sysgen01.jcl:647-664`: 245 is type 3, `FC00`, no locks) — documented, not a run-time fact;
2. the SVC table entry for 245 on the target guest, reached through `CVTABEND` → SCVT → `SCVTSVCT` (`amodgen/CVT.macro:415-419`, `amodgen/IHASCVT.macro:88`): attributes `SVCTP34` set, `SVCAPF` clear, no lock bits (p. 104);
3. the member `IGC0024E` in the target `SYS1.LPALIB` is still the `IEFBR14` placeholder (length and content compared with the pinned build);
4. after the IPL with CLPA, the SVC table entry point for 245 is inside the installed module.
A mismatch at any step stops the installation.

### 2.4 Presence check by the client

On a system without OSE, SVC 245 is `IEFBR14`: R15 = 0 and nothing else is stored. A client therefore never trusts R15 alone. Before every call it **clears the 16-byte reply header** in its buffer and uses a fresh, nonzero correlation ID. A reply counts only if R15 = 0 **and** the header has eye catcher `OSER`, version 1, the request's `op` and `corr`, and 16 ≤ R0 ≤ `rep_cap` (contract §3). Anything else after R15 = 0 means "OSE entry not installed" (`ENOSYS` in libose). The SVC writes the header **after** the payload (§5.2 C-3), so no partial copy can leave a valid header.

### 2.5 Installation: trusted installation only

- The module is installed as an SMP USERMOD (`++MOD(IGC0024E) DISTLIB(ALPALIB)`), the way RAK0001 installs SVC 244 (`rakf/USERMODS/RAK0001.jcl:1-20`), into `SYS1.LPALIB`. Type 3/4 modules are found in the LPA at NIP (p. 100); `SYS1.LPALIB` modules are authorized during NIP only (p. 25). It takes effect at the next **IPL with CLPA**.
- The resource manager module (§6.7) is assembled into `IEAVTRML` in `IGC0001C` and placed in `SYS1.LPALIB` (pp. 64–65). Also an IPL with CLPA. The pinned stage 2 links IBM's `IEAVTRML` (`sysgen/jcl/stage2.jcl:2966-2974`); **that proves nothing about the built guest**, so the implementation card reads the installed `IEAVTRML` entries on the target before replacing anything.
- The server program, its procedure, its RAKF user and its parmlib member are installed under the site prerequisites of §7.2.
- None of this is done by this card, and none of it is done to a shared guest (card non-goals; spec §3.2).

## 3. Identity source (acceptance 2)

| Step | Field | Source | Confidence |
|---|---|---|---|
| Current ASCB | **R7 on entry** (the documented SVC entry register) | GC28-0628-3 p. 102 | documented |
| Cross-check | `PSAAOLD` (the PSA's current-ASCB field) must equal R7 | `amodgen/IHAPSA.macro:195-197` | documented |
| ASCB check | `ASCBASCB` = `'ASCB'` | `amodgen/IHAASCB.macro:29` | documented |
| ASXB | `ASCBASXB` (nonzero) | `IHAASCB.macro:120` | documented |
| ACEE | `ASXBSENV` (ASXB+X'C8') | `amodgen/IHAASXB.macro:82` | documented; observed for batch (EXP-005, E-5) |
| ACEE check | `ACEEACEE` = `'ACEE'`; `ACEELEN` ≥ the fields used | `maclib/IHAACEE.macro:44, 47` | documented |
| User | `ACEEUSRL` (1–8), `ACEEUSRI` | `IHAACEE.macro:54-55` | documented |
| Group | `ACEEGRPN` | `IHAACEE.macro:58` | documented |
| RAKF-built | `ACEEFLG1` bit `ACEERACF` | `IHAACEE.macro:59, 70` | documented |
| ASID | `ASCBASID` | `IHAASCB.macro:47` | documented |

Rules:
1. The SVC reads these **at every call**, in key 0, from the system chain. Nothing in the request names a user, group or ASID; a field that did would be ignored (NEG-ID-01). ADR 0015 decision 5.1.
2. **Fail closed.** R7 ≠ `PSAAOLD`, a bad ASCB eye catcher, `ASCBASXB` = 0 (no ASXB, for example an address space still starting or ending), `ASXBSENV` = 0, a bad ACEE eye catcher, a length too short, `ACEEUSRL` outside 1–8, or `ACEERACF` off: refuse with `EPERM`, and the request never reaches the server. This is the opposite of RAKF RACHECK's no-ACEE "allow" (UD-4); OSE never inherits it.
3. **`ACEERACF` is not proof of an individual user.** RAKF sets it on every ACEE it builds, including the default and started-task ACEEs (`rakf/SRCLIB/ICHSFR00.hlasm:593-623`, `OI ACEEFLG1,ACEERACF+ACEECNTL`). It shows only that RAKF built the block. Whether a user ID is an individual, a started task such as `STC`, or a default identity is a **server policy** question on the stamped user and group (an M3 permission card), not something the SVC claims.
4. Identity is **per address space**: every task of the address space has the same identity (no TCB-level ACEE at the pin, identity audit table). This matches PM-C (ADR 0015): a user is an address space.
5. **Stated limit (ADR 0011 decision 2):** any caller that is already authorized, including every SVC 244 holder (UD-3: ADMIN, STARTED, STCGROUP, UFSROOT), can change its own `ASXBSENV` or build an ACEE, and so present any identity. OSE claims nothing against authorized code. The SVC does **not** refuse authorized callers (they could bypass it anyway). It stamps the `TESTAUTH` result and the caller's PSW state and key into the slot, so the server and the audit record can see where the claim boundary is.
6. **Depends on E-1 and E-2 / NEG-ID-02:** the ACEE is in subpool 255 (LSQA, observed for batch, EXP-005); that its key is 0 is a hypothesis until E-1 reads it; that a problem-state program cannot store into its own ACEE or ASXB is E-2. If either fails, the design is void and goes back to the human.

## 4. Request ABI (acceptance 3)

The full layout is the draft contract [ose-identity-svc.md](../interfaces/ose-identity-svc.md). The rules it follows (spec §3.2):

- **Fixed-width, big-endian fields, no padding**, every offset stated. Eye catcher, version, operation ID, header length, flags, correlation ID, explicit lengths and maximums.
- **Registers on the call:** R1 = address of the caller's request descriptor (the only input; R0 must be 0, reserved). Return: R15 = SVC result (0 = a reply was written), R0 = reply bytes written (0 if R15 ≠ 0), other registers unchanged. The SVC's own errors and transport failures are in R15; the operation's result is in the reply header (contract §6 says which result goes where).
- **Caller addresses** are exactly three: the descriptor address (R1), `req_addr` and `rep_addr`. All three are in the caller's own address space, used only by the SVC under the caller's key (§5), and never reach the server. They are distinct from the **internal** addresses the trusted pieces use (slot, slot ECB, anchor, server ECB, ASCB, TCB), which no caller supplies and no caller can name.
- **Ranges:** a range (address, length) is accepted when length = 0, or when `address + length` does not wrap and `address + length` ≤ X'01000000' (end-exclusive: the last byte is below 16 MB). Otherwise `EINVAL`, before any data moves. A range that passes the shape check but that the caller could not itself access gives `EFAULT` (§5).
- **Maximums:** request ≤ 4096 bytes of payload; reply buffer 16–4112 bytes (16-byte header + up to 4096 payload). The descriptor length is fixed and checked exactly.
- **Version:** 1. An unknown version, operation, flag bit or a nonzero reserved field is refused with `EINVAL` (NEG-MR-03).
- **What the server receives** is the slot (contract §5): the copied header fields and payload, plus fields only the SVC writes. The server never reads a caller address.

## 5. Copy boundary: the rule that replaces P-4..P-6 (acceptance 4)

### 5.1 Why P-4..P-6 were open

The threat model's candidate (P-4: `LRA` + `ISK` per 2 KB block; P-5: `PGFIX` to keep the check valid until the copy; P-6: copy once) failed on residency: "PGFIX does not prevent pages from being paged out when an entire virtual address space is swapped out … the user of PGFIX cannot assume a constant real address mapping" (GC28-0628-3 p. 84, Real Storage Management, and the PGFIX description, p. 182; EXP-008 P8-3). Any rule that checks a key first and copies later has a window in which the page can change frame and key.

### 5.2 The rule: the hardware checks the caller's key at each access

IBM's integrity guidance for system-key routines: "system-key routines always verify that the entire area to be stored into, or fetched from, is accessible (for storing or fetching) to the user in question. The primary validation technique is the generally established MVS convention that system-key routines obtain the protection key of the user before accessing the user-specified area" (GC28-0628-3 pp. 42–43; documented).

**Invariants** (every implementation of the SVC must keep all of them; each is a review item for the implementation card):

- **I-1 Same address space, same translation.** Every access to a caller address is made with DAT on, in the caller's address space, while the SVC runs under the caller's TCB. The SVC issues no instruction or service that changes address space or translation mode, and never uses a real address for caller data. In MVS 3.8 a type 3 SVC runs in the issuer's address space (p. 100); a page fault or redispatch resumes it there.
- **I-2 Caller key from the system, never from the request.** The caller's key is bits 0–3 of byte 1 of the PSW saved in the RB that precedes the SVRB: R5 = SVRB on entry (p. 102), `RBLINK` = the caller's RB, `RBOPSW+1` the key and state (`amodgen/IKJRB.macro:198-207`). This is the documented `MODESET KEYADDR=RBT234` rule: "Key is to be obtained from the RBOPSW field of the RB preceding SVRB of type 2, 3, or 4 SVC routine" (pp. 173–174, `RBT234` on p. 174; `maclib/MODESET.macro:173-181`, `TCBRBP` → `RBLINK` → `RBOPSW+1`). (documented)
- **I-3 The descriptor first, then only its copy.** The SVC shape-checks the fixed descriptor range (R1, 40 bytes, §4) before fetching it; copies it in with `MVCK` (C-2); and from then on uses only the copied fields. All later shape checks and moves use the copy.
- **I-4 Exactly the caller's access rights.** The source of a copy-in is fetched under the caller's key; the destination of a copy-out is stored under the caller's key. Nothing else touches caller storage.
- **I-5 Key 0 on every exit.** Every normal exit, every error exit and the ESTAE path end in key 0 (C-3, C-8).

The copy steps:

- **C-1 Caller key** read once at entry by I-2 and kept in a register and in the SVC's key-0 work area.
- **C-2 Copy in** (caller → key-0 storage): PSW key 0, `MVCK` with **source key = the caller's key** in R3. At the Hercules pin `MVCK` passes the explicit R3 key to the ordinary virtual-fetch protection path and uses the PSW key for the store (`control.c:2790-2845`, `move_chars(…, regs->psw.pkey, …, k, …)`; the access and protection checks are `vstore.h:1148-1251` and `inline.h:630-673, 734-779`). At most 256 bytes per instruction (cc 3 above 256; `control.c:2818-2825`); the SVC loops. (documented from source)
- **C-3 Copy out** (slot → caller): the SVC sets the **PSW key to the caller's key** (`SPKA`), then `MVCK` with **source key 0** in R3: the slot is fetched in key 0, the caller's buffer is stored under the caller's key. While the PSW key is the caller's, the SVC stores into nothing but the caller's buffer: loop counters and addresses are in registers only (the work area is key 0 and would refuse the store). The payload is written first and the 16-byte reply header **last**, in one `MVCK`. Then `SPKA` back to key 0.
- **C-4 Each access is checked when it happens.** A store into a 2 KB block whose key differs from the caller's, or a fetch from a fetch-protected block of another key, is a protection exception (0C4) at that instruction. A page fault is resolved by the system and the instruction is retried; the key check happens again on the frame actually used. So there is **no time between check and use**, swapping cannot change the result, and no page fixing is needed. (documented: architecture; Hercules source)
- **C-5 Fetch rights are exactly the caller's own.** With the caller's address space (I-1) and saved key (I-2), a fetch succeeds for storage of the caller's key and for **any mapped storage that is not fetch-protected, of any key** — exactly what the caller could read itself in problem state (review R07-2). A fetch-protected block of another key fails. S/370 at this pin has no fetch- or storage-protection override (`feat390.h:120,161` define them for ESA/390 only), so no override widens this. The server can only ever receive bytes the caller could have copied into its own buffer itself. The old P-4 "key must equal" rule for read buffers was stricter than the caller's own capability and is not needed for safety. (documented by the protection rule and the pinned source)
- **C-6 Store rights are exactly the caller's own.** A store under the caller's key succeeds only into storage of the caller's key (or, for a key-0 caller, anywhere; such a caller is authorized, §3 rule 5). (documented)
- **C-7 Copy once** (old P-6): the request is copied into a fetch-protected key-0 slot once; the SVC's checks and the server read only that copy. The caller's storage is never read again for that request. (design)
- **C-8 Faults and recovery** (old P-7): the SVC's ESTAE catches the 0C4 (or 0C5) during C-2/C-3. ESTAE exits created under keys 0–7 receive control in key 0 (p. 63). The retry routine still sets key 0 explicitly as its first action (`SPKA`/`MODESET KEY=ZERO`), because the design does not rely on the retry PSW key. It then releases the slot by §6 and returns R15 = `EFAULT`, R0 = 0. The server and other callers are not affected. (documented: ESTAE in a type 3 SVC, p. 103; exit key, p. 63)
- **C-9 Partial copies.** A copy-in fault leaves nothing published: the slot is still CLAIMED and is freed. A copy-out fault may leave a **written prefix** in the caller's reply buffer, since the payload takes several `MVCK`s. The ABI defines that when R15 ≠ 0 the reply buffer's contents are **undefined and unusable**, and because the header is written last, a prefix never carries a valid header (§2.4).
- **Old P-1** (shape checks) stays, as §4's range rule; it prevents loops and wraps and is not the protection.
- **Old P-2/P-3** (private area only) are **dropped as a safety requirement** by C-5: a read of non-fetch-protected common storage gives the caller nothing it cannot already read, and a store there under a user key is refused by the hardware.

Status: **P-4..P-6 are resolved in the design by I-1..I-5 and C-1..C-9**, on documented evidence (IBM manual, pinned macros, pinned Hercules source). Not observed: `MVCK` on the guest, and the key source on the real type 3 entry path. Both are E-6 (§10), which is a gate: **if E-6 fails, stop and reopen ADR 0016 decision 3**. Nothing falls back automatically.

### 5.3 Without `MVCK`: no safe fallback is claimed

`MVCK` belongs to the dual-address-space family. At the pin it is built into the S/370 instruction table (`feat370.h:35` `FEATURE_DUAL_ADDRESS_SPACE`; `opcode.c:3872` `GENx370x390x900 ("MVCK" …)`) with no run-time facility check (`control.c:2790-2845`). EXP-006 read the facility table and issued no DAS instruction, so it neither confirms nor refutes this (observed, OSE-201). A two-step copy through a staging area in the caller's key (`GETMAIN` subpool 229 with the caller's key, p. 82) was considered (ADR 0016 alternatives). Whether an unauthorized task can free or change that storage while the SVC holds it is open. **No safety claim is made for it, and it is not part of this design.**

## 6. Hand-off to the server, ownership, cancellation, recovery (acceptance 5, 6)

### 6.1 Shared structures (all key 0, CSA)

- **Anchor** (subpool 241, key 0, not fetch-protected: no user data), found through the subsystem control table entry `OSE1`'s `SSCTSUSE` (`maclib/IEFJSCVT.macro:29`), as UFSD anchors through `UFS1` (`ufsd-observed.md` §1). The `OSE1` entry is defined by the trusted installation in `IEFSSNxx`. It is created once and never freed. Holds: eye catcher, layout version, the **registration doubleword** (§6.3), the pool address, the generation table, the session journal (§8), counters.
- **Slot pool** (subpool **231**: CSA, key 0, **fetch-protected**; p. 82), allocated once at the first registration and **never freed** (IPL lifetime; p. 82 notes 231 and 241 need explicit release, which never happens). N slots (proposal 32), each with a header, an ECB and a 4 KB data area. Fetch protection means an unauthorized program cannot read another user's request or reply (the UFSD A-6/G-11 exposure, avoided). A never-freed allocation can still hold a **reused slot**; §6.2 and §6.4 make reuse safe.
- **Generation table** (in the anchor): one entry per ASID (`ASVTMAXU`, 32 on the probed image, EXP-002) holding the ASCB address, an OSE generation and an in-use count. The SVC sets the entry on the first call of an address space (CDS: if the ASCB address differs from R7, store R7 and generation + 1, count 0). The resource manager, at memory termination, stores ASCB 0 and generation + 1. A reused ASID therefore always has a new generation, so the server tells a new user of the ASID from the old one (T-5, NEG-ID-04).

### 6.2 Slot states and the single freeing party

Each slot has a **state word and a slot generation in one doubleword**. Every change is a `CDS` on that doubleword with the generation the actor read, so an actor with a stale view (a slot freed and reused meanwhile) fails and does nothing. The generation is incremented on every transition **to FREE**. There is no queue chain: the SVC marks a slot QUEUED and the server finds it by scanning the pool (N = 32), so there is no unlink step and no list to lose a slot from. The server takes QUEUED slots in slot-sequence order (an anchor counter stamped at queueing).

| State | Holder | Entered by | Leaves to (by whom) |
|---|---|---|---|
| FREE | pool | see "frees" column | CLAIMED (SVC) |
| CLAIMED | the SVC, caller's task | SVC | QUEUED (SVC); FREE (SVC on an error; ESTAE or task-end resource manager if the caller ends) |
| QUEUED | the SVC, caller's task | SVC; stamped with the **server registration generation** it saw | TAKEN (server); FREE (SVC if the registration changed, §6.3 step 7; caller's ESTAE or resource manager on cancel; the server-death pass completes it instead, §6.5) |
| TAKEN | server | server | POSTING (server, reply written); ORPHAN (caller cancelled) |
| ORPHAN | the server | caller's ESTAE or resource manager, from TAKEN | FREE (server, at its next CDS on the slot; or the server-death pass) |
| POSTING | server, POST in progress | server (or the server-death pass), reply or failure written | DONE (poster, after `POST` returns); RELEASED (caller after copy-out or on cancel) |
| RELEASED | the poster | caller, from POSTING | FREE or RETIRED (poster, after its `POST` returns) |
| DONE | the SVC, caller's task | poster | FREE or RETIRED (caller after copy-out, or caller's ESTAE or resource manager on cancel) |
| RETIRED | nobody, until the ECB completes | whoever frees a slot whose post has not been delivered (§6.4 L-4) | FREE (the server's retire sweep, or the server-death pass) |

**Who frees, per transition** (exactly one party, decided by the CDS that wins):
- CLAIMED, QUEUED, DONE → FREE: the caller side (the SVC on the normal path, its ESTAE on cancellation, or the resource manager's task-end or memory-end pass if no ESTAE ran). These states belong to the caller, and the server never frees them.
- ORPHAN → FREE: the server (its CDS TAKEN→POSTING fails, it sees ORPHAN and frees), or the server-death pass if the server is gone.
- RELEASED → FREE/RETIRED: the poster after its POST returns (its CDS POSTING→DONE fails because the caller already released it).
- RETIRED → FREE: the server's retire sweep, run on every scan, only when the slot's ECB shows the completion bit (§6.4).

**Quota** (T-7): at most Q slots per address space outside FREE/RETIRED (proposal Q = 4). Debit: the SVC increments the generation-table count by CS before CLAIMED, only while the entry's generation is its own. Release: whoever moves the slot to FREE or RETIRED decrements the count by CS **only if the entry still has the slot's stamped generation**. After memory termination the entry has a new generation and a zero count, so a late release from an old slot cannot change a new address space's count.

### 6.3 The registration doubleword and one call, step by step

The anchor's **registration doubleword** holds (server generation, state LIVE/NONE/DYING) and the address of that registration's **server ECB**. A server ECB is allocated fresh for each registration (16 bytes, subpool 241) and never freed or reused, so a late POST aimed at an old registration lands in an ECB nobody waits on (§6.4).

1. Establish the ESTAE (`TERM=YES`, so that it also runs in the termination cases listed on p. 64). Read the caller key and state (C-1). `TESTAUTH FCTN=1` result recorded (§7.3).
2. Identity (§3). `EPERM` on any failure.
3. Shape-check the descriptor range, copy the descriptor in (C-2) into the SVC's work area (key 0, LSQA, freed at return), then check its fields (§4). `EINVAL` on a bad field.
4. `REGISTER` is a local operation, handled here (§7.3); it never uses a slot.
5. Find the anchor. No anchor, or registration state not LIVE: `ENOSYS`. Read the registration doubleword (server generation G, server ECB).
6. Quota and claim (§6.2): over quota or no FREE slot, `EAGAIN`. CDS FREE→CLAIMED. Copy the payload in (C-2). Write the stamped fields (contract §5), including G. Validate the copied request (C-7).
7. CDS CLAIMED→QUEUED. Then **re-read the registration doubleword**. If it no longer shows LIVE with generation G, CDS QUEUED→FREE: if that wins, return `ENOSYS`; if it loses, the server or the server-death pass already took the slot, so continue at step 9. (Because `CS`/`CDS` serialize, a server-death pass that marked G DYING *after* this re-read scans the pool afterwards and finds the slot; §6.5.)
8. Cross-memory POST the server ECB (`POST ecb,ASCB=server ASCB,ERRET=`; p. 31). The ERRET routine runs later, in SRB mode, and does nothing to any slot: the SVC does not use it for control flow.
9. WAIT on the slot ECB (in the slot, CSA). When the WAIT returns, read the slot doubleword. If the state is not POSTING or DONE for its own slot generation, the wakeup was not for it: clear the ECB by CS and WAIT again (§6.4 L-5).
10. Transport failure flag set (server ended, §6.5): R15 = `EIO`, R0 = 0, no copy. Otherwise copy the reply out (C-3; `EMSGSIZE` if `rep_cap` is smaller than the reply, with nothing moved).
11. Release: CDS DONE→FREE, or CDS POSTING→RELEASED if the poster has not yet finished. Release the quota (§6.2). Return R15 = 0, R0 = reply length.

### 6.4 ECB and POST lifetime

Cross-memory POST schedules an SRB in the target address space; the ERRET routine, if any, runs later in the **issuer's** address space in SRB mode, and freeing an ECB that may still be posted needs `SPOST` (which covers only posts to the current address space) after new posts are stopped (GC28-0628-3 p. 31; SPOST p. 258). So the design treats a POST only as a hint, and:

- **L-1 Every cross-memory-posted ECB is in CSA**: the slot ECB (posted by the server or the server-death pass, waited on by the caller) or a registration's server ECB (posted by the SVC, waited on by the server). No ECB in private storage is ever the target of a cross-memory POST, so a late SRB never stores into freed or reused private storage.
- **L-2 One POST per slot generation**, issued only by the holder of POSTING. Nobody else posts a slot ECB.
- **L-3 Wait bits are removed before a waiter goes away.** The caller's ESTAE, and the resource manager's task-end and memory-end passes, replace a wait bit of the ended waiter in its slot ECB with 0 (CS) before releasing the slot. The server-death pass does the same for the dead server's registration ECB. A late POST then finds no waiter and only sets the completion bit in CSA.
- **L-4 No slot is reused while a POST may be outstanding.** A slot that passed through POSTING goes to FREE only if its ECB shows the completion bit (the POST was delivered); otherwise to RETIRED. The server's ERRET routine (POST to an ending caller; it receives the ECB address, p. 31) sets the completion bit in the slot ECB by CS, so a failed POST also retires cleanly. The retire sweep frees RETIRED slots whose ECB is complete. A RETIRED slot whose POST is never delivered and never reaches ERRET stays RETIRED until IPL: a bounded loss, counted in the anchor and reported by `PING`. Whether memory termination of the target can drop a scheduled post SRB without calling ERRET is **open (O-5)**; NEG-SVC-10 measures it.
- **L-5 The slot state is the fact.** The SVC acts only on the slot doubleword with its own slot generation (§6.3 step 9). A stray completion bit therefore cannot make it copy a reply that is not there.
- **L-6 Reused ASIDs and ASCBs.** A POST aimed at an ASCB address that now belongs to another address space runs its SRB there, but by L-1 and L-3 it can only set a completion bit in a CSA ECB with no waiter, and by L-4 that ECB is not yet in use by a new request. A new request's slot ECB is therefore never touched by a POST from an older slot generation.
- **Server ECBs.** Each registration has its own server ECB (§6.3). A POST from an SVC that read an old registration lands in that old ECB, whose wait bit the server-death pass removed (L-3); the new server waits on a different ECB. Cost: 16 bytes of CSA per server registration, never freed. That is bounded by the number of server restarts between IPLs and reported by `PING`.

### 6.5 Timeout, cancellation and server absence

- **Server not registered:** `ENOSYS` before anything is queued.
- **Server dies** (resource manager, memory termination of the server's ASID, matched against the registration's ASCB and server generation G): 1. CDS the registration doubleword to (G, DYING), which stops new queueing (§6.3 step 7) and new registration; 2. remove the wait bit of G's server ECB (L-3); 3. scan the pool for slots stamped with G: QUEUED or TAKEN → write the transport failure flag (server ended), CDS to POSTING, POST the caller (cross-memory, `ASCB=` the caller's), CDS POSTING→DONE (or RELEASED → FREE/RETIRED); ORPHAN → FREE; RELEASED → FREE or RETIRED (L-4); POSTING (the server died in the middle) → POST again, then CDS POSTING→DONE. A second POST to the same ECB only sets the completion bit, and the caller acts on the state, not the ECB (L-5); 4. sweep RETIRED slots; 5. mark the session journal entries of G as "close pending" for the next server (§8); 6. CDS the registration to (G, NONE). Only then can a new server register, with G + 1.
- **The caller is cancelled or ABENDs while waiting:** the SVC's ESTAE (`TERM=YES`) removes its wait bit (L-3), then by state: CLAIMED or QUEUED → FREE; TAKEN → ORPHAN; POSTING → RELEASED; DONE → FREE or RETIRED (§6.2). It does not retry; the termination continues. If the task ends without the ESTAE running, the resource manager's task-end pass does the same for every slot whose stamped TCB and ASID are the ending task's.
- **Side effects:** a request that the server has already TAKEN may complete after the caller is gone (a write may have happened). The caller sees an interruption, as with `EINTR` after an operation that may have taken effect. The contract states it.
- **No overall timeout in version 1** (as UFSD today, whose router waits in bounded slices with liveness checks but has no overall limit): a hung but live server makes callers wait until cancelled. Open item O-3.

### 6.6 Recovery

- **SVC:** one ESTAE for the whole routine (no locks; p. 103). A fault in copy-in or copy-out → `EFAULT`, with the slot released by §6.2 and key 0 restored (C-8). Any other error → the slot released by its state, then percolate (the caller's task ABENDs with the original code). Nothing is left held: no lock; no CSA except the slot, whose state names its next holder. The work area is LSQA of the SVRB's task and goes with it.
- **Server:** per-request ESTAE; an error in one request completes that slot with reply result `EIO` (a server-side failure, R15 = 0), and the server continues.
- **Resource manager:** its own ESTAE ("establishing a recovery environment when first entered", p. 64); return code 4 on a failed clean-up (p. 65). Its passes are written as idempotent CDS steps, so a pass interrupted by its own failure can be repeated.

### 6.7 The resource manager

One module named in `IEAVTRML` (three installation entries; installation and context, pp. 64–65; the installed entries on the target are read before use, §2.5). Interface `IHARMPL` (`maclib/IHARMPL.macro:37-67`): `RMPLTERM` (memory termination), `RMPLASID`, `RMPLASCB`, `RMPLTCBA`. It runs in key 0, supervisor state, no locks; for memory termination in the master scheduler's address space with only common storage accessible (pp. 64–65), which is all it needs.
- **Task end of a client task** (`RMPLTCBA`, `RMPLASID`): the caller-side release of §6.5 for every slot stamped with that TCB, ASID and the current generation.
- **Address-space end of a client:** the same for every slot of that ASID and generation; set the generation entry to (ASCB 0, generation + 1, count 0); mark that (ASID, generation)'s session journal entry "close pending" and POST the live server's ECB, if any. No slot is needed for the notice (§8).
- **End of the server:** the server-death pass of §6.5, at memory termination of the registered ASID, or at task end of the registered server's job-step TCB (stamped at registration) if its address space outlives it.
- Coordination between passes is only through CDS on slot doublewords, the registration doubleword and generation entries; no pass holds a lock or waits on another.

## 7. Untrusted START and registration (acceptance 5a; UD-5, T-13)

### 7.1 What the design assumes

**Anyone can START any procedure.** A started procedure runs as STC/STCGROUP unless the site maps it (`sysgen/profiles.conf:6, 38`; EXP-007 observed one hostile START). STCGROUP has SVC 244 READ and `DATASET * ALTER`, so such an address space can authorize itself (SVC 244 sets `JSCBAUTH`, `rakf/USERMODS/RAK0001.jcl:106-108`) and do anything. **OSE claims nothing against it** (§3 rule 5). The claimed boundary is therefore: unprivileged code that has no path to an authorized step. A system on which an untrusted user can START a procedure running as STC/STCGROUP has authorized code available to that user. M3's multi-user claim holds only where the site closes that path (site prerequisite S-5 below and A-1..A-10).

### 7.2 Site prerequisites (part of the M3 claim, stated in the installation guide by the implementation card)

- **S-1 RAKF user `OSED`** and a dedicated group `OSEDGRP`, defined only for the server. RAKF chooses a started task's user by **procedure name** (`mvslovers.py:1554-1557,1604` `STC_USERS`; RAKF `README.md:644-646`; `generate_release.py:435-447`; `ICHSFR00.hlasm:437-478`). The group carries only the grants the server needs: READ on SVC 244 is **not** among them (OSED is APF-authorized from its library); UPDATE on its UFSD mount points and journal as later cards require. Sysgen maps `UFSD` the same way: user `UFSD`, group `UFSROOT`. The configured credential is blank; that blocks ordinary password logon only as far as the pinned authentication path and the site's controls go, and that is a site check, not an OSE claim.
- **S-2 Procedure provenance.** The procedure member `OSED` exists only in the trusted procedure library, and no library earlier in the started-task procedure concatenation is writable by untrusted users. Otherwise a hostile member named `OSED` would run as RAKF user `OSED`.
- **S-3 Program provenance.** The server program is loaded from an APF-authorized library that only the trusted installation can update. The procedure names that library (`STEPLIB`) and no other. This **APF load is a trusted installation invariant**: no check in OSE can prove it at run time (§7.3).
- **S-4 Configuration provenance.** The server's configuration member (`SYS1.PARMLIB(OSEDPRM)`, proposal) and the journal and mount data sets are writable only by the trusted installation and, where needed, by `OSEDGRP`. STCGROUP's `DATASET * ALTER` must not reach them; the site removes or overrides that default grant for these data sets.
- **S-5 Alternate START paths.** The site controls who can issue START, and whether other started-task procedures, initiators or console automation can run programs as STC/STCGROUP. This applies to **every OSE procedure**, the server now and any future launcher.

### 7.3 Registration

`REGISTER` is a **local control operation** of the SVC: it never uses a slot and needs no server. The SVC accepts it only when **all** hold:
1. `TESTAUTH FCTN=1` reports the step APF-authorized (pp. 271–272; `maclib/TESTAUTH.macro:2,40-64`, SVC 119 form). This tests the job step's authorization (`JSCBAUTH`), which **SVC 244 can also set**: it proves the step is authorized, not how. Provenance rests on S-2 and S-3. The check keeps unauthorized code out; it does not distinguish APF from SVC 244.
2. The caller's ACEE user (read by §3) is `OSED` and its group is `OSEDGRP`. By S-1 and S-2 only the trusted procedure runs as that user.
3. The registration doubleword shows NONE. The SVC allocates a new server ECB, then CDS (G, NONE) → (G + 1, LIVE, ECB); the server's ASCB, ASID and job-step TCB are stored in the registration record before the CDS and read only while it shows LIVE. Exactly one of two simultaneous registrations wins. The loser gets `EAGAIN`, and its new ECB is kept on a short free list for the next registration (it was never posted). A registration while the old server is DYING also gets `EAGAIN`; the server retries.
4. Reply (contract §4): the new server generation and the pool size. The server learns its ECB address from the anchor, as a trusted key-0 reader; it never names an ECB.
A refused `REGISTER` returns `EPERM` (conditions 1–2) or `EAGAIN` (condition 3), with a reply header and no payload. The duplicate server ends.

**A hostile START of the real `OSED`** while one runs gets `EAGAIN` and ends. While none runs, it starts the real server from the trusted library: no gain to the starter. **A hostile START of another procedure** runs as STC (§7.1), and its registration fails condition 2.

### 7.4 No start parameter, no operator intent

- The server takes no program, library, exec, configuration member or access target from `PARM` or the START command; it reads its configuration from the fixed member of S-4 and ignores `PARM`. No OSE procedure is parameterized, now or later (the launcher included).
- **"I was started" is never evidence of operator intent.** The server does nothing at start beyond registering and processing pending session-journal work (§8); it acts on no START or MODIFY as an operator request in version 1.
- **Against the pool:** an unprivileged caller is limited to Q slots (quota) and N in total. It cannot read slots (fetch-protected), forge the stamped fields (SVC-written), or post the server except through the SVC. A storm of calls from one user exhausts at most its quota plus pool contention (`EAGAIN` for others while the pool is full: open item O-4, fairness).

## 8. Relation to UFSD (acceptance 7)

**Kept behind the server, wrapped, not replaced or duplicated** (spec §3.2: "avoid duplicating it without evidence").

- `OSED` is an authorized UFSD client through libufs (`ufsd-observed.md` §1, §4; UFSD audit §§1, 2, 4), as FTPD is today. Unprivileged OSE programs never reach UFSD: they never hold SVC 244 (NEG-ID-03), and they never see a UFSD token.
- **One UFSD session per (ASID, generation)**, opened on that address space's first file request, its owner set with `SETUSER` from the stamped user and group (UFSD's only identity input; M-1 is no longer client-asserted, because only `OSED` asserts it, from the SVC's stamp). Tokens live only in `OSED` and in the session journal (T-4: UFSD tokens are predictable and unbound, U-5.1/U-5.2; `ufsd#ses.c:145-158,204-206`).
- **Session journal.** A table in the anchor (CSA, key 0, fetch-protected part), one entry per ASID (32 on the probed image): (ASID, generation, server generation, UFSD token, state OPEN / CLOSE-PENDING). The server writes the entry when it opens a session and clears it after closing. It is bounded by the ASID count and needs no free slot. It survives the server's death because it is in CSA.
  - **Client address-space end:** the resource manager marks the entry CLOSE-PENDING (§6.7); the live server closes the session and clears the entry. With no server running, the entry stays pending.
  - **Server end:** the server-death pass marks every OPEN entry of that server generation CLOSE-PENDING (§6.5).
  - **Restart:** a newly registered server first closes every CLOSE-PENDING entry and every entry of an older server generation, then serves. UFSD's session table is keyed by the UFSD client, so whether a new `OSED` instance can close sessions opened by the old one with their tokens needs evidence (UFSD audit: tokens are not bound to an ASID, U-5.1/U-5.2, so it is expected; **hypothesis**, E-7 in §10). If it cannot, the pending entries are reported, and the only cleanup is UFSD's operator `PRUNE` or a UFSD restart: **open item O-6**, with acceptance 7 met only for client-end cleanup.
  - UFSD's own cleanup is not relied on: sessions survive a client ABEND (**U-5.5, confirmed on the guest by OSE-006**) and PRUNE trusts the ASID of a long-lived initiator (**U-5.6, supported by OSE-006, not measured**).
- `OSED` passes UFSD only its own key-0 buffers, so UFSD's raw `buf_ptr` dereference in key 0 (U-2.3) only ever sees server storage. UFSD's server POSTs the client ECB with `ASCB=` (`ufsd#que.c:288`); the client is `OSED`, so that exposure stays inside trusted code.
- **What stays UFSD's problem and limits OSE claims:** UFSD makes no read-permission check (U-4) and has no permission bits beyond mount `OWNER`. Multi-user confidentiality therefore needs OSE's own permission check in `OSED` before forwarding (an M3 card, not this one), and it holds only where the site closes A-1..A-8 (unchanged). G-6 and G-15 remain open defects to fix before any multi-user milestone (human decision 2026-12-04).
- **Evidence against replacing the transport:** the SVC already gives what UFSD's router lacks (identity, validation, ASID binding); a second server-side SSI or a new file service would duplicate UFSD's storage engine with no evidence of need. Replacing UFSD's own transport would mean patching upstream code (human decision; not proposed).

## 9. Negative tests (acceptance 8)

Designs are in `tests/security/PLAN.md` as **NEG-SVC-01..14** (design only; each needs human approval and a disposable leased image to run). They separate:
- a valid `WHOAMI` (the stamp is the ACEE's), from forged reserved fields (rejected `EINVAL`) and from a valid request whose payload carries identity-like data (ignored);
- a shape-rejected range (`EINVAL`, nothing moved), a copy-in fault (`EFAULT`, nothing published to the server) and a copy-out fault (`EFAULT`, a prefix may be written, no valid header);
- every slot-state boundary of §6.2 under cancellation, completion and server death, including CLAIMED, a failed POST and a server that dies during notification;
- registration races, provenance limits and hostile STARTs, with a launcher case when a launcher exists.

## 10. Experiments required before an implementation card (each needs its own human approval and a disposable leased image)

| ID | What | Why | Kind |
|---|---|---|---|
| E-1 | The TSO session's ACEE and its storage key (identity audit E-1; key read with `LRA` + `ISK` in a test-only authorized helper; here `LRA` is only evidence, never a protection) | §3 rule 6: the ACEE is key 0 | read-only probe (authorized helper) |
| E-2 / NEG-ID-02 | A problem-state program tries to store into its own ACEE and ASXB | §3 rule 6: identity cannot be forged without authorization | **negative security test** |
| E-6a (helper) | A test-only authorized program runs `MVCK` in supervisor state, key 0, on the guest. (a) For the same addresses, a problem-state key-8 fetch and an `MVCK` fetch with source key 8 give the same result: own key-8 storage moves; non-fetch-protected key-0 storage (for example the CVT) moves; a fetch-protected key-0 block (subpool 231) gives 0C4. (b) PSW key 8 with source key 0: a store into key-8 storage moves, into key-0 storage gives 0C4. (c) A move that crosses a 2 KB block boundary into a block of another key: the fault is taken, and what was or was not stored is recorded. (d) Paging: the source page is shown **not resident** just before the move (`LRA` cc ≠ 0 in the helper, evidence only), then (a)–(c) repeated with the same results. | §5: `MVCK` semantics on the guest | test-only authorized code (human approval, as EXP-008 Phase B) |
| E-6b (live entry) | The real type 3 entry path: a test-only SVC module installed as `IGC0024E` on a **disposable** image (IPL with CLPA), called from problem state in key 8. It records `RBLINK` → `RBOPSW+1` (key and state) and R7 = `PSAAOLD`, and repeats E-6a (a) and (b) through the SVC entry. E-6a cannot stand in for this: a helper's own RB chain is not the SVC path. | §5 I-2, C-1: the key source on the real entry path | **installs test code into the LPA of a disposable image**: a platform change, needing its own human approval before it is run |
| E-7 | A second authorized UFSD client (a test `OSED` stand-in in a new address space) closes a session opened by a first one that was cancelled | §8 restart cleanup | test-only authorized client, disposable image |
| E-3 | Non-APF load in an SVC 244-authorized step (identity audit E-3) | **not a gate**: REGISTER does not depend on it (§7.3). It informs the scope statement in §7.1: how far an SVC 244 holder can go | read-only experiment |

**E-6 is a gate.** Decision 3 is not ready until E-6a and E-6b both pass. If either fails, stop: decision 3 is reopened, and nothing falls back.

## 11. Open questions and escalations for the human (acceptance 9)

1. **The copy rule (§5) as resolving P-4..P-6**, subject to E-6a and E-6b. This is the gate of ADR 0011 decision 3 and the card's non-goals. If not accepted, the design stays blocked.
2. **E-6b needs a test SVC in the LPA of a disposable image** (IPL with CLPA). Approving the experiment means approving that platform change on a disposable image only.
3. **The SVC number** (proposal 245) and the change to `SYS1.LPALIB` (IPL with CLPA) on OSE's guests: a platform change by trusted installation. The Sysgen SVC table needs **no** change (245 is already type 3, unrestricted), subject to the install checks of §2.3.
4. **The resource manager entry** in `IEAVTRML` (`IGC0001C`, IPL with CLPA): authorized code that runs at every task and address-space end on the system. A bug there affects every job. Needs its own review at implementation.
5. **A new started task `OSED`** with RAKF user `OSED`, group `OSEDGRP`, an APF library, a parmlib member and an `IEFSSNxx` entry `OSE1`, and the **site prerequisites S-1..S-5** (§7.2) as part of any M3 claim.
6. **O-3: timeouts.** None in version 1. Accept, or require a server-side per-request time limit?
7. **O-4: fairness.** Per-address-space quota Q = 4 and pool N = 32. A user with many address spaces (batch jobs) gets more. Accept for M3 entry?
8. **O-5: undelivered POSTs.** A slot whose POST is never delivered and never reaches ERRET stays RETIRED until IPL (§6.4 L-4); a server ECB costs 16 bytes per registration. Accept these bounded losses?
9. **O-6: restart cleanup of UFSD sessions** depends on E-7. If it fails, sessions of a crashed server are closed only by UFSD `PRUNE` or a UFSD restart, and acceptance 7 is met for client-end cleanup only.
10. **Experiments E-1, E-2, E-6a, E-6b and E-7** before any implementation card. E-3 is not a gate.
11. **Out of scope, restated:** UFSD read permissions (U-4), G-6, G-15, alternate paths A-1..A-10, and all authorized callers.

## 12. Gate status

| Card gate | State |
|---|---|
| Acceptance 1–9 | addressed in §2–§11 (rework r3, for review) |
| P-4..P-6 | **resolved in the design** by I-1..I-5 and C-1..C-9, on documented evidence; **not observed**: E-6a and E-6b required, and a failure reopens decision 3 |
| Implementation | not proposed. **Not ready** until E-1, E-2, E-6a, E-6b and E-7 have run and the human accepts §11 items 1–5 and 8–9. Then one card per piece (SVC, resource manager, server, libose client), each with independent security review and human approval |
