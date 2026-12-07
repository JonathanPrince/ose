# EXP-008 Phase A: can storage keys 9–15 isolate tasks of one address space? (OSE-206)

- **Task:** OSE-206 (milestone M2). Design: `docs/research/experiments/EXP-008-task-key-isolation.md` (OSE-008, reviewed r9). This note is the design's Phase A result: prerequisites P8-1 to P8-5, settled from documentation and source only. No code was written, no guest was used, and nothing was run.
- **Approval:** the human approved EXP-008 in advance on 2026-12-05, including Phase B. The approval does not change Phase A's rule: Phase B goes ahead only if P8-1, P8-2 and P8-3 are met with documented evidence.
- **Result: P8-1 is not met.** No supported mechanism was found, in the sources examined, that gives a task in a V=V address space a key from 9 to 15 before its first dispatch. That is not proof that none exists (R08-1). **Phase B is not run. PM-A stays single-user, and U-8 is recorded as "no supported mechanism found in the sources examined".**

## Sources examined

| Source | Pin or identity | Used for |
|---|---|---|
| maclib370 `maclib/`, `amodgen/` | commit `e85286a7` (`dependencies.lock.json`) | `ATTACH`, `MODESET`, `SYNCH`, `CHANGKEY`, `GETMAIN`, `FREEMAIN`, `CIRB`, `TESTAUTH`, `ESTAE`, `PGFIX`, `PGFREE`, `IHASDWA`, `IKJTCB`, `AMDSADM2`; every member that issues `SPKA` or `IPK` or names `TCBPKF` |
| Hercules (SDL hyperion) | commit `ee86c4de` (`dependencies.lock.json`) | `control.c` (`IPK`, `SPKA`, `ISK`), `ipl.c` (control registers at CPU reset), `feat370.h`, `esa390.h` |
| IBM GC28-0628-3, *OS/VS2 System Programming Library: Supervisor*, Release 3.8, 4th ed., Aug 1979 (with TNL GN28-4978, Sep 1981) | bitsavers `pdf/ibm/370/OS_VS2/Release_3.8_1978/`; sha256 `bc315bc0…271e7b` | ATTACH restricted operands, MODESET, SYNCH, CHANGKEY, GETMAIN/FREEMAIN `KEY=`, PGFIX, TESTAUTH |
| IBM GC28-0683-3, *OS/VS2 MVS Supervisor Services and Macro Instructions*, Release 3.7, Sep 1983 | bitsavers `…/Release_3.7_1976/`; sha256 `53f8ae57…c835` | protection key of ESTAE exits; no key operand beyond the SPL's |
| IBM GC28-0984-1, *OS/VS2 MVS Overview*, May 1980 | bitsavers `…/Release_3.8_1978/`; sha256 `f6632859…8e37` | storage protect key assignment (Figure 2.3) |
| IBM GC28-0692-4, *OS/VS2 MVS JCL*, Release 3.8, May 1979 | bitsavers `…/Release_3.8_1978/`; sha256 `6c706f2a…a6f5` | searched for protection or storage key rules; none found |

The IBM manuals are scanned PDFs with an OCR text layer. They are kept locally under `artifacts/cache/ibm-docs/` (not committed). Pages are cited as the printed page, with the PDF page in brackets. No MVS 3.8j supervisor source (for example the ATTACH, dispatcher or NIP modules) was available. The MVS/CE image's own control-register settings were therefore not read (see P8-4).

## P8-1: a supported way to give a task a key from 9 to 15 before its first dispatch (V=V)

**Not met.** Every key-related interface found is listed below, with what it changes:

| Interface | What it changes | Who may use it | Source |
|---|---|---|---|
| `ATTACH KEY=PROP` / `KEY=ZERO` | The new **task's** key: copied from the attaching task's `TCBPKF` (PROP), or zero (ZERO). No other value. | `KEY=` is restricted to supervisor mode or a system key; otherwise the default, PROP, applies | GC28-0628-3 pp. 127-128 [143-144] (syntax p. 127, `KEY=` explanation p. 128); `ATTACH.macro:7, 78-79` |
| Job step key assignment | V=V users run in key 8. Keys 9–15 are assigned to V=R users, one key per V=R user (each V=R user needs its own key) | System assignment, not an interface | GC28-0984-1 p. 2-5 [35], Figure 2.3 |
| `MODESET EXTKEY=` / `KEYADDR=` (inline `SPKA`) | The **current PSW key** of the issuing code, until changed again. Not a task key. | Inline form: supervisor state only. SVC form: supervisor state, key 0–7, or APF | GC28-0628-3 p. 173 [189]; `MODESET.macro:117-159, 209-248` |
| `ESTAE ...,BRANCH=YES,KEY=SAVE` / `KEY=0`–`15` | The **current PSW key** around the branch entry: `SPKA` to key 0 for the call, then either the saved key (`IPK` before, `KEY=SAVE`) or the specified key 0–15 (`SPKA`) on return. Not a task key. | Supervisor-state callers (branch entry); `KEY=` is required if the caller is not in key 0 | GC28-0628-3 pp. 152-153 [168-169]; `ESTAE.macro:332-347` |
| `SYNCH ep,KEYADDR=` (`STATE=PROB`) | Runs a program under a **new PRB of the same task** with the given PSW key; without `KEYADDR` "the key in the TCB is used". Not a task key. | Issuer must be in supervisor state, a system key, or APF-authorized | GC28-0628-3 p. 268 [296]; `SYNCH.macro` (APARs OZ24619, OZ30455) |
| `CHANGKEY` (branch entry, IEAVCKEY via `CVTCGK`) | The **storage key** and fetch-protection bit of whole pages "obtained by GETMAIN in page multiples from problem program subpools". The manual's own example uses `KEY=10`. Not a task key. | Supervisor state, key 0, local lock held; branch entry only | GC28-0628-3 pp. 133-134 [149-150], p. 81 [97]; `CHANGKEY.macro` |
| `GETMAIN`/`FREEMAIN ...,KEY=,BRANCH=YES` | The **storage key** of new storage, in subpools 227–231 and 241 only; 229 (fetch-protected) and 230 (not) are private, task-related, freed at task end | Key 0 branch-entry callers | GC28-0628-3 pp. 81-82 [97-98]; `GETMAIN.macro:63-70, 285-298` |
| `CIRB KEY=PP` / `KEY=SUPR` | Key of an IRB exit routine: problem program key or supervisor key, not a chosen value | Restricted | GC28-0628-3 p. 134 [150]; `CIRB.macro:3, 15-16` |
| `ESTAE` exits | Run with the key of the routine that set them up, if that key is 8–15 | — | GC28-0683-3 [61] |

- **Only a V=R job step gets a key from 9 to 15**, and with `KEY=PROP` all its subtasks inherit that key. The key is therefore per region, not per task, and it is not V=V. Inside one V=V address space every task inherits key 8 (or gets 0) at ATTACH.
- **`TCBPKF`** is the task's key field (`amodgen/IKJTCB.macro:158-161`). No source documents storing into it as a way to set a task's key, and the design forbids it.
- **ATTACH's `ECB=`** still gives no start barrier (design, unchanged). `ATTACH DISP=NO` creates a non-dispatchable subtask (GC28-0628-3 p. 128 [144]), but no source found documents a supported way to change the new task's key while it is held. This was not pursued further.

**The PSW-key-per-code-region alternative** (recorded, as the design asks). `SYNCH ...,KEYADDR=k,STATE=PROB` is a documented, authorized way to run a problem-state routine with PSW key k, inside the same task, and `CHANGKEY` or `GETMAIN KEY=` can give that routine's pages key k. This is a different mechanism from task keys. It would make the authorized code that switches keys a trusted monitor for every entry and exit (SVCs, interrupts, ESTAE and other exits, and services that take the key from `TCBPKF`, such as `MODESET EXTKEY=TCB` and `SYNCH`'s default). An audit of such a design would also have to cover every supervisor-state path that sets a PSW key on return from a service, such as `ESTAE BRANCH=YES,KEY=` (which sets the saved or the specified key after the call). Whether it is worth a separate evaluation is a decision for OSE-205 and the human. **Inference, not established:** isolation between two trust domains in one address space would then depend on every system path honouring the switched key, which none of the sources examined describes.

