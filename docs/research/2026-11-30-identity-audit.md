# OSE-007 identity audit — RAKF, SVC 244 and upstream default access

Task: OSE-007. Platform: MVS/CE built by Sysgen `4746195d` with RAKF v2.1.0 `941b07dc` (Sysgen installs v2.1.0, not the v2.0.0 the card names; sysgen-pins P-2). Verified 2026-11-30 by the coordinator against the pinned trees in `artifacts/cache/src/{sysgen,rakf-941b07dc}`. Confidence labels follow ADR-0002.

This note is appended to as the audit proceeds. Its first part records the upstream default-access findings that met the card's escalation trigger.

## Human decision — 2026-11-30

The escalation trigger was met: default MVS/CE lets an ordinary user read other users' data (findings UD-1 and UD-2). The coordinator stopped and reported privately. The human decided:

1. The findings are recorded here, in full.
2. **Upstream reporting is the human's.** It covers the MVS/CE Sysgen and RAKF maintainers. No issue, comment or message goes upstream from OSE work.
3. **These are upstream defaults and are not OSE's responsibility to fix.** OSE-007 continues and treats them as properties of the platform it runs on:
   - The threat model records them as "upstream default, out of OSE scope".
   - The inventory of alternate access paths lists them, with how a site could restrict them.
   - OSE does not change upstream RAKF profiles, ship profile changes, or claim to protect data that the platform's own defaults expose.
4. Not decided: a read-only guest confirmation of UD-2. It is not run; UD-1 and UD-2 stay **documented**, not observed.

## UD-1 — Universal READ on data sets (documented)

- `sysgen/profiles.conf:4`: `DATASET *` with a blank group field and access `READ`. Lines 5–6 add ALTER for ADMIN and STCGROUP.
- In RAKF, a blank group field is the universal-access rule (`rakf/README.md:196-198`; footnote `:505`, "Blanks in this field denote universal access rules for this resource").
- So every user gets READ on every data set that no more specific profile covers. That includes the ordinary group USER, as with MVSCE02 (`sysgen/users.conf:12`, `NOADMIN`). The only narrower data set profiles are in `profiles.conf:7-20`:
  - `SYS1.SECURE.*`, the page data sets, `SYS1.DUPLEX` and `SYS1.STGINDEX`, all NONE;
  - a few UPDATE grants.
- Consequence: by default, an ordinary user can read another user's data sets (for example `MVSCE01.*` or `IBMUSER.*`), including the UFS data sets `UFSD.ROOT` and `UFSD.SCRATCH`.
- How a site could restrict it (hypothesis, not tested):
  - make the universal rule `DATASET * NONE`, then grant READ per high-level qualifier;
  - add profiles of the form `<user>.*` that give universal NONE and the owner's group access.

  RAKF grants access to groups, not to individual users (`sysgen/mvslovers.py:1550-1556`, comment). Giving each user only their own data sets therefore needs one group per user.

## UD-2 — Every user's UFS home disk is readable directly (documented)

- `sysgen/mvslovers.py:1615-1632` (`rakf_profiles`) adds two profiles for `HTTPD.WEBROOT.UFS` (`:640`) and for each user's home disk `<USER>.UFSHOME` (`:643-645`):
  - a profile with a blank group and READ (`:1627`), which is explicit universal READ;
  - UPDATE for group UFSROOT (`:1628`), the UFSD started task (`:1557-1558`).
- The home is mounted with `OWNER(<user>)` (`:717`). UFSD applies that ownership only to requests that come through UFSD (OSE-005).
- A program that opens `MVSCE01.UFSHOME` as an ordinary data set needs no authorization. It can use a BDAM or EXCP read, or a dump utility. It reads the raw disk image, including the contents of every file, and UFSD is not in the path.
- Consequence: spec §3.3/§3.4 says "direct dataset access must not bypass enforcement". That requirement fails on the default platform, for every user's home. This confirms recon R-06 from source and configuration.
- How a site could restrict it (hypothesis, not tested): change the profiles that Sysgen generates for the UFS disks to give universal NONE and UPDATE to UFSROOT only. UFSD still opens the disk under its own identity. Users would then reach their files only through UFSD.
- What this means for OSE: OSE builds on UFSD, so OSE file protection cannot be stronger than access to the backing data sets. Any OSE claim about file confidentiality or integrity must state that it holds only if the site restricts the UFS backing data sets. On default MVS/CE it does not hold. (Threat model: "upstream default, out of OSE scope".)

## UD-3 — SVC 244 grants full APF authorization (documented; partly observed)

**What it grants.** `rakf/USERMODS/RAK0001.jcl:69-109` installs IGC0024D (SVC 244):
- With R0=0 and R1=1 it sets JSCBAUTH: bit X'01' at JSCB+236, with the JSCB from TCB+180 (`:104-106`).
- With R0=0 and any other R1 it clears JSCBAUTH (`:105`, `:108`).
- A nonzero R0 returns without doing anything (`:87-88`).

