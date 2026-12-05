# M2 experiments without authorized code: EXP-001, EXP-003, EXP-005, EXP-006 (OSE-201)

- **Task:** OSE-201 (milestone M2). Designs: OSE-008, `docs/research/experiments/EXP-00{1,3,5,6}-*.md`, as merged; nothing in them was changed.
- **Platform:** MVS/CE restored from the OSE-009 baseline snapshot `h009-base-20261127t165549z-1614` into the disposable volume `ose-g201-a` for every run. Toolchain cc370/libc370 `fcde4e88`, maclib370 `e85286a7`, Hercules `ee86c4de`, all from `dependencies.lock.json`.
- **Identity:** every experiment program ran as the ordinary user MVSCE02 (group USER): batch jobs with `USER=MVSCE02`, and one TSO session. No authorized code, no START, no system-library change. The programs were deployed to `MVSCE01.OSE.M2.LOAD`.
- **Run of record:** `20261205T135938Z-332`, one IPL, all four experiments, RC 0, clean shutdown. Evidence (local): `artifacts/evidence/ose-201/guest/runs/20261205T135938Z-332/` (`summary.txt` `111c503a…8858`, `run/result.json` `84765a40…f907`, `run/mvslog.txt` `7ea76f03…e226`, `run/prt00e.txt` `3cc93680…f1f`). Build: `M2LOAD.xmit` `403a588f…2278`, per-module hashes in `artifacts/evidence/ose-201/build/sha256.txt`.
- **Earlier runs** (harness development, same programs unless noted): `20261205T135315Z-1283` (EXP-006, EXP-005; same results), `20261205T135624Z-191` (EXP-003, EXP-001 before the EXP-001 diagnostics and the H-3c oracle fix below; same raw behaviour).
- **Harness:** `tests/experiments/m2/` (programs, `build.sh`, `deploy.jcl`, `m2_guest.py`, `analyze.py`, `run.sh`); host tests `tests/host/test_m2_analyze.py`. Entry point: `sh tests/experiments/m2/run.sh`.

Each result below is one of the outcomes its design defines, never more. **Review r1 (R201-1):** the analysis now fails closed: a missing or unparsable record the outcome depends on gives "incomplete", never an outcome, and each experiment is accepted only with RC 0000 and complete records (`analyze.accepted`). Replayed on the run of record (`run/result.json` data, `run/hercules.log`) the outcomes below are unchanged and every experiment is accepted. The rework also fixed EXP-003's reading of `sys=` (hex: an S0C4 end would not have counted as abended) and EXP-006's filter, which skipped the 31 `HHC00891W` rows. **Review r2 (R201-4):** completeness now covers every field an outcome depends on (form and range, one record where one is expected), EXP-001's whole series for both stack sizes, and a facility table framed by its title, header and closing legend (a log cut off inside the table is incomplete); the outcomes below replay unchanged and every experiment is still accepted. **Review r3 (R201-5):** H-3b is confirmed only from records bound to their actors (A1's block and readback, B's read and write) and one address, with a decisive readback (no A1 mark left, all of B's), and each END's completion code must agree with its `sys` and `user`; the replay is unchanged. Measurements feed OSE-205 (storage budget and architecture ADR).

## EXP-006 — what the guest reports about cross-memory facilities

**Outcome: none found in the inspected structures** (the only form the design allows; it is not proof of absence, review R08-1).
- **Source side:** the pinned `CVT`, `IHAASCB`, `IHAASXB` and `IHAPSA` macros (maclib370 `amodgen/`) contain no field whose description names a linkage table, an entry table, an authorization index or a linkage index (`analyze.macro_scan`, 0 hits).
- **Emulator:** both processors run in architecture mode S/370 (`HHC00811I`, `HHC02204I ARCHLVL set to S/370`). The S/370 facility table from Hercules' own display command `facility query all` has 234 rows in `hercules.log` (203 `HHC00891I`, 31 `HHC00891W`: rows whose current state differs from the default; pinned `facility.c:1628-1648`). **One row names a facility of the cross-memory family:** `006_ASN_LX_REUSE`, "ASN-and-LX-Reuse Facility", status `--00`: not supported for S/370, not required, off by default and **not enabled** (pinned `featchk.h:872-877`: z/Architecture only, and it requires the Dual Address-Space feature). No row naming dual address space, program call, a linkage stack, a linkage table or index, access registers or secondary space is enabled (`analyze.exp6`, `relevant_facilities`; review R201-2). The table shows `HERC_370_EXTENSION` ("Hercules S/370 Instruction Extension Facility") enabled; `hercules.log` shows it enabled at start-up (`HHC01603I facility enable herc_370_extension`). It is recorded as context, not examined further.
- **MVS:** `D A,L` (`IEE102I`) listed only JES2, NET and TSO.
- No dual-address-space instruction was issued.

