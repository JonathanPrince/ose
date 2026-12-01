# OSE-007 — RAKF and SSI identity feasibility audit
Status: VERIFIED (focused independent technical r9; human chose M-5 on 2026-12-01; human security review remains before merge)
Milestone: M0b (after reusable platform gate)
Dependencies: OSE-014 (M0a independently accepted with human gate approval); OSE-002, OSE-005
Owner: coordinator
Risk: high (security boundary)
Model tier: high
Reviewer tier: high and human (security-critical; spec §3.4)
Budget: local-only
Branch: task/OSE-007-identity-audit
Guest resources: none for the audit. Optional read-only confirmation on a disposable image requires a lease.
Baseline commit: fee70f1

## Goal and non-goals
Goal: build an evidence-based answer to whether a server address space on MVS 3.8j with RAKF can learn the identity of the user who sent a request (SSI, SVC or other path) in a way that client code cannot forge. Inventory every route by which a guest user can reach UFS data without going through OSE.
Non-goals: writing privileged code, SVCs or exits; changing RAKF profiles on a shared image; running negative tests (designing them is in scope).

## Inputs and primary references
- RAKF v2.0.0 source and docs at the pin, especially SVC 244 (recon R-04: the mvslovers servers "run authorized through RAKF's SVC 244 (no APF entries)").
- The OSE-005 identity findings.
- MVS 3.8j control blocks (ASCB, ASXB, TCB, ACEE as RAKF builds it, JSCB) taken from macros at the pin (SYS1.AMODGEN / MACLIB on the guest, or upstream source). **Not from z/OS documentation** (ADR-0002).
- Sysgen `profiles.conf` and `users.conf` at the pin (recon R-06: `DATASET * READ` hypothesis).
- FTPD, HTTPD and mvsMF source, for how each touches UFS and how each authenticates.

## Allowed files / interfaces
`docs/research/YYYY-MM-DD-identity-audit.md`, `docs/research/YYYY-MM-DD-threat-model-draft.md`, `tests/security/PLAN.md` (negative test plan; no executable code yet), this card.

## Acceptance tests (commands and expected outcomes)
The reviewer checks that:
1. Each candidate identity mechanism lists its source evidence, its confidence label, the trust assumption it rests on, and how an unprivileged program could subvert it.
2. SVC 244 is characterized: who may call it, what it grants, and whether it is a privilege-escalation path for ordinary users. Every claim cites a file and line.
3. The alternate access path inventory covers FTPD, HTTPD, mvsMF, libufs used directly, and direct data set access to UFS backing data sets under the default profiles. For each: the path, its current default state, how to restrict it, and the evidence.
4. A negative test plan for two ordinary users plus an admin (spec §6), with test IDs, preconditions and expected denials.
5. A threat model draft covering the spec §3.4 list, each threat mapped to a mitigation hypothesis or marked "open".
6. A clear feasibility verdict per mechanism: feasible / infeasible / unknown, with the experiment that would settle each "unknown".

## Escalation triggers
Evidence that default MVS/CE lets an ordinary user gain authorization or read other users' data → stop, write it up privately for the human, and do not publish details outside the repo. Any proposal for new authorized code goes to the human for decision.

## Handoff
- Blocked 2026-11-30 (coordinator): while reading the pinned RAKF and Sysgen sources, the card's escalation trigger was met (documented evidence, not run on a guest). Per the trigger, the details went to the human privately first. No guest used, no profiles changed. Note: Sysgen installs RAKF v2.1.0 (941b07dc, as locked), not v2.0.0 as "Inputs" says (sysgen-pins P-2).
- Unblocked 2026-11-30 (human decision, recorded by the coordinator): document the findings in the repository; the human handles upstream communication; the default-access findings are upstream platform defaults and not OSE's responsibility, so the audit continues with them as inputs ("upstream default, out of OSE scope" in the threat model). Recorded as UD-1 (universal data set READ), UD-2 (UFS home disks readable directly, bypassing UFSD) and UD-3 (SVC 244: what it grants, who holds it, fail-open conditions; no IPL window observed) in `docs/research/2026-11-30-identity-audit.md`. Read-only guest confirmation of UD-2 not decided and not run.
- Implemented 2026-12-01 (coordinator). Acceptance items:
  1. Identity mechanisms M-1..M-8, each with evidence, confidence, trust assumption and how it can be subverted.
  2. SVC 244 is UD-3: what it grants, who holds it, when it fails open, and that no IPL window was seen. UD-4 adds that RAKF's RACHECK permits when no ACEE exists. No path for an ordinary user was found: batch jobs get PROD, started tasks get STC. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
  3. Alternate paths A-1..A-9: FTPD, HTTPD static files, mvsMF, libufs, direct data sets, CSA in flight, batch PROD, DASD volumes, host files.
  4. Negative test plan in `tests/security/PLAN.md`: platform baseline NEG-PL, plus identity, filesystem, malformed-request and audit tests for two ordinary users and an admin. The second ordinary user must be created on the disposable image.
  5. Threat model draft in `docs/research/2026-12-01-threat-model-draft.md`: T-1..T-12, each mapped to a hypothesis, "open", or "upstream default, out of OSE scope".
  6. Feasibility verdicts. No unprivileged mechanism exists. M-5 (OSE user SVC entry) is feasible and the best candidate; M-4 (trusted authorized broker) is feasible with conditions. Both are new authorized code, so they go to the human, per the card. E-1, E-3 and E-5 are designed to settle the unknowns.
