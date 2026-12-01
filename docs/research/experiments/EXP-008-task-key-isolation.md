# EXP-008 — Can storage keys 9–15 isolate tasks of one address space? (conditional)

Resolves: execution-model audit U-8 (PM-A for more than one user; review R08-5). Platform: MVS/CE guest, disposable image, lease held.

**Gate.** The experiment needs a test-only authorized program in an APF-authorized library on the disposable image. Spec §3.2 forbids new authorized code until reviewed, so **the human approves before the program is written, and again before it runs**. It is worth running only if the human wants PM-A or PM-C to separate more than one trust domain inside one address space. Until then U-8 stays open, and X-4 treats PM-A as single-user.

## What the source says
- ATTACH offers only `KEY=PROP` and `KEY=ZERO` (`maclib370 maclib/ATTACH.macro:7, 78-79`). There is no ATTACH operand for a key from 9 to 15.
- A task's key is `TCBPKF` (`amodgen/IKJTCB.macro:158`). Whether MVS/CE lets a V=V address space use keys 9–15 at all, rather than reserving them for V=R regions, is the open question.

## Sketch (design only)
1. An authorized driver `EXP8DRV` (APF, test-only) ATTACHes two copies of an unauthorized child `EXP8CHL` with `KEY=PROP`, and sets a different key in each child's `TCBPKF` (9 and 10) before the child is dispatched. The ATTACH must use an ECB and the child must start in a WAIT, so the driver can change the key first. If the system refuses or overrides the change, record how, and stop.
2. Each child GETMAINs 4 KB in subpool 0 and reports the storage key the block got (from its own fetch and store behaviour: it cannot issue ISKE).
3. Child 9 tries to store into child 10's block, under an ESTAE, and then to fetch from it.
4. The driver repeats step 3 with a fetch-protected subpool, if the target supports one for these keys (to be determined from `GETMAIN.macro` and the subpool table before the run).
5. The driver records each child's completion code and frees everything.

## Outcomes
- **Isolation for stores:** the cross-key store ends S0C4. **Isolation for fetches:** the cross-key fetch from fetch-protected storage ends S0C4.
- **No isolation:** either access succeeds, or the system will not run a V=V task in key 9–15. Then PM-A stays single-user, and that is final for this mechanism.
- Either way, the result covers only storage, not identity: the ACEE stays per address space (X-1).

## Cleanup
Delete the APF library and its PARMLIB/APF entry from the disposable image, or discard the image (preferred).