An APF-authorized job step can use MODESET to switch to key 0 and supervisor state. From there it controls the whole system: it can build or change any ACEE, change RAKF's in-storage tables, and read any storage. Holding SVC 244 is therefore equivalent to control of the system.

**Who may call it.**
- With RAKF active, the SVC issues `RACHECK ENTITY=SVC244,CLASS=FACILITY,ATTR=READ` for the caller (`:97`). It refuses on any nonzero return code (`:102-103`).
- The defaults are in `sysgen/profiles.conf:35-39`: universal NONE, and READ for the groups ADMIN, STARTED, STCGROUP and UFSROOT.
- Sysgen maps the started tasks to groups (`sysgen/mvslovers.py:1557`): FTPD and HTTPD to STARTED, UFSD to UFSROOT.
- Observed in OSE-006 (`docs/research/2026-11-30-ufsd-guest-tests.md`):
  - MVSCE02 (group USER) is refused, with `clib_apf_setup` rc 4.
  - MVSCE01 and IBMUSER (group ADMIN) are granted.

**When it fails open.**
- SVC 244 sets JSCBAUTH for *any* caller, without a check, in two cases (`RAK0001.jcl:89-93`):
  - CVTSAF (CVT+248) is zero;
  - the SAFV block it points to lacks the `SAFV` eyecatcher.
- Only RAKF initialization creates SAFV and stores it in CVTSAF. That is `ICHSEC00`, run as the RAKF started task (`rakf/PROCLIB/RAKF.jcl:1`, `rakf/SRCLIB/ICHSEC00.hlasm:108-119`).
- ICHSEC00 reads `SYS1.PARMLIB(RAKFINIT)` (`ICHSEC00.hlasm:78-84`). The shipped member says `YES` (`rakf/PARMLIB/RAKFINIT`).
  - With `NO` it does not initialize: RAKF004W (`:92-93`, `:102`).
  - With anything else it asks the operator with RAKF002A (`:96-101`).
- So two configurations let every job make itself authorized: a site that sets RAKFINIT to NO, or an operator who answers NO.

**Is there a window at IPL? Observed: none on the default IPL.**
- In the OSE-003 IPL console log, `RAKF003I RAKF is now active` appears before JES2's own job is read (`artifacts/evidence/ose-003/rework-r1/smoke-1/ipl2-mvslog.txt:23-28`).
- JES2 is started from `COMMND00`, and initiators start after JES2. So no batch job or TSO logon can run before RAKF is active.
- This rests on one IPL. The order comes from the IPL sequence itself, not from a timing race.

**Classification.**
- Ordinary users: not a privilege-escalation path on the default platform, provided RAKF is active. One case is unverified: a `PASSWORD=`-only job card (UD-4).
- ADMIN, STARTED, STCGROUP and UFSROOT: their members already hold system control by design.
- The fail-open path is an upstream design choice and out of OSE scope, under the same human decision as UD-1 and UD-2.

**Not verified.** If an authorized client ABENDs, JSCBAUTH may stay set for the rest of a TSO session, which is a single job step. This matters only to users who already hold READ on SVC244. It is an experiment for a later guest run.

## Consequences for the rest of OSE-007

- UD-1 and UD-2 are inputs to the alternate-path inventory (acceptance 3) and the threat model (acceptance 5). They are not findings OSE has to fix.
- Any server-side identity mechanism (acceptance 1 and 6) only protects requests that go through the server. UD-2 means file confidentiality and integrity also depend on site configuration outside OSE.
- Any OSE mechanism that requires clients to be APF-authorized through SVC 244 limits clients to ADMIN members (OSE-006). Widening that grant would give those users control of the system (UD-3). The trusted-broker requirement (OSE-005 U-1/U-3, status risk list) stays.

## UD-4 — RACHECK permits when no ACEE exists (documented)

