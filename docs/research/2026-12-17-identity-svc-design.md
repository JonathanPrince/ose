# M-5 identity SVC: design, copy rule and threat model (OSE-017)

Task: OSE-017. Status: **design capped by the human on 2026-12-19 after review r6, with open limits L-1..L-6 (§13)**. Nothing here is approved for implementation; no SVC, exit or authorized code is written, assembled or installed by this card. Written 2026-12-17 by the coordinator; reworked for review r3 (R17-4..R17-8), review r4 (R17-9..R17-13) and, on 2026-12-18, review r5 (R17-14..R17-17). Rework r4 follows the human's direction of 2026-12-17: **polled waits instead of cross-memory POST, and the UFSD crash windows declared open**. Rework r5 follows the human's direction of 2026-12-18: **UFSD restarts are excluded by an operating rule while `OSED` runs (option a)**, and the UFSD change that would close W-4 is proposed upstream in [`upstream/ufsd/MANIFEST.md`](../../upstream/ufsd/MANIFEST.md) (option b; not offered, not consumed).

ADR: [0016 (Proposed)](../adr/0016-identity-svc-trusted-entry.md). Draft contract: [ose-identity-svc.md](../interfaces/ose-identity-svc.md). Decisions this rests on: ADR 0009 (single-user lab until M3), ADR 0011 (M-5), ADR 0015 decision 5.1 (OSE-017 is the first M3-entry step).

Confidence labels follow ADR-0002: `observed` (run or read at a pin), `documented` (a primary source states it, not exercised), `hypothesis`. A source reading is documented evidence for this design; it does not establish behaviour on the running guest.

## 0. Sources and pins

| Source | Pin | Used for |
|---|---|---|
| IBM GC28-0628-3, *OS/VS2 System Programming Library: Supervisor*, Release 3.8 (fourth edition Aug 1979, updated 30 Sep 1981 by TNL GN28-4978) | local copy `artifacts/cache/ibm-docs/` (not committed), PDF SHA-256 `bc315bc00499bbdf28625c4b661f5e5903418d1107557ea04b0be42d65271e7b` | SVC types and conventions, the SVC table, integrity rules for user addresses, MODESET `RBT234`, subpools, ESTAE, cross-memory POST and SPOST (why they are not used), TESTAUTH, installation resource managers |
| IBM GC28-0683-3, *OS/VS2 MVS Supervisor Services and Macro Instructions* (Sep 1983) | same local cache | STIMER: one active time interval per task |
| maclib370 `maclib/`, `amodgen/` | `e85286a7` | `IHAPSA`, `IHAASCB`, `IHAASXB`, `IHAACEE`, `IKJRB`, `IKJTCB`, `IHAASVT`, `MODESET`, `TESTAUTH`, `IHARMPL`, `IEFJSCVT`, `CVT`, `IHASCVT` |
| Hercules (SDL hyperion) | `ee86c4de` | `MVCK` in S/370 mode (`feat370.h`, `opcode.c`, `control.c`), its access checks (`vstore.h`, `inline.h`), `LRA` (`control.c`, `dat.c`), `CDS` serialization (`general1.c`), the PSW translation bit and `STOSM` (`esa390.h`, `control.c`) |
| MVS/CE Sysgen | `4746195d` | the SVC table (`jcl/sysgen01.jcl`), the user SVC modules (`jcl/sysgen00.jcl`), `IEAVTRML` link (`jcl/stage2.jcl`), started-task identities (`mvslovers.py`), default grants (`profiles.conf`) |
| MVP | `4c004a59` | package use of user SVC numbers (`packages/SUPERGEN`, `ESPMAC`, `PRINTALL`, `SHOWDSCB`) |
| RAKF | `941b07dc` (v2.1.0) | SVC 244 (`USERMODS/RAK0001.jcl`), RACINIT, STC user selection and ACEE construction (`SRCLIB/ICHSFR00.hlasm`), started-task user IDs (`README.md`) |
| UFSD | `1a63bf52` (v1.5.2) | transport, router wait, session and token rules (`src/ufsd#ssi.c`, `src/ufsd#ses.c`, `src/ufsd.c`, `include/ufsd.h`; `docs/interfaces/ufsd-observed.md`; UFSD audit) |
| libc370 | `fcde4e88` | errno values (`include/errno.h`) |
| OSE evidence | identity audit (OSE-007), threat model draft, EXP-002/005/006/007/008, ADR 0015, OSE-006 guest tests | ACEE location, P-1..P-7, residency under PGFIX, ASID count, hostile START, UFSD session leak |

Page numbers are printed pages.

## 1. Summary of the design

- **One small type 3 SVC** (working name `OSESVC`) is the only way an unauthorized OSE program reaches an OSE server. It runs in the caller's address space, in key 0 and supervisor state, enabled, with no locks. **It never waits for the server and never sets a timer**: each call does a bounded amount of work and returns. (A page fault on caller storage can still suspend the calling task while the page is brought in.)
- **Identity is read by the SVC, never taken from the caller:** R7 on entry (the ASCB) → `ASCBASXB` → `ASXBSENV` → ACEE. No ASXB, no ACEE, or a block that is not an ACEE: the request is refused (fail closed).
- **The copy rule replaces P-4..P-6** (§5): caller data moves only with `MVCK`, which the hardware checks against the **caller's key** at each access. The caller's key comes from the caller's RB old PSW. The rule is **gated on E-6a and E-6b** (§10); if either fails, decision 3 is reopened, with no fallback.
- **Polled hand-off, no cross-memory POST** (§6). A request is a ticket: `SUBMIT` copies it into a slot of a fixed pool in **fetch-protected, key-0 CSA** and returns a ticket; the client polls with `RESULT` from its own task on its own timer; the server polls the pool on its own timer. Nothing in OSE posts an ECB in another address space, so there is no ECB lifetime problem to solve.
- **Slots** change state only by `CDS` on (state, slot generation, owner). Each state names who may write the slot's data, and every party that may free a slot uses the same `CDS`, so exactly one succeeds. Task-end cleanup never touches a slot that is still being claimed. Quota is computed from the pool, never stored. **Generations never repeat within an IPL**: a slot, ASID or registration whose counter would wrap is retired instead (§6.2).
- **UFSD stays behind the server** (§8): `OSED` is OSE's only UFSD client and keeps every UFSD token in its own private storage. It closes an address space's session when that address space ends. **Sessions open when `OSED` itself ends abnormally leak**: that window and three related ones (W-1..W-4) are **declared open** by the human's direction. UFSD is never restarted while `OSED` runs (site prerequisite S-6); `OSED` checks UFSD's identity before and after each call and ends on a change, but this detects a restart, it does not make a stale token safe (W-4).
- **A resource manager** in `IEAVTRML` (GC28-0628-3 pp. 64–65) frees slots at task and address-space end and marks the server's death.
- **Untrusted START is assumed** (§7). Registration needs the job-step task of an authorized step running as the RAKF user `OSED`, and only one instance, published atomically; the registration is live only while that address space is. Provenance is a **site prerequisite**.

## 2. SVC type, number, residency and installation (acceptance 1)

### 2.1 Type 3, no locks, unrestricted

| Property | Choice | Evidence | Confidence |
|---|---|---|---|
| Type | **3** (one load module in the link pack area, `IGC00nnn`) | types 3/4 are LPA-resident and found by NIP (p. 100); naming and conventions table (p. 101) | documented |
| Entry state | key 0, supervisor state, **enabled**, **no locks** | conventions table (p. 101); "If no locks are held or obtained … supervisor state, key zero, enabled mode" (p. 102) | documented |
| Entry registers | R3 CVT, R4 TCB, R5 SVRB, R6 entry point, R7 ASCB, R14 return | p. 102 | documented |
| Waiting | **no wait for the server and no timer**. The SVC issues no WAIT and no STIMER: a task has only one active time interval (GC28-0683-3, Timing services, p. 66), so a timer set by the SVC would interfere with the caller's own. A page fault on caller storage during a copy suspends the task until the page is in (next row); that is the only suspension | design | documented |
| Page faults | allowed (enabled, unlocked); this lets the copy touch pageable caller storage | p. 102 | documented |
| Recovery | **ESTAE** (no locks are held, so no FRR); the SVRB has the SCB | reference notes 6 and 8 and "If no locks are acquired … an ESTAE may be used" (p. 103) | documented |
| Authorization | **unrestricted** (`FC00`): unauthorized callers must reach it. `REGISTER` checks authorization itself (§7.3) | `FC01` restricts to authorized callers with S047 (p. 25) | documented |
| Reentrancy | reentrant and refreshable (pageable LPA) | reference notes 1–2 (pp. 101–102) | documented |

