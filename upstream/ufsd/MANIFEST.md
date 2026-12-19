# Upstream: mvslovers/ufsd

Pin: see `dependencies.lock.json` (`ufsd`, v1.5.2, `1a63bf52`, as installed by pinned Sysgen; ADR-0004 decision 3). Role: the file system started task and `libufs`; OSE keeps it behind its own server `OSED` (ADR 0010, ADR 0016 Proposed). **Used unmodified. No patch is written, applied or offered.**

## Patches

None.

## Proposed changes (documented only)

| ID | Purpose | Status | Upstream status |
|---|---|---|---|
| UP-1 | Reject session tokens from an earlier UFSD run (instance epoch) | proposal, 2026-12-18 (OSE-017 rework r5, human direction "option b") | **not offered**: outreach needs the human's approval |

### UP-1 — instance epoch for session tokens

**Problem (W-4 in `docs/research/2026-12-17-identity-svc-design.md` §8).** At the pin, read from source:
- A session is found by its token alone: `ufsd_sess_find` checks that the slot is active and that the stored token is equal. It does not check the client (`src/ufsd#ses.c:145-158`).
- The token is `((slot + 1) << 16) | (serial & 0xFFFF)` (`src/ufsd#ses.c:204-206`). The first free slot is used (`:194-201`).
- The serial lives in `UFSD_STC` (`include/ufsd.h:239`), which `main()` zeroes at every start (`src/ufsd.c:320`).

So every UFSD run issues the same token sequence, and the first session always gets X'00010001'. A client that holds a token from an earlier run and calls after a restart can be accepted as the owner of a **different** client's session in the new run, and the call can succeed. The client cannot detect this reliably: it can compare UFSD's address space before and after a call, but a restart during the call is only seen afterwards.

OSE avoids it by an operating rule (site prerequisite S-6: UFSD is not restarted while `OSED` runs) and detects it before and after each call. That narrows the window; it does not close it. Any other long-lived UFSD client has the same exposure.

**Proposed change.**
1. **An epoch per UFSD run.** At start, UFSD takes a value that must differ between runs within an IPL and across IPLs. The candidate is the TOD clock (`STCK`). **Whether it never repeats is not established**: a clock reset, an IPL with a set-back clock, or a restored image could repeat it (OSE-017 design L-6). This has to be settled before the proposal is offered. The value is kept as 8 bytes in `UFSD_STC` and copied to the CSA anchor beside `server_ascb`, so clients can read it. The epoch is never 0.
2. **The client carries it.** `SESS_OPEN` returns the epoch with the token, and every later request carries the epoch it was opened under. This needs a new field in `UFSREQ` (`include/ufsd.h:404-417`, about 308 bytes), plus `libufs` support. It changes the request layout, so it needs a protocol or version indication that upstream chooses.
3. **The server checks it.** `ufsd_sess_find` refuses a token whose epoch is not the current run's, with a distinct return code (for example "stale session"), so that a client can tell "server restarted" from "bad token".
4. **Compatibility.** Requests without an epoch (older clients) are handled as today, unless an option such as `REQUIRE_EPOCH` is set, in which case they are refused. OSE would run with the option set.

**Smaller, partial alternatives** (also not offered):
- Start the serial from the TOD clock instead of 0. This removes the fixed X'00010001' first token without any interface change. A stale token can still match with probability about 1 in 65,536 per lookup, so it is mitigation only.
- Check `req->client_asid` against `sess->client_asid` in `ufsd_sess_find`. This stops one client from using another client's token, but not a restarted UFSD meeting the **same** client, so it does not close W-4 by itself.

**What OSE would need to consume it.**
- A UFSD release containing the change.
- An ADR for the deviation, if pinned Sysgen does not install that release (ADR-0004 decision 3).
- A pin change task with re-verification (decision 7).
- A change to the design: `OSED` sends the epoch and treats "stale session" as a UFSD restart. W-4 is closed only if the epoch is shown never to repeat and UFSD checks it on every request (`REQUIRE_EPOCH`). Only then can the S-6 operating rule be relaxed.

**Not done.** No patch has been written, no upstream issue or contact has been made, and nothing here changes the pinned UFSD that OSE builds against.
