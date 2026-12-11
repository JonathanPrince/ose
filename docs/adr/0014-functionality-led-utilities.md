# 0014 — Functionality-led utilities on the native shell
Status: Accepted (2026-12-11, project owner; merged as `8284359` at the human's instruction, without a separate independent review)
Date: 2026-12-11
Deciders: project owner (human)
Supersedes / superseded by: —

## Context (with evidence links and confidence)
- OSE now has a persistent native shell and filesystem (M1), and M2 is adding spawn, wait, exit and bounded pipes. The current milestone table nevertheless places the utility suite, redirection and pipelines together in M4. If interpreted as an implementation order, that defers most visible user value until after a long run of substrate and security work. (Documented: spec §§3.5 and 5; `docs/status.md`.)
- The native shell is already the reviewed integration point for the single-user lab. ADR 0009 selected a spawn-first process model and spec §3.5 rejects a premature fork-dependent shell port. Replacing it now would add a second process model and parser before the OSE interfaces are stable. (Documented: ADR 0009; spec §3.5.)
- ADR 0012 requires a full reuse evaluation for each non-trivial utility or shell parser. Its existing register defers public file utilities until an unauthorized external command can reach UFSD through M-5, and rejects a blanket POSIX-shell commitment while retaining individual utilities as candidates. (Documented: ADR 0012 and `docs/research/reuse-candidates.md`.)
- M2's bounded-pipe design does not by itself make a stream filter usable from the production shell. OSE-204 passes pipe ends on file descriptors 0 and 1 only through the test-build `_pipe` command. Otherwise libose returns `EBADF` for descriptors 0–2; the terminal still uses libc370 stdio/TGET/TPUT, not a libose terminal descriptor. Production pipeline syntax was explicitly left to M4 in the OSE-204 human decision. Therefore the first utility tranche is blocked on both a terminal-descriptor mapping and production foreground-pipeline syntax. (Documented: OSE-204 design/card and the current libose/shell interfaces; confidence high.)
- Small external utilities are useful vertical tests of the interfaces beneath them: descriptors, byte and text I/O, EBCDIC handling, exit status, process cleanup, pipes and later identity/permissions. A utility can expose an incomplete interface earlier than another mock or private test hook, while remaining independently packageable through the accepted MVP platform. (Engineering judgement; to be tested by the first utility tranche.)
- OSE remains a hobbyist, single-user lab until M3 demonstrates otherwise. Faster delivery of commands must not turn approximations into advertised semantics, enlarge the authorized window, or bypass the independent reviews already required for privileged and security-sensitive changes. (Documented: spec §§1, 3.4, 5 and 6.)

## Decision
1. **Keep the native spawn-first shell as the OSE shell through the 0.1 path.** Extend it only with the composition features needed to run external programs: stable argv/environment/status, descriptor mappings, redirection and foreground pipelines. Stateful operations such as `cd` and `exit`, and the minimum recovery commands needed when external loading is unavailable, remain built-ins. This decision makes no POSIX-shell conformance claim and does not preclude a later shell frontend. If accepted, this ADR explicitly supersedes the OSE-204 human decision that production pipeline syntax stays in M4, but only as to timing: a separately reviewed foreground-pipeline task may land before M4 after the descriptor prerequisites. OSE-204's pipe protocol, limits, tests and safety decisions are unchanged.

2. **Make independently packaged utilities the primary near-term functionality vehicle.** Prefer small programs with a narrow dependency surface over a monolithic userland. Each utility is selected under ADR 0012 and built as an MVP package or a clearly separable member of a small utility package. OSE does not make a blanket commitment to GNU, BusyBox, BSD, sbase, toybox or another userland.

3. **Deliver functionality in capability tranches instead of waiting for M4.** After M2, planning for each newly accepted substrate capability normally includes at least one user-visible consumer alongside the next substrate task. If no consumer is safe or useful yet, the task/status record names the blocking interface or gate. This is a planning check, not a numeric source-code quota and not permission to bypass a dependency.

   | Capability gate | Functionality that may be planned after it | Still excluded |
   |---|---|---|
   | M2 spawn/wait/exit plus bounded inherited byte streams | no stream filter is ready yet. Open separate enabling cards for (1) libose terminal descriptors, mapping fds 0–1 to TGET/TPUT when they are not pipes, and (2) production native-shell foreground-pipeline syntax. After both pass review, plan stream-only filters and process/status utilities on their own cards | arbitrary OSE path access by an external command; job control; multi-user claims |
   | M-5 trusted entry plus an independently reviewed unauthorized libose/UFSD client path | external `cat`, `cmp`, `wc`, `head`/`tail` and similar path-aware utilities, selected by evidence rather than by this illustrative list | running the utility inside the SVC 244 window; permission or isolation claims not yet proved by M3 |
   | Stable identity and permission interfaces from M3 | `id` and permission-aware utility behavior; negative cross-user tests | setuid, implicit root, or production-security claims |
   | Stable redirection, pipeline and text primitives | `grep`, `tr`, `uniq`, `sort` and more capable shell composition, subject to per-capability reuse evaluation | full job control, `fork`, asynchronous signals or untested POSIX claims |

   The table is a dependency boundary, not a promise that every named utility will be selected. A task card and ADR-0012 evaluation make each selection.

4. **Treat M4 as the integration and compatibility gate, not the first implementation point.** Every enabling interface, shell feature and utility uses its own task card; M2/M3 tasks and gates are dependencies and evidence sources, not containers whose scope is widened. Earlier cards use explicit `prototype`, `limited` or `supported` entries in `docs/compatibility.md`. M4 assembles the reviewed set into a coherent UNIX application environment, integrates and hardens redirection and foreground pipelines, documents the POSIX subset, and independently ports at least two non-trivial utilities as the specification already requires.

5. **Use a vertical acceptance contract for every utility.** Before a utility is called supported, its card must cover what applies from this list:
   - a pinned source/licence/reuse decision under ADR 0012, including patch and authorized-audit surface;
   - cc370 build, 8-character external-name and 24-bit storage limits;
   - actual guest execution through the native shell and batch path where applicable;
   - byte preservation, EBCDIC text/newline behavior and explicit handling of unsupported locale/encoding features;
   - success and failure status, empty/large input, short reads/writes and out-of-space or I/O failure where relevant;
   - normal exit, ABEND and resource-recovery evidence appropriate to the interfaces it consumes;
   - a compatibility-matrix entry that says `prototype`, `limited` or `supported` and links the test IDs.

   Unsupported behavior returns a documented error; it is not silently approximated to obtain a feature win.

6. **Keep utilities outside the trusted boundary.** No imported or new utility runs in the shell's SVC 244 window. A file utility waits for M-5 and the reviewed unauthorized client path rather than making authorized built-ins the permanent architecture. Existing M1 built-ins remain accepted bootstrap/recovery behavior; this ADR does not reopen them.

7. **Evaluate `mrsh` only as a later shell-frontend experiment.** Once descriptor mapping, redirection and foreground pipelines are stable, a separate full ADR-0012 evaluation may compile and exercise its parser/AST against an OSE executor. It is not selected by this ADR, does not block the utility tranches, and cannot replace the native shell unless its target fit, licence, memory, EBCDIC behavior and failure semantics pass independent review. BREXX integration and Bash remain outside the near-term plan.

8. **Plan the enabling sequence at the M2 gate.** OSE-205 records that stream-only utilities are blocked on the libose terminal-descriptor mapping and production foreground-pipeline syntax, identifies their required interface versions and proposes separate cards. Only after those cards pass their own gates does planning select stream-only utility cards. The project owner retains the decision to release every card to READY.

## Alternatives considered
- **Wait until M4 before implementing user-facing utilities.** Rejected as the default planning rule. It delays useful feedback on the very interfaces M2 and M3 create and makes long infrastructure sequences harder to validate as a coherent environment.
- **Port a complete shell or userland now.** Rejected for the 0.1 path. It imports fork, signal, terminal, locale and job-control assumptions that OSE deliberately does not yet implement, and it increases the adaptation and review surface before the execution model is stable.
- **Expand only the native shell's built-ins.** Rejected as the primary route. It keeps commands in the shell and, before M-5, in or adjacent to an authorized path; it also makes independent MVP packaging and process/interface validation weaker. A small recovery set remains justified.
- **Require a fixed ratio of feature work to substrate work.** Rejected. Some security or recovery changes must land without a visible feature, and a quota would reward superficial commands. The tranche rule instead requires a consumer or an explicit blocker.
- **Use BREXX as the main scripting/userland layer.** Deferred. It may remain an interoperable application, but it does not exercise or define the OSE UNIX-style process and descriptor interfaces that the roadmap is building.

## Consequences (incl. what would make us revisit)
- Users should see useful commands earlier, while each command provides a real consumer and regression suite for the underlying OSE API.
- There will be more small package and guest-test cards. That review cost is intentional: it limits the blast radius and makes source, licence, storage and semantic differences visible.
- Some early utilities will be deliberately stream-only or `limited`. Documentation must make the boundary obvious, and later support may broaden without changing command names only when compatibility tests protect existing behavior.
- M2 and M3 gates, M-5, guest leases, privileged-code escalation, independent security review and the human's merge/release ownership are unchanged. Functionality does not count as evidence for isolation or permissions.
- Revisit this decision if the native shell prevents a required composition feature despite stable OSE APIs; if a reviewed shell frontend is demonstrably smaller and safer; if per-utility packaging creates measured maintenance duplication; or if the first two tranches produce no useful feedback beyond existing interface tests.
