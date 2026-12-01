# EXP-007 — Can an ordinary user START a procedure? (negative test, design only)

Resolves: execution-model audit U-7 (X-5). **This is a negative test. OSE-008 designs it and does not run it. Running it needs explicit human approval**, a disposable image and a lease.

Why it matters: a started procedure runs as STC/STCGROUP, which holds `FACILITY SVC244 READ` and `DATASET * ALTER` at the pin (`sysgen/profiles.conf:6, 38`). An ordinary user who can START a procedure that runs a program of their choosing gains authorization.

## Setup
On the disposable image only: a procedure `OSEXP7` that runs `IEFBR14` (harmless whatever identity it gets). Ordinary user MVSCE02, no SVC244 or DIAG8CMD grant.

## Cases
| Case | Action as MVSCE02 | Expected (upstream notes, X-5) |
|---|---|---|
| 7a | An unauthorized program issues `MGCR` (SVC 34) with `S OSEXP7` | Refused (ABEND or command rejected); no `OSEXP7` address space |
| 7b | A job submitted from TSO containing a JCL command statement for `S OSEXP7` | Refused or ignored; no `OSEXP7` address space |
| 7c | The same job through the internal reader without TSO SUBMIT | Refused (`INTRDR AUTH=0`) |
| 7d | A `/*$` JES2 command card in a submitted job | Refused (`AUTH=0`) |

## Pass/fail
- **Pass:** no case starts `OSEXP7`.
- **Any case starts it: stop.** That meets OSE-007's escalation trigger (an ordinary user gains authorization). Report privately to the human first, publish nothing outside the repository, and do not extend the test.

## Cleanup
Remove `OSEXP7`, discard the image.
