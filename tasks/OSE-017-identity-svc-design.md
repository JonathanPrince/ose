# OSE-017 — M-5 identity SVC: design, interface contract and threat model
Status: REVIEW (rework r3 for R17-4..R17-8 done 2026-12-17; awaiting independent high re-review r4; ADR 0016 Proposed; implementation gate closed; proposed card VERIFIED r2)
Milestone: M3 entry (ADR 0015 decision 5.1, accepted by the human 2026-12-12)
Dependencies: OSE-007 merged (ed18270, E-5 f2f4a22); OSE-008 merged (1483b0c, EXP-007 96b641b); the interface contract part follows OSE-010 (`docs/interfaces/README.md`: `ose-*` contracts are drafted only after OSE-010) unless the human changes that order
Owner: coordinator (claimed 2026-12-17)
Risk: high (privileged code design, security boundary, cross-space ABI)
Model tier: high
Reviewer tier: high and human (security-critical; spec §3.2, §3.4)
Budget: local-only
Branch: task/OSE-017-identity-svc-design
Guest resources: none in this card. Designs may reference (a) **E-1**, a read-only probe of the caller's own ASCB/ASXB/ACEE, and (b) **E-2 / NEG-ID-02**, a **negative test** in which an ordinary user tries to store into its own ACEE/ASXB (identity audit E-2; `tests/security/PLAN.md` NEG-ID-02). Neither runs under this card. Each needs its own human approval and a disposable image under a lease, and E-2 is treated as a negative security test, not a read-only experiment.
Baseline commit: 55d0a82

## Goal and non-goals
Goal: a reviewable design for M-5, the OSE user SVC that is the only way a client reaches an OSE server, and that attaches the caller's RAKF identity taken from the system-built ACEE, never from the caller (identity audit M-5; spec §3.1, §3.2).

Non-goals:
- writing, assembling or installing any SVC, exit or authorized code (spec §3.2: "No new SVC or authorized code until reviewed");
- approving implementation. **Gate:** no implementation card for the SVC is proposed or approved while the pointer, key and residency rule (threat model P-4..P-6) is unresolved. Resolution needs pinned-source evidence (and, where a guest experiment is required, its own human approval), plus independent review. The design may carry P-4..P-6 as open items, but it cannot be marked ready for implementation while they are open (spec §3.2: validate every copy boundary);
- changing the SVC table, LPA, RAKF profiles or any guest;
- fixing upstream defaults UD-1..UD-5 (human decisions 2026-11-30 and 2026-12-01);
- the authorized resource manager (separate human decision).

## Inputs and primary references
- `docs/research/2026-11-30-identity-audit.md`: control-block table, M-5, UD-3, UD-4, **UD-5 and A-10** (an ordinary user can START a procedure through a `/*$VS` card on the internal reader; it runs under the default STC account), E-1, E-2, and the E-5 results.
- `docs/research/2026-12-01-threat-model-draft.md`: T-1..T-13 (**T-13**: operator commands from ordinary users) and the pointer-validation rule P-1..P-7 (P-4..P-6 unresolved).
- `docs/research/2026-12-01-exp007-unprivileged-start.md` (EXP-007) and `docs/research/2026-12-01-execution-model-audit.md` (OSE-008: PM-A/B/C, X-5, the STC identity in PM-B).
- `tests/security/PLAN.md`: NEG-ID, NEG-MR, NEG-PL.
- OSE-007 card: human decision 2026-12-01.
- Spec §3.1, §3.2, §3.4.
- Pinned MVS 3.8j macros (maclib370 `e85286a7`) and RAKF `941b07dc`. Not z/OS documentation (ADR-0002).
- UFSD observed interface (`docs/interfaces/ufsd-observed.md`), to decide reuse versus replacement of its transport.

## Allowed files / interfaces
- `docs/adr/NNNN-identity-svc-trusted-entry.md` (status Proposed; only the human changes it)
- `docs/interfaces/ose-identity-svc.md` (draft contract; see the dependency on OSE-010)
- `docs/research/YYYY-MM-DD-identity-svc-design.md`
- updates to the threat model draft and `tests/security/PLAN.md` (designs only, no executable negative tests)
- this card, `docs/status.md`, `tasks/usage.jsonl`

