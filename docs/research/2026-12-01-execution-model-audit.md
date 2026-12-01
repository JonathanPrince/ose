# OSE-008 execution model and C runtime audit

Task: OSE-008. Platform: MVS 3.8j as built by Sysgen `4746195d` (MVS/CE) with RAKF v2.1.0 `941b07dc`. Sources read on 2026-12-01 by the coordinator:

- maclib370 v1.0.0 `e85286a7`: `SYS1.MACLIB` and `SYS1.AMODGEN` of MVS 3.8j, taken from a TK5 Update 5 system (`maclib370/README.md:14-20`). It is the macro library the pinned toolchain assembles against (toolchain note T-1, T-7). TK5 usermods change 10 members (`README.md:30-43`); none of the control blocks cited below is among them. Whether MVS/CE's own `SYS1.AMODGEN` matches is not checked, so layouts are **documented (TK5 macro library)** and the experiments confirm them on the MVS/CE guest.
- libc370 v2.25.1 `fcde4e88` (ADR-0005 pin) and cc370 v1.6.3 `802dde1c` (lock).
- Sysgen and RAKF trees at the pins above.

Paths below are relative to `artifacts/cache/src/<component>/`. Confidence labels follow ADR-0002. **Nothing was run on a guest.** IBM manuals were not available in the repository, so no claim here rests on one; where only a manual would settle a question, the item is a hypothesis with an experiment.

## X-1 Mechanisms at the pin (acceptance 1)

"Exists" means the macro is in maclib370. It does not mean the supervisor service behaves as on z/OS, and no row claims that it works until the experiment runs. "Not found" means only that maclib370, a TK5-derived copy of two macro libraries, has no such macro, opcode or field. It does not show that the MVS/CE operating system lacks the service: a service can exist without a macro in these two libraries. OS-level absence is a hypothesis throughout (review R08-1).

| Mechanism | Evidence (maclib370 `e85286a7`) | What it gives OSE | Confidence |
|---|---|---|---|
| ATTACH / DETACH (subtasks) | `maclib/ATTACH.macro:6-12` (`ECB=`, `ETXR=`, `KEY=PROP`, `SM=PROB`, `SZERO=YES`, `SHSPV=`, `JSTCB=`, `ESTAI=`, `STAI=`, `TASKLIB=`, `RSAPF=`); `maclib/DETACH.macro:6` | A unit of work inside one address space. By the operand names, the defaults share subpool 0 with the subtask and propagate the caller's key; the only other key option is `KEY=ZERO` (`:78-79`) | documented (macro); effect of the operands untested |
| TCB fields used by a process manager | `amodgen/IKJTCB.macro`: `TCBPKF` storage key :158, `TCBCMP` completion code :100-129, `TCBOTC`/`TCBLTC`/`TCBNTC` task tree :433-442, `TCBECB` end-of-task ECB :455, `TCBSTAB` STAE chain :553, `TCBUSER` user word :608, `TCBJSCB` :685 | Parent/child tree, completion code, end-of-task ECB | documented |
| No TCB-level security environment | `IKJTCB.macro` has no `TCBSENV` (OSE-007 control-block table) | Identity is per address space (`ASXBSENV`, `amodgen/IHAASXB.macro:82`) | documented (by absence) |
| ESTAE / STAE, ATTACH ESTAI/STAI | `maclib/ESTAE.macro:4-6`; `maclib/STAE.macro:2`; ATTACH `ESTAI=`/`STAI=` | Recovery for a task and its subtasks | documented |
| FRR (`SETFRR`) and `CALLRTM` | `maclib/SETFRR.macro:2`; `maclib/CALLRTM.macro:2, 18` (`TYPE=MEMTERM`, `ASID=`) | Recovery for SRB/locked code; terminating a task or a whole address space. Both are for authorized code | documented (macro); authorization rules hypothesis |
| WAIT / POST / EVENTS | `maclib/WAIT.macro:2`; `maclib/POST.macro:3` (`ASCB=`, `ERRET=`: cross-memory POST); `maclib/EVENTS.macro` | Synchronization; POST of an ECB in another address space | documented (macro); cross-memory POST is authorized (hypothesis) |
| ENQ / DEQ / RESERVE | `maclib/ENQ.macro:12` | Named serialization; libc370 uses it for all locks (X-3) | documented |
| GETMAIN / FREEMAIN with subpools | `maclib/GETMAIN.macro:2-3` (`SP=`, `KEY=`, `BRANCH=`, and `LOC=` from TK5 usermod ZP60033) | Private, LSQA and common (CSA/SQA) storage | documented |
| MODESET, `TESTAUTH` | `maclib/MODESET.macro:7`; `maclib/TESTAUTH.macro` | Key and state changes. That they are restricted to authorized callers is a hypothesis (not stated in the macro) | documented (macro); authorization rules hypothesis |
| LINK / LOAD / XCTL / DELETE / IDENTIFY | `maclib/{LINK,LOAD,XCTL,DELETE,IDENTIFY}.macro` | Synchronous external load modules (spec §3.1 first step) | documented |
| STIMER / TTIMER, STAX, CHAP | `maclib/{STIMER,TTIMER,STAX,CHAP}.macro` | Timeouts, attention exits (TSO), dispatching priority | documented |
| SRB scheduling | `maclib/SCHEDULE.macro:2` (`SCOPE=LOCAL/GLOBAL`), `maclib/IHASRB.macro` | Running authorized code in another address space. The only cross-address-space execution mechanism found in maclib370; that it is the only one in the OS is a hypothesis | documented (macro); authorized; exclusivity hypothesis |
| Operator command (START) | `amodgen/MGCR.macro:4-6` (SVC 34); it is in `SYS1.AMODGEN`, the authorized-macro library | Creating an address space by `START procname` | documented (macro); who may issue it: X-5 *[Updated 2026-12-01 (EXP-007, `2026-12-01-exp007-unprivileged-start.md`; identity audit UD-5; threat model T-13): observed: an ordinary user started a procedure through a `/*$VS` card ahead of a job on the internal reader. SVC 34 from an unauthorized program started nothing]* |
| Subsystem interface | `maclib/IEFSSREQ.macro`, `maclib/IEFJSSIB.macro` | UFSD's transport (OSE-005) | documented |
| **Cross-memory services** | **Not found in maclib370**: no `PC`, `PT`, `PCLINK`, `LXRES`, `LXFRE`, `ETCRE`, `ETCON`, `ETDIS`, `ETDES`, `ATSET`, `AXSET`, `AXRES`, `AXEXT`, `SSAR` macro; no maclib370 member has `MVCP`, `MVCS`, `SSAR`, `PC` or `PT` in the operation field (grep of all 1,035 members); no field description in `CVT`, `IHAASCB` or `IHAASXB` names a linkage table, entry table or authorization index | If the OS also lacks them: no synchronous call into another address space, and no move between address spaces by unauthorized code | macro-level absence documented; OS-level absence **hypothesis** (EXP-006 looks for contrary evidence) |
| **Address-space create service** | **Not found in maclib370**: no `ASCRE`/`ASDES` | Known routes to a new address space: START, TSO logon, a JES2 initiator. That these are the only routes is a hypothesis | macro-level absence documented; exclusivity **hypothesis** |
| Excluded as z/OS-only | `ESPIE`, `TCBTOKEN`, `RESMGR` not found in maclib370; also not considered: `IARV64`, `STORAGE`, `ATTCHX`, `BPX*`, `IEAMSCHD`, `APPC`/`XCF` | — | macro-level absence documented |

