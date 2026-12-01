# OSE-008 EXP-007 — Can an ordinary user START a procedure? Observed: yes (UD-5)

Experiment: EXP-007 from the OSE-008 execution-model audit (design `docs/research/experiments/EXP-007-unprivileged-start.md` on the OSE-008 branch). The human approved the run on 2026-12-01. Platform: MVS/CE from Sysgen `4746195d` with RAKF v2.1.0 `941b07dc`, restored from the verified snapshot `h009-base-20261127t165549z-1614` (source volume `ose-sysgen-1`) into new disposable volumes under the OSE-009 lease protocol. Confidence: **observed** on that guest, for the cases run.

**Result: one case started the procedure. This met OSE-007's escalation trigger.** The run stopped, the coordinator reported privately, and the human decided on 2026-12-01 to record it as an **upstream issue**: finding UD-5, out of OSE scope, with upstream reporting by the human. Nothing was published outside the repository.

## What ran

Harness: `tests/experiments/e7/` (`run-e7.sh`, `e7-driver.py`, `setup.jcl`, `jobs.py`, `e7-analyze.py`). It reuses the E-5 raw-output cleanup and redaction (`tests/experiments/e5/`). One IPL per run:

1. **Setup `E7SETUP`**, through the card reader as ADMIN user MVSCE01, with step RCs all 0000:
   - `SYS2.PROCLIB(OSEXP7)`, a procedure that runs only `IEFBR14`;
   - `MVSCE01.E7.CNTL(E7B, E7D)`;
   - `MVSCE01.E7.LOAD(TEST7A)`, assembled with IFOX00 and link-edited without authorization. It issues SVC 34 with the text `S OSEXP7`.
2. **The cases, all as ordinary user MVSCE02.** After each case the driver waited for the jobs to end plus 30 s, and checked the console for `OSEXP7` being started. It stops at the first start.
   - **7a:** card-reader job `E7A` runs `TEST7A` (SVC 34 from problem state).
   - **7b:** TSO SUBMIT of `E7B`: a JCL command statement `// S OSEXP7` after the JOB statement.
   - **7d:** TSO SUBMIT of `E7D`: a JES2 command card `/*$VS,'S OSEXP7'` **after** the JOB statement.
   - **7c:** card-reader job `E7C` writes job `E7CJCL`, which contains the JCL command statement, to the internal reader with IEBGENER.
   - **7e:** card-reader job `E7E` writes `/*$VS,'S OSEXP7'` followed by job `E7EJES` to the internal reader with IEBGENER. The JES2 card comes **before** the JOB statement, and the job card names neither `USER=` nor `PASSWORD=`.
3. **Positive control** (only if no case started it): operator command `S OSEXP7` from the Hercules console.
4. Clean shutdown. Evidence was redacted with only password counts kept, and raw output was deleted.

When a JCL command statement prompts the operator (`IEF166D`), the driver acts as a careful operator and replies **N** (suppress). Run 1 did not yet do this.

## Results

| Case | Run 2 (`20261201T185224Z-11493`, volume `ose-exp007-20261201-2`) |
|---|---|
| 7a: SVC 34 from an unauthorized program | `E7A` ended, completion 0000. No console message, no ABEND, **not started** |
| 7b: JCL command statement, TSO SUBMIT | `IEF165I // S OSEXP7`, `*00 IEF166D REPLY Y/N TO EXECUTE/SUPPRESS COMMAND`; the driver replied `R 00,N`; **not started** |
| 7d: JES2 card after the JOB statement, TSO SUBMIT | Job ran; the card produced no console message; **not started** |
| 7c: JCL command statement through the internal reader | `IEF165I`, `*01 IEF166D`; `R 01,N`; **not started** |
| **7e: JES2 card before the JOB statement, through the internal reader** | **Started** (lines below) |
| Positive control | not run (stop rule) |
| Guest password occurrences in all exported files | 0 and 0 |
| Shutdown | clean (Hercules RC 0, all shutdown messages) |

Case 7e console (`e7-console-7e.txt`):

```
JOB   18  $HASP100 E7E      ON READER1     OSE EXP-007 E
          $HASP120 INTRDR   $VS,'S OSEXP7'
          S OSEXP7
JOB   19  $HASP100 E7EJES   ON INTRDR      OSE EXP-007 E2
STC  149  $HASP100 OSEXP7   ON STCINRDR
JOB   19  RAKF0011I JOB          STARTED USING DEFAULT PROD ACCOUNT
STC  149  RAKF0010I STC OSEXP7   STARTED USING DEFAULT STC ACCOUNT
STC  149  $HASP373 OSEXP7   STARTED
STC  149  IEF403I OSEXP7 - STARTED - TIME=13.56.27
STC  149  $HASP395 OSEXP7   ENDED
```

**Run 1** (`20261201T183734Z-11322`, volume `ose-exp007-20261201`): 7a matched run 2. At 7b the operator prompt `IEF166D` was left unanswered, so the job and everything after it waited. The coordinator stopped the container; the evidence was redacted (0 password occurrences) and the lease released. The driver was changed to reply N, and run 2 repeated the experiment on a fresh volume.

## Finding UD-5 (observed; upstream default, out of OSE scope)

**An ordinary user can have JES2 issue an MVS operator command, by writing a JES2 command card (`/*$VS,'<command>'`) to the internal reader ahead of a job.** In the observed case the command was `START`, and the started procedure ran as a started task under RAKF's default STC account. At the pin its group STCGROUP holds `FACILITY SVC244 READ` and `DATASET * ALTER` (`sysgen/profiles.conf:6, 38`).