## P8-2: keys 9–15 valid for V=V private storage and as V=V PSW keys

**Not met as stated. The storage half is documented, the PSW-key half is not.**
- **Storage:** `CHANGKEY` and `GETMAIN KEY=` (subpools 229, 230) give private pages a key chosen by key-0 code. Neither manual limits the value to V=R regions, and the CHANGKEY example uses key 10 (GC28-0628-3 pp. 82, 133-134).
- **PSW key:** the system's documented assignment gives V=V users key 8 and keeps 9–15 for V=R users (GC28-0984-1 Figure 2.3). Authorized code can still set any PSW key with `MODESET` or `SYNCH KEYADDR=`. No source found documents running a V=V task in key 9–15 as supported.

## P8-3: reading the storage key of each 2 KB block

**Method documented; the residency limit is now documented.**
- **Method:** `LRA` then `ISK` per 2 KB block, in supervisor state, as the pinned dump code does (`AMDSADM2.macro:2411-2423`). On Hercules, `ISK` is privileged (`control.c:1377`). The S/370 build has basic (2 KB) storage keys (`feat370.h:32`), so `ISK` returns the key of the 2 KB block. Never `ISKE`.
- **Residency (OSE-007 P-5):** "PGFIX does not prevent pages from being paged out when an entire virtual address space is swapped out of real storage. Consequently, the user of PGFIX cannot assume a constant real address mapping for fixed virtual areas in most cases" (GC28-0628-3 [100], Real Storage Management). A fixed page can therefore move to another frame across a swap. The design's rule (repeat `LRA` + `ISK` after the accesses and require identical real addresses and keys) is necessary, not just a precaution. This also answers OSE-007's P-5 question for swaps.

## P8-4: observing the child's PSW key at the access point

**(b) is not established.**
- On Hercules, `IPK` in problem state raises a privileged-operation exception unless CR0's extraction-authority bit (X'08000000') is set (`control.c:1348-1366`, `esa390.h:347`).
- `SPKA` in problem state is allowed only if CR3's key-mask bit for that key is set (`control.c:5006-5030`).
- At CPU reset, CR0 has only the external-interruption masks (`ipl.c:734-735`).
- Whether MVS 3.8j later sets either bit could not be read: no supervisor source was available.
- (a), the SDWA error PSW, and (c), `TCBPKF` as context, are unchanged from the design.

**Not a security result:** nothing found lets unauthorized code change its own key. The CR3 key mask under MVS 3.8j was not read, so problem-state `SPKA` is "not established either way", not "permitted".

## P8-5: which SDWA error PSW is valid, and the protection-exception code

**Not settled in Phase A.** No documentation was found, in the sources above, saying which SDWA PSW copy MVS/CE fills for a program check in a V=V task. The design's calibration in Phase B would have decided it. Because Phase B is not run, this stays open, and it is moot for EXP-008.

## What this means (input to OSE-205; no decision here)
- **PM-A stays single-user.** Tasks of one address space cannot be given different keys from 9 to 15 by any supported interface found. U-8 remains "no supported mechanism found in the sources examined".
- **Any separation of trust domains inside one address space** would need the PSW-key-per-code-region design above (authorized `SYNCH KEYADDR=` or `MODESET`, plus `CHANGKEY` or `GETMAIN KEY=` storage), with a trusted switching monitor. That is a new design, not EXP-008.
- **Separation by address space** (PM-C) needs none of this: each address space has its own private area. EXP-002 measured its cost (OSE-202).
- **For any future key reading under PGFIX:** real addresses can change across a swap (P8-3).

## Not done
- MVS 3.8j supervisor source (ATTACH, dispatcher, NIP) was not examined: not available among the pinned sources. CR0 bit 4 and the CR3 key mask under MVS 3.8j were not read.
- IBM System/370 *Principles of Operation* was not examined; instruction behaviour was taken from pinned Hercules.
- Phase B: not run (P8-1 not met). No authorized code was written.
