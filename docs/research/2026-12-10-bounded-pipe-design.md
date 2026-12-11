# Bounded pipe design: EOF, backpressure and ABEND cleanup (OSE-204 phase 1)

- **Task:** OSE-204 (milestone M2), phase 1: design only, no code. Phase 2 (code and guest tests) starts only after an independent high review and the human's approval.
- **Scope:** ADR 0009 decision 1, PM-C, built on OSE-203's process table (ADR 0013). **Single-user lab only.** One TSO address space; every task of a pipe is a task of the shell's job step.
- **Inputs:** spec §3.1, §5; ADRs 0009, 0012, 0013; the OSE-203 design note `docs/research/2026-12-07-process-prototype-design.md` (cited as "OSE-203 §n"); OSE-201 EXP-003 and OSE-202 EXP-004 findings; `src/process/`, `src/libose/`, `src/cmds/oseenv.*`.
- **Pins:** libc370 `fcde4e88`, maclib370 `e85286a7`, Hercules `ee86c4de`. IBM GC28-0683-3 (*Supervisor Services and Macro Instructions*), the copy cached as `artifacts/cache/ibm-docs/GC28-0683-3_…_Sep83.pdf` and its extracted `.txt`; cited by the extracted text's line ("txt:n").
- **Labels:** **documented** (a pinned source or manual says it), **observed** (an OSE run measured it), **hypothesis** (neither; the phase 2 test that settles it is named).

## Summary of the design

1. **One object per pipe**, in the address space's shared storage: a header and a 4096-byte ring. Exactly **one reader end and one writer end**; there is no `dup` and no `fork`, so neither end can be held twice.
2. **Serialization by compare-and-swap and WAIT/POST**, no ENQ and no lock: the writer alone advances the write counter, the reader alone the read counter, each with `CS` (libc370 `__cas`). Each side waits on its own ECB, and only its peer posts it. No authorized code, nothing outside the address space.
3. **Semantics:** `read` blocks while the pipe is empty and a writer is open, and returns 0 (EOF) after the last byte once the writer end is closed. `write` blocks while the ring is full, and fails with `EPIPE` once the reader end is closed. `close` marks the end closed and wakes the peer.
4. **Cleanup on every end of a child:** OSE-203's thread function closes the child's pipe ends **after the module returns or its ABEND is caught by `try()`**, inside a second `try()`. A child the shell ends (S13E) has its ends closed by the shell after DETACH RC 0. The shell frees a pipe once both ends are closed and every child that held an end is reaped.
5. **Children reach their pipes** through a third word of the parameter list OSE-203 already builds: a descriptor map for fds 0–2. libose's `read`, `write` and `close` serve those fds from the map, and `pipe()` leaves the ENOSYS stub list for in-program pipes.
6. **Shell side (prototype):** no pipeline syntax (M4). A test-build built-in connects two children through one pipe; `ose_spawn` takes a pipe end in `fds[]`.

## 1. The pipe object

| Field | Size | Written by | Meaning |
|---|---|---|---|
| `eye` | 8 | creator | `"OSEPIPE1"`; every copy of the code checks it and refuses (`EBADF`) otherwise |
| `size` | 4 | creator | ring bytes, `OSE_PIPE_SIZE` 4096 (a power of 2) |
| `wpos` | 4 | writer (CS) | bytes ever written, mod 2^32 |
| `rpos` | 4 | reader (CS) | bytes ever read, mod 2^32 |
| `flags` | 4 | either (CS) | `WCLOSED`, `RCLOSED`, `FORCED` (§4) |
| `recb` | 4 | reader waits, writer posts | data arrived or writer closed |
| `wecb` | 4 | writer waits, reader posts | room made or reader closed |
| `rwaits`, `wwaits` | 4+4 | the waiting side | WAITs issued (backpressure evidence) |
| `ring` | 4096 | writer | data |

- **Bytes in the pipe** = `wpos − rpos` (unsigned arithmetic), 0 to `size`. The writer copies into the ring first and only then publishes with `CS` on `wpos`; the reader copies out and then publishes `rpos`. A task stopped between copy and publish (ABEND, DETACH) has published nothing, so the peer never sees a half-written chunk or loses an unread one.
- **Why CS and not plain stores** (documented): CS is the S/370 serializing update (libc370 `src/s370/@@cas.c`, `include/s370/atomic.h`), and the guest runs two processors (OSE-201 EXP-006, `HHC00811I`). Each counter has a single writer, so `CS` never fails on it; it is used for its serialization. `flags` has two writers and is updated by a `__cas` retry loop.
- **Size and limit:** 4096 data bytes plus a 48-byte header, one object of 4144 bytes per pipe (proposed). **Shell limit:** 4 pipes (8 process slots, two ends each). POSIX `PIPE_BUF` is 512 and writes of at most 512 bytes are atomic (trivially, with one writer).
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
- **Freeing:** a `pipe()` object of a child is freed by that child's libose when both of its ends are closed. A shell pipe is freed only by the shell (§4).

## 4. Ends of a child, ABEND and cleanup

