# OSE-103 — External commands: path-to-module registry and LINK (single-user lab)
Status: VERIFIED (r3 independent high-tier review 2026-12-02; single-user lab only; human cleared it to merge 2026-12-02)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101
Owner: coordinator
Risk: high (loading code)
Model tier: standard
Reviewer tier: high and human
Budget: local-only
Branch: task/OSE-103-external-command-registry
Guest resources: lease required (disposable images)
Baseline commit: 8c7c459

## Goal and non-goals
Goal: the shell runs external commands as synchronous MVS load modules (spec §3.1 first step), resolved only through a **path-to-module registry** that command text and ordinary unprivileged users cannot change. **Trust boundary:** in the lab the shell user is an ADMIN with `DATASET * ALTER` and SVC 244 (ADR 0009), so that user *can* change the registry; the registry protects against command input and against other, unprivileged users only. *[Revised 2026-12-01 (OSE-010 review R10-2)]*  It passes argv, returns exit codes, and never LOADs a module named by an arbitrary path or user input (spec §3.1; T-13 lesson: nothing selectable by untrusted input). `hello` is the first external command. *[Revised 2026-12-02 (OSE-103 review R103-2; human decision): "and environment" removed; passing the shell environment to external commands moved to OSE-104 acceptance 4.]*

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- Spec §3.1; OSE-008 X-2 (libc370 runtime when a C module is LINKed: separate PPA/CRT/GRT, documented) and EXP-003 (separate copies unproven); OSE-004 hello; ADR 0009.

