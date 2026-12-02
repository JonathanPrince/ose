# OSE-103 — External commands: path-to-module registry and LINK (single-user lab)
Status: IMPLEMENTED (2026-12-02; single-user lab only; independent high-tier review and human review required: loads code)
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
Goal: the shell runs external commands as synchronous MVS load modules (spec §3.1 first step), resolved only through a **path-to-module registry** that command text and ordinary unprivileged users cannot change. **Trust boundary:** in the lab the shell user is an ADMIN with `DATASET * ALTER` and SVC 244 (ADR 0009), so that user *can* change the registry; the registry protects against command input and against other, unprivileged users only. *[Revised 2026-12-01 (OSE-010 review R10-2)]*  It passes argv and environment, returns exit codes, and never LOADs a module named by an arbitrary path or user input (spec §3.1; T-13 lesson: nothing selectable by untrusted input). `hello` is the first external command.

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
## Independent review and gate result
