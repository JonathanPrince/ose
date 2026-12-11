# Bounded pipe design: EOF, backpressure and ABEND cleanup (OSE-204 phase 1)

- **Task:** OSE-204 (milestone M2), phase 1: design only, no code. Phase 2 (code and guest tests) starts only after an independent high review and the human's approval.
- **Scope:** ADR 0009 decision 1, PM-C, built on OSE-203's process table (ADR 0013). **Single-user lab only.** One TSO address space; every task of a pipe is a task of the shell's job step.
- **Inputs:** spec §3.1, §5; ADRs 0009, 0012, 0013; the OSE-203 design note `docs/research/2026-12-07-process-prototype-design.md` (cited as "OSE-203 §n"); OSE-201 EXP-003 and OSE-202 EXP-004 findings; `src/process/`, `src/libose/`, `src/cmds/oseenv.*`.
- **Pins:** libc370 `fcde4e88`, maclib370 `e85286a7`, Hercules `ee86c4de`. IBM GC28-0683-3 (*Supervisor Services and Macro Instructions*), the copy cached as `artifacts/cache/ibm-docs/GC28-0683-3_OS_VS2_MVS_Supervisor_Services_and_Macros_Rel_3.7_Sep83.pdf` and its extracted `.txt`; cited by the extracted text's line ("txt:n").
- **Labels:** **documented** (a pinned source or manual says it), **observed** (an OSE run measured it), **hypothesis** (neither; the phase 2 test that settles it is named).

## Summary of the design

1. **One object per pipe**, in the address space's shared storage: a header and a 4096-byte ring. Exactly **one reader end and one writer end**; there is no `dup` and no `fork`, so neither end can be held twice.
2. **Serialization by compare-and-swap and WAIT/POST**, no ENQ and no lock in the pipe protocol (each libose `atexit` registration attempt takes a transient libc370 ENQ, §4): the writer alone advances the write counter, the reader alone the read counter, each with `CS` (libc370 `__cas`). Each side waits on its own ECB, and only its peer posts it. No authorized code, nothing outside the address space.
3. **Semantics:** `read` blocks while the pipe is empty and a writer is open, and returns 0 (EOF) after the last byte once the writer end is closed. `write` blocks while the ring is full, and fails with `EPIPE` once the reader end is closed. `close` marks the end closed and wakes the peer.
4. **Cleanup on every end of a child, in three layers** (§4):
   - libose's terminator closes every pipe end in the child's own table at `exit` or return from `main`, the ends of its own `pipe()`s included.
   - OSE-203's thread function closes the inherited ends after the module returns or its ABEND is caught by `try()`, inside a second `try()`, and records the result in the slot.
   - The shell, at the reap, closes every inherited end still open and, after a failed `pr_thread` cleanup, wakes the peer of every inherited end even if it is already closed. At the forced end (S13E) it closes the ends after DETACH RC 0.
   The shell frees a pipe once both ends are closed and every child that held an end is reaped.
5. **Children reach their pipes** through a third word of the parameter list OSE-203 already builds: a descriptor map for fds 0–2. libose's `read`, `write` and `close` serve those fds from the map, and `pipe()` leaves the ENOSYS stub list for in-program pipes.
6. **Shell side (prototype):** no pipeline syntax (M4). A test-build built-in connects two children through one pipe; `ose_spawn` takes a pipe end in `fds[]`.

## 1. The pipe object

| Field | Size | Written by | Meaning |
|---|---|---|---|
| `eye` | 8 | creator | `"OSEPIPE1"`; every copy of the code checks it and refuses (`EBADF`) otherwise |
| `size` | 4 | creator | ring bytes, `OSE_PIPE_SIZE` 4096 (a power of 2) |
| `wpos` | 4 | writer (CS) | bytes ever written, mod 2^32 |
| `rpos` | 4 | reader (CS) | bytes ever read, mod 2^32 |
| `flags` | 4 | either (CS) | `WCLOSED`, `RCLOSED`, `FORCED`, `WDONE`, `RDONE` (§4, R204-10) |
| `recb` | 4 | reader waits, writer posts | data arrived or writer closed |
| `wecb` | 4 | writer waits, reader posts | room made or reader closed |
| `rwaits`, `wwaits` | 4+4 | the waiting side | WAITs issued (backpressure evidence) |
| `rpid`, `wpid` | 4+4 | creator (shell) | pid of the child holding each end, 0 for none or for a `pipe()` of a child (diagnostics, `_pstatus`) |
| `ring` | 4096 | writer | data |

