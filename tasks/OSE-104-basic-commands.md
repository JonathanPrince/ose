# OSE-104 — Basic commands: echo, pwd, cd, ls, cat, cp, mkdir, rm (single-user lab)
Status: VERIFIED (r2 independent review 2026-12-03; single-user lab only; human cleared it to merge 2026-12-03)
Milestone: M1 (single-user lab only)
Dependencies: OSE-102, OSE-103
Owner: coordinator
Risk: low
Model tier: standard
Reviewer tier: standard
Budget: local-only
Branch: task/OSE-104-basic-commands
Guest resources: lease required (disposable images)
Baseline commit: `2510846` (main, OSE-102 and OSE-103 merged)

## Goal and non-goals
Goal: the built-in commands `echo, pwd, cd, ls, cat, cp, mkdir, rm`, on the OSE-102 file layer, with POSIX-like exit codes and messages. *[Revised 2026-12-02 (human decision): `ls, cat, cp, mkdir, rm` are built-ins, not external commands through the OSE-103 registry.]*

**Access rule (human decision 2026-12-02):** what these commands may do to a file or directory is governed by filesystem permissions on the object itself, not by whether a command runs inside or outside the shell. **Today's limit:** UFSD 1.5.2 enforces no per-object permissions, only a per-mount write check (OSE-005 G-3, rated M3). So in this single-user lab the built-ins act with the shell's authorization (SVC 244 around the file calls, ADR 0009), and the ADMIN lab user can reach every object. Per-object enforcement belongs to the trusted entry (ADR 0011, OSE-017), not to this card. The built-ins must not add an access check of their own that pretends to be that enforcement.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- OSE-102, OSE-103; spec M1 row.

## Allowed files / interfaces
`src/omvs/`, `src/cmds/` (new), `tests/guest/omvs/`, `docs/compatibility.md`, this card, `docs/status.md`, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. Each command has a guest test covering success and at least one error path, with an exact exit code and message.
2. `cp` of a binary file preserves every byte (sha256 on both sides).
3. Repository checks and the host suite pass.
4. The shell passes its environment to external commands: a variable the shell sets is visible to an external command through `getenv`, and a command cannot change the shell's environment. *[Added 2026-12-02: moved from OSE-103's goal (review R103-2), human decision. A LINKed or called libc370 C module reads its environment from the `SYSENV` DD (libc370 `docs/startup.md:56-60`), so this needs a mechanism; it is not there yet.]*

**Design question, resolved 2026-12-02 (human):** as external commands, `ls`, `cat`, `cp`, `mkdir` and `rm` could not have reached UFSD: libufs needs an authorized caller (OSE-005 U-1.4), and OSE-103 acceptance 6 runs every external command with JSCBAUTH clear. **Decision:** they are built-ins, and access is a matter of filesystem permissions on the objects (see the access rule under Goal). Acceptance 4 still needs an external command, a test-only one that prints `getenv` results. The `src/cmds/` directory in the allowed files may stay unused.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).


## Handoff

### Implementation — 2026-12-02

Branch `task/OSE-104-basic-commands`, main merged in at `93fe13a`.

**Built-ins** (`src/omvs/omvscmd.c`): `echo`, `pwd`, `cd`, `ls [-a]`, `cat`, `cp`, `mkdir`, `rm`, plus `export` and `unset` (below). Messages and exit codes follow GNU coreutils: `cmd: 'path': reason` with libc370's strerror words, exit 1 on failure, 2 for `ls` when an operand cannot be read or an option is invalid. Every row, with its limits, is in `docs/compatibility.md` (Utilities).
- **Authorization:** `cd`, `ls`, `cat`, `cp`, `mkdir` and `rm` run inside the shell's SVC 244 window (`omvs.c` `run_builtin`): authorization is set just before, the built-in runs inside `try()`, authorization is cleared and checked just after, and a clear that fails ends the shell as in R101-1. `echo`, `pwd`, `export` and `unset` run without it. A user without the grant gets `cmd: file access refused: this user has no SVC 244 grant`, exit 1, and the file layer is never called.
- **Access rule:** as decided, access is what UFSD allows on the object; the built-ins add no check of their own (host test `test_no_access_check_of_their_own`). Today that means the ADMIN lab user reaches every file (G-3).
- **The UFSD session** is opened on first use and closed by the shell before it returns to READY, inside the window (`fs_close()` before `finish()`). *[Corrected in the r1 rework: the close could fail without being noticed (R104-1). The shell now returns to READY normally only if the session is proven closed; see "Rework r1" below.]*
- **Words** (`src/omvs/omvsargs.c`): split at blanks, `'...'` and `"..."` quote; no escapes, no `$` expansion, globbing, redirection or pipes. External commands still get the rest of the line unsplit, as in OSE-103.
- **Exit status:** the shell keeps the last command's status (built-in's own; external: its RC, 127 not found, 126 not run, 134 ABEND). OMVST shows it with `_rc`; nothing in OMVS shows it yet (no `$?`).

