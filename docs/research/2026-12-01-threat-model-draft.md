# OSE threat model — draft

Task: OSE-007 (acceptance 5). Status: **draft**. Nothing here is accepted architecture; mitigations are hypotheses until an ADR and guest tests support them. Platform: MVS/CE, Sysgen `4746195d`, RAKF v2.1.0 `941b07dc`, UFSD 1.5.2. Written 2026-12-01 by the coordinator, from the evidence in [2026-11-30-identity-audit.md](2026-11-30-identity-audit.md) (UD-*, M-*, A-*, E-*) and [2026-11-26-ufsd-audit.md](2026-11-26-ufsd-audit.md) (U-*, G-*).

## Scope and trust boundary

**Trusted:**
- the MVS 3.8j nucleus and RAKF;
- the trusted installation, which owns the SVC table, LPA, APF libraries, PARMLIB, RAKF tables and the OSE registry;
- the UFSD started task;
- future OSE authorized components, once they have been reviewed.

**Holders of full system control:** members of a group with FACILITY SVC244 READ, by default ADMIN, STARTED, STCGROUP and UFSROOT (UD-3). This is an upstream property. OSE cannot protect anything from these users, so the model treats them as administrators.

**Untrusted:**
- ordinary RAKF users, such as group USER, and PRDGROUP: the PROD jobs whose cards name neither `USER=` nor `PASSWORD=` (UD-4). How a `PASSWORD=`-only card runs is unresolved (UD-4, M-8);
- every program they run, including OSE user-level code;
- request contents.

**Out of OSE scope (human decision, 2026-11-30):** the upstream access defaults UD-1 to UD-4. OSE documents them and does not fix them. Every OSE claim about confidentiality or integrity holds only where a site has closed the alternate paths A-1 to A-8 that apply to it.

**Out of the threat model:** the host and the Hercules operator (A-9); physical access; the network transport of FTPD and HTTPD, which spec §3.6 keeps disabled for remote access.

Status labels:
- **hypothesis**: a mitigation is proposed and needs an ADR and tests.
- **open**: no mitigation is known yet.
- **upstream default, out of OSE scope**: documented only, per the human decision.

## Threats (spec §3.4 list)

