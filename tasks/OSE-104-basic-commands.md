# OSE-104 — Basic commands: echo, pwd, cd, ls, cat, cp, mkdir, rm (single-user lab)
Status: IMPLEMENTED (2026-12-02; single-user lab only; independent review required: runs file built-ins in the SVC 244 window)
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
- **The UFSD session** is opened on first use and closed by the shell before it returns to READY, inside the window (`fs_close()` before `finish()`).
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
