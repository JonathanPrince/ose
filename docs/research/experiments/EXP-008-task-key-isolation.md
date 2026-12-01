# EXP-008 — Can storage keys 9–15 isolate tasks of one address space? (conditional)

Resolves: execution-model audit U-8 (PM-A for more than one user; reviews R08-5, R08-7, R08-8, R08-9). Platform: MVS/CE guest, disposable image, lease held.

**Gate.** Phase B needs a test-only authorized program in an APF-authorized library on the disposable image. Spec §3.2 forbids new authorized code until reviewed, so **the human approves before that program is written, and again before it runs**. The experiment is worth running only if the human wants PM-A or PM-C to separate more than one trust domain inside one address space. Until then U-8 stays open, and X-4 treats PM-A as single-user. Phase A needs no code and no guest.

## What the pinned source establishes, and what it does not
- **No macro operand gives a new task a key from 9 to 15 at creation.** ATTACH accepts only `KEY=PROP` and `KEY=ZERO` (`maclib370 maclib/ATTACH.macro:7, 78-79`).
- **MODESET can change the current PSW key, not a task's key.** `KEY=` accepts only `ZERO` and `NZERO` (`maclib/MODESET.macro:30`). Two other paths do take a key:
  - `KEYADDR=` loads a key byte from the caller's work storage and issues `SPKA` (`:209-248, 341-342`);
  - `EXTKEY=TCB` (and the RB variants) take a key from `TCBPKF` or an RB and issue `SPKA` (`:117-159`).

  Both change the **PSW key of the code that issues them**, for as long as it runs. Neither sets a new child task's `TCBPKF` before the child's first dispatch, so neither meets P8-1 by itself. Whether MVS/CE accepts a V=V PSW key from 9 to 15 at all is P8-2.
- **ATTACH's `ECB=` is not a start barrier.** The macro stores the ECB address in the parameter list (`ATTACH.macro:217-222`). Nothing in it makes the child wait before its first instruction, and a child must already be dispatched to issue WAIT. Changing a child's key "before dispatch" therefore has no supported synchronization point at the pin.
- **`TCBPKF` is the task's key field** (`amodgen/IKJTCB.macro:158-161`). The macro does not document storing into it as a way to change a task's key, and this design must not do so.
- **Access success does not measure a key.** A permitted fetch or store says only that the access was allowed. It says neither which key the storage has nor which key the accessing code ran with.