- Changed files / commits: `docs/research/2026-11-30-identity-audit.md`, `docs/research/2026-12-01-threat-model-draft.md`, `tests/security/PLAN.md`, `docs/research/README.md`, `docs/status.md`, this card, `tasks/usage.jsonl`; commits 1d7409d, b689743 and the implementation commit.
- Commands run, RC, evidence paths (1d7409d, docs only): `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK. No guest run.
- Checks (implementation commit): `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; password scan of the three new documents: 0 matches.
- Tests not run and why: no guest work. The read-only experiments E-1, E-3 and E-5 need the human's approval and a lease. The negative tests are design only, because the card forbids running them. The audit is source and configuration reading at the pins, plus one observed IPL log from OSE-003. The FTPD, HTTPD and mvsMF behaviour cited was read in the code, not run.
- Decisions / ADRs: none taken. Needed from the human:
  1. Whether OSE may build new authorized code for a trusted entry (M-5 SVC or M-4 broker). Without one, OSE cannot meet spec §3.2/§3.4 "identity from verified context".
  2. Whether an authorized resource manager is acceptable (threat model T-5, T-7).
  3. Whether E-1, E-3 and E-5 may run read-only on a disposable leased guest.
  4. Whether the NEG-PL baseline may be run later; it is a negative test.
  An ADR should follow decision 1, from OSE-010.
- Known defects / blockers: open items:
  - A-8: whether a volume-level read bypasses the data set profiles;
  - RACDEF without an ACEE was not analysed;
  - HTTPD static files appear to need no authentication (from the code, not run).
  The upstream defaults UD-1..UD-4 are out of OSE scope by human decision.
- Next action: independent review, high tier and human (security-critical). Then the human's decisions above.
- Usage/cost if available:
## Independent review and gate result

### E-5 focused independent review — 2026-12-01

Reviewed `b4e90f1..61dd82a` on `review/OSE-007-E5`: **changes requested**. The two saved runs support the stated identities for the tested card shape, and the probe reads its own PSAAOLD/ASCB/ASXB/ACEE fields without reading `ASXBPSWD`. The six cited evidence hashes match the local files. The following findings concern evidence handling and precision, not the observed job identities.

- **R07-E5-1/P2 — raw credential-bearing evidence survives an error.** `tests/experiments/e5/run-e5.sh:56-63` copies guest output into `RUN_OUT/raw` and writes `console.txt` before running the redactor. `tests/experiments/e5/analyze.py:72` deletes `raw` only after every read, redaction and write succeeds. A failed copy, decode, write or analysis leaves unredacted files under persistent `artifacts/evidence`; an analysis failure also bypasses the console credential check. Use a cleanup trap that removes raw files on every exit and verify/redact console output before retaining it. Then test the failure path with synthetic credentials and output.
- **R07-E5-2/P3 — the probe summary includes printed source code.** `tests/experiments/e5/analyze.py:57-59` collects every `E5OUT` substring in `prt00e.txt`, including the JCL listing's REXX `say` statements. `summary.json` for run 2 has those statements under `MVSCE02A`, before the actual output. Restrict the summary to the probe's output section or label source lines separately. The actual output at `prt00e.txt:414-419` and `:291-296` supports the note's two identity results.
- **R07-E5-3/P3 — two conclusions generalize beyond these runs.** `docs/research/2026-12-01-e5-tso-submit-identity.md:31,34` says no identity propagates from an internal-reader submitting job and describes ACEE placement for ordinary batch jobs. These runs establish those facts for the two no-credential cards tested on this guest. Qualify both statements to that scope; keep other reader/card paths and ACEE placement open.

No guest run, negative test, profile change, upstream contact, merge or push was performed in this review. Human security review remains required.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check b4e90f1..61dd82a` RC 0; review diff check RC 0. `tasks/usage.jsonl` parses. Changed-file scan found no literal password value; credential operands are placeholders or prose. A synthetic analysis refusal (pre-existing output directory, fake credentials) returned RC 1 and left its raw file in place, confirming R07-E5-1 without using a guest or real secret. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: RC 0, 241 tests OK, 13 skips, 395.116 s (`artifacts/evidence/review-ose-007-e5-host-tests-unsandboxed.txt`, ignored). An initial sandboxed suite attempt failed because its local Git-clone tests could not access temporary repositories; it is not a product test result.

### Round r1 — 2026-12-01, independent high-tier review

**Changes requested** for `ec829b2` against `fee70f1`. The source-backed UD-1..4 findings, the no-ACEE RACHECK branch, SVC 244 grants/fail-open branches, the original IPL ordering log, and the M-1..8/A-1..9/T-1..12 inventory were checked at the locked pins. No concrete ordinary-user route to an address space without an ACEE was found in the read-only review. This is not a claim that the negative tests or guest experiments ran. Findings:

- **R07-1/P2 — TSO SUBMIT baseline is wrong.** `tests/security/PLAN.md:35` expects a no-`USER=` job submitted from TSO to run as PROD, and the audit treats installation of ZP60034 as unknown (`docs/research/2026-11-30-identity-audit.md:189-195, 219, 233`). The pinned Sysgen lists ZP60034 among applied usermods (`sysgen.py:47-52, 1732-1750`); its source inserts `USER=` and `PASSWORD=` on eligible TSO-submitted job cards (`usermods/ZP60034.jcl:78-138`); RAKF README:649-665 says this exit is installed by default on MVS/CE/Sysgen. OSE-003 `sysgen-attempt-1.log:9655-9683` records five RC 0000 steps applying it. Distinguish a raw card/internal-reader job from a TSO SUBMIT job, correct the expected identity and negative-test oracle, and keep E-5 as a runtime confirmation of exit operation. Account for the automatic job-card credential insertion in T-11 without recording a password value.
- **R07-2/P2 — caller-key copying is not pointer validation.** T-2 (`docs/research/2026-12-01-threat-model-draft.md:34`) describes switching to the caller's key around a copy as its buffer defense, while NEG-MR-02 (`tests/security/PLAN.md:71`) allows a protection exception as the expected handling of a key-0 source pointer. Storage protection does not by itself reject reads from fetchable common/key-0 storage (OSE-005 U-2.7). Specify an explicit address-range, ownership, access-direction and storage-key validation rule before any trusted copy, and make the negative test require rejection of foreign/key-0 pointers even when a read would succeed.
- **R07-3/P3 — HTTPD citation and traversal rationale.** A-2 (`docs/research/2026-11-30-identity-audit.md:228`) infers public static access from `httpget.c` alone and attributes containment to UFSD treating `..` literally. The pinned HTTPD applies `auth_gate` before static serving (`src/httppc.c:65-88, 275-313`); an unmatched path is public by default (`:284-295`), and `src/httpopen.c:18-21` explicitly rejects `..`. Cite that actual gate and path check, and state that a configured `LOC=` route can require authentication.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check fee70f1..ec829b2` RC 0. `python -m unittest discover -s tests/host` first ran in the sandbox and returned RC 1 (64 failures, 2 errors; Git Bash subprocesses returned Windows DLL initialization status `3221225794`); rerun with Git Bash on PATH outside the sandbox returned RC 0, **241 tests OK, 13 deliberate skips**, in 403.912 s. Logs: `artifacts/evidence/review-ose-007-r1/host-tests*.txt` (ignored). Cloned the eight source trees locally at the exact lock commits; RAKF was archived with `core.protectNTFS=false`, excluding `AUX`. No guest, negative test, profile change, upstream contact, merge or push. Existing published default credentials are cited in the draft; the added lines contain no new credential. Human review remains mandatory after rework.