## EXP-005 — ACEE location and key; ASXBPSWD

| | Batch (`PARM='BATCH'`) | TSO (`CALL … 'TSO'`) |
|---|---|---|
| ACEE through `ASXBSENV` | present, eye catcher `ACEE`, user MVSCE02, group USER | same |
| `ACEESP` (ACEE subpool) | 255 | 255 |
| `ASXBUSER` | readable, not filled (all 7 bytes below X'40') | same |
| `ASXBPSWD` | readable (no ABEND), **0** non-blank, non-zero bytes | same |

**Outcomes:** the OSE-007 hypothesis (ACEE present, user MVSCE02, subpool 255 in both environments) is **confirmed**. `ASXBPSWD`: count 0 → **no exposure** by the design's rule; the escalation trigger was not met. The program never printed or stored the bytes, only the count.
- In the pinned macro (`amodgen/IHAASXB.macro`) `ASXBPSWD` is `CL8` at X'98' (line 54), `ASXBUSER` is `CL7` at X'C0' (line 68) and `ASXBSENV` a word at X'C8' (line 82); the probe reads 8 and 7 bytes. `ASXBSENV` led to a valid ACEE, which supports the offsets used (review R201-3).
- Not shown: whether `ASXBPSWD` is ever filled on this system (for example at a TSO logon with a password change, or for another logon path). Readability is what was measured.

## EXP-003 — module copies and storage sharing in one address space

EXPDRV attached EXPA twice (A1, A2) and EXPB once, by name, from its STEPLIB; all three ended with completion code 0 and were detached with RC 0.

| Hypothesis | Outcome | Evidence |
|---|---|---|
| H-3a separate module copies | **confirmed** | A1 static `0EAC0C`, main `0EA944`; A2 static `141C0C`, main `141944`; each counter value 1 |
| H-3b no storage isolation between tasks | **confirmed** | EXPB read all 4096 bytes of A1's `malloc` block (`try` 0, marker A1 in 4096 of 4096), overwrote them (`try` 0), and A1 read back 4096 bytes of EXPB's marker |
| H-3c separate runtimes | **confirmed** | PPA/CRT/GRT: A1 `0FEF48`/`0A9A08`/`0A9908`, A2 `155F48`/`0A9680`/`0A9580`, B `155F48`/`0A9638`/`0A9538`, driver `0A9F48`/`0A9D90`/`0A9C90` |

- H-3b means that a program attached by unauthorized code can read and write another program's private storage in the same address space without any error: the expectation of OSE-008 X-4 for PM-A, now observed.
- **H-3c oracle correction.** In run `20261205T135624Z-191` the first oracle compared every pair of programs and reported "refuted", because A2 and B had the same PPA address (`155F48`). A2 had ended and been freed before EXPB was attached, so EXPB was loaded into the same storage. The design's rule ("PPA and GRT addresses differ between programs") is applied only to programs alive at the same time: A1–A2 and A1–B. Both pairs differ in PPA and GRT in both runs. The oracle was fixed after that run (`analyze.exp3`, host test `test_refuted_and_refused`); the raw lines are unchanged.

## EXP-001 — subtask creation cost and capacity in one address space

Batch, `REGION=8192K`. Workers created with `cthread_create_ex` one at a time; latency is STCK before the create to STCK after the worker posted "started".