The card's hypothesis "cross-memory services (PC/PT and similar) on 3.8j" is answered **at the macro level only**: maclib370 has no macro, operation-field use or control-block field for them. Whether the MVS/CE operating system has them stays a **hypothesis** (expected: no). If the OS has no linkage tables, entry tables or authorization indexes, then the S/370 dual-address-space instructions, which the Hercules emulator may implement, would give OSE nothing it may use. EXP-006 looks for contrary evidence without issuing those instructions; finding none does not prove absence.

## X-2 libc370 runtime model (documented)

`docs/startup.md` (libc370 `fcde4e88`) describes three anchors; the code agrees where checked:

| Block | Scope | Anchor | Evidence |
|---|---|---|---|
| `CLIBPPA` | one program invocation | `8(TCBFSAB)`, eyecatcher `@PPA`; the caller's word is saved in `PPASAVE` and restored by `@@EXITA` | `docs/startup.md`; `src/mvs/crt/@@crt0.asm:83` |
| `CLIBCRT` | one TCB (thread) | `ppa->ppacrt[]`, matched on `crttcb` | `docs/startup.md` (`__crtget`; implementation not read) |
| `CLIBGRT` | one program invocation ("process") | `crt->crtgrt` | `docs/startup.md` |

Consequences:

- **Two programs in one address space (hypothesis, EXP-003).** `docs/startup.md:29-35` describes a C module LINKed from a C program: it runs its own `@@CRT0` and builds its own PPA, CRT and GRT, standard streams and environment, and inherits only the heap subpool number (`PPAHEAPS`, `src/mvs/storage/@@getm.asm:14-17, 60`). Two programs that are ATTACHed or LINKed side by side would therefore have separate runtimes **if** each runs its own `@@CRT0` in its own module copy. Neither is shown by the source; EXP-003 checks both.
- **Threads** (`cthread_create_ex`) are subtasks attached with `ATTACH EP=CTHREAD,ECB=…,DPMOD=-1` and otherwise default operands (`src/mvs/thread/@@ctcrtx.c:94`). By the macro defaults (X-1) that means caller's key, problem state, and subpool 0 shared (operand semantics untested; EXP-003, EXP-004). Each thread gets its own CRT and shares the program's GRT.
- **The heap** is `GETMAIN … SP=(PPAHEAPS)`, subpool 0 when unset (`@@getm.asm:60-69`). Subpool 0 storage is shared with subtasks under `SZERO=YES`.
- **Locks** are `ENQ` with qname `CLIBLOCK` and an rname derived from the object's address (`src/mvs/lock/@@lk.c:22`; `include/mvs/lock.h:5`), at the default scope STEP (`src/mvs/enq/@@enqdeq.c:32`). By the scope's name they serialize tasks of one job step, not address spaces (untested).
- **Modules are not reentrant by default.** cc370 keeps C static variables in the load module itself, and `ld370` sets `RENT`/`REUS` only when asked (`cc370/docs/books/guide/ug-link.typ:302-312`; `ug-migrate.typ:149-153`). The guide says a module without them "is loaded afresh where one with them might be shared" (`ug-link.typ:302-304`). That describes the intended use of the attributes; whether MVS/CE actually gives two simultaneous users of one non-reentrant module separate copies is a hypothesis for EXP-003.