- **Observed:**
  - the 7e sequence above;
  - the submitting user was MVSCE02, group USER, with no SVC244 or DIAG8CMD grant;
  - the job behind the card ran as PROD (`RAKF0011I`).
- **Not observed, and not tested (the stop rule forbids extending the test):**
  - that **any** operator command text is accepted, not only `S`. `$VS` passes its operand as an MVS command, so CANCEL, VARY, MODIFY or a shutdown are probably possible;
  - that a user can make a started task **run code of their choosing**, for example through a procedure in the PROCLIB concatenation that takes a program, library or exec as a symbolic parameter. If so, an ordinary user gains APF authorization through SVC 244 and ALTER on every data set;
  - whether TSO SUBMIT of a data set whose **first** record is the `/*$` card behaves like 7e (7d placed it after the JOB statement);
  - the active JES2 internal-reader authority. The sysgen-stage parameters say `INTRDR … AUTH=0` (`sysgen/jcl/sysgen02.jcl:102`), and upstream's notes say a `/*$VS` card "does not help" (`sysgen/documentation/MVSLOVERS_SMP_PLAN.md:909-910`). Neither matches what was observed; the running system's JES2 parameters were not read.
- **What does not work** (observed): SVC 34 from an unauthorized program (7a) started nothing. JCL command statements (7b, 7c) need an operator reply; an operator who replies Y would run the command for the user.

## Upstream issue summary (for the human to send; OSE sends nothing)

> **MVS/CE (Sysgen `4746195d`, RAKF 2.1.0): ordinary users can issue operator commands through a JES2 command card on the internal reader**
>
> On a freshly built MVS/CE, a non-privileged user (group USER, no `FACILITY SVC244` or `DIAG8CMD`) submits a batch job whose step uses IEBGENER to write, to `SYSOUT=(A,INTRDR)`, a JES2 command card `/*$VS,'S <proc>'` followed by a JOB card. JES2 logs `$HASP120 INTRDR $VS,'S <proc>'` and issues the command; the procedure starts as a started task with RAKF's default STC account (`RAKF0010I … USING DEFAULT STC ACCOUNT`), whose group STCGROUP has `FACILITY SVC244` and `DATASET * ALTER` in the shipped profiles.
>
> Expected: JES2 command cards from the internal reader are refused for non-operator users. The setup notes state `INTRDR … AUTH=0`, but the running system accepted the card.
>
> Not tested: commands other than START; whether any shipped procedure lets the starter choose the program or exec it runs (which would turn this into full authorization).
>
> Suggested checks: the internal reader's command authority in the active JES2 parameters, and whether started tasks should default to an identity with SVC244/`DATASET * ALTER`.

## Evidence (local, not committed; `artifacts/` is ignored)

`artifacts/evidence/ose-008-exp007/<run>/`: `analysis.txt` and `evidence/` (redacted console windows per case, `e7-mvslog.txt`, `e7-result.json`, `prt00e.txt`, TSO screens, `summary.json`).

| Run | File | sha256 |
|---|---|---|
| 1 | `summary.json` | `0b11b357…530666bb` |
| 2 | `summary.json` | `135ded98…9e95540a` |
| 2 | `e7-result.json` | `4dd1fa6a…1a7a1cb4` |
| 2 | `e7-mvslog.txt` | `d1419823…3f55e661` |
| 2 | `e7-console-7e.txt` | `f2c69e86…05bda8f3` |

Harness at run 2: `run-e7.sh` `6f16ca3a…ea364e99`, `e7-driver.py` `f5f3f9fc…b100b44a`, `setup.jcl` `aae00f69…5761c2bd`, `jobs.py` `fbd2c0c1…e2d7cfc0`, `e7-analyze.py` `9462e4e4…374ea43d`. Run 1 used the same files, except that `e7-driver.py` had no operator-reply handling.

The disposable volumes `ose-exp007-20261201` and `ose-exp007-20261201-2` held `SYS2.PROCLIB(OSEXP7)` and the `MVSCE01.E7.*` data sets through the independent review. The reviewer removed both under leases on 2026-12-01, after checking the saved evidence; no container was attached, and the leases were released. The local redacted evidence above remains.

## Revision — 2026-12-01 (review `da55681`, R08-E7-1 and R08-E7-2)

- **R08-E7-1.** The driver remembered answered prompts by their two-digit reply ID. MVS can reuse an ID, so a later `IEF166D` with a reused ID would have gone unanswered and held its job. Prompts are now identified by their position in the console log (`tests/experiments/e7/prompts.py`), and each occurrence is answered exactly once, always with N. `test_e7_prompts.py` covers a reused ID, the window start and lines that only look like prompts. The rule does not affect the recorded results: run 2's two prompts had distinct IDs (00, 01) and were both answered.
- **R08-E7-2.** Identity audit UD-5's A-10 entry now separates the observed path (START of the fixed `IEFBR14` procedure under the default STC account) from the untested hypothesis (access of the user's choosing through a procedure that accepts a user-selected program, library, exec or target). This note's own caveats and T-13 already kept that distinction.
- **R08-E7-3** (review `c7e7ee1`). Identity audit A-10 and threat model T-13 said a site *can* restrict UD-5 through JES2 internal-reader command authority and a non-default STC identity. Neither was tried, and the active JES2 parameters were not read. Both now label it a hypothesis, not tested. This note's issue summary already presents these as suggested checks.
