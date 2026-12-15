# OSE-212 — Output redirection `>` and `>>` for shell built-ins
Status: BACKLOG (proposed 2026-12-15 at the human's request, scope "built-ins now"; phase 1 READY when the human releases it)
Milestone: post-M2 functionality track (ADR 0014 decision 1: "descriptor mappings, redirection and foreground pipelines"; single-user lab)
Dependencies: OSE-101/102/104 (shell, file layer, built-ins), OSE-209 (pipelines), OSE-211 (built-in/external `cat` routing): all MERGED; ADR 0009, 0012, 0013, 0014, 0015 (Accepted). Full redirection for external commands waits for M-5 (OSE-017) and is not this card.
Owner: —
Risk: high (changes authorized shell code: the redirect target is opened and written inside the SVC 244 window; UFSD truncation is on the G-15 path)
Model tier: high
Reviewer tier: high (independent; privileged-code review)
Budget: local-only
Branch: task/OSE-212-builtin-output-redirection
Guest resources: phase 1 none; phase 2 lease required (see tasks/README.md)
Baseline commit: —

## Why here
The human asked for `>` and `>>` (2026-12-15) and chose the scope **"built-ins now"** over buffered external output and over waiting for M-5. The reasons for that limit:
- An external command cannot open a UFSD file: libose's file layer needs the caller to be APF-authorized (`src/libose/osefs.c:9-13`), and the unauthorized client path is M-5 (OSE-017, BACKLOG). OSE-209 already lists "redirection to files (needs M-5 for child file access; a separate card)" as a non-goal.
- The shell cannot write a file on a running child's behalf: ADR 0013 decision 2 forbids any SVC 244 window while a child is not reaped.
- Built-ins already run in the shell's task and, for file built-ins, inside the window (`src/omvs/omvs.c:485-518`). Redirecting their output adds no new process or authorization path, only new code in the window.

## Goal and non-goals
Goal: `cmd ... > file` and `cmd ... >> file` for the shell's built-ins (`echo`, `pwd`, `ls`, `cat FILE`, `export`/`unset` listing if any, and the test hooks), in line mode and full screen. Two phases, each reviewed:
- **Phase 1 (design note, no code):**
  - **Append.** UFSD 1.5.2 has no append and no seek; every write open truncates, and `"a"` truncates too (`docs/research/2026-11-26-ufsd-audit.md:19, 130`, gap G-7). libose gives `ENOSYS` for `O_APPEND` (`src/libose/osemap.h:47-56`). Choose: (a) read the old content into bounded storage, then rewrite old + new (the old file is lost if the rewrite fails; size bound against the OSE-205 24-bit budget); (b) write to a temporary name and copy back (no rename in UFSD, so it is still a truncate-and-rewrite of the target); (c) implement `>` only and refuse `>>` with a clear message until UFSD can append (upstream change, the human's approval for outreach, OSE-005 route); (d) another way found in the UFSD source. State the failure window for each and its relation to G-15 (blocks handed out twice after a failed truncate, `docs/runbooks/ufsd-operator-rules.md`).
  - **Output versus diagnostics.** Every built-in writes both its output and its error messages through `cmd_out` (`src/omvs/omvscmd.c:67-77`), so today there is no fd 1/fd 2 split. Define per built-in which lines are standard output (go to the file) and which are diagnostics (stay on the terminal), as POSIX and z/OS UNIX do. Same for the shell's own messages (`say`).
  - **Bytes written.** `cmd_out` sends lines; the file gets each line followed by X'15' (CP037 newline, OSE-211 character model). `cat FILE > f2` must copy bytes exactly, including a last line without X'15' and binary content: decide whether `cat` uses a byte path instead of lines, and compare with `cp`.
  - **Authorization window.** `echo`, `pwd`, `export` and `unset` run outside the window today (`files` 0, `src/omvs/omvscmd.c:549-560`). With a redirect they must run inside it. Define the exact order: refuse while children exist (ADR 0013 decision 2), `auth_begin`, open the target, run the built-in, close, `auth_end`; an open failure runs nothing; an ABEND inside `try()` still closes the file and ends the window (`fs_fatal` rules, review R104-1). List the new code that runs authorized.
  - **Grammar.** Recognise `>` and `>>` outside quotes, with or without blanks (`>f`, `> f`); `'>'` and `">"` stay literal words. Decide: several redirections on one line (POSIX: each is performed in order); `2>`, `>&`, `>|`, `<` and digit-prefixed forms (refuse with status 2, or treat as words); a missing target; a target with `|` or `&`. Today `>` is an ordinary word and `echo a > f` prints `a > f` (`src/omvs/omvsargs.c`); record that change.
  - **External commands and pipelines.** A redirect on an external command, a pipeline stage or a background command is refused before anything starts, with status 2 and a message that names M-5. The routed `cat` (OSE-211 U2): `cat > f` and `cat - > f` would route to `/bin/cat`; decide whether they are refused or keep the built-in.
  - **POSIX and z/OS UNIX comparison** (human direction 2026-12-12): POSIX.1-2017 XCU 2.7.2 (`>`), 2.7.3 (`>>`), 2.8.1 (redirection errors); the IBM z/OS UNIX `sh` redirection page. Each divergence goes into `docs/compatibility.md`.
  - **Test plan:** host tests for the grammar, the window order and append; guest tests under a lease in line mode and full screen: `echo a > f`, `echo b >> f`, `pwd > f`, `ls > f`, `cat f1 > f2` byte-exact (sha256), a failed open (directory, missing parent), the refusals (external, pipeline, background, other operators), no SVC 244 window while a child exists, JSCBAUTH clear at the prompt, UFSD session count unchanged.
- **Phase 2 (only after review and the human's approval of the append choice and the authorized-code change):** shell grammar and built-in changes, host and guest tests, `docs/compatibility.md`.

Non-goals: redirection for external commands or pipeline stages (M-5); input redirection `<`, here-documents, `2>`, `>&`, noclobber; changing UFSD or libufs on this card (an upstream append is a separate decision); `;`, `&&`, `||`; changing ADR 0013 decision 2.

## Inputs and primary references
Spec §3.1, §3.3, §3.5, §7–8; ADR 0009 (authorization in the lab), 0012, 0013 decision 2, 0014 decision 1 and 6, 0015; `docs/research/2026-11-26-ufsd-audit.md` (G-7, G-15, U-7.6a); `docs/runbooks/ufsd-operator-rules.md`; `docs/compatibility.md` (shell command lines, built-ins); R0 code: `src/omvs/omvs.c` (`run_builtin`, `run_line`), `src/omvs/omvscmd.c` (`cmd_out`, `cp_one`, built-in table), `src/omvs/omvsargs.c` (`sh_split`, `sh_stages`), `src/libose/osefs.c`, `src/libose/osemap.c` (`ose_open_plan`); POSIX.1-2017 XCU 2.7; IBM z/OS UNIX System Services Command Reference, `sh` (redirection).

## Allowed files / interfaces
Phase 1: the design note under `docs/research/`, `docs/research/README.md`, `docs/research/reuse-candidates.md` (rows for this evaluation), `docs/status.md` (this card's row), this card, `tasks/usage.jsonl`. Phase 2: what the reviewed design names (expected: `src/omvs/omvs.c`, `src/omvs/omvscmd.c`, `src/omvs/omvsargs.c`, `src/omvs/omvs.h`, host tests under `tests/host/`, guest tests under `tests/guest/`, `docs/compatibility.md`). libose and UFSD only if the append choice needs them, and then with the human's approval. Nothing else without asking.

## Reuse check
Full evaluation required at phase 1 (ADR 0012 item 1: a shell parser change and authorized code).
- **R0:** `sh_stages`/`sh_split` quote scanning, `cp_one` (file write in the window), `cat_file`.
- **Candidates to look at:** the redirection parts of the mrsh parser (`docs/research/2026-12-13-foreground-pipelines-design.md:224-230`, MIT) and the dash lexer (rejected for word splitting in OSE-018/OSE-105, `docs/research/reuse-candidates.md:45`). Either one runs in the SVC 244 window if adopted (ADR 0012 item 5).
- R4 (new OSE code) only where no candidate has a better overall result; register rows in `docs/research/reuse-candidates.md`.

## Acceptance tests (commands and expected outcomes)
1. Phase 1 note independently reviewed; the human approves the append choice and the authorized-code change.
2. Host: grammar (operators, quotes, blanks, refusals), window order, append behaviour; `python -m unittest discover -s tests/host` RC 0.
3. Guest, under a lease, line mode and full screen: the cases in the phase 1 test plan, with sha256 oracles for file content; JSCBAUTH clear at every prompt; UFSD session count unchanged; no storage loss.
4. The OSE-101, 203, 204, 208, 209, 210, 211 and M1 guest suites still pass.
5. `python scripts/check_repo.py` RC 0; `git diff --check` clean; independent high review VERIFIED, including privileged-code review.

## Escalation triggers
- The append choice needs a UFSD or libufs change, or risks losing the old file on a failed rewrite.
- Any new code would run in the SVC 244 window beyond what the reviewed design lists, or the window would open while a child exists.
- The grammar change alters how existing command lines run beyond `>`/`>>` (for example a word that used to pass `>` to an external command).
- A truncate failure is observed on the guest (G-15 path).

## Handoff
### Proposal — 2026-12-15 (coordinator)
- **Changed files:** this card (new), `docs/status.md` (this card's row), `tasks/usage.jsonl`.
- **Sources read:** `src/omvs/omvs.c:485-518, 2160-2205`, `src/omvs/omvscmd.c:46-135, 299-320, 401-445, 549-560`, `src/omvs/omvsargs.c:40-130`, `src/libose/osefs.c:1-40`, `src/libose/osemap.h:44-56`, ADR 0013 decisions 1–4, ADR 0014, the OSE-209 card's non-goals, `docs/research/2026-11-26-ufsd-audit.md:19, 130, 149`.
- **Commands run:** `python scripts/check_repo.py`, `git diff --check` (results in the commit message).
- **Tests not run:** none applicable; documentation only, no guest.
- **Decisions for the human:** scope "built-ins now" (taken 2026-12-15); release phase 1 to READY; later, the append choice and the authorized-code change.
- **Next action:** the human releases phase 1, or changes the scope.
- **Usage/cost:** see `tasks/usage.jsonl`.

## Independent review and gate result