## Allowed files / interfaces
`src/omvs/`, the registry source and its install step, `tests/guest/omvs/`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `hello` runs from the shell, prints its output, and its exit code is shown.
2. A path that is not in the registry is refused, with no LOAD attempted (the guest log shows no module fetch).
3. A module that ABENDs returns to the shell with a reported failure; the shell survives.
4. (a) No shell command text adds, changes or redirects a registry entry (the test tries through arguments, environment and paths, and the resolved module is unchanged). (b) An ordinary user without SVC 244 (MVSCE02) tries to update the registry and is refused by RAKF. (c) The handoff states that the ADMIN shell user can change the registry, per the trust boundary above. *[Revised 2026-12-01 (OSE-010 review R10-2)]*
5. Repository checks and the host suite pass.
6. The actual `JSCBAUTH` bit is recorded while an external command runs: the command itself reads JSCB+236 X'01' (as OSE-101's `OSEJSCB` probe does), and the bit is recorded again at READY after the shell exits. Expected: clear in both. *[Added 2026-12-02: moved from OSE-101 acceptance 2a (review R101-4), human approval]*

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- A command needs authorization of its own → not in M1; human decision.

## Handoff

### Implementation — 2026-12-02

**What was built:**
- `src/omvs/omvsreg.c` (new): the path-to-module registry, a `static const` table compiled into the shell. OMVS has one entry, `/bin/hello` → `HELLO`. The test build OMVST adds `/bin/osejscb`, `/bin/abendt` and `/bin/br14` (→ IEFBR14, a system module that is not in the OSE library). A bare word means `/bin/<word>` (fixed search path); a word with `/` is resolved lexically against `/`; the result must equal a registered path exactly (case-sensitive). Characters other than `A-Z a-z 0-9 . _ - /`, and words ending in `/`, `/.` or `/..`, are never a command.
- `src/omvs/omvsexec.c` (new): `ext_library_dcb()` reads TCBJLB (TCB+X'28'), the library TSO CALL gave OMVS as its task library. `ext_in_library()` runs BLDL against that DCB. `ext_run()` LINKs with libc370 `__linkx` and that DCB, inside `try()`, with an EXEC-style PARM (at most 100 characters).
- `src/omvs/omvs.c`: `run_external()`. In order: resolve (else "command not found", no LINK), check argument length, `auth_end()` (a failed clear ends the shell, R101-1), TCBJLB not 0 (else refused), BLDL finds the member in that library (else refused, no LINK), LINK, and JSCBAUTH checked again after the module returns. It reports an ABEND ("ended by ABEND S/Unnnn"), a LINK failure, or a non-zero exit status. The test build's `_status` hook reports the LINK count, the last RC, the ABEND and LINK codes, and TCBJLB.
- Install step: the registry is part of OMVS, so it is installed with OMVS into the OSE load library (`tests/guest/omvs/build.sh` builds OMVS, OMVST, OSEJSCB, HELLO from `src/utils/hello` unchanged, and the test module ABENDT; `deploy.jcl` RECEIVEs them into `<admin>.OSE.LOAD`).
- Tests: `tests/guest/omvs/omvs_guest.py` adds sessions E and F and the MVSCE02 batch job, `omvscheck.REQUIRED` gains 12 checks (`x_…`, mapped to acceptance items), `abendt.c` is new. Host tests: `tests/host/test_omvsreg.py` with `tests/host/c-omvs/test_omvsreg.c` (resolver compiled with host gcc as OMVS and as OMVST; over 50 cases each) and additions to `tests/host/test_omvs_guest.py`. **Scope note:** the host test files are outside this card's listed files; they are tests only and serve acceptance 5.

**Acceptance 4(c), the trust boundary:** the registry and the OSE load library protect against command text and against users without update access. They do **not** protect against the lab shell user: that user is an ADMIN-class user (ADR 0009), who has ALTER on every data set under the pinned RAKF profiles (`DATASET * ADMIN ALTER`). That user can rebuild OMVS with another registry, or replace HELLO in the library. It is the documented single-user lab boundary, not a multi-user property.

**Findings:**
1. **A DCB alone does not confine LINK to that library.** Run 2 LINKed IEFBR14 with the OSE library's DCB, and it ran (return 0) although IEFBR14 is not in that library. Where MVS found it was not identified; the link pack area is the likely place. The shell now runs BLDL against the same DCB and LINKs only a member found in that library ("where found" byte 0, private library). Run 4: `br14` was refused with no LINK and no console message.
2. **Residual, for review:** LINK searches the job pack area before any library, so a module of the same name already loaded in this task chain would be used instead of the library member. The shell itself loads nothing else; recorded, not tested.
3. TCBJLB under TSO CALL was `097AE8` in every run, so the task-library DCB is available as expected.
4. RAKF refused both of MVSCE02's update attempts with no profile change: `RAKF0005 INVALID ATTEMPT TO ACCESS RESOURCE`, `RAKF000A MVSCE02 ,OSEX103U,DATASET ,MVSCE01.OSE.LOAD`, `IEC150I 913-38`, and step ABEND S913 for each step.
5. **Gap against the card's goal sentence:** "passes argv and environment". The shell passes argv (PARM). It passes no environment, because it has none yet (no variables or `export`). A LINKed libc370 C module builds its own runtime and reads its environment from the `SYSENV` DD (libc370 `docs/startup.md:29-33, 56-60`), so passing one would need a new mechanism. No acceptance test covers it. Proposed: defer to the card that adds shell variables (OSE-104 or later). **Human decision.**

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | OMVS and OMVST with `-Wall`: no warnings. sha256 OMVS `68039d09…2b838e04`, OMVST `83fb5192…79ab79a8`, HELLO `81757408…223d636a`, ABENDT `eb056fdc…c196c0ab`, OSELOAD.xmit `e6fde17b…b52ea8f5`; full values in `artifacts/evidence/ose-101/build/sha256.txt` |
| Host tests (new) | `python -m unittest tests.host.test_omvsreg tests.host.test_omvs_guest` | 2026-12-02 | 0 | OK |
| Guest run 1 | `OSE_TASK=OSE-103 DASD_VOLUME=ose-g103-a sh tests/guest/omvs/run.sh` | 2026-12-02 13:27 | 1 | All OSE-101 checks True; hello, exit status and TCBJLB worked. Harness bugs: wrong LINK count expected, a command typed into TSO's `***` was lost, the driver loop crashed before 4b. `ose-101/guest/runs/20261202T132736Z-41090/` |
| Guest run 2 | same | 2026-12-02 13:35 | 1 | Refused words and 4b passed. **Finding 1:** `br14` ran. Session E's LOGOFF went to the still-running shell, so session F was rejected (USERID IN USE). `…/20261202T133547Z-41242/` |
| Guest run 3 | same, after the BLDL check and a harness fix | 2026-12-02 13:47 | 1 | 40 of 41 required checks; the failing one compared the wrong message text (`/bin/hello:` for a command typed as `hello`); the screen shows the module ran. `…/20261202T134738Z-41420/` |
| Guest run 4 | same, fresh restore of `h009-base-20261127t165549z-1614` under the script's lease | 2026-12-02 13:55 | 0 | **All 41 required checks True** (OSE-101's 29, which include setup and shutdown, and OSE-103's 12; the driver prints each CHECK line twice), clean shutdown, 409 s. `…/20261202T135529Z-41574/`; hashes below the table |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 263 OK (256 before + 7 new), none skipped, 386 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | evidence files of runs 1-4 containing the MVSCE01 or MVSCE02 password | 2026-12-02 | — | 0 and 0. IBMUSER's published default (not used by this harness) occurs 204 times, every one as a system name (200 data set qualifiers, 4 the IPL line `N1=`), as OSE-006 noted |

Run 4 hashes: `summary.txt` `796beeadebc8a36701122da1a7ddaa061fef34a2aae7b94f5b81bc7aba47144a`; `run/result.json` `2741153cbb207c58868f96943ceee343560d964849e91cd3e2b83b80cf528a5c`.

Run 4 by acceptance item:
- **1:** `hello` printed `OSE-004 HELLO RC=0`, and `/bin/hello 7` printed `RC=7` and `omvs: /bin/hello: exit status 7`.
- **2:** the ten words in `REFUSED` (`HELLO`, `IEFBR14`, `'SYS1.LINKLIB(IEFBR14)'`, `hello(IEFBR14)`, `/sys1/linklib/iefbr14`, `PATH=/sys1`, `/bin/hello/`, `/bin/HELLO`, `env`, `/tmp/hello`) each gave "command not found". The LINK count stayed at 5, and the console showed no 806, CSV, IEW or ABEND line. `br14` was refused after BLDL, again with no LINK.
- **3:** `abendt` printed `ABENDT START`, then `omvs: abendt: ended by ABEND U0042`. The shell went on (`hello 21` ran).
- **4(a):** `/bin/../bin/./hello 11`, `../../bin/hello 13` and `hello 12 IEFBR14 'SYS1.LINKLIB(IEFBR14)' /bin/br14` all ran HELLO (RC 11, 13, 12). OMVS refuses `osejscb`, `abendt`, `br14` and `_status`.
- **4(b):** see finding 4. Session F's `hello 41` still ran the original module.
- **6:** `osejscb` run from the shell read JSCBAUTH=0, and the probe at READY afterwards read 0.

Tasks and storage after the commands were 4 / 7924 / 7924 KiB, the same as the session's baseline.

Tests not run: a real attention while a command runs (the CVTBRET exit absorbs it, per OSE-101; the module is not interrupted); a command that needs authorization (escalation trigger; none exists); the job-pack-area residual (finding 2).

Next action: independent high-tier review and human review (the card loads code), including finding 5. The disposable volume `ose-g103-a` is kept for the review.
### Human decision — 2026-12-02

R103-2: the environment is not passed in OSE-103. The goal sentence is amended to argv only, and passing the shell environment to external commands moves to OSE-104 acceptance 4. While recording that, the coordinator noted on the OSE-104 card an open design question for the human: its external `ls`, `cat`, `cp`, `mkdir` and `rm` need libufs, which needs authorization, but acceptance 6 here runs every external command with JSCBAUTH clear.

### Rework after review r1 — 2026-12-02

Review record `abcf0f1` fast-forwarded into the task branch; the rework is in the commit after it.

- **R103-1 (library-only loading not proven): fixed by not using LINK.** `src/omvs/omvsexec.c` `ext_run()` runs a module only as a copy the shell fetched itself:
  1. Refuse if a CDE of that name is already on a job pack queue (TCBJPQ, TCB+X'2C', of this task or of the job step task): the shell cannot tell where such a copy came from.
  2. BLDL against the OSE library's DCB must find the member there.
  3. `LOAD EPLOC=,DCB=` that library (libc370 `__loadx`).
  4. The new CDE must be on a job pack queue, flagged `CDJPA`, not `CDMIN` and not `CDNIP`, with the entry point LOAD returned (pinned `ihacde.h`). Since step 1 found none, the copy was fetched just now from a library into the job pack area: not from LPA (that would be an LPA CDE), and not from a later library (BLDL found it in the first one searched for that DCB). Otherwise DELETE and refuse.
  5. Call it at that entry point (BALR, libc370 `__call`) inside `try()`, with the PARM.
  6. DELETE it. A copy still queued makes the next run refuse at step 1 (fail closed).

  So which copy runs no longer depends on LINK's search order: the shell calls the entry point of the copy it checked. The shell issues no LINK at all (host test `test_run_order_in_omvsexec` checks the order of these steps, and that no `__linkx` or SVC 6 remains).
  - Test hooks in OMVST: `_jpa M`, `_preload M`, `_unload M`. `_status` now reports RUNS (modules called) and REFUSED (the `EXT_*` reason) in place of LINKS and LINKCODE.
  - **New guest checks:** `x_unloaded_after_run` (no HELLO in the job pack area after the runs) and `x_loaded_copy_refused`. After `_preload HELLO`, `hello 61` was refused with "a module HELLO is already loaded in this job step - not run": it did not run, REFUSED=1 and RUNS stayed 7. After `_unload`, `hello 62` ran.
  - **Observed:** the copy LOAD made was queued on the **job step** task's JPQ (`FOUND=2`, CDE `9D56A0`), not on the shell task's own queue, so checking both queues is needed.
  - **Calling by BALR instead of LINK:** libc370 documents a C module that is LINKed. The guest run shows the called module behaves the same: hello's output and exit codes, ABENDT's U0042 recovered by the shell, and OSEJSCB reading JSCBAUTH 0. Tasks and storage after the commands were 4 / 7924 / 7924 KiB, as at the baseline.
  - **Residual:** steps 1 to 5 are not atomic against another task of the same job step loading a module of that name in between. In the TSO session no other task does; recorded.
- **R103-2 (environment): human decision, see above.** The card goal is amended; no code change.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | OMVS and OMVST with `-Wall`: no warnings. sha256 OMVS `92d15d39…9845606a`, OMVST `40ce0bbf…4df33d24`, OSELOAD.xmit `82310741…0132b6c5`; HELLO, ABENDT and OSEJSCB unchanged. Full values in `artifacts/evidence/ose-101/build/sha256.txt` |
| Host tests (changed) | `python -m unittest tests.host.test_omvsreg tests.host.test_omvs_guest` | 2026-12-02 | 0 | 24 OK |
| Guest run 5 | `OSE_TASK=OSE-103 DASD_VOLUME=ose-g103-b sh tests/guest/omvs/run.sh` | 2026-12-02 16:06 | 1 | Harness: `status()` still waited for the old `LINKS=` text, so session E stopped at its first step. OSE-101's checks, 4b and session F passed. `ose-101/guest/runs/20261202T160646Z-454/` |
| Guest run 6 | same, fresh restore of `h009-base-20261127t165549z-1614` under the script's lease | 2026-12-02 16:13 | 0 | **All 43 required checks True** (OSE-101's 29 and OSE-103's 14), clean shutdown, 775 s. `…/runs/20261202T161313Z-626/`: `summary.txt` sha256 `526d5c6ff0ea9e206177edac08c8f07b5c330876f410a19ecb123ac6a47fc58b`, `run/result.json` sha256 `0b7c7dfd99a2750f032ac9258c580883ae2ac2384ab1efd64a56497f7d90085f` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 265 OK, none skipped, 330 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files of runs 5 and 6 containing the MVSCE01 or MVSCE02 password | 2026-12-02 | — | 0 and 0. IBMUSER's published default, not used by this harness: 86 occurrences, all system names (84 data set qualifiers, 2 IPL `N1=` lines) |

Run 6 took 775 s against 409 s for run 4. The extra time is in session A, the OSE-101 scenario: 8 min against 2 min by the console's TSU start and end times. Session A runs no external command, no step timed out, and every check passed. **Cause not identified;** host load is a guess, not a finding.

Next action: focused independent high-tier re-review of `abcf0f1..` the rework commit, recorded on `review/OSE-103-r2`, then the human authorized-code review. The disposable volume `ose-g103-b` is kept for it.

### Rework after review r2 — 2026-12-02

Review record `90ee612` fast-forwarded into the task branch; the rework is in the commit after it.

- **R103-1 (which library supplied the bytes): the LOAD is bound to the BLDL directory entry.** Of the reviewer's two options, this one: `src/omvs/omvsexec.c` `ext_run()` no longer loads by name.
  - `ext_bldl()` reads the member's full 76-byte directory entry (with the load module's user data) from the OSE library's DCB and requires Z = 0 (private library).
  - `ext_load_de()` issues `LOAD DE=,DCB=` with that entry and that DCB: R0 = minus the entry's address, R1 = the DCB with X'80000000' (return-code option), SVC 8. This is the encoding the pinned MVS 3.8j macro generates (maclib370 `maclib/LOAD.macro`, the `&DE=` operand, `LNR 0,0`, `X'80000000'`). The generated code was checked in the `cc370 -S` output.
  - The rest is unchanged: refuse if a copy of that name is on a job pack queue; the CDE check after LOAD; `try()` around the call; DELETE.
  - LOAD by name (`ext_load`, libc370 `__loadx`) is kept only for the `_preload` test hook. Host test `test_run_order_in_omvsexec` now also checks that the command path contains neither `ext_load(` nor `__loadx`, and calls `ext_load_de(` once.