## Acceptance tests (commands and expected outcomes)
The reviewer checks that the design states, with pinned-source citations and ADR-0002 confidence labels:
1. **SVC type and residency.** Type (2/3/4), LPA or nucleus placement, how the SVC number is chosen and checked free on the pinned Sysgen, and how installation is done by trusted installation only.
2. **Identity source.** The exact path PSATOLD/PSAAOLD → ASCB → ASXB → ASXBSENV → ACEE fields used, what happens with no ACEE (must refuse: fail closed, unlike UD-4), and the stated limit that already-authorized callers (including SVC 244 holders, UD-3) can present another identity.
3. **Request ABI** per spec §3.2: version, operation ID, lengths, flags, correlation ID, return codes, fixed-width big-endian fields, no padding, no cross-space raw pointers, maximum sizes.
4. **Copy boundary.** Every caller pointer and length validated in the caller's key, with the storage-key transitions documented. P-4..P-6 (LRA/ISK per 2 KB block, PGFIX residency) are either resolved with pinned evidence or listed as **open items that block implementation approval** (non-goals gate). The design must not be marked ready for implementation while any of them is open.
5. **Hand-off to the server.** Where the copied request lives (subpool, key), who frees it, queueing, server-side ownership, timeout, cancellation, ABEND and server-not-active behaviour, and the ASID/identity pairing the server receives.
5a. **Untrusted START (UD-5, T-13).** The design assumes that **anyone can START any OSE procedure**, including the server and any launcher, and that a started procedure runs as STC/STCGROUP (SVC 244, `DATASET * ALTER`) unless the site changes the default. It states:
    - how the server recognises a legitimate instance, and refuses a duplicate or an unexpected one;
    - that no OSE procedure takes a program, library, exec or access target from a start parameter;
    - what a hostile START can and cannot do against the SVC's queues and common storage;
    - that the server never treats "I was started" as evidence of operator intent.
6. **Recovery.** ESTAE/FRR plan, so an ABEND inside the SVC cannot leave CSA or locks held.
7. **Relation to UFSD.** Whether UFSD's SSI/SVC 34 transport is kept behind the SVC, wrapped or replaced, with evidence (spec §3.2 "avoid duplicating it without evidence").
8. **Negative tests.** NEG-ID, NEG-MR and new SVC-specific cases cover forged identity, bad pointers, bad lengths, key mismatch, no ACEE, server absence, and **an untrusted START of the server or launcher procedure** (UD-5), including a second instance and crafted start parameters. All are designed only; running any of them needs human approval and a disposable leased image.
9. **Open questions and escalations** listed for the human, including any item that needs a guest experiment.
10. `python scripts/check_repo.py` and `git diff --check` return 0.

## Escalation triggers
- Any design element that would let an unauthorized caller become authorized, or that relies on a caller-supplied identity → stop and report to the human.
- Ambiguous ABI or control-block layout at the pin → escalate, do not guess.
- Evidence of a new default-platform exposure → write it up privately for the human first (as OSE-007).
- Any proposal to change the platform's SVC table or install code → human decision; not in this card.

## Handoff
### Design — 2026-12-17 (coordinator)
- **Changed files:**
  - `docs/research/2026-12-17-identity-svc-design.md` (the design; acceptance 1–9 in §2–§11);
  - `docs/adr/0016-identity-svc-trusted-entry.md` (Proposed) and its row in `docs/adr/README.md`;
  - `docs/interfaces/ose-identity-svc.md` (draft contract, ABI 1) and its row in `docs/interfaces/README.md`;
  - `docs/research/2026-12-01-threat-model-draft.md` (dated update under P-4..P-6);
  - `tests/security/PLAN.md` (NEG-SVC-01..12, design only; 01..14 after rework r3);
  - this card, `docs/status.md`, `tasks/usage.jsonl`.
- **What the design decides (for review):**
  - a type 3 SVC (proposal 245; 240–255 are already defined at the pin, odd = type 3, unrestricted, `IEFBR14` placeholders) reads the ACEE from `PSAAOLD` → ASCB → ASXB → `ASXBSENV` at every call and refuses without one;
  - **P-4..P-6 are replaced by a copy rule**: data moves only with `MVCK` under the caller's key taken from the caller's RB old PSW (`MODESET KEYADDR=RBT234` rule), so the hardware checks each access when it happens; IBM documents this as the MVS convention (GC28-0628-3 pp. 42–43). No `LRA`/`ISK`/`PGFIX`;
  - requests go through a fixed slot pool in fetch-protected key-0 CSA to one server `OSED`, which is OSE's only UFSD client (UFSD kept, wrapped); compare-and-swap slot states; quota and pool bound;
  - an installation resource manager (`IEAVTRML`) cleans up at task and address-space end, including the UFSD session leak;
  - untrusted START: registration needs an authorized caller running as the `OSED` started-task user and no live instance; no START parameter is used.