## X-3 Global mutable state in libc370 (acceptance 2)

Method (revised in r1 rework, R08-2). The first scanner (v1: 183 items, 93 not `const`) mishandled nested `{{…}}` initializers and did not scan `include/`, so it missed the six `_HexFloat` globals, seven dynalloc lookup tables and one strftime table. Its completeness claim was wrong. Scanner v2 tokenizes every `*.c` and `*.h` under `src/` **and** `include/`. It removes comments, strings and preprocessor lines, so the declarations in both branches of every `#if` are seen. It skips initializers with balanced braces, and reports every file-scope object definition (not `typedef`, `extern` or a function) and every block-scope `static`. Result: 350 items, of which 163 define named objects; **62 of those are not `const`**, and every one of the 62 is in a row below. The 62 are declaration occurrences, counting inactive `#if` branches (for example both `clibary` definitions) and the `osxcalc.c` tentative declaration; they are not 62 distinct objects that are live at the same time (review r2). All block-scope `static`s in the library are `const` (scanner v2, confirmed by grep). Each of the 62 was read by hand, with every reference found by whole-word grep over `src/` and `include/`, including grep for any assignment to it. For the 27 `src/**/*.asm` files, every labelled `DS`/`DC` in a CSECT was read; only `@@IDCAMS` (G-7) stores into one. Both scanners and their outputs are local evidence (card handoff, with hashes). The method still has limits: it cannot see storage that assembler code addresses without a label, and an object defined through a macro would be missed. The reviewer should re-derive the list, not trust it.

"Under ATTACH" means threads of one program: one module copy, one GRT. "Two programs" means two programs in one address space. The last column gives the behaviour **if** each program has its own module copy and runtime, which is the hypothesis EXP-003 tests (X-2). If they share one copy, every row marked "per module copy" is shared between them.