Type 4 is not needed: the routine is small (about 2–4 KB of code is expected; hypothesis until written).

### 2.2 Number: the pinned inventory

- The pinned Sysgen defines user SVCs 240–255 in `SVCTABLE` (`sysgen/jcl/sysgen01.jcl:647-664`): odd numbers type 3, even type 4, all `FC00` (unrestricted). 255 also takes the local lock. The comments mark 244 `AUTHORIZATION` and 248 `FSE`, the others `OPEN`. (documented)
- Modules: Sysgen link-edits `IEFBR14` placeholders for the user SVCs into `SYS2.LOCAL.LPALIB`, **except 244**, which is built from the assembled `SYSGO` (`sysgen/jcl/sysgen00.jcl:222-260`, 244 at lines 237–238). Sysgen copies the members into `SYS1.LPALIB` (`sysgen01.jcl:584-601`). (documented)
- Package use in the pinned trees: MVP's `SUPERGEN` issues **SVC 247** (`MVP@4c004a59:packages/SUPERGEN:2161,2173`). Three MVP packages carry an optional MODJFCB SVC number set to 0, unused (`ESPMAC:24859`, `PRINTALL:3760`, `SHOWDSCB:3975`). A bounded search of the pinned trees found **only the Sysgen placeholder** for 245. (observed, by search; this does not certify the LPA of an installed guest.)
- **Proposal: SVC 245** (`IGC0024E`, type 3, no lock, `FC00`). Alternatives with the same Sysgen attributes: 241, 243, 249, 251, 253 (not 247). The choice is the human's, at implementation approval.

### 2.3 Install-time checks (implementation card)

The SVC table cannot prove type 3 by itself: the entry has one combined flag, `SVCTP34` (p. 104). The installer therefore checks all of: (1) the Sysgen definition at the pin; (2) the SVC table entry for 245 on the target guest, through `CVTABEND` → SCVT → `SCVTSVCT` (`amodgen/CVT.macro:415-419`, `amodgen/IHASCVT.macro:88`): `SVCTP34` set, `SVCAPF` clear, no lock bits; (3) the member `IGC0024E` in the target `SYS1.LPALIB` is still the `IEFBR14` placeholder; (4) after the IPL with CLPA, the entry point for 245 is inside the installed module. A mismatch stops the installation.

### 2.4 Presence check by the client

On a system without OSE, SVC 245 is `IEFBR14`: R15 = 0 and nothing is stored. libose therefore **establishes presence once per task** with the local `WHOAMI` call (§6.3), with a reply buffer of at least 44 bytes (the `WHOAMI` reply size, §4), after clearing the 16-byte reply header and using a fresh nonzero correlation ID. A valid reply has R15 = 0, eye catcher `OSER`, version 1, the request's call and `corr`, and 16 ≤ R0 ≤ `rep_cap`. If R15 = 0 without a valid header, **OSE is not installed** (`ENOSYS`). Once presence is established, any later R15 = 0 without a valid header is a **protocol failure** (`EIO`), not absence (contract §3).

### 2.5 Installation: trusted installation only

- The module is installed as an SMP USERMOD (`++MOD(IGC0024E) DISTLIB(ALPALIB)`), the way RAK0001 installs SVC 244 (`rakf/USERMODS/RAK0001.jcl:1-20`), into `SYS1.LPALIB` (found at NIP, p. 100; authorized during NIP only, p. 25). It takes effect at the next **IPL with CLPA**.
- The resource manager module (§6.6) goes into `IEAVTRML` in `IGC0001C` in `SYS1.LPALIB` (pp. 64–65). The pinned stage 2 links IBM's `IEAVTRML` (`sysgen/jcl/stage2.jcl:2966-2974`); that proves nothing about the built guest, so the implementation card reads the installed entries before replacing anything.
- The server, its procedure, RAKF user and parmlib member are installed under the site prerequisites of §7.2.
- None of this is done by this card, and none of it is done to a shared guest.

## 3. Identity source (acceptance 2)

| Step | Field | Source | Confidence |
|---|---|---|---|
| Current ASCB | **R7 on entry** | GC28-0628-3 p. 102 | documented |
| Cross-check | `PSAAOLD` must equal R7 | `amodgen/IHAPSA.macro:195-197` | documented |
| ASCB check | `ASCBASCB` = `'ASCB'` | `amodgen/IHAASCB.macro:29` | documented |
| ASXB | `ASCBASXB` (nonzero) | `IHAASCB.macro:120` | documented |
| ACEE | `ASXBSENV` (ASXB+X'C8') | `amodgen/IHAASXB.macro:82` | documented; observed for batch (EXP-005, E-5) |
| ACEE check | `ACEEACEE` = `'ACEE'`; `ACEELEN` ≥ the fields used | `maclib/IHAACEE.macro:44, 47` | documented |
| User | `ACEEUSRL` (1–8), `ACEEUSRI` | `IHAACEE.macro:54-55` | documented |
| Group | `ACEEGRPN` | `IHAACEE.macro:58` | documented |
| RAKF-built | `ACEEFLG1` bit `ACEERACF` | `IHAACEE.macro:59, 70` | documented |
| ASID | `ASCBASID` | `IHAASCB.macro:47` | documented |

Rules:
1. The SVC reads these **at every call**, in key 0, from the system chain. Nothing in the request names a user, group or ASID (NEG-ID-01). ADR 0015 decision 5.1.
2. **Fail closed.** R7 ≠ `PSAAOLD`, a bad ASCB eye catcher, `ASCBASXB` = 0, `ASXBSENV` = 0, a bad ACEE eye catcher, a length too short, `ACEEUSRL` outside 1–8, or `ACEERACF` off: `EPERM`, and nothing reaches the server. This is the opposite of RAKF RACHECK's no-ACEE "allow" (UD-4).
3. **`ACEERACF` is not proof of an individual user.** RAKF sets it on every ACEE it builds, including default and started-task ACEEs (`rakf/SRCLIB/ICHSFR00.hlasm:593-623`). Whether a user ID is an individual, a started task or a default identity is a server policy question (an M3 permission card).
4. Identity is **per address space** (no TCB-level ACEE at the pin). This matches PM-C (ADR 0015).
5. **Stated limit (ADR 0011 decision 2):** any already-authorized caller, including every SVC 244 holder (UD-3), can change its own `ASXBSENV` or build an ACEE. OSE claims nothing against authorized code. The SVC serves authorized callers and stamps the `TESTAUTH` result, PSW state and key, so the claim boundary is visible.
6. **Depends on E-1 and E-2 / NEG-ID-02:** that the ACEE is in key 0 (E-1) and that a problem-state program cannot store into its own ACEE or ASXB (E-2). If either fails, the design is void and goes back to the human.

## 4. Request ABI (acceptance 3)

The full layout is the draft contract [ose-identity-svc.md](../interfaces/ose-identity-svc.md). The rules it follows (spec §3.2):