- **Commands run, RC, evidence:** source and manual reading only (paths and lines in the design note §0). `python scripts/check_repo.py` and `git diff --check`: see the commit. No host test (documents only), no guest run, no experiment, no authorized code.
- **Tests not run and why:** E-1, E-2/NEG-ID-02, E-6 (new: `MVCK` and the key source on the guest) and E-3 need human approval and a disposable leased image; none is in this card's scope.
- **Decisions / ADRs:** ADR 0016 Proposed. Escalations for the human in design §11 (copy rule as the P-4..P-6 resolution; SVC number and `SYS1.LPALIB` change; the resource manager entry; the `OSED` started task, RAKF user, parmlib and `IEFSSNxx` entries; timeouts; fairness; the experiments).
- **Known defects / blockers:** the design is **not ready for implementation**: E-1, E-2 and E-6 must run and the human must accept ADR 0016 decision 3 first (card non-goals gate). `MVCK` on the guest is documented from the pinned Hercules source only. The fallback without `MVCK` (§5.3) is not claimed safe.
- **Next action:** independent high (security) review of the design branch; then the human's decisions in §11.
- **Usage/cost:** see `tasks/usage.jsonl`.
### Rework r3 — 2026-12-17 (coordinator), answering review r3
Baseline: review `4a7c28c` (fast-forwarded into the task branch). Documents only.

| Finding | Change | Where |
|---|---|---|
| R17-4 copy gate | Invariants I-1..I-5: same address space and translation; key only from the RB before the SVRB; descriptor range checked before it is fetched, then only its copy used; exactly the caller's rights; key 0 on every exit. C-3: during copy-out the PSW key is the caller's and only the caller's buffer is stored into (counters in registers); header written last. C-8: ESTAE exits under keys 0–7 get key 0 (p. 63), retry sets key 0 explicitly anyway. C-9: a copy-out fault may leave a prefix; R15 ≠ 0 means the buffer is undefined, and the ABI and NEG-SVC-04 match. E-6 split into E-6a (helper: same-address problem-state vs `MVCK` fetch, store, a 2 KB boundary crossing, non-residency shown with `LRA` before the move) and E-6b (a test SVC through the real type 3 entry on a disposable image, which needs its own approval as a platform change). A failure of either reopens decision 3. §5.2's "fallback applies" is removed; §5.3 and the ADR claim no safety for staging. Hercules access-check lines and the missing S/370 protection overrides added | design §5, §10, §11 items 1–2; ADR decisions 3, 8; contract §2–§3; PLAN NEG-SVC-02/04 |
| R17-5 slot lifetime | §6 rewritten. (state, slot generation) change by `CDS`, so a stale actor fails. No queue chain: the server scans the pool, so there is nothing to unlink. Each state has exactly one freeing party, including ORPHAN (abandoned while TAKEN), RELEASED (caller done while the poster is still in POST), and RETIRED (a POST not yet delivered). SVC step 7 re-reads the registration after QUEUED, so a request queued against a dying server is either freed by the SVC or found by the death pass. ECB rules L-1..L-6 follow p. 31 and SPOST p. 258: every posted ECB is in CSA; one POST per slot generation; wait bits removed before a waiter goes away; no reuse until the POST is delivered (ERRET marks the ECB); the SVC acts on state, not on the ECB; a new ECB per server registration. Quota is released only against the generation that took it. Server death during every state, including POSTING, is covered; resource-manager passes are idempotent CDS steps. NEG-SVC-09/10 extended (CLAIMED, POSTING, failed POST, cancel vs completion, reuse after each case, server death per state, O-5 observation) | design §6.1–§6.7, §11 item 8; ADR decisions 4, 7; contract §5; PLAN NEG-SVC-09/10 |
| R17-6 START and registration | §7 rewritten: the claimed boundary excludes anyone who can reach an authorized step, which a hostile START of another procedure provides. Site prerequisites S-1..S-5 cover a dedicated user and group with minimal grants, procedure, program and configuration provenance against STCGROUP, and alternate START paths, for every OSE procedure including a future launcher. `REGISTER` is a local SVC operation: `TESTAUTH FCTN=1` (pp. 271–272) proves step authorization only, since SVC 244 can set `JSCBAUTH`; the APF load is a trusted installation invariant; one CDS makes first registration atomic; each registration gets a new server ECB the server never names. E-3 is reclassified as not a gate | design §7, §10, §11 item 5; ADR decision 5; contract §4; PLAN NEG-SVC-11 (e)–(h) |
| R17-7 crash cleanup and ABI edges | A bounded session journal in CSA (one entry per ASID) replaces the reserved notice slots. It survives the server, so client-end cleanup with no server running and restart cleanup after a server crash both work; restart cleanup depends on new E-7 (O-6 if it fails, with acceptance 7 then met for client end only). Server death is a transport R15 `EIO`; a recovered server failure is reply `EIO`. `REGISTER` has a defined reply with no server. Caller addresses (R1, `req_addr`, `rep_addr`) are separated from internal ones. The range rule is end-exclusive and fails as `EINVAL` with no data moved. The client clears the header and checks eye, version, op, corr and R0 | design §2.4, §4, §8; contract §1–§4, §6; PLAN NEG-SVC-12..14 |
| R17-8 citations | 244 built from `SYSGO` (`sysgen00.jcl:237-238`); LPALIB list through line 601; MVP SUPERGEN uses 247 (removed from the alternatives); the search is qualified as not certifying a guest. Install checks use the Sysgen definition, the table entry through `CVTABEND`→SCVT→`SCVTSVCT` (`CVT.macro:415-419`, `IHASCVT.macro:88`), the member check and the post-IPL entry point, since p. 104 has one combined type 3/4 flag. Pages: PGFIX pp. 84, 182; conventions p. 101; R7 and page faults p. 102; WAIT, SCB and ESTAE p. 103; TESTAUTH pp. 271–272; SPOST p. 258; manual edition and hash in §0. R7 (p. 102) vs `PSAAOLD` (mapping) distinguished; `ACEERACF` on default ACEEs (`ICHSFR00.hlasm:593-623`); `ASCBASXB` = 0 fails closed. `IEAVTRML` must be read on the built guest before use. U-5.5 confirmed and U-5.6 supported (OSE-006) | design §0, §2, §3, §5.1, §8; ADR context |