- **What proves that LOAD follows the entry:** not a manual (no target-era supervisor manual is pinned), but a guest test. The new OMVST hook `_swap A B` makes the next command for A run with A's directory entry carrying B's TTR, concatenation number, Z, C and user data. The name stays A. The hook exists only in the test build, and the host test checks that.
  - **Guest:** after `_swap HELLO OSEJSCB`, the command `hello 63` printed `OSEJSCB JSCBAUTH=0 TESTAUTH=4 …` and `OSEJSCB-ADDR …`, and no HELLO output. `_status` showed RUNS=9, RC=0 (HELLO would have returned 63) and REFUSED=0. The next `hello 64` ran HELLO (RC 64, RUNS=10), and `_jpa HELLO` found no copy loaded. New required check `x_load_bound_to_entry`.
  - So the bytes that run are the ones the entry points at, in the library BLDL searched. BLDL found the member in the OSE library (Z = 0) through the same DCB.
- **Claim, kept narrow:** this does not cover the library changing between BLDL and LOAD (a member replaced, or the data set compressed, by its owner, the ADMIN lab user). It also does not cover another task of the same job step loading that name between the JPA check and the CDE check. Neither happens in the single-user lab; both stay recorded as lab limits.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | OMVS and OMVST with `-Wall`: no warnings. sha256 OMVS `5336361b…08fe582f`, OMVST `292cec4b…b5d78671`, OSELOAD.xmit `6f7691b7…0a536b4b`; HELLO, ABENDT and OSEJSCB unchanged. Full values in `artifacts/evidence/ose-101/build/sha256.txt` |
| Generated code | `cc370 -O1 -S src/omvs/omvsexec.c` in the pinned toolchain image | 2026-12-02 | 0 | `ext_load_de`: `N 3,=F'16777215'`, `LCR 3,3`, `O 2,=F'-2147483648'`, `LR 0,3`, `LR 1,2`, `SVC 8` |
| Host tests (changed) | `python -m unittest tests.host.test_omvsreg tests.host.test_omvs_guest` | 2026-12-02 | 0 | 25 OK |
| Guest run 7 | `OSE_TASK=OSE-103 DASD_VOLUME=ose-g103-c sh tests/guest/omvs/run.sh` | 2026-12-02 18:24 | 1 | **Not a test result:** MVS wrote `IEA101A` to `mvslog.txt` at 18:24:06, but the harness did not see it within 900 s; the IPL went on at 18:39 after the timeout. No session ran and every check is MISSING. Cause not identified. `ose-101/guest/runs/20261202T182348Z-81/` |
| Guest run 8 | `OSE_TASK=OSE-103 DASD_VOLUME=ose-g103-d sh tests/guest/omvs/run.sh`, fresh restore of `h009-base-20261127t165549z-1614` under the script's lease | 2026-12-02 18:40 | 0 | **All 44 required checks True** (OSE-101's 29 and OSE-103's 15), clean shutdown, 448 s. `…/runs/20261202T184026Z-974/`: `summary.txt` sha256 `09e0180fbdd286ec63f6afbedd7940e0eb1bd553018fbd1fa46b86556a8fde81`, `run/result.json` sha256 `e0fdf85d4e8add6f813afa826d807f977465fc4719395e1a4851a7f63c212b23` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 266 OK, none skipped, 309 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files of runs 7 and 8 containing the MVSCE01 or MVSCE02 password | 2026-12-02 | — | 0 and 0 |