| # | State | Location | Written by the library? | Under ATTACH (threads) | Two programs in one address space |
|---|---|---|---|---|---|
| G-1 | `static_errno` fallback | `src/errno/@@errno.c:5` | yes, only when no CRT exists | Not used: each thread has `crt->crterrno` | Per module copy |
| G-2 | `static_old` (strtok) fallback | `src/string/strtok.c:7` | yes, only when no CRT | Not used: `crt->crtstrtk` | Per module copy |
| G-3 | `static_ctime` (asctime) fallback | `src/time/asctime.c:29` | yes, only when no CRT | Not used: `crt->crtctime` | Per module copy |
| G-4 | signal handler table template | `src/signal/@@sighdl.c:18` | no: copied per GRT by `__wsaget` (`src/mvs/wsa/@@wsaget.c:19-52`) | Shared by all threads of the program (one table per GRT) | Separate if separate GRTs (EXP-003) |
| G-5 | timer key, `inet_ntoa` buffer templates | `src/mvs/timer/@@tmrget.c:3`; `src/net/@@inntoa.c:16` | no: per GRT via `__wsaget` | Shared by all threads; the `inet_ntoa` buffer is therefore **not thread-safe** | Separate if separate GRTs (EXP-003) |
| G-6 | socket vector `vect` and its `error` word; the deprecated `inuse` set it points to (`@@75vect.c:31`, no writer found) | `src/net/dyn75/@@75vect.c:31-54`; `__75vect->error =` in `@@75acce.c:74`, `@@75bind.c:88`, `@@75conn.c:49, 82`, `@@75ioct.c:49`, `@@75list.c:38`, `@@75send.c:110`, `@@75snam.c:54` | **yes, on every failing socket call** | **Shared by all threads, unserialized** | Per module copy |
| G-7 | `@@IDCAMS` save areas and request word | `src/mvs/idcams/@@idcams.asm:13, 16, 38, 98-106` | **yes** | **Shared by all threads, unserialized**: two concurrent IDCAMS calls overwrite each other's save area | Per module copy |
| G-8 | `__userExit[]`, `__perm[3]` with `__stdin`/`__stdout`/`__stderr`, `__doperm`, `__envvar`/`__envsiz` | `src/stdlib/@@userex.c:9`; `src/stdio/@@perm.c:3`, `@@stdin.c:5`, `@@stdout.c:5`, `@@stderr.c:5`; `@@doperm.c:2`; `src/mvs/env/@@envvar.c:4-5` | no reference outside their own definitions and `include/stdlib.h:55`, `include/mvs/env.h:14-15` (atexit uses `grt->grtexit`, `src/stdlib/atexit.c`) | Dead legacy: no effect unless a program writes them | — |
| G-9 | objects written by nobody in the library: `__tolowR`, `__toupR`, `__isbufR`, `a2e`, `e2a`, `trkscyl`, the `strerror` and `strftime` tables (incl. `aday`), `__tzname`, `pow`, `thislocale`, `printf_private`; the float limit objects `_FltMax`, `_FltMin`, `_DblMax`, `_DblMin`, `_FltEps`, `_DblEps`; the dynalloc text-unit lookup tables `tech`, `table`, `types` | `src/ctype/@@tolow.c:4`, `@@toup.c:4`; `src/stdio/@@isbuf.c:4`; `src/net/dyn75/asc2ebc.c:1`, `ebc2asc.c:1`; `src/mvs/osio/osxcalc.c:5, 102`; `src/string/strerror.c:6, 9, 36`; `src/time/strftime.c:60-79, 288`; `src/locale/setlocal.c:18`; `src/stdio/@@prtfx.c:697`; `src/float/@{flt,dbl}{max,min,eps}.c:4`, declared `extern` in `include/float.h:86-91` (the `static` copies at `:79-84` are under `#if 0`); `src/mvs/dynalloc/@@tx{bfte,den,erop,labe,org,recf,trtc}.c:5` | no writer found; not `const`, so `-mrent` would flag them | Read-only in practice. Any program can write them (the float objects are exported through `float.h`), and a write changes them for every thread. A caller that writes the `localeconv()` result writes `thislocale` | Per module copy |
| G-10 | exported writable pointers to library tables: `__tolow`, `__toup`, `__isbuf`, `asc2ebc`, `ebc2asc`, `__75vect`, `__prtfx`; `clibary` (null in the active `#if 1` branch; `lib` and the pointer to it at `:9, 20` are in the inactive `#else`) | `src/ctype/@@tolow.c:265`, `@@toup.c:265`; `src/stdio/@@isbuf.c:265`; `src/net/dyn75/asc2ebc.c:36`, `ebc2asc.c:35`, `@@75vect.c:54`; `src/stdio/@@prtfx.c:712`; `src/ext/array/clibary.c:5-6` | no assignment found outside the definitions | Read-only in practice. A program that reassigns one redirects every thread of that module copy | Per module copy |

Defect found by reading (documented, not run): with no GRT, `__wsaget` returns NULL (`@@wsaget.c:19`), and `signal()` then stores through it (`src/signal/signal.c:20-21`; also `raise.c:20-21`). That is a store near address 0, an S0C4 in problem state. It happens only for code that calls `signal()` on a TCB with no C runtime (for example an ESTAE exit or a non-C caller), so it is a note for OSE-012's follow-up, not a blocker.

**Assessment.** In this implementation the state behind `errno`, `strtok` and `asctime` is kept per thread when a CRT exists (G-1..G-3). The library is not fully thread-safe: G-5's `inet_ntoa` buffer, G-6 and G-7 are shared and unserialized. A program that confines sockets and IDCAMS to one thread avoids them. G-9 and G-10 are safe only as long as no program writes them. **If** two programs in one address space each have their own module copy and runtime (EXP-003), the library itself shares no state between them; they would still share everything the address space shares (X-4). If EXP-003 shows a shared copy, every "per module copy" row is shared between them.

## X-4 Process models (acceptance 3)

Three candidates. None is claimed to work; each states what decides it.

### PM-A Process = TCB, many users' processes in one OSE address space