- **Fixed-width, big-endian fields, no padding**, every offset stated. One 48-byte descriptor for every call; each call states which fields it uses, and every field a call does not use must be 0.
- **Calls:** `SUBMIT` (queue a request, return a ticket), `RESULT` (non-blocking: collect the reply, or `EINPROGRESS`), `CANCEL`, and two local calls answered by the SVC alone, `WHOAMI` and `REGISTER`.
- **Registers:** R1 = descriptor address (the only input; R0 must be 0). Return: R15 = SVC result; R0 = the ticket after `SUBMIT`, the reply bytes written after `RESULT`/`WHOAMI`/`REGISTER`, the **required reply size** after `EMSGSIZE`, otherwise 0. Other registers unchanged.
- **Entry state is saved first.** The SVC's first instructions save the entry R0 and R1 (and the linkage registers R3–R7, R14) in its own work area, before any macro or service runs. `TESTAUTH` in its SVC 119 form loads R1 and writes R0 before issuing the SVC (`maclib/TESTAUTH.macro:18, 28, 64`), so it may run only after that save; R1 is reloaded from the saved copy before return. The R0-must-be-0 check uses the saved value.
- **Caller addresses** are exactly three: the descriptor address (R1), `req_addr` and `rep_addr`. All three are used only by the SVC under the caller's key (§5) and never reach the server. They are distinct from the internal addresses the trusted pieces use (slots, anchor, generation table, ASCB, TCB), which no caller supplies or names. A **ticket** is not an address: it is a slot index and slot generation, and every use is checked against the slot's owner (§6.2).
- **Ranges:** a range (address, length) is accepted when length = 0, or when `address + length` does not wrap and `address + length` ≤ X'01000000' (end-exclusive). Otherwise `EINVAL`, before any data of that range moves. The descriptor's own range is checked before the descriptor is read; the request and reply ranges can only be checked after it has been read.
- **Maximums:** request ≤ 4096 bytes; reply buffer 16–4112 bytes (16-byte header + up to 4096 payload).
- **Reply size per call.** Each call that writes a reply checks `rep_cap` against the size it would write **before any state change**: `WHOAMI` 44 bytes (16 + 28), `REGISTER` 24 (16 + 8), `RESULT` 16 + the stored reply length. Too small: R15 = `EMSGSIZE`, R0 = the required size, nothing written. For `REGISTER` this check comes before the claiming `CDS`, so a short buffer never claims or publishes anything; for `RESULT` the slot stays DONE.
- **Version:** 1. An unknown version, call, operation, flag bit, nonzero reserved or unused field: `EINVAL` (NEG-MR-03).

## 5. Copy boundary: the rule that replaces P-4..P-6 (acceptance 4)

### 5.1 Why P-4..P-6 were open

The threat model's candidate (P-4: `LRA` + `ISK` per 2 KB block; P-5: `PGFIX`; P-6: copy once) failed on residency: "PGFIX does not prevent pages from being paged out when an entire virtual address space is swapped out … the user of PGFIX cannot assume a constant real address mapping" (GC28-0628-3 p. 84 and p. 182; EXP-008 P8-3). Any rule that checks a key first and copies later has a window in which the page can change frame and key.

### 5.2 The rule: the hardware checks the caller's key at each access

IBM's integrity guidance: "system-key routines always verify that the entire area to be stored into, or fetched from, is accessible … The primary validation technique is the generally established MVS convention that system-key routines obtain the protection key of the user before accessing the user-specified area" (GC28-0628-3 pp. 42–43; documented).

**Invariants** (each is a review item for the implementation card):

- **I-1 Same address space, same translation.** Every access to a caller address is made with DAT on, in the caller's address space, under the caller's TCB. The SVC issues no instruction or service that changes address space or translation mode, and never uses a real address for caller data. That a type 3 SVC runs in the issuer's address space with the issuer's translation is the MVS design, but p. 100 states only LPA residency and entry state; it does not by itself establish the translation. **E-6b verifies it on the real entry path** (§10). (hypothesis until E-6b)
- **I-2 Caller key from the system, never from the request.** Bits 0–3 of byte 1 of the PSW saved in the RB that precedes the SVRB: R5 = SVRB (p. 102), `RBLINK`, `RBOPSW+1` (`amodgen/IKJRB.macro:198-207`). This is `MODESET KEYADDR=RBT234` (pp. 173–174; `maclib/MODESET.macro:173-181`). (documented)
- **I-3 The descriptor first, then only its copy.** The SVC range-checks R1/48, copies the descriptor in with `MVCK`, and from then on uses only the copied fields.
- **I-4 Exactly the caller's access rights.** Copy-in sources are fetched under the caller's key; copy-out destinations are stored under the caller's key. Nothing else touches caller storage.
- **I-5 Key 0 on every exit**, including faults (C-8).

The copy steps:

- **C-1 Caller key** read once at entry by I-2.
- **C-2 Copy in** (caller → key-0 storage): PSW key 0, `MVCK` with **source key = the caller's key** in R3. At the Hercules pin `MVCK` passes the R3 key to the ordinary virtual-fetch protection path and uses the PSW key for the store (`control.c:2790-2845`; checks in `vstore.h:1148-1251`, `inline.h:630-673, 734-779`). At most 256 bytes per instruction; the SVC loops. (documented from source)
- **C-3 Copy out** (slot → caller, in `RESULT`, `WHOAMI`, `REGISTER`): `SPKA` to the **caller's key**, then `MVCK` with **source key 0**. While the PSW key is the caller's, the SVC stores into nothing but the caller's buffer: counters and addresses are in registers. The payload is written first and the 16-byte header **last**, in one `MVCK`. Then `SPKA` back to key 0.
- **C-4 Each access is checked when it happens.** A protection exception (0C4) is taken at the instruction; a page fault is resolved and the instruction retried, with the key check repeated on the frame actually used. No time between check and use; no page fixing. (documented: architecture; Hercules source)
- **C-5 Fetch rights are exactly the caller's own:** storage of the caller's key, and any mapped storage that is not fetch-protected, of any key — what the caller could read itself (review R07-2). A fetch-protected block of another key fails. S/370 at this pin has no fetch- or storage-protection override (`feat390.h:120,161` define them for ESA/390 only). (documented)
- **C-6 Store rights are exactly the caller's own:** only into storage of the caller's key. For a key-0 caller (authorized, §3 rule 5) the storage key never refuses, but **protection that does not depend on the key still applies** (low-address protection, `inline.h:734-779`). (documented)
- **C-7 Copy once** (old P-6): the request is copied once into a fetch-protected key-0 slot; the SVC's checks and the server read only that copy.
- **C-8 Faults and recovery** (old P-7): the SVC's ESTAE catches the 0C4 (or 0C5). ESTAE exits created under keys 0–7 receive control in key 0 (p. 63); the retry routine still sets key 0 explicitly first. It then undoes the call's own step by §6.2 and returns R15 = `EFAULT`, R0 = 0. (documented: p. 103, p. 63)
- **C-9 Partial copies.** A copy-in fault publishes nothing (the slot is still CLAIMED and is freed). A copy-out fault **may have changed bytes** of the caller's reply buffer although no usable reply was written; when R15 ≠ 0 the buffer is undefined, and because the header is written last, a prefix never carries a valid header. After a `RESULT` copy-out fault the slot stays DONE, so the client can retry with a good buffer or `CANCEL`.
- **Old P-1** stays as §4's range rule. **Old P-2/P-3** are dropped as a safety requirement by C-5.

Status: **P-4..P-6 are resolved in the design by I-1..I-5 and C-1..C-9**, on documented evidence. Not observed: `MVCK` on the guest, the key source and the translation on the real type 3 entry path. Both are E-6 (§10), which is a gate: **if E-6a or E-6b fails, stop and reopen ADR 0016 decision 3**. Nothing falls back.

### 5.3 Without `MVCK`: no safe fallback is claimed

At the pin `MVCK` is built into the S/370 table (`feat370.h:35`, `opcode.c:3872`) with no run-time facility check. A two-step copy through caller-key staging storage (subpool 229, p. 82) was considered; whether an unauthorized task can free or change it while the SVC uses it is open. **No safety claim is made for it, and it is not part of this design.**

## 6. Hand-off to the server, ownership, cancellation, recovery (acceptance 5, 6)

