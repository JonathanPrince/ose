# OSE-008 execution model and C runtime audit

Task: OSE-008. Platform: MVS 3.8j as built by Sysgen `4746195d` (MVS/CE) with RAKF v2.1.0 `941b07dc`. Sources read on 2026-12-01 by the coordinator:

- maclib370 v1.0.0 `e85286a7`: `SYS1.MACLIB` and `SYS1.AMODGEN` of MVS 3.8j, taken from a TK5 Update 5 system (`maclib370/README.md:14-20`). It is the macro library the pinned toolchain assembles against (toolchain note T-1, T-7). TK5 usermods change 10 members (`README.md:30-43`); none of the control blocks cited below is among them. Whether MVS/CE's own `SYS1.AMODGEN` matches is not checked, so layouts are **documented (TK5 macro library)** and the experiments confirm them on the MVS/CE guest.
- libc370 v2.25.1 `fcde4e88` (ADR-0005 pin) and cc370 v1.6.3 `802dde1c` (lock).
- Sysgen and RAKF trees at the pins above.

Paths below are relative to `artifacts/cache/src/<component>/`. Confidence labels follow ADR-0002. **Nothing was run on a guest.** IBM manuals were not available in the repository, so no claim here rests on one; where only a manual would settle a question, the item is a hypothesis with an experiment.

## X-1 Mechanisms that exist at the pin (acceptance 1)

"Exists" means the macro is in maclib370. It does not mean the supervisor service behaves as on z/OS, and no row claims that it works until the experiment runs.

| Mechanism | Evidence (maclib370 `e85286a7`) | What it gives OSE | Confidence |
|---|---|---|---|
| ATTACH / DETACH (subtasks) | `maclib/ATTACH.macro:6-12` (`ECB=`, `ETXR=`, `KEY=PROP`, `SM=PROB`, `SZERO=YES`, `SHSPV=`, `JSTCB=`, `ESTAI=`, `STAI=`, `TASKLIB=`, `RSAPF=`); `maclib/DETACH.macro:6` | A unit of work inside one address space. Defaults share subpool 0 with the subtask and give it the caller's key | documented |
| TCB fields used by a process manager | `amodgen/IKJTCB.macro`: `TCBPKF` storage key :158, `TCBCMP` completion code :100-129, `TCBOTC`/`TCBLTC`/`TCBNTC` task tree :433-442, `TCBECB` end-of-task ECB :455, `TCBSTAB` STAE chain :553, `TCBUSER` user word :608, `TCBJSCB` :685 | Parent/child tree, completion code, end-of-task ECB | documented |
| No TCB-level security environment | `IKJTCB.macro` has no `TCBSENV` (OSE-007 control-block table) | Identity is per address space (`ASXBSENV`, `amodgen/IHAASXB.macro:82`) | documented (by absence) |
| ESTAE / STAE, ATTACH ESTAI/STAI | `maclib/ESTAE.macro:4-6`; `maclib/STAE.macro:2`; ATTACH `ESTAI=`/`STAI=` | Recovery for a task and its subtasks | documented |
| FRR (`SETFRR`) and `CALLRTM` | `maclib/SETFRR.macro:2`; `maclib/CALLRTM.macro:2, 18` (`TYPE=MEMTERM`, `ASID=`) | Recovery for SRB/locked code; terminating a task or a whole address space. Both are for authorized code | documented (macro); authorization rules hypothesis |
| WAIT / POST / EVENTS | `maclib/WAIT.macro:2`; `maclib/POST.macro:3` (`ASCB=`, `ERRET=`: cross-memory POST); `maclib/EVENTS.macro` | Synchronization; POST of an ECB in another address space | documented (macro); cross-memory POST is authorized (hypothesis) |
| ENQ / DEQ / RESERVE | `maclib/ENQ.macro:12` | Named serialization; libc370 uses it for all locks (X-3) | documented |
| GETMAIN / FREEMAIN with subpools | `maclib/GETMAIN.macro:2-3` (`SP=`, `KEY=`, `BRANCH=`, and `LOC=` from TK5 usermod ZP60033) | Private, LSQA and common (CSA/SQA) storage | documented |
| MODESET, `TESTAUTH` | `maclib/MODESET.macro:7`; `maclib/TESTAUTH.macro` | Key and state changes, authorized only | documented (macro) |
| LINK / LOAD / XCTL / DELETE / IDENTIFY | `maclib/{LINK,LOAD,XCTL,DELETE,IDENTIFY}.macro` | Synchronous external load modules (spec §3.1 first step) | documented |
| STIMER / TTIMER, STAX, CHAP | `maclib/{STIMER,TTIMER,STAX,CHAP}.macro` | Timeouts, attention exits (TSO), dispatching priority | documented |
| SRB scheduling | `maclib/SCHEDULE.macro:2` (`SCOPE=LOCAL/GLOBAL`), `maclib/IHASRB.macro` | Running authorized code in another address space; the only cross-address-space execution at the pin | documented (macro); authorized |
| Operator command (START) | `amodgen/MGCR.macro:4-6` (SVC 34); it is in `SYS1.AMODGEN`, the authorized-macro library | Creating an address space by `START procname` | documented (macro); who may issue it: X-5 |
| Subsystem interface | `maclib/IEFSSREQ.macro`, `maclib/IEFJSSIB.macro` | UFSD's transport (OSE-005) | documented |
| **Cross-memory services** | **Absent**: no `PC`, `PT`, `PCLINK`, `LXRES`, `LXFRE`, `ETCRE`, `ETCON`, `ETDIS`, `ETDES`, `ATSET`, `AXSET`, `AXRES`, `AXEXT`, `SSAR` macro; no maclib370 member has `MVCP`, `MVCS`, `SSAR`, `PC` or `PT` in the operation field (grep of all 1,035 members); no field description in `CVT`, `IHAASCB` or `IHAASXB` names a linkage table, entry table or authorization index | No synchronous call into another address space, no move between address spaces by unauthorized code | documented (by absence) |
| **Address-space create service** | **Absent**: no `ASCRE`/`ASDES` | New address spaces only through START, TSO logon or a JES2 initiator | documented (by absence) |
| Excluded as z/OS-only | `ESPIE`, `TCBTOKEN`, `RESMGR` absent at the pin; also not considered: `IARV64`, `STORAGE`, `ATTCHX`, `BPX*`, `IEAMSCHD`, `APPC`/`XCF` | — | documented (by absence) |