- RAKF's RACHECK first uses the ACEE passed in the parameter list. If none is passed, it uses the address space's ACEE (ASXBSENV). If that is zero too, it branches to `RACHGOOD`, which clears the return code: **the access is permitted** (`rakf/SRCLIB/ICHSFR00.hlasm:166-171`, `:188`).
- FRACHECK without an ACEE returns 4, "not protected" (`:218-219`, `:233`). Callers that treat 4 as allowed, as FTPD does (`ftpd#aut.h:46-64`), also let the access through. RACDEF's no-ACEE branch was not analysed.
- The FACILITY SVC244 check in SVC 244 is such a RACHECK, with no ACEE passed (`RAK0001.jcl:97`). An address space whose ASXBSENV is zero therefore passes it, and becomes APF-authorized.
- **Can an ordinary user reach it?** No such path was found. One case is unverified (the last bullet):
  - A job whose card names neither `USER=` nor `PASSWORD=`, and that gets no identity from the TSO SUBMIT exit, is given the PROD user and group PRDGROUP by RAKF (`rakf/README.md:626-652`; `ICHSFR00.hlasm:596`). PRDGROUP has no SVC244 grant (`sysgen/profiles.conf:35-39`). Jobs SUBMITted from TSO usually get the submitter's identity from the ZP60034 exit instead (M-8, review R07-1). *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): **observed** for the internal reader: the one tested job (card with neither keyword, written to the internal reader by a job whose card names an ADMIN user) ran as PROD/PRDGROUP with `RAKF0011I`. A job SUBMITted from TSO ran as the submitter. The card reader and RJE paths were not run]*
  - Started tasks get STC/STCGROUP, or their own entry (`README.md:628-633`; `mvslovers.py:1557`).
  - TSO logon runs RACINIT. That is assumed, not verified on the guest; see E-1. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): supported indirectly: the ZP60034 exit inserted the card, and its code does so only when the TSO address space has an ACEE marked RACF-defined (`ZP60034.jcl:197-230`). The TSO session's ACEE itself was not probed; E-1 stays open for TSO]*
  - Only authorized code can clear ASXBSENV. FTPD's header records that it once did, through an ACEE swap race (issue #64), and was fixed (`ftpd/include/ftpd#aut.h:66-79`, FTPD `b079ced`).
  - **Unverified: partial job cards** (M-8, reviews R07-7 and R07-9). Whenever RACINIT is called without a user ID, RAKF builds a PROD ACEE for a batch job (`ICHSFR00.hlasm:437-439, 555-598`). What is not verified is whether job initiation calls RACINIT for a card that has `PASSWORD=` but no `USER=`, and with what parameters. If it did not, that job would run with no ACEE and pass the SVC244 check (fail-open). Nothing points to this, but it is not excluded. NEG-PL-05d (i) settles it. A run with no ACEE there would meet the card's escalation trigger, so it would be reported privately first.
- Consequence for OSE: every RACHECK that OSE code issues must pass `ACEE=` explicitly. A missing ACEE must be treated as **deny**, never as "no profile". Upstream behaviour, out of OSE scope (human decision of 2026-11-30).

## Control blocks used below (pinned maclib370 `e85286a7`, IBM MVS 3.8j members)

| Field | Meaning | Source | Confidence |
|---|---|---|---|
| `PSATOLD`, `PSAAOLD` | Current TCB and ASCB, set by the system | `amodgen/IHAPSA.macro:195-197` | documented |
| `ASCBASXB` | ASCB → ASXB | `amodgen/IHAASCB.macro:120` | documented |
| `ASXBUSER` | user ID of the job or session, CL7 | `amodgen/IHAASXB.macro:68` | documented |
| `ASXBSENV` | address of the address space's ACEE (ASXB+X'C8'; HTTPD reads that offset, `httpd/src/httpd.c:1431`) | `amodgen/IHAASXB.macro:82` | documented |
| `ACEEUSRI`, `ACEEGRPN` | user ID and connect group in the ACEE | `maclib/IHAACEE.macro:55, 58` | documented |
| TCB-level ACEE | **absent**: IKJTCB at the pin has no `TCBSENV`, so identity is per address space, not per task | `amodgen/IKJTCB.macro` (no match) | documented (by absence) |
| Cross-memory services | **absent**: maclib370 has no ATSET, AXSET, LXRES or ETDEF. Only SRBs (`SCHEDULE`, `IHASRB`) reach another address space | maclib370 listing | documented (by absence) *[Qualified 2026-12-01 (OSE-008 review R08-1): this shows only that maclib370, a TK5-derived copy of two macro libraries, has none of these macros; OS-level absence on MVS/CE is a hypothesis (expected), and SRBs are the only cross-address-space mechanism **found in maclib370**, not shown to be the only one in the OS. See execution-model audit X-1 and EXP-006.]* |

RAKF's RACINIT builds the ACEE in subpool 255 (LSQA, key 0) unless the caller names another subpool (`ICHSFR00.hlasm:606-610`). It stores the ACEE in the caller's ASXBSENV, or where the caller asks (`:680-688`). RACINIT ABENDs S683 unless the caller is APF-authorized, in supervisor state or key 0–7, or is one of the two NCCF modules in RAKF's authorized-caller table (`:372-410`; `CJYRCVT.hlasm:128-130`). So an unauthorized program can neither create an ACEE nor change one. Whether TSO's and batch ACEEs really sit in key-0 storage on the guest is experiment E-1. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): for two ordinary batch jobs the ACEE was at `ASXBSENV` with `ACEESP` = 255. The storage key was not read, and TSO was not probed]*

## Identity mechanisms (acceptance 1)

Question: can a server address space learn, in a way the client cannot forge, which RAKF user sent a request?

### M-1 Identity asserted by the client (UFSD `SESS_OPEN` / `SETUSER`)
- **Evidence.** The session owner is whatever userid the client sends, and it is never checked (OSE-005 U-3.1 to U-3.3, `ufsd#ses.c:228-236, 295-320`). Confidence: observed (code).
- **Trust assumption.** The client is honest.
- **Subversion.** Any UFSD client calls `ufs_setuser` with any name.
- **Verdict:** infeasible.