- **Creation.** ATTACH of a trusted driver that LINKs the program's load module. Unauthorized.
- **Isolation.** None expected for storage. Unauthorized code can only ATTACH with `KEY=PROP` (`KEY=ZERO` is the other option, `ATTACH.macro:78-79`), so its subtasks are expected to inherit its key (`TCBPKF`, `IKJTCB.macro:158`). One task could then read and write every other task's private storage, including its C stack and heap. Hypothesis; EXP-003 step 4 tests it. No ATTACH operand in maclib370 gives a new task a key from 9 to 15 (`ATTACH.macro:78-79`). MODESET's `KEYADDR=` and `EXTKEY=` paths can switch the **current PSW key** with `SPKA` (`MODESET.macro:117-159, 209-248`), but they assign no task key before first dispatch. Whether MVS/CE has any supported way to give a V=V task such a key, and whether such keys are usable there, are open prerequisites (EXP-008 phase A).
- **Storage key behaviour.** Expected: key 8 for every problem-state task; LSQA, SWA and the ACEE in key 0. The ACEE is in subpool 255 by RAKF's source (OSE-007); the keys themselves are hypotheses (EXP-005).
- **Cleanup.** RTM ends a failing subtask; the parent sees `TCBCMP` and its end-of-task ECB. What is freed for an abended subtask, and what stays with the parent (shared subpool 0, ENQs, open DCBs), is EXP-004.
- **Disconnect.** All processes die with the address space.
- **Identity.** One ACEE per address space (`ASXBSENV`), so all processes run as one RAKF user. Per-request ACEE swapping, as FTPD does (`ftpd#aut.h:66-79`, OSE-007), is authorized, races between tasks and is subvertible by any task in the address space.
- **Verdict.** **Fails spec §3.1 for multi-user use** ("not merely separate TCBs") on two independent grounds: no storage isolation is expected (EXP-003), and identity is per address space, not per task (documented, X-1). Usable only for processes of one trusted user.

### PM-B Process = address space

- **Creation.** No `ASCRE` macro in maclib370 (X-1). Known routes: START of a procedure (SVC 34), a batch job through the internal reader, or a TSO logon; that there are no others is a hypothesis. Whether an unauthorized program may issue START is not established (X-5, EXP-007), and OSE must not depend on it: a trusted, authorized launcher (or the OSE server) would START processes. *[Updated 2026-12-01 (EXP-007, `2026-12-01-exp007-unprivileged-start.md`; identity audit UD-5; threat model T-13): an ordinary user **can** START an existing procedure through a `/*$VS` card on the internal reader (observed, UD-5). OSE still must not depend on that route. It must assume that anyone can START any OSE procedure, including a launcher (T-13)]*
- **Isolation.** Private areas are separate. If the OS has no cross-memory services (X-1, hypothesis), unauthorized code cannot address another address space's private area. Common storage (CSA, SQA, PLPA) stays shared; whatever OSE puts there is readable by everyone unless fetch-protected (OSE-005 U-2.7).
- **Storage key behaviour.** Expected: each address space has its own key-8 private area; common storage is key 0 or as allocated (hypothesis).
- **Cleanup.** Expected (hypothesis, EXP-004): memory termination frees the whole private area and LSQA, and common storage that OSE allocated for the process is not freed automatically; it needs an owner, a resource manager or an end-of-memory routine (open human decision from OSE-007). EXP-004 measures it.
- **Disconnect.** Independent of the parent. Orphan policy needed (spec §3.1).
- **Identity.** **Not inherited.** A started task runs as STC/STCGROUP unless `SYS1.SECURE.CNTL(USERS)` names the procedure (`rakf/README.md:626-648`). At the pin STCGROUP holds `FACILITY SVC244 READ` and `DATASET * ALTER` (`sysgen/profiles.conf:6, 38`). **User code must never run in a started address space before trusted code has replaced that identity** with the requesting user's (an authorized RACINIT), and removed the authorization. A batch job's identity follows its job card (OSE-007 UD-4, M-8): *[Updated 2026-12-01 (EXP-007, `2026-12-01-exp007-unprivileged-start.md`; identity audit UD-5; threat model T-13): because ordinary users can START procedures (UD-5), every OSE procedure must be safe to start by anyone: it must take no program, library, exec or target from a start parameter, and must never run user code under the STC identity]*
  - a valid `USER=`/`PASSWORD=` pair, or the TSO SUBMIT exit's insertion of the submitter's `USER=` and password, gives that user;
  - a card that names neither keyword and gets no identity from the exit runs as **PROD/PRDGROUP** (`rakf/README.md:628-652`);
  - partial cards (`PASSWORD=` without `USER=`, or the reverse) are **unresolved** (OSE-007 UD-4, NEG-PL-05d).

  So a launcher that submits a job without the user's password does **not** get the user's identity; it gets PROD, or an unresolved outcome. Like a started task, such a job must not run user code as the user unless trusted code has established the user's identity first. PROD/PRDGROUP has no SVC244 grant at the pin (`sysgen/profiles.conf:35-39`), but still has universal READ (OSE-007 UD-1).
- **Cost.** Address-space creation and JES2/initiator scheduling are heavy and limited by `MAXUSER`, initiators and common storage. EXP-002 measures it.
- **Verdict.** Of the three models, the only one with storage isolation between users, if X-1's hypothesis holds that there is no cross-memory access. It needs new authorized code (launcher and identity hand-off), so it goes to the human (spec §3.2).

### PM-C Address space per user session, TCB per process inside it