The header is 8 + 10 × 4 = **48 bytes**, all fullwords on fullword boundaries; the object is **4144 bytes**. Phase 2 pins the layout with a host test (`offsetof(ring) == 48`, `sizeof == 4144`) and a compile-time check in the cc370 build (a negative array size if either differs).

- **Bytes in the pipe** = `wpos − rpos` (unsigned arithmetic), 0 to `size`. The writer copies into the ring first and only then publishes with `CS` on `wpos`; the reader copies out and then publishes `rpos`. A task stopped between copy and publish (ABEND, DETACH) has published nothing, so the peer never sees a half-written chunk or loses an unread one.
- **Why CS and not plain stores** (documented): CS is the S/370 serializing update (libc370 `src/s370/@@cas.c`, `include/s370/atomic.h`), and the guest runs two processors (OSE-201 EXP-006, `HHC00811I`). Each counter has a single writer, so `CS` never fails on it; it is used for its serialization. `flags` has two writers and is updated by a `__cas` retry loop.
- **Size and limit:** 4096 data bytes plus the 48-byte header above, one object of 4144 bytes per pipe (approved, card "Human decision"). **Shell limit:** 4 pipes (8 process slots, two ends each). POSIX `PIPE_BUF` is 512 and writes of at most 512 bytes are atomic (trivially, with one writer).
- **Storage:** a shell pipe is allocated by the shell, like the process slots (OSE-203 §3 "Per-child storage": the shell's subpool 0, shared with every child by `SZERO=YES`, OSE-203 §5). A pipe made by `pipe()` inside a child is allocated in the child's own heap. No CSA, no storage outside the address space.
- **No isolation** (observed, EXP-003 H-3b): any child can overwrite any pipe. Accepted, single-user lab, as for the process table (OSE-203 §5).

## 2. Waiting and waking

**The facts (documented):**
- An ECB has a wait bit (bit 0) and a post bit (bit 1). `WAIT` sets bit 0; `POST` clears it, sets bit 1 and wakes the waiter. Bits 0 and 1 must be zero before a reused ECB is waited on or posted. **"Only one WAIT macro instruction can refer to an event control block at a time"** (GC28-0683-3 txt:2241-2256; POST txt:8324-8333).
- POST of an ECB nobody waits on simply marks it posted, and a later WAIT on it returns at once (txt:2241-2249).

**Protocol** (the reader; the writer is symmetric with `wecb`, "room" and `RCLOSED`):

```
read(p, buf, n):
  loop:
    avail = p->wpos - p->rpos
    if avail > 0: copy min(avail, n) out of the ring; CS rpos += k; wake(p->wecb); return k
    if p->flags & WCLOSED: return 0                         /* EOF */
    p->recb = 0                    /* only the reader clears or waits on recb */
    re-check avail and WCLOSED     /* a POST before the clear is not lost: re-check */
    if still empty and open: p->rwaits++; WAIT ECB=p->recb
```

- **No lost wake-up:** the reader clears its ECB and then re-checks. A writer that published before the clear is seen by the re-check; one that publishes after the clear posts an ECB that is then either waited on (woken) or already posted (the WAIT returns at once).
- **One waiter per ECB:** only the reader WAITs on `recb` and only the writer on `wecb`. Ends cannot be duplicated (no `dup`, no `fork`; `ose_spawn` consumes an end it passes, §5), so the "one WAIT at a time" rule holds by construction.
- **`wake(ecb)`:** `CS` the ECB from 0 to X'40000000' (posted, no waiter) and return; if the ECB has the wait bit set, issue `POST`. If it is already posted, do nothing. This keeps the SVC off the path when the peer is not waiting.
- **Blocking, not spinning** (acceptance 2): a full ring sends the writer to `WAIT` on `wecb`, counted in `wwaits`. The guest test shows `wwaits` > 0, and the address space's CPU time (`ASCBEJST`, elapsed job step timing, pinned maclib370 `amodgen/IHAASCB.macro:82`) growing by less than a stated bound while the reader sleeps. No per-task CPU field was found in the pinned macros, so the address-space figure (shell and both children) is the bound; a spinning writer would use the whole sleep.
- **Write sizes:** a `write` of n bytes copies what fits, publishes it, wakes the reader, and blocks for room until all n are written; it returns n, or (once the reader end closes) the bytes already written if any, else −1 `EPIPE`. A `read` returns as soon as at least one byte is available (POSIX).

## 3. Descriptor semantics

| Call | Result |
|---|---|
| `pipe(fds)` (libose, any program) | `fds[0]` read end, `fds[1]` write end, numbers from libose's table (`OSE_FD_FIRST` and up); `EMFILE` if full, `ENOMEM` if the object cannot be allocated. In one task only: a read that would block with the writer open in the same task waits forever, as on POSIX. |
| `read(fd, …)` on a read end | above; `EBADF` on a write end |
| `write(fd, …)` on a write end | above; `EPIPE` once the reader end is closed (no `SIGPIPE`: non-goal) |
| `close(fd)` | sets `WCLOSED` or `RCLOSED` with CS, wakes the peer; idempotent on the object (the flag is already set); the descriptor becomes free |
| `isatty`, `lseek`, `fstat` on a pipe end | `isatty` 0 `ENOTTY`; `lseek` `ESPIPE`; `fstat` `S_IFIFO`, size = bytes in the pipe |
| `dup`, `dup2` | stay ENOSYS (non-goal) |

- **EOF** = writer closed and nothing left. **EPIPE** = reader closed, checked before every copy and after every wake-up.
- **Freeing:** a `pipe()` object of a child is freed by that child's libose when both of its ends are closed, explicitly or by libose's terminator at the child's end (§4). A shell pipe is freed only by the shell (§4).

## 4. Ends of a child, ABEND and cleanup

### Who closes a child's ends
Every close is idempotent on the object: it sets `WCLOSED` or `RCLOSED` with CS only if not yet set, and only the call that set it wakes the peer. So the layers below may overlap without harm.

**Completed closes (review R204-10).** A close is two steps: the closed flag, then the peer's wake. After the wake the closer sets the end's **DONE** bit (`WDONE` X'08', `RDONE` X'10', in `flags`). An end that is closed without its DONE bit is a close interrupted between the two steps, for example by an ABEND inside the program's own `close()`. `osp_finish` completes it: it wakes the peer and sets DONE, and does nothing for an end that is open or already DONE. Every later layer uses it, so an interrupted close is never mistaken for a completed one.
- **The child's own `close`** (libose), at any time.
- **libose's terminator** (reviews R204-4, R204-6). At `exit(n)` or return from `main` it closes every pipe end in the table: the inherited fds 0–2 and the ends of the child's own `pipe()`s. A `pipe()` object whose both ends are then closed is freed. A child's own pipe has both ends in that one task (children cannot spawn), so no other task waits on it.
  - **Registration:** libose calls `atexit` once, before the first pipe end enters its table: before it takes the inherited ends from the descriptor map, and before `pipe()` allocates anything. The "registered" latch is set **only when `atexit` returned 0**.
  - **If registration fails** (nonzero return), nothing has been allocated or entered:
    - `pipe()` fails with `ENOMEM`;
    - the inherited ends are not taken, so fds 0–2 stay `EBADF` in libose, the latch stays clear, and the next pipe use retries;
    - `pr_thread`'s close and the reap fallback still close the inherited ends, so the peer is not stranded.
    (`osefs.c:92-95` sets its latch whatever `atexit` returns; the pipe code does not copy that, and the UFSD latch is left as it is, outside this card.)
  - **The transient ENQ:** pinned libc370 `atexit` takes `lock(&grt->grtexit, 0)` and releases it with `unlock` (`src/stdlib/atexit.c:14, 21`). `lock` is an ENQ (`src/mvs/lock/@@lk.c:12-22`; QNAME `CLIBLOCK`, scope STEP, `tests/experiments/exp4/exp4c.c:7`), on a resource name derived from the child's own `grtexit`. So **one ENQ/DEQ pair per registration attempt**, whether `atexit` succeeds or fails. Normally that is one successful attempt per child; a failed attempt leaves the latch clear, so the next pipe use retries and takes another pair (review R204-9). None is held afterwards: the pair is released by `unlock` before `atexit` returns. Exit processing takes no lock: `src/mvs/crt/@@exit.c` and `src/stdlib/@exit.c` contain no `lock` call.
- **OSE-203's thread function** (`pr_thread`, the shell's code running on the child's task, OSE-203 §1), after `try()` returns, whatever the module did: return, `exit(n)`, or an ABEND caught by `try()` (U0042 and S0C4 are caught, OSE-203 phase 2 findings).
  - It closes every pipe end in the slot's descriptor map; after a normal end the terminator has usually closed them already. For each end it sets the flag if not yet set and then calls `osp_finish`, so an end the module's `close()` left closed without DONE (R204-10) has its peer woken here, on the child's own task. This is POSIX "a process's descriptors close when it ends", and it runs **before** the task ends, so the peer wakes without the shell.
  - It runs inside its own `try()`, so an ABEND there is caught and cannot reach the accepted outside-`try()` case (OSE-203 card, human decision, option a).
  - **It records the result in the slot** (review R204-1): `pclose` 1 when every inherited end was closed, 0 when its `try()` caught an ABEND, with the completion code in `pclose_code`. The slot's own storage is the shell's (OSE-203 §3), so the record survives the task.
- **The shell at every reap** (reviews R204-1, R204-5, the fallback). After DETACH and before freeing anything:
  - **`pclose` 1 and the end DONE:** `pr_thread` closed every inherited end and woke each peer. The reap closes any end still open, which is a no-op here, and does nothing else.
  - **`pclose` 0** (`pr_thread`'s cleanup ABENDed or never ran), **or an end without its DONE bit** (R204-10): for every inherited end in the slot's map, the reap closes it if still open, and **then wakes its peer whether or not the end was already closed**, and sets DONE.
    - This covers a failure after the closed flag was set but before the wake: the flag is already set, so the close does nothing, but the wake still happens.
    - A spurious wake is harmless: the protocol of §2 re-checks after every wake-up, so the peer finds data, EOF, `EPIPE` or nothing and waits again.
    - The wake is `wake()` of §2: CS from 0 to posted, `POST` only if the wait bit is set, nothing if already posted.
  - **Only a live peer is woken** (R204-10). The reap wakes the peer only if the peer end is held by a child whose slot is RUNNING and whose task's end ECB is not yet posted. Nobody else can wait on the ECB: the shell never waits on a pipe, and an end the shell holds or that was already reaped has no waiter. A child that has ended may have ended inside WAIT, not only by `ose_end_all`'s DETACH but also by an asynchronous ABEND (a time limit, a cancel), and its ECB then still holds the wait bit; H-P1 shows that a `POST` of such an ECB ABENDs S202. So an ended peer is never posted.
  - **The reap's `POST` runs inside `try()`**, so a peer that ends between the check and the `POST` costs a caught S202, counted in `_pstatus` `RPA=`, not the shell. `pr_thread`'s wakes already run inside its second `try()`, and the program's own wakes inside the module's.
  - The reap counts failed cleanups (`_pstatus` `PCF=`).
  - **The seams** of a failed `pr_thread` cleanup for one end are: before the flag is set, after the flag is set and before the wake, and after the wake. The reap's close-then-wake covers all three. Phase 2 tests the first two for both ends (§8).
  - **The seam inside the program's own `close()`** (R204-10): an ABEND after the flag and before the wake leaves the end closed without DONE; `pr_thread`'s `osp_finish` completes it (`pclose` stays 1), and if that cleanup fails too, the reap does. Tested for both ends (§8).
- **The shell at the forced end**, for a child it ended (S13E: second `exit`, recovery, fatal end; OSE-203 §4), after DETACH returns 0 (review R203-13): it sets the child's ends closed. It wakes no task: `ose_end_all` ends **every** child, so no live peer is left to wake (§4, "Stale waiter").
- **What bounds the wait after a failed cleanup:** the peer waits until the shell reaps the failed child. The `_pipe` built-in (§5) therefore reaps its two children **as each ends** (`ose_waitpid(-1)` in a loop until both are reaped), so the fallback runs as soon as the failed child's task has ended. A `wait` with no pid does the same. A pipe child in the background, with the shell at its prompt, is not offered by the prototype (`_pipe` is a foreground built-in), so no case leaves the fallback waiting for a reap that is not coming.
- **Module returned with its own subtasks still attached (SA03):** the module returned, so `pr_thread` closed the ends before the task ended.
- **ABEND outside `try()`** in `pr_thread` (test hook 2 only) ends the shell by the accepted deviation; its pipes go with the session.

### What the peer sees (acceptance 4)
| Event | The peer |
|---|---|
| Writer returns, exits, or ABENDs (caught) | Reader reads the bytes published before the end, then 0 (EOF). The ABEND is visible in the writer's wait status (OSE-203 §5), not in the data. |
| Reader returns, exits, or ABENDs (caught) | Writer's pending and later writes fail with `EPIPE` (or return the count already written). |
| Shell ends both (S13E) | Both are DETACHed; nothing is woken. |

### Stale waiter (H-P1, observed in phase 2)
- If a task is DETACHed while it WAITs on its ECB, the ECB keeps its wait bit. The manual does not say what a later `POST` of that ECB does (POST txt:8324-8333 only describes the bits). **Hypothesis H-P1:** such a POST ABENDs the poster.
- **The design never needs that POST:** only `ose_end_all` DETACHes a live child, and it ends every child. Before its first DETACH it sets `FORCED` on every shell pipe with CS. `wake()` checks `FORCED` and does not post. The remaining window (a peer that passed the check just before `FORCED` was set and posts after its peer's DETACH) is inside the module's `try()` or `pr_thread`'s second `try()`, so an ABEND there is caught, and the task is DETACHed next anyway.
- **Phase 2 test H-P1** (test build only, once): a reader waiting, the shell's `_endall`, and a writer hook that posts the stale ECB after `FORCED` would have been checked. It records what POST does, so that the comment above stops being a hypothesis.
- **Observed (phase 2, runs `20261211T120953Z-1255`, `20261211T121725Z-628`, `20261211T124022Z-1947` and `20261211T125421Z-1940`, the same each time; run `20261211T122352Z-83` did not reach it):** the reader's ECB at `809BDC68` held the wait bit; after the DETACH it was unchanged and the pipe's flags were `6` (RCLOSED|FORCED). The shell's `POST` of it then ended in **ABEND S202**, caught by `try()` (`TRY=202000`); the shell stayed alive and closed the pipe (`LIVE=0`). H-P1 holds: such a POST ABENDs the poster. Evidence: `artifacts/evidence/ose-204/guest/runs/20261211T125421Z-1940/`.

### Storage and resources afterwards
- **ENQs** (review R204-6):
  - The pipe protocol takes none. A source rule test checks that `src/ipc/` and libose's pipe code issue no `ENQ` and call no libc370 `lock()` **directly**.
  - The only ENQ on a pipe path is libc370's, inside `atexit`: an ENQ/DEQ pair per registration attempt, normally one per child (§4, "libose's terminator"). It is released by its own `unlock`, and in any case by MVS at the child's end (EXP-004: ENQs no longer held after every end tested).
  - **Guest check (the EXP-004 oracle):** EXP-004's parent called `testlock()` on the child's lock resource from another task: 4 while the child held it, 0 once it was released (`tests/experiments/exp4/exp4d.c:27, 67`; `analyze.py:32`).
    - The same here. Each pipe child prints the address of its `grtexit`, from which libc370 derives the resource name (`@@lk.c:20`).
    - The test-build shell then calls `testlock()` on that address twice: while the child runs after its first pipe use, and after the reap. Both must read 0, for the normal, ABEND and failed-cleanup cases.
- **Pipe storage:** freed by the shell at the reap that leaves no slot holding an end and both ends closed. `_pstatus` reports live pipes and bytes; the guest test checks that both return to 0 after every case.
- **Shell pipes** are the shell's storage, freed by the shell at the reap whatever the child's end, so they add nothing to a child's residue.
- **A child's own `pipe()` after a caught ABEND** (review R204-4): `try()` returns into `pr_thread`, the module's runtime is abandoned, and libose's terminator does not run. The object (4144 bytes) stays in the child's heap.
  - That heap is the storage EXP-004 found unreleased after an abnormal end: 24–280 KiB of subpool 0 residue per end, measured without pipes (OSE-203 §5).
  - **The design does not claim that the object adds nothing.** Phase 2 measures the residue of one caught ABEND with and without an open `pipe()` (OSE-203's `FREEK` probe) and reports the difference.
  - **Measured (phase 2, run `20261211T125421Z-1940`):** 0 KiB with the `pipe()` open and 0 KiB without (largest free block 6504 KiB both times; total free 8 KiB lower after the first ABEND, unchanged after the second). Every caught-ABEND case with shell pipes also left 0 KiB. The forced end of two blocked children (`_endall`, S13E) lowered the total free subpool 0 by 524 KiB and the largest block by 872 KiB, within EXP-004's 280 KiB per abnormal end.
  - Nothing can reclaim it without freeing the abandoned runtime's storage, which OSE-203 leaves to H-R1 (`SZERO=NO`, deferred).
- **After a normal end** (return or `exit`), the terminator frees the object. EXP-004 also found no subpool 0 residue after a clean return. The guest test checks both with a child that returns, and one that calls `exit(3)`, with a `pipe()` still open.

## 5. How a child gets its descriptors

- OSE-203's parameter list has two words: `A(PARM)`, `A(environment block)+X'80'` (`src/cmds/oseenv.h`, `prspawn.c:360-361`). **Proposed:** a third word, `A(descriptor map)+X'80'`, with word 2 losing its X'80'. libc370 keeps every word up to the X'80' one in `grt->grtptrs` (`oseenv.h:6-9`), and `ose_envblock` reads word 2 by index (`src/cmds/oseenv.c:20-26`), so existing commands are unaffected. A program that never looks at word 3 behaves as today. Host test: the env import with a three-word list.
- **Map format:** eye `"OSEFDM01"`, then 3 entries `{kind, A(pipe)}`, kind `TERM` (the terminal, as today), `PIPE_R`, `PIPE_W`. Built into the slot's own storage before the ATTACH and not written again until reap (OSE-203 R203-5 rule).
- **libose:** on first use, reads word 3 (by count, checking the eye) and enters pipe ends for fds 0–2. `read(0)`, `write(1)`, `close(0)` then reach the pipe. A `TERM` fd stays `EBADF` in libose (as today: fds 0–2 are not the layer's), and libc370's stdio (`printf`, `fgets`) still goes to the terminal: **there is no bridge to `FILE` streams** (unchanged non-goal, `docs/compatibility.md`). Pipe programs use `read`/`write`.
- **Shell API** (`src/ipc/`, shell-internal): `ose_pipe_new(&rd, &wr)` returns two handles; `ose_spawn(…, fds)` accepts a handle in `fds[0]` (read end) or `fds[1]` (write end), else `ENOTSUP` as today (OSE-203 §3). A successful spawn **consumes** the handle (the shell's end passes to the child and the shell may not use it again; `EBADF` on reuse). On a failed spawn the shell keeps the handle and closes it, which wakes a peer already running (`EPIPE` or EOF).
- **Test-build built-in** `_pipe "W args" "R args"`: makes one pipe, spawns W with `fds = {TERM, wr, TERM}` and R with `{rd, TERM, TERM}` (R first, so a refused R leaves no writer), prints `[pidW] [pidR]`, then reaps both **as each ends** (`ose_waitpid(-1)` until both are reaped; §4, the reap fallback) and prints each status. It is a foreground built-in: attention is absorbed as for `wait` (OSE-203 §3). Pipeline syntax stays M4.

## 6. Authorization (unchanged rule)

- Pipe code runs in children (unauthorized) and in the shell **outside** its SVC 244 windows. OSE-203's rule stands: no window while any child exists (ADR 0013). A shell pipe exists only while a child holding an end is unreaped, so **no pipe is used, created or freed inside a window**.
- No authorized code, no SVC or APF change, no storage or serialization outside the address space: **no escalation trigger** of the card applies. libose's pipe path never opens a UFSD session (`osefs.c` `session()` is not reached), so an unauthorized child can use it.

## 7. Reuse check (ADR 0012)
- **R0, OSE:** OSE-203's process table, parameter list and `pr_thread` (extended), libose's descriptor table (extended with a kind and a pipe pointer).
- **R0, pinned platform:** libc370 `fcde4e88` `__cas` (`src/s370/@@cas.c`), `ecb_post`/`cthread_post` (`src/mvs/ecb/@@ecbpst.c`, plain `POST`), `cthread_wait` (`src/mvs/thread/@@ctwait.c`, `WAIT` then a CS clear). **Selected:** `__cas` and the `POST`/`WAIT` macros (maclib370 `POST.macro`, `WAIT.macro`). `cthread_wait`'s clear-after-wait is not the protocol of §2 (it clears after waking, which is right only for a single event); OSE issues `WAIT` directly. libc370 `lock()` is an ENQ (EXP-004) and is not used by the pipe protocol; libose's `atexit` registration uses it indirectly, once per registration attempt (§4, reviews R204-6, R204-9).
- **R0, MVP packages in the lock:** none provides an in-address-space pipe (by name and description). Not selected.
- **R1, the mvslovers organisation** (`https://github.com/orgs/mvslovers/repositories` and `https://github.com/orgs/mvslovers/repositories?page=2`, 58 repositories, read 2026-12-11): no repository is described as a pipe, ring-buffer, queue or inter-task IPC library. Two are near:
  - `rohr370`, "a pipeline processor for MVS 3.8j modelled on CMS Pipelines (concept stage)": a stage-pipeline program, not an inter-task byte pipe, and at concept stage. Deferred.
  - `mqtt370`, an MQTT client and broker: a network protocol. Not relevant.
- **R2/R3, public portable rings** (full evaluation; read at each project's default branch on 2026-12-11). **Not pinned: rejected at desk review**, from primary source, which ADR 0012 item 3 allows. Exact files read:
  - PortAudio: `https://raw.githubusercontent.com/PortAudio/portaudio/master/src/common/pa_ringbuffer.c`, `https://raw.githubusercontent.com/PortAudio/portaudio/master/src/common/pa_memorybarrier.h` (repository `https://github.com/PortAudio/portaudio`).
  - Concurrency Kit: `https://raw.githubusercontent.com/concurrencykit/ck/master/include/ck_ring.h`, `https://raw.githubusercontent.com/concurrencykit/ck/master/include/ck_pr.h`, `https://raw.githubusercontent.com/concurrencykit/ck/master/LICENSE`, `https://raw.githubusercontent.com/concurrencykit/ck/master/src/ck_hp.c`, and the directory `https://github.com/concurrencykit/ck/tree/master/include/gcc`.
  - JACK2: `https://raw.githubusercontent.com/jackaudio/jack2/develop/common/ringbuffer.c` (repository `https://github.com/jackaudio/jack2`).
  - Linux: `https://raw.githubusercontent.com/torvalds/linux/master/include/linux/kfifo.h` (repository `https://github.com/torvalds/linux`).
  - FreeRTOS: `https://raw.githubusercontent.com/FreeRTOS/FreeRTOS-Kernel/main/stream_buffer.c` (repository `https://github.com/FreeRTOS/FreeRTOS-Kernel`).
  - **PortAudio `pa_ringbuffer.c`** (MIT-style header, "Permission is hereby granted, free of charge"): the closest fit.
    - It is a single-reader single-writer ring with a power-of-2 size.
    - Its barriers come from `pa_memorybarrier.h`, which has branches only for Apple, GCC ≥ 4.1 builtins, older GCC on PowerPC/x86, and MSVC/Borland. Any other compiler gets `#error Memory barriers are not defined on this system`, unless `ALLOW_SMP_DANGERS` makes the barriers empty, which is unsafe on the guest's two processors.
    - Its exported names (`PaUtil_GetRingBufferReadAvailable`, `PaUtil_GetRingBufferWriteRegions`, …) are not unique in their first 8 characters (ADR 0012 item 4).
    - It has no blocking, close, EOF or EPIPE.
    - **Rejected:** using it would be an R3 patch of its barrier header and its names, to reuse the index arithmetic only. The wait, wake, close and cleanup protocol, which is the substance of this card, stays OSE glue either way.
  - **Concurrency Kit `ck_ring.h`** (BSD-2-Clause-style, `LICENSE`; `src/ck_hp.c` carries an additional Apache-2.0 notice).
    - It has SPSC variants, and its MP paths spin (`ck_pr_stall`).
    - `ck_pr.h` ports exist for aarch64, arm, ppc, ppc64, riscv64, s390x, sparcv9, x86 and x86_64. There is no S/370 port.
    - A non-GCC compiler gets `#error Your platform is unsupported`, and a memory model (`CK_MD_TSO`/`PSO`/`RMO`) must be defined.
    - **Rejected:** an R3 port of `ck_pr` to S/370 would be larger than the whole OSE ring.
  - **JACK2 `common/ringbuffer.c`:** LGPL-2.1-or-later, copyleft, so the human would have to decide (ADR 0012 item 6). On a compiler that is neither GCC nor MSVC its fences are **silently empty**. No blocking. **Rejected:** copyleft for a few dozen lines, and unsafe as is on the target.
  - **Linux `include/linux/kfifo.h`:** `SPDX-License-Identifier: GPL-2.0-or-later`. It includes kernel headers (`linux/spinlock.h`, `asm/barrier.h`, …) and uses `smp_wmb()`. **Rejected:** copyleft and kernel-bound.
  - **FreeRTOS `stream_buffer.c`:** MIT. It requires the FreeRTOS kernel (`task.h`; `#error` unless `configUSE_TASK_NOTIFICATIONS`), and blocks through task notifications. **Rejected:** kernel-bound; its blocking is exactly the part OSE must build on WAIT/POST.
  - **Evidence and decision:** the files read and the facts above are recorded in the register (`docs/research/reuse-candidates.md`, "Bounded pipe ring"). No candidate survived desk review, so there is no compile probe.
  - **R4, new OSE code, selected:** a small single-producer single-consumer ring on libc370 `__cas` (R0). Every candidate's useful part is the index arithmetic. Its barrier layer is the part that does not fit the target, and its blocking layer, if any, belongs to another kernel.

## 8. Phase 2 (only after review and the human's approval)

**Code:** `src/ipc/osepipe.{h,c}` (pure C ring and state machine with injected `wait`/`wake`, host-tested), `src/ipc/osepipew.c` (MVS `WAIT`/`POST`/CS), libose descriptor kinds and `pipe()`, `src/process/` (descriptor map word, `pr_thread` close and its `pclose` record, the reap fallback close, forced close, `FORCED`, free at reap, `_pstatus` pipe counts and `PCF=`), libose's terminator, the shell's test-build `_pipe`.

**Host tests:** the object layout (48-byte header, 4144 bytes); ring arithmetic across the 2^32 wrap; EOF only after the last byte; `EPIPE` before and after a partial write; close idempotent, and only the setting call wakes; the reap with `pclose` 1 closes only ends still open, and with `pclose` 0 closes and then wakes every inherited end's peer, also for an end already closed; a spurious wake is absorbed by the re-check; libose's terminator registration: a failing `atexit` stub makes `pipe()` return `ENOMEM` with nothing allocated, leaves the latch clear, and a later call retries; wake-up protocol with a stub that interleaves the peer between check, clear and re-check; map parse (eye, count, kinds); env import unaffected by a third word.

**Guest tests** (`tests/guest/ipc/`, lease; two test modules PIPEW and PIPER, linked with libose, compiled with the pinned toolchain):

| Card acceptance | Test |
|---|---|
| 1 | PIPEW writes 64 KiB (16× the ring) of a seeded pattern and prints its sha256; PIPER prints the sha256 of what it read; equal. |
| 2 | PIPER sleeps 5 s first: PIPEW's `wwaits` > 0, and `ASCBEJST` grows by less than a stated bound over the sleep (§2). |
| 3 | EOF: PIPER reports read returning 0 exactly after 65536 bytes. EPIPE: PIPER reads 4 KiB and closes; PIPEW reports `EPIPE`. |
| 4 | PIPEW ABENDs U0204 after 20 KiB: PIPER gets EOF after the published bytes and ends. PIPER ABENDs: PIPEW gets `EPIPE`. A forced end (`_endall`) with both blocked. After each: live pipes 0 and pipe bytes 0 in `_pstatus`, and the shell's free private area (OSE-203's `FREEK` probe) back to its level before the case, apart from the documented abnormal-end residue (EXP-004). |
| 4, R204-1, R204-5 | Failed cleanup, four cases. A test hook makes `pr_thread`'s close ABEND (U3908) at one of two seams: **before** it sets the closed flag, or **after** setting it and before the wake. Each seam is tested for PIPEW (PIPER waiting for data) and for PIPER (PIPEW waiting for room). Required in each case: the slot records `pclose` 0 and U3908; `_pipe` reaps the failed child; the reap closes (first seam) or finds closed (second seam) the end and wakes the peer; PIPER gets EOF, or PIPEW `EPIPE`, and ends; `PCF=1`; live pipes 0. |
| 4, R204-6 | ENQ: the shell's `testlock()` on each pipe child's reported `grtexit` reads 0 while the child runs after its first pipe use, and after its reap, in the normal, ABEND and failed-cleanup cases (EXP-004 oracle, §4). |
| 4, R204-10 | ABEND inside libose's `close()` after the closed flag and before the wake (a test seam compiled only into PIPEW/PIPER, `-DOSE_PFD_SEAM`; U3909). PIPEW at 8000 bytes, with PIPER waiting for data: PIPER gets EOF after exactly those bytes (sha256 of the pattern prefix). PIPER after 4 KiB, with PIPEW waiting for room: PIPEW gets `EPIPE`. In both, the ABENDed child's `pclose` is 1 (`pr_thread` completed the close), `PCF` does not grow, live pipes 0, and no reap `POST` ABENDed in the session (`RPA=0`). |
| H-P1 | The stale-waiter POST, test build only, once (§4). Required (R204-12): the reader's ECB had the wait bit; after its DETACH it is unchanged with `RCLOSED` and `FORCED` set; the `POST` ended in S202 caught by `try()` (`TRY=202000`); the pipe was then closed and freed (`RC=0 LIVE=0`) and the shell still runs. |
| in-program | A child's own `pipe()`: write 4 KiB, read it back, EOF after closing the write end, `EPIPE` after closing the read end. |
| R204-4 | A child that returns, and one that calls `exit(3)`, each with a `pipe()` still open: the terminator closes and frees it, and `FREEK` and `TOTALK` after the reap are at least their values before the spawn (R204-11). A child that ABENDs (caught) with a `pipe()` open, against the same child without one: the residue difference is reported (§4). |
| 5 | M1 suite, OSE-203 process suite, host suite, `check_repo`, `git diff --check`. |

**Measurements for OSE-205:** bytes per pipe (object size, reported), throughput (STCK bracketing of the 64 KiB transfer; MiB/s), and the cleanup results above.

## Not settled here
- H-P1 is settled by phase 2: a POST of a DETACHed waiter's ECB ends in ABEND S202 (§4).
- The residue a child's own open `pipe()` adds to a caught ABEND measured 0 KiB in one phase 2 run (§4); one run is not a bound.
- The ring size (4096), the shell limit (4 pipes), the test-build `_pipe` built-in and EOF for a reader whose writer ABENDed were approved by the human on 2026-12-11 (card, "Human decision"). OSE-205's storage budget may still revisit the first two.
- Whether the shell itself should ever hold a pipe end for reading or writing (a built-in in a pipeline) is M4.
