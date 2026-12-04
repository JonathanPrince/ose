# OSE-105 — M1 acceptance suite: persistence across IPL, binary roundtrip, failures (single-user lab)
Status: MERGED (2026-12-04 to main `96c4ff3` on the human's instruction; VERIFIED r3 `c4c5052`; M1 stays open until OSE-020 (G-6/G-15) is done; single-user lab only)
Milestone: M1 (single-user lab only)
Dependencies: OSE-101..OSE-104
Owner: coordinator
Risk: medium
Model tier: standard
Reviewer tier: high and human (M1 gate)
Budget: local-only
Branch: task/OSE-105-m1-guest-acceptance
Guest resources: lease required (disposable images; snapshot baseline as OSE-006)
Baseline commit: 9af2eb8

## Goal and non-goals
Goal: one guest suite that demonstrates the spec M1 row: `OMVS` starts and exits cleanly; `hello` and the basic commands work; files survive an IPL; binary data round-trips; failure cases (full disk, UFSD stopped, command ABEND) are reported, not silent. The evidence is labelled single-user lab only.

Non-goals (all M1 cards): multi-user use or claims, new SVCs or other authorized code (spec §3.2), fork, network access, upstream patches. Every artefact is labelled "single-user lab only" (ADR 0009).

## Inputs and primary references
- Spec §5 M1 row; the OSE-006 harness pattern (two phases around an IPL, evidence export); OSE-101..104.

## Allowed files / interfaces
`tests/guest/m1/`, `tests/host/test_m1_guest.py` (added for review R105-1, which asked for host regressions of the driver's oracle), `docs/status.md` (M1 gate rows), this card, `tasks/usage.jsonl`.

## Acceptance tests (commands and expected outcomes)
1. `sh tests/guest/m1/run.sh` on a disposable volume returns 0 with every test PASS, clean shutdowns and no UFSD ABEND except deliberate ones.
2. Phase 2, after an IPL, reads back phase 1's files byte for byte.
3. An independent repeat on a fresh volume passes.
4. The M1 gate rows in `docs/status.md` point to the evidence; the human decides M1.

## Escalation triggers
- Anything that needs new authorized code, an SVC, an exit, or a change to RAKF profiles or upstream code → stop; human decision.
- A UFSD defect that blocks a test (for example the session leak, G-6 or G-15) → record it, do not patch UFSD, and ask the human (ADR 0010).
- Any result that suggests another user's data is reachable through OSE → stop and report privately (OSE-007 trigger).

## Reuse retrospective (ADR 0012 item 8)
Due before M1 closes. It records what would be done differently and proposes follow-up work; it does not reopen merged work (item 8). Desk review only: nothing was compiled.

**sha256, three copies.**
- The copies are in `src/utils/ufstest/ufstest.c` (OSE-006) and `tests/guest/posix/posixt.c` (OSE-102); the latter says it copied the former. `tests/guest/omvs/omvsth.c` (OSE-104) says it copied posixt.c.
- All three are test code. omvsth.c runs inside the OMVST test build's SVC 244 window, never in the production OMVS.
- **R0 (searched: the OSE tree, pinned libc370 `fcde4e8`, ufsd `1a63bf5`, MVP, RAKF `941b07dc`):** libc370, ufsd and MVP have no digest. Inside OSE, the first copy should have been factored into one shared test source instead of being copied twice.
- **R0 candidate rejected: RAKF's `SRCLIB/RAKFHASH.hlasm`** (RAKF v2.1.0 at the locked `941b07dc`; added in rework r1, review R105-2). It is a reentrant, standard-linkage SHA-256 routine whose header says it is callable from problem-state cc370 tooling. It was rejected at desk review for two reasons:
  - **Size limit:** `RHMAXIN EQU 119` limits one call to 119 bytes of input; a longer input returns R15 = 8 with the output unchanged. It cannot hash the 70 000- to 262 144-byte files these tests stream.
  - **Rights:** the lock records RAKF's licence as `UNRESOLVED`. Its LICENSE at the pin says it "MUST NOT BE SOLD, GIVEN, OR OTHERWISE DISTRIBUTED TO ANY OTHER COMPANY WITHOUT THE PRIOR WRITTEN PERMISSION" (lock `license_evidence`), so it may be evaluated but not redistributed (ADR 0004, ADR 0012 item 6).
- **R1 candidate found:** `mvslovers/crypto370`, the library that the pinned httpd 4.5.1 already declares (`httpd/mbt.toml`: `"mvslovers/crypto370" = ">=1.0.1"`).
  - Version: tag v1.0.1, commit `f05595d7baa0cb2f44cbda535fee4a6639c032a5`.
  - Licence: MIT (`LICENSE`). Its sha256 sources say "Based on Brad Conte's crypto-algorithms (public domain)" (`src/sha256*.c`, README "Origin and licenses").
  - It has an MVS test (`test/mvs/tstsha.c`) and 8-character external names (`asm("SHA256I")` etc.).
  - It is not in `dependencies.lock.json`.
- **What would be done differently:** run the reuse check before the second copy. That would most likely have chosen crypto370 (R1), or else one R0 source.
- **Follow-up (proposed, not started):** a card that pins crypto370 under ADR 0004 and replaces the three copies. Adding the pin is a dependency change, so the human decides. Until then the three copies stay; they are test code, and every guest suite that uses one compares its output with a sha256 the host computes itself.

**OSE-101..104 command code.** The OSE-018 first pass (its "retrospective sample") stands, checked again here:
- `omvscmd.c` file built-ins: public userlands (sbase, toybox, BSD) were rejected for now. An external form cannot reach UFSD before M-5, and a built-in puts the code in the SVC 244 window (item 5); libose also lacks the `stat`/`lstat`/`chmod`/`utimes` they need. Reconsider them as external commands after M-5.
- `omvsargs.c` word splitting (46 lines): R4 justified. A full shell grammar (pipes, redirection, `$`) needs a full evaluation before it is written (M2 planning).
- `echo`, `pwd`, `cd`, `export`, `unset`, the environment table and block, SVC 244 and terminal code: shell built-ins or OSE glue, exempt under item 1 apart from R0. No duplication was found in them.
- **Would be done differently:** nothing in the command code, apart from recording this check on the card at the time.

These entries belong in the candidate register `docs/research/reuse-candidates.md` once OSE-019 creates it.

## Handoff
- **Changed files / commits:**
  - `tests/guest/m1/m1_guest.py` and `tests/guest/m1/run.sh` (new): `9b7f1fc`, `f27f88e`.
  - This card, `docs/status.md` (M1 gate table and board row) and `tasks/usage.jsonl`.
  - The suite reuses the OSE-101..104 harness (`tests/guest/omvs/omvs_guest.py`), the OSE-101 build (`tests/guest/omvs/build.sh`, OSELOAD unchanged) and OSE-006's UFSD ABEND pattern, all unchanged.
- **What the suite does:** see the driver's docstring. In short:
  - **Phase 1 (IPL 1):**
    - deploy;
    - OMVS start/exit, `hello` and the basic commands in the production OMVS;
    - files kept for phase 2 under `/tmp/m1/keep` (text, a 70 000-byte file of every byte value, its `cp` copy, a subdirectory);
    - a binary round-trip;
    - a command ABEND (`abendt`, U0042);
    - a full disk (`cp` of 256 KiB repeated until `/tmp` is full, then `rm` and reuse);
    - `P UFSD` under a running shell, then a shell started while UFSD is down;
    - `S UFSD` and the shell works again;
    - JSCBAUTH probed at READY after every shell.
  - **Phase 2 (IPL 2):**
    - the kept files read back byte for byte, with the expected sha256 taken from phase 1's exported `result.json`;
    - `cat` of the text;
    - a new `cp` round-trip;
    - OMVS start/exit.
- **Commands run, RC, evidence paths:**
  - `sh tests/guest/m1/run.sh` on `ose-g105-a` (baseline `h009-base-20261127t165549z-1614`, leased by the script):
    - **Run 1 `20261203T142847Z-1500`: RC 1.**
      - The deploy job ended RC 0 at every step, but the driver read the printer before the RECEIVE step's SYSTSPRT, which holds the member list, was written. So `deploy` was false and no session ran.
      - UFSD was then never stopped, so the shutdown was not clean (`$HASP099`, `$HASP085`, `IEE334I` missing).
      - Phase 2 found no files. That is expected: phase 1 wrote none.
      - Fixed in `f27f88e`: the driver polls the printer for the listing, and always stops UFSD once it has been started.
    - **Run 2 `20261203T144044Z-1071`: RC 0.** Phase 1 passed 17/17 checks (369 s); phase 2 passed 9/9 (174 s). Hercules rc 0 and a clean shutdown in both. Evidence: `artifacts/evidence/ose-105/guest/runs/20261203T144044Z-1071/` (`phase1/`, `phase2/`, `summary.txt`).
      - Build hashes as OSE-104 r2: OMVS `bb59ed13…2953`, OMVST `5ec575b8…becb`, OSELOAD.xmit `85714951…0c43`.
      - Hashes: `summary.txt` `f9c1ae4b0c2ff05715fe6d7f5edae3ef6f49175360aebec7314dceffec2d7ed4`; `phase1/result.json` `d72e3f8595b15451faed8850c6643d42e9c37ada5ff4cf6946275709f4e27452`; `phase2/result.json` `b61cb05160d12fe079778834029a8e56d494748ba07a9f7a56aedce2460a5d2b`.
  - **Observed in run 2:**
    - **Full disk:** the 7th copy failed with `cp: error writing 'f7': No space left on device`, exit 1. `f7` held 32 768 of 262 144 bytes. After `rm` a full copy fitted again with the right sha256, and the kept files were unchanged.
    - **UFSD stopped** (`UFSD099I` after `P UFSD`, shell still running):
      - `cat: text: I/O error` (exit 1);
      - `ls: cannot open directory '.': I/O error` (exit 2);
      - `echo` went on, and `exit` returned 0.
    - **UFSD down at shell start:** `ls: cannot access '/tmp/m1/keep': I/O error` (exit 2).
    - **UFSD restarted:** `UFSD001I … READY`; `ls` and `cat` of the kept files worked.
    - **Command ABEND:** `abendt: ended by ABEND U0042`; then `hello 5` showed `omvs: hello: exit status 5`, and the shell went on.
    - **After the IPL:** text 311 bytes, sha256 `d305bd08…db28`; `bin` and `bincp` 70 000 bytes, sha256 `0c6c96cc…d837`, which equals the host's own sha256 of the pattern. All four files were identical to phase 1.
    - **UFSD session count:** 0 before and after, in both phases.
    - No UFSD ABEND, and no ABEND line on the console at all.
  - `python -I -m unittest discover -s tests/host`: 299 tests OK, RC 0. The suite adds no host test; see "Tests not run".
  - `python scripts/check_repo.py`: OK. `git diff --check`: clean.
  - **Redaction:** 188 evidence files, checked against every value in the volume's `users.conf`, values not printed.
    - Four files (`hercules.log` and `mvslog.txt` of both phases) contain IBMUSER's four-character password string. Every match is the system high-level qualifier: 34 inside data set names and one `N1=` symbolic parameter in a started task's JCL listing.
    - It is not a use of the credential, and the same text appears in every IPL of the baseline.
    - No password typed by the suite (MVSCE01, MVSCE02) appears in any file.
- **Tests not run and why:**
  - Acceptance 3 (an independent repeat on a fresh volume) is the reviewer's.
  - No host unit test covers the new driver's verdict logic, because `tests/host/` is outside this card's allowed files. The verdict is a required-key table checked by the guest run itself.
  - UFSD G-6 (unmount with open handles) and G-15 (I/O failure in truncate/unlink) are rated M1 in `docs/status.md` but are outside this card's list of failure cases. They were not tested. They are recorded below for the human's M1 decision.
- **Decisions / ADRs:**
  - No new ADR.
  - The reuse retrospective (ADR 0012 item 8) is above. Its sha256 follow-up (crypto370) needs the human, because it is a new pin.
- **Known defects / blockers:**
  - None found by this suite.
  - **Open and known:**
    - UFSD G-6 and G-15 (not covered);
    - the single-user lab limits of OSE-101..104 (ADMIN reaches every file; libufs 1.5.2 does not report the close answer).
- **Next action:**
  - An independent review that reruns `sh tests/guest/m1/run.sh` on a fresh volume, for example `DASD_VOLUME=ose-review-105-r1`.
  - Then the human decides M1. That decision includes whether G-6/G-15 must be covered first.
- **Usage/cost if available:** not measured.
### Rework r1 — 2026-12-04 (review `review/OSE-105-r1`, `4e55122`)
- **R105-1 (P2), ABEND exemption.** The exemption is removed (`759247a`).
  - `ufsd_abends()` now returns every console line that matches OSE-006's UFSD ABEND pattern. Every `IEA995I` counts, including one next to the deliberate `abendt` U0042, so the check fails closed.
  - No ABENDT-specific console record exists to bind an exemption to: `abendt`'s U0042 produced no console line in any of the five runs (author 1–4, reviewer 1).
  - If it ever does, `m1_no_ufsd_abend` fails, and a person decides.
  - **Host regressions:** `tests/host/test_m1_guest.py` (new; the card's allowed files now name it).
    - The near-collision from the review: a UFSD dump, other lines, then U0042.
    - A dump directly before U0042, which is still reported.
    - The `IEF450I UFSD`, `UFSD098E` and `IEA995I` forms.
    - U0042 alone, and a normal UFSD start, session count and `P UFSD` copied from run 2's console: neither is reported.
    - The verdict: missing, false and only-`True`.
  - Against the old function, the two near-collision tests fail. Against the new one, all pass.
  - **Replay:** the new `ufsd_abends()` over the whole saved consoles of runs 1 and 2 and the reviewer's run `20261204T083933Z-1555` (six `mvslog.txt` files) finds 0 lines in each.
- **R105-2 (P2), RAKFHASH.** Added to the retrospective as a rejected R0 candidate (`759247a`):
  - `RHMAXIN EQU 119`: a call is limited to 119 bytes and returns R15 = 8 beyond that.
  - The lock records RAKF's licence as `UNRESOLVED`, with a no-distribution clause.
  - The "no digest" claim is narrowed to libc370, ufsd and MVP.
- **Run 3 `20261204T090702Z-848`: RC 1, a harness start race** (fixed in `6761624`).
  - Phase 1 passed 17/17.
  - In phase 2, which has no deploy job, `S UFSD` was sent 8 s after the IPL while NET was still starting. Hercules echoed it, but MVS never started UFSD: no `$HASP100 UFSD` line, and no `UFSD001I` within 240 s. No session ran.
  - **Fix:** the driver now waits up to 60 s for the start to be seen taken (`$HASP100 UFSD`, `IEF403I UFSD` or `UFSD000I`), sends `S UFSD` once more if not, then waits for READY on new lines only. The restart in phase 1 uses the same function.
  - Host fixtures: the three real start lines from run 2, and the echo-only lines from run 3.
- **Run 4 `20261204T092010Z-40` on `6761624`: RC 0.**
  - Phase 1 17/17 (376 s), phase 2 9/9 (177 s). Hercules rc 0 and a clean shutdown in both.
  - `S UFSD` was taken on the first send at every start, so **the resend path was not exercised**.
  - Observations as in run 2:
    - the full disk is reached at `f7`, leaving a 32 768-byte partial file;
    - `cat: text: I/O error` (rc 1) and `ls: cannot open directory '.': I/O error` (rc 2) while UFSD is stopped;
    - UFSD sessions 0→0 in both phases;
    - all four kept files are identical after the IPL;
    - `ufsd_abend_lines` and `console_abend_lines` are empty in both phases.
  - Hashes: `summary.txt` `dfa41b24913071f00fef7871b6b3386bc79851ab870fa32dec6a2ca93099994c`; `phase1/result.json` `23c7c9a89e811308e2bd84333bd2cb6421493f1e91ddcbbcba562d61801e877c`; `phase2/result.json` `eab75e5ec7dba851cdb8a95ae5d6c53a5e989f2eec245529e5832cdf62d1296e`.
  - Redaction (188 files, values not printed): MVSCE01 0 files; MVSCE02 0 files. IBMUSER's string: 4 files, 70 occurrences, all of them the system HLQ or `N1=`.
- **Host suite** on `6761624`: `python -I -m unittest discover -s tests/host` ran 311 tests, OK, RC 0 (299 before, plus 12 in `test_m1_guest.py`). `check_repo` OK; `git diff --check` clean.
- **G-6/G-15:** the reviewer recommends a follow-up card that remains a prerequisite to closing M1 while both are rated M1. That is recorded in the M1 gate table for the human.

### Rework r2 — 2026-12-04 (review `review/OSE-105-r2`, `7a885c3`)
- **R105-3 (P2), start retry.** `S UFSD` is now sent exactly once (`78f63e2`).
  - **Cause of run 3, from the MVS hardcopy (`mvslog.txt`):** the driver entered `$S PRT1` and `S UFSD` in the same second, and MVS logged only one of them. In run 3 phase 2 it logged `$S PRT1` and UFSD never started. In run 4 phase 2 it logged `S UFSD` and `$S PRT1` was lost. The old `PRINTER1` wait used `Herc.wait`, which matched the `$HASP000 PRINTER1 … INACTIVE` line already on the console from the IPL, so it never paused.
  - **Fix:**
    - `console_cmd()` sends `$S PRT1` and waits up to 15 s for MVS's own echo of it on new console lines. It resends up to three times, which is safe only because `$S PRT1` is idempotent.
    - `ufsd_start()` then sends `S UFSD` once, on an idle console, and waits up to 240 s for READY or `UFSD0nnE`. It never resends. No console state proves that an unanswered start was discarded rather than delayed.
    - If READY does not come, `c_ufsd_up` is false (fails closed) and the record says whether MVS echoed `S UFSD`.
    - The restart in phase 1 follows `P UFSD` with UFSD ended, so its console is idle too.
    - `UFSD_TAKEN` and its regex tests are removed.
  - **Host regressions** in `tests/host/test_m1_guest.py`, using a fake console and clock (no real waits). In every case exactly one `/S UFSD` is sent:
    - a prompt start;
    - the reviewer's case: acknowledgement and READY after 100 s;
    - a lost command (run 3), which fails closed;
    - an echo with no READY, which fails closed;
    - READY only after the timeout, which fails closed;
    - a `UFSD0nnE` error.
    - `console_cmd()`: echoed first time; lost once then echoed (two sends); never echoed (three sends, then an error).
    - `echo_rx()`: matches MVS's echo of each command and nothing else.
  - **Against the old driver (`64705ec`)**, the six start tests give 2 failures (two `/S UFSD` sends, including the delayed-acknowledgement case) and 3 errors (an uncaught `TimeoutError`).
- **Run 5 `20261204T171447Z-930` on `78f63e2`: RC 0.**
  - Phase 1 17/17 (380 s), phase 2 9/9 (177 s). Hercules rc 0 and a clean shutdown in both.
  - `prt1_sent = 1` and `ufsd_start_sent = 1` in both phases, and `ufsd_restart_sent = 1`.
  - The hardcopy logs every command, each on its own line: in phase 2, `$S PRT1` at 12.22.33 and `S UFSD` at 12.22.35, then READY. Runs 3 and 4 had lost one of the two.
  - The other observations are the same as in runs 2 and 4.
  - Hashes: `summary.txt` `10464f6de6273561a4cf582381a44303725f77d3816f33171bde1ae84b52ab7e`; `phase1/result.json` `0f48650531100e0b4afd4fce0e2b43f02d754eedebab25441abe73eb7b4c3eaf`; `phase2/result.json` `3cf3bb6cd836f74c0cfba13ba80d65413d6df9cda5a3323bb22ed15082d376ea`.
  - Redaction (188 files, under a lease, values not printed): MVSCE01 0 files; MVSCE02 0 files. IBMUSER's string: 4 files, 70 occurrences, all of them the system HLQ or `N1=`.
- **Host suite** on `78f63e2`: `python -I -m unittest discover -s tests/host` ran 320 tests, OK, RC 0 (311 before; `test_m1_guest.py` now has 21). `check_repo` OK; `git diff --check` clean.
- **Not covered on the guest:** a lost or late `S UFSD`. The host tests cover that control flow; on the guest it would fail closed.

## Independent review and gate result

### Round r1 — 2026-12-04

**Changes requested.** Reviewed `9af2eb8..26b0a81` on `review/OSE-105-r1` at the high tier. The independent guest repeat passed, but two review findings keep OSE-105 from VERIFIED. The human's M1 decision follows rework and focused re-review.

- **R105-1 (P2), `tests/guest/m1/m1_guest.py:419`: the required no-UFSD-ABEND check can suppress an unrelated UFSD symptom dump.** `ufsd_abends()` drops any `IEA995I` when the text `0042` occurs anywhere from that line through five following lines. It does not require `ABEND U0042`, identify ABENDT, or establish that the dump belongs to the deliberate command ABEND. A synthetic replay with an `IEA995I` for UFSD followed three lines later by `ABENDT ENDED BY ABEND U0042` returns an empty list, so `m1_no_ufsd_abend` can be true after a real UFSD failure. Neither the author's run nor the independent run produced any `IEA995I`; the exemption therefore has no positive evidence and was never exercised. Remove the exemption, or bind it to a demonstrated ABENDT-specific record without suppressing a neighbouring UFSD dump. Add host regressions for the near-collision and the real accepted/rejected forms; the absence of a host driver test is not acceptable for this non-trivial milestone-gate oracle.
- **R105-2 (P2), `tasks/OSE-105-m1-guest-acceptance.md:42`: the ADR-0012 R0 search omits pinned RAKF's SHA-256 implementation.** RAKF v2.1.0 at the locked `941b07dc` contains `SRCLIB/RAKFHASH.hlasm`, a reentrant standard-linkage SHA-256 routine explicitly callable from problem-state cc370 tooling. It is therefore an obvious pinned-platform R0 candidate, and “no digest in the platform libraries” is too broad. It is probably rejectable: `RHMAXIN` limits a call to 119 bytes, so it cannot replace these streaming file hashes, and the lock records RAKF's licence and redistribution as `UNRESOLVED`. Record that candidate and rejection (and narrow the no-digest claim). The crypto370 facts otherwise check out: tag v1.0.1 resolves to `f05595d7…`, its LICENSE is MIT, its SHA sources credit Brad Conte's public-domain code, its MVS test and 8-character names exist, and pinned httpd v4.5.1 declares `mvslovers/crypto370 >=1.0.1`. The three in-tree copies named by the card are the three copies found.

The other focus questions are acceptable within the card's stated M1 scope:

- The stopped-UFSD `ls` oracle requires non-empty output, every returned line to contain `I/O error`, and a non-zero/non-missing status. Exact `cat` output and status are checked separately. For the M1 claim “reported, not silent,” this is sufficient; the independent run nevertheless reproduced the author's exact `ls` text and RC 2.
- Phase 2 reads phase 1's exported, manifest-verified result, compares all four size/digest pairs, independently checks `bin` and `bincp` against the host-computed pattern digest, and cats the 40 exact text lines. This is sufficient; it does not rest on an empty or circular match.
- G-6 and G-15 are outside this card but remain rated M1 data-integrity gaps. Recommendation to the human: open the proposed follow-up card and make it a prerequisite for closing M1. If either is deferred beyond M1, explicitly rerate it and amend the gate record; do not close M1 while the repository still classifies both as M1 blockers.

| Check | Exact command / evidence | RC | Result |
|---|---|---:|---|
| Lease preflight | `python scripts/guest/guest.py lease status` | 0 | `no leases` |
| Independent guest | `DASD_VOLUME=ose-review-105-r1 OSE_TASK=OSE-105-r1 sh tests/guest/m1/run.sh` under Git Bash | 0 | Run `20261204T083933Z-1555`: phase 1 17/17 and phase 2 9/9; Hercules RC 0 and clean shutdown twice. Full disk: `f7`, 32,768-byte partial, exact ENOSPC text/RC 1; UFSD stop/restart observations, command U0042 recovery, sessions 0→0 in both phases, all JSCBAUTH probes 0, and all persistence checks match. Build hashes match OSE-104 r2: OMVS `bb59ed13…2953`, OMVST `5ec575b8…becb`, OSELOAD.xmit `85714951…0c43`, ufsd `1a63bf52…a62762`. |
| Evidence hashes | `Get-FileHash -Algorithm SHA256` on the three run records | 0 | `summary.txt` `2ac6c9b3d5c3b0fe26147bc0d713557cd52000879d619aa6592740224be70e1c`; phase 1 `result.json` `73fc92ee27720eb53ea717743e25c7492a8e6a247cc60c05a30622692b8c1ada`; phase 2 `result.json` `1ee81e2618e8e76e80328ec2149629fc27faea9aed7d751535be93938de84b0c` |
| Host suite, sandbox attempt | `python -I -m unittest discover -s tests/host` | 1 | Invalid environment: Windows sandbox denied Git Bash's MSYS named-object namespace and caused cascading shell/temporary-repository failures. Not treated as a project test result. |
| Host suite, valid rerun | same command outside that Windows sandbox | 0 | 299 tests OK in 425.920 s |
| Repository/range | `python scripts/check_repo.py`; `git diff --check main...task/OSE-105-m1-guest-acceptance` | 0 | OK; exactly the five allowed files changed |
| ABEND-oracle replay | import `m1_guest.py`; call `ufsd_abends()` with a UFSD `IEA995I`, intervening lines and a later ABENDT U0042 line | 0 | Returned `[]`, reproducing R105-1 without a guest mutation |
| Redaction | all 188 run files scanned under a read-only lease against values from the volume's `users.conf`; values not printed | 0 | MVSCE01: 0 files/0 occurrences; MVSCE02: 0/0. IBMUSER string: 4 files/70 occurrences, all classified as 68 `HLQ.` and two `N1=` uses, with 0 other contexts. Lease released. |

The independent volume `ose-review-105-r1` is stopped and retained as requested. No product code, merge or push was performed.

### Round r2 — 2026-12-04

**Changes requested.** Reviewed `4e55122..64705ec` on `review/OSE-105-r2` at the high tier. R105-1 and R105-2 are closed, and an independent fresh leased guest repeat passed. One finding in the new UFSD start retry keeps OSE-105 from VERIFIED. The human's M1 decision, including G-6/G-15, remains pending rework and focused re-review.

- **R105-1 closed.** `ufsd_abends()` now returns every line matching the OSE-006 UFSD ABEND pattern; it has no U0042 exemption. The 12 focused host tests cover the r1 near-collision, an adjacent dump/U0042, all accepted UFSD ABEND forms, rejected normal forms, the verdict's fail-closed cases and the shared pattern hash. The r1 synthetic replay now returns the UFSD dump.
- **R105-2 closed.** The retrospective records pinned RAKF `SRCLIB/RAKFHASH.hlasm` at `941b07dc` as a problem-state-callable, reentrant, standard-linkage candidate, then rejects it because `RHMAXIN EQU 119` and an overlength call returns R15 = 8 without hashing the 70,000–262,144-byte inputs. `dependencies.lock.json` confirms the pin and records both licence and redistribution as `UNRESOLVED`, including the restrictive distribution text. The narrower no-digest statement is supported.
- **R105-3 (P2), `tests/guest/m1/m1_guest.py:420`: the timeout retry does not establish that the first `S UFSD` was discarded before sending a second one.** `console_new(..., UFSD_TAKEN, 60, mark)` proves only that no matching line was observed during the interval. The first START can be accepted or become active immediately after that timeout, after which the unconditional second `h.send("/S UFSD")` issues another START. A control-flow replay that makes the first start active as the observation times out records two `/S UFSD` sends and then reports READY successfully. The new host tests cover only the `UFSD_TAKEN` regular expression, not this retry control flow. Run 3 shows that one first send was lost during NET startup, but it does not prove that every observation timeout means the command was lost; run 4 and the independent repeat both took every start on the first send and did not exercise the retry. The pinned UFSD active-instance check reduces the eventual duplicate-instance risk after its anchor is visible, but it is not an at-most-once guarantee for two queued starts. Wait for a known post-IPL readiness point and send once, or require an explicit negative acknowledgement/state that proves the first start did not take before retrying. Add control-flow regressions for a delayed acknowledgement/READY and assert at most one start command.

| Check | Exact command / evidence | RC | Result |
|---|---|---:|---|
| Scope | `git diff --stat 4e55122..64705ec`; `git diff --check 4e55122..64705ec` | 0 | Exactly the five allowed files; whitespace clean. |
| Repository | `python scripts/check_repo.py` | 0 | OK. |
| Focused host tests | `python -I -m unittest discover -s tests/host -p test_m1_guest.py` | 0 | 12 tests OK in 0.008 s. |
| R105-1 replay | import `m1_guest.py`; call `ufsd_abends()` with the r1 UFSD `IEA995I`/later U0042 near-collision | 0 | Returned the UFSD dump line. |
| R105-3 control-flow replay | replace `console_new` so the first taken probe times out after marking the first start active, then return READY | 0 | Recorded two `/S UFSD` sends and `c_ufsd_up=True`, demonstrating the unguarded duplicate command path. |
| Full host suite | `python -I -m unittest discover -s tests/host` | 0 | 311 tests OK in 336.532 s. |
| Lease preflight | `python scripts/guest/guest.py lease status` | 0 | `no leases`. |
| Independent guest | `DASD_VOLUME=ose-review-105-r2 OSE_TASK=OSE-105-r2 sh tests/guest/m1/run.sh` under Git Bash | 0 | Run `20261204T100530Z-538`: phase 1 17/17 and phase 2 9/9; Hercules RC 0 and clean shutdown twice. All starts were taken on the first send (`ufsd_start_sent=1`, `ufsd_restart_sent=1`), so the resend path was not exercised. Build hashes match r1: OMVS `bb59ed13…2953`, OMVST `5ec575b8…becb`, OSELOAD.xmit `85714951…0c43`, ufsd `1a63bf52…a62762`. |
| Independent evidence hashes | `Get-FileHash -Algorithm SHA256` on the three run records | 0 | `summary.txt` `81c7b864c7c1ee9d7d28eacfe60130cb59f013ced4b3e9b1e694ff4e8e5cfbd7`; phase 1 `result.json` `09b523c37bdd7dee2ebb4e709a92ab25becc2ebf7862865777bcdee72a4769a0`; phase 2 `result.json` `dfc41bd94c8080193461ca0130ad35b6ede86e28dbd2f178f062c39c60860ebd`. |
| Run 3 start evidence | `artifacts/evidence/ose-105/guest/runs/20261204T090702Z-848/phase2/hercules.log` and `mvslog.txt` | n/a | One echoed `S UFSD`, then `$HASP000 OK`; no taken or READY marker while NET emitted startup I/O errors. This supports a lost-command case, not the safety of a blind retry. |
| Redaction | all 188 independent-run files scanned under a read-only lease against the volume's credential values; values not printed | 0 | MVSCE01 and MVSCE02: 0 occurrences. IBMUSER string: 70 occurrences in four logs, all 68 `HLQ.` and two `N1=` baseline uses; 0 other contexts. Lease released. |

The independent volume `ose-review-105-r2` is stopped and retained. `ose-review-105-r1` was not changed. No product code, merge or push was performed.

### Round r3 — 2026-12-04

**VERIFIED.** Reviewed `7a885c3..774542f` on `review/OSE-105-r3` at the high tier. R105-3 is closed; no findings remain in the focused range. The human's M1 decision, including G-6/G-15, remains separate.

- **R105-3 closed.** `ufsd_start()` sends `/S UFSD` exactly once, records one attempt, waits only for READY or a UFSD error on new console lines, and fails closed on timeout without resending. The delayed-start regression waits 100 seconds—past the old 60-second retry point—then supplies the MVS echo, taken marker and READY; it records exactly one `/S UFSD` and passes. Lost, echoed-without-READY and READY-after-timeout cases also record one start and fail closed.
- `console_cmd()` is limited by its contract and call site to the idempotent `$S PRT1`. It takes a fresh console mark before each attempt, requires MVS's exact hardcopy echo, retries at most three times, and raises if MVS never records it. `main()` completes this echo-confirmed command before calling the single-send `ufsd_start()`. The phase-1 restart still follows confirmed UFSD shutdown and uses the same single-send start.
- The saved phase-2 hardcopy confirms the diagnosed input collision: run 3 `20261204T090702Z-848` contains one `$S PRT1` and zero `S UFSD`; run 4 `20261204T092010Z-40` contains zero `$S PRT1` and one `S UFSD`. Thus each old run logged exactly one of the two commands. Serializing on MVS's own echo removes that collision without retrying the non-idempotent start.

| Check | Exact command / evidence | RC | Result |
|---|---|---:|---|
| Scope | `git diff --stat 7a885c3..774542f`; `git diff --name-status 7a885c3..774542f` | 0 | Exactly the five card-allowed files: the guest driver, its host test, the card, status and usage ledger. |
| Range whitespace | `git diff --check 7a885c3..774542f` | 0 | Clean. |
| Repository | `python scripts/check_repo.py` | 0 | OK. |
| Focused host tests and delayed-start replay | `python -I -m unittest discover -s tests/host -p test_m1_guest.py` | 0 | 21 tests OK in 0.006 s; the delayed acknowledgement case records exactly one `/S UFSD`. |
| Run 3 hardcopy | exact-line count in `artifacts/evidence/ose-105/guest/runs/20261204T090702Z-848/phase2/mvslog.txt` | 0 | `$S PRT1`: 1; `S UFSD`: 0. |
| Run 4 hardcopy | exact-line count in `artifacts/evidence/ose-105/guest/runs/20261204T092010Z-40/phase2/mvslog.txt` | 0 | `$S PRT1`: 0; `S UFSD`: 1. |
| Full host suite | `python -I -m unittest discover -s tests/host` | 0 | 320 tests OK in 292.763 s; 16 skipped. |

No guest repeat was required for this focused review; the author run did not need to be trusted for the at-most-once conclusion because the host tests exercise every start outcome and assert the sent-command list. No product code, merge or push was performed by the reviewer.