- **Creation.** One address space per signed-on user: the user's own TSO address space, or one started for the user by a trusted launcher as in PM-B. Processes of that user are subtasks (PM-A) inside it.
- **Isolation.** Between users, as PM-B. Between one user's processes, none (as PM-A). **This is a limitation:** a crashed or hostile process can read and corrupt the storage of the same user's other processes. POSIX processes of one user have separate address spaces, so PM-C does not provide POSIX process isolation, and OSE must not claim it.
- **Identity.** In the user's own TSO address space, the ACEE is the user's from logon (TSO logon RACINIT). An address space started for the user by a launcher has PM-B's identity problem: it is STC/STCGROUP until trusted code replaces it. Either way, the address space is exactly the unit M-5 identifies (OSE-007; human decision 2026-12-01).
- **Cleanup.** Per process as PM-A; per session as PM-B.
- **Verdict.** The best fit for spec §3.1's first step ("one trusted shell session and synchronous external load modules"), and the cheapest. It is a hypothesis until EXP-001, EXP-003 and EXP-004 run. A user's processes share one address space's storage, so a process must not hold another user's data.

## X-5 Who can create an address space (documented, upstream note)

- `MGCR`/SVC 34 is the documented macro route to START (`amodgen/MGCR.macro:4-6`). The pinned macro does not say who may issue it.
- Upstream's own setup notes, at the Sysgen pin, cover two routes only. BREXX's `CONSOLE` function, which issues operator commands, needs RAKF `FACILITY SVC244` or `DIAG8CMD`, so ordinary TSO users can no longer shut the system down through it. A JES2 command card in an internal-reader job is refused: "a `/*$VS` card does not help either: `INTRDR ... AUTH=0` in JES2PM00" (`sysgen/documentation/MVSLOVERS_SMP_PLAN.md:905-916`; `sysgen/jcl/sysgen02.jcl:102, 186-187`). That is documentation, not a test, and it says nothing about SVC 34 issued directly.
- **Not covered:** JCL command statements in a submitted job, and SVC 34 issued directly by an unauthorized program. They are negative tests (design only, EXP-007). If either lets an ordinary user START a procedure, that user gets an STC/STCGROUP address space with SVC244 and `DATASET * ALTER`: **that would meet OSE-007's escalation trigger and is reported privately first.** *[Updated 2026-12-01 (EXP-007, `2026-12-01-exp007-unprivileged-start.md`; identity audit UD-5; threat model T-13): EXP-007 has run. Not started: SVC 34 from an unauthorized program (7a); JCL command statements through TSO SUBMIT or the internal reader (7b, 7c), which prompted the operator with `IEF166D` (answered N); a `/*$VS` card after the JOB statement (7d). **Started:** a `/*$VS` card ahead of a job on the internal reader (7e). This met the escalation trigger, was reported privately first, and the human recorded it as an upstream issue (UD-5)]*

## X-6 Conflicting sources (escalation trigger: recorded, human review asked)

- **TSO SUBMIT identity.** OSE-007 M-8 reads the pinned ZP60034 source: a job SUBMITted from TSO gets the submitter's `USER=` and password. The same Sysgen tree's setup notes say "a job SUBMITted from TSO has no RAKF user" (`sysgen/documentation/MVSLOVERS_SMP_PLAN.md:907-909`). The note may predate ZP60034 in Sysgen, or describe a job that already had an identity keyword, or ZP60034 may not be active. OSE-007 experiment E-5 decides. Until then M-8 stays "documented from the exit's source, not observed", and PM-B must not rely on TSO SUBMIT for identity.
- No other conflict was found.

## X-7 Further observation

`ASXB` has `ASXBPSWD`, "user's logon password. If blank, not required" (`amodgen/IHAASXB.macro:54-55`). No pinned source reads or writes it (searched: RAKF, Sysgen, UFSD, HTTPD, FTPD, mvsMF, libc370). Whether the guest fills it, and whether a problem-state program can read it (ASXB is expected in LSQA, key 0, a hypothesis; fetch protection is the question), is unknown. If it is filled and readable, every process in a PM-A or PM-C address space can read its owner's password. EXP-005 counts non-blank bytes; it never prints the field.

## X-8 Unknowns and the experiment that resolves each (acceptance 5)

Designs are in `docs/research/experiments/`. All run in M2, on disposable leased images only, after human approval; none ran.

| # | Unknown | Experiment |
|---|---|---|
| U-1 | Subtask creation time, per-task private storage, concurrent capacity in one address space | EXP-001 |
| U-2 | Address-space creation time by START, common/private storage per address space, maximum concurrent address spaces | EXP-002 |
| U-3 | Whether two programs in one address space get separate module copies (non-reentrant modules) and separate runtimes; whether one task can read and write another's storage (expected: yes) | EXP-003 |
| U-4 | What an ABEND, a DETACH and a memory termination free: subpools, ENQs, DCBs, libc GRT/CRT, common storage | EXP-004 |
| U-5 | ACEE location and key on MVS/CE (OSE-007 E-1); `ASXBPSWD` filled and readable | EXP-005 |
| U-6 | Whether the running system shows any evidence of cross-memory facilities (read-only; no DAS instruction issued). It can find contrary evidence, not prove absence | EXP-006 |
| U-7 | Whether an ordinary user can START a procedure through SVC 34 or a JCL command statement (negative; escalation if yes) | EXP-007 | *[Updated 2026-12-01 (EXP-007, `2026-12-01-exp007-unprivileged-start.md`; identity audit UD-5; threat model T-13): resolved by EXP-007: yes, through a `/*$VS` card on the internal reader (UD-5)]*
| U-8 | Whether keys 9–15 can isolate tasks of one V=V address space | EXP-008: phase A settles the prerequisites from documentation (a supported pre-dispatch key mechanism, key validity, per-2 KB storage-key reads with `LRA` + `ISK` held under `PGFIX` through the accesses, observing the accessing PSW key, calibrating the SDWA error PSW and protection code); phase B measures, only if phase A succeeds, with a test-only authorized program and **human approval before it is built and before it runs** |
| U-9 | TSO SUBMIT identity (X-6) | OSE-007 E-5 |

