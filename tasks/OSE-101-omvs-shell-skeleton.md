# OSE-101 — OMVS shell skeleton: start, prompt, exit (single-user lab)
Status: MERGED (2026-12-02, `024859e`; r3 VERIFIED; human accepted the authorized context and the TAXESTAX residual as an open lab risk; single-user lab only)
Milestone: M1 (single-user lab only)
Dependencies: OSE-010 (human M0b acceptance); ADR 0009
Owner: coordinator
Risk: high (the shell runs authorized through SVC 244 in the lab)
Model tier: standard
Reviewer tier: high and human (authorized execution context)
Budget: local-only
Branch: task/OSE-101-omvs-shell-skeleton
Guest resources: lease required (disposable images)
Baseline commit: b9d75d7

## Goal and non-goals
Goal: a TSO command `OMVS` (name cleared by OSE-011) that starts, shows a prompt, reads lines through the TSO terminal APIs (OSE-011), runs built-in `exit`, and returns to READY cleanly, also after attention or an error. Per ADR 0009 it obtains authorization through SVC 244 only as a user who holds that grant, and states its lab-only status at start.

**Authorization lifetime** *[Revised 2026-12-01 (OSE-010 review R10-3)]*: SVC 244 sets or clears `JSCBAUTH` for the whole job step, which is the TSO session (UD-3). The shell sets it around UFSD calls only and **clears it before** every external command, every return to READY, and on its attention and recovery (ESTAE) paths. This limits accidents, not the ADMIN user (ADR 0009). Whether `JSCBAUTH` stays set after an ABEND the shell's recovery does not catch is unverified (identity audit UD-3); until measured, that is an **open lab risk**, not a claim that authority is transient.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- ADR 0009; OSE-011 terminal audit; OSE-004/012 toolchain and C subset; libc370 `__autask`/SVC 244 helpers (OSE-008 X-2); spec §3.1.
- UD-3 (what SVC 244 grants) and UD-5/T-13: the lab shell must take no program or library from untrusted input.

## Allowed files / interfaces
`src/omvs/` (new), its build files, `tests/host/` for host-testable parts, `tests/guest/omvs/`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Guest test as an ADMIN-class lab user: `OMVS` starts, the prompt appears, `exit` returns to READY, and repeated starts leave no task behind and do not reduce free storage, as a probe measures them in the guest: the job step's TCB count, and the largest block and the total of subpool 0 obtainable in 4 KiB steps, each compared with the session's first probe (taken before any shell ran), and checked against the job and console logs. Other subpools, LSQA, free pieces under 4 KiB and ENQs are not measured; those gaps are recorded as lab limits. *[Revised 2026-12-02 (OSE-101 review R101-3; human decision). Narrowed to the measure 2026-12-02 (review R101-5); human confirmed 2026-12-02.]*
2. Attention and a forced program error inside the shell end it cleanly, with a message and READY.
2a. The actual `JSCBAUTH` bit (JSCB+236 X'01', read by a probe or test hook) is recorded at READY after `exit`, after attention, after a recovered error, and after an ABEND that bypasses the shell's recovery. Expected: clear in every case except possibly the last; the last case's result is recorded either way and, if set, stays an open lab risk for the human. *[Revised 2026-12-01 (OSE-010 review R10-3)]* The "while an external command runs" case moved to OSE-103 acceptance 6. *[Revised 2026-12-02 (OSE-101 review R101-4; human approval)]*
3. As MVSCE02, who has no SVC 244 grant, `OMVS` refuses file access with a clear message; it does not ABEND and gains no authority.
4. `python scripts/check_repo.py` and the host suite pass.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- The shell would need to stay authorized while running user code → record it; it is the exposure ADR 0009 accepts for the lab, and it needs explicit human confirmation before the first guest run.

## Handoff
- **Changed files / commits** (baseline `b9d75d7`):
  - `src/omvs/`:
    - `omvs.c` is the shell;
    - `omvsterm.c` is the terminal adapter (TPUT/TGET as SVC 93, STAX attention exit as SVC 96);
    - `omvsauth.c` handles the SVC 244 lifetime and the JSCBAUTH read;
    - `omvsline.c` classifies lines;
    - `osejscb.c` is the read-only probe;
    - `omvs.h` is the shared header.
  - `tests/guest/omvs/`: `build.sh`, `deploy.jcl`, `omvs_guest.py` (driver), `omvscheck.py` (checks and verdict), `run.sh`.
  - `tests/host/test_omvs_guest.py`: 10 tests.
  - This card, `docs/status.md`, `tasks/usage.jsonl`.