### M-2 UFSD's router reads the caller's context
- **Evidence.** The router already records the caller's ASCB and ASID from system fields (U-3.6). It could also follow ASCB → ASXB → ASXBSENV. Confidence: observed for the ASCB; the ACEE read is a hypothesis.
- **Trust assumption.** The caller cannot change its own ASXBSENV or ACEE.
- **Subversion.** The router accepts only APF-authorized callers (U-1.4). An authorized caller can RACINIT any user, call `racf_set_acee`, or write a forged ACEE in key 0. So the identity the router reads is still chosen by the client.
- **Verdict:** infeasible while UFSD clients must be authorized. It is feasible only when the authorized client is itself trusted OSE code (M-4).

### M-3 The server authenticates with a password (RACINIT user ID and password)
- **Evidence.** This is how FTPD, HTTPD and mvsMF work:
  - `ftpd/include/ftpd#aut.h:12-15`;
  - `httpd/credentials/src/credsess.c:101`, `credlin.c:138`;
  - mvsMF uses the ACEE that HTTPD resolved (`mvsmf/src/consauth.c:6`, `authapi.c:23`).

  Confidence: documented (code read, not run).
- **Trust assumption.** The server is authorized and handles passwords correctly, and the password stays secret.
- **Subversion.** The password can be captured on a cleartext transport (FTP, HTTP Basic; OSE-004 T-6) and replayed, or guessed.
- **Verdict:** feasible for a remote login. It cannot identify a local caller without asking for the password again, so it does not fit as OSE's identity for IPC.

### M-4 A trusted, authorized broker in the user's address space reads the ACEE the system built
- **Evidence.**
  - TSO logon and job initiation run RACINIT, and the ACEE ends up at ASXBSENV, in key-0 LSQA (the table above). A job whose card names neither `USER=` nor `PASSWORD=`, and has no exit-supplied identity, gets PROD (UD-4). A TSO SUBMIT normally carries the submitter's identity, and partial cards are unresolved (M-8).
  - The broker would be an OSE program that is APF-authorized, or that reaches authorized code. It reads ASXBSENV, then sends the userid and group to UFSD or the OSE STC on behalf of untrusted code in the same session.

  Confidence: documented (macros and RAKF code); runtime unverified (E-1). *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): for the two probed batch jobs, ACEE at `ASXBSENV` with subpool 255 observed; other jobs, the key and TSO still unverified (E-1)]*
- **Trust assumptions.**
  - No untrusted code runs authorized in that job step.
  - Problem-state code cannot write the ACEE or the ASXB.
  - Only authorized code changes ASXBSENV.
- **Subversion.**
  - Any SVC 244 holder, ADMIN for example, can authorize itself and change ASXBSENV, so it can impersonate anyone. This is no worse than UD-3: those users already control the system.
  - Untrusted code loaded into the broker's authorized step. Whether MVS 3.8j refuses a non-APF load in a step whose JSCBAUTH was set by SVC 244 is unknown (E-3).
- **Verdict:** feasible for ordinary users, under those conditions. **It needs new authorized code (the broker), which is the human's decision** (card escalation rule; spec §3.2).

### M-5 An OSE user SVC as the only way in
- **Evidence.**
  - On SVC entry the system supplies the current TCB and ASCB (`PSATOLD`/`PSAAOLD`). RAKF's own SVC 244 relies on this (`RAK0001.jcl:104`).
  - A type 3 or 4 SVC would read ASCB → ASXB → ASXBSENV → `ACEEUSRI`/`ACEEGRPN` and the ASID. It would copy them, with the request, into key-0 CSA for the server.
  - The caller needs no authorization, so untrusted OSE code never becomes authorized.

  Confidence: documented (macros); hypothesis as a design.
- **Trust assumptions.**
  - Only trusted installation can change the SVC table, LPA and the module.
  - The ACEE trust is the same as in M-4.
  - The SVC validates every caller pointer and length in the caller's key (spec §3.2; UFSD's U-2.3 is the anti-pattern).
- **Subversion.**
  - Authorized callers can change their own ASXBSENV, as in M-4.
  - Identity is per address space, because there is no TCB-level ACEE. This matches spec §3.1, which asks for separate address spaces.
  - Malformed parameter lists, if validation is wrong.
- **Verdict:** feasible, and the strongest candidate, because it needs no authorization for clients. **It is new authorized code: the human decides (card; spec §3.2 "no new SVC … until reviewed").**

### M-6 SSI (`IEFSSREQ`) called by unauthorized programs
- **Evidence.** The subsystem routine runs under the caller's TCB, in the caller's state and key. libc370's wrapper refuses unauthorized callers and MODESETs to supervisor state first (U-1.2, U-1.3). An unauthorized caller would enter the routine in problem state, key 8. The routine then cannot write key-0 storage, so whatever it gives the server lies in storage the caller can also write. Confidence: derived from documented storage protection (hypothesis).
- **Trust assumption.** None that holds.
- **Subversion.** The caller forges the request block, or skips the routine.
- **Verdict:** infeasible without an authorized component on the path. Whether MVS 3.8j even lets an unauthorized caller in does not change the verdict; it is not tested.