**Acceptance 4, environment** (`src/omvs/omvsenv.c`, `src/cmds/oseenv.h`, `oseenv.c`, `oseenvw.c`):
- The shell keeps a table of variables, set with `export NAME=value` and removed with `unset NAME`. These two built-ins are not in the card's list; they are the smallest way for "a variable the shell sets" to exist. **For the human to confirm.**
- For each external command the shell builds a fresh environment block and passes it as word 2 of the R1 list (word 1 is the PARM, as before; word 2 carries the X'80' end mark). libc370 2.25.1 `__start()` keeps those words in `grt->grtptrs`; `ose_envimport()` checks the block (eye, length, count, every string ended, names) and copies each variable into the command's own environment with `setenv()`. Commands that do not call it are unchanged.
- **Isolation:** the command gets copies. ENVT calls `setenv()` on every name and also stores 'X' over every value in the block it was given; the shell's `export` listing afterwards is unchanged (check `c_env_not_changed`).
- Test command `ENVT` (`tests/guest/omvs/envt.c`, `/bin/envt` in the OMVST registry only).

**Test build only** (OMVST): `_rc`, `_putfail` (the next built-in line fails as if TPUT returned 8, for echo's error path), and the file hooks `_mkfile`, `_mkbin`, `_sha` (`tests/guest/omvs/omvsth.c`, which make the inputs, since the shell has no redirection). An EBCDIC byte scan of the built OMVS found none of `_mkfile`, `_mkbin`, `_sha`, `_putfail`, `_rc`, `/bin/envt`, `OMVST MKBIN`, `OMVST H=`; all are in OMVST.

**Guest scenario:** session G of `tests/guest/omvs/omvs_guest.py` (as MVSCE01, after `S UFSD`, before `P UFSD`) types each command and compares its exact output lines and exit status; 48 steps, all passed in run 2, recorded in `result.json` `data.g_steps`. Session B also checks the refusal without the grant. New required checks: `c_no_grant_refused`, `c_ufsd_up`, `c_pwd`, `c_mkdir`, `c_cd`, `c_cat`, `c_ls`, `c_cp`, `c_cp_binary`, `c_rm`, `c_echo`, `c_env_visible`, `c_env_not_changed`, `c_jscbauth_clear_at_ready`.
- Acceptance 1: every command has success and error steps with exact text and status (for example `rm d` → `rm: cannot remove 'd': Is a directory`, 1; `ls nofile` → `ls: cannot access 'nofile': No such file or directory`, 2; `echo x` after `_putfail` → `echo: write error (TPUT rc=8)`, 1).
- Acceptance 2: `_mkbin b1 70000` (byte i = i mod 256: every byte value, X'00', X'15' and X'25' included), `cp b1 b2`, then `_sha` of both: both `0c6c96cc20d3f906e54f1f1296e8878c1ac39262fb587cd56235c3aa9103d837`, the value the host computes for that pattern.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | OSE sources compiled with `-Wall`, both builds: `wall.log` empty; link logs empty. sha256 OMVS `f048a753…6f9c32cd`, OMVST `18427d65…6b984ef1`, ENVT `f1705289…bd63ec18`, OSELOAD.xmit `0af40bce…9e972be9`; OSEJSCB, HELLO, ABENDT unchanged; ufsd `1a63bf52`. Full values in `artifacts/evidence/ose-101/build/sha256.txt` |
| Host tests (new, changed) | `python -m unittest tests.host.test_omvscmd tests.host.test_omvsreg tests.host.test_omvs_guest` | 2026-12-02 | 0 | 35 OK: splitting, variables, block round trip and bad blocks (C driver `tests/host/c-omvs/test_omvsenv.c`); 8-character external names of OMVST and ENVT unique and clear of libc370/libufs; source rules; the screen parser on fake screens |
| Guest run 1 | `OSE_TASK=OSE-104 DASD_VOLUME=ose-g104-a sh tests/guest/omvs/run.sh` | 2026-12-02 20:44 | 1 | 55 of 58 checks True. The 3 failures were the harness's: `_putfail` sent one command early; double quotes not escaped for s3270 `String()`; TSO repeats the typed line after a `***` page, which the parser took as output; and one wrong expectation (`export 9x=1` names `'9x=1'`, as bash does). All fixed, with host tests. `ose-101/guest/runs/20261202T204430Z-492/` |
| Guest run 2 | same, `DASD_VOLUME=ose-g104-b`, fresh restore of `h009-base-20261127t165549z-1614` under the script's lease | 2026-12-02 20:57 | 0 | **All 58 required checks True** (OSE-101's 29, OSE-103's 15, OSE-104's 14), clean shutdown, 619 s. `…/runs/20261202T205730Z-1773/`: `summary.txt` sha256 `a6202d1e08fd1fc5323ff7896b0b6e874c0e6aba2c7fafbd2fa1a8ef5a6aa5a8`, `run/result.json` sha256 `f94144a7f0960db8a5c02ac3fed7470451ece3e5fba6d5540afc9afbb4a52040` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 297 OK, none skipped, 323 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | files of runs 1 and 2 containing the MVSCE01 or MVSCE02 password | 2026-12-02 | — | 0 and 0 |