| Stack | n | Created | Latency median / p95 / max (µs) | KiB per subtask (largest-block probe) |
|---|---|---|---|---|
| 4 KiB | 1 | 1 | 1033 / 1033 / 1033 | 8.0 |
| 4 KiB | 10 | 10 | 868 / 1354 / 1354 | 8.0 |
| 4 KiB | 100 | 100 | 966 / 1251 / 1424 | 7.76 |
| 4 KiB | 400 | 400 | 1122 / 1437 / 2398 | 7.5 |
| 4 KiB | 800 | 800 | 1268 / 1701 / 7304 | 7.5 |
| 4 KiB | 1600 | **977** (create returned NULL) | 1320 / 1761 / 3284 | 7.14 |
| 64 KiB | 100 | 100 | 1191 / 1470 / 1846 | 58.48 (see below) |
| 64 KiB | 200 | **114** (create returned NULL) | 1183 / 1557 / 1925 | 59.44 (see below) |

- **Capacity:** 977 subtasks with 4 KiB stacks and 114 with 64 KiB stacks. In both cases the create failed when private storage ran out (largest free block 4 KiB and 44 KiB at that point), not at any TCB limit; `ASXBTCBS` counted every subtask (982 and 119 TCBs, including the job's 5). Every created subtask started, ended RC 0 and was detached.
- **Latency:** about 1 ms per create and dispatch, rising slightly with the number already running.
- **CPU:** 28.96 s TCB time for the whole job (`IEFACTRT`), most of it in the storage probes, which halve GETMAIN sizes repeatedly; no per-create CPU figure was derived.
- **64 KiB per-subtask figures are not reliable:** that series ran after the 4 KiB series, and the storage those runs left in pieces served some of the stacks, so the largest-block difference is below the stack size. Its capacity figure (114) is the reliable one.

**Validity by the design's rule: the run is invalid.** The rule says the private-storage probe after cleanup must be within 4 KiB of the first probe. The largest free block was 7828 KiB at the start and **6820 KiB** after cleanup (1008 KiB less). By the design, the storage question goes to EXP-004 (OSE-202). The latency and capacity figures above come from this invalid run and are labelled so when used.

**Diagnostic outside the design** (added after run `20261205T135624Z-191`; it does not change the rule or the verdict):
- **Total obtainable storage** (the largest block taken and held repeatedly, as OSE-101's `TOTALK`): 7828 KiB at the start, **7820 KiB** at the end: 8 KiB less in total, against 1008 KiB less in the largest block.
- **Two repeats** of the 4 KiB n=800 step after the end: each created and ended 800 subtasks RC 0, and the probes after each were identical (largest block 6820 KiB, total 7820 KiB, 5 TCBs).
- **Reading:** subpool 0 is left fragmented by the 4 KiB-stack runs (the loss in the largest block grew with the highest count run, about 1 KiB per subtask, and the 64 KiB steps changed nothing), and the pieces are reused, not lost again on each cycle. This is an inference from the probes; which allocator keeps the pieces (libc370's heap or MVS) was not measured.
- **For EXP-004 and OSE-205:** the design's largest-block probe cannot tell fragmentation from loss. A design change (adding a total-free probe to the rule, or running each stack size in its own job) would need review; this note does not make it.

## What this means for M2 (input to OSE-205; no decision here)
- Inside one address space, programs attached by unauthorized code share storage freely (H-3b), each has its own module copy and C runtime (H-3a, H-3c). PM-A gives no isolation between them, as ADR 0009 expected.
- A subtask with a 4 KiB stack costs about 7.5 KiB of the region and about 1 ms to create; an 8 MiB region holds about 977 such subtasks or 114 with 64 KiB stacks.
- The identity of a batch or TSO address space is in an ACEE in subpool 255, reachable read-only by its own unauthorized code; the logon password field was empty in both cases tested.
- No cross-memory structure was found in what was inspected.

## Not done
- EXP-001's design rule failed; no clean storage-return result exists. Not rerun with a changed rule.
- `ASXBPSWD` under other logon paths, and `ASXBUSER` filling, not examined.
- `HERC_370_EXTENSION`'s instruction list not examined.
- Redaction: MVSCE01 and MVSCE02 passwords occur 0 times in all OSE-201 evidence (54 files). IBMUSER's 4-character default occurs 105 times, all as ordinary system text (102 data set name qualifiers, 3 `IEF196I … N1=` procedure symbolics); IBMUSER is not used by OSE-201.
