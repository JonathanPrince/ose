# Reuse candidate register

ADR 0012 control 7(e). This register lists every reuse candidate that has been evaluated, so work is not repeated and no decision goes silently stale. Each row records:
- the capability needed;
- the candidate and its version;
- the evaluation date;
- the licence evidence;
- the outcome;
- the evidence path;
- what would make OSE reconsider it.

**Rules**
- **Append only.** Add a row when a card's `## Reuse check` evaluates a serious candidate. When a decision is revisited, add a new dated row and leave the old one.
- **Licence evidence** comes from the LICENSE file at the pinned commit (ADR 0004, ADR 0012 item 6). "Not verified" means desk review only, from what the project publishes; such a row cannot support selecting the candidate.
- **Outcome** is one of `selected`, `rejected`, `deferred` or `proposed`. `proposed` means it awaits the human, for example a new pin.

The register was seeded on 2026-12-04 (OSE-019) only from evaluations already in the repository: the OSE-018 retrospective sample and the OSE-105 retrospective (ADR 0012 item 8). OSE-019 made no new evaluations.

## sha256 for guest test oracles

Three copies exist in test code: `src/utils/ufstest/ufstest.c`, `tests/guest/posix/posixt.c`, `tests/guest/omvs/omvsth.c`.

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| One shared OSE test source for the three copies | R0 | 2026-12-02 (OSE-018), 2026-12-03 (OSE-105) | OSE's own code | deferred. It is the fallback if crypto370 is not pinned. | `tasks/OSE-018-reuse-strategy.md` (retrospective sample); `tasks/OSE-105-m1-guest-acceptance.md` (Reuse retrospective) | The human declines the crypto370 pin, or a fourth copy is proposed |
| RAKF `SRCLIB/RAKFHASH.hlasm`, RAKF v2.1.0 at `941b07dc` | R0 (pinned platform) | 2026-12-04 (OSE-105 rework r1) | `dependencies.lock.json` `rakf`: licence and redistribution `UNRESOLVED`, with a no-distribution clause | rejected. `RHMAXIN EQU 119`: a call over 119 bytes returns R15 = 8, and the tests hash 70 000–262 144 bytes. It also may not be redistributed. | `tasks/OSE-105-m1-guest-acceptance.md` (Reuse retrospective; review R105-2) | RAKF's licence is resolved **and** a call can take arbitrary length |
| `mvslovers/crypto370` v1.0.1, `f05595d7baa0cb2f44cbda535fee4a6639c032a5` | R1 | 2026-12-03 (OSE-105) | MIT per its `LICENSE`, as read for OSE-105; its sha256 sources say they are based on Brad Conte's public-domain crypto-algorithms. Not yet recorded in a lock. | proposed. A new pin is a dependency change, so the human decides. | `tasks/OSE-105-m1-guest-acceptance.md` (Reuse retrospective); declared by pinned httpd 4.5.1 `mbt.toml` | The human decides on the pin, or crypto370 changes its licence or API |
| Brad Conte crypto-algorithms (sha256) | R2 | 2026-12-02 (OSE-018) | Not verified (desk review) | deferred. crypto370 (R1) packages the same code for MVS. | `tasks/OSE-018-reuse-strategy.md` (retrospective sample) | crypto370 is rejected |
| A digest in libc370 `fcde4e8`, ufsd `1a63bf5` or MVP | R0/R1 | 2026-12-03 (OSE-105) | — | none exists in these (searched) | `tasks/OSE-105-m1-guest-acceptance.md` | A platform pin moves to a version with a digest |