| # | Threat | Where it bites today | Mitigation hypothesis | Status |
|---|---|---|---|---|
| T-1 | **Malicious ordinary guest user** | Reads other users' data sets and UFS homes directly (UD-1, UD-2, A-5, A-7). Reads all UFS files through FTPD or mvsMF when they run (A-1, A-3) | OSE never widens access (spec §3.4). OSE clients are unauthorized and reach services only through a trusted entry (M-5 or M-4) that stamps the identity from the ACEE. The documentation lists the site settings that close A-1 to A-8 | M-5/M-4: hypothesis (human decision on authorized code). A-paths: upstream default, out of OSE scope |
| T-2 | **Malformed requests** (lengths, pointers, offsets) | UFSD has no version, length or correlation fields, and dereferences client pointers in key 0 (U-2.1, U-2.3) | Versioned ABI with explicit lengths and limits (spec §3.2). **Explicit pointer validation before any copy (rule P-1..P-7 below; P-4..P-6 unresolved).** Copying in the caller's key is not enough on its own: storage that is not fetch-protected, including key-0 common storage, is readable in any key (review R07-2; OSE-005 U-2.7). Host unit and fuzz tests of the validator and the parser | hypothesis |
| T-3 | **Confused deputy**: the server acts with its own authority on a client's behalf | UFSD's router reads and writes client buffers in key 0 (U-2.3). FTPD and mvsMF swap ASXBSENV around services (`ftpd#aut.h:66-79`). The UFSD STC has UPDATE on every home (UD-2) | Every authorization decision uses the caller's identity from the trusted entry, never STC authority (spec §3.7). RACHECK always passes `ACEE=`, and a missing ACEE means deny (UD-4). Validate before acting | hypothesis |
| T-4 | **Cross-user handle access** | UFSD tokens are predictable and not bound to an ASID, so any authorized client can use another session (U-5.1, U-5.2) | The OSE handle table binds each handle to the stamped identity and the ASID, plus a generation number. The broker or STC rejects handles presented by another identity or ASID. Untrusted code never holds UFSD tokens | hypothesis |
| T-5 | **Identity reuse**: a stale identity or session survives into a new user or address space | Sessions survive ABEND (U-5.5), and PRUNE trusts reused ASIDs (U-5.6, observed leak in OSE-006). A server that clears ASXBSENV falls into RACHECK's no-ACEE allow (UD-4) | Bind sessions to ASID plus ASCB address plus a start time or generation. Clean up at end of task or end of memory (needs a resource manager: authorized, human decision). Never rely on an ASXBSENV of 0 | hypothesis; the resource manager is open |
| T-6 | **Stale pointers** across address spaces or after termination | The STC posts client ECBs after the client is gone (U-5.7). Raw client pointers sit in CSA requests (U-2.2) | No raw pointers across address spaces in the ABI (spec §3.2). Data is copied into server-owned buffers at entry. Cross-memory POST goes through a validated ASCB and ECB, or is replaced by the server-owned completion area | hypothesis |
| T-7 | **Storage exhaustion** (CSA, request pool, sessions, disk) | 32 requests and 64 sessions can be exhausted by any authorized client (G-14). Leaked sessions after ABEND (OSE-006). The `/tmp` inode limit (OSE-006) | Per-identity quotas and limits at the trusted entry. Bounded queues that fail with a clear error. Reclaim on termination (T-5). Measure CSA after M0 (spec §6) | hypothesis |
| T-8 | **Unauthorized module load** | Any SVC 244 holder can authorize unreviewed code (UD-3). Whether a step authorized by SVC 244 refuses non-APF loads is unknown (E-3) | OSE executes only modules from the immutable path-to-module registry and trusted load libraries (spec §3.1). No path-to-privileged LOAD. OSE's own authorized code runs only from APF or LPA libraries, never through SVC 244 | hypothesis; E-3 open |
| T-9 | **Alternate file access** that bypasses OSE | A-1 to A-8: FTPD, mvsMF, libufs, direct data sets, CSA in flight, batch PROD, DASD volumes | OSE cannot close these. Documentation, plus a site hardening checklist: universal NONE for the UFS backing data sets, do not start FTPD/HTTPD or restrict FTPAUTH, narrow SVC244. Negative tests show the state of each path on a configured image | upstream default, out of OSE scope (documentation and tests are OSE's) |
| T-10 | **Crash recovery**: integrity after an ABEND of the server or client, or a disk fault | Unmount with open handles (G-6, **observed** by OSE-020: handles and working directories redirected to another file system); double allocation after I/O failure (G-15, path (a) **observed** by OSE-020: 8 blocks shared after a failed truncate); orphaned requests (U-5.7); a direct write to a mounted disk (A-5) | Recovery procedures and fault tests on disposable images only (spec §6). Metadata updates must be atomic or recoverable (spec §3.4). Upstream UFSD fixes reported by the human | open |
| T-11 | **Credential exposure** (added) | Passwords in job cards: MVP jobstreams carry the published default administrator credential (status risk list). The ZP60034 TSO SUBMIT exit copies the submitter's **clear-text logon password** from the TSB into every eligible job card (identity audit M-8; `sysgen/usermods/ZP60034.jcl:211-221, 436-438`). So it is in the internal-reader input and possibly in spooled JCL listings (E-5 counts it). FTP and HTTP Basic send credentials in clear text (M-3) | OSE never needs passwords for local identity (M-5/M-4). OSE never submits jobs through the TSO SUBMIT command to obtain identity. OSE output and audit records never contain passwords (spec §3.4). Test evidence is scanned for credentials (OSE-006 practice). Visibility of spooled JCL to other users (JESSPOOL, `profiles.conf:40-41`) is upstream, out of OSE scope | hypothesis *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): the exit's password did not appear in printed output, console or hardcopy log (blanked in the JCL listing); the spool data set was not examined]* |
| T-12 | **Audit evasion or failed audit writes** (added, spec §6) | No OSE audit exists yet. RAKF's own logging behaviour was not analysed | Structured, protected audit records from the trusted component. Failure to write an audit record fails the operation closed. Evaluate SMF (spec §3.4) | open |

## Pointer validation rule for the trusted entry (T-2, T-6; review R07-2)

A caller-supplied pointer is accepted only after these checks. They run in the trusted (authorized) component, before any data moves, and every failure returns EFAULT or EINVAL.

**Status.** P-1 to P-3 and P-7 are hypotheses, anchored in the pinned macros. **P-4 to P-6 are unresolved** (review R07-5): the key-check procedure and the rule that keeps pages resident and serialized have not been verified at the pin. Until an ADR and a guest test establish them, **no claim is made** that this rule rejects every foreign or key-0 pointer where a read would succeed. NEG-MR-02 states the target, not something the rule is shown to achieve.

*[Updated 2026-12-17 (OSE-017 design, `2026-12-17-identity-svc-design.md` §5; documented, not observed): the OSE-017 design proposes replacing P-2..P-6 by a copy rule: every move of caller data is an `MVCK` with the caller's key (taken from the caller's RB old PSW, `MODESET KEYADDR=RBT234`), so the hardware checks each access when it happens, and the server only ever receives bytes the caller could fetch itself. IBM documents this as the MVS convention for system-key routines (GC28-0628-3 pp. 42–43). No `LRA`, `ISK` or `PGFIX` is needed; P-1 (shape) and P-7 (recovery) stay. The P-5 residency question is moot under that rule (a page fixed with `PGFIX` can still change frame across a swap, GC28-0628-3 pp. 84, 182). Not observed: experiments E-6a (`MVCK` on the guest, test helper) and E-6b (the real SVC entry path) must run first; if either fails the rule is reopened, with no fallback. The rule is not accepted until the human accepts ADR 0016. Rework r3 the same day added the invariants (same address space, descriptor checked before it is fetched, key 0 on every exit, reply header last) and the slot and ECB lifetime rules (design §5.2, §6.2–§6.4). Rework r4, by the human's direction the same day, removed cross-memory POST entirely (the SVC never waits; client and server poll), keeps UFSD tokens only in the server, and declares the UFSD crash windows W-1..W-4 open (design §6, §8). Rework r5 (2026-12-18) bound slot cleanup and server liveness to address-space generations that never repeat within an IPL, and excluded UFSD restarts under the server by a site rule (S-6). That window stays open until UFSD rejects stale tokens (proposal UP-1, `upstream/ufsd/MANIFEST.md`)]*