### 6.1 Why polling (human direction 2026-12-17)

Cross-memory POST schedules an SRB in the target address space and reports failure later through an ERRET routine in SRB mode; an ECB that may still be posted can only be retired with `SPOST`, which runs in the target address space after new posts are stopped (GC28-0628-3 p. 31, p. 258). Review r4 (R17-9) showed that reading a completion bit is no substitute, and no pinned source gives a quiescence rule for an ECB shared between address spaces. **OSE therefore uses no cross-memory POST and no shared ECB.** Every party that waits does so in its own task, on its own timer, and then reads state from CSA:
- **The SVC never waits** (§2.1).
- **The client** (libose, problem state) calls `RESULT` right after `SUBMIT`, then in slices with `STIMER WAIT` on its own task (proposal: 10 ms for the first 100 ms, then 50 ms). This is the same kind of timed wait UFSD's router uses (`src/ufsd#ssi.c:237-275`). libose must own the task's timer while it waits (one interval per task, GC28-0683-3 p. 66); that is a client-library constraint for the libose card, not a security property.
- **The server** scans the pool, and when it finds nothing waits with `STIMER WAIT` (proposal: 10 ms while requests arrive, 100 ms after 1 s idle).
- **Cost:** latency of up to one slice per request and some idle CPU. Hypothesis until measured at implementation (O-7).

### 6.2 Shared structures and slot states (all key 0, CSA)

- **Anchor** (subpool 241, key 0, not fetch-protected: it holds no user data and no token), through `SSCTSUSE` of the subsystem entry `OSE1` (`maclib/IEFJSCVT.macro:29`), defined by the trusted installation in `IEFSSNxx`. Created once, never freed. Holds: eye catcher, layout version, the **registration doubleword** and record (§6.4), the pool address, the generation table, counters.
- **Slot pool** (subpool **231**: CSA, key 0, **fetch-protected**; p. 82), allocated once and never freed. N slots (proposal 32), each a slot doubleword, a stamp area and a 4 KB data area. Fetch protection keeps requests and replies unreadable to unauthorized programs.
- **Generation table** (in the anchor): one doubleword per ASID (32 on the probed image, EXP-002): ASCB address (4), OSE address-space generation (2), flags (2). The SVC, on a call from an address space whose ASCB differs from the entry, CDSes it to (R7, generation + 1). The resource manager, at memory termination, CDSes it to (0, generation + 1). A reused ASID or ASCB address therefore always gets a new generation. **No wrap:** an update that would take the generation from X'FFFF' to 0 instead sets the flag RETIRED; every later call from that ASID gets R15 `EAGAIN` until the next IPL (a retired ASID is never served again, so its generations never repeat). This takes 65,535 address spaces on one ASID within one IPL.

**Slot doubleword:** word 1 = state (1 byte) and slot generation (3 bytes, incremented on every transition to FREE); word 2 = owner ASID (2) and owner address-space generation (2). Every change is one `CDS` comparing the whole doubleword, so a party whose view is stale (the slot was freed and reused, or the owner's address space was replaced) fails and does nothing. **No wrap:** a transition to FREE that would take the slot generation from X'FFFFFF' to 0 goes to RETIRED instead; a retired slot is never claimed again before the next IPL, and the pool shrinks by one (16,777,215 uses of one slot). So within an IPL a (slot, generation) pair, and therefore a ticket, names one request only.

`CDS` is serializing and atomic on its doubleword (S/370 architecture; at the Hercules pin `general1.c:2384-2422`: serialization before and after, the compare and store under the main-storage lock). The ordering arguments below rely only on that. **Every read of a slot, registration or generation doubleword is itself a `CDS`** whose comparand and replacement are equal: it either stores the unchanged value or loads the current one, so the two words are always seen together. A plain two-word load is not assumed to be atomic.

**What binds a ticket.** A **ticket** is (slot index, slot generation). Every use compares word 2 with the caller's ASID and current address-space generation: this was intended as the **security boundary**, and both values never repeat within an IPL **while memory-end cleanup succeeds**. It is not a complete boundary: see L-1 (failed cleanup) and L-2 (an initiator runs jobs of different users under one generation) in §13. The SVC also compares the stamped TCB with the caller's TCB and the `corr` with the stamped one. Those two checks only keep the tasks of one address space from collecting each other's replies by mistake: a TCB address can be reused by a later task in the same address space and `corr` is the caller's own value, so they are **not** a security property. All tasks of one address space have the same identity (§3 rule 4).

| State | May write slot data | Entered by | Leaves to (party) |
|---|---|---|---|
| FREE | nobody | see "Leaves to" | CLAIMED (SVC `SUBMIT`; word 2 set by the same CDS) |
| CLAIMED | the owner's `SUBMIT` | SVC | QUEUED (`SUBMIT`); FREE (`SUBMIT` on an error or over quota; its ESTAE; the resource manager's **memory-end** pass only) |
| QUEUED | nobody (the stamp is immutable until the next FREE) | `SUBMIT`, after the data and stamp are complete | TAKEN (server); FREE (owner `CANCEL`; owner `RESULT` if the stamped server generation is no longer live; resource manager) |
| TAKEN | the server (data area only) | server | DONE (server, after writing the reply); ORPHAN (owner `CANCEL`; resource manager while the server is live); FREE (owner `RESULT` or resource manager, **only if the stamped server generation is no longer live**) |
| ORPHAN | the server (data area only) | from TAKEN | FREE (server; or, if its generation is no longer live: the party that made it ORPHAN, the server-death pass, or the next `REGISTER`, by the orphan rule below) |
| RETIRED | nobody | instead of FREE at generation wrap | nothing before the next IPL |
| DONE | nobody | server | FREE (owner `RESULT` after copy-out; owner `CANCEL`; resource manager) |

Rules:
- **Ownership before mutation.** Slot data and the stamp are written only by the holder named in the table, and only after its `CDS` into that state succeeded. The resource manager and the server-death pass write **nothing but slot doublewords**. Results that need no data (server gone) are expressed by the state and the stamped server generation, not by a flag written into the slot.
- **"Server generation no longer live"** means the registration doubleword does not show LIVE with that generation (§6.4). It becomes true only after the resource manager has seen the server's task or address space end, so the server can no longer write the slot.
- **Exactly once.** For each state every party that may free the slot uses the `CDS` on the full doubleword; exactly one succeeds.
- **The stamp is part of the state it is published with.** The owner writes the stamp (including its TCB) while it holds CLAIMED, and only the `CDS` CLAIMED→QUEUED publishes it. From QUEUED until the next FREE nobody writes the stamp (the server writes only the data area). A party that acts on the stamp reads the doubleword first, then the stamp, then `CDS`es on the doubleword it read: if the slot was freed and claimed again in between, the slot generation differs and the `CDS` fails, whatever the stamp showed.
- **Task end never touches CLAIMED** (R17-14). A CLAIMED slot is freed only by: the claiming `SUBMIT` itself (error, over quota); its ESTAE, which `CDS`es exactly the doubleword its `SUBMIT` set (the ESTAE runs for an ABEND at any point of `SUBMIT`, including before the stamp is complete; `TERM=YES` also covers cancel, p. 64); or the memory-end pass, matched by word 2. A task that ends **without** its ESTAE running (a case p. 64 excludes from `TERM=YES`, or a failure inside the ESTAE) while its address space continues **leaves the slot CLAIMED until the address space ends**. That leak is bounded by the quota Q and charged to the same address space: at worst that address space gets `EAGAIN` until it ends. No other address space is affected. Declared, not cleaned (NEG-SVC-09(f)).
- **Orphan rule** (R17-15). Whoever moves a slot TAKEN→ORPHAN (owner `CANCEL`, task-end pass) then **re-reads the registration doubleword**. If it no longer shows generation G live (§6.4), that party `CDS`es ORPHAN→FREE itself. The server-death pass and `REGISTER` do the same `CDS`, so exactly one wins. Why no ORPHAN can be stranded: the death pass `CDS`es LIVE→DYING before it scans. If the orphaning `CDS` comes before the scan reaches the slot, the scan frees it. If it comes after, it also comes after DYING, so the orphaning party's re-read sees G not live and frees it. `CDS` serialization orders the two.
- **Quota (T-7), computed, never stored.** `SUBMIT` first claims, then counts the pool's slots whose word 2 is its own (ASID, generation) and whose state is not FREE. If the count exceeds Q (proposal 4), it frees its own claim and returns `EAGAIN`. Two racing tasks may both back off; neither can keep more than Q. Nothing is debited or released, so nothing can leak.
- **Generation bounds are enforced, not assumed.** Slot generations, address-space generations and server generations (§6.4) never wrap within an IPL; each is retired at its limit. A suspended actor, however long it is suspended, therefore cannot see a repeated doubleword: its `CDS` fails. The cost is that a retired slot, ASID or registration stays out of service until the next IPL, and that is fail-closed.

