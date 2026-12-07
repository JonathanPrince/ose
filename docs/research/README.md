# Research notes

Evidence, source references and experiments. ADR-0002 sets the format: name files `YYYY-MM-DD-<topic>.md`, append rather than rewrite, and give every claim a source, location, verification date and confidence (`observed` / `documented` / `hypothesis`) plus its platform.

Do not commit bulk copies of IBM manuals or upstream source. Cite a document number or a commit with a line reference and quote only the short excerpts needed.

| Note | Task | Topic |
|---|---|---|
| [2026-11-26-upstream-recon.md](2026-11-26-upstream-recon.md) | OSE-001 | Upstream heads, RAKF redirect, Sysgen defaults, build host |
| [2026-11-26-sysgen-pins.md](2026-11-26-sysgen-pins.md) | OSE-002 | What Sysgen fetches, pin mechanics, asset hash verification, leads |
| [2026-11-26-licensing.md](2026-11-26-licensing.md) | OSE-002 | License evidence per component; redistribution questions |
| [2026-11-26-ufsd-audit.md](2026-11-26-ufsd-audit.md) | OSE-005 | UFSD v1.5.2: request path, identity, permissions, sessions, storage, gap list |
| [2026-11-26-libc370-inventory.md](2026-11-26-libc370-inventory.md) | OSE-012 | libc370 POSIX inventory (8 of 61 present), errno, nine C dialect probes (compiled with cc370 1.6.3) |
| [2026-11-26-tso-terminal-audit.md](2026-11-26-tso-terminal-audit.md) | OSE-011 | TSO terminal macros (SVC 93/94/96), libc370 and BREXX terminal I/O, name-collision search |
| [2026-11-26-toolchain.md](2026-11-26-toolchain.md) | OSE-004 | cc370 build in the pinned container, reproducible hello load module, C dialect probes, maclib370 dependency, mbt deploy transport |
| [2026-11-27-mvp-package-workflow.md](2026-11-27-mvp-package-workflow.md) | OSE-014 | MVP package format (cache/desc/packages; JCL, XMI, ZIP), install path via RX MVP and Hercules sh, ADMIN requirement, UPDATE git pull |
| [2026-11-30-ufsd-guest-tests.md](2026-11-30-ufsd-guest-tests.md) | OSE-006 | UFSD on the guest: two clients in separate address spaces, persistence, limits, full disk, concurrent writers, server stop/cancel and client ABEND |
| [2026-11-30-identity-audit.md](2026-11-30-identity-audit.md) | OSE-007 | Upstream default access UD-1..4, SVC 244, identity mechanisms M-1..8 with verdicts, alternate UFS paths A-1..9, experiments E-1..5 |
| [2026-12-01-threat-model-draft.md](2026-12-01-threat-model-draft.md) | OSE-007 | Threat model draft T-1..T-12 (spec §3.4 list) with mitigation hypotheses |
| [2026-12-01-execution-model-audit.md](2026-12-01-execution-model-audit.md) | OSE-008 | MVS 3.8j work-unit mechanisms (cross-memory and ASCRE macros not in maclib370), libc370 runtime anchors and global state G-1..G-10, process models PM-A/B/C, experiments EXP-001..008 in `experiments/` |
| [2026-12-01-e5-tso-submit-identity.md](2026-12-01-e5-tso-submit-identity.md) | OSE-007 (E-5) | Observed on a disposable guest: TSO SUBMIT runs as the submitter (ZP60034); internal reader without it runs as PROD; no password in printed output |
| [2026-12-01-exp007-unprivileged-start.md](2026-12-01-exp007-unprivileged-start.md) | OSE-008 (EXP-007) | Negative test on disposable guests: an ordinary user's `/*$VS` card through the internal reader started a procedure as STC (UD-5, upstream issue); SVC 34 and JCL command statements did not |
| [2026-12-02-ufsd-create-under-file.md](2026-12-02-ufsd-create-under-file.md) | OSE-102 | UFSD 1.5.2 accepts mkdir/fopen("w") under a regular file and writes a directory entry into its data (observed: mkdir returned OK; damage read from source); lookups through a file read its data as entries (hypothesis); draft upstream issue |
| [reuse-candidates.md](reuse-candidates.md) | OSE-019 (ADR 0012 7(e)) | Reuse candidate register: every evaluated candidate, outcome, evidence and reconsideration trigger (a running register, so not date-named) |
| [2026-12-04-ufsd-integrity.md](2026-12-04-ufsd-integrity.md) | OSE-020 | UFSD G-6 confirmed (unmount redirects open handles and working directories to another file system; console paths are uppercased) and G-15 path (a) confirmed (blocks shared after an I/O error in truncate; REBUILD before reuse prevents it); M1 options |
| [2026-12-05-m2-experiments-unprivileged.md](2026-12-05-m2-experiments-unprivileged.md) | OSE-201 | M2 experiments as MVSCE02, no authorized code: EXP-006 none found; EXP-005 ACEE in SP 255, ASXBPSWD readable but empty (no exposure); EXP-003 H-3a/b/c confirmed (tasks share storage freely); EXP-001 about 1 ms and 7.5 KiB per 4 KiB-stack subtask, 977/114 capacity in 8 MiB, run invalid by its storage rule (fragmentation, diagnostic) |
| [2026-12-07-m2-experiments-start-and-recovery.md](2026-12-07-m2-experiments-start-and-recovery.md) | OSE-202 | M2 experiments that start or end address spaces: EXP-002 invalid by its rule (SQA 8 KiB not returned; 25 STC address spaces, the ASID limit; about 1 KiB CSA and 1.6 KiB SQA each); EXP-004 pass as calibrated (subpool 1, ENQ, DCB, grandchild no longer held when the parent inspected, on every end; A03 on return with a live thread, 13E on DETACH), the child's subpool 0 block kept by the parent and 24-280 KiB more of subpool 0 short after an abnormal end (C runtime storage by inference); step 5: 4096 bytes of CSA still missing after one cancel and 60 s later |
| [2026-12-07-exp008-task-key-isolation.md](2026-12-07-exp008-task-key-isolation.md) | OSE-206 | EXP-008 Phase A: no supported mechanism found in the sources examined that gives a V=V task a key 9-15 (ATTACH only PROP/ZERO; keys 9-15 assigned to V=R users); Phase B not run, PM-A stays single-user; PGFIX does not keep real addresses across a swap |