Next action: focused independent high-tier re-review of `90ee612..` the rework commit, recorded on `review/OSE-103-r3`, then the human authorized-code review. The disposable volume `ose-g103-d` is kept for it; `ose-g103-c` (run 7) can be removed.

### Human decision — 2026-12-02 (merge)

After the r3 review (VERIFIED, `review/OSE-103-r3`), the human cleared OSE-103 to merge ("103 ready to merge"). The recorded single-user lab limits stand: the ADMIN lab user can change or compress the OSE library between BLDL and LOAD, and another task of the same job step could load a module of that name between the JPA check and the CDE check.

## Independent review and gate result
### Round r3 — 2026-12-02, independent high-tier focused re-review

Reviewed `90ee612..88f516f` on `review/OSE-103-r3`: **VERIFIED; R103-1 is closed for the stated single-user lab boundary.** No new finding.

`ext_bldl()` requests `sizeof(DE76)` (76 bytes), copies the full entry and proceeds only when `Z == DE_PRIVATE` (0). `ext_load_de()` matches the pinned MVS 3.8j `LOAD.macro`: the 24-bit directory-entry address is negated into R0; the 24-bit DCB address is ORed with `X'80000000'` in R1 for the return-code option; SVC 8 is issued and nonzero R15 is treated as failure. Independent `cc370 -O1 -S` output contains `N`, `LCR`, `O ... -2147483648`, `LR 0`, `LR 1`, `SVC 8` in that order. The production command path calls `ext_load_de`, never `ext_load`/`__loadx` by name.