The card's hypothesis "cross-memory services (PC/PT and similar) on 3.8j" is answered as far as the macros go: **the services are absent**. The Hercules emulator may still implement the S/370 dual-address-space instructions, but without linkage tables, entry tables or authorization indexes in the operating system they give OSE nothing it may use. Experiment EXP-006 records what the guest reports, without issuing them.

## X-2 libc370 runtime model (documented)

`docs/startup.md` (libc370 `fcde4e88`) describes three anchors; the code agrees where checked:

| Block | Scope | Anchor | Evidence |
|---|---|---|---|
| `CLIBPPA` | one program invocation | `8(TCBFSAB)`, eyecatcher `@PPA`; the caller's word is saved in `PPASAVE` and restored by `@@EXITA` | `docs/startup.md`; `src/mvs/crt/@@crt0.asm:83` |
| `CLIBCRT` | one TCB (thread) | `ppa->ppacrt[]`, matched on `crttcb` | `docs/startup.md` (`__crtget`; implementation not read) |
| `CLIBGRT` | one program invocation ("process") | `crt->crtgrt` | `docs/startup.md` |

Consequences:

- **Two programs in one address space** each run their own `@@CRT0`, so each has its own PPA, CRT and GRT, standard streams, environment and atexit list. Only the heap subpool number is inherited (`PPAHEAPS`, `src/mvs/storage/@@getm.asm:14-17, 60`).
- **Threads** (`cthread_create_ex`) are subtasks attached with `ATTACH EP=CTHREAD,ECB=…,DPMOD=-1` and otherwise default operands (`src/mvs/thread/@@ctcrtx.c:94`). By the macro defaults (X-1) that means caller's key, problem state, and subpool 0 shared. Each thread gets its own CRT and shares the program's GRT.
- **The heap** is `GETMAIN … SP=(PPAHEAPS)`, subpool 0 when unset (`@@getm.asm:60-69`). Subpool 0 storage is shared with subtasks under `SZERO=YES`.
- **Locks** are `ENQ` with qname `CLIBLOCK` and an rname derived from the object's address (`src/mvs/lock/@@lk.c:22`; `include/mvs/lock.h:5`), at the default scope STEP (`src/mvs/enq/@@enqdeq.c:32`). They serialize tasks of one job step, not address spaces.
- **Modules are not reentrant by default.** cc370 keeps C static variables in the load module itself, and `ld370` sets `RENT`/`REUS` only when asked (`cc370/docs/books/guide/ug-link.typ:302-312`; `ug-migrate.typ:149-153`). A module without them is loaded afresh for each LINK/ATTACH by name (documented there; MVS behaviour itself is a hypothesis for EXP-003).

## X-3 Global mutable state in libc370 (acceptance 2)

