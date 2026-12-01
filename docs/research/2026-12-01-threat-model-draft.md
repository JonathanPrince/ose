# OSE threat model — draft

Task: OSE-007 (acceptance 5). Status: **draft**. Nothing here is accepted architecture; mitigations are hypotheses until an ADR and guest tests support them. Platform: MVS/CE, Sysgen `4746195d`, RAKF v2.1.0 `941b07dc`, UFSD 1.5.2. Written 2026-12-01 by the coordinator, from the evidence in [2026-11-30-identity-audit.md](2026-11-30-identity-audit.md) (UD-*, M-*, A-*, E-*) and [2026-11-26-ufsd-audit.md](2026-11-26-ufsd-audit.md) (U-*, G-*).

## Scope and trust boundary

**Trusted:**
- the MVS 3.8j nucleus and RAKF;
- the trusted installation, which owns the SVC table, LPA, APF libraries, PARMLIB, RAKF tables and the OSE registry;
- the UFSD started task;
- future OSE authorized components, once they have been reviewed.

**Holders of full system control:** members of a group with FACILITY SVC244 READ, by default ADMIN, STARTED, STCGROUP and UFSROOT (UD-3). This is an upstream property. OSE cannot protect anything from these users, so the model treats them as administrators.

**Untrusted:**
- ordinary RAKF users, such as group USER, PRDGROUP, and the PROD jobs that run without `USER=` (UD-4);
- every program they run, including OSE user-level code;
- request contents.

**Out of OSE scope (human decision, 2026-11-30):** the upstream access defaults UD-1 to UD-4. OSE documents them and does not fix them. Every OSE claim about confidentiality or integrity holds only where a site has closed the alternate paths A-1 to A-8 that apply to it.

**Out of the threat model:** the host and the Hercules operator (A-9); physical access; the network transport of FTPD and HTTPD, which spec §3.6 keeps disabled for remote access.

Status labels:
- **hypothesis**: a mitigation is proposed and needs an ADR and tests.
- **open**: no mitigation is known yet.
- **upstream default, out of OSE scope**: documented only, per the human decision.

## Threats (spec §3.4 list)

