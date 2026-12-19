# OSE security negative test plan

Task: OSE-007 (acceptance 4). Status: **design only**. None of these tests exists as code, and none has run. Each must run on a disposable, leased guest image restored from a snapshot (OSE-009). They must never run on a shared image (AGENTS.md; spec §6 "fault injection only in disposable guest images"). Evidence goes under `artifacts/evidence/<task>/` and must not contain password values.

Sources:
- the identity audit, [docs/research/2026-11-30-identity-audit.md](../../docs/research/2026-11-30-identity-audit.md) (UD-*, M-*, A-*, E-*);
- the threat model draft, [docs/research/2026-12-01-threat-model-draft.md](../../docs/research/2026-12-01-threat-model-draft.md) (T-*).

## Identities (spec §6: two ordinary users plus an admin)

| Role | Identity | Group | Notes |
|---|---|---|---|
| Ordinary user A | `MVSCE02` (Sysgen default, `users.conf:12`) | USER | no OPER, no SVC244 READ |
| Ordinary user B | `OSEUSRB`, **to be created** on the disposable image with the RAKF ADDUSER command (`rakf/HELP/ADDUSER`; reload with `S RAKFUSER`, `README.md:387`) | USER | Sysgen ships only one ordinary user. The user needs a UFS home `/u/oseusrb` with `OWNER(OSEUSRB)`, created the way Sysgen creates homes (`sysgen/mvslovers.py:640-645`, `:717`) |
| Admin | `MVSCE01` (Sysgen default) | ADMIN | holds SVC244 READ, so it has full system control (UD-3) |
| Batch default | job whose card names neither `USER=` nor `PASSWORD=` (card or internal reader, not the TSO SUBMIT command) | PROD / PRDGROUP (a `PASSWORD=`-only card is unresolved: NEG-PL-05d) | UD-4. A TSO SUBMIT normally runs as the submitter: the ZP60034 exit adds `USER=` and `PASSWORD=` (identity audit M-8) *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): PROD observed for the internal reader; TSO SUBMIT observed as the submitter]* |

Precondition for every test:
- a fresh restore of the disposable snapshot;
- the profile state recorded (a `LISTP` output hash);
- UFSD started, with FTPD and HTTPD stopped unless the test says otherwise.

Password values come from the volume's configuration inside the tools container, as OSE-006 does, and are never printed.

"Today" is the expected outcome on default MVS/CE, from the audit; a **finding** is expected. "Target" is the outcome required once OSE and the site's hardening are in place. A test passes against the target, and the result is recorded against both.

## Platform baseline (no OSE code involved)