### Rework after review r1 — 2026-12-01 (coordinator)

All three findings addressed (documents only). Ready for a focused re-review.

- **R07-1 (TSO SUBMIT identity).** Confirmed: the pinned Sysgen applies ZP60034. It is in `sysgen.py:51`, and the OSE-003 apply job ended with all steps RC 0000 (`artifacts/evidence/ose-003/rework-r1/sysgen3/sysgen-attempt-1.log:9753-9780`; the review's path `negative-pin/…:9655-9683` does not exist on the author's machine). Changes:
  - M-8 now describes the exit's conditions and its source of identity (`ZP60034.jcl:197-230`). The user ID is the ACEE's, and the clear-text logon password is copied from the TSB.
  - M-8 distinguishes TSO SUBMIT (runs as the submitter) from the card or internal reader without the exit (runs as PROD). Sysgen's `finalize.jcl:139` comment is reconciled as a hypothesis. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
  - UD-4, M-4 and A-7 are corrected to match.
  - E-5 is now a runtime confirmation with two variants and a password count.
  - In the plan, NEG-PL-05 is split into 05a (TSO SUBMIT runs as user A, SVC 244 refused), 05b (reader job runs as PROD, refused) and 05c (count the password in spooled JCL). *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
  - T-11 now covers the exit's automatic password insertion. No password value is recorded; the MVP default credential is now described, not quoted.
- **R07-2 (pointer validation).** The threat model gains rule P-1..P-7:
  - shape and 24-bit wrap;
  - not in the PSA or any common area;
  - inside the caller's private area;
  - the ISKE key of every block equals the caller's key, in both directions;
  - pages resident first;
  - copy once into server storage;
  - recovery turns faults into EFAULT.

  T-2 points to it and says why a copy in the caller's key is not enough. NEG-MR-02 now requires rejection with EFAULT before any data moves, for every readable common or key-0 target, for the caller's own ACEE and LSQA, and for page 0, wrap and key mismatch.
- **R07-3 (HTTPD).** A-2 now cites:
  - the uniform `auth_gate` (`httppc.c:65-88`);
  - "unmatched path is public" (`:284-295`);
  - the shipped routes, only `/zosmf/*` (`httpd/samplib/httpprm0:121-124`, which Sysgen copies, `mvslovers.py:826-841`);
  - the explicit `..` rejection (`httpopen.c:20-21`), replacing the UFSD rationale;
  - that a `LOC=` route with `AUTH=` requires authentication.

  A-3 now cites `AUTH=TOKEN` on `/zosmf/*`.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; password scan of the changed documents: 0 matches. No guest run.

### Round r2 — 2026-12-01, focused independent high-tier review

**Changes requested** for `4915585` against `9fd82f3`. R07-3 is closed: A-2 now cites HTTPD's actual `auth_gate`, public unmatched routes and explicit `..` rejection, and A-3 identifies the token-gated REST route. The corrected OSE-003 Sysgen evidence path exists and records five RC 0000 steps for ZP60034. UD-4, M-4, A-7, E-5, NEG-PL-05a/b/c and T-11 generally agree on TSO SUBMIT versus a raw reader job. Treating the contradictory `finalize.jcl:139` comment as a hypothesis is appropriate. Two issues remain:

- **R07-4/P2 — M-8 overstates when PROD is assigned.** `docs/research/2026-11-30-identity-audit.md:200-210` says every TSO SUBMIT for which *any* exit condition fails, and every job bypassing the exit, runs as PROD. ZP60034 explicitly skips insertion if the card already names `USER=` or `PASSWORD=` (`sysgen/usermods/ZP60034.jcl:349-359`); a card with valid explicit credentials can therefore run under that named user. Narrow the PROD statement to a job that actually reaches JES2 without usable identity, and make NEG-PL-05a's preconditions state the relevant exit-eligible card and logon conditions. Keep E-5 as runtime confirmation, not evidence that every TSO submission takes the same path.
- **R07-5/P2 — P-4 checks the wrong address and key granularity.** `docs/research/2026-12-01-threat-model-draft.md:51-55` proposes `ISKE` for every “2 KB block or page” of a virtual caller buffer, then claims no validation-to-copy gap. At the pinned MVS macro, `AMDSADM2.macro:2411-2423` describes 2 KB keys and uses `LRA` to translate a virtual address before `ISK`. Pinned Hercules `control.c:1373-1405,1522-1543` treats `ISK` as a real 2 KB operation and `ISKE` as a real 4 KB operation; `skey.h:122-133` keeps the first half's access key when combining a double-keyed 4 KB block. As written, P-4 can inspect a different real frame or miss the second 2 KB key. P-5's touch-only option also does not hold a page resident through P-4 and the copy, so P-6's no-gap claim is unproven. Specify a verified virtual-to-real translation and 2 KB key check under a proven residency/serialization rule, or mark this protection unresolved and withhold the “enough to reject” conclusion. Anchor P-2's private-area bounds to pinned `CVT.macro:910` (`CVTGDA`) and `IHAGDA.macro:30-31` (`PASTRT`, `PASIZE`) before using them. NEG-MR-02's stricter EFAULT oracle is correct as a target, but the current rule does not establish it.

The rest of the document diff does not change the prior audit's conclusion. No concrete ordinary-user route to an address space without an ACEE was found in this read-only re-review. No guest, negative test, profile change, upstream contact, merge or push.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 9fd82f3..4915585` RC 0; `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox, RC 0, **241 OK, 13 skips**, 436.995 s (`artifacts/evidence/review-ose-007-r2/host-tests.txt`, ignored). A scan of all six changed files found three pre-existing references to the published default password and **zero newly added password values**; no private-key or token marker was added. The review records have no password value.

### Rework after review r2 — 2026-12-01 (coordinator)

Both findings addressed (documents only); R07-3 closed by r2. Ready for a focused re-review.

- **R07-4 (M-8 PROD statement).** Confirmed: ZP60034 skips any card that names `USER=` or `PASSWORD=` (`ZP60034.jcl:349-359`). M-8 now derives the job's identity from the card that reaches JES2:
  - explicit credentials run as the named user;
  - an eligible TSO SUBMIT runs as the submitter;
  - only a card with no identity, and no exit-supplied one, runs as PROD. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*

  The subversion bullet is narrowed to match. E-5 is limited to confirming the eligible path. NEG-PL-05a now lists the exit-eligibility preconditions: TSO logon with a password, ACEE and RAKF-defined, no `USER`/`PASSWORD` keyword, room for a comma, and the TSO SUBMIT command.
- **R07-5 (P-4 key granularity, residency).** Confirmed against `AMDSADM2.macro:2411-2423` (`LRA` then `ISK`) and the reviewer's Hercules citations. Changes to the rule:
  - P-4 now describes keys on 2 KB real blocks, with `LRA` then `ISK` per 2 KB block, and never `ISKE`.
  - P-5 says touching does not keep a page resident. `PGFIX` held through the copy is the candidate, with its open questions listed.
  - P-6's "no time-of-check to time-of-use gap" is conditional on P-5.
  - **P-4 to P-6 are marked unresolved**, and the claim that the rule is enough to reject every foreign or key-0 pointer is withheld until an ADR and a guest test. NEG-MR-02 stays as the target oracle.
  - P-2 is now anchored to `CVTGDA` (`CVT.macro:910`) and GDA `PASTRT`/`PASIZE` (`IHAGDA.macro:30-31`): private area only, with page 0 rejected explicitly until checked.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; password scan of the changed documents: 0 new values. No guest run.

### Round r3 — 2026-12-01, focused independent high-tier review

**Changes requested** for `c8c7d15` against `3bb6c79`. R07-5 is closed for this design-only audit: P-4 uses `LRA` then `ISK` per real 2 KB block and excludes `ISKE`, matching pinned `AMDSADM2.macro:2411-2423` and Hercules `control.c`/`skey.h`. P-5 names `PGFIX` held through copy but lists the open residency and reuse questions; P-4..P-6 and the sufficiency claim are explicitly unresolved. P-2 cites `CVTGDA`, `PASTRT` and `PASIZE`. NEG-MR-02 remains a future target, not a result. NEG-PL-05a lists the exit's eligibility conditions, and E-5 is limited to that path. The rest of the diff does not change the audit's meaning. One narrow identity error remains:

- **R07-6/P2 — distinguish partial credential operands.** `docs/research/2026-11-30-identity-audit.md:202` says a card naming **either** `USER=` or `PASSWORD=` is verified as the user it names. ZP60034 skips insertion if it sees either keyword (`sysgen/usermods/ZP60034.jcl:349-359`), but a `PASSWORD=`-only card names no user. Pinned RAKF branches on a missing userid before checking the password (`SRCLIB/ICHSFR00.hlasm:437-451`), then selects the default batch identity (`:555-598`). A `USER=`-only card likewise has no general guarantee of successful verification; RAKF's password check follows at `:448-451`. Limit the first case to a valid explicit `USER=`/`PASSWORD=` pair, and classify partial or malformed credentials from their actual RAKF outcome instead of promising a named user. Keep the eligible TSO and no-identity cases distinct.

No concrete ordinary-user route to an address space without an ACEE was found in the read-only review. No guest, negative test, profile change, upstream contact, merge or push. Human security review is still required after rework.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 3bb6c79..c8c7d15` RC 0; `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox, RC 0, **241 OK, 13 skips**, 485.623 s (`artifacts/evidence/review-ose-007-r3/host-tests.txt`, ignored). Scanning all six changed files found three pre-existing references to the published default password and **zero newly added password values**; no new private-key or token marker. The review records have no password value.