- **Design, with sources** (each file's header cites its pinned lines):
  - **TPUT/TGET** are issued as SVC 93 with the registers the macros build (maclib370 `e85286a7`):
    - TGET option byte X'80' (EDIT,WAIT), TPUT X'00';
    - the input length comes back in R1, as MVP EZASMI uses it.
  - **STAX** gets the 20-byte list of `STAX.macro` `.LROUT`. The exit reads the user parameter at +8 of its list (MVP AUPGM:931; IKJTAXE `TAXEUSER`) and only sets a flag. The shell acts on it after TGET.
  - **The exit routine sits inside `attn_on()`**, addressed by an `=A()` literal, the way libc370 places try()'s `RETRY` (`@@@try.c:57, 141-142`). The listing is in `artifacts/evidence/ose-101/build/omvsterm.lst`.
  - **Authorization:**
    - RAKF SVC 244 is called directly (R0 = 0; R1 = 1 to set, 0 to clear; rakf `941b07dc` RAK0001.jcl).
    - `auth_end()` clears whenever the bit is set and runs on every way out of `main()`: exit, attention, and the recovery path (libc370 `try()` ESTAE).
    - The skeleton holds authorization only at start, to check whether the user has the grant, and in the test hooks. OSE-102 adds the UFSD use.
    - **Accident limit only; the ADMIN user can set the bit at will (ADR 0009).**
  - **Invocation is `CALL '<hlq>.OSE.LOAD(OMVS)'`**, not the bare command name `OMVS`. Installing the name needs a link-list or logon-procedure change, which is a human decision (escalation trigger: no RAKF, profile or upstream change was made). The name itself was cleared by OSE-011.
  - **Two builds:**
    - `OMVS` has no test hooks: `_jscb` is "command not found", as observed.
    - `OMVST` (`-DOMVS_TEST_HOOKS`) has `_jscb`, `_auth`, `_abend`, `_abendx` and `_echo`, and is for guest tests only.
- **Commands run, RC, evidence paths:**

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | No compiler or assembler warnings after renaming three externals that collided at 8 characters (`TERM@ATT`). sha256: OMVS `9f36b117…bb563d15`, OMVST `ddeb1da1…67f991cc6`, OSEJSCB `95a5e8ba…67091605f`, OSELOAD.xmit `cb58e083…f0a99cd` (3 members). `artifacts/evidence/ose-101/build/` |
| Guest run 1 | `DASD_VOLUME=ose-g101-a sh tests/guest/omvs/run.sh` | 2026-12-02 05:36 | 1 | The harness's prompt pattern did not allow TSO's leading blank (`^\$` against ` $`). Deploy, baseline probe and both banners worked, including MVSCE02's refusal text. `…/runs/20261202T053630Z-17502/` |
| Guest run 2, after the pattern fix only (no source change) | same | 2026-12-02 05:44 | 0 | All 21 required checks True; clean shutdown; 226 s. `…/runs/20261202T054436Z-20021/`: `summary.txt` sha256 `edd83909…bf67b0afb`, `run/result.json` sha256 `c951310b…ae870f75` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 251 tests OK (241 before + 10 new), 419 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | count of either guest password in both run directories | 2026-12-02 | — | 0 and 0 (counts only) |

- **Acceptance results** (run 2; screens `a-*.txt` for MVSCE01 and `b-*.txt` for MVSCE02, `result.json`):
  1. **Start, prompt, exit, repeated starts: PASS.**
     - The banner and "SINGLE-USER LAB ONLY" appear, then the prompt, then `exit` returns to READY with "omvs: exit 0".
     - Five more starts behaved the same (three plain, one with commands, one at the end).
     - `exit 7`, an unknown command and `exit abc` give the expected messages.
     - **Limit:** "no task, ENQ or storage left behind" is shown only by every later start working and by no ABEND or IEA/IEF error on the screens or the console during the sessions. Storage and ENQs were **not measured directly**.
  2. **Attention and forced error: PASS.**
     - PA1 at the prompt: TGET returned **rc 8** (observed), then "omvs: attention (TGET rc=8) - leaving the shell", exit 130, READY.
     - `_abend` (U3901 inside `try()`): "omvs: recovered from ABEND S000 U3901 - authorization cleared", exit 134, READY.
  - **2a. JSCBAUTH bit, read by `OSEJSCB` at READY:**

| Case | In the shell | At READY after |
|---|---|---|
| before any shell (baseline) | — | 0 (TESTAUTH 4) |
| after `exit` | — | 0 |
| `_auth` | 1 while held, 0 after | — |
| after attention | END line 0 | 0 |
| after recovered ABEND U3901 | 1 before the ABEND, 0 at END | 0 |
| during an external command | n/a: no external commands until OSE-103 | — |
| after an ABEND with no shell recovery (`_abendx`) | 1 just before; TSO showed `OMVST ENDED DUE TO ERROR+` | **0** |
| next `OMVS` start and exit after that | — | 0 |

  - **The unrecovered case was observed once.**
    - The bit was clear at the next READY, but what cleared it is **not identified**. It could be the TMP's handling of the abended command, or RTM; that is a hypothesis.
    - The abend code was not displayed (only the `+` second-level marker), so U3902 is inferred from the code, not observed.
    - This does **not** close identity audit UD-3 in general: an ABEND of the TMP itself and other paths are untested. The card's open lab risk is reduced to "observed cleared in one TMP path, mechanism unknown".
    - Whatever the cause, the shell's own start-and-exit clears any bit it finds set (`auth_end()` runs when the bit is set).
  3. **MVSCE02: PASS.**
     - "omvs: file access refused: this user has no SVC 244 grant." plus the ADMIN note; no ABEND.
     - `_auth` in OMVST: begin rc=1, JSCBAUTH 0 and TESTAUTH 4 throughout. The probe after it reads 0.
     - The refused SVC 244 RACHECK wrote **no** console message (0 lines naming SVC244).
  4. **Repository checks and host suite: PASS** (above).
- **Other observations:**
  - **TGET EDIT keeps case and inner blanks:** `_echo Mixed Case  text` came back with length 22 and unchanged (observed).
  - **Encoding:** the `[` and `]` that cc370 compiled into the `_echo` format string were displayed as `Ý` and `¨` on the 3270, so the compiler's code points for brackets differ from the terminal code page.
    - This is observed on the screen. Which code pages are involved is a hypothesis (for example IBM-1047 against CP037).
    - It matters for spec §3.3 and the OSE-102/104 byte handling. The harness's `_echo` regex therefore did not match (`data.echo` is empty). It is not a required check, and the harness was left as it ran.
- **Tests not run and why:**
  - JSCBAUTH "while an external command runs": there are no external commands until OSE-103, which must repeat this row.
  - Direct storage or ENQ measurement: no tool for it in the harness; see the limit under acceptance 1.
  - A full-screen terminal and TGET ASIS: not in scope (OSE-011 A-5 keeps line mode first).
- **Decisions / ADRs:** none new.
  - Invoking through `CALL` rather than the bare command name is recorded above for the human.
  - No escalation trigger fired:
    - no new authorized code or SVC (the shell only calls the existing RAKF SVC 244, as libc370 `__autask` does);
    - no profile, RAKF or upstream change;
    - the shell never stays authorized while running user code.
- **Known defects / blockers:**
  - The `_echo` bracket mismatch above, in the test build only.
  - The unrecovered-ABEND mechanism is not identified.
- **Next action:**
  - Independent high-tier and human review of `b9d75d7..HEAD` (authorized execution context).
  - The reviewer may rerun `DASD_VOLUME=<new disposable> sh tests/guest/omvs/run.sh` under a lease.
  - The disposable volume `ose-g101-a` is kept until the review; remove it under a lease afterwards.
- **Usage/cost if available:** not measured.
### Rework after review r1 — 2026-12-02

Commits `d8fa025` (code, harness) and this documentation commit; review record merged in `84786c3`.

- **R101-1 (SVC 244 clear not checked): fixed.**
  - `auth_end()` now returns `JSCBAUTH` read from the JSCB after the clear (`src/omvs/omvsauth.c`).
  - `finish()` in `omvs.c` runs on every way out of the shell. If the bit is still set, `fatal_end()` says so ("omvs: SECURITY: JSCBAUTH is still set …"), tells the user to LOGOFF, and ABENDs U3903, so TSO shows "ENDED DUE TO ERROR" instead of a clean end. The start-up grant check is handled the same way.
  - **Lab handling:** LOGOFF ends the TSO job step and its JSCB. The guest run verifies this: a new MVSCE01 logon after the failure reads `JSCBAUTH=0`, and the JSCB address differs (`9DC7B4` before, `9DC814` after).
  - Test hook `_clearfail` (OMVST only) skips the SVC 244 clear, as if RAKF had refused it, so the bit is really still set when `finish()` checks it.
- **R101-2 (failed STAX cancel ignored): fixed.**
  - `attn_off()` returns the SVC 96 RC and stays active unless the RC is 0.
  - `finish()` ends with the same message, LOGOFF instruction and ABEND U3904 if the cancel failed.
  - Test hook `_staxfail` (OMVST only) does the real cancel, then reports RC 99, so the failure path runs without leaving a live exit behind.
  - **Limit:** whether ending the CALLed task removes a still-queued STAX exit is not verified from pinned sources. The message therefore asks for LOGOFF.
- **R101-3 (resources unverified): measured, and the criterion amended for ENQ by human decision.**
  - `OSEJSCB` now prints `TASKS` and `FREEK` (method and cited offsets in its header):
    - `TASKS` counts the TCB tree from TCBJSTCB through TCBLTC and TCBNTC;
    - `FREEK` is the largest subpool 0 block a conditional GETMAIN gets, freed at once.
  - Required check `resources_stable` compares these across the probes.
  - ENQs are not measured. OMVS links libc370 `lock()` (`src/mvs/lock/@@lk.c`), which ENQs `CLIBLOCK` with step scope, and no unauthorized ENQ display was found for MVS 3.8j.
- **R101-4 (external-command row): moved to OSE-103 acceptance 6**, with human approval on 2026-12-02.
- **New observation (identity audit UD-3):**
  - The shell's state lines and every probe in the same logon show the **same JSCB** (`9DC7B4`; job-step TCB `9CECF8`). So the bit set inside OMVS is the session's bit, as the card assumes.
  - After both U3903 (`_clearfail`, bit 1 just before) and U3902 (`_abendx`), the next probe read 0, so something in the TMP or RTM path clears it. The mechanism is still **not identified**: two observations, both on the CALL path.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | No warnings. sha256 OMVS `aac92e9e…e59e8fd2f8a`, OMVST `64d67f26…a15a10098c0`, OSEJSCB `e1f83655…7f712cbc26ce2`; full values in `artifacts/evidence/ose-101/build/sha256.txt`; OSELOAD.xmit `fcb38ee4…2a667faf` |
| Guest run 3 | `DASD_VOLUME=ose-g101-b sh tests/guest/omvs/run.sh` (new disposable volume restored from `h009-base-20261127t165549z-1614`, under the script's lease) | 2026-12-02 07:47 | 0 | All 27 required checks True; clean shutdown; 266 s. `…/runs/20261202T074729Z-25192/`: `summary.txt` sha256 `2e81bb01…69f20f`, `run/result.json` sha256 `eee780a5…a8a702` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 255 tests OK (251 + 4 new), 427 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files containing either guest password in run 3 | 2026-12-02 | — | 0 and 0 (counts only) |

Run 3 measurements (`result.json` `data.resources`):
- `TASKS=4` and `FREEK=7924` at every probe of session A: baseline, after `exit`, after five more starts, after attention, after the recovered and the unrecovered ABEND, after the next start, after `_staxfail` and after `_clearfail`. The same values held in sessions B and C.
- `_staxfail`: "the attention exit was not cancelled (STAX rc=99)", "not returning to READY normally", FATAL state JSCBAUTH 0, `OMVST ENDED DUE TO ERROR+`, no `omvs: exit` line. The probe after it reads 0.
- `_clearfail`: CLEARFAIL-HELD JSCBAUTH 1, "SECURITY: JSCBAUTH is still set", FATAL state JSCBAUTH 1, `OMVST ENDED DUE TO ERROR+`, no `omvs: exit` line. The probe after it reads 0 (see the observation above). Session C, after LOGOFF and a new logon, reads 0.
- All earlier checks passed again, including MVSCE02's refusal (no authority, no ABEND) and 0 console lines naming SVC244.

Not run: an ENQ measurement (amended above) and a real RAKF refusal of the clear. The latter would need a profile change between set and clear, which is an escalation trigger, so `_clearfail` simulates it.

Next action: focused independent high-tier re-review of `84786c3..HEAD` (the rework, plus `d8fa025`), then human review of the authorized execution context. The disposable volume `ose-g101-b` is kept until then.

### Rework after review r2 — 2026-12-02

Review record `fa9b286` fast-forwarded into the task branch; code and harness in the commit after it.

- **R101-2 (a real failed cancel could leave an exit pointing into freed code): fixed by design, and tested with the exit really queued.**
  - The STAX exit routine is now **CVTBRET**, the `BR 14` the nucleus keeps at CVT+X'52' (pinned `CVT.macro`: `CVTEXIT SVC 3` at X'50', `CVTBRET BR 14` after it; CVT from FLCCVT, PSA+X'10'). It is not code in the CALLed module.
    - A stale exit can therefore only absorb attentions; it cannot run freed storage.
    - The shell sees attention as TGET RC 8, observed in every run.
    - The module-internal `ATTNEX` routine and its flag are gone.
  - `_staxfail` now skips the cancel for real (RC 99 reported, exit still queued) before U3904.
    - Afterwards PA1 at READY drew TSO's normal attention response (`!`, shown as `|`) and READY.
    - The next probe worked with JSCBAUTH 0, and TASKS and storage were unchanged.
    - So the queued exit did not take the attention, which is consistent with ABEND purging it (IKJTCB `TCBPTAXE`). That is an observation; the guarantee comes from CVTBRET.
  - **Residual, recorded:** the TAXE also keeps the STAX list's address (IKJTAXE `TAXESTAX`, static storage of the module). With no buffers it is not known to be used after STAX returns. Unverified.
  - **Tried and dropped:** counting queued exits through `TSBSTAX`. The TSB is fetch-protected: the probe ABENDed S0C4 in run `20261202T103410Z-30337`, and so did `_jscb` in run `20261202T104127Z-32868`. There the shell's own recovery caught it ("recovered from ABEND S0C4", authorization cleared). Reading it would need authorized code, which is an escalation trigger.
- **R101-5 (storage oracle could pass a leak): fixed.**
  - `resources_stable` now compares every probe with `baseline`, the session's first probe before any shell ran.
  - It requires an equal task count, and a largest block and a total no smaller than the baseline.
  - The probe adds `TOTALK`: it holds the largest block, repeats until under 4 KiB is left, then frees all.
  - The claim in acceptance 1 is narrowed to exactly this measure (above). Its output now fits 80 columns: the first version wrapped, and run `20261202T104127Z-32868` could not parse it.
  - Host tests cover a drop from the baseline in either value.
- **R101-6 (shell started without an attention exit): fixed.**
  - If STAX fails, the shell says "attention exit could not be set (STAX rc=n) - not starting", runs `finish()` and returns exit 1 without a prompt.
  - The test build simulates the failure with the CALL parameter `_nostax`. Required check `nostax_refused` passed.
- **R101-1 and R101-4** were closed in r2; unchanged.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | No warnings. sha256 OMVS `c47dd081…f219924b80`, OMVST `d3adb4ad…a96321bb66c1`, OSEJSCB `72553ded…59c1f41e822`, OSELOAD.xmit `adbe5165…932db8c1cd0`; full values in `artifacts/evidence/ose-101/build/sha256.txt` |
| Guest run 4 (TSB probe) | `DASD_VOLUME=ose-g101-c sh tests/guest/omvs/run.sh` | 2026-12-02 10:34 | 1 | OSEJSCB ABENDed (TSB fetch); `…/runs/20261202T103410Z-30337/` |
| Guest run 5 (probe under try()) | same | 2026-12-02 10:41 | 1 | STAX=X000C4000 (S0C4); line wrapped; `_jscb` S0C4 recovered by the shell; `…/runs/20261202T104127Z-32868/` |
| Guest run 6 (CVTBRET exit, final code) | same, new restore of `h009-base-20261127t165549z-1614` under the script's lease | 2026-12-02 10:49 | 0 | All 29 required checks True; clean shutdown; 278 s. `…/runs/20261202T104953Z-33073/`: `summary.txt` sha256 `652197a0…022190db`, `run/result.json` sha256 `c9552a24…a961e2` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 256 tests OK (255 + 1 new), 362 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files containing either guest password in run 6 | 2026-12-02 | — | 0 and 0 (counts only) |

Run 6 measurements: TASKS 4, FREEK 7924 and TOTALK 7924 at every probe, in every session, from the baseline through `_clearfail`. The single free block means the largest block and the total coincide here. JSCB `9C8D9C` is shared by the shell and every probe of session A; the new logons had their own JSCBs. JSCBAUTH was 0 at every READY.

Not run: a real STAX cancel failure (the test skips the cancel instead) and a real RAKF refusal of the clear (an escalation trigger; `_clearfail` simulates it).

Next action: focused independent high-tier re-review of the r2 rework, then human review of the authorized execution context, including the narrowed wording of acceptance 1. The disposable volume `ose-g101-c` is kept until then.

## Independent review and gate result

### Round r1 — 2026-12-02, independent high-tier review

Reviewed `b9d75d7..087f112` on `review/OSE-101-r1`: **changes requested**. The changed paths are within the card's allowed files. Pinned maclib370 TGET/TPUT/STAX and RAKF `RAK0001.jcl` support the SVC calling conventions; the single-user lab and ADMIN exposure are stated accurately. The author's saved guest result and an independent fresh-volume repeat both pass the harness's 21 required checks. These positive runs do not exercise the failure paths below. Human review of this authorized execution context remains required after rework.

- **R101-1/P1 — SVC 244 clear is not checked.** `src/omvs/omvsauth.c:60-66` calls SVC 244 to clear `JSCBAUTH` and resets `held` without checking the bit afterward. The pinned RAKF handler (`artifacts/cache/src/rakf-941b07dc/USERMODS/RAK0001.jcl:97-108`) RACHECKs both set and clear and returns without changing the bit if access is denied. If the grant changes or that check fails between set and clear, `omvs.c:173,177-194` can announce that authorization was cleared and return to READY with full job-step authority still set. Verify the postcondition on every cleanup path and prevent a normal READY return when it fails; record how that failure is handled in the lab.
- **R101-2/P2 — failed STAX cancellation is ignored.** `src/omvs/omvsterm.c:94-105` clears `stax_active` even if SVC 96 cancellation returns nonzero, and `src/omvs/omvs.c:178` discards that result. The pinned `STAX.macro:202-205` confirms R1=0 requests cancellation; it does not establish that every request succeeds. If the exit remains installed, its address points into a module that is about to return to TSO. Preserve and handle the cancellation result; do not report clean exit without proving the exit is gone.
- **R101-3/P2 — acceptance 1's resource condition remains unverified.** The card at line 29 requires repeated starts to leave no task, ENQ or storage behind. The handoff at line 83 acknowledges that storage and ENQs were not measured directly; the harness's `repeat_starts` check only counts successful restarts and screen messages. A later successful start does not rule out retained storage or ENQs. Add an appropriate guest observation or have the human explicitly amend that acceptance criterion before marking the card verified.
- **R101-4/P2 — the external-command authorization check is still open.** Acceptance 2a requires `JSCBAUTH` while an external command runs, but the handoff records it as unrun because OSE-103 has not implemented external commands. Transfer that specific check to OSE-103 with an explicit card change and human approval, or provide an equivalent controlled test in OSE-101. The other 2a paths have positive guest evidence.

Independent guest command: `DASD_VOLUME=ose-review-101-r1 sh tests/guest/omvs/run.sh` from `087f112`, RC 0, under the script's lease. Run `20261202T064335Z-22574` used a fresh disposable volume restored from `h009-base-20261127t165549z-1614`; deploy step RCs were 0000/0004/0000/0000/0000, all 21 required checks were True, clean shutdown, 228 seconds. The rebuilt four payload hashes matched the author's handoff. Evidence: `artifacts/evidence/ose-101/guest/runs/20261202T064335Z-22574/`; `summary.txt` SHA-256 `d5e95b5adce36adaed6ae2cc52f4224a061658e76a50deaa72478eed130dcd84`. The review lease was released. No profile or upstream change, merge, or push.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check b9d75d7..087f112` RC 0; `python -m unittest discover -s tests/host` RC 0 with 251 tests, 13 skipped, in 415.611 s. The first sandboxed host attempt returned RC 1 because temporary Git fixture clones lacked access; the full elevated rerun returned RC 0 and is saved at `artifacts/evidence/review-ose-101-r1/host-suite.txt` (SHA-256 `3c10d6a0379b7339fd45f16894efb617418f7a4bd32131674673f012b4ce59e3`). After review, `ose-g101-a` and `ose-review-101-r1` were each removed under a separate OSE-101-REVIEW lease; neither had an attached container, both leases were released, and follow-up volume and lease checks were empty.

### Round r2 — 2026-12-02, independent high-tier re-review and authorized-context review

Reviewed `84786c3..5f3e611` (the handoff and approved card amendments) and preceding code fix `edbf502..d8fa025` on `review/OSE-101-r2`: **changes requested**. The lab-only ADMIN/SVC244 boundary remains explicit. The r2 changes stay within the OSE-101 and dependent OSE-103 card scope. Pinned RAKF/maclib370 sources support the SVC 244 and STAX calling conventions. The author's saved guest result and an independent fresh-volume repeat passed all 27 required harness checks. These positive runs and the synthetic hooks do not establish the failure properties below. Human review of the authorized execution context remains required after rework.

- **R101-1/P1 closed for detection and abnormal return.** `auth_end()` now returns the actual `JSCBAUTH` bit after SVC 244. `finish()` refuses a normal end if it remains set. `_clearfail` simulates a skipped clear without changing RAKF profiles and exercises the U3903 diagnostic path. This tests that branch, not a real RACHECK denial; the bit's clearing by the next READY after the ABEND is observed, mechanism unidentified.
- **R101-2/P2 remains open for a real failed cancellation.** `src/omvs/omvsterm.c:108-124` preserves the nonzero RC and `src/omvs/omvs.c:115-143` reports it and ABENDs U3904. But `_staxfail` first cancels the real exit successfully, then substitutes RC 99. In the actual failure case, the exit may still point into this CALLed module when U3904 ends it. No pinned source or test establishes that ABEND removes the exit or ends the TSO job step; the observed error path returns to TSO, and a LOGOFF instruction does not remove a potentially queued exit. Establish its lifetime or make this path keep the exit code resident/end the session safely before treating the cleanup as closed.
- **R101-3/P2 partly addressed; R101-5/P2 — the storage oracle can pass a leak.** The amended card records ENQs as a lab limit. The new probe directly observes the task tree and largest allocatable subpool-0 block; those values were stable in both real runs. But `tests/guest/omvs/omvs_guest.py:260-263` calls `resources_stable` with `after-exit` as its before value, omitting the captured `baseline`. Local criteria replay: baseline FREEK 7924, after-exit 7920, after-repeats 7920 gives `True`. An unchanged largest free block also does not prove that no smaller allocation remains elsewhere. Compare the baseline and narrow the claim to the measure, or use accounting that supports the card's no-retained-storage requirement.
- **R101-4/P2 closed.** The card amendment removes the external-command case from OSE-101 acceptance 2a and places an explicit `JSCBAUTH` test in OSE-103 acceptance 6, with the human approval recorded.
- **R101-6/P2 — failed STAX installation still starts the shell.** `src/omvs/omvs.c:202-205` prints only a warning when `attn_on()` returns nonzero and then enters the prompt. Attention handling is acceptance 2 and a cleanup path in this authorized shell. Without the exit, PA1 may bypass `finish()`. Refuse startup or provide a source-backed safe fallback when STAX installation fails.

The probe's TCBJSTCB/TCBLTC/TCBNTC offsets and conditional GETMAIN/FREEMAIN register forms match pinned libc370/maclib370. It observes one job-step task tree and one free-block measure; ENQs and other subpools remain outside that observation.

Independent guest: `DASD_VOLUME=ose-review-101-r2 sh tests/guest/omvs/run.sh` from `5f3e611`, RC 0, under the script's lease. Fresh volume restored from `h009-base-20261127t165549z-1614`; run `20261202T101152Z-27867`, deploy step RCs 0000/0004/0000/0000/0000, all 27 required checks True, clean shutdown, 264 s. Four rebuilt payload hashes matched the author's handoff. Evidence `artifacts/evidence/ose-101/guest/runs/20261202T101152Z-27867/`; `summary.txt` SHA-256 `46f1eb46e5599dd4d6c0f81ac4c6e4ba5487dac3cdcd431623ec5e0807ac28cf`. TASKS=4 and FREEK=7924 at each recorded probe; `JSCBAUTH` was 0 at the next READY after the simulated U3903 and U3904 paths. These observations do not test a real refused clear or a real failed STAX cancel.

Checks: `python scripts/check_repo.py` RC 0; `git diff --check 84786c3..5f3e611` and `git diff --check edbf502..d8fa025` RC 0; `python -m unittest discover -s tests/host` RC 0, 255 tests OK, 13 skipped, 486.376 s. Host output: `artifacts/evidence/review-ose-101-r2/host-suite.txt`, SHA-256 `5e14eb2f80a9b53c6c8464d1903fbd684228c134f121bf475a9eb95b8d850b17`. No profile change, real failure injection, new authorized service, merge, or push. After review, `ose-g101-b` and `ose-review-101-r2` were removed under separate leases; container checks were empty, leases released, and follow-up volume and lease checks found neither.

### Round r3 — 2026-12-02, independent high-tier re-review and authorized-context review

Reviewed `fa9b286..f25909c` on `review/OSE-101-r3`: **VERIFIED at the independent technical tier; no new actionable findings. Human approval of the authorized execution context and the narrowed acceptance-1 wording remains pending.** The changed paths fit the card's allowed scope. R101-1 and R101-4 remain closed from r2. R101-2, R101-5 and R101-6 are closed for the stated single-user lab scope, with the explicit limit below.

- **R101-2 closed for the dangling executable target.** Pinned `CVT.macro:216-217` and libc370 `cvt.h` place a `BR 14` at CVT+X'52'; `IHAPSA.macro` supplies FLCCVT at PSA+X'10'. The STAX target is now that resident instruction, with zero buffers and user parameter. The test hook skips cancellation for real, takes U3904, then presses PA1 at READY and successfully probes the same session. This is stronger than r2's synthetic RC after a successful cancel. The observed normal PA1 response is consistent with TAXE purge, but does not establish a general purge rule.
- **R101-5 closed at the amended measurement scope.** `resources_stable` compares every probe with the pre-shell baseline and rejects a decrease in either FREEK or TOTALK or a changed task count. Independent criteria replay gave False for a first-start FREEK drop (7924 to 7920) and for unchanged FREEK with a TOTALK drop, and True for stable values. The probe's TCB offsets and GETMAIN/FREEMAIN register forms match pinned libc370/maclib370. The card now says exactly which storage it measures: subpool 0 in 4 KiB steps, up to 32 held blocks; other subpools, LSQA, fragments below 4 KiB and ENQs remain unmeasured. The human must confirm that narrowed acceptance criterion before final OSE-101 acceptance.
- **R101-6 closed.** A nonzero STAX setup RC now runs cleanup and returns exit 1 without a prompt. The `_nostax` test exercises this branch; it is a simulated setup failure, not a real SVC 96 refusal.

**Authorized-code review:** the shell still uses only the existing RAKF SVC 244, with R0=0 and R1=1/0 at the pinned handler; `auth_end()` checks the JSCBAUTH bit after clear and `finish()` is on normal, attention and recovered-ABEND exits. Normal OMVS has no test hooks or external command execution. CVTBRET is resident code, and the guest's PA1 and probe after a deliberately queued exit passed. No new SVC, RAKF profile or upstream code was added. This is the ADR-0009 ADMIN single-user lab exposure, not a security or multi-user approval.

**Residual for the human:** pinned `IKJTAXE.macro:52` shows `TAXESTAX` retains the address of the STAX parameter list, which is static storage in this CALLed module. The test observed one safe PA1 after U3904, and `IKJTCB.macro:695` names a TAXE-purge flag, but neither establishes that all real failed-cancel/ABEND timings avoid a later dereference of that list. The code and handoff disclose this uncertainty. Human authorized-code review should decide whether that lab-only residual is acceptable or requires a session-lifetime list/purge proof. A real SVC 96 cancel failure and a real RACHECK-denied clear were not induced.

Checks and evidence:
- `python scripts/check_repo.py` RC 0; `git diff --check fa9b286..f25909c` RC 0.
- `python -m unittest discover -s tests/host` RC 0: 256 OK, 13 skipped, 523.088 s. Output: `artifacts/evidence/review-ose-101-r3/host-suite.txt`, SHA-256 `f56ae52954ad87cb7d1f7c53ac7a330f3a7ffd2f55589a46b829c34846e71bd5`.
- Independent first guest command `DASD_VOLUME=ose-review-101-r3 sh tests/guest/omvs/run.sh` from `f25909c`: RC 1, run `20261202T120601Z-35708`; IPL produced no `IEA101A` in 900 s, so no OMVS checks ran. Controlled shutdown lacked its required messages; the harness exported the failed result and released its lease. `summary.txt` SHA-256 `0ab07c8614cdeda88b3013f6236225d0d58556b036994e323c85f3d4393c5eae`. This is a startup failure, not an OSE-101 acceptance pass.
- Sequential retry of the same command after the host suite ended: RC 0, fresh restore of `h009-base-20261127t165549z-1614` on the same disposable volume under a new lease. Run `20261202T122934Z-38113`: all 29 required checks True, deploy step RCs 0000/0004/0000/0000/0000, clean shutdown, 278 s. TASKS=4, FREEK=7924, TOTALK=7924 at every recorded probe. Rebuilt OMVS, OMVST, OSEJSCB and XMIT hashes matched the author's handoff. Evidence `artifacts/evidence/ose-101/guest/runs/20261202T122934Z-38113/`; `summary.txt` SHA-256 `9b5cef0cdcb9cf33e17d4f700ee283c9b6fb15339720d7c404d30ea5926c86f3`.
- After review, `ose-g101-c` and `ose-review-101-r3` were each removed under a separate OSE-101-REVIEW lease. Neither had an attached container; both leases were released, and volume/lease checks verified absence. No merge or push.

### Human decision — 2026-12-02

The human reviewed the r3 result and decided:

1. **Authorized execution context: accepted for the single-user lab.** The shell's use of the existing RAKF SVC 244 (ADMIN grant, ADR 0009) is accepted as reviewed in r3. This is not a security or multi-user approval.
2. **TAXESTAX residual: accepted for now as an open lab risk.** When OMVS sets its attention exit, TSO's TAXE keeps the address of the 20-byte STAX parameter list (pinned `IKJTAXE.macro:52`, `TAXESTAX`), which is static storage of the CALLed module and is freed when OMVS ends. If a real STAX cancel failed, a later attention could in principle make TSO read that freed list. The exit routine itself is CVTBRET, so no freed code can run, and with no buffers the list is not known to be read after STAX returns. One test (`_staxfail`: exit really left queued, U3904, PA1 at READY) was harmless; that does not prove every timing safe. A real cancel failure was never induced.
   - **Revisit before:** any multi-user claim, any change that gives the STAX list buffers or a user parameter, or OSE-103 running external commands under the shell's TSO session if attention handling changes there.
   - **Ways to close it later:** a pinned-source proof that ABEND or task end purges the TAXE, or a list kept in storage that lasts as long as the TSO session. Neither is verified to be possible on MVS 3.8j.
   - Also recorded on the board under Risks.
3. **Acceptance 1 narrowed wording: confirmed** (TCB count, largest and total subpool 0 in 4 KiB steps against the pre-shell baseline; other subpools, LSQA, fragments under 4 KiB and ENQs are lab limits).

The human then instructed merge to `main` and push.