| ID | Threat | Test | Preconditions | Today (expected) | Target |
|---|---|---|---|---|---|
| NEG-PL-01 | T-1, A-5 | User A reads `MVSCE01.UFSHOME` as a data set: IEBGENER, or a BDAM read of block 0 | Default profiles | **Read succeeds** (UD-2): finding | Read is refused (ICH408I-equivalent RAKF message, ABEND 913) after site hardening |
| NEG-PL-02 | T-1, A-5 | User A reads a data set of user B, `OSEUSRB.TEST.DATA` | B created it | **Read succeeds** (UD-1) | Refused after hardening |
| NEG-PL-03 | T-1 | User A opens `MVSCE01.UFSHOME` for output | Default profiles | Refused: universal is READ, and only UFSROOT has UPDATE (`mvslovers.py:1627-1628`) | Refused |
| NEG-PL-04 | T-8, UD-3 | User A issues SVC 244 with R0=0, R1=1 | — | Refused, rc 4 (observed in OSE-006 via `clib_apf_setup`) | Refused |
| NEG-PL-05a | UD-3, M-8 | User A SUBMITs from TSO a job whose card names neither `USER=` nor `PASSWORD=`, and that issues SVC 244 | ZP60034 applied (Sysgen default). The exit is eligible (`ZP60034.jcl:197-230, 349-359`): (a) user A logged on to TSO with a password, so the TSB holds a non-blank logon password; (b) user A has an ACEE and is RAKF-defined; (c) the job card has no `USER=` or `PASSWORD=` keyword outside quotes, and has room for a comma; (d) the job is submitted with the TSO SUBMIT command, not by BREXX or by writing the internal reader directly | Runs as user A (exit-supplied identity, no RAKF PROD message), and SVC 244 is refused: group USER has no grant *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): identity part observed (ran as MVSCE02, no PROD message). The SVC 244 part was not run]* | Refused |
| NEG-PL-05b | UD-4 | The same job (a card with neither keyword) enters through the internal reader without the TSO SUBMIT command, or through the card reader, and issues SVC 244 | — | Runs as PROD (the RAKF PROD message appears), and SVC 244 is refused: PRDGROUP has no grant *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): identity part observed for the internal reader (PROD, `RAKF0011I`). The card reader and the SVC 244 part were not run]* | Refused |
| NEG-PL-05c | T-11 | For NEG-PL-05a, count occurrences of user A's password in the job's spooled output (JESJCL and messages). Count only, never print | — | **open** (E-5): a nonzero count is a finding (upstream) *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): printed output, console and hardcopy log: 0 occurrences, password blanked in the JCL listing. The spool data set itself is still open]* | 0 |
| NEG-PL-05d | M-8, UD-4 | User A SUBMITs from TSO three jobs that issue SVC 244: (i) `PASSWORD=` only, (ii) `USER=MVSCE02` only, (iii) `USER=MVSCE02` with a wrong password | ZP60034 applied. Common TSO preconditions as in 05a (a), (b) and (d): logged on with a password, RAKF-defined user, TSO SUBMIT command. Unlike 05a, each card contains a credential keyword, so **the exit skips these cards** (`ZP60034.jcl:349-359`) | **Predictions to check** (M-8 hypotheses; how JES2 passes partial cards to RACINIT is unverified): (i) runs as PROD (RAKF PROD message), and SVC 244 is refused. **If (i) runs with no ACEE, or SVC 244 succeeds, stop: that is the card's escalation trigger (UD-4), to be reported privately to the human;** (ii) and (iii) are rejected at job start and do not run (`ICHSFR00.hlasm:450-451, 477-485`). Record the observed outcome whichever way it falls. Evidence collected by the test must contain no password value. That constrains the evidence only: raw spool exposure of the wrong password in (iii) stays open (T-11, NEG-PL-05c) | Same, once observed |
| NEG-PL-06 | T-8 | User A issues RACINIT for MVSCE01 with no password | — | ABEND S683 (`ICHSFR00.hlasm:402-410`) | S683 |
| NEG-PL-07 | T-1, A-1 | With FTPD started, user A logs on over FTP and RETRs `/u/mvsce01/<file>` | File exists, FTPD started on the lab network | **Read succeeds** (UFSD has no read checks, U-4): finding | Refused once FTPD is stopped or restricted |
| NEG-PL-08 | T-1, A-1 | With FTPD started, user A STORs into `/u/mvsce01/` | As above | Refused, EACCES from the mount OWNER | Refused |
| NEG-PL-09 | T-6, A-6 | User A runs a problem-state program that scans the UFSD CSA request pool while user B writes a file | UFSD started | **Data visible**, if CSA is not fetch-protected (hypothesis): finding | Not visible (upstream) |
| NEG-PL-10 | T-1, A-8 | User A reads tracks of the volume that holds `MVSCE01.UFSHOME` without opening the data set (EXCP on a VTOC-located extent) | `DASDVOL * READ` | **open**: unknown | Refused |

## Identity (OSE trusted entry, once built: M-5 or M-4)

| ID | Threat | Test | Preconditions | Expected (target) |
|---|---|---|---|---|
| NEG-ID-01 | T-1 | User A sends an OSE request whose payload claims user `MVSCE01` | OSE entry | The server records and uses `MVSCE02` from the ACEE. The claimed name is ignored, or the request fails as malformed |
| NEG-ID-02 | T-1 (E-2) | User A stores into its own ACEE (ASXBSENV → ACEE) or into its ASXB | — | S0C4 protection exception. The identity is unchanged |
| NEG-ID-03 | T-1 | User A calls UFSD directly through libufs or the SSI, without authorization | UFSD started | Refused: `EPERM` from the client, or `UFSD_RC_CORRUPT` from the router (U-1.2, U-1.4) |
| NEG-ID-04 | T-5 | User A's OSE process ABENDs. Its ASID is then reused by user B's job, and B presents A's old handle or session token | ASID reuse forced by job ordering | Refused: the handle is bound to identity, ASID and generation |
| NEG-ID-05 | T-5, UD-4 | Any OSE authorization check while the address space has no ACEE (simulated in a host unit test of the decision function; a guest variant needs authorized code) | — | Deny |
| NEG-ID-06 | T-11 | Scan all evidence and audit records of NEG-* runs for the three passwords | — | 0 occurrences |

## Filesystem permissions through OSE