| # | Threat | Where it bites today | Mitigation hypothesis | Status |
|---|---|---|---|---|
| T-1 | **Malicious ordinary guest user** | Reads other users' data sets and UFS homes directly (UD-1, UD-2, A-5, A-7). Reads all UFS files through FTPD or mvsMF when they run (A-1, A-3) | OSE never widens access (spec §3.4). OSE clients are unauthorized and reach services only through a trusted entry (M-5 or M-4) that stamps the identity from the ACEE. The documentation lists the site settings that close A-1 to A-8 | M-5/M-4: hypothesis (human decision on authorized code). A-paths: upstream default, out of OSE scope |
| T-2 | **Malformed requests** (lengths, pointers, offsets) | UFSD has no version, length or correlation fields, and dereferences client pointers in key 0 (U-2.1, U-2.3) | Versioned ABI with explicit lengths and limits (spec §3.2). Every caller buffer is copied in the caller's key, by switching to that key (SPKA or `MODESET`) around the move, and never dereferenced in key 0 unchecked. Host fuzz tests of the parser | hypothesis |
| T-3 | **Confused deputy**: the server acts with its own authority on a client's behalf | UFSD's router reads and writes client buffers in key 0 (U-2.3). FTPD and mvsMF swap ASXBSENV around services (`ftpd#aut.h:66-79`). The UFSD STC has UPDATE on every home (UD-2) | Every authorization decision uses the caller's identity from the trusted entry, never STC authority (spec §3.7). RACHECK always passes `ACEE=`, and a missing ACEE means deny (UD-4). Validate before acting | hypothesis |
| T-4 | **Cross-user handle access** | UFSD tokens are predictable and not bound to an ASID, so any authorized client can use another session (U-5.1, U-5.2) | The OSE handle table binds each handle to the stamped identity and the ASID, plus a generation number. The broker or STC rejects handles presented by another identity or ASID. Untrusted code never holds UFSD tokens | hypothesis |
| T-5 | **Identity reuse**: a stale identity or session survives into a new user or address space | Sessions survive ABEND (U-5.5), and PRUNE trusts reused ASIDs (U-5.6, observed leak in OSE-006). A server that clears ASXBSENV falls into RACHECK's no-ACEE allow (UD-4) | Bind sessions to ASID plus ASCB address plus a start time or generation. Clean up at end of task or end of memory (needs a resource manager: authorized, human decision). Never rely on an ASXBSENV of 0 | hypothesis; the resource manager is open |
| T-6 | **Stale pointers** across address spaces or after termination | The STC posts client ECBs after the client is gone (U-5.7). Raw client pointers sit in CSA requests (U-2.2) | No raw pointers across address spaces in the ABI (spec §3.2). Data is copied into server-owned buffers at entry. Cross-memory POST goes through a validated ASCB and ECB, or is replaced by the server-owned completion area | hypothesis |
| T-7 | **Storage exhaustion** (CSA, request pool, sessions, disk) | 32 requests and 64 sessions can be exhausted by any authorized client (G-14). Leaked sessions after ABEND (OSE-006). The `/tmp` inode limit (OSE-006) | Per-identity quotas and limits at the trusted entry. Bounded queues that fail with a clear error. Reclaim on termination (T-5). Measure CSA after M0 (spec §6) | hypothesis |
| T-8 | **Unauthorized module load** | Any SVC 244 holder can authorize unreviewed code (UD-3). Whether a step authorized by SVC 244 refuses non-APF loads is unknown (E-3) | OSE executes only modules from the immutable path-to-module registry and trusted load libraries (spec §3.1). No path-to-privileged LOAD. OSE's own authorized code runs only from APF or LPA libraries, never through SVC 244 | hypothesis; E-3 open |
| T-9 | **Alternate file access** that bypasses OSE | A-1 to A-8: FTPD, mvsMF, libufs, direct data sets, CSA in flight, batch PROD, DASD volumes | OSE cannot close these. Documentation, plus a site hardening checklist: universal NONE for the UFS backing data sets, do not start FTPD/HTTPD or restrict FTPAUTH, narrow SVC244. Negative tests show the state of each path on a configured image | upstream default, out of OSE scope (documentation and tests are OSE's) |
| T-10 | **Crash recovery**: integrity after an ABEND of the server or client, or a disk fault | Unmount with open handles (G-6); double allocation after I/O failure (G-15); orphaned requests (U-5.7); a direct write to a mounted disk (A-5) | Recovery procedures and fault tests on disposable images only (spec §6). Metadata updates must be atomic or recoverable (spec §3.4). Upstream UFSD fixes reported by the human | open |
| T-11 | **Credential exposure** (added) | Passwords in job cards (MVP jobstreams carry `USER=IBMUSER,PASSWORD=SYS1`, status risk list). FTP and HTTP Basic send credentials in cleartext (M-3) | OSE never needs passwords for local identity (M-5/M-4). Audit records never contain passwords (spec §3.4). Test evidence is scanned for credentials (OSE-006 practice) | hypothesis |
| T-12 | **Audit evasion or failed audit writes** (added, spec §6) | No OSE audit exists yet. RAKF's own logging behaviour was not analysed | Structured, protected audit records from the trusted component. Failure to write an audit record fails the operation closed. Evaluate SMF (spec §3.4) | open |

## Decisions this model depends on (human)

1. Whether OSE may build new authorized code for its trusted entry: M-5 (user SVC) or M-4 (authorized broker). Without one, no OSE service can identify its caller unforgeably (identity audit, feasibility verdicts).
2. Whether a resource manager (end of task or end of memory cleanup, which is authorized) is acceptable for T-5 and T-7.
3. Whether the read-only experiments E-1, E-3 and E-5 may run on a disposable leased guest.