The `_swap` state, entry substitution and command are all inside `OMVS_TEST_HOOKS`; the build compiles OMVS without that define and OMVST with it. An independent byte scan found no `_swap`, `OMVST SWAP`, `g_swap_for`, `g_swap_from` or `ext_test_swap` text in OMVS, while `_swap` and `OMVST SWAP` are present in OMVST.

Independent `OSE_TASK=OSE-103 DASD_VOLUME=ose-review-103-r3 sh tests/guest/omvs/run.sh` RC 0 under its lease, fresh restore, run `20261202T192755Z-2063`: all 44 required checks True and clean shutdown in 447 s. `x_load_bound_to_entry` passed: after swapping HELLO's directory data to OSEJSCB's, `hello 63` ran OSEJSCB (RC 0, no HELLO output); the next `hello 64` ran HELLO and `_jpa HELLO` found no retained copy. This is adequate target evidence that the fetch follows the supplied entry. The claim remains correctly limited against an ADMIN changing/compressing the library between BLDL and LOAD and another task racing a same-name load.

Rebuilt hashes match the author: OMVS `5336361bb5aa29b82e124c2b8308a9fa3442069a7f40609580b2b07e08fe582f`, OMVST `292cec4bf8ff890c76015d5941370c6444e489ac8760608e0b65d432b5d78671`, OSELOAD.xmit `6f7691b727eaef30529f76cb9c0d8979a83f43ad85b41cd4f36367130a536b4b`. Evidence `artifacts/evidence/ose-101/guest/runs/20261202T192755Z-2063/`; `summary.txt` SHA-256 `8a2b8a173ac5513aa54092c418d0dca8003118ec52fbb4c3775b8e5e4d7a78fe`, `run/result.json` SHA-256 `7434c8e9c696b1010715436c3dd36af35514414fa22919ef89d3c6cb719e7699`. Focused host tests RC 0, 25 OK. Full host suite RC 0, 266 OK in 336.097 s; output `artifacts/evidence/review-ose-103-r3-host.txt`, SHA-256 `fa3c04f85f0751e5192eabfa36d0b8ff7f4eed3b326693a68a65b026aa55e8cd`. `python scripts/check_repo.py`, `git diff --check 90ee612..88f516f` and changed-file password-value scan passed. The first run command stopped before guest mutation because the isolated worktree lacked its ignored toolchain copy; after installing the existing pinned local artifacts, the single guest attempt above passed. No profile change, merge or push. Human authorized-code review remains required.