### Rework after review r3 — 2026-12-01 (coordinator)

- **R07-6 (partial credentials).** Confirmed in RAKF's RACINIT (`ICHSFR00.hlasm:437-598`). M-8 now classifies cards that name a keyword by their RAKF outcome:
  - only a **valid `USER=`/`PASSWORD=` pair** runs as the named user;
  - `USER=` with a wrong password, `USER=` without a password, and an unknown user are rejected (`:477-485`, `:450-451`, `:443-445`), and the job does not run;
  - a **`PASSWORD=`-only** card takes the no-userid branch and runs as PROD (`:437-439, 555-598`). The ZP60034 exit skipped it, so it is not the submitter either. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*

  The no-identity case now includes the `PASSWORD=`-only card. The eligible TSO case is unchanged. The plan adds NEG-PL-05d for the three partial cards. The assumption that job initiation passes the card's operands to RACINIT is labelled documented, not observed. *[Superseded 2026-12-01 (R07-4, R07-7, R07-9, R07-10): a job's identity follows its card. PROD is documented only for a card naming neither `USER=` nor `PASSWORD=` with no exit-supplied identity; the `PASSWORD=`-only outcome, including whether it gets an ACEE at all, is unresolved. Current text: identity audit UD-4 and M-8.]*
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; no password values added. No guest run.

### Round r4 — 2026-12-01, focused independent high-tier review

**Changes requested** for `1cb83a5` against `4655009`. R07-6's code-path distinction is substantially corrected: at the pinned RAKF commit, `ICHSFR00.hlasm:437-451, 477-488, 555-598` branches on absent or unknown userid, missing or wrong password, and the no-userid batch default as described. The valid explicit pair and eligible TSO cases remain distinct. The diff changes only the M-8 classification, NEG-PL-05d and their records; the rest of the audit's meaning is retained. One evidence gap remains:

- **R07-7/P2 — partial JOB-card outcomes are an untested inference.** `docs/research/2026-11-30-identity-audit.md:201-210` calls the assumption that job initiation passes the card's operands to RACINIT “documented, not observed” and concludes that a `PASSWORD=`-only card runs as PROD while `USER=`-only and wrong-password cards are rejected. The pinned RAKF source proves those branches **conditional on the RACINIT parameter list it receives**. Its `README.md:649-655` documents that a named batch user needs `USER=` and `PASSWORD=`, but it does not document how JES2 passes each partial JOB card to RACINIT, or whether JES2 rejects one before that call. Label the partial-card outcomes as hypotheses until primary JES2 evidence or a permitted guest run resolves them. In `tests/security/PLAN.md:38`, NEG-PL-05d should treat those outcomes as predictions to check; its precondition “user A eligible as in 05a” contradicts 05a's no-keyword condition because each 05d card contains a credential keyword. State the common TSO logon preconditions separately and note that the exit skips these cards. Clarify that “no password printed” constrains collected evidence, since T-11 leaves raw spool exposure open.

No concrete ordinary-user route to an address space without an ACEE was found in this read-only review. No guest, negative test, profile change, upstream contact, merge or push. Human security review remains required after rework.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 4655009..1cb83a5` RC 0; `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox, RC 0, **241 OK, 13 skips**, 421.564 s (`artifacts/evidence/review-ose-007-r4/host-tests.txt`, ignored). Scanning all five changed files found three pre-existing references to the published default password and **zero newly added password values**; no new private-key or token marker. The review records have no password value.

### Rework after review r4 — 2026-12-01 (coordinator)

- **R07-7 (partial-card outcomes are inference).** Agreed. No source read documents how JES2 and job initiation pass a partial job card to RACINIT, or whether JES2 rejects one first. Changes:
  - M-8 now labels the partial-card outcomes as **hypotheses**, conditional on the RACINIT parameter list. Only the full valid pair is the documented case (`README.md:649-655`).
  - NEG-PL-05d's precondition no longer says "eligible as in 05a". It states the common TSO preconditions (05a (a), (b), (d)) and that the exit skips these cards, because each card carries a credential keyword.
  - Its outcomes are **predictions to check**, recorded whichever way they fall.
  - "No password printed" is narrowed to the evidence the test collects. Raw spool exposure stays open under T-11 and NEG-PL-05c.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; no password values added. No guest run.

### Round r5 — 2026-12-01, focused independent high-tier review

**Changes requested** for `3f2df3e` against `5718584`. NEG-PL-05d now gives the correct exit-skip precondition, marks its outcomes as predictions, and limits its password constraint to collected evidence while leaving raw spool exposure open under T-11. M-8's new opening paragraph distinguishes the documented full valid pair from hypotheses about partial cards, but a later summary still undoes that qualification:

- **R07-8/P2 — M-8 reasserts an unverified partial-card outcome.** `docs/research/2026-11-30-identity-audit.md:210` includes a `PASSWORD=`-only card among jobs that “reach JES2 without a usable identity” and says **only they run as PROD**. Line 214 labels the whole M-8 discussion “Confidence: documented.” Those statements treat the partial-card JES2/RACINIT mapping as settled despite lines 201 and 208 expressly calling it a hypothesis. Qualify line 210's `PASSWORD=`-only case and scope the confidence statement to what the pinned sources document; leave the partial-card outcome open until primary JES2 evidence or a permitted guest run resolves it.

