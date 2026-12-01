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
| P8-3 | A way to read the **storage key of each 2 KB block** of a virtual range | The method the pinned dump code uses (`maclib/AMDSADM2.macro:2411-2423`), as in the OSE-007 pointer rule P-4/P-5: in supervisor state, translate each virtual 2 KB block with `LRA`, then read its key with `ISK` on that real address, with the page fixed (`PGFIX`, `maclib/PGFIX.macro`) for the whole measurement. **Never `ISKE`:** it works on a 4 KB frame and can hide a different key in the second 2 KB half (OSE-007 threat model P-4; review R08-9) | Phase B can report only "access permitted" or "access refused" |
| P8-4 | A way to observe the **PSW key the child ran with at the access point** | Three sources, each with a stated limit: (a) for a **refused** access, the PSW at the time of error in the SDWA (`SDWAEC1`, `maclib/IHASDWA.macro:148`) carries the key; (b) for a **permitted** access, `IPK` issued by the child immediately before the access. The pinned macros issue `IPK` only in their own paths (`MODESET.macro:111-115`; `ESTAE.macro:332`), so whether a problem-state child may issue it on MVS/CE is unknown and must be settled; (c) the child's own `TCBPKF`, read from its TCB, gives the **task** key, not the PSW key, and is recorded only as context | Without (b), a permitted access has an unknown PSW key. Phase B is then decisive only for refused accesses |

Phase A's result is a dated research note listing each source examined. Phase B is designed further only if P8-1, P8-2 and P8-3 are met with documented evidence. P8-4 decides how much of Phase B is decisive.

## Phase B — measurement (only after Phase A succeeds and both human approvals)
1. Two children are created with task keys k1 ≠ k2 in 9–15, **using only the mechanism Phase A documented**. No control block is patched.
2. Each child obtains 4 KB in subpool 0 with `GETMAIN … BNDRY=PAGE` (`maclib/GETMAIN.macro:3, 27-28`), so the block covers exactly two 2 KB key blocks, and passes the address to the driver.
3. **Storage keys.** The authorized helper fixes each page (`PGFIX`), then for **each** 2 KB block translates it with `LRA` and reads its key with `ISK` (P8-3). It frees the fix afterwards. Both halves of every page are recorded.
4. **Execution keys.** Before each access, the child records its `TCBPKF` and, if P8-4 (b) holds, its PSW key from `IPK`.
5. Child 1 tries to store into child 2's block, under an ESTAE, and then to fetch from it. Each attempt is recorded as **permitted** or **refused (S0C4)**. For a refused attempt, the PSW key at the time of error is taken from `SDWAEC1` (P8-4 a).
6. If Phase A found a fetch-protected subpool for these keys, steps 2–5 are repeated with it.
7. The driver records each child's completion code and frees everything.

## Outcomes (Phase B)
A result is **decisive** only when both the storage keys of every block involved (step 3) and the accessing PSW key (step 4 or 5) are known.
- **Store isolation:** both halves of each block carry the child's key, and the cross-key store is refused with the PSW key k1. **Fetch isolation:** in addition, the cross-key fetch from fetch-protected storage is refused.
- **No isolation:** a block does not carry the expected key, or a cross-key access is permitted while the PSW key is known to differ from the block's key. PM-A stays single-user.
- **Not decisive:** a permitted access whose PSW key could not be observed (P8-4 b unavailable). It is recorded as such, never as isolation or its absence.
- Either way, the result covers only storage, not identity: the ACEE stays per address space (X-1).

## Cleanup
Delete the APF library and its APF entry from the disposable image, or discard the image (preferred).

## Revisions
- **2026-12-01, review r2 (R08-7).** The first design ATTACHed a child and then stored into its `TCBPKF` "before dispatch", relying on the ATTACH ECB, and it inferred a block's key from fetch and store success. The pinned macros support neither. The design was split into Phase A (prerequisites, no code) and Phase B (measurement), and patching control blocks was forbidden.
- **2026-12-01, review r3 (R08-8, R08-9).**
  - The r2 text said no MODESET operand could assign a key from 9 to 15, citing only `KEY=`. It overlooked `KEYADDR=` and `EXTKEY=`, which switch the current PSW key with `SPKA`. They are now in the source facts and the Phase A inventory, with the distinction from a task key.
  - The r2 text proposed "ISK or ISKE" to read both block keys and the child's PSW key. Block keys are now read per 2 KB block with `LRA` + `ISK` under `PGFIX`, never `ISKE`. The PSW key is observed separately (new P8-4). A permitted access whose PSW key is unknown counts as not decisive.