After the review, `ose-g103-d` and `ose-review-103-r3` were removed under separate leases after checking no attached containers; both were verified absent and no leases remain.

### Round r2 — 2026-12-02, independent high-tier focused and authorized-code review

Reviewed `abcf0f1..4dde78e` on `review/OSE-103-r2`: **changes requested**. R103-2 is closed by the human's explicit argv-only goal amendment and the named OSE-104 environment acceptance item. R103-1 is narrowed but remains open. The new preflight detects a same-name CDE in this task or the job-step task; the independent guest deliberately preloaded HELLO and confirmed refusal, then unloaded it and ran HELLO. The `LOAD` return EPA and a `CDJPA` CDE with matching `CDENTPT` establish that the returned entry is a JPA copy, but `IHACDE` contains no source-library identity. The BLDL and LOAD are separate calls by name. The pinned `LOAD.macro` establishes the `EPLOC` and DCB operands, but does not state the target's search precedence. Target MVS 3.8j provenance has therefore not been independently established by the pinned references or the current collision test.

- **R103-1/P2 — exact-library provenance still needs target proof.** `src/omvs/omvsexec.c:163-175` checks BLDL against the OSE DCB, then calls `__loadx` with `LOAD EPLOC=,DCB=`. `src/omvs/omvsexec.c:20-28` and the handoff claim that a matching JPA CDE means the bytes came from that library. The CDE fields show placement and entry address, not the originating data set. Establish the MVS 3.8j search precedence with a target-era pinned source and a deliberate same-name shadow in another candidate library, or bind LOAD to the BLDL directory entry (`DE=`) and prove that path on the guest. Keep the claim limited until then. The known concurrent same-job-step LOAD race remains explicitly recorded.