The other changed text updates only the r4 handoff and status. No concrete ordinary-user route to an address space without an ACEE was found in this document review. No guest or negative test ran; no profile change, upstream contact, merge or push. Human security review remains required after rework.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 5718584..3f2df3e` RC 0. A changed-file scan found no added password value. `python -m unittest discover -s tests/host` with Git Bash on PATH first ran in the sandbox, RC 1 (241 tests, 64 failures and 2 errors: Git Bash/local clone fixture processes could not start; `artifacts/evidence/review-ose-007-r5/host-tests.txt`). Repeated outside the sandbox with the same command and Git Bash on PATH: **RC 0, 241 OK, 13 skips**, 480.492 s (`artifacts/evidence/review-ose-007-r5/host-tests-escalated.txt`). Both logs are ignored local evidence.

### Rework after review r5 — 2026-12-01 (coordinator)

- **R07-7 remainder (M-8 wording).**
  - The no-identity bullet and the subversion bullet no longer fold in the `PASSWORD=`-only card or says "only they run as PROD". It states PROD for cards without credential keywords as documented (`rakf/README.md:635-652`), and the `PASSWORD=`-only PROD outcome as a hypothesis.
  - The single "documented" confidence line is split per case:
    - documented: ZP60034 applied and what it inserts, the valid pair, and no-keyword PROD;
    - hypothesis: all partial cards, and the `finalize.jcl:139` reading;
    - not observed: the exit at runtime.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; no password values added. No guest run.

### Round r6 — 2026-12-01, focused independent high-tier review

**Changes requested** for `8f29bb3` against `446acfb`. The edited M-8 no-identity bullet (`:210`) and subversion bullet (`:221`) now mark the `PASSWORD=`-only PROD outcome as a hypothesis. The confidence block (`:214-217`) separates documented, hypothetical and unobserved claims. The author diff otherwise updates only the handoff and status. A scan of the full audit, threat model and security plan found one remaining class of unqualified statements:

- **R07-9/P2 — “without `USER=`” still implies the partial-card outcome is settled.** `docs/research/2026-11-30-identity-audit.md:95,144,260`, `docs/research/2026-12-01-threat-model-draft.md:16` and `tests/security/PLAN.md:16` state or label jobs without `USER=` as PROD/PRDGROUP. The phrase includes a `PASSWORD=`-only card, whose JES2-to-RACINIT handling M-8 now correctly marks as a hypothesis. Narrow these statements to a card with neither credential keyword and no exit-supplied identity, or explicitly qualify the partial-card case. This matters particularly in UD-4 and M-4, where the PROD premise supports the argument that ordinary batch users cannot reach a no-ACEE address space.

No concrete ordinary-user route to an address space without an ACEE was found in this document review. No guest or negative test ran; no profile change, upstream contact, merge or push. Human security review remains required after rework.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 446acfb..8f29bb3` RC 0. A changed-file scan found no added password value. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: **RC 0, 241 OK, 13 skips**, 435.868 s (`artifacts/evidence/review-ose-007-r6/host-tests.txt`, ignored local evidence).

### Rework after review r6 — 2026-12-01 (coordinator)

- **R07-9 ("without `USER=`" implies the partial-card outcome).** This time every statement of the claim was swept across the audit, the threat model and the plan, not only the lines cited. Changes:
  - **Cited lines.** Audit 95 (UD-4), 144 (M-4) and 260 (A-7), threat model 16, and plan 16 now say "a card that names neither `USER=` nor `PASSWORD=`" and mark the `PASSWORD=`-only case as unresolved.
  - **Found by the sweep.** Audit 188 (M-8) and 246 (E-5), and plan 35 and 36 (NEG-PL-05a/b), were narrowed the same way.
  - **UD-4.** It now states the consequence openly. Whether job initiation calls RACINIT for a `PASSWORD=`-only card is unverified. If it did not, that job would have no ACEE and would pass SVC244. Nothing points to this, but it is not excluded. NEG-PL-05d (i) settles it, and the plan now says to stop and report privately if it happens.

  The "batch PROD" summaries (threat model T-9, status, card) name the A-7 path and make no claim about partial cards; they are unchanged.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; no password values added; sweep `grep "without .USER="` over the three documents leaves only the hypothesis bullet in M-8. UD-3 classification also qualified. No guest run.

### Round r7 — 2026-12-01, focused independent high-tier review

**Changes requested** for `99d91fc` against `20519dd`. R07-9 is closed in the current audit, threat model and security plan: the edited descriptions restrict documented PROD to a card with neither credential keyword and no exit-supplied identity, while the `PASSWORD=`-only outcome remains unresolved. The NEG-PL-05d oracle remains a prediction. A repository-wide tracked-file scan found a stale claim in the shared history:

- **R07-10/P2 — old status and handoff prose still states the partial-card result as fact.** `docs/status.md:364` says a `PASSWORD=`-only card runs as PROD; `tasks/OSE-007-rakf-ssi-identity-audit.md:154-156` says the same and calls the card-to-RACINIT mapping documented. These were the r3 author's then-current conclusions, superseded by r4/r5, but remain unqualified statements in the repository. `docs/status.md:333` also says TSO-submitted jobs run as the submitter without restricting that to exit-eligible cards, and the card's acceptance summary at `tasks/OSE-007-rakf-ssi-identity-audit.md:45` says batch jobs get PROD without case limits. Preserve the dated review history while marking these claims superseded or qualifying them in place, so a repository search cannot mistake them for current security conclusions. No other current audit, threat-model or plan statement found in the full tracked-file scan settles the partial-card case.