- **Changed files outside the card's list:** host tests `tests/host/test_omvscmd.py`, `tests/host/c-omvs/test_omvsenv.c` (new), `tests/host/test_omvs_guest.py`, `tests/host/c-omvs/test_omvsreg.c` (the registry has `/bin/envt` in OMVST). Acceptance 3 needs host tests; the list did not name the directory.
- **Not done (recorded limits):** `$` expansion, redirection, pipes; `cat` from the terminal; `rm -r`, `rmdir`, `mkdir -p`, `ls -l`; `PWD`/`OLDPWD`, `cd -`. `ls` sorts by byte value (EBCDIC). The guest checks status through OMVST's `_rc`; the production shell has no `$?`.
- **Known residual:** an ABEND inside a file built-in is caught by `try()` and authorization is then cleared, but a descriptor the built-in had open stays open in the layer until the shell closes its UFSD session on the way to READY. Not exercised by a test.
- Next action: independent review (the shell sets authorization around new code), then the human. The disposable volume `ose-g104-b` is kept for it; `ose-g104-a` can be removed.
- Usage/cost: not measured (local only).

## Independent review and gate result

### Round r1 — 2026-12-02

**Changes requested.** Reviewed `2510846..d8160c3` on `review/OSE-104-r1`.

- **R104-1 (P2), `src/omvs/omvs.c:384`: the shell can return to READY without proving that its active UFSD session was closed.** `fs_close()` silently does nothing when `auth_begin()` fails and ignores the result of `try(do_term, 0)`. It does not check `ose_fs_active()` afterwards. The caller then runs `finish()` and returns normally. Although the normal `ose_fs_term()` path clears `g_ufs`, either failure path can leave the session active; the later `atexit` call occurs after `finish()` has cleared authorization. This contradicts the unconditional handoff claim at line 49 and leaves the already documented UFSD session-exhaustion risk open. Fail closed instead of returning to READY unless an active session was terminated and is proven inactive, and add regressions for authorization-acquisition failure and an ABEND during termination.

The requested focus checks otherwise passed:

- `run_builtin()` obtains authorization immediately before each file built-in, executes it inside `try()`, and clears/checks authorization immediately afterwards. Non-file built-ins do not enter the window, and a denied grant never calls the file layer.
- The environment ABI matches pinned libc370 `fcde4e88`: `omvsexec.c` puts PARM in word 1 and the environment pointer with the X'80' list terminator in word 2; `__start()` retains the two words and one-based `arrayget(..., 2)` returns the block. The shell constructs the block from validated names, `ose_envwalk()` bounds and pre-validates the whole block before callbacks, and the command imports copies into its own libc environment.
- A fresh production build reproduced OMVS sha256 `f048a753b8d114d503c56502eed0ab35f1d0afc2f296ee046ccd79f66f9c32cd`. Independent ASCII and EBCDIC scans found none of `_mkfile`, `_mkbin`, `_sha`, `_putfail`, `_rc`, `/bin/envt`, `OMVST MKBIN`, `OMVST H=`, `_swap`, `_preload`, `_abend`, `_auth` or `_clearfail` in OMVS.
- Independent leased guest run `20261202T215445Z-644` on fresh volume `ose-review-104-r1` passed all 58 required checks (all 14 OSE-104 checks), RC 0, clean shutdown, 625 s; 242 exported files verified. `summary.txt` sha256 `8f7ffef9eced0d6c1c514ce47d37573d2f7fb21cf4ba00143524a8e9b83eb605`; `run/result.json` sha256 `0e4b5ca44e5d306ee705f972c03d2ed581dd6122f39f83dfa75983924614f785`.
- `python -I -m unittest discover -s tests/host`: 297 OK, RC 0, 360.6 s. `python scripts/check_repo.py` and `git diff --check 2510846..d8160c3`: RC 0. No password value was added in the range.

The first guest command stopped during the build before guest mutation because Docker Desktop could not traverse the review worktree's source-cache junction. Replacing only that ignored review artifact with a physical copy made the independent retry pass. Both `ose-g104-b` and `ose-review-104-r1` are stopped and retained for focused re-review. No merge or push; human review of the authorization-bearing code remains required after R104-1 closes.

### Rework r1 — 2026-12-02 (R104-1)

Commit on `task/OSE-104-basic-commands`, which was fast-forwarded to the review commit `9f3b629` first.

**R104-1: the shell no longer returns to READY unless its UFSD session is proven closed.** In `src/omvs/omvs.c`:
- `fs_close()` returns 0 only if no session was open, or if the close ran to its end without ABEND and `ose_fs_active()` is 0 afterwards.
- It clears and checks authorization itself, at once, like a file built-in: `try(do_term)`, then `auth_end()`, and `fatal_end()` if the bit is still set.
- If authorization is refused, it says `omvs: the UFSD session could not be closed: authorization was refused`. If the close ABENDs, it says `omvs: the UFSD session close ended by ABEND …`, plus `omvs: the UFSD session is still open` when the layer still holds the session.
- In `main`, the order is now `fs_left = fs_close(); finish(); if (fs_left) fs_fatal();`. `finish()` first proves that authorization is cleared and the attention exit cancelled. Then `fs_fatal()` says `omvs: the UFSD session of this shell may still be open in UFSD.` and `omvs: not returning to READY normally. LOGOFF now …`, and ends with ABEND U3905.
- After a proven close the layer holds no session, so the libc `atexit` call to `ose_fs_term()` that runs after `finish()` has nothing to send.

**Limit (upstream).** libufs 1.5.2 `ufsfree()` sends SESS_CLOSE "best-effort: ignore R15" (`client/libufs.c:211`, pin `1a63bf52`), and `libufs_issue` is static. So the shell can prove that it made the request and holds nothing afterwards, but it cannot see UFSD's answer. The guest test closes that gap from the server side: it reads UFSD's own count of active sessions with `F UFSD,SESSIONS` (`UFSD050I`). A libufs close that reports UFSD's return code would be an upstream request; that is for the human.

**Test build only:** two new hooks, `_termauthfail` and `_termabend`.
- `_termauthfail`: the authorization for the close is refused. `omvsauth.c` `ahook_refuse()` makes the next `auth_begin()` return 1 without issuing SVC 244.
- `_termabend`: the close ABENDs U3906 before it reaches libufs.
- The hook was first named `ahook_nobegin`. The 8-character external-name host test caught a clash with `ahook_noclear` (`AHOOK@NO`), so it was renamed.
- An EBCDIC scan of the new OMVS finds neither hook name, nor `OMVST TERMHOOK`, nor the earlier markers. All of them are in OMVST.

**New required checks** (session G of `tests/guest/omvs/omvs_guest.py`, all marked `R104-1`):
- `c_fs_closed_at_exit`: UFSD's session count after a normal `exit` equals the count before the session.
- `c_fs_termauthfail_caught` and `c_fs_termabend_caught`: `ls /` opens a session, then the hook, then `exit`. Each must show the right reason, end through `fs_fatal` with JSCBAUTH 0 in the FATAL line and no exit line, leave JSCBAUTH clear at READY (OSEJSCB probe), and leave UFSD showing exactly one more session per case. That shows the session really stayed open, so failing closed was needed.
- After LOGOFF, `ufsd_stop` runs `F UFSD,SESSIONS PRUNE` and records the result before `P UFSD`.