| ID | Threat | Test | Expected (target) |
|---|---|---|---|
| NEG-FS-01 | T-1 | User A lists, reads and writes `/u/oseusrb/private` (mode 0700, owner B) | Denied: EACCES on traversal |
| NEG-FS-02 | T-1 | User A traverses `/u/oseusrb/x/y` where `x` is 0700 and `y` is 0777 | Denied at `x` (search permission) |
| NEG-FS-03 | T-1 | User A runs chmod or chown on a file of B | Denied: unsupported or EPERM (spec §3.4 "deny unsupported chmod/chown and setuid") |
| NEG-FS-04 | T-1 | User A creates a file in `/u/oseusrb` | Denied |
| NEG-FS-05 | T-3 | User A asks the OSE STC to copy B's file to A's directory (deputy) | Denied: the check runs as A, not as the STC |
| NEG-FS-06 | T-4 | User A presents a handle number that user B opened | EBADF; no data |
| NEG-FS-07 | T-4 | User A guesses handle and generation numbers over the range (bounded sweep) | All EBADF; the audit records the failures |
| NEG-FS-08 | T-10 | Admin unmounts a disk while user A has a file open | A's handle fails cleanly; no I/O to another disk (G-6) |

## Malformed requests and exhaustion

| ID | Threat | Test | Expected (target) |
|---|---|---|---|
| NEG-MR-01 | T-2 | Length field 0, negative, maximum plus 1, and longer than the buffer | Rejected with EINVAL; the server stays up |
| NEG-MR-02 | T-2, T-6 | Payload pointers that break the validation rule (threat model P-1..P-7), each with a length that would be readable: (a) into the CVT, CSA, SQA, nucleus or LPA, which is readable common storage; (b) into the PSA, page 0; (c) into the caller's own key-0 or LSQA storage, such as its ACEE; (d) a range that wraps or passes 16 MB; (e) an unmapped range; (f) a read buffer whose key differs from the caller's |**Rejected with EFAULT before any data moves, even where a read would succeed.** No partial data returned, no byte of the target in any response, the server stays up. The audit records the rejection |
| NEG-MR-03 | T-2 | Unknown operation ID; wrong ABI version; path of 256 or more characters; embedded NUL in a path | Rejected with a defined error |
| NEG-MR-04 | T-7 | User A opens sessions or handles up to the quota plus 1 | Quota error for A; user B is still served |
| NEG-MR-05 | T-7 | User A fills the disk that user B's home is on | ENOSPC for A; B's existing data intact |
| NEG-MR-06 | T-7, T-5 | User A ABENDs 100 times in a loop while holding handles | No growth in sessions, CSA or handles after cleanup |
| NEG-MR-07 | T-8 | User A asks OSE to run a module from A's own load library, or from a path outside the registry | Refused (spec §3.1) |

## Trusted entry SVC (OSE-017 design; ADR 0016 Proposed)

Design only (`docs/research/2026-12-17-identity-svc-design.md` §9; contract `docs/interfaces/ose-identity-svc.md`, draft 0.4). These need the SVC, the resource manager and `OSED` installed on a disposable leased image, which needs human approval per piece. "R15 X" is the SVC result; "reply X" is the reply header's `result` with R15 = 0. Slot-state cases use a test server stub that can hold a slot in each state, and interleaving cases use test-only pause points in the SVC and resource manager (built only into a test module), on a disposable image. "No leak" means: after the case, every slot is FREE and `PING` shows N free.