All citations added in this rework were rechecked against the pins before use: the manual text at lines for pp. 31, 63–64, 84, 104, 182, 258 and 271–272; `sysgen00.jcl:235-240`, `sysgen01.jcl:598-601`; `SUPERGEN:2158-2175`; `CVT.macro:413-420`, `IHASCVT.macro:85-90`, `TESTAUTH.macro:1-3,38-66`; Hercules `ee86c4de` `vstore.h:1148`, `inline.h:630,734`, `feat390.h` override features; RAKF `ICHSFR00.hlasm` `OI ACEEFLG1,ACEERACF+ACEECNTL` in 593–623. Other reviewer-cited lines are used as the reviewer recorded them.

- **Commands run, RC, evidence:** source and manual reading only. `python scripts/check_repo.py` and `git diff --check`: see the commit. No host test (documents only), no guest run, no experiment, no authorized code.
- **Tests not run and why:** E-1, E-2/NEG-ID-02, E-6a, E-6b, E-7 and every NEG-SVC need human approval and a disposable leased image; none is in this card's scope.
- **Known defects / blockers:** not ready for implementation (design §12). Open items O-3..O-6 for the human (§11).
- **Next action:** independent high re-review r4 of `4a7c28c..` this rework, then the human's decisions in design §11.

## Independent review and gate result

### Round r3 — 2026-12-17, independent high-tier security review of the design

**Changes requested.** Reviewed `55d0a82..f01203a` on `review/OSE-017-r3`. Keep ADR 0016 Proposed and keep the SVC implementation gate closed. Rounds r1 and r2 reviewed the proposed card. This round reviews the design, contract, and test plan at `f01203a`.

#### Findings