- **P-1 Shape.** The length is between 0 and the maximum for the operation. `address + length` neither wraps nor passes 16 MB (24-bit addressing). Length 0 needs no address.
- **P-2 Private area only.** The whole range lies inside the private area `[PASTRT, PASTRT + PASIZE)`. These GDA fields hold the private area's start and size (`maclib370 amodgen/IHAGDA.macro:30-31`), and the GDA is found through `CVTGDA` (`amodgen/CVT.macro:910`). Everything outside that range is rejected: the PSA, nucleus, SQA, PLPA/MLPA and CSA, which a copy in the caller's key would happily read. Whether `PASTRT` excludes the PSA (page 0) is to be checked on the guest; until then, page 0 is rejected explicitly.
- **P-3 The caller's own address space.** In MVS each address space's private area has the same virtual addresses, so "another address space's private area" cannot be named by address. P-2 leaves only storage in the caller's own address space. Its key-0 parts (LSQA, SWA, the ACEE) are handled by P-4.
- **P-4 Key and direction (unresolved).** Storage keys belong to **2 KB blocks of real storage**, not to virtual addresses. IBM's own dump code (`maclib370 maclib/AMDSADM2.macro:2411-2423`) translates each virtual address with `LRA` and then issues `ISK` on the real address; a nonzero condition code from `LRA` means the page is not resident. At the pinned Hercules (`ee86c4de`):
  - `ISK` operates on a real 2 KB block;
  - `ISKE` operates on a real 4 KB frame, and returns only the first half's key when the two 2 KB halves differ (`control.c:1373-1405, 1522-1543`; `skey.h:122-133`).

  So the candidate procedure is: for **every 2 KB block** of the range, `LRA` the virtual address, then `ISK` the real address, and compare with the caller's key. Never use `ISKE`. For a **read** buffer the key must equal the caller's PSW key (or TCB protect key); this rejects the caller's own key-0 storage such as its ACEE, which is fetchable. For a **write** buffer the same equality is required, and the move is also done in the caller's key (P-6).
- **P-5 Residency and serialization (unresolved).** Merely touching a page does **not** keep it resident: it can be paged out, and come back in a different real frame, between P-4 and the copy. Candidate: page-fix the range (`PGFIX`, present at the pin, `maclib370 maclib/PGFIX.macro`; authorized) before P-4, and hold the fix until the copy is complete (`PGFREE` after). Open questions:
  - whether `PGFIX` of a caller range is safe and bounded (limits on fixed storage, 24-bit frames);
  - whether another task in the caller's address space can `FREEMAIN` the range, and obtain it again in a different key, while it is fixed;
  - the cost per request.

  Not verified at the pin.
- **P-6 Copy once (conditional).** After P-4 and P-5 the data is copied once into server-owned key-0 storage and never read again from the caller; results are copied back the same way. The move itself runs in the caller's key under recovery (P-7), so the hardware protection check is a second line for writes. The "no time-of-check to time-of-use gap" property **holds only if P-5 is established**; until then it is not claimed.
- **P-7 Recovery.** A program check during a copy in the caller's key is caught (ESTAE or FRR) and becomes EFAULT for that request. The server and other requests continue.

## Decisions this model depends on (human)

1. Whether OSE may build new authorized code for its trusted entry: M-5 (user SVC) or M-4 (authorized broker). Without one, no OSE service can identify its caller unforgeably (identity audit, feasibility verdicts).
2. Whether a resource manager (end of task or end of memory cleanup, which is authorized) is acceptable for T-5 and T-7.
3. Whether the read-only experiments E-1, E-3 and E-5 may run on a disposable leased guest. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): the human approved E-5, which has run. E-1 and E-3 remain]*

## T-13 — Operator commands from ordinary users (added 2026-12-01, UD-5)

| Threat | Evidence | Mitigation hypothesis | Confidence |
|---|---|---|---|
| An ordinary user has JES2 issue an MVS operator command through a `/*$VS` card on the internal reader. Observed with START, which ran a procedure as STC/STCGROUP (SVC 244, `DATASET * ALTER`) | Identity audit UD-5; `2026-12-01-exp007-unprivileged-start.md` | Upstream default, out of OSE scope (human decision 2026-12-01). OSE does not rely on operator-only command authority. OSE's own started tasks and procedures never take a program, library or exec from a start parameter. Any OSE launcher (OSE-008 PM-B) must assume a procedure can be started by anyone. A site **might** restrict it by lowering internal-reader command authority and changing the default STC identity (hypothesis, not tested) | observed (START); hypothesis (other commands, code execution) |
