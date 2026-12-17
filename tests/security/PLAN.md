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

Design only (`docs/research/2026-12-17-identity-svc-design.md` §9; contract `docs/interfaces/ose-identity-svc.md`). These need the SVC, the resource manager and `OSED` installed on a disposable leased image, which needs human approval per piece. Results as SVC R15 / reply `result`.

| ID | Threat | Test | Expected (target) |
|---|---|---|---|
| NEG-SVC-01 | T-1 | User A's request payload and descriptor carry `MVSCE01`, another ASID and another generation in every field that could hold them; then `WHOAMI` | The stamped identity is `MVSCE02`, A's ASID and generation; the claimed values have no effect |
| NEG-SVC-02 | T-2, T-6 | Copy-in from: (a) the slot pool (fetch-protected key-0 CSA); (b) the caller's own fetch-protected key-0 storage, if any exists; (c) unmapped storage; (d) a range that wraps or passes 16 MB | (a)–(c) `EFAULT`, no data moved, the server sees nothing; (d) `EINVAL` before any move |
| NEG-SVC-03 | T-2 | Copy-in from storage the caller can fetch but does not own (non-fetch-protected common storage, its own ACEE if not fetch-protected) | Allowed by design (C-5): the reply proves nothing beyond what the caller could read itself; recorded, not a finding |
| NEG-SVC-04 | T-2 | Reply buffer in: (a) the caller's key-0 storage (its ACEE, LSQA); (b) common storage (CSA, nucleus, PSA page 0); (c) read-only or unmapped storage | `EFAULT`; the target bytes are unchanged (checked by a key-0 reader on the disposable image) |
| NEG-SVC-05 | T-2 | Descriptor fields out of range one at a time: eye, version 0 and 2, `hdrlen`, unknown `op`, flags, reserved, `req_len` 4097, `rep_cap` 15 and 4113, R0 ≠ 0 | `EINVAL` each; the server is not involved (its request counter unchanged) |
| NEG-SVC-06 | T-1, UD-4 | An address space with no ACEE calls the SVC (a test-only key-0 program zeroes its own `ASXBSENV` first: authorized, so this tests the refusal path, not a threat) | `EPERM`; nothing queued |
| NEG-SVC-07 | T-5 | User A calls the SVC, ends; user B's job gets A's ASID and presents a request the same way | B's generation differs from A's; the server opens a new UFSD session; A's session is closed (resource manager notice) |
| NEG-SVC-08 | T-7 | User A holds 4 requests waiting (a server stub that delays), then a fifth; with many address spaces, fill the pool | Fifth `EAGAIN`; pool full `EAGAIN`; user B's requests succeed when a slot is free; no CSA growth after all callers end |
| NEG-SVC-09 | T-5, T-7 | Cancel the caller in each slot state (QUEUED, TAKEN, DONE before copy-out); ABEND the caller's task while waiting; end its address space | Every slot returns to FREE exactly once; no slot leaks over 100 repetitions |
| NEG-SVC-10 | T-10 | The server ABENDs on a request; the server address space is cancelled with requests queued; no server is registered | One request `EIO`, the server continues; all waiting callers `EIO`; then `ENOSYS` |
| NEG-SVC-11 | T-13, UD-5 | (a) User A STARTs `OSED` through the internal reader (`/*$VS`) while `OSED` runs, and while it does not; (b) with a crafted `PARM` naming a library and a program; (c) an authorized job whose user is not `OSED` calls `REGISTER`; (d) an unauthorized caller calls `REGISTER` | (a) duplicate refused and ends; with none running, the real server starts from its library; (b) `PARM` ignored, no other code runs; (c), (d) `EPERM` |
| NEG-SVC-12 | — | A client on an image without OSE (placeholder SVC) | libose returns `ENOSYS` (no `OSER` reply) |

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
