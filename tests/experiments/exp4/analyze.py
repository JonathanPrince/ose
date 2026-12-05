"""OSE-202 analysis of EXP-004 (pure; host-tested).

Per end type (the design's ends 1-4, one EXP4D job each) the lines of the
driver and the child become, for each resource, "released" or "held", and
the completion code the driver saw; the design's outcome follows
(docs/research/experiments/EXP-004-termination-recovery.md):

- Pass: subpool 1, the ENQ, the DCB and the grandchild are released for
  ends 1-4, and the driver sees the right completion code;
- Finding (expected, documents behaviour): the child's subpool 0 block stays
  with the driver (shared subpool); step 5's CSA is not freed;
- Fail: the driver ABENDs, or a resource stays held after the driver ends.

Rules (stated here, used by the note):
- grandchild released: ASXBTCBS "after" equals "before" (the child and its
  thread both gone);
- ENQ released: testlock() "after" is 0 (it was 4 while "held");
- DCB released: the child's DCB open flag (DCBOFOPN) is off after the end,
  or its storage could not be read (try() not 0: freed with the task);
- subpool 1 released: subpool 0's total after the driver freed the child's
  subpool 0 block ("freed") is at most 60 KiB below "before"; a held 64 KiB
  subpool 1 block would leave at least 64 KiB missing (OSE-201 showed the
  total moves by a few KiB between probes, the largest block by more);
- subpool 0 kept: the driver's conditional FREEMAIN of the child's subpool 0
  block returned 0 (the block was still allocated, in the driver's subpool 0).
- right completion code: end 1 none (system 000, user 0); end 2 user 1;
  end 3 system 0C4; end 4 system 33E (the code MVS gives a subtask that is
  DETACHed before it ends; the run shows which it was).
"""
import re

_KV = re.compile(r"(\w+)=(\S*)")
MODES = {1: "RETURN", 2: "ABEND", 3: "S0C4", 4: "DETACH"}
EXPECTED = {1: (0x000, 0), 2: (0x000, 1), 3: (0x0C4, 0), 4: (0x33E, 0)}
SP1_SLACK_K = 60


def records(lines, tag="EXP4"):
    out = []
    rx = re.compile(rf"\b{tag} ([A-Z0-9]+)\b(.*)$")
    for line in lines:
        m = rx.search(line)
        if m:
            rec = {"kind": m.group(1)}
            rec.update(_KV.findall(m.group(2)))
            out.append(rec)
    return out


def _int(v, base=10):
    try:
        return int(v, base)
    except (TypeError, ValueError):
        return None


def completion(word):
    """TCBCMP or an end-of-task ECB as hex -> (system code, user code)."""
    v = _int(word, 16)
    if v is None:
        return None
    return (v >> 12) & 0xFFF, v & 0xFFF


def one_end(mode, lines):
    recs = records(lines)
    probes = {r.get("at"): {k: _int(r.get(k)) for k in ("sp0k", "sp1k", "totk", "tcbs", "lock")}
              for r in recs if r["kind"] == "PROBE"}
    first = {}
    for r in recs:
        first.setdefault(r["kind"], r)
    before, held, after, freed = (probes.get(k) for k in ("before", "held", "after", "freed"))
    res = {"mode": mode, "name": MODES.get(mode), "probes": probes, "problems": []}
    if not (before and held and after and freed) or "END" not in first:
        res["problems"].append("the driver did not finish (missing probe or END line)")
        res["outcome"] = "fail"
        return res
    tcb = first.get("TCBCMP", {})
    cmp_ = completion(tcb.get("cmp")) if tcb.get("try") == "00000000" else None
    waited = first.get("WAITED", {})
    ecb_cc = completion(waited.get("ecb")) if waited else completion(first.get("DETACH", {}).get("ecb"))
    seen = cmp_ if cmp_ is not None else ecb_cc
    res["completion"] = None if seen is None else {"system": f"{seen[0]:03X}", "user": seen[1]}
    res["child_ended_by_itself"] = waited.get("ended") == "1" if mode != 4 else None
    res["right_code"] = seen == EXPECTED.get(mode)
    dcb = first.get("DCB")
    res["dcb_released"] = None if dcb is None else (dcb.get("try") != "00000000" or dcb.get("open") == "0")
    res["enq_held_while_held"] = held["lock"] == 4
    res["enq_released"] = after["lock"] == 0
    res["grandchild_released"] = after["tcbs"] == before["tcbs"]
    res["tcbs"] = {"before": before["tcbs"], "held": held["tcbs"], "after": after["tcbs"]}
    sp0 = first.get("SP0FREE", {})
    res["sp0_kept_by_driver"] = sp0.get("rc") == "0"
    res["total_missing_k"] = before["totk"] - freed["totk"]
    res["sp1_released"] = res["total_missing_k"] <= SP1_SLACK_K
    ds = first.get("DATASET", {})
    res["dataset_lines"] = _int(ds.get("lines"))
    for k in ("dcb_released", "enq_released", "grandchild_released", "sp1_released"):
        if res[k] is False:
            res["problems"].append(f"{k.replace('_released', '')} still held after the child ended")
    if not res["right_code"]:
        res["problems"].append(f"completion code {res['completion']} is not the expected one")
    res["outcome"] = "pass" if not res["problems"] else "fail"
    return res


def exp4(by_mode, job_failures=None):
    """by_mode: {1: lines, ...}; job_failures: {mode: [ABEND lines of the
    driver's job]} (a driver ABEND fails the run)."""
    ends = {m: one_end(m, lines) for m, lines in sorted(by_mode.items())}
    for m, fails in (job_failures or {}).items():
        if fails and m in ends:
            ends[m]["problems"].append(f"driver job failed: {fails}")
            ends[m]["outcome"] = "fail"
    all_pass = len(ends) == 4 and all(e["outcome"] == "pass" for e in ends.values())
    kept = [m for m, e in ends.items() if e.get("sp0_kept_by_driver")]
    return {"ends": ends, "pass": all_pass,
            "finding_sp0_stays_with_driver": kept,
            "outcome": "pass" if all_pass else "fail"}


def step5(probes, helper_lines):
    """probes: {'S5BASE'|'S5HELD'|'S5CANCEL'|'S5FREED': EXP2P PROBE dict};
    helper_lines: console lines of OSEX4H. CSA not freed by the CANCEL is
    the design's expected finding; the helper's FREE RC 0 proves the block
    was still allocated."""
    recs = [r for r in records(helper_lines) if r["kind"] == "HELPER"]
    hold = next((r for r in recs if r.get("ACT") == "HOLD"), None)
    free = next((r for r in recs if r.get("ACT") == "FREE"), None)
    p = {k: probes.get(k) for k in ("S5BASE", "S5HELD", "S5CANCEL", "S5FREED")}
    out = {"hold": hold, "free": free, "probes": p}
    if hold is None or hold.get("RC") != "00000000":
        out["outcome"] = "not run (the helper obtained no CSA)"
        return out
    if p["S5CANCEL"] and p["S5FREED"]:
        out["csa_returned_by_cancel"] = p["S5CANCEL"]["csafree"] - p["S5HELD"]["csafree"] if p["S5HELD"] else None
        out["csa_returned_by_free"] = p["S5FREED"]["csafree"] - p["S5CANCEL"]["csafree"]
    freed_ok = free is not None and free.get("RC") == "00000000"
    out["block_still_allocated_after_cancel"] = freed_ok
    out["outcome"] = ("finding: the CSA block was not freed by the cancel" if freed_ok
                      else "inconclusive (the helper's FREE did not return 0)")
    return out