## Phase A — prerequisites (documentation and source only; no code, no guest)
| # | Prerequisite | How it is settled | If it fails |
|---|---|---|---|
| P8-1 | A **supported** interface that creates a task, or gives a task its key, from 9 to 15 **before its first dispatch**, in a V=V address space | Inventory: IBM MVS 3.8 supervisor documentation (by form number); the MVS/CE system's own macros and source if available; maclib370 members not yet read for this purpose. The inventory **includes MODESET `KEYADDR=`/`EXTKEY=` and `SPKA`** and records what they do: they switch the current PSW key and assign no task key. It also records whether a design that switches the PSW key around code regions inside one task (authorized code at every switch) is worth a separate evaluation; that is a different mechanism from task keys | U-8 is recorded as "no supported mechanism found in the sources examined", which is not proof that none exists (R08-1). PM-A stays single-user, and Phase B is not run |
| P8-2 | Keys 9–15 are valid for V=V private storage and as V=V PSW keys on MVS/CE, not reserved for V=R regions | Same sources, plus the GETMAIN subpool and key rules (`maclib/GETMAIN.macro`) | Same as P8-1 |
| P8-3 | A way to read the **storage key of each 2 KB block** of a virtual range | The method the pinned dump code uses (`maclib/AMDSADM2.macro:2411-2423`), as in the OSE-007 pointer rule P-4/P-5: in supervisor state, translate each virtual 2 KB block with `LRA`, then read its key with `ISK` on that real address, with the page fixed (`PGFIX`, `maclib/PGFIX.macro`; released with `PGFREE`, `maclib/PGFREE.macro`) **from before the first reading until after the last tested access** (Phase B steps 3-6). **Whether a fixed page keeps its real frame and key for that whole time** is the same open question as OSE-007's P-5 (residency and reuse of `PGFIX`). Phase A looks for documentation; Phase B in any case checks it by repeating `LRA` + `ISK` after the accesses and requiring identical real addresses and keys. **Never `ISKE`:** it works on a 4 KB frame and can hide a different key in the second 2 KB half (OSE-007 threat model P-4; review R08-9) | Phase B can report only "access permitted" or "access refused" |
| P8-4 | A way to observe the **PSW key the child ran with at the access point** | Three sources, each with a stated limit: (a) for a **refused** access, the PSW at the time of error in the SDWA carries the key, but only in the copy that is valid for the PSW mode (P8-5); (b) for a **permitted** access, `IPK` issued by the child immediately before the access. The pinned macros issue `IPK` only in their own paths (`MODESET.macro:111-115`; `ESTAE.macro:332`), so whether a problem-state child may issue it on MVS/CE is unknown and must be settled; (c) the child's own `TCBPKF`, read from its TCB, gives the **task** key, not the PSW key, and is recorded only as context | Without (b), a permitted access has an unknown PSW key. Phase B is then decisive only for refused accesses |
| P8-5 | Which SDWA error PSW is valid on MVS/CE, and how to tell a **key-protection** program check from any other S0C4 | The SDWA has two error-PSW copies: a BC-mode PSW (`SDWACTL1`, key `SDWAKEYA`, `maclib/IHASDWA.macro:71-77`) and an EC-mode PSW (`SDWAEC1`, key `SDWAKEY1`, `:148-162`). The program-interruption code is `SDWAICD1` (`:188-191`). Phase A looks for documentation of which copy MVS/CE fills for a program check in a V=V task, and of the interruption code for a protection exception. Phase B then **calibrates** before the test: a child stores, with a known PSW key, into a page whose key the helper has measured to differ (for example the driver's own storage). The valid copy is the one whose key field equals that known PSW key, and the recorded `SDWAICD1` is the protection code for this guest. Both copies and `SDWAICD1` are recorded for every fault | Without a calibrated copy and code, a refused access is **not decisive**: it is recorded as "refused, cause unknown" |

Phase A's result is a dated research note listing each source examined. Phase B is designed further only if P8-1, P8-2 and P8-3 are met with documented evidence. P8-4 and P8-5 decide how much of Phase B is decisive.

## Phase B — measurement (only after Phase A succeeds and both human approvals)
1. Two children are created with task keys k1 ≠ k2 in 9–15, **using only the mechanism Phase A documented**. No control block is patched.
2. Each child obtains 4 KB in subpool 0 with `GETMAIN … BNDRY=PAGE` (`maclib/GETMAIN.macro:3, 27-28, 122-123`) and passes the **returned address and length** to the driver. The macro only sets a request flag, so the driver **checks** the returned range: it records whether the address is page-aligned and lists every 2 KB block that `[address, address+length)` intersects (two if aligned, three if not). An unaligned range is not an error, but every intersecting block is measured.
3. **Fix and calibrate.** The authorized helper fixes every page the range touches (`PGFIX`) and keeps it fixed until step 6. It runs the P8-5 calibration fault and records both SDWA PSW copies and `SDWAICD1`.
4. **Storage keys before.** For **each** intersecting 2 KB block, the helper translates with `LRA` and reads the key with `ISK` (P8-3), recording the real address and the key.
5. **Accesses.** Before each access, the child records its `TCBPKF` and, if P8-4 (b) holds, its PSW key from `IPK`. Child 1 then tries to store into child 2's range, under an ESTAE, and then to fetch from it. Each attempt is recorded as **permitted** or **refused**. For a refused attempt, the ESTAE records the completion code, both SDWA PSW copies, the key from the copy calibrated in step 3, and `SDWAICD1`.
6. **Storage keys after.** The helper repeats step 4 for every block, then releases the fix (`PGFREE`). The measurement is valid only if every real address and key is unchanged from step 4.
7. If Phase A found a fetch-protected subpool for these keys, steps 2–6 are repeated with it.
8. The driver records each child's completion code and frees everything.

## Outcomes (Phase B)
A result is **decisive** only when all of these hold:
- every intersecting 2 KB block was measured before and after the accesses, with identical real addresses and keys (steps 4 and 6);
- the accessing PSW key is known (step 5, from `IPK` or from the calibrated SDWA copy);
- for a refusal, `SDWAICD1` equals the protection-exception code found by the calibration.

- **Setup failure (not an isolation result):** the blocks do not carry the key the creation mechanism should have given, the range could not be measured completely, or a real address or key changed between steps 4 and 6. The run is repeated or the design revisited; nothing is concluded about isolation.
- **Store isolation:** every block of child 2's range carries k2, the store by child 1 with PSW key k1 is refused, and `SDWAICD1` is the calibrated protection code. **Fetch isolation:** in addition, the cross-key fetch from fetch-protected storage is refused in the same way.
- **No isolation:** a cross-key access is permitted while the block keys and the PSW key are both known and differ. PM-A stays single-user.
- **Not decisive:** a permitted access with an unknown PSW key, or a refusal with an uncalibrated PSW copy or a different interruption code ("refused, cause unknown"). It is recorded as such, never as isolation or its absence.
- Either way, the result covers only storage, not identity: the ACEE stays per address space (X-1).

## Cleanup
Delete the APF library and its APF entry from the disposable image, or discard the image (preferred).

## Revisions
- **2026-12-01, review r2 (R08-7).** The first design ATTACHed a child and then stored into its `TCBPKF` "before dispatch", relying on the ATTACH ECB, and it inferred a block's key from fetch and store success. The pinned macros support neither. The design was split into Phase A (prerequisites, no code) and Phase B (measurement), and patching control blocks was forbidden.
- **2026-12-01, review r3 (R08-8, R08-9).**
  - The r2 text said no MODESET operand could assign a key from 9 to 15, citing only `KEY=`. It overlooked `KEYADDR=` and `EXTKEY=`, which switch the current PSW key with `SPKA`. They are now in the source facts and the Phase A inventory, with the distinction from a task key.
  - The r2 text proposed "ISK or ISKE" to read both block keys and the child's PSW key. Block keys are now read per 2 KB block with `LRA` + `ISK` under `PGFIX`, never `ISKE`. The PSW key is observed separately (new P8-4). A permitted access whose PSW key is unknown counts as not decisive.
- **2026-12-01, review r4 (R08-10, R08-11).**
  - The r3 text released `PGFIX` before the accesses and assumed page alignment from `BNDRY=PAGE`. Now:
    - the fix is held from the first key reading through the last access;
    - keys and real addresses are measured again afterwards and must be unchanged;
    - the returned range is checked, and every intersecting 2 KB block is measured;
    - a wrong allocation key, an incomplete measurement or a change between readings is a setup failure, not an isolation result.
  - The r3 text took a refused access's key from `SDWAEC1` alone and counted any S0C4. The new P8-5 calibrates which SDWA copy is valid (`SDWACTL1`/`SDWAKEYA` or `SDWAEC1`/`SDWAKEY1`), and which `SDWAICD1` value marks a protection exception on this guest. A refusal counts only with the calibrated key copy and code; otherwise it is "refused, cause unknown".