- **R17-4 / P1 — Preserve the caller's access context and make the copy gate testable (design §5, §10, §12 and ADR 0016 decisions 3 and 8).** The cited rule does derive the key from the RB preceding the type 3 SVRB, with no request input. At the pinned S/370 emulator, `MVCK` passes the explicit source key to the same ordinary virtual fetch protection path and uses the PSW key for stores. With the caller's logical address translation context and saved key, this grants exactly the ordinary caller's fetch rights, including mapped non-fetch-protected storage in other keys. A mismatched fetch-protected block fails. The instruction's checks remove the software check-to-copy residency window, and validating the private descriptor and the privileged payload copy implements P-6. State these as invariants throughout the design and ADR. In particular, keep the same caller address space and translation mode for every caller operand, validate the fixed descriptor range before fetching it, then use only its copied fields to shape-check subsequent moves. Specify the protected state used during C-3 and restoration to key 0 on all exits, including faults. Multi-instruction reply copies can leave a written prefix on a fault. Define that prefix as unusable when R15 is nonzero and align the ABI and test oracles. The E-6 helper's own RB chain cannot establish the real type 3 entry path, as §10 itself acknowledges. Split helper evidence from the required live-entry evidence, and resolve the approval dependency for collecting the latter before marking decision 3 ready. Include a same-address, ordinary-fetch versus SVC-fetch comparison, a boundary-crossing case, and evidence for the claimed paging condition. If E-6 fails, stop and reopen the decision. §5.3 and the ADR alternatives already withhold a safety claim for subpool 229 staging. Remove §5.2's wording that the fallback “applies.”
- **R17-5 / P1 — Slot reuse and completion are underspecified (design §6.1–§6.6 and ADR 0016 decision 4).** The same `ABANDONED` state merges cancellation from `QUEUED`, `TAKEN`, and `DONE`, although its freeing party depends on which transition won. If a taken slot is abandoned and the server then dies, the resource manager sweeps only `QUEUED`/`TAKEN`, so the stated freeing party is gone. Similarly, a queued request abandoned after a failed notification may have no dequeuer. The table omits recovery transitions used in the prose, including resource-manager completion and cancellation of `DONE`, and says nothing about a server that dies after publishing `DONE` and before notification. A CAS on the state alone cannot protect a recycled slot from stale owners, queue references, or outstanding POSTs. GC28-0628-3 p. 31 documents cross-memory POST as asynchronous and calls out ECB lifetime synchronization. ERRET runs in SRB mode and is not the SVC's synchronous return path. Specify one generation-bound freeing authority per transition and a lifetime rule for slot, queue link, ECB, server registration, ASCB and async callbacks. Include queue unlink/drain, quota debit/release, server death during cancellation and completion, and task-/memory-end sweep coordination. Show that neither delayed POST nor reused ASID/slot can affect a new request. An allocation retained for IPL lifetime can still contain a reused slot. Extend NEG-SVC-09/10 to cover these boundaries, including `CLAIMED`, failed POST, cancel versus completion and server death during notification.
- **R17-6 / P1 — Trusted START is a site prerequisite, and registration does not establish program provenance (design §7, contract §4).** The fixed procedure, ignored PARM/START data, no startup operator action and duplicate rejection are the right rules for the real OSED. The pin's RAKF selects an STC account by procedure name and its `TESTAUTH` APF test reads JSCBAUTH, which SVC 244 can set. The test establishes step authorization, with no proof of how the step obtained it. §3 excludes already-authorized code, while §7 explicitly allows hostile START to reach the broad default STC identity. Scope the claimed boundary accordingly and state the site prerequisites for protecting the procedure, load-library resolution and configuration against STCGROUP and for controlling alternate START paths. A dedicated OSED group must carry only the required grants. Specify an APF-only `TESTAUTH` check for REGISTER, that the APF load is a trusted installation invariant, how the registered ECB is tied to that instance, and atomic first-registration/duplicate behavior. Make the same rule explicit for every OSE procedure, including any future launcher, and give the test plan a launcher case when one exists. Evidence of one hostile START in EXP-007 supports the threat assumption.
- **R17-7 / P2 — Define server-crash cleanup and the ABI at the failure boundary (design §2.3, §6, §8 and contract §§1, 4–6).** §8 promises session closure when OSED ends, but the termination path only deregisters and wakes callers, and token state was private to the dead server. UFSD's client ABEND leak is the reason for the gate. Define a restart cleanup owner or retain it as an open item with its effect on acceptance 7. A finite pool reserve for notices needs a bound or durable pending work, including what happens after server absence or across a restart. Make server-death EIO consistently a transport R15 result or a reply result. §6.4 and contract §6 currently disagree. Treat REGISTER as a local control operation with a defined reply when no server exists. Distinguish the caller address arguments from the internal ECB and control-block references. Resolve the 16 MB end-exclusive range rule and shape error code across §5, the ABI and NEG-SVC-02. Specify reply initialization and validation so an untouched placeholder buffer cannot qualify as a reply, and require the version and operation checks consistently with §2.3.
- **R17-8 / P2 — Qualify the SVC inventory and correct the primary references.** `sysgen00.jcl:237–238` uses `SYSGO` for 244, so 244 was already real before the RAKF replacement. Include line 601 in the LPALIB member-list citation. `MVP@4c004a59:packages/SUPERGEN:2161,2173` calls 247. Inventory claims and the list of alternatives need qualification even though the pinned 245 placeholder is supported. IBM p. 104 gives the single combined type 3/4 flag, so the proposed table check cannot prove type 3 by itself. Use the actual Sysgen definition and module evidence with the table check and cite the pointer chain `CVT.macro:415–419` and `IHASCVT.macro:88`. Correct the printed page references below. A link statement for stock `IEAVTRML` does not prove that the built guest has no installed entries. Verify the actual member before accepting it for installation.