## X-9 What this means for OSE-010 (hypotheses)

1. Start M2 with PM-C: one user's address space, processes as subtasks running synchronous external load modules. Measure before choosing anything else (spec §5).
2. Multi-user OSE needs PM-B or PM-C with a trusted launcher. Either way that is new authorized code, in addition to the M-5 SVC; the human decides (spec §3.2). *[Updated 2026-12-01 (EXP-007, `2026-12-01-exp007-unprivileged-start.md`; identity audit UD-5; threat model T-13): any such launcher must assume that ordinary users can START it]*
3. Ported programs must not use the shared libc370 state G-5..G-7 from more than one thread, or the libc370 maintainers fix it upstream (human's call; no upstream contact from OSE).

## Rework after review r1 — 2026-12-01

Review r1 (`46567ab`) found R08-1..R08-6. Corrected in place above, because this note had not been reviewed or merged:
- **R08-1.** Macro absence is no longer stated as OS absence (X-1, PM-B, X-8 U-6). EXP-006 can now only report contrary evidence or "none found".
- **R08-2.** X-3 was re-derived with scanner v2. G-6 now includes `inuse`, G-9 the float limit objects, the dynalloc tables and `aday`, and the new G-10 the exported pointers. The `clibary` row is corrected: `lib` is in an inactive branch.
- **R08-3.** Separate module copies and runtimes for two programs are hypotheses for EXP-003 (X-2, X-3). PM-C's lack of isolation is stated as a limitation, not as POSIX behaviour.
- **R08-4.** PM-B now carries the PROD default and the unresolved partial-card cases from OSE-007.
- **R08-5.** U-8 has a conditional design, EXP-008, with a human gate.
- **R08-6.** The C99 attribution is removed.

**Sweep.** Every sentence of this note, EXP-001..008, the card's handoff and the status entry was re-read for the same four kinds of claim:
- absence or exclusivity stated as fact;
- separate copies or runtimes assumed;
- identity outcomes stated without the PROD and partial-card cases;
- normative claims not in the cited source.

Other changes the sweep made:
- X-5's "the route to START" became "the documented macro route";
- the ATTACH operand effects, MODESET's authorization, the ENQ STEP scope, PM-A storage sharing, the storage keys (PM-A, PM-B, X-7) and PM-B cleanup are now labelled as hypotheses or untested;
- PM-C identity now separates a TSO address space from a launcher-started one;
- EXP-003 step 4 no longer states its hypothesis as fact.

The status entry of 2026-12-01 states the macro finding as an OS fact, so it gets a superseded marker; it was appended, not rewritten. The same wording also appears in the merged OSE-007 audit's control-block table ("Cross-memory services | absent … Only SRBs reach another address space"). That file is outside this card's allowed files, so the human decides whether a follow-up qualifies it.

## Rework after review r2 — 2026-12-01

Review r2 (`ba9a486`) closed R08-1..6 and found R08-7: EXP-008 assumed that an ATTACH ECB lets the driver change a child's `TCBPKF` before dispatch, and it treated access success as a measurement of a block's key. The pinned macros support neither.

- EXP-008 is redesigned. Phase A settles prerequisites P8-1..P8-3 from documentation, with no code. Phase B runs only if phase A documents a supported mechanism. It uses only that mechanism, never patches a control block, reads keys with ISK/ISKE in a gated authorized helper, and records accesses only as permitted or refused.
- PM-A's isolation bullet no longer says that "authorized ATTACH operands" could set keys. No ATTACH or MODESET operand in maclib370 assigns a key from 9 to 15. *[Superseded 2026-12-01 (R08-8): MODESET `KEYADDR=`/`EXTKEY=` switch the current PSW key with `SPKA`; no operand assigns a new task's key. Current: PM-A isolation bullet, EXP-008.]*
- X-8 U-8 describes the two phases.

The r2 review notes that the 62 count is of declaration occurrences, including inactive `#if` branches, not of distinct live objects. X-3's method paragraph already says both branches are counted. Its "62 … objects" wording is clarified below.

