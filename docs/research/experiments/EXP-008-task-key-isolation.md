# EXP-008 — Can storage keys 9–15 isolate tasks of one address space? (conditional)

Resolves: execution-model audit U-8 (PM-A for more than one user; reviews R08-5, R08-7). Platform: MVS/CE guest, disposable image, lease held.

**Gate.** Phase B needs a test-only authorized program in an APF-authorized library on the disposable image. Spec §3.2 forbids new authorized code until reviewed, so **the human approves before that program is written, and again before it runs**. The experiment is worth running only if the human wants PM-A or PM-C to separate more than one trust domain inside one address space. Until then U-8 stays open, and X-4 treats PM-A as single-user. Phase A needs no code and no guest.

## What the pinned source establishes, and what it does not
- **No macro operand assigns a task key from 9 to 15.** ATTACH accepts only `KEY=PROP` and `KEY=ZERO` (`maclib370 maclib/ATTACH.macro:7, 78-79`). MODESET accepts only `KEY=ZERO` and `KEY=NZERO` (`maclib/MODESET.macro:30`). `EXTKEY=` selects an existing key; it does not name a new one.
- **ATTACH's `ECB=` is not a start barrier.** The macro stores the ECB address in the parameter list (`ATTACH.macro:217-222`). Nothing in the macro makes the child wait before its first instruction, and a child must already be dispatched to issue WAIT. Changing a child's key "before dispatch" therefore has no supported synchronization point at the pin.
- **`TCBPKF` is the task's key field** (`amodgen/IKJTCB.macro:158-161`). The macro does not document storing into it as a way to change a task's key, and this design must not do so.
- **Whether a page's storage key can be measured by access success: no.** A permitted fetch or store says only that the access was allowed, not which key the storage has.

So the decisive questions are prerequisites, not measurements.

## Phase A — prerequisites (documentation and source only; no code, no guest)
| # | Prerequisite | How it is settled | If it fails |
|---|---|---|---|
| P8-1 | A **supported** interface that creates a task, or gives a task its key, from 9 to 15 **before its first dispatch**, in a V=V address space. Examples to look for: a key operand at task creation, or a documented key-assignment service | IBM MVS 3.8 supervisor documentation (by form number), the MVS/CE system's own macros and source if available, and the maclib370 members not yet read for this purpose | U-8 is recorded as "no supported mechanism found in the sources examined". That is not proof that none exists (R08-1). PM-A stays single-user, and Phase B is not run |
| P8-2 | Keys 9–15 are valid for V=V private storage on MVS/CE at all, not reserved for V=R regions | Same sources, plus the GETMAIN subpool and key rules (`maclib/GETMAIN.macro`) | Same as P8-1 |
| P8-3 | A way to **read** a storage key | The privileged instructions ISK/ISKE, run in supervisor state by the gated test helper (Phase B). maclib370 uses ISK only in dump code (`maclib/AMDSADM2.macro`) | Without it, Phase B can report only "access permitted" or "access refused", never a key |

Phase A's result is a dated research note listing each source examined. Phase B is designed further only if P8-1 and P8-2 are met with documented evidence.

## Phase B — measurement (only after Phase A succeeds and both human approvals)
1. Two children are created with keys k1 ≠ k2 in 9–15, **using only the mechanism Phase A documented**. No control block is patched.
2. Each child GETMAINs 4 KB in subpool 0 and passes the address to the driver.
3. The authorized helper reads, with ISK or ISKE in supervisor state, the storage key of each block and the PSW key each child ran with (P8-3). **These readings are the measurement.**
4. Child 1 tries to store into child 2's block, under an ESTAE, and then to fetch from it. Each attempt is recorded only as **permitted** or **refused (S0C4)**, together with the keys from step 3.
5. If Phase A found a fetch-protected subpool for these keys, step 4 is repeated with it.
6. The driver records each child's completion code and frees everything.

## Outcomes (Phase B)
- **Store isolation:** blocks have the expected different keys (step 3), and the cross-key store is refused. **Fetch isolation:** additionally, the cross-key fetch from fetch-protected storage is refused.
- **No isolation:** the keys are not as expected, or a cross-key access is permitted. PM-A stays single-user.
- Either way, the result covers only storage, not identity: the ACEE stays per address space (X-1).

## Cleanup
Delete the APF library and its APF entry from the disposable image, or discard the image (preferred).

## Revision — 2026-12-01 (review r2, R08-7)
The first design ATTACHed a child and then stored into its `TCBPKF` "before dispatch", relying on the ATTACH ECB, and it inferred a block's key from fetch and store success. The pinned macros support neither (see above). The design now separates Phase A (prerequisites, no code) from Phase B (measurement with a privileged key read), and it forbids patching control blocks.