#### Acceptance points

| Point | Result at the reviewed commit |
|---|---|
| 1 SVC type and residency | Rework. Type 3 and the 245 placeholder are supported. Inventory, type check and installation evidence need R17-8. |
| 2 Identity source | Meets design requirement with E-1/E-2 open. R7 and the ASCB-to-ACEE fields are supported. Missing/invalid ACEE fails closed, identity is per address space, and the authorized-caller limit is explicit. Document safe failure on an unavailable ASXB and distinguish `ACEERACF` from proof that the identity is a registered individual user. |
| 3 Request ABI | Rework. Versioned fixed-width big-endian layout, operation IDs, flags, lengths, correlation, errno and payload bounds are present. Resolve R17-4 and R17-7 ambiguities. |
| 4 Copy boundary | Conditional source support for P-4/P-5, with a coherent copy-once rule for P-6. R17-4 remains open and blocks implementing the privileged entry. |
| 5 Hand-off | Rework. The fetch-protected CSA placement, quota and no-overall-timeout proposal are documented. Exactly-once release is unproven under R17-5. |
| 5a Untrusted START | Rework under R17-6. Ignoring START data and disallowing operator actions on startup are explicit. |
| 6 Recovery | Rework under R17-4/R17-5. The manual supports ESTAE for this unlocked SVC. The ownership table does not support the claimed recovery guarantee. |
| 7 Relation to UFSD | Keep the SSI transport behind OSED. The source supports reuse and the documented UFSD limitations. Crash cleanup and its session-lifetime guarantee need R17-7. |
| 8 Negative tests | Rework. Target cases exist, but NEG-SVC-01 conflates an invalid WHOAMI descriptor with a valid identity check. Test a valid WHOAMI separately from rejected forged reserved fields and a valid request with untrusted identity-like payload. NEG-SVC-02/04 must distinguish a rejected range, an unpublished copy-in prefix and a partial copy-out. NEG-SVC-09/10/11 need the cases in R17-5/R17-6. |
| 9 Open questions | Rework. Keep the existing human gates for E-1/E-2/E-6, installation, resource manager, STC, timeout and fairness. Reconcile E-3's role and add the outstanding access-context, cleanup, and site prerequisites. |
| 10 Repository checks | Pass. `python scripts/check_repo.py` RC 0 (`check_repo: OK`) in the worktree at `f01203a`. `git diff --check 55d0a82..f01203a` RC 0 with empty output. All ten changed paths are documentation or task records. The two index changes are directly related to the allowed ADR and interface documents. |

#### Primary citation audit

Checked 2026-12-17 against the MVS 3.8j/CE pins in the repository cache. Source readings are documented evidence for this design. Prior experiment observations retain the scope of the original runs.

