# EXP-003 — Module copies and storage sharing in one address space

Run: OSE-201, `docs/research/2026-12-05-m2-experiments-unprivileged.md` (run `20261205T135938Z-332`): H-3a, H-3b, H-3c confirmed. H-3c compares programs alive at the same time (A1–A2, A1–B); see the note.

Resolves: execution-model audit U-3 (PM-A, PM-C; X-2, X-3). Platform: MVS/CE guest, disposable image, lease held. Identity: one ordinary user in batch. Authorized code: none.

## Sketch
Two C load modules, `EXPA` and `EXPB`, linked **without** `--rent`/`--reus`, and a driver `EXPDRV`:

1. `EXPDRV` ATTACHes `EXPA` twice (two subtasks, by name, `ECB=`), then `EXPB` once.
2. Each `EXPA` instance prints the address of one of its static variables and of `main`, increments the static, and prints the value (expected: two different module copies, each value 1).
3. `EXPA` instance 1 also obtains 4 KB with `malloc`, fills it with a marker and passes the address to `EXPB` through the driver (`PARAM=`).
4. `EXPB` reads the marker and then writes a different value into the 4 KB (expected: both succeed, if all tasks attached by unauthorized code run in the same key 8, X-4 PM-A, a hypothesis this step tests). `EXPA` reads it back.
5. Each program prints its own PPA/CRT/GRT addresses (`8(TCBFSAB)` and `__grtget()`), to confirm separate runtimes.

## Measurements
Static and code addresses per instance; static values; whether the cross-task read and write succeeded; PPA/GRT addresses.

## Pass/fail (of the hypotheses)
- H-3a separate module copies: **confirmed** if the two `EXPA` instances report different static addresses and each value is 1.
- H-3b no storage isolation between tasks: **confirmed** if `EXPB` reads the marker and its write is visible to `EXPA`. If either is refused (S0C4), record it: that would contradict X-4 PM-A and needs human review.
- H-3c separate runtimes: confirmed if PPA and GRT addresses differ between programs.

## Cleanup
All storage is private to the job. Discard the image.
