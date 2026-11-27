# 0007 — MVP package workflow for the M0a platform
Status: Proposed
Date: 2026-11-27
Deciders: human maintainer (options chosen 2026-11-27; ADR text pending acceptance)
Supersedes / superseded by: —

## Context (with evidence links and confidence)
Spec §5.1 item 2 requires packages built "using the pinned MVP format and tooling" and installed "through the documented MVP installation path". Research `docs/research/2026-11-27-mvp-package-workflow.md` (MVP at the pin `4c004a59`, code read) found three constraints:
- Packages reach MVP's on-MVS catalogue (`MVP.PACKAGES`) only through `MVP UPDATE`, which first runs `git pull` in the MVP folder (`MVP:22-36, 316-343`). On a guest that moves MVP off its pin, the mutable fetch OSE-013 closed. Confidence: observed in source.
- `INSTALL` requires RAKF FACILITY READ on `DIAG8CMD` and `SVC244`, i.e. an ADMIN user (`MVP.rexx:253-262`). Observed in source.
- An XMI package is a TRANSMIT of a PDS whose `#001JCL`..`#010JCL` members are run in order after RECV370 into `MVP.WORK` (`MVP:222-251`, `MVP.rexx:595-690`). A load module must travel as a nested XMIT member. Observed in source; the nested form is still to be confirmed on a guest.

## Decision (options chosen by the human, 2026-11-27)
1. **Offline UPDATE through a reviewed MVP patch.** Add patch P-02 (`upstream/mvp/patches/`, like sysgen P-01): `MVP UPDATE` skips `git pull` when the platform asks for it. Everything else in UPDATE stays upstream's: loading `cache` and `desc/*` into `MVP.PACKAGES` with PDSLOAD. The patch is applied to the guest's pinned MVP clone by the platform, verified like P-01, and offered upstream. Installation itself stays upstream's `RX MVP INSTALL` / `EXEC MVP,INSTALL=`, unchanged.
2. **Install identity: MVSCE01** (upstream's default ADMIN user). Credentials are read at run time from the guest volume's `users.conf` and redacted from all evidence, as for MVSCE02 today. Runtime checks of an installed program still run as the non-admin MVSCE02.
3. **Two C examples, both XMI packages.** Example 1 repackages HELLO as an MVP XMI package (nested load-library XMIT plus `#001JCL`). Example 2 is a separate small C program with its own name, target library and expected output. Both go through build, package, install and run with the same shared harness.

4. **Package XMITs with binary members: platform writer around xmit370** (chosen by the human 2026-11-27, after research found that the pinned `xmit370` refuses binary members). `scripts/lib/pkgxmit.py` has `xmit370 create` build the whole package, giving each binary member as a numbered text placeholder of the same record count. It then overwrites those placeholder records in the NETDATA stream, in place, with the binary records. No length or structure field changes, so the format is still entirely xmit370's. Checked: two builds byte-identical; `file370 -v` decodes the FB/80 PDS with both members; every binary record present in order (OSE-014 card). Still to check: RECV370 and the MVP install on a guest.

## Alternatives considered
- A platform-generated catalogue job (MVP untouched): duplicates MVP's UPDATE JCL, which can drift from upstream.
- Allowing `git pull` on disposable guests: simplest, but those guests no longer run the pinned MVP, so results are not reproducible.
- MVP's own account, or IBMUSER, as install identity: the MVP account's password lives in `MVP.ini` on each guest; IBMUSER has broader rights than needed.
- A JCL-only second example: faster, but it would not exercise the build path in the second project.
- For the packager: a raw-member option in upstream xmit370 (blocks OSE-014 on an upstream release), or building the package on MVS with TSO TRANSMIT and bringing it back (slower, more moving parts).

## Consequences (incl. what would make us revisit)
- The platform carries one more upstream patch; if upstream accepts an offline UPDATE, P-02 is dropped and the pin bumped (ADR-0004 §7).
- Package installation runs with lab administrator rights, and MVP's install path executes host shell commands inside the Hercules container (`SHCMDOPT ENABLE DIAG8`). Both are documented M0a lab limits, not security boundaries.
- MVP has no uninstall. The supported removal/rollback is the OSE-009 snapshot/restore of the disposable guest, plus a package's own re-runnable install steps; the runbook must say so.
- Revisit if the nested-XMIT form does not work on a guest, or if MVP's force/reinstall semantics differ from the source reading.