### M-7 The server pulls the identity with an SRB into the client's address space
- **Evidence.** There are no cross-memory services at the pin (table above). An authorized server can SCHEDULE an SRB into a named address space and read that space's ASXBSENV. Confidence: documented. *[Qualified 2026-12-01 (OSE-008 review R08-1): read "no cross-memory macros in maclib370; OS-level absence a hypothesis". The SRB route described here does not depend on that absence.]*
- **Trust assumption.** The ASID in the request is the sender's.
- **Subversion.** Without a trusted way in, the client writes the ASID itself and names someone else's address space.
- **Verdict:** infeasible alone. With M-5 the ASID can be trusted, but then M-5 already has the identity.

### M-8 JES2 batch job as the carrier of identity
- **Evidence.**
  - Work runs as a job whose ACEE comes from a valid `USER=`/`PASSWORD=` pair, or is PROD. Partial cards are unresolved (below).
  - MVS 3.8j itself does not pass the TSO user's ID to submitted jobs (`rakf/README.md:649-663`). **The pinned Sysgen applies ZP60034** (corrected after review R07-1):
    - it is in Sysgen's usermod list (`sysgen/sysgen.py:51`, description `:1697`);
    - its job ran with all steps RC 0000 in OSE-003 (`artifacts/evidence/ose-003/rework-r1/sysgen3/sysgen-attempt-1.log:9753-9780`);
    - RAKF's README says it is installed by default on MVS/CE (`README.md:657-663`).
  - ZP60034 replaces the TSO SUBMIT exit IKJEFF10 (`sysgen/usermods/ZP60034.jcl:78-138`). For each job card it appends `USER=<submitter>,PASSWORD=<logon password>`, when all of these hold (`:197-230`):
    - the address space has an ACEE and the user is RACF-defined;
    - a TSB exists (a TSO session), and the logon password is not blank;
    - the card has no `USER` or `PASSWORD` keyword;
    - the card has room for a comma.

    The user ID is the ACEE's, and the password is copied, in key 0, from the TSB, where TSO keeps the logon password in clear text (`:211-221`). The exit cannot supply anyone else's password (`:125-126`).
  - **Which identity a job gets.** It depends on the job card that reaches JES2, not on the route by itself (corrected after review R07-4):
    - **The card names `USER=` or `PASSWORD=` (either one).** The exit inserts nothing; it skips any card with either keyword outside quotes (`ZP60034.jcl:349-359`). What the job gets then depends on what reaches RAKF's RACINIT (`rakf/SRCLIB/ICHSFR00.hlasm`; corrected after reviews R07-6 and R07-7). **The outcomes below are hypotheses.** The RAKF source proves each branch only for the RACINIT parameter list it is given. How JES2 and job initiation pass a *partial* job card (only `USER=` or only `PASSWORD=`) to RACINIT, and whether JES2 rejects such a card before RACINIT is called, is not documented in any source read here. RAKF's README says only that a batch job needs both operands to run as a named user (`README.md:649-655`). Primary JES2 evidence or a permitted guest run (NEG-PL-05d) must settle these cases.
      - **A valid `USER=` and `PASSWORD=` pair**: the documented case (`README.md:649-655`). The user is found (`:437-447`) and the password hash matches (`:448-485`), so the job runs as that user. This is the only case that runs as a named user.
      - **`USER=` with a wrong `PASSWORD=`**: RACINIT rejects it as an invalid password (`:477-485`, `RACIINPW`).
      - **`USER=` without `PASSWORD=`**: rejected: "No password -> invalid" (`:450-451`). The exception, `PASSCHK=NO`, is available only to authorized callers (`:448-449`; UD-4 table).
      - **An unknown `USER=`**: rejected, "Not in Users table" (`:443-445`).

        Hypothesis: in these three cases the job does not run under any identity. The exact message and job outcome are not observed.
      - **`PASSWORD=` without `USER=`**: no user ID reaches RACINIT, which takes the "no UserID" branch (`:437-439`). A batch job is then given the default PROD/PRDGROUP (`:555-559`, `:596-598`), and the password is ignored. Because the keyword is present, the exit added nothing either, so this card would **run as PROD**, not as the submitter (hypothesis).
    - **The card names neither, and arrives through the TSO SUBMIT command with every exit condition met.** The exit adds the submitter, and the job runs as the submitter. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): **observed**: MVSCE02's job ran as MVSCE02/USER with no PROD message. The JCL listing shows the inserted card `USER=MVSCE02,PASSWORD=` with the password field blank, and the comment `GENERATED BY IKJEFF10`]*
    - **The card names neither, and nothing supplies them.** That covers a TSO SUBMIT where an exit condition fails (no ACEE, not RACF-defined, no TSB, blank logon password, or no room for the comma), and the card reader, RJE, or a program writing the internal reader directly. These jobs reach JES2 without a usable identity and run as PROD (documented: `rakf/README.md:635-652`). Hypothesis, not settled: a `PASSWORD=`-only card (above) would also run as PROD. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): the internal-reader case is **observed** (PROD/PRDGROUP, `RAKF0011I`). The other routes listed here, and the `PASSWORD=`-only hypothesis, were not run]*

    Sysgen's comment that "a job SUBMITted from TSO has no RAKF user" (`sysgen/jcl/finalize.jcl:139`) seems to describe submission by BREXX, not the TSO SUBMIT command. That is a hypothesis; E-5 checks it. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): the comment does not hold for the TSO SUBMIT command on this build: the eligible case ran as the submitter. Whether it describes BREXX submission was not tested]*

  Confidence, per case:
  - **Documented** (source, plus the OSE-003 apply log): that ZP60034 is applied and what it inserts; the full valid-pair case; and PROD for a card without credential keywords. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): now **observed**: that the exit is active and inserts the submitter for the eligible case, and PROD for a card with neither keyword through the internal reader]*
  - **Hypothesis**: every partial-card outcome (`PASSWORD=` only, `USER=` only, wrong password, unknown user) and the reading of `finalize.jcl:139`.
  - **Not observed**: the exit's behaviour at runtime (E-5). *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): observed for the eligible case only. The exit's other branches were not run]*