## Rework after review r3 — 2026-12-01

Review r3 (`4626ce7`) closed R08-7 and found R08-8 and R08-9 in EXP-008.
- **R08-8.** MODESET's `KEYADDR=` path (`MODESET.macro:209-248, 341-342`) and `EXTKEY=` path (`:117-159`) issue `SPKA`, so they change the current PSW key. EXP-008, PM-A and U-8 now say exactly that: these paths switch the PSW key of running code, but assign no task key before first dispatch. They are part of phase A's inventory, and phase A also records whether a PSW-key switch around code regions is worth a separate evaluation. The r2 rework line above carries a superseded marker.
- **R08-9.** Storage keys are read per 2 KB block with `LRA` then `ISK` under `PGFIX`, as the pinned dump code does (`AMDSADM2.macro:2411-2423`), and never with `ISKE`. The accessing PSW key is a separate prerequisite, P8-4:
  - for a refused access, it comes from `SDWAEC1`;
  - for a permitted access, it comes from `IPK`, if a problem-state child may issue it;
  - `TCBPKF` is recorded only as context.

  Pages are obtained with `BNDRY=PAGE` so both 2 KB halves are measured. A permitted access with an unknown PSW key counts as not decisive.

## Rework after review r4 — 2026-12-01

Review r4 (`05c8f44`) closed R08-8 and R08-9 and found R08-10 and R08-11 in EXP-008.
- **R08-10.** The page fix is now held from the first key reading through the last access. Keys and real addresses are measured again afterwards and must be unchanged. The returned `GETMAIN` range is checked rather than assumed aligned, and every intersecting 2 KB block is measured. A wrong allocation key, an incomplete measurement or a change between readings is a setup failure, not an isolation result.
- **R08-11.** The new prerequisite P8-5 calibrates, with a fault of known cause, which SDWA error PSW is valid (`SDWACTL1`/`SDWAKEYA` BC-mode or `SDWAEC1`/`SDWAKEY1` EC-mode, `IHASDWA.macro:71-77, 148-162`), and which `SDWAICD1` value (`:188-191`) marks a protection exception *[Superseded 2026-12-01 (R08-13): the code comes from the selected copy's own field, `SDWAINTA` (BC) or `SDWAICD1` (EC); see EXP-008 P8-5.]*. A refusal counts as isolation evidence only with that copy and code.

X-8 U-8 is updated to match.

## Rework after review r5 — 2026-12-01

Review r5 (`c330353`) closed R08-10 and found R08-12 in EXP-008's calibration. P8-5 now fixes the calibration in three ways:
- **Key, independently of the SDWA:** the helper sets the PSW key itself with `MODESET KEYADDR=` and confirms it with `IPK`, for two keys.
- **Cause:** a refused/permitted pair with the same store on a resident, measured, non-low address shows that the refusal comes from key protection.
- **Ambiguous copies:** a copy is valid only if it shows both confirmed keys. If both copies are valid, they must agree; if neither is, the calibration fails and every refusal is not decisive.

Every later refusal also needs a permitted control access to the same range with the matching key.

## Rework after review r6 — 2026-12-01

Review r6 (`cd0abcd`) closed R08-12 and found R08-13: the calibration used the EC-mode code field `SDWAICD1` even with the BC-mode PSW copy. EXP-008 now reads the interruption code from the selected copy's own field (`SDWAINTA`, `IHASDWA.macro:81-82`, for BC; `SDWAICD1`, `:187-191`, for EC). It records both fields for every fault, and requires the codes to agree when both copies are valid. The r4 rework line above carries a superseded marker.

## Rework after review r7 — 2026-12-01

Review r7 (`45cb120`) found R08-14: the two code fields have different widths. EXP-008 now compares each copy's whole 2-byte field (`SDWAINTA`, `IHASDWA.macro:81-82`; `SDWAINC1`, `:187-191`, whose second byte is `SDWAICD1`) only with its own calibrated value. Across copies, only the low byte of `SDWAINTA` is compared with `SDWAICD1`, and only if the calibration showed they correspond.

## Rework after review r8 — 2026-12-01

Review r8 (`363c4e9`) found R08-15: EXP-008 P8-5 had conflicting rules for two valid SDWA copies whose calibrated codes differ. Now consistency is required per copy, across both calibration faults; an inconsistent copy is not valid. Different BC and EC values do not invalidate the two-copy case. The decisive conditions follow that rule. The EXP-008 r4 revision line that named `SDWAICD1` alone carries a superseded marker.

## UD-5 cross-reference — 2026-12-01

X-1's START row, PM-B's creation and identity bullets, X-5, U-7 and X-9 item 2 were written before EXP-007. They now carry inline update markers pointing to EXP-007, identity audit UD-5 and threat model T-13. Their original wording is kept. The human accepted this cross-reference on 2026-12-01 without a separate review round. It is a documents-only pointer to findings that were independently reviewed (EXP-007 r3 VERIFIED).