### Who closes a child's ends
- **The child's own `close`** (libose), at any time.
- **OSE-203's thread function** (`pr_thread`, the shell's code running on the child's task, OSE-203 §1) after `try()` returns, whatever the module did: return, `exit(n)`, or an ABEND caught by `try()` (U0042 and S0C4 are caught, OSE-203 phase 2 findings). It closes every pipe end in the slot's descriptor map. This is POSIX "a process's descriptors close when it ends", and it runs **before** the task ends, so the peer wakes without the shell. It runs inside its own `try()`, so an ABEND there is caught too and cannot reach the accepted outside-`try()` case (OSE-203 card, human decision, option a).
- **The shell**, for a child it ended (S13E: second `exit`, recovery, fatal end; OSE-203 §4), after DETACH returns 0 (review R203-13): it sets the child's ends closed. It wakes no task: `ose_end_all` ends **every** child, so no live peer is left to wake (§4, "Stale waiter").
- **Module returned with its own subtasks still attached (SA03):** the module returned, so `pr_thread` closed the ends before the task ended.
- **ABEND outside `try()`** in `pr_thread` (test hook 2 only) ends the shell by the accepted deviation; its pipes go with the session.

### What the peer sees (acceptance 4)
| Event | The peer |
|---|---|
| Writer returns, exits, or ABENDs (caught) | Reader reads the bytes published before the end, then 0 (EOF). The ABEND is visible in the writer's wait status (OSE-203 §5), not in the data. |
| Reader returns, exits, or ABENDs (caught) | Writer's pending and later writes fail with `EPIPE` (or return the count already written). |
| Shell ends both (S13E) | Both are DETACHed; nothing is woken. |