No concrete ordinary-user route to an address space without an ACEE was found in this document review. No guest or negative test ran; no profile change, upstream contact, merge or push. Human security review remains required after rework.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 20519dd..99d91fc` RC 0. A changed-file scan found no added password value. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: **RC 0, 241 OK, 13 skips**, 487.700 s (`artifacts/evidence/review-ose-007-r7/host-tests.txt`, ignored local evidence).

### Rework after review r7 — 2026-12-01 (coordinator)

- **R07-10 (dated entries still state the partial-card outcome as fact).** The whole repository was swept for dated author entries that state a since-corrected PROD rule as fact:
  - the two cited: status r3 entry, card r3 rework;
  - seven more:
    - status: the OSE-007 implemented summary, and the r1 and r2 rework entries;
    - card: the implemented handoff item 2; r1 rework lines on M-8 and NEG-PL-05; the r2 rework line on PROD.

  Each now carries an inline *[Superseded 2026-12-01 …]* marker pointing to UD-4 and M-8. The original text is kept, following the convention to append rather than rewrite. Reviewer findings that quote the old wording are review records and stay unchanged. The current audit, threat model and plan were already closed by r7.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; no password values added. No guest run.

### Round r8 — 2026-12-01, focused independent high-tier review

**Changes requested** for `6da5899` against `d2bd645`. All nine dated author entries in `docs/status.md` and this card that assert a since-corrected PROD or partial-card rule now carry an inline superseded marker. Reviewer findings that quote old wording were excluded as requested. The current audit, threat model and security plan still keep partial cards unresolved. One dated author entry elsewhere in the tracked repository remains:

- **R07-11/P3 — the usage ledger still carries old author classifications.** `tasks/usage.jsonl:80`, the coordinator's attempt-4 note, ends its partial-card classification with `PASSWORD-only=PROD` and has no superseded qualifier. The attempt-3 note at `:78` gives the earlier three-way shorthand “explicit creds / eligible SUBMIT / PROD” without the later partial-card qualification. These are author statements, not excluded reviewer findings. Keep the historical attempts and metrics intact, but mark those notes superseded by the current M-8 classification, or append explicit corrections keyed to both attempts. This closes the repository-wide record without altering the evidence of what the coordinator reported then.

No concrete ordinary-user route to an address space without an ACEE was found in this document review. No guest or negative test ran; no profile change, upstream contact, merge or push. Human security review remains required after rework.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check d2bd645..6da5899` RC 0. A changed-file scan found no added password value. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: **RC 0, 241 OK, 13 skips**, 451.915 s (`artifacts/evidence/review-ose-007-r8/host-tests.txt`, ignored local evidence).

### Rework after review r8 — 2026-12-01 (coordinator)

- **R07-11 (usage ledger).** The two coordinator notes that state a superseded identity classification now end with a *[Superseded 2026-12-01 …]* qualifier pointing to UD-4 and M-8:
  - `tasks/usage.jsonl` attempt 3 (line 78);
  - `tasks/usage.jsonl` attempt 4 (line 80).

  Their attempt numbers, dates, metrics and original wording are unchanged.
- **Completeness.** Every tracked file was searched, with `git ls-files` and grep for `PROD`, `PASSWORD=-only`, `PASSWORD-only`, `partial card`, `no-userid` and `without USER=`. Every coordinator statement of a partial-card or PROD classification is now in one of these states:
  - current and qualified: the audit, the threat model and the plan;
  - marked superseded: 9 status and card entries, plus these 2 ledger notes;
  - stating only finding IDs or hypotheses.

  Reviewer findings that quote old wording are review records and are excluded. The other OSE-007 coordinator ledger notes (attempts 1, 2 and 5 to 8) were read in full: they name findings or hypotheses and make no superseded claim.
- **Checks.** `python scripts/check_repo.py` rc 0 OK; `git diff --check` clean; `python -m unittest discover -s tests/host` rc 0, 241 tests OK; ledger re-parsed as valid JSON; no password values added. A regex check over every tracked `.md`, `.jsonl`, `.txt` and `.py` file, for coordinator lines asserting a PROD or partial-card outcome without a qualifier, flagged only three lines. All three describe the sweeps or the open case, and none asserts an outcome. No guest run.

### Round r9 — 2026-12-01, focused independent high-tier review

**VERIFIED** for `83dc42f` against `5ac8bdb`, at the documents-only scope. R07-11 is closed: the coordinator's attempt-3 and attempt-4 notes in `tasks/usage.jsonl` retain their original text and every non-note field, and each has one superseded qualifier pointing to current UD-4/M-8. All nine previously marked status/card author entries remain marked. A scan of all tracked files found no unqualified current or dated coordinator claim that the `PASSWORD=`-only outcome is settled. Reviewer findings quoting former wording are historical review records and were excluded as requested. The current audit, threat model and security plan keep partial cards unresolved. No other meaning changed in the author diff.