Method: a scanner listed every file-scope object definition and every block-scope `static` in `src/**/*.c|h` (comments, strings and preprocessor lines blanked), and every `DS`/`DC` in a CSECT of the 27 `src/**/*.asm` files. It reported 183 items, 93 not `const`. Each non-`const` item was then read by hand, together with every reference found by whole-word grep over `src/` and `include/`. Scanner noise (typedef names after a closing brace, statements inside `@@examin.c` loop bodies) was discarded. The scanner and its output are local evidence (card handoff, with hashes); the reviewer should re-derive the list, not trust it.

"Under ATTACH" means threads of one program (same module copy, same GRT). "Two programs" means two programs in one address space, each with its own `@@CRT0` and its own non-reentrant module copy (EXP-003 checks this).

| # | State | Location | Written by the library? | Under ATTACH (threads) | Two programs in one address space |
|---|---|---|---|---|---|
| G-1 | `static_errno` fallback | `src/errno/@@errno.c:5` | yes, only when no CRT exists | Not used: each thread has `crt->crterrno` | Per module copy |
| G-2 | `static_old` (strtok) fallback | `src/string/strtok.c:7` | yes, only when no CRT | Not used: `crt->crtstrtk` | Per module copy |
| G-3 | `static_ctime` (asctime) fallback | `src/time/asctime.c:29` | yes, only when no CRT | Not used: `crt->crtctime` | Per module copy |
| G-4 | signal handler table template | `src/signal/@@sighdl.c:18` | no: copied per GRT by `__wsaget` (`src/mvs/wsa/@@wsaget.c:19-52`) | Shared by all threads of the program (POSIX-like: handlers are per process) | Separate |
| G-5 | timer key, `inet_ntoa` buffer templates | `src/mvs/timer/@@tmrget.c:3`; `src/net/@@inntoa.c:16` | no: per GRT via `__wsaget` | Shared by all threads; the `inet_ntoa` buffer is therefore **not thread-safe** | Separate |
| G-6 | socket vector `vect`, and its `error` word | `src/net/dyn75/@@75vect.c:31-54`; `__75vect->error =` in `@@75acce.c:74`, `@@75bind.c:88`, `@@75conn.c:49, 82`, `@@75ioct.c:49`, `@@75list.c:38`, `@@75send.c:110`, `@@75snam.c:54` | **yes, on every failing socket call** | **Shared by all threads, unserialized** | Per module copy |
| G-7 | `@@IDCAMS` save areas and request word | `src/mvs/idcams/@@idcams.asm:13, 16, 38, 98-106` | **yes** | **Shared by all threads, unserialized**: two concurrent IDCAMS calls overwrite each other's save area | Per module copy |
| G-8 | `__userExit[]`, `__perm[3]` with `__stdin`/`__stdout`/`__stderr`, `__doperm`, `__envvar`/`__envsiz` | `src/stdlib/@@userex.c:9`; `src/stdio/@@perm.c:3`, `@@stdin.c:5`, `@@stdout.c:5`, `@@stderr.c:5`; `@@doperm.c:2`; `src/mvs/env/@@envvar.c:4-5` | no reference outside their own definitions and `include/stdlib.h:55`, `include/mvs/env.h:14-15` (atexit uses `grt->grtexit`, `src/stdlib/atexit.c`) | Dead legacy: no effect unless a program writes them | — |
| G-9 | tables written by nobody in the library: `__tolowR`, `__toupR`, `__isbufR`, `a2e`, `e2a`, `trkscyl`, `strerror` and `strftime` tables, `__tzname`, `thislocale`, `printf_private`, `clibary` `lib` | `src/ctype/@@tolow.c:4`, `@@toup.c:4`; `src/stdio/@@isbuf.c:4`; `src/net/dyn75/asc2ebc.c:1`, `ebc2asc.c:1`; `src/mvs/osio/osxcalc.c:102`; `src/string/strerror.c:9, 36`; `src/time/strftime.c:64-79, 288`; `src/locale/setlocal.c:18`; `src/stdio/@@prtfx.c:697`; `src/ext/array/clibary.c:9` | no writer found; not `const`, so `-mrent` would flag them | Read-only in practice. A caller that writes the `localeconv()` result writes `thislocale` for every thread | Per module copy |

Defect found by reading (documented, not run): with no GRT, `__wsaget` returns NULL (`@@wsaget.c:19`), and `signal()` then stores through it (`src/signal/signal.c:20-21`; also `raise.c:20-21`). That is a store near address 0, an S0C4 in problem state. It happens only for code that calls `signal()` on a TCB with no C runtime (for example an ESTAE exit or a non-C caller), so it is a note for OSE-012's follow-up, not a blocker.

