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
- Ordinary users: not a privilege-escalation path on the default platform, provided RAKF is active.
- ADMIN, STARTED, STCGROUP and UFSROOT: their members already hold system control by design.
- The fail-open path is an upstream design choice and out of OSE scope, under the same human decision as UD-1 and UD-2.

**Not verified.** If an authorized client ABENDs, JSCBAUTH may stay set for the rest of a TSO session, which is a single job step. This matters only to users who already hold READ on SVC244. It is an experiment for a later guest run.

## Consequences for the rest of OSE-007

- UD-1 and UD-2 are inputs to the alternate-path inventory (acceptance 3) and the threat model (acceptance 5). They are not findings OSE has to fix.
- Any server-side identity mechanism (acceptance 1 and 6) only protects requests that go through the server. UD-2 means file confidentiality and integrity also depend on site configuration outside OSE.
- Any OSE mechanism that requires clients to be APF-authorized through SVC 244 limits clients to ADMIN members (OSE-006). Widening that grant would give those users control of the system (UD-3). The trusted-broker requirement (OSE-005 U-1/U-3, status risk list) stays.