- **Trust assumption.** RACINIT at job start, and the passwords in JCL kept secret.
- **Subversion.**
  - Passwords in JCL. ZP60034 puts the clear-text logon password into every eligible submitted job's JCL (threat model T-11). *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): the password did not appear in the printed job output, the console or the hardcopy log (0 occurrences; counts only). The JES2 spool data set itself was not examined]*
  - A job whose card has no credential keywords and no exit-supplied identity runs as PROD, not as its submitter (documented). A `PASSWORD=`-only card probably does too (hypothesis, see above). *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): observed for the internal reader. The `PASSWORD=`-only case was not run]*
- **Verdict:** feasible for batch only, through the TSO SUBMIT exit or explicit passwords. It is not an IPC mechanism, and it copies the password. Runtime behaviour is confirmed by E-5. *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): E-5 has run and confirmed the eligible case]*

### Feasibility verdicts (acceptance 6)

| Mechanism | Verdict | Settles an unknown |
|---|---|---|
| M-1 client-asserted (UFSD as is) | **infeasible** | — |
| M-2 UFSD router reads caller ACEE | **infeasible** while clients are authorized | — |
| M-3 password login by the server | **feasible** for remote logins; not usable for local IPC | — |
| M-4 trusted authorized broker in the user's address space | **feasible, conditional**; new authorized code (human) | E-1 (ACEE key and subpool), E-3 (non-APF load in a step authorized by SVC 244) |
| M-5 OSE user SVC entry | **feasible**, best candidate; new authorized code (human) | E-1, E-2 (ACEE not writable by problem state) |
| M-6 SSI without authorization | **infeasible** | — |
| M-7 SRB pull using a client-named ASID | **infeasible** alone | — |
| M-8 batch job identity | **feasible, batch only** (ZP60034 TSO SUBMIT exit; copies the password) | E-5 (runtime confirmation of the exit) *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): E-5 run 2026-12-01: eligible case confirmed]* |

Conclusion: MVS 3.8j with RAKF offers no existing, unprivileged way for a server to learn its caller's identity. An unforgeable identity needs trusted authorized code at the entry: M-5, or M-4. That code reads the ACEE that RACINIT built at logon or job start. Both are proposals for new authorized code, so **this goes to the human for decision**, as the card requires. No code is written.

### Experiments that settle the unknowns (read-only, disposable leased guest; not run)

| ID | Experiment | Expected if the hypothesis holds |
|---|---|---|
| E-1 | An unauthorized probe, run as MVSCE02 in TSO and in batch, prints ASXBUSER, ASXBSENV, ACEEUSRI, ACEEGRPN and ACEESP. The storage key itself is privileged to read (ISKE), so it is inferred from `ACEESP` = 255, the LSQA subpool | ACEE present, user MVSCE02, subpool 255 *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): partly covered by E-5: in the probed batch job, ACEE present, user MVSCE02, subpool 255. TSO not probed]* |
| E-2 | Design only (negative test, `tests/security/PLAN.md` NEG-ID-02): MVSCE02 tries to store into its ACEE | S0C4 protection exception |
| E-3 | ADMIN user: authorize through SVC 244, then LOAD a module from a non-APF library | ABEND 306 means the load is refused; success means M-4 must forbid any load from user libraries |
| E-5 | Confirm ZP60034 at runtime, for the eligible case only (it shows that this path works, not that every TSO submission takes it). (a) MVSCE02 SUBMITs from TSO a job whose card names neither `USER=` nor `PASSWORD=`; the job prints its ACEE user. (b) The same job enters through the internal reader without the TSO SUBMIT command. For both, look for RAKF's PROD message (`WTOPROD`, `ICHSFR00.hlasm:1014-1019`), and count (do not print) password occurrences in the job's spooled JCL | (a) runs as MVSCE02 with no PROD message; (b) runs as PROD. The password count in spool decides how visible T-11 is *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): **run**: (a) MVSCE02, no PROD message; (b) PROD with `RAKF0011I`; 0 password occurrences in printed output, console and hardcopy log]* |