| What | Command | Date (UTC) | RC | Result / evidence |
|---|---|---|---|---|
| Host tests (focused) | `python -m unittest tests.host.test_omvscmd tests.host.test_omvs_guest tests.host.test_omvsreg` | 2026-12-02 | 1, then 0 | The first run failed on the name clash above. After the rename: 41 OK. New tests: `test_session_close_fails_closed` (source order of `fs_close`/`main`, hooks absent in production) and `test_fs_fatal` (the screen parser) |
| Build | `sh tests/guest/omvs/build.sh` | 2026-12-02 | 0 | `wall.log` empty. sha256: OMVS `bb59ed13af5a852dc507271c7ac4e05173701c0a71bc31b823c43a10549a2953`, OMVST `5ec575b88af993cbe186b3612b027a034d8a497f0648e6d031bf0e821705becb`, OSELOAD.xmit `8571495144820ce5cb015fac20c1494517660aee38b9aae21407b78b946c0a43`. ENVT, OSEJSCB, HELLO and ABENDT are unchanged (ENVT `f1705289…`). ufsd `1a63bf52` |
| Guest run | `OSE_TASK=OSE-104 DASD_VOLUME=ose-g104-c sh tests/guest/omvs/run.sh` (fresh restore of `h009-base-20261127t165549z-1614` under the script's lease) | 2026-12-02 22:13 | 0 | **All 61 required checks True** (58 before, plus 3 for R104-1), clean shutdown, 659 s. UFSD sessions: before G 0; after exit 0; after `_termauthfail` 1; after `_termabend` 2; PRUNE after LOGOFF `UFSD053I SESSIONS PRUNE: 2 STALE SESSION(S) RELEASED`, then 0. Both failure screens show the reason, `may still be open in UFSD`, `not returning to READY normally`, `OMVST FATAL JSCBAUTH=0`, `ENDED DUE TO ERROR+`; OSEJSCB probe afterwards: JSCBAUTH 0. `ose-101/guest/runs/20261202T221330Z-467/`: `summary.txt` sha256 `e23ae8fcf33ccfd5d11829f76684cf6aef8e3565bf676fe2355cc4e8b4f97832`, `run/result.json` sha256 `5820ac652564a7fdff929cdbabf1e4d60fb9f11676d52ef21cb1eb8c51382e30` |
| Host suite | `python -m unittest discover -s tests/host` | 2026-12-02 | 0 | 299 OK, 323 s |
| Repository checks | `python scripts/check_repo.py`; `git diff --check` | 2026-12-02 | 0 | OK |
| Redaction | the run's 256 files searched for the MVSCE01 and MVSCE02 passwords (values read from the run volume, not printed) | 2026-12-02 | — | 0 files |

- **Not changed:** the residual recorded above (a descriptor left open by an ABENDing built-in stays open in the layer until the session close) still holds. With this rework, that close is now proven or the shell fails closed.
- **Volumes:** `ose-g104-c` (this run) is stopped and kept for re-review, with `ose-g104-b` and `ose-review-104-r1`.
- **Next action:** focused re-review of R104-1, then the human review of the authorization-bearing code. Still for the human: `export`/`unset`, and whether to ask upstream for a libufs close that reports UFSD's answer.
- Usage/cost: not measured (local only).

### Round r2 — 2026-12-03

**VERIFIED; R104-1 is closed for the stated single-user lab boundary.** Focused review of `9f3b629..ff98485` on `review/OSE-104-r2` found no new findings. Human review of the authorization-bearing code remains required.

- `fs_close()` (`src/omvs/omvs.c:404`) returns success only when there was no active session or termination completed without ABEND and `ose_fs_active()` is false. Both refusal and termination-ABEND paths clear/check authorization immediately; an authorization-clear failure reaches the existing U3903 path. `main` orders `fs_close(); finish(); if (fs_left) fs_fatal();` (`:543-546`), so the attention exit and authorization state are settled before U3905 and no failed close can return normally to READY.
- The refusal hook is one-shot and issues no SVC; the termination hook and its U3906 ABEND are test-build-only. An independent production-module ASCII/EBCDIC scan found no test command or message markers, including `_termauthfail`, `_termabend`, `OMVST TERMHOOK`, the earlier OSE-101/103/104 hooks, or `/bin/envt`; the two intended production diagnostics are present.
- The guest oracle takes a new UFSD console-message baseline before every query, requires the hostile commands to open a session first, verifies the exact failure reason and U3905 path, probes clear JSCBAUTH afterwards, and requires the server-side session count to increase exactly once per deliberate leak. The final PRUNE is cleanup evidence, not the proof of either fail-closed path.
- Pinned libufs `client/libufs.c:58-59,211` keeps `libufs_issue` private and discards the SESS_CLOSE return before clearing its local object. The combination of local inactive-state proof and the independent UFSD server count is sufficient for R104-1. A reporting close API would improve diagnosis but is not necessary to accept this fix.

| Check | Command / evidence | RC | Result |
|---|---|---:|---|
| Repository | `python scripts/check_repo.py`; `git diff --check 9f3b629..ff98485` | 0 | OK |
| Focused host | `python -I -m unittest tests.host.test_omvscmd tests.host.test_omvs_guest tests.host.test_omvsreg` | 1 | Host Python 3.14 with `-I` could not import the repository's `tests` namespace; collection stopped with three `ModuleNotFoundError`s. This is a command/environment limitation, not a test result. |
| Focused host, executable forms | the same command without `-I`, plus separate `python -I -m unittest discover -s tests/host -p test_omvscmd.py`, `test_omvs_guest.py`, and `test_omvsreg.py` | 0 | 41 OK (9 + 26 + 6 in isolated discovery) |
| Full rebuild | `sh tests/guest/omvs/build.sh` under Git Bash | 0 | `wall.log` empty; exact author hashes reproduced: OMVS `bb59ed13af5a852dc507271c7ac4e05173701c0a71bc31b823c43a10549a2953`, OMVST `5ec575b88af993cbe186b3612b027a034d8a497f0648e6d031bf0e821705becb`, OSELOAD.xmit `8571495144820ce5cb015fac20c1494517660aee38b9aae21407b78b946c0a43`; ufsd pin `1a63bf52` |
| Full host | `python -I -m unittest discover -s tests/host` | 0 | 299 OK, 410.2 s |
| Independent guest | `OSE_TASK=OSE-104 DASD_VOLUME=ose-review-104-r2 sh tests/guest/omvs/run.sh` under Git Bash, fresh restore of `h009-base-20261127t165549z-1614` under the script's lease | 0 | 61/61 required checks true, clean shutdown, 661 s. Counts: `g-before=0`, `g-after-exit=0`, `after-termauthfail=1`, `after-termabend=2`, `after-prune=0`; two stale sessions released. Run `20261203T080837Z-787`; `summary.txt` sha256 `eb2e1714bebe855edef85efc373911444e629589946226d5621d45ce60ae1a95`; `run/result.json` sha256 `a41049348539fd25e15283b4852d68ed702a9abad7bf2c2eb1cb9d649178c040` |
| Redaction | all 256 independent-run files scanned for both password values read inside the disposable volume; values were not printed | — | 0 matching files |

The three author/reviewer volumes named in the brief (`ose-g104-b`, `ose-g104-c`, `ose-review-104-r1`) and the new `ose-review-104-r2` volume are stopped and retained for the human review; no volume was removed. ADR-0012's prospective third SHA-256 implementation and OSE-105 consolidation remain outside this focused fix and are not an R104-1 finding. No merge or push was performed.

### Human decision — 2026-12-03 (merge)

The r2 review (`review/OSE-104-r2`) found the work VERIFIED. The human then tried the OMVS-104 build interactively on a disposable guest (`ose-try-104`; not test evidence) and answered "all good, merge 104 and 018 and push". This records three decisions:
- **Authorization-bearing code:** the human review is done. This covers the file built-ins' SVC 244 window (`run_builtin`) and the session close and fail-closed end (`fs_close`, `fs_fatal`, `main`).
- **`export NAME=value` / `unset NAME`** are confirmed as the way the shell sets variables (acceptance 4).
- **Cleared to merge.**

The single-user lab limits recorded above stand.
- The ADMIN lab user reaches every file (UFSD G-3).
- A descriptor left open by an ABENDing built-in stays open until the session close.
- libufs 1.5.2 does not report UFSD's answer to the session close.

No upstream request was decided for the last point.