### Stale waiter (hypothesis H-P1, a phase 2 test)
- If a task is DETACHed while it WAITs on its ECB, the ECB keeps its wait bit. The manual does not say what a later `POST` of that ECB does (POST txt:8324-8333 only describes the bits). **Hypothesis H-P1:** such a POST ABENDs the poster.
- **The design never needs that POST:** only `ose_end_all` DETACHes a live child, and it ends every child. Before its first DETACH it sets `FORCED` on every shell pipe with CS. `wake()` checks `FORCED` and does not post. The remaining window (a peer that passed the check just before `FORCED` was set and posts after its peer's DETACH) is inside the module's `try()` or `pr_thread`'s second `try()`, so an ABEND there is caught, and the task is DETACHed next anyway.
- **Phase 2 test H-P1** (test build only, once): a reader waiting, the shell's `_endall`, and a writer hook that posts the stale ECB after `FORCED` would have been checked. It records what POST does, so that the comment above stops being a hypothesis.

### Storage and resources afterwards
- **No ENQ** is taken, so none can be left: acceptance 4's ENQ item holds by construction. The source rule test checks that `src/ipc/` issues no `ENQ` and calls no libc370 `lock()` (the ENQ EXP-004 probed with `testlock()`, `tests/experiments/exp4/analyze.py:32`).
- **Pipe storage:** freed by the shell at the reap that leaves no slot holding an end and both ends closed. `_pstatus` reports live pipes and bytes; the guest test checks that both return to 0 after every case.
- **Child heap after an abnormal end:** unchanged OSE-203 finding (24–280 KiB subpool 0 residue per abnormal end, EXP-004); pipes add nothing to it, because shell pipes are the shell's storage.

## 5. How a child gets its descriptors

- OSE-203's parameter list has two words: `A(PARM)`, `A(environment block)+X'80'` (`src/cmds/oseenv.h`, `prspawn.c:360-361`). **Proposed:** a third word, `A(descriptor map)+X'80'`, with word 2 losing its X'80'. libc370 keeps every word up to the X'80' one in `grt->grtptrs` (`oseenv.h:6-9`), and `ose_envblock` reads word 2 by index (`src/cmds/oseenv.c:20-26`), so existing commands are unaffected. A program that never looks at word 3 behaves as today. Host test: the env import with a three-word list.
- **Map format:** eye `"OSEFDM01"`, then 3 entries `{kind, A(pipe)}`, kind `TERM` (the terminal, as today), `PIPE_R`, `PIPE_W`. Built into the slot's own storage before the ATTACH and not written again until reap (OSE-203 R203-5 rule).
- **libose:** on first use, reads word 3 (by count, checking the eye) and enters pipe ends for fds 0–2. `read(0)`, `write(1)`, `close(0)` then reach the pipe. A `TERM` fd stays `EBADF` in libose (as today: fds 0–2 are not the layer's), and libc370's stdio (`printf`, `fgets`) still goes to the terminal: **there is no bridge to `FILE` streams** (unchanged non-goal, `docs/compatibility.md`). Pipe programs use `read`/`write`.
- **Shell API** (`src/ipc/`, shell-internal): `ose_pipe_new(&rd, &wr)` returns two handles; `ose_spawn(…, fds)` accepts a handle in `fds[0]` (read end) or `fds[1]` (write end), else `ENOTSUP` as today (OSE-203 §3). A successful spawn **consumes** the handle (the shell's end passes to the child and the shell may not use it again; `EBADF` on reuse). On a failed spawn the shell keeps the handle and closes it, which wakes a peer already running (`EPIPE` or EOF).
- **Test-build built-in** `_pipe "W args" "R args"`: makes one pipe, spawns W with `fds = {TERM, wr, TERM}` and R with `{rd, TERM, TERM}` (R first, so a refused R leaves no writer), prints `[pidW] [pidR]`. `wait` reaps them. Pipeline syntax stays M4.

## 6. Authorization (unchanged rule)

- Pipe code runs in children (unauthorized) and in the shell **outside** its SVC 244 windows. OSE-203's rule stands: no window while any child exists (ADR 0013). A shell pipe exists only while a child holding an end is unreaped, so **no pipe is used, created or freed inside a window**.
- No authorized code, no SVC or APF change, no storage or serialization outside the address space: **no escalation trigger** of the card applies. libose's pipe path never opens a UFSD session (`osefs.c` `session()` is not reached), so an unauthorized child can use it.

## 7. Reuse check (ADR 0012)
- **R0, OSE:** OSE-203's process table, parameter list and `pr_thread` (extended), libose's descriptor table (extended with a kind and a pipe pointer).
- **R0, pinned platform:** libc370 `fcde4e88` `__cas` (`src/s370/@@cas.c`), `ecb_post`/`cthread_post` (`src/mvs/ecb/@@ecbpst.c`, plain `POST`), `cthread_wait` (`src/mvs/thread/@@ctwait.c`, `WAIT` then a CS clear). **Selected:** `__cas` and the `POST`/`WAIT` macros (maclib370 `POST.macro`, `WAIT.macro`). `cthread_wait`'s clear-after-wait is not the protocol of §2 (it clears after waking, which is right only for a single event); OSE issues `WAIT` directly. libc370 `lock()` is an ENQ (EXP-004) and is not needed.
- **R0, MVP packages in the lock:** none provides an in-address-space pipe (by name and description). Not selected.
- **Public ring buffers:** a single-producer single-consumer ring with two counters is a few dozen lines of textbook code, below ADR 0012's threshold for a dependency; none is among the pins. Written in OSE, host-tested.

## 8. Phase 2 (only after review and the human's approval)

**Code:** `src/ipc/osepipe.{h,c}` (pure C ring and state machine with injected `wait`/`wake`, host-tested), `src/ipc/osepipew.c` (MVS `WAIT`/`POST`/CS), libose descriptor kinds and `pipe()`, `src/process/` (descriptor map word, `pr_thread` close, forced close, `FORCED`, free at reap, `_pstatus` pipe counts), the shell's test-build `_pipe`.

**Host tests:** ring arithmetic across the 2^32 wrap; EOF only after the last byte; `EPIPE` before and after a partial write; close idempotent; wake-up protocol with a stub that interleaves the peer between check, clear and re-check; map parse (eye, count, kinds); env import unaffected by a third word.

**Guest tests** (`tests/guest/ipc/`, lease; two test modules PIPEW and PIPER, linked with libose, compiled with the pinned toolchain):

| Card acceptance | Test |
|---|---|
| 1 | PIPEW writes 64 KiB (16× the ring) of a seeded pattern and prints its sha256; PIPER prints the sha256 of what it read; equal. |
| 2 | PIPER sleeps 5 s first: PIPEW's `wwaits` > 0, and `ASCBEJST` grows by less than a stated bound over the sleep (§2). |
| 3 | EOF: PIPER reports read returning 0 exactly after 65536 bytes. EPIPE: PIPER reads 4 KiB and closes; PIPEW reports `EPIPE`. |
| 4 | PIPEW ABENDs U0204 after 20 KiB: PIPER gets EOF after the published bytes and ends. PIPER ABENDs: PIPEW gets `EPIPE`. A forced end (`_endall`) with both blocked. After each: live pipes 0 and pipe bytes 0 in `_pstatus`, and the shell's free private area (OSE-203's `FREEK` probe) back to its level before the case, apart from the documented abnormal-end residue (EXP-004). |
| H-P1 | The stale-waiter POST, test build only, once (§4). |
| in-program | A child's own `pipe()`: write 4 KiB, read it back, EOF after closing the write end, `EPIPE` after closing the read end. |
| 5 | M1 suite, OSE-203 process suite, host suite, `check_repo`, `git diff --check`. |

**Measurements for OSE-205:** bytes per pipe (object size, reported), throughput (STCK bracketing of the 64 KiB transfer; MiB/s), and the cleanup results above.

## Not settled here
- H-P1 (stale-waiter POST) is a hypothesis until its phase 2 test.
- The ring size (4096), the shell limit (4 pipes), the test-build `_pipe` built-in and EOF for a reader whose writer ABENDed were approved by the human on 2026-12-11 (card, "Human decision"). OSE-205's storage budget may still revisit the first two.
- Whether the shell itself should ever hold a pipe end for reading or writing (a built-in in a pipeline) is M4.