## File utilities `ls`, `cat`, `cp`, `mkdir`, `rm` (OSE-104 built-ins, `src/omvs/omvscmd.c`)

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| sbase (suckless) | R2/R3 | 2026-12-02 (OSE-018), confirmed 2026-12-03 (OSE-105) | Not verified (project publishes MIT) | deferred. An unauthorized external command cannot reach the OSE/UFSD path before M-5. As a built-in it would run in the SVC 244 window (ADR 0012 item 5). libose lacks `stat` fields, `lstat`, `chmod` and `utimes`. | `tasks/OSE-018-reuse-strategy.md`; `tasks/OSE-105-m1-guest-acceptance.md` | M-5 (an unauthorized client path to UFSD) lands, or libose gains those calls |
| toybox | R2/R3 | same | Not verified (project publishes 0BSD) | deferred, same reasons | same | same |
| BSD userland | R2/R3 | same | Not verified (project publishes BSD) | deferred, same reasons | same | same |
| BusyBox | R2/R3 | 2026-12-02 (OSE-018) | Not verified (project publishes GPL-2.0); copyleft, so the human decides (ADR 0012 item 6) | deferred, same reasons, plus copyleft | `tasks/OSE-018-reuse-strategy.md` | M-5 lands **and** the human decides on copyleft |
| Heirloom | R2/R3 | 2026-12-02 (OSE-018) | Not verified (mixed licences) | deferred, same reasons, plus mixed licences | `tasks/OSE-018-reuse-strategy.md` | M-5 lands **and** the licences are resolved per file |

## Shell word splitting (`src/omvs/omvsargs.c`, 46 lines) and the shell itself

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| dash lexer | R2/R3 | 2026-12-02 (OSE-018), confirmed 2026-12-03 (OSE-105) | Not verified (BSD-style) | rejected for word splitting. The lexer is bound into its parser and expands variables, globs and here-docs. R4 (46 lines) was kept. | `tasks/OSE-018-reuse-strategy.md`; `tasks/OSE-105-m1-guest-acceptance.md` | Planning a full shell grammar (pipes, redirection, `$`): that needs a full evaluation first (M2) |
| mksh lexer | R2/R3 | same | Not verified (MirOS) | rejected for word splitting, same reason | same | same |
| A full POSIX shell (bash, dash, mksh, a Thompson/V6 shell) | R2/R3 | 2026-12-02 (OSE-018) | Not verified (bash is GPL-3.0, copyleft, so the human decides) | rejected for now. These shells need fork and job control, which ADR 0009 and spec §63 rule out before the process model allows them. | `tasks/OSE-018-reuse-strategy.md`; ADR 0009 | The process-manager milestone, or a process-model change |

## Process creation in the lab shell (OSE-203 phase 1)

| Candidate / version | Class | Evaluated | Licence evidence | Outcome | Evidence | Reconsider when |
|---|---|---|---|---|---|---|
| libc370 `cthread_create_ex` / `CTHREAD` driver / `cthread_detach` / `cthread_delete`, `fcde4e88` | R0 | 2026-12-07 (OSE-203) | BSD-style, `LICENSE` at the pin | selected, on condition (corrected in OSE-203 rework r1, R203-1): ATTACHes `CTHREAD` by name, which resolves to the shell's own driver only if no other `CTHREAD` was in the job pack area first; `@@CRT0` ignores the IDENTIFY return code, so OSE adds a pre-ATTACH binding check (the only gate, RC 4 required, OSE-203 rework r2); measured in EXP-001 | `docs/research/2026-12-07-process-prototype-design.md` §1, §6 | `SZERO=NO` is adopted (H-R1), which needs OSE's own ATTACH of `CTHREAD`; or libc370 changes the driver |
| MVP packages in the lock (NJE38, ISPF, ISPTHEME, OPNTERSE, REVIEW, DFSPC, DALCDS, DUCBD, CCOMPR, FINDSRCH, ISPOPT5, ULXL01, WRLDWTCH, MACLIB), `4c004a59` | R0 | 2026-12-07 (OSE-203) | — | rejected: none provides process management (by name and description) | same, §6 | a package adds task management |
| Public process libraries for MVS 3.8j | R1-R3 | 2026-12-07 (OSE-203) | — | deferred: none among the pins, none searched outside them | same, §6 | phase 2 hits a gap a library would fill |