### 6.3 The calls, step by step

Every call: save the entry registers (§4); establish the ESTAE (`TERM=YES`, p. 64); read the caller key and state (C-1); `TESTAUTH FCTN=1` (§7.3); identity (§3, `EPERM`); range-check and copy the 48-byte descriptor (I-3); check its fields (`EINVAL`); update the caller's generation entry if its ASCB differs (§6.2; a RETIRED entry → `EAGAIN`).

- **`WHOAMI`** (local): `rep_cap` < 44 → `EMSGSIZE` (§4). Otherwise copy out the identity stamp (C-3). No server, no slot.
- **`REGISTER`** (local): §6.4.
- **`SUBMIT`:** server generation G not live (§6.4) → `ENOSYS`. Claim a FREE slot (`EAGAIN` if none), count the quota (§6.2). Copy the payload in (C-2; `EFAULT` → free the claim). Write the stamp: identity, ASID, ASCB, generation, TCB, key, state, authorized flag, `op`, `corr`, server generation G, slot sequence. Validate the copied request (C-7). `CDS` CLAIMED→QUEUED. Return R15 = 0, R0 = ticket.
- **`RESULT`** (non-blocking): check the ticket (§6.2; mismatch → `EINVAL`) and that `corr` equals the stamped one. Then by state:
  - QUEUED or TAKEN with G live: R15 = `EINPROGRESS`; the slot is unchanged.
  - DONE: if `rep_cap` < 16 + the reply length, R15 = `EMSGSIZE`, nothing written, the slot stays DONE. Otherwise copy out (C-3; `EFAULT` leaves the slot DONE), then `CDS` DONE→FREE, R15 = 0, R0 = bytes. The status codes of this step are returned after the release, unchanged.
  - QUEUED with G not live: `CDS` →FREE, R15 = `ENOSYS` (never reached a server).
  - TAKEN with G not live: `CDS` →FREE, R15 = `EIO` (the server ended; the operation may have taken effect).
- **`CANCEL`:** check the ticket and `corr`. QUEUED or DONE → FREE; TAKEN with G live → ORPHAN (the operation may still take effect), then the orphan rule (§6.2); TAKEN with G not live → FREE. R15 = 0. A slot is CLAIMED only inside its owner's own `SUBMIT`, before a ticket exists, so `CANCEL` never meets CLAIMED.

The server, on each scan: frees its ORPHAN slots; takes QUEUED slots stamped with its generation in slot-sequence order (`CDS` QUEUED→TAKEN); processes; writes the reply into the data area; `CDS` TAKEN→DONE. If that `CDS` fails because the owner moved it to ORPHAN, it frees the slot instead.

### 6.4 Registration doubleword and the server's end

**Registration doubleword** (anchor): word 1 = state (1 byte: NONE, CLAIMING, LIVE, DYING, RETIRED) and server generation (3 bytes); word 2 = the claimant's ASID (2) and its **address-space generation** (2). The **registration record** beside it (server ASCB, job-step TCB) is written only by the holder of CLAIMING, before LIVE is published, and is not changed while the state is LIVE.

**"Generation G is live"** means all of: (1) the doubleword shows (LIVE, G); (2) the generation-table entry for the ASID in word 2 still holds the address-space generation in word 2; (3) the ASVT entry for that ASID (`CVTASVT` → `ASVTENTY`, `amodgen/CVT.macro:908`, `amodgen/IHAASVT.macro:37, 44`) is not marked available (`ASVTAVAL`) and points to the recorded server ASCB. (1) is read atomically (§6.2); (2) and (3) are independent of whether any OSE clean-up ran, so a server whose address space ended is seen as not live even if the resource manager failed before it could publish DYING. The server's address-space generation never repeats (§6.2), so a new address space on the same ASID cannot pass (2).

**The server is bound to its job-step task and its address space.** `REGISTER` is accepted only from the **job-step task** of the step: the caller's TCB (R4 on entry) equals its own `TCBJSTCB` (`amodgen/IKJTCB.macro:427`). `OSED` is a one-step procedure that attaches no task that touches the pool (S-3). The recorded TCB is therefore the one whose end the resource manager watches, and when it ends the step ends and the address space goes with it.

`REGISTER`, after the checks of §7.3 and the reply-size check (`rep_cap` ≥ 24, §4; nothing is claimed otherwise):
1. **Take over a dead registration.** If the state is DYING, LIVE failing condition (2) or (3), or CLAIMING failing condition (2) (the record of a CLAIMING holder may be incomplete, so (3) is not used for it), run the server-death pass below for G (step 1 of the pass moves LIVE or CLAIMING to DYING; it is idempotent), then continue. If G = X'FFFFFF', `CDS` the doubleword to RETIRED and reply `EAGAIN`: no server can register again before the next IPL (16,777,215 registrations).
2. `CDS` (NONE, G) → (CLAIMING, G + 1, own ASID, own address-space generation). Fails → `EAGAIN` reply (another candidate holds CLAIMING or a live server is LIVE).
3. Write the record: own ASCB, own job-step TCB.
4. Copy out the reply (C-3: generation G + 1, pool size). If it faults, `CDS` CLAIMING → (NONE, G + 1) and return `EFAULT`.
5. `CDS` CLAIMING → (LIVE, G + 1). Return R15 = 0.
Failure cases (NEG-SVC-10/11): **before step 2** nothing has changed. **Between 2 and 5** the ESTAE `CDS`es CLAIMING back to NONE; if the ESTAE does not run, the CLAIMING doubleword fails condition (2) once the memory-end pass has run, and the next `REGISTER` takes it over by step 1. If the resource manager also failed before its first `CDS`, the registration stays CLAIMING until the next IPL: no server, every `SUBMIT` gets `ENOSYS`. That is fail-closed and declared (two independent failures). **After step 5**, before its SVC returns, it is the server's end, below. So the published LIVE binding is always the winner's own, complete record (NEG-SVC-11(e)).