Authorized-code review answers: (1) no command-input route to an unregistered member was found in the fixed registry and `run_external`; (2) exact-library loading remains unproven as above; (3) independent guest RAKF evidence shows MVSCE02's two library updates ended S913, while the ADMIN lab user remains able to replace code; (4) `auth_end` precedes command execution, `auth_jscb` is checked after it, and the OSEJSCB probe observed the bit clear in command and at READY, with no claim about every instant; (5) ABENDT U0042 was recovered and HELLO then ran; (6) an independent EBCDIC-byte scan of the built OMVS found none of `_STATUS`, `_PRELOAD`, `_UNLOAD`, `_JPA`, `_ABENDX`, `_CLEARFAIL`, `_STAXFAIL`. No new SVC, RAKF profile or privileged service was introduced. The ADMIN/SVC 244 trust boundary and non-atomic same-job-step race remain lab-only limits; human authorized-code review follows technical closure.

Independent `OSE_TASK=OSE-103 DASD_VOLUME=ose-review-103-r2 sh tests/guest/omvs/run.sh` RC 0 under its lease, fresh snapshot restore, run `20261202T164814Z-1705`: all 43 required checks True, clean shutdown in 433 s. Rebuilt OMVS SHA-256 `92d15d39eef4502d2903e4949ee789c922e7e5c7bb21f5c64c6185769845606a`, OMVST `40ce0bbf067d349823d91b887c943903340a055374a259631aa933314df33d24`, XMIT `8231074145487f70a5cceb6d62f761addd55c2170adf554ef53862020132b6c5`, all matching the author. Evidence `artifacts/evidence/ose-101/guest/runs/20261202T164814Z-1705/`; `summary.txt` SHA-256 `593d7dd06560282e2b8b278e5c571eff505c4af336db53be7dab7c12d4287a8e`, `run/result.json` SHA-256 `2a129600dabc1c727eb267ab9e707b87c6c90488469b7e875cf06897b6edfee7`. Full host suite RC 0, 265 tests OK in 407.248 s; output `artifacts/evidence/review-ose-103-r2-host.txt`, SHA-256 `270567a7f63189eb26c69a52a83684c042618ba8400139df05d218004469b18e`. `python scripts/check_repo.py` and `git diff --check abcf0f1..4dde78e` RC 0. No merge or push.

After the review, `ose-g103-b` and `ose-review-103-r2` were removed under separate leases after checking no attached containers; both were verified absent and no leases remain.

### Round r1 — 2026-12-02, independent high-tier security review

Reviewed `8c7c459..cbe49c9` on `review/OSE-103-r1`: **changes requested; human authorized-code review follows rework.** The new source is within the card's scope; `tests/host/` is the author-disclosed test-only scope exception. Pinned `IHAPSA.macro:195`, `IKJTCB.macro:316,322`, libc370 `ikjtcb.h:219-223`, `mvs/pds.h` and `@@linkx.c` support the PSA/TCBJLB, BLDL and LINK parameter forms. The loader search-order claim about a job-pack-area collision is not established by those declarations or the current guest test.