## Inventory of alternate paths to UFS data (acceptance 3)

Every route from the guest to UFS data that does not go through OSE, under the default Sysgen profiles. "Restrict" lists hypotheses for a site; none is OSE's to apply on upstream images (human decision, 2026-11-30).

| ID | Path | Who, by default | Default state | How a site could restrict it | Evidence |
|---|---|---|---|---|---|
| A-1 | **FTPD**: password login, then FACILITY FTPAUTH, then a UFSD session with `ufs_setuser` from the ACEE | All default users: FTPAUTH READ for ADMIN and USER. **Reads: every UFS file**, because UFSD never checks reads (OSE-005 U-4). Writes: mounts without OWNER, plus the user's own home | Installed, not started (recon, Sysgen README l.74; not in the OSE-003 IPL log: observed) | Do not start it; remove USER from FTPAUTH; keep it on the lab network only. Cleartext passwords | `profiles.conf:24-26`; `ftpd/src/ftpd#ufs.c:51-71`; `ftpd#aut.h:12-15` |
| A-2 | **HTTPD** static files: a UFSD session with **no owner** (`httpd/src/httpgufs.c:13-29`) opens docroot + request path (`httpopen.c:47-66`). Docroot defaults to `/www` (`httpprm.c:278`); Sysgen mounts `/www` read-only (`sysgen/mvslovers.py:675`) | Every request passes `auth_gate` before anything is served (`httppc.c:65-88`). A path that no `MOD=`/`LOC=` route claims is **public** (`httppc.c:284-295`). The shipped parmlib routes only `/zosmf/*` (`httpd/samplib/httpprm0:121-124`, copied by Sysgen, `mvslovers.py:826-841`), so static files under the docroot are served without authentication (documented, not run). Paths containing `..` are rejected (`httpopen.c:20-21`). An empty `DOCROOT` would expose the whole UFS tree | Installed, not started; port 8080 when started (recon) | Do not start it. Or add a `LOC=` route with `AUTH=` (and `RES=`) for the docroot, which makes the gate require authentication (`httppc.c:284-313`; `httpprm0:32-50`). Never set an empty docroot | as cited (corrected after review R07-3) |
| A-3 | **mvsMF REST file API** (inside HTTPD) | Any user who authenticates: the route `/zosmf/*` has `AUTH=TOKEN` (`httpd/samplib/httpprm0:124`), with credentials sent over HTTP Basic or as a token. `ufs_setuser` from the request ACEE. **Without an ACEE no owner is set**, so the empty owner can write to every mount without OWNER. Reads: every file | Not started with HTTPD | As A-2 | `mvsmf/src/ussapi.c:165-186`; OSE-004 T-6 |
| A-4 | **libufs used directly** by an authorized program | SVC 244 holders: ADMIN users, FTPD, HTTPD, UFSD. Any owner can be named, so they read and write anything UFSD serves. Ordinary users are refused (OSE-006, observed rc 4) | Always available while UFSD runs | Narrow FACILITY SVC244 (upstream) | U-1.4, U-3.2; UD-3 |
| A-5 | **Direct data set access** to `UFSD.ROOT`, `UFSD.SCRATCH`, `HTTPD.WEBROOT.UFS` and `<USER>.UFSHOME` | **Read: everyone** (UD-1, UD-2). Write: UFSROOT on the homes and webroot; ADMIN and STCGROUP ALTER on `UFSD.*` through `DATASET *`. Hypothesis: the specific home profile leaves ADMIN with READ only. A direct write while UFSD has the disk mounted risks corrupting it | Always | UD-2 "restrict" | UD-1, UD-2 |
| A-6 | **CSA in flight**: request paths and data in `UFSREQ` and `UFSBUF` | Any program, if CSA is not fetch-protected (hypothesis at runtime) | Always while requests are in flight | Fetch-protected subpool (upstream UFSD) | OSE-005 U-2.7, G-11 |
| A-7 | **Batch job whose card names neither `USER=` nor `PASSWORD=`** (PROD/PRDGROUP): the card reader, RJE, the internal reader without the TSO SUBMIT exit (M-8). A `PASSWORD=`-only card is unresolved (UD-4, M-8) | Anyone who can submit that way. Gets universal access, which is A-5 READ. Jobs submitted with the TSO SUBMIT command normally run as the submitter (ZP60034) | Always | Universal NONE (UD-1) | UD-4, M-8 *[Updated 2026-12-01 (E-5, observed twice on disposable guests; `2026-12-01-e5-tso-submit-identity.md`): internal-reader route observed as PROD]* |
| A-8 | **DASD volume access**: `DASDVOL * READ` is universal | Anyone. Whether a volume-level read reaches data sets the data set profiles protect is **open** | Always | Universal NONE for DASDVOL | `profiles.conf:1-3` |
| A-9 | **Host files**: the Hercules DASD image files on the host | The host operator only | Not a guest path | Host file permissions (outside the guest threat model) | ADR-0003 |