No concrete ordinary-user route to an address space without an ACEE was found in this document review. No guest or negative test ran; no profile change, upstream contact, merge or push. Human security review and the human decision about authorized code remain required.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 5ac8bdb..83dc42f` RC 0; `tasks/usage.jsonl` parses as JSONL, and attempts 3 and 4 retain the original note as a prefix and all non-note fields equal. Changed-file scan: zero added password values; the three credential-assignment text matches are operand names in the superseded qualifiers, not values. `python -m unittest discover -s tests/host` with Git Bash on PATH, outside the sandbox: **RC 0, 241 OK, 13 skips**, 454.899 s (`artifacts/evidence/review-ose-007-r9/host-tests.txt`, ignored local evidence).

### Human decision: trusted entry — 2026-12-01

The human chose **M-5 (an OSE user SVC as the only way in)** as the mechanism for an unforgeable caller identity (identity audit M-5 and feasibility verdicts). Recorded by the coordinator. The decision covers the following:

- It selects the mechanism. It does not approve any code. Spec §3.2 still applies: "No new SVC or authorized code until reviewed." Design, interface contract and threat model come first, with independent high-tier review and human approval, before any implementation card.
- M-4 (authorized broker) is not pursued. Its experiment E-3 is no longer needed for the decision.
- M-5's stated limits carry forward unchanged:
  - identity is per address space (no TCB-level ACEE);
  - any caller that is already authorized, including through SVC 244 (UD-3), can change its own ASXBSENV and so present another identity.
- Not decided here:
  - the authorized resource manager;
  - read-only experiments E-1 and E-5;
  - the NEG-PL baseline, including NEG-PL-05d (i);
  - the SVC number, its installation on a guest, and scheduling relative to OSE-008 and OSE-010.
- Follow-up: card OSE-017 (M-5 design), proposed on its own branch.

### Post-merge: E-5 results carried in — 2026-12-01 (coordinator)

At the human's request, the E-5 results (`2026-12-01-e5-tso-submit-identity.md`) were carried into the merged documents as inline update markers plus a dated results section:
- the identity audit: UD-4, the control-block paragraph, M-4 confidence, M-8, the feasibility table, the E-1/E-5 rows and A-7;
- the threat model: T-11 and open decision 3;
- the plan: batch default, NEG-PL-05a/b/c, and the note before NEG runs.

What is now observed: TSO SUBMIT of a card with neither keyword runs as the submitter; the internal reader without it runs as PROD; no password appears in printed output. Still open: partial cards, card reader and RJE, the TSO ACEE and storage keys (E-1), and the spool data set. Branch `exp/OSE-007-E5-tso-submit`; needs independent review before merge.

Also at the human's request: the control-block row "Cross-memory services | absent" and M-7's evidence are qualified (OSE-008 R08-1): the macros are not in maclib370, and OS-level absence is a hypothesis.

### E-5 rework after review — 2026-12-01 (coordinator)

The review record (`292f2ba`) was merged into `exp/OSE-007-E5-tso-submit` (`5dc7082`); both sides of the appended status and ledger entries were kept. That review covered `b4e90f1..61dd82a`. The later carry-over commits `dc1033d` and `7071f34` were not in its range and need review too.
- **R07-E5-1.** Raw output, the console included, lives only in `RUN_OUT/raw`. The EXIT trap in `tests/experiments/e5/e5-cleanup.sh` removes it on every exit and then chains to `guest_lease_end`. `analyze.py` writes to `OUT.partial`, renames it only on success, and deletes raw on every exit. The separate console check is gone. `tests/experiments/e5/test_e5_redaction.py`, with fake credentials only, has 8 tests:
  - success: redaction and counts, and raw removed;
  - probe filtering;
  - failure with an existing output directory (the reviewer's reproduction);
  - failure with missing credentials;
  - failure with a leftover partial directory;
  - the trap after `false`, after `exit 7`, and after a normal exit.

  The tests found that the trap's `(exit "$rc")` aborted under `set -e` before the lease cleanup; fixed with `set +e` in the trap.
- **R07-E5-2.** Probe output is now only lines that start with `E5OUT `. The two saved summaries predate this fix, and the note now cites the printed output lines directly. The evidence itself is unchanged.
- **R07-E5-3.** The note's conclusions 2 and 5, and the matching carry-over markers (UD-4 bullet, M-4 confidence, E-1 row, results table), are narrowed to the tested jobs, card and route.
- **Checks.** See the commit. No guest ran in this rework.

### Scheduling amendment — 2026-11-27
Human direction: prioritize the reusable MVP development platform. This task remains BACKLOG until M0a acceptance recorded in OSE-014. Existing technical acceptance criteria and security requirements are unchanged; reuse the accepted platform when work starts.

### E-5 focused independent review r2 — 2026-12-01

Reviewed `61dd82a..d909921` on `review/OSE-007-E5-r2`: **VERIFIED** for the E-5 rework and the previously unreviewed carry-over and cross-memory qualifications. R07-E5-1 is closed: raw guest output, including console, is covered by the EXIT cleanup trap and by `analyze.py`'s `finally`; published output is staged and redacted. R07-E5-2 is closed: probe extraction accepts only lines beginning `E5OUT `, excluding printed REXX source. R07-E5-3 is closed: the experiment note limits the internal-reader and ACEE conclusions to the tested jobs and card path.

Every E-5 update marker in the identity audit, threat model and security plan was checked against the two saved runs. The markers identify the eligible TSO SUBMIT and one no-credential internal-reader route as observed. They leave partial cards, other readers, other exit branches, SVC 244, the TSO ACEE, storage keys, `ASXBPSWD`, and the JES2 spool data set open. The two cross-memory qualifications correctly limit absence to the pinned maclib370 inventory and retain OS-level absence as a hypothesis. The six cited evidence hashes match the saved files; both saved summaries have zero password-count groups. Applying the new probe filter to each saved printer file yields six output lines for each of the two jobs, with no printed source lines.

Checks: `python -I -m unittest discover -s tests/experiments/e5 -p "test_*.py"` with Git Bash on PATH, outside the sandbox: RC 0, 8 tests OK. An initial run without a working shell skipped three tests, and a sandboxed Git Bash run failed to launch `sh`; neither was counted as the acceptance result. `python scripts/check_repo.py` RC 0; `git diff --check 61dd82a..d909921` RC 0. No guest or negative test ran in review, no profile changed, and there was no upstream contact, merge or push. Human security ownership of the remaining open tests is unchanged.

Post-review cleanup: after confirming both E-5 containers were exited and held no lease, the reviewer acquired a separate OSE-009 lease for each volume, removed the stopped containers, removed Docker volumes `ose-e5-20261201` and `ose-e5-20261201-2`, and released the leases. A final volume listing found neither volume; lease status reported no leases on either name. No guest was started.