Six security questions:
1. **Can command text name an unregistered member?** No route found: `reg_resolve` admits only fixed table paths, and `run_external` returns before BLDL/LINK on a miss. Host resolver tests and the guest's ten refused words, unchanged LINK counter, and no fetch diagnostic corroborate that narrower claim.
2. **Does BLDL plus LINK confine the loaded bytes to the OSE library?** Not established. The author's run 2 demonstrated that the DCB alone permitted IEFBR14 from elsewhere. BLDL now rejects a member absent from the OSE library, but LINK is a separate fetch by name. The card itself records that a same-named job-pack-area module may win; no duplicate-name run or source proof closes that route.
3. **Can shell input or MVSCE02 edit the registry/library?** Input has no write path to the compiled `static const` table. In the independent guest, both MVSCE02 update job steps ended S913, and the next ADMIN session ran the original HELLO. The ADMIN lab shell user can alter the library and reauthorize through SVC 244 by ADR-0009; this is not multi-user security.
4. **Does the external module run with JSCBAUTH clear?** The shell calls `auth_end` and checks before LINK, checks again after return, and the linked OSEJSCB probe observed bit 0; READY observed 0. This samples the bit, not every instant, and ADR-0009 explicitly permits the ADMIN user to regain authorization.
5. **Does an ABENDing module return to the shell?** ABENDT produced U0042, `try` reported it, and the shell ran HELLO afterwards in the independent guest.
6. **Are test-only entries absent from the actual OMVS module?** Yes. Independently scanning the rebuilt module's EBCDIC bytes found `/bin/hello` but no `/bin/osejscb`, `/bin/abendt`, `/bin/br14`, `OSEJSCB`, `ABENDT`, `IEFBR14`, `_status` or `_clearfail`. The same test strings were present in OMVST. The guest also refused those words from OMVS. This is a binary check, not only a source-guard check.

- **R103-1/P2 — library-only loading is not proven.** `src/omvs/omvsexec.c:14-20,66-88` checks directory membership, then LINKs by name; `src/omvs/omvs.c:7,162-163` still asserts library-only execution. A same-named module already in the job pack area could be selected instead, as the handoff itself warns (`tasks/OSE-103-external-command-registry.md:52-53`). The `br14` test covers a member absent from the library, not a duplicate present in both locations. Establish the fetch precedence and either enforce exact-member provenance or amend the claim and acceptance boundary with a human decision. Until then, the asserted protection against an ordinary user's chosen module is unverified.
- **R103-2/P2 — environment delivery in the goal is absent.** `tasks/OSE-103-external-command-registry.md:15` promises argv and environment, but `src/omvs/omvsexec.c:27-32,91-101` sends only an EXEC-style PARM. The handoff acknowledges the gap at card line 56; no acceptance test passes a shell environment. Implement it and test it, or obtain the human's scope amendment and move it to a named successor card.

Independent build `sh tests/guest/omvs/build.sh` RC 0: OMVS `68039d095af12b234e6ded4d6b32629d2e1876affcfd2cfb0a2ccd922b838e04`, OMVST `83fb5192e1c52a53bde609485006deadb69b434cd4b9fc5b698f4b7979ab79a8`, OSELOAD.xmit `e6fde17b8640bafaeaaf45a4d1ae8dfd7fa58b6d2dc5ba24a782ce7bb52ea8f5`, matching the author. Targeted registry/guest-parser host tests RC 0 (22 OK; the first sandboxed C-compiler attempt failed WinError 623, then the unsandboxed retry passed). `OSE_TASK=OSE-103 DASD_VOLUME=ose-review-103-r1 sh tests/guest/omvs/run.sh` RC 0 under its lease, fresh snapshot restore, run `20261202T151442Z-1749`: 41/41 required checks True, clean shutdown, 404 s. Evidence `artifacts/evidence/ose-101/guest/runs/20261202T151442Z-1749/`; `summary.txt` SHA-256 `6df4babddbfa5a214231a7dd940fa5f89f49af4768db3a263268dd750d4c1068`, `run/result.json` SHA-256 `f06b44b82a3e80e1aa070c4f0616cf563cf18887ae37b229bb26d715b70f2c67`. `python scripts/check_repo.py` and `git diff --check 8c7c459..cbe49c9` RC 0. No profile change, merge or push.
Full host suite `python -m unittest discover -s tests/host` RC 0: 263 tests OK in 354.237 s; output `artifacts/evidence/review-ose-103-r1-host.txt`, SHA-256 `1f012195237a9dd41de5f764a502090323caa8e1106e1c76cef429a5cc775ea0`. After review, `ose-g103-a` and `ose-review-103-r1` were removed under separate leases after checking no attached containers; both leases were released and verified absent.