**The server's end** is detected three ways, and any one is enough: the resource manager's task-end pass for the recorded job-step TCB in the ASID of word 2; its memory-end pass for that ASID; and, if both failed, any reader's liveness check (conditions 2–3), which makes `SUBMIT` return `ENOSYS` and lets the next `REGISTER` take over. The **server-death pass** for generation G:
1. `CDS` (LIVE or CLAIMING, G) → (DYING, G). From now on G is not live: `SUBMIT` returns `ENOSYS`, owners collect their QUEUED and TAKEN slots of G with `ENOSYS`/`EIO` (§6.3), and the resource manager frees those of ended owners.
2. `CDS` every ORPHAN slot stamped G → FREE.
3. `CDS` (DYING, G) → (NONE, G).
If the pass fails part way (the resource manager's own ESTAE, return code 4, p. 65), the state stays DYING and the next `REGISTER` repeats the pass. If it fails **before step 1**, the doubleword still shows LIVE, but G is not live by conditions (2)–(3) once the server's address space has ended, so clients see `ENOSYS`/`EIO` and the next `REGISTER` runs the whole pass. Clients never depend on the pass to learn their result. ORPHAN slots of G that are published after the pass's scan are freed by the orphan rule (§6.2).

### 6.5 Timeout and cancellation

- **No timeout in the SVC or the server in version 1.** libose may stop polling (its own time limit, an attention, or the program's choice) and `CANCEL`. A request already TAKEN may still take effect, as with `EINTR` after an operation that may have happened. Open item O-3 decides whether libose has a default limit.
- **The client task ends** without collecting: the resource manager's task-end pass looks only at QUEUED, TAKEN and DONE slots whose word 2 is the task's (ASID, generation) and whose stamped TCB is the ending task (read after the doubleword, §6.2). It frees QUEUED and DONE, moves TAKEN to ORPHAN while G is live (then the orphan rule), and frees TAKEN whose G is not live. It **never touches CLAIMED** (§6.2). The memory-end pass does the same for every slot whose word 2 is that (ASID, generation), including CLAIMED.

### 6.6 Recovery and the resource manager

- **SVC:** one ESTAE for the whole routine (no locks; p. 103). A copy fault → `EFAULT`, the call's own step undone (§6.2, C-8), key 0 restored. Any other error → the call's own step undone, then percolate. The SVC holds no lock and never leaves a slot in a state owned by nobody.
- **Server:** per-request ESTAE; a failure in one request completes that slot DONE with reply `result` `EIO` (R15 = 0), and the server continues.
- **Resource manager** in `IEAVTRML` (three installation entries; pp. 64–65; installed entries read before use, §2.5). Interface `IHARMPL` (`maclib/IHARMPL.macro:37-67`): `RMPLTERM`, `RMPLASID`, `RMPLASCB`, `RMPLTCBA`. Key 0, supervisor state, no locks; for memory termination in the master scheduler's address space with only common storage accessible (pp. 64–65). Its own ESTAE (p. 64); return code 4 on a failed clean-up (p. 65). Its passes:
  - **task end** of a client task: §6.5;
  - **memory end** of a client: first the generation entry → (0, generation + 1) (or RETIRED, §6.2), then §6.5 for every slot of that (ASID, old generation). The server sees the change on its next scan and closes that address space's UFSD session (§8);
  - **end of the server**: the server-death pass (§6.4).
  Every pass consists of `CDS` steps that are correct to repeat, so a pass interrupted by its own failure can run again. In the memory-end pass the generation-table `CDS` comes **first**, so that every reader's liveness test sees the address space as ended as early as possible; if the resource manager is never invoked or fails before it, the ASVT test (§6.4 condition 3) still sees it.

## 7. Untrusted START and registration (acceptance 5a; UD-5, T-13)

### 7.1 What the design assumes

**Anyone can START any procedure.** A started procedure runs as STC/STCGROUP unless the site maps it (`sysgen/profiles.conf:6, 38`; EXP-007 observed one hostile START). STCGROUP has SVC 244 READ and `DATASET * ALTER`, so such an address space can authorize itself (SVC 244 sets `JSCBAUTH`, `rakf/USERMODS/RAK0001.jcl:106-108`) and do anything; **OSE claims nothing against it** (§3 rule 5). The claimed boundary is: unprivileged code that has no path to an authorized step. M3's multi-user claim holds only where the site closes such paths (S-5 and A-1..A-10).

### 7.2 Site prerequisites (part of the M3 claim)

- **S-1 RAKF user `OSED`** and a dedicated group `OSEDGRP`, used only for the server. RAKF chooses a started task's user by **procedure name**, falling back to STC/STCGROUP (`rakf/SRCLIB/ICHSFR00.hlasm:565-595`; `mvslovers.py:1554-1557,1604` `STC_USERS`; RAKF `README.md:644-646`). The group has only the grants the server needs: not SVC 244 (OSED is APF-authorized from its library); UPDATE on its UFSD mount points as later cards require. The configured credential is blank; that blocks ordinary password logon only as far as the pinned authentication path and the site's controls go.
- **S-2 Procedure provenance.** The member `OSED` exists only in the trusted procedure library, and no library earlier in the started-task procedure concatenation is writable by untrusted users.
- **S-3 Program provenance.** The server program is loaded from an APF-authorized library that only the trusted installation can update; the procedure names that library and no other. This **APF load is a trusted installation invariant**: no run-time check can prove it (§7.3). The procedure has **one step**, and the program does all pool and UFSD work in its job-step task (§6.4).
- **S-4 Configuration provenance.** The server's configuration member (`SYS1.PARMLIB(OSEDPRM)`, proposal) and its data sets are writable only by the trusted installation and, where needed, `OSEDGRP`. STCGROUP's `DATASET * ALTER` must not reach them.
- **S-5 Alternate START paths.** The site controls who can issue START and which procedures, initiators or console automation can run programs as STC/STCGROUP. This applies to **every OSE procedure**, the server and any future launcher.
- **S-6 No UFSD restart under `OSED`** (human direction 2026-12-18, option a). UFSD is not stopped, cancelled or restarted while `OSED` runs. The operating order is: start UFSD, then `OSED`; stop `OSED` (`P OSED`, which closes its sessions), then UFSD. Console automation and operators that can stop UFSD are bound by the same rule. An unplanned UFSD end (ABEND) while `OSED` runs breaks S-6; `OSED` then ends (§8), and W-4 applies.

### 7.3 Registration

`REGISTER` is a **local SVC call** (§6.4); it needs no server and no slot. It succeeds only when all hold:
1. The caller is the **job-step task** of its step (R4 = its `TCBJSTCB`, §6.4); otherwise `EPERM`.
2. `TESTAUTH FCTN=1` reports the step authorized (pp. 271–272; `maclib/TESTAUTH.macro:2,40-64`, SVC 119 form). This tests `JSCBAUTH`, which **SVC 244 can also set**: it proves step authorization, not provenance (S-2, S-3).
3. The caller's ACEE user is `OSED` and its group `OSEDGRP` (§3). By S-1 and S-2 only the trusted procedure runs as that user.
4. The `CDS` of §6.4 step 2 wins.
Refusals are replies with R15 = 0: `result` `EPERM` (conditions 1–3) or `EAGAIN` (condition 4). The duplicate server ends.

**A hostile START of the real `OSED`** while one runs gets `EAGAIN` and ends; while none runs it starts the real server from the trusted library, which is no gain. **A hostile START of another procedure** runs as STC and fails condition 2.

### 7.4 No start parameter, no operator intent

- The server takes nothing from `PARM` or the START command; it reads its configuration from the fixed member of S-4. No OSE procedure is parameterized, now or later (the launcher included).
- **"I was started" is never evidence of operator intent.** The server does nothing at start beyond registering and serving; it acts on no START or MODIFY as an operator request in version 1.
- **Against the pool:** an unprivileged caller is limited to Q slots and N in total; it cannot read slots (fetch-protected) or forge the stamp. A storm of calls from one user exhausts at most its quota plus pool contention (`EAGAIN` for others: O-4).

## 8. Relation to UFSD (acceptance 7)

**Kept behind the server, wrapped, not replaced or duplicated** (spec §3.2).

- `OSED` is an authorized UFSD client through libufs (`ufsd-observed.md` §1, §4; UFSD audit §§1, 2, 4). Unprivileged OSE programs never reach UFSD (no SVC 244, NEG-ID-03) and never see a UFSD token.
- **Tokens stay in `OSED`'s private storage.** There is no token table in CSA and no token is ever written to a slot.
- **One UFSD session per (ASID, address-space generation, user, group)**, opened on that address space's first file request, owner set with `SETUSER` from the stamp (M-1 is no longer client-asserted). On every request the server compares the stamp with the session's four keys; any difference closes the old session before a new one is opened.
- **Client end:** on every scan the server compares the (ASID, generation) of **each session it opened itself** with the generation table; when the entry has changed (memory termination, §6.6), it closes that session. This needs no notice slot and no journal. A new `OSED` instance holds no token of an earlier one, so it cannot find or close the earlier instance's sessions: those are W-1. Client-end cleanup is claimed only for sessions opened by the instance that is running.
- UFSD's own cleanup is not relied on: sessions survive a client ABEND (**U-5.5, confirmed on the guest by OSE-006**) and PRUNE trusts the ASID of a long-lived initiator (**U-5.6, supported by OSE-006, not measured**).
- `OSED` passes UFSD only its own key-0 buffers (U-2.3 stays inside server storage). UFSD posts its client's ECB with `ASCB=` (`ufsd#que.c:288`); the client is `OSED`, so that cross-memory POST stays inside trusted code and is UFSD's existing behaviour.

**Declared open (human direction 2026-12-17).** These windows have no supported cleanup with the pinned UFSD API. OSE does not claim session cleanup for them, and does not try to close them by replaying tokens:
- **W-1 `OSED` ends abnormally with sessions open.** Its tokens were private; the sessions leak. They are cleared only by UFSD's operator `PRUNE` (subject to U-5.6) or a UFSD restart. A normal `OSED` stop closes all its sessions first.
- **W-2 `OSED` ends inside a UFSD open**, after UFSD has made the session active and before the token is returned (`ufsd#ses.c:204-246`). Same effect as W-1.
- **W-3 No replay.** UFSD finds an active session by token alone, with no ASID binding (`ufsd#ses.c:145-158`). The token is (slot + 1, 16-bit serial) (`ufsd#ses.c:204-206`), and the serial lives in `UFSD_STC`, which `main()` zeroes at every start (`ufsd.c:320`; `include/ufsd.h:239`). **So the first session of every UFSD run gets the same token, X'00010001'**, and later ones repeat in the same order (observed by reading the source at the pin). A token recorded by one `OSED` instance and used by another, or used across a UFSD restart, can reach a different session. OSE never stores tokens outside `OSED` and never replays them.
- **W-4 UFSD restarts while `OSED` runs** (review r5, R17-16). After a restart `OSED`'s tokens name sessions of the new UFSD, possibly of other clients (W-3); a call with such a token is accepted by the pinned lookup and **can succeed**. Detecting a failure afterwards is therefore too late, and **no rule in this design makes a stale token safe**. What the design does (human direction 2026-12-18, option a):
  - **Prevention by operation:** S-6. This is the protection the M3 claim relies on.
  - **Detection, not protection:** at start `OSED` records UFSD's identity: the anchor's `server_ascb` (`ufsd.c:425`), that ASCB's ASID, and OSE's address-space generation for that ASID. Before **and** after every UFSD call it compares them (and the anchor's eye catcher and active flag) with the recorded values; it also treats a UFSD bad-session return code as a change. On any difference `OSED` stops taking `FILE` requests, never uses any of its tokens again, and ends (W-1 applies to its sessions). The anchor address alone is not evidence, because UFSD reuses its CSA storage (`ufsd#csa.c:64-68`). The after-check can only report that a restart happened during the call; the call may already have acted on another session. That residual is the open window.
  - **Closing it** needs UFSD to reject tokens from an earlier run. The proposed change (an instance epoch in the session ABI) is in [`upstream/ufsd/MANIFEST.md`](../../upstream/ufsd/MANIFEST.md) (option b): not written as a patch, not offered, and not consumed without a pin change and the human's approval (ADR-0004 decisions 3, 7).

**Effect on acceptance 7:** UFSD is kept and wrapped, and the client-end session cleanup is designed for the running instance's sessions. Cleanup after an `OSED` crash or a UFSD restart is **not claimed**; the M3 claim must state that such sessions remain until operator action, and must state S-6 and W-4. Closing W-1..W-4 would need UFSD changes (W-4: the upstream proposal above).

- **What stays UFSD's problem:** no read-permission check (U-4) and no permission bits beyond mount `OWNER`. Multi-user confidentiality needs OSE's own permission check in `OSED` (an M3 card), and holds only where the site closes A-1..A-8. G-6 and G-15 remain open defects to fix before any multi-user milestone.
- **Evidence against replacing the transport:** the SVC gives what UFSD's router lacks (identity, validation, ASID binding); a new file service would duplicate UFSD's storage engine without evidence of need.

## 9. Negative tests (acceptance 8)

Designs are in `tests/security/PLAN.md` as **NEG-SVC-01..14** (design only; each needs human approval and a disposable leased image). They separate a valid `WHOAMI` from forged reserved fields and from identity-like payload; a rejected range from a copy-in fault and from a copy-out fault; every reachable slot state under `CANCEL`, task end and address-space end, and under the server's death; the task-end/reclaim interleaving (a slot freed and claimed again by another task of the same address space while the first task's task-end pass runs); an orphan published while the server-death pass runs; a death pass that fails before and after its first `CDS`; forged and foreign tickets; local reply buffers that are too small; the registration race (checking the winner's whole binding and that it serves requests), a `REGISTER` copy-out fault, a registering task that ends and a `REGISTER` from a task that is not the job-step task; placeholder presence vs protocol failure; and the declared UFSD windows, with S-6 respected and deliberately broken (recorded, not passed).

## 10. Experiments required before an implementation card (each needs its own human approval and a disposable leased image)

| ID | What | Why | Kind |
|---|---|---|---|
| E-1 | The TSO session's ACEE and its storage key (identity audit E-1; `LRA` + `ISK` in a test-only authorized helper, as evidence only) | §3 rule 6 | read-only probe (authorized helper) |
| E-2 / NEG-ID-02 | A problem-state program tries to store into its own ACEE and ASXB | §3 rule 6 | **negative security test** |
| E-6a (helper) | A test-only authorized program runs `MVCK` in supervisor state, key 0, on the guest. (a) For the same addresses, a problem-state key-8 fetch and an `MVCK` fetch with source key 8 give the same result: own key-8 storage moves; non-fetch-protected key-0 storage (the CVT) moves; a fetch-protected key-0 block (subpool 231) gives 0C4. (b) PSW key 8, source key 0: a store into key-8 storage moves, into key-0 storage gives 0C4. (c) A move crossing a 2 KB block boundary into a block of another key: the fault is taken; what was stored is recorded. (d) Paging: just before the move, `LRA` on the source page returns **cc 2 (page-table entry invalid)** for a page the helper obtained and touched earlier, so it is mapped but not resident (`control.c:2409-2468`, `dat.c:1041-1046, 1698-1702`; evidence only); then (a)–(c) give the same results. | §5: `MVCK` semantics on the guest | test-only authorized code (human approval, as EXP-008 Phase B) |
| E-6b (live entry) | A test-only SVC module installed as `IGC0024E` on a **disposable** image (IPL with CLPA), called from problem state in key 8. It records `RBLINK` → `RBOPSW+1` (key and state) and R7 = `PSAAOLD`. For I-1: (i) **DAT state, observed directly:** `STOSM` with an immediate of 0 stores the current system mask unchanged (`control.c:7646`); bit 5 (`PSW_DATMODE`, X'04', `esa390.h:183`) must be on, immediately before and after the copy; (ii) control register 1 (`STCTL`) equals the value an authorized helper in the same address space reads; (iii) `MVCK` reads a known pattern at a caller private address. (ii) and (iii) show the same translation tables; (i) shows they are in use. `LRA` results are recorded but are **not** evidence of DAT state, because `LRA` translates its operand explicitly whatever the PSW says. It then repeats E-6a (a) and (b) through the SVC. E-6a cannot stand in for this. | §5 I-1, I-2 | **installs test code into the LPA of a disposable image**: a platform change, needing its own human approval |
| E-3 | Non-APF load in an SVC 244-authorized step (identity audit E-3) | **not a gate**: it informs the scope statement of §7.1 | read-only experiment |

**E-6 is a gate.** Decision 3 is not ready until E-6a and E-6b both pass; if either fails, decision 3 is reopened. The UFSD restart-cleanup experiment proposed in rework r3 (E-7) is **withdrawn**: OSE no longer replays tokens (W-3).

## 11. Open questions and escalations for the human (acceptance 9)

1. **The copy rule (§5) as resolving P-4..P-6**, subject to E-6a and E-6b (ADR 0011 decision 3 gate).
2. **E-6b needs a test SVC in the LPA of a disposable image** (IPL with CLPA).
3. **The SVC number** (proposal 245) and the change to `SYS1.LPALIB` on OSE's guests; the Sysgen SVC table needs no change, subject to §2.3.
4. **The resource manager entry** in `IEAVTRML`: authorized code at every task and address-space end on the system; its own review at implementation.
5. **A new started task `OSED`** (RAKF user `OSED`, group `OSEDGRP`, APF library, parmlib member, `IEFSSNxx` entry `OSE1`) and the **site prerequisites S-1..S-6** as part of any M3 claim. S-6 (no UFSD restart under `OSED`) was chosen by the human on 2026-12-18 (option a).
6. **O-3: timeouts.** None in the SVC or server. Should libose have a default limit after which it cancels?
7. **O-4: fairness.** Q = 4 per address space, N = 32. A user with many address spaces gets more. A task that ends without its ESTAE leaves a CLAIMED slot charged to its address space until that address space ends (§6.2); a long-lived TSO session could lose its quota that way.
8. **O-7: polling cost.** Proposed slices 10–50 ms (client) and 10–100 ms (server). Latency and idle CPU are measured at implementation; accept the approach?
9. **Declared UFSD windows W-1..W-4** (§8): open by the human's direction of 2026-12-17; W-4 restricted by S-6 and detected by `OSED`'s before/after check (2026-12-18, option a), but not made safe. The M3 claim must state them. The upstream proposal for W-4 (option b, `upstream/ufsd/MANIFEST.md`) is documented only; **offering it upstream needs the human's approval**, and consuming it needs a pin change under ADR-0004.
10. **Fail-closed limits that end service until the next IPL** (§6.2, §6.4): a retired slot (16,777,215 uses), a retired ASID (65,535 address spaces on it), a retired registration (16,777,215 registrations), and a registration left CLAIMING by a claimant whose ESTAE and resource manager both failed. Accept as declared?
11. **Experiments E-1, E-2, E-6a, E-6b** before any implementation card. E-3 is not a gate; E-7 is withdrawn.
12. **Out of scope, restated:** UFSD read permissions (U-4), G-6, G-15, alternate paths A-1..A-10, and all authorized callers.

## 12. Gate status

| Card gate | State |
|---|---|
| Acceptance 1–9 | addressed in §2–§11 (rework r5, for review) |
| P-4..P-6 | **resolved in the design** by I-1..I-5 and C-1..C-9, on documented evidence; **not observed**: E-6a and E-6b required, and a failure reopens decision 3 |
| Acceptance 7 | UFSD kept; client-end session cleanup designed for the running instance; W-1..W-4 declared open; W-4 restricted by S-6, detected but not prevented by `OSED`; upstream fix proposed, not offered |
| Open limits | L-1..L-6 (§13), recorded by the human's cap of 2026-12-19; each must be closed, or accepted again by the human, before the implementation card of the piece it affects |
| Implementation | not proposed. **Not ready** until E-1, E-2, E-6a and E-6b have run, the human accepts §11 items 1–5 and 8–10, and §13 is dealt with as stated there. Then one card per piece (SVC, resource manager, server, libose client), each with independent security review and human approval |

## 13. Open limits at the cap (human decision 2026-12-19)

After review r6 (R17-18..R17-21; the review record is in the task card) the human capped the design rework: **"Let's cap it here, document the limits and move on."** The design is not changed further. The limits below are **open**. They are not accepted as safe and not claimed as solved. Each must be closed, or explicitly accepted again by the human, before the implementation card of the piece it affects (SVC, resource manager, server, libose). The fixes listed are starting points the coordinator proposed on 2026-12-18; none was adopted or reviewed.

Evidence read for the cap (GC28-0628-3, documented): installation clean-up routines in `IEAVTRML` "are given control at the beginning of both the task and address space termination processes" (p. 64), "prior to any of the control program resource manager" (p. 65), and the system does not IPL without them (p. 65). MEMTERM "circumvents all task recovery and task resource manager processing" (p. 49). Clean-up routines are expected to make the system "appear as if the ASID or ASCB of the terminating address space never existed" (p. 64). So when memory-end cleanup **succeeds**, the generation change is made while the ASID still belongs to the ending address space. No pinned source states that the ASID or ASCB stays unassigned until those routines return, or anything about the case where they fail.

| ID | Limit | Source | Affects | Proposed starting point (not adopted) |
|---|---|---|---|---|
| **L-1** | **Address-space incarnation after failed cleanup.** If memory-end cleanup fails before it changes the generation entry, a new address space can get the same ASID and ASCB address and be taken for the old one. Tickets, slot ownership and the dead-server test (§6.4 conditions 2–3) can then accept the old incarnation. The ASVT entry shows the current ASCB, not an incarnation. Task-end cleanup is skipped entirely under MEMTERM (p. 49). | R17-18 | SVC, resource manager | Any failure of OSE's resource manager sets a flag in the anchor in its recovery routine; the SVC then refuses every call until the next IPL. Remaining case: the routine and its recovery both fail. Plus an experiment showing the ASID is not reassigned before the routine returns. |
| **L-2** | **One generation is not one user.** A batch initiator runs jobs of different users in one address space under one OSE generation. If task-end cleanup did not run, a later job could present an earlier job's ticket. The TCB and `corr` checks are not a security property (§6.2). | coordinator, 2026-12-18 | SVC, resource manager | Change the generation at job-step end as well, and have `RESULT`/`CANCEL` compare the stamped user and group with the caller's. |
| **L-3** | **The quota is not bounded before the count.** `SUBMIT` claims first and counts afterwards. Tasks that end without their ESTAE between those steps leave claims beyond Q, and enough of them can exhaust the pool for other address spaces. §6.2's statement that other address spaces are unaffected does not hold. A memory-end pass that is retried after the generation advanced can miss the old slots. | R17-19 | SVC, resource manager | A per-address-space counter in the generation entry, reserved before claiming, never above Q, and reset with the generation. Plus a sweep of slots whose owner generation is not current. |
| **L-4** | **Missed or lost transitions.** (a) A party that orphans a slot after the death pass's scan and then stops before its re-check strands that slot; `REGISTER` sweeps only on DYING or an invalid registration. (b) `RESULT`/`CANCEL` have no rule for a failed `CDS`; `RESULT` could return `ENOSYS` ("did not take effect") after the server took and ran the request. (c) Registration retirement at the maximum generation is not limited to NONE, and could retire a live server. NEG-SVC-10(f) as written does not test (a). | R17-20 | SVC, server, resource manager | A stale-slot sweep by every server scan and every `REGISTER`; re-read and reclassify after any failed `CDS`; retire only from NONE; pause before the orphaning `CDS` in NEG-SVC-10(f). |
| **L-5** | **UFSD restart.** S-6 is the only protection. It needs an explicit step: confirm `OSED` has ended before any planned or automatic UFSD stop, including after an `OSED` ABEND. The identity `OSED` compares is built from reusable fields and from OSE generations subject to L-1, so a restart need not change it; NEG-SVC-14(d) can require detection only when the change is observed independently. The in-call window (W-4) remains. | R17-21 | server, operations | Write the S-6 confirmation step into the operator runbook; requalify NEG-SVC-14(d). |
| **L-6** | **The upstream epoch is unproven.** UP-1 (`upstream/ufsd/MANIFEST.md`) names `STCK` as a candidate epoch. Whether it never repeats across IPLs, clock resets or restored images is not established, and W-4 is closed only if UFSD checks the epoch on every request. | R17-21 | upstream proposal | Establish non-repetition before offering UP-1. |

What this cap does **not** change: E-1, E-2, E-6a and E-6b are still required (§10); ADR 0016 remains Proposed; no implementation card is proposed (§12).