**Assessment.** Per-thread state that C99 requires (errno, strtok, asctime) is per thread. The library is not fully thread-safe: G-5's `inet_ntoa` buffer, G-6 and G-7 are shared and unserialized. A program that confines sockets and IDCAMS to one thread avoids them. No piece of state is shared **between two programs** in one address space by the library itself; what they do share is everything the address space shares (X-4).

## X-4 Process models (acceptance 3)

Three candidates. None is claimed to work; each states what decides it.

### PM-A Process = TCB, many users' processes in one OSE address space

- **Creation.** ATTACH of a trusted driver that LINKs the program's load module. Unauthorized.
- **Isolation.** None for storage. Every task of a V=V address space runs in the same problem key (`TCBPKF`, `IKJTCB.macro:158`, inherited with `KEY=PROP`), so one task can read and write every other task's private storage, including its C stack and heap. Giving tasks different keys needs authorized ATTACH operands and a key plan for every subpool; whether keys 9–15 are usable in a V=V region on MVS 3.8j is a hypothesis.
- **Storage key behaviour.** Key 8 for everyone; LSQA, SWA and the ACEE in key 0.
- **Cleanup.** RTM ends a failing subtask; the parent sees `TCBCMP` and its end-of-task ECB. What is freed for an abended subtask, and what stays with the parent (shared subpool 0, ENQs, open DCBs), is EXP-004.
- **Disconnect.** All processes die with the address space.
- **Identity.** One ACEE per address space (`ASXBSENV`), so all processes run as one RAKF user. Per-request ACEE swapping, as FTPD does (`ftpd#aut.h:66-79`, OSE-007), is authorized, races between tasks and is subvertible by any task in the address space.
- **Verdict.** **Fails spec §3.1 for multi-user use** ("not merely separate TCBs") on two independent grounds: no storage isolation and no per-task identity. Usable only for processes of one trusted user.

### PM-B Process = address space

- **Creation.** No `ASCRE` (X-1). Routes: START of a procedure (SVC 34), a batch job through the internal reader, or a TSO logon. Whether an unauthorized program may issue START is not established (X-5, EXP-007), and OSE must not depend on it: a trusted, authorized launcher (or the OSE server) would START processes.
- **Isolation.** Private areas are separate. Without cross-memory services, unauthorized code cannot address another address space's private area. Common storage (CSA, SQA, PLPA) stays shared; whatever OSE puts there is readable by everyone unless fetch-protected (OSE-005 U-2.7).
- **Storage key behaviour.** Each address space has its own key-8 private area; common storage is key 0 (or as allocated).
- **Cleanup.** Memory termination frees the whole private area and LSQA. Common storage that OSE allocated for the process is not freed automatically; it needs an owner, a resource manager or an end-of-memory routine (open human decision from OSE-007). EXP-004 measures it.
- **Disconnect.** Independent of the parent. Orphan policy needed (spec §3.1).
- **Identity.** **Not inherited.** A started task runs as STC/STCGROUP unless `SYS1.SECURE.CNTL(USERS)` names the procedure (`rakf/README.md:626-648`). At the pin STCGROUP holds `FACILITY SVC244 READ` and `DATASET * ALTER` (`sysgen/profiles.conf:6, 38`). **User code must never run in a started address space before trusted code has replaced that identity** with the requesting user's (an authorized RACINIT), and removed the authorization. A batch job carries an identity only through `USER=`/`PASSWORD=` or the TSO SUBMIT exit (OSE-007 M-8), which requires the user's password.
- **Cost.** Address-space creation and JES2/initiator scheduling are heavy and limited by `MAXUSER`, initiators and common storage. EXP-002 measures it.
- **Verdict.** The only model with storage isolation between users. It needs new authorized code (launcher and identity hand-off), so it goes to the human (spec §3.2).

### PM-C Address space per user session, TCB per process inside it

- **Creation.** One address space per signed-on user: the user's own TSO address space, or one started for the user by a trusted launcher as in PM-B. Processes of that user are subtasks (PM-A) inside it.
- **Isolation.** Between users, as PM-B. Between one user's processes, none (as PM-A). That matches the usual POSIX expectation that one user's processes can affect each other, but not the stronger claim that a crashed or hostile process cannot corrupt its siblings.
- **Identity.** Correct by construction: the address space's ACEE is the user's (TSO logon RACINIT). It is exactly the unit M-5 identifies (OSE-007; human decision 2026-12-01).
- **Cleanup.** Per process as PM-A; per session as PM-B.
- **Verdict.** The best fit for spec §3.1's first step ("one trusted shell session and synchronous external load modules"), and the cheapest. It is a hypothesis until EXP-001, EXP-003 and EXP-004 run. A user's processes share one address space's storage, so a process must not hold another user's data.