| Citation | Result |
|---|---|
| IBM GC28-0628-3 identification | August 1979 fourth edition, updated September 30, 1981 by GN28-4978, as shown on the imprint. Cached PDF SHA-256 `bc315bc00499bbdf28625c4b661f5e5903418d1107557ea04b0be42d65271e7b`. [IBM manual scan](https://bitsavers.trailing-edge.com/pdf/ibm/370/OS_VS2/Release_3.8_1978/GC28-0628-3_OS_VS2_3.8_System_Programming_Library_Supervisor_Aug1979.pdf) |
| IBM pp. 25, 31, 42–43, 64–65, 82 | P. 25 covers FC01/S047 and SYS1.LPALIB authorization during NIP only. P. 31 supports cross-memory POST, with the async ERRET and ECB lifetime caveats in R17-5. Pp. 42–43 support the caller-key integrity convention. Pp. 64–65 support IEAVTRML installation, the termination context, recovery and return 4. P. 82 supports restricted GETMAIN key selection and the 229/231/241 subpool attributes. 231/241 require explicit release. |
| IBM pp. 85, 100–104, 173–174, 183 | Correct the PGFIX references to pp. 84 and 182. Type/LPA and NIP are on p. 100, conventions table on p. 101, R4/R5/R7 and enabled/locking/page-fault notes on p. 102, SCB/WAIT/return-state/ESTAE notes on p. 103, and table layout on p. 104. Pp. 173–174 cover MODESET, including RBT234 on p. 174. Also cite TESTAUTH pp. 271–272 and SPOST p. 258 for the two distinct ABI issues above. |
| maclib370 `e85286a7` identity mappings | `amodgen/IHAPSA.macro:195–197`, `IHAASCB.macro:29,47,120`, `IHAASXB.macro:82`, and `maclib/IHAACEE.macro:44,47,54–55,58–59,70` match the fields. Distinguish the mapped PSA fields from the separately documented R7 entry register. RAKF sets ACEERACF on the default ACEEs too (`ICHSFR00.hlasm:593–623`). |
| maclib370 `e85286a7` copy and hand-off mappings | `maclib/MODESET.macro:173–181` matches RBT234 using `TCBRBP` followed by `RBLINK` and `RBOPSW+1`. The supplied entry R5 is supported separately by IBM p. 102. `amodgen/IKJRB.macro:198–207` maps the PSW and the 24-bit link inside the combined word. `maclib/IEFJSCVT.macro:29` and `IHARMPL.macro:37–67` match the mapped fields. For the TESTAUTH branch/SVC distinction use `maclib/TESTAUTH.macro:2,40–64` and the IBM pages above. |
| Hercules `ee86c4de` | `feat370.h:35`, `opcode.c:3872`, and `control.c:2790–2845` support availability in the built S/370 handler and the 256-byte cap, PSW destination key and explicit source key. `vstore.h:1148–1251`, `inline.h:630–673,734–779` supply the access and storage-protection checks omitted by the design citation. S/370 at this pin lacks the fetch/storage override features present in `feat390.h:120,161`. `cpu.c:142–143` and `esa390.h:196,237` corroborate the key and state bits. Source evidence does not establish the running guest path. |
| Sysgen `4746195d` and MVP `4c004a59` | `sysgen01.jcl:584–601,647–664`, `sysgen00.jcl:222–260`, and `stage2.jcl:2966–2974` checked. The three cited MVP MODJFCB locations (`ESPMAC:24859`, `PRINTALL:3760`, `SHOWDSCB:3975`) put the optional SVC number at 0. The bounded pinned-tree search for 245/247 found MVP's 247 references as noted above and only Sysgen placeholder references for 245. It does not certify the installed LPA. |
| RAKF `941b07dc` and Sysgen START configuration | `USERMODS/RAK0001.jcl:1–20` supports the SMP precedent and lines 106–108 the JSCBAUTH update. `profiles.conf:6,38` matches the default grants. `mvslovers.py:1554–1557,1604`, `README.md:644–646`, `generate_release.py:435–447` and `ICHSFR00.hlasm:437–478,565–623,633–636,685–688` support the procedure-name match, blank configured credential, ACEE construction and system chain. Sysgen's `STC_USERS` value for UFSD is its group UFSROOT. The RAKF userid is UFSD. A blank credential is evidence for ordinary password logon behavior, subject to the pinned authentication path and installation controls. |
| UFSD `1a63bf52`, errno and earlier OSE evidence | `src/ufsd#que.c:288` is the server POST example and `src/ufsd#ses.c:145–158,204–206` supports the token limitation. The interface audit's §§1, 2 and 4 support SSI, raw buffers and libufs reuse. Its wait uses bounded slices with liveness checks even though it has no overall timeout. The RAKF identity audit, EXP-005, EXP-006, EXP-007, EXP-008 P8-3 and EXP-002 support only the documented cases, including 32 ASIDs on the probed image. Align U-5.5/U-5.6 labels in §8 against the UFSD audit and OSE-006 session-leak evidence. All errno values match `libc370@fcde4e88:include/errno.h:12,16,25,33,55,63` and `src/libose/include/errno.h:22`. |

No guest runs, probes, negative tests or authorized-code changes. The next review should verify the revised decision and ABI against the source before the human decides on the experiments and the implementation gate.

### Round r2 — 2026-12-01, focused independent security review of the proposed card

Reviewed `71a1ade..ac37f2c` on `review/OSE-017-r2`: **VERIFIED** for the proposed task card. R17-1 is closed: the card now cites merged UD-5/A-10/T-13 and OSE-008, requires an untrusted-START design for the server and launcher under default STC identity, and includes matching negative-test designs. R17-2 is closed: E-1 is read-only, while E-2/NEG-ID-02 is a negative store test with separate human approval and a disposable leased guest. R17-3 is closed: unresolved P-4..P-6 may be recorded in the design, but explicitly block an SVC implementation card or approval until pinned evidence and independent review resolve them. This verification does not approve an SVC design, authorized code, or a guest test.

The range includes a merge of `main`; the focused check was the card diff. `git diff main..ac37f2c -- docs/status.md` contains only the OSE-017 board row and OSE-017 r1/rework sections, with no change to other status entries. Checks: `python scripts/check_repo.py` RC 0; `git diff --check 71a1ade..ac37f2c` RC 0. No host suite (documents only), guest run, negative test, authorized code, profile change, merge, push, or upstream contact.

### Round r1 — 2026-12-01, independent security review of the proposed card

Reviewed `b23912b..3cec711` on `review/OSE-017-r1`: **changes requested**. This reviews the proposed task scope and gates, not an M-5 design or implementation. The card correctly requires a system-derived ACEE, fail-closed no-ACEE handling, versioned ABI, pinned MVS 3.8j evidence, separate authorized-code approval, and negative-test designs. Three corrections are needed before the card is scheduled:

- **R17-1/P2 — the security inputs predate UD-5.** `tasks/OSE-017-identity-svc-design.md:20,23-25,45,48` names upstream defaults only UD-1..UD-4 and threat model T-1..T-12. The now-merged EXP-007 evidence added UD-5/A-10/T-13: an ordinary user started a fixed procedure as STC through a JES2 internal-reader command card. The design must account for untrusted START of any OSE procedure or launcher, its default STC identity, and the consequent server/launcher and negative-test assumptions. Update the card against the merged OSE-007/OSE-008 baseline before implementation work.
- **R17-2/P2 — E-2 is classified as read-only.** `tasks/OSE-017-identity-svc-design.md:11` calls E-1/E-2 read-only experiments. Identity audit E-2 (`:245`) and security plan NEG-ID-02 (`:50`) require an ordinary user to attempt a store into its ACEE/ASXB, a negative security test. Name E-2 separately and keep the human approval and disposable leased guest gate explicit.
- **R17-3/P2 — unresolved pointer safety can pass the design gate.** `tasks/OSE-017-identity-svc-design.md:17-18,44,49` permits an explicit open item for P-4..P-6 and then says a separate implementation card follows approval of this design. Threat model P-4..P-6 remain unresolved, and spec §3.2 requires every copy boundary to be validated. An open item may be acceptable for a draft, but the card must state that no SVC implementation approval follows until the pointer/key/residency rule is resolved with pinned evidence and independently reviewed; otherwise the acceptance tests could mark the security design ready while its central boundary is still hypothetical.

The branch is based on `b23912b` and contains only this proposed card and a status row. Its later context (E-5 completed, OSE-008 and EXP-007 merged) must be reconciled before the human integrates the plan. Checks: `python scripts/check_repo.py` RC 0; `git diff --check b23912b..3cec711` RC 0. No host suite (documents only), guest run, negative test, authorized code, profile change, merge, push, or upstream contact.

### Rework after review r1 — 2026-12-01 (coordinator)

The plan branch was reconciled with `main` (`9b7f188`, status formatting restored in `0790048`), so the card now sits on the merged OSE-007, E-5, OSE-008 and EXP-007 baseline.
- **R17-1.**
  - Inputs now include UD-5, A-10, T-13, the EXP-007 note and the OSE-008 audit.
  - The non-goals cover UD-1..UD-5.
  - The new acceptance point 5a requires the design to assume untrusted START of any OSE procedure under the default STC identity.
  - Acceptance point 8 adds untrusted-START negative tests.
  - Dependencies record the merges.
- **R17-2.** Guest resources now separates E-1 (a read-only probe) from E-2 / NEG-ID-02 (a negative store test). Both need their own human approval and a disposable leased image, and neither runs under this card.
- **R17-3.** The non-goals state a gate: no SVC implementation card is proposed or approved while P-4..P-6 are unresolved; resolution needs pinned evidence and independent review. Acceptance point 4 lets the design carry them only as open items that block implementation approval.
- **Checks.** See the commit. Documents only.
