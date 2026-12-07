# EXP-005 — ACEE location and key; ASXBPSWD

Run: OSE-201, `docs/research/2026-12-05-m2-experiments-unprivileged.md` (run `20261205T135938Z-332`): ACEE hypothesis confirmed in batch and TSO; `ASXBPSWD` readable, count 0 (no exposure).

Resolves: execution-model audit U-5, X-7; repeats OSE-007 E-1 with one addition. Platform: MVS/CE guest, disposable image, lease held. Identity: ordinary user MVSCE02, in TSO (CALL) and in batch (`USER=` on the job card). Authorized code: none.

## Sketch
An unauthorized C program reads only its own address space's control blocks: `PSAAOLD` → ASCB → `ASCBASXB` → ASXB (`IHAASCB.macro:120`; `IHAASXB.macro:68, 82`). It prints:
- `ASXBUSER`, `ASXBSENV`, and from the ACEE: `ACEEUSRI`, `ACEEGRPN`, `ACEESP` (expected subpool 255);
- for `ASXBPSWD` (`IHAASXB.macro:54`): **only** whether the read succeeded and the count of non-blank, non-zero bytes (0–8). **Never the bytes themselves.**

The read of `ASXBPSWD` runs under an ESTAE: an S0C4 (fetch protection) is caught and reported as "not readable".

## Pass/fail (of the hypotheses)
- ACEE present, user MVSCE02, subpool 255 in both environments: OSE-007 hypothesis confirmed.
- `ASXBPSWD`: "not readable" or count 0 → no exposure. Readable and count > 0 → **finding**: every process in a user's address space can read the logon password (PM-A, PM-C). Report it privately to the human before writing it up (same handling as OSE-007's escalation trigger), with the count only.

## Cleanup
No state changes. Discard the job output after recording the counts; discard the image.