What follows for OSE: as long as A-1, A-3, A-5 and A-6 stay open, OSE cannot claim file confidentiality on default MVS/CE. As long as A-4 and A-5 stay open, OSE cannot claim integrity against ADMIN users. The OSE documentation must say this, and list the site settings that close the paths (spec §3.3: "disable or restrict alternate paths until secured").

## E-5 results carried in — 2026-12-01

The human approved E-5 and asked for its results to be carried into this audit. Full note: `2026-12-01-e5-tso-submit-identity.md`, harness `tests/experiments/e5/`. Two runs on new disposable volumes restored from the verified baseline snapshot. Run 1's TSO driver used a wrong message pattern; run 2 repeated the experiment cleanly.

| Case | Observed (both runs) | Changes here |
|---|---|---|
| (a) TSO SUBMIT by MVSCE02 of a card with neither keyword | ACEE user MVSCE02, group USER, `ACEESP` 255; no PROD message; JCL listing shows `USER=MVSCE02,PASSWORD=` (blank) `GENERATED BY IKJEFF10` | M-8 eligible case: documented → observed |
| (b) Same card through the internal reader, without TSO SUBMIT, submitted by a job running as MVSCE01 | PROD/PRDGROUP, `ACEESP` 255, `RAKF0011I` | UD-4/A-7 for this route and card: observed; the submitting job's identity did not carry over in this case |
| Passwords | 0 occurrences of either guest password in printed output, console and hardcopy log | T-11: printed output clean; spool data set not examined |

**Unchanged:**
- Partial cards (`PASSWORD=` without `USER=`, and the other partial cases) remain unresolved (UD-4; NEG-PL-05d).
- The card reader and RJE routes were not run.
- The exit's ineligible branches were not run.
- The TSO session's ACEE and every storage key remain E-1.
- `ASXBPSWD` was not read.

**Also qualified in this round (human request):** the control-block table's "Cross-memory services | absent" row and M-7's evidence. Both now carry a *[Qualified 2026-12-01 (OSE-008 review R08-1)]* marker: the macros are not in maclib370, and OS-level absence is a hypothesis.

The statements above carry inline *[Updated 2026-12-01 (E-5) …]* markers; their original wording is kept.

## UD-5 — Ordinary users can issue operator commands through the internal reader (observed, 2026-12-01)

OSE-008 experiment EXP-007 (`2026-12-01-exp007-unprivileged-start.md`) met this card's escalation trigger. The coordinator stopped and reported privately. **Human decision, 2026-12-01: record it as an upstream issue.** As with UD-1..UD-4, upstream reporting is the human's, OSE does not fix upstream defaults, and the audit continues with UD-5 as a property of the platform.

- **Observed:** ordinary user MVSCE02 ran a batch job that wrote, through IEBGENER to `SYSOUT=(A,INTRDR)`, the JES2 command card `/*$VS,'S OSEXP7'` ahead of a JOB card. JES2 issued the command (`$HASP120 INTRDR $VS,'S OSEXP7'`), and the procedure started as a started task under RAKF's default STC account (`RAKF0010I … USING DEFAULT STC ACCOUNT`).
- **Consequence (documented):** STCGROUP holds `FACILITY SVC244 READ` and `DATASET * ALTER` (`sysgen/profiles.conf:6, 38`), so whatever a started procedure runs has that authority.
- **Not observed:**
  - commands other than START;
  - whether a shipped procedure lets the starter choose the program or exec it runs. That would give an ordinary user APF authorization through SVC 244, a full privilege escalation;
  - TSO SUBMIT with the card first;
  - the active JES2 internal-reader authority.
- **Not effective (observed):** SVC 34 from an unauthorized program. JCL command statements (`// S …`) prompt the operator (`IEF166D`) and run only if the operator replies Y.
- **For OSE:**
  - OSE must not assume that only operators can issue commands or start address spaces on default MVS/CE.
  - The inventory of alternate access paths gains **A-10**, in two parts:
    - **Observed:** an ordinary user can START a procedure that is already in the PROCLIB concatenation, and it runs under the default STC account (STCGROUP). In EXP-007 that was the fixed procedure `OSEXP7`, which runs only `IEFBR14`. It accessed nothing.
    - **Hypothesis, not tested:** that this reaches UFS or data-set access of the user's choosing. That needs a shipped procedure that accepts a user-selected program, library, exec or access target as a start parameter, or that does something useful to the user unprompted. No such procedure has been identified or tried.

    How a site could restrict it (**hypothesis, not tested**): lower the internal reader's JES2 command authority in the active JES2 parameters, and give started tasks a non-default identity without SVC244 or `DATASET * ALTER`. Neither change was made or tried, and the active JES2 parameters were not read (EXP-007 note, "Not observed").
  - Threat model T-13 records it. PM-B in the OSE-008 audit should cite it when OSE-008 is next revised.