## X-5 Who can create an address space (documented, upstream note)

- `MGCR`/SVC 34 is the route to START. The pinned macro does not say who may issue it.
- Upstream's own setup notes, at the Sysgen pin, cover two routes only. BREXX's `CONSOLE` function, which issues operator commands, needs RAKF `FACILITY SVC244` or `DIAG8CMD`, so ordinary TSO users can no longer shut the system down through it. A JES2 command card in an internal-reader job is refused: "a `/*$VS` card does not help either: `INTRDR ... AUTH=0` in JES2PM00" (`sysgen/documentation/MVSLOVERS_SMP_PLAN.md:905-916`; `sysgen/jcl/sysgen02.jcl:102, 186-187`). That is documentation, not a test, and it says nothing about SVC 34 issued directly.
- **Not covered:** JCL command statements in a submitted job, and SVC 34 issued directly by an unauthorized program. They are negative tests (design only, EXP-007). If either lets an ordinary user START a procedure, that user gets an STC/STCGROUP address space with SVC244 and `DATASET * ALTER`: **that would meet OSE-007's escalation trigger and is reported privately first.**

## X-6 Conflicting sources (escalation trigger: recorded, human review asked)

- **TSO SUBMIT identity.** OSE-007 M-8 reads the pinned ZP60034 source: a job SUBMITted from TSO gets the submitter's `USER=` and password. The same Sysgen tree's setup notes say "a job SUBMITted from TSO has no RAKF user" (`sysgen/documentation/MVSLOVERS_SMP_PLAN.md:907-909`). The note may predate ZP60034 in Sysgen, or describe a job that already had an identity keyword, or ZP60034 may not be active. OSE-007 experiment E-5 decides. Until then M-8 stays "documented from the exit's source, not observed", and PM-B must not rely on TSO SUBMIT for identity.
- No other conflict was found.

## X-7 Further observation

`ASXB` has `ASXBPSWD`, "user's logon password. If blank, not required" (`amodgen/IHAASXB.macro:54-55`). No pinned source reads or writes it (searched: RAKF, Sysgen, UFSD, HTTPD, FTPD, mvsMF, libc370). Whether the guest fills it, and whether a problem-state program can read it (ASXB is in LSQA, key 0; fetch protection is the question), is unknown. If it is filled and readable, every process in a PM-A or PM-C address space can read its owner's password. EXP-005 counts non-blank bytes; it never prints the field.

## X-8 Unknowns and the experiment that resolves each (acceptance 5)

Designs are in `docs/research/experiments/`. All run in M2, on disposable leased images only, after human approval; none ran.

| # | Unknown | Experiment |
|---|---|---|
| U-1 | Subtask creation time, per-task private storage, concurrent capacity in one address space | EXP-001 |
| U-2 | Address-space creation time by START, common/private storage per address space, maximum concurrent address spaces | EXP-002 |
| U-3 | Whether two programs in one address space get separate module copies (non-reentrant modules) and separate runtimes; whether one task can read and write another's storage (expected: yes) | EXP-003 |
| U-4 | What an ABEND, a DETACH and a memory termination free: subpools, ENQs, DCBs, libc GRT/CRT, common storage | EXP-004 |
| U-5 | ACEE location and key on MVS/CE (OSE-007 E-1); `ASXBPSWD` filled and readable | EXP-005 |
| U-6 | What the guest reports for cross-memory facilities and the S/370 DAS instructions (read-only CPU/control-register facts, no DAS instruction issued) | EXP-006 |
| U-7 | Whether an ordinary user can START a procedure through SVC 34 or a JCL command statement (negative; escalation if yes) | EXP-007 |
| U-8 | Whether keys 9–15 can isolate tasks of one V=V address space (needs authorized ATTACH; human approval) | not designed: only if the human wants PM-A for multiple users |
| U-9 | TSO SUBMIT identity (X-6) | OSE-007 E-5 |

## X-9 What this means for OSE-010 (hypotheses)

1. Start M2 with PM-C: one user's address space, processes as subtasks running synchronous external load modules. Measure before choosing anything else (spec §5).
2. Multi-user OSE needs PM-B or PM-C with a trusted launcher. Either way that is new authorized code, in addition to the M-5 SVC; the human decides (spec §3.2).
3. Ported programs must not use the shared libc370 state G-5..G-7 from more than one thread, or the libc370 maintainers fix it upstream (human's call; no upstream contact from OSE).