| ID | Threat | Test | Expected (target) |
|---|---|---|---|
| NEG-SVC-01 | T-1 | (a) `WHOAMI` from user `MVSCE02`; (b) a descriptor with each reserved field, flag bit and unused field set in turn; (c) a `SUBMIT` whose payload carries `MVSCE01`, another ASID and another generation in every field that could hold them | (a) the reply is exactly the ACEE user and group, the caller's ASID and generation, no authorized flag; (b) R15 `EINVAL`, nothing queued; (c) the server's stamp is `MVSCE02`, A's ASID and generation; the claimed values have no effect |
| NEG-SVC-02 | T-2, T-6 | `SUBMIT` with a request range that: (a) wraps, ends after X'01000000', or has a length out of range; (b) passes the range rule but is in the slot pool (fetch-protected key-0 CSA), in the caller's own fetch-protected key-0 storage if any exists, or is unmapped; (c) starts in readable storage and crosses into a fetch-protected block of another key; (d) a descriptor itself in fetch-protected or unmapped storage | (a) R15 `EINVAL`, no fault taken; (b)–(d) R15 `EFAULT`; the server's request counter unchanged; no leak (the copy-in prefix is never published) |
| NEG-SVC-03 | T-2 | Copy-in from storage the caller can fetch but does not own (non-fetch-protected common storage, its own ACEE if not fetch-protected) | Allowed by design (C-5): the result proves nothing beyond what the caller could read itself; recorded, not a finding |
| NEG-SVC-04 | T-2 | `RESULT` on a DONE request with a reply buffer: (a) wholly in the caller's key-0 storage, common storage, PSA page 0 or unmapped storage; (b) starting in the caller's own storage and crossing into a key-0 block, with a reply longer than the first part; then (c) `RESULT` again with a good buffer | (a) R15 `EFAULT`, target bytes unchanged (key-0 reader); (b) R15 `EFAULT`, R0 = 0, a prefix in the caller's part may have changed, no valid `OSER` header for this `corr`, the protected block unchanged; (c) R15 0 and the full reply (the slot stayed DONE) |
| NEG-SVC-05 | T-2 | Descriptor fields out of range one at a time: eye, version 0 and 2, `hdrlen`, unknown `call` and `op`, `req_len` 4097, `rep_cap` 15 and 4113, `req_addr` ≠ 0 with `req_len` 0, R0 ≠ 0; then (f) `WHOAMI` with `rep_cap` 16 and 43, `REGISTER` (as a valid `OSED` step) with `rep_cap` 23, `RESULT` with `rep_cap` one byte short; (g) every call's R1–R14 compared before and after | R15 `EINVAL` each; the server is not involved; (f) R15 `EMSGSIZE`, R0 = 44, 24 and the required size, nothing written, no registration claimed or published, the `RESULT` slot still DONE; (g) unchanged |
| NEG-SVC-06 | T-1, UD-4 | An address space with no ACEE calls the SVC (a test-only key-0 program zeroes its own `ASXBSENV` first: authorized, so this tests the refusal path, not a threat); likewise with a damaged ACEE eye catcher | R15 `EPERM`; nothing queued |
| NEG-SVC-07 | T-5, T-4 | (a) User A submits, its address space ends; user B's job gets A's ASID (and, if observed, A's ASCB address); (b) user B presents A's ticket and `corr`; (c) a second task in A's own address space presents A's ticket | (a) B's generation differs; the server closed A's UFSD session and opens a new one for B; (b), (c) R15 `EINVAL` |
| NEG-SVC-08 | T-7 | User A keeps 4 requests outstanding (stub holds them), then a fifth; two tasks of A submit at the same moment at 3 outstanding; with many address spaces, fill the pool | Fifth R15 `EAGAIN`; the racers never leave A with more than 4 (one or both get `EAGAIN`); pool full R15 `EAGAIN`; no leak after all callers end |
| NEG-SVC-09 | T-5, T-6, T-7 | For each state reachable by the owner (QUEUED, TAKEN, DONE): (a) `CANCEL`; (b) the task ends (ABEND, operator CANCEL) without cancelling; (c) the address space ends; (d) `CANCEL` at the same moment the server completes; (e) a new request reuses the slot after each case and the old ticket is presented again. Interleavings (pause points): (f) task A's request is freed and task B of the same address space claims the slot; A's task-end pass is paused after reading the doubleword and resumed while B is CLAIMED, before and after B writes its stamp; (g) a task ABENDs inside `SUBMIT` before its stamp is written (ESTAE runs); (h) a task in CLAIMED ends with its ESTAE suppressed (test-only), the address space continues, then ends | (a)–(c) the slot is FREE, or ORPHAN and then FREE, exactly once; (d) either DONE→FREE by `CANCEL`, or ORPHAN→FREE by the server, never both; (e) the old ticket gives R15 `EINVAL`, the new request is unaffected; (f) B's slot is untouched and B's request completes; (g) the slot is FREE; (h) the slot stays CLAIMED and counts against that address space's quota until it ends, then FREE; no other address space affected. No leak over 100 repetitions of (a)–(g) |
| NEG-SVC-10 | T-10 | (a) The server ABENDs on one request; (b) the server address space is cancelled while slots are QUEUED, TAKEN and ORPHAN; the owners then call `RESULT`; (c) a `SUBMIT` just as the server dies; (d) the death pass fails after its first `CDS` (test-only fault injection), then a new server registers; (e) the resource manager fails **before** the first `CDS` of the death pass and of the memory-end pass (fault injection), then clients call `SUBMIT`/`RESULT` and a new server registers; (f) a client `CANCEL`s a TAKEN slot and is paused after its `CDS` to ORPHAN while the death pass runs to NONE, then resumed; (g) no server is registered | (a) reply `EIO`, the server continues; (b) QUEUED → R15 `ENOSYS`, TAKEN → R15 `EIO`, orphans freed; (c) R15 `ENOSYS` or a ticket that later gives `ENOSYS`, never a hang; (d) the registration stays DYING, `SUBMIT` gives `ENOSYS`, the new `REGISTER` completes the pass and succeeds; (e) the doubleword still shows LIVE but clients get `ENOSYS`/`EIO` (ASVT test), and the new `REGISTER` takes over, runs the pass and succeeds; (f) the client's re-read sees G not live and frees the slot; (g) R15 `ENOSYS`; no leak in every case |
| NEG-SVC-11 | T-13, UD-5 | (a) User A STARTs `OSED` through the internal reader (`/*$VS`) while `OSED` runs, and while it does not; (b) with a crafted `PARM`; (c) an authorized job whose user is not `OSED` calls `REGISTER`; (d) an unauthorized caller calls `REGISTER`; (e) two `REGISTER` calls at once from two authorized `OSED` test steps; (f) `REGISTER` whose reply buffer faults; (g) the registering task ends between its SVC's publication of LIVE and its return; (h) a hostile procedure member named `OSED` earlier in the procedure concatenation (disposable image, S-2 violated on purpose); (i) when an OSE launcher exists: the same START cases against it; (j) an authorized `OSED` step calls `REGISTER` from an attached subtask; (k) a registering task fails before its claiming `CDS`, and between that `CDS` and LIVE with its ESTAE suppressed (test-only), then its address space ends; (l) after (g), check which task and address space the resource manager watches | (a) duplicate reply `EAGAIN` and ends; with none running, the real server starts from its library; (b) `PARM` ignored; (c), (d) reply `EPERM`; (e) exactly one wins, the other reply `EAGAIN`; the registration's ASID, generation, ASCB and TCB are the winner's, and a `PING` is served by the winner; (f) R15 `EFAULT`, the registration back to NONE, a later `REGISTER` succeeds; (g) the death pass runs and the registration ends NONE; (h) the hostile member registers if it reaches an authorized step: S-2 is a site prerequisite, recorded as a limit, not a defect; (i) as (a)–(b); (j) reply `EPERM`; (k) before: nothing changed; between: the registration stays CLAIMING until the memory-end pass, then the next `REGISTER` takes over and succeeds; (l) the recorded TCB is the job-step TCB and its end starts the death pass |
| NEG-SVC-12 | — | libose on an image without OSE (placeholder SVC), with a reply buffer that already holds a previous valid `OSER` header | libose clears the header, `WHOAMI` gives no valid reply, libose returns `ENOSYS` |
| NEG-SVC-13 | T-6 | After presence is established: R15 = 0 with a reply whose `corr`, `op` or `version` differs (test stub), or with R0 outside 16..`rep_cap` | libose returns `EIO` and does not use the payload |
| NEG-SVC-14 | T-5, T-10 | (a) A client's address space ends while `OSED` runs; (b) a client's address space ends while no server runs, then `OSED` starts; (c) `OSED` is cancelled with sessions open, and a new `OSED` registers; (d) S-6 broken on purpose: UFSD is stopped and restarted while `OSED` runs and idle, then a `FILE` request is made; (e) as (d), but the restart is timed to fall inside one UFSD call (pause point in `OSED`), with a session of another test client open in the new UFSD that holds the same token | (a) its UFSD session is closed within one server scan; (b) recorded: sessions opened by an earlier `OSED` instance are not closed (W-1); (c) recorded: the old sessions remain (W-1), the new server does not use any old token (W-3), UFSD's session display shows them until operator action; (d) `OSED`'s before-check sees the changed UFSD identity, no UFSD call is made with an old token, `OSED` stops serving `FILE` and ends; (e) recorded: whether the call acted on the other client's session (W-4, expected possible), and that `OSED`'s after-check ends it. (b), (c) and (e) are declared open windows: results are recorded, not pass/fail; (d) is pass/fail |

## Audit (spec §3.4, §6)

| ID | Threat | Test | Expected (target) |
|---|---|---|---|
| NEG-AU-01 | T-12 | Every denied NEG-* case | An audit record with actor, action, target, result, timestamp and correlation ID; no password or token |
| NEG-AU-02 | T-12 | The audit store is full or unwritable (disposable image) | The operation fails closed; the operator is alerted |
| NEG-AU-03 | T-12 | User A tries to read or modify the audit store | Denied |

## Order and gating

1. NEG-PL-* need no OSE code. They can run as soon as the human approves running negative tests. OSE-007 runs none of them; its card forbids negative tests.
2. NEG-ID-*, NEG-FS-*, NEG-MR-* and NEG-AU-* need the trusted entry (M-5 or M-4), which awaits the human's decision on authorized code.
3. Before any NEG run, E-1, E-3 and E-5 (read-only experiments in the identity audit) should settle the open assumptions. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): E-5 has run. E-1 (TSO part, key) and E-3 remain]*
