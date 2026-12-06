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

Fail closed (review R202-1, the standard of OSE-201 R201-1/4/5): an end is
"pass" or "fail" only on complete evidence. Every record the outcome needs
must be there exactly once and well formed, every resource must have been
acquired (the child's HELD ok=1, the held probe shows the ENQ held by
another task and the child and grandchild TCBs), records must agree with
each other (mode, TCB, addresses, completion codes) and the job's RUN and
CHECK steps must end RC 0000. Review R202-6 adds: DETACH rc=0; the
grandchild's TCBOTC is the child's TCB and its TCB is the one the child's
CTHDTASK names (HELD gtcb); GRAND, HELD and the held probe count the same
TCBs. Otherwise the end is "incomplete: ...".

Rules (stated here, used by the note):
- grandchild released: ASXBTCBS "after" equals "before" (the child and its
  thread both gone; "held" is "before" + 2);
- ENQ released: testlock() "after" is 0 (it was 4, held by another task,
  at "held");
- DCB released: the child's DCB open flag (DCBOFOPN) is off after the end,
  or its storage could not be read (try() not 0: freed with the task);
- subpool 1 released: subpool 0's total after the driver freed the child's
  subpool 0 block ("freed") is at most 60 KiB below "before"; a held 64 KiB
  subpool 1 block would leave at least 64 KiB missing (OSE-201 showed the
  total moves by a few KiB between probes, the largest block by more);
- subpool 0 kept: the driver's conditional FREEMAIN of the child's subpool 0
  block returned 0 (the block was still allocated, in the driver's subpool 0).
- completion code: ends 1-3 from the end-of-task ECB (posted, X'40' bit)
  and TCBCMP, which must agree in their low 24 bits; end 4 from the ECB
  after DETACH (TCBCMP before it must still be 0: the child was waiting).
  Expected: end 1 none (system 000, user 0); end 2 user 1; end 3 system
  0C4; end 4 system 33E.
- the data set: read back by the driver; end 1 (normal return, the C
  runtime closes the file) must read back the 3 records; for ends 2-4 the
  number read back is reported (records still in the C runtime's buffer
  when the task is ended are lost: an observation, not a resource).
"""
import re

_KV = re.compile(r"(\w+)=(\S*)")
_INT = re.compile(r"-?\d+")
MODES = {1: "RETURN", 2: "ABEND", 3: "S0C4", 4: "DETACH"}
EXPECTED = {1: (0x000, 0), 2: (0x000, 1), 3: (0x0C4, 0), 4: (0x33E, 0)}
SP1_SLACK_K = 60
POSTED = 0x40000000
RECORDS = 3                                  # exp4c.c writes three records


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
    if base == 10:
        return int(v) if isinstance(v, str) and _INT.fullmatch(v) else None
    try:
        return int(v, base)
    except (TypeError, ValueError):
        return None


def _is_hex(v, width):
    return isinstance(v, str) and re.fullmatch(rf"[0-9A-F]{{{width}}}", v) is not None


def _bad(rec, spec):
    """spec: field -> ('hex', width) | ('int', lo, hi) | ('in', values). The bad fields."""
    out = []
    for f, t in spec.items():
        v = rec.get(f)
        if t[0] == "hex":
            ok = _is_hex(v, t[1])
        elif t[0] == "int":
            i = _int(v)
            ok = i is not None and (t[1] is None or i >= t[1]) and (t[2] is None or i <= t[2])
        else:
            ok = v in t[1]
        if not ok:
            out.append(f)
    return out


def completion(word):
    """TCBCMP or an end-of-task ECB as hex -> (system code, user code)."""
    v = _int(word, 16)
    if v is None:
        return None
    return (v >> 12) & 0xFFF, v & 0xFFF


PROBE = {"sp0k": ("int", 0, None), "sp1k": ("int", 0, None), "totk": ("int", 0, None),
         "tcbs": ("int", 1, None), "lock": ("in", ("0", "4", "8"))}


def one_end(mode, lines, step_rcs=None):
    """mode 1-4; lines: the console lines of the job (driver and child);
    step_rcs: {'RUN': '0000', 'CHECK': '0000'} of the job."""
    recs = records(lines)
    res = {"mode": mode, "name": MODES.get(mode), "problems": []}
    missing = []

    def one(kind, spec, label=None, where=None):
        got = [r for r in recs if r["kind"] == kind and (where is None or all(r.get(k) == v
                                                                              for k, v in where.items()))]
        label = label or kind
        if len(got) != 1:
            missing.append(f"{label} (found {len(got)})")
            return None
        bad = _bad(got[0], spec)
        if bad:
            missing.append(f"{label} {bad}")
            return None
        return got[0]

    if mode not in MODES:
        missing.append(f"mode {mode}")
    probes = {at: one("PROBE", PROBE, f"PROBE at={at}", {"at": at}) for at in ("before", "held", "after", "freed")}
    extra = [r.get("at") for r in recs if r["kind"] == "PROBE" and r.get("at") not in probes]
    if extra:
        missing.append(f"PROBE at={extra}")
    att = one("ATTACH", {"rc": ("in", ("0",)), "tcb": ("hex", 6)})
    ready = one("READY", {"posted": ("in", ("1",))})
    child = one("CHILD", {"tcb": ("hex", 6), "mode": ("in", (str(mode),)), "sp0": ("hex", 6), "sp1": ("hex", 6)})
    grand = one("GRAND", {"tcb": ("hex", 6), "otc": ("hex", 6), "tcbs": ("int", 1, None)})
    held = one("HELD", {"lockrc": ("in", ("0",)), "fp": ("hex", 6), "dcb": ("hex", 6),
                        "written": ("in", (str(RECORDS),)), "gtask": ("hex", 6), "gtcb": ("hex", 6),
                        "tcbs": ("int", 1, None),
                        "ok": ("in", ("1",))})
    tcbcmp = one("TCBCMP", {"try": ("in", ("00000000",)), "cmp": ("hex", 8)})
    det = one("DETACH", {"rc": ("in", ("0",)), "ecb": ("hex", 8)})          # R202-6: DETACH succeeded
    dcb = one("DCB", {"try": ("hex", 8), "addr": ("hex", 6), "oflgs": ("hex", 2), "open": ("in", ("0", "1"))})
    sp0 = one("SP0FREE", {"addr": ("hex", 6), "rc": ("int", None, None)})
    ds = one("DATASET", {"open": ("in", ("1",)), "lines": ("int", 0, RECORDS)})
    end = one("END", {"mode": ("in", (str(mode),))})
    if mode in (1, 2, 3):
        waited = one("WAITED", {"ended": ("in", ("0", "1")), "ecb": ("hex", 8)})
        ending = one("ENDING", {"mode": ("in", (str(mode),))})
    else:                                           # end 4: the child never runs past hold
        waited = ending = None
        for k in ("WAITED", "ENDING"):
            if any(r["kind"] == k for r in recs):
                missing.append(f"{k} in end 4 (the child should still be waiting)")
    if recs and recs[-1]["kind"] != "END":
        missing.append("END is not the last record")

    # relations between the records
    if att and child and att["tcb"] != child["tcb"]:
        missing.append(f"CHILD tcb={child['tcb']} is not the attached TCB {att['tcb']}")
    if child and (child["sp0"] == "000000" or child["sp1"] == "000000" or child["sp0"] == child["sp1"]):
        missing.append("CHILD sp0/sp1 not two acquired blocks")
    if held and "000000" in (held["fp"], held["dcb"], held["gtask"]):
        missing.append("HELD fp/dcb/gtask not acquired")
    if grand and child and grand["tcb"] == child["tcb"]:
        missing.append("GRAND tcb is the child's")
    # R202-6: the grandchild is the child's thread: attached by the child
    # (its TCBOTC) and the TCB of the CTHDTASK the child holds
    if grand and child and grand["otc"] != child["tcb"]:
        missing.append(f"GRAND otc={grand['otc']} is not the child's TCB {child['tcb']}")
    if grand and held and held["gtcb"] != grand["tcb"]:
        missing.append(f"HELD gtcb={held['gtcb']} is not the GRAND tcb {grand['tcb']}")
    if "000000" in [r["tcb"] for r in (att, child, grand) if r]:
        missing.append("a TCB address of 0")
    if dcb and held and dcb["addr"] != held["dcb"]:
        missing.append(f"DCB addr={dcb['addr']} is not the child's DCB {held['dcb']}")
    if dcb and dcb["try"] == "00000000" and dcb["open"] != str(int(bool(int(dcb["oflgs"], 16) & 0x10))):
        missing.append("DCB open disagrees with oflgs")
    if dcb and dcb["try"] != "00000000" and dcb["open"] != "0":
        missing.append("DCB open=1 although it could not be read")
    if sp0 and child and sp0["addr"] != child["sp0"]:
        missing.append(f"SP0FREE addr={sp0['addr']} is not the child's subpool 0 block {child['sp0']}")
    b, h, a, f = (probes[k] for k in ("before", "held", "after", "freed"))
    if b and h:
        if h["lock"] != "4":
            missing.append(f"held probe lock={h['lock']}: the ENQ was not held by the child")
        if _int(h["tcbs"]) != _int(b["tcbs"]) + 2:
            missing.append(f"held probe tcbs={h['tcbs']}: not before+2 (child and grandchild)")
        # R202-6: the child's own counts, taken while it holds, agree
        for r in (grand, held):
            if r and r["tcbs"] != h["tcbs"]:
                missing.append(f"{r['kind']} tcbs={r['tcbs']} disagrees with the held probe tcbs={h['tcbs']}")
    if b and b["lock"] != "0":
        missing.append(f"before probe lock={b['lock']}: the ENQ was not free")
    rcs = step_rcs or {}
    for step in ("RUN", "CHECK"):
        if rcs.get(step) != "0000":
            missing.append(f"job step {step} RC {rcs.get(step)}")

    # the completion code
    seen = None
    if mode in (1, 2, 3) and waited and tcbcmp:
        ecb = int(waited["ecb"], 16)
        if waited["ended"] == "1":
            if not ecb & POSTED:
                missing.append("WAITED ended=1 but the ECB is not posted")
            elif (ecb & 0xFFFFFF) != (int(tcbcmp["cmp"], 16) & 0xFFFFFF):
                missing.append(f"TCBCMP {tcbcmp['cmp']} disagrees with the ECB {waited['ecb']}")
            else:
                seen = completion(waited["ecb"])
        elif ecb & POSTED or int(tcbcmp["cmp"], 16) & 0xFFFFFF:
            missing.append(f"WAITED ended=0 but ECB {waited['ecb']} / TCBCMP {tcbcmp['cmp']} show an end")
    elif mode == 4 and det and tcbcmp:
        ecb = int(det["ecb"], 16)
        if int(tcbcmp["cmp"], 16) & 0xFFFFFF:
            missing.append(f"end 4: TCBCMP {tcbcmp['cmp']} before DETACH: the child had already ended")
        elif not ecb & POSTED:
            missing.append(f"end 4: the ECB after DETACH is not posted ({det['ecb']}): no completion code")
        else:
            seen = completion(det["ecb"])
    res["missing"] = missing
    res["complete"] = not missing
    if missing:
        res["outcome"] = f"incomplete: {missing}"
        return res

    res["completion"] = None if seen is None else {"system": f"{seen[0]:03X}", "user": seen[1]}
    res["child_ended_by_itself"] = waited["ended"] == "1" if mode != 4 else None
    if mode != 4 and waited["ended"] != "1":
        res["problems"].append("the child did not end within 60 s of the post")
    res["right_code"] = seen == EXPECTED[mode]
    res["dcb_released"] = dcb["try"] != "00000000" or dcb["open"] == "0"
    res["enq_released"] = a["lock"] == "0"
    res["grandchild_released"] = _int(a["tcbs"]) == _int(b["tcbs"])
    res["tcbs"] = {"before": _int(b["tcbs"]), "held": _int(h["tcbs"]), "after": _int(a["tcbs"])}
    res["sp0_kept_by_driver"] = sp0["rc"] == "0"
    res["total_missing_k"] = _int(b["totk"]) - _int(f["totk"])
    res["sp1_released"] = res["total_missing_k"] <= SP1_SLACK_K
    res["dataset_lines"] = _int(ds["lines"])
    for k in ("dcb_released", "enq_released", "grandchild_released", "sp1_released"):
        if res[k] is False:
            res["problems"].append(f"{k.replace('_released', '')} still held after the child ended")
    if not res["right_code"]:
        res["problems"].append(f"completion code {res['completion']} is not the expected one")
    if mode == 1 and res["dataset_lines"] != RECORDS:
        res["problems"].append(f"normal return: {res['dataset_lines']} of {RECORDS} records read back")
    res["outcome"] = "pass" if not res["problems"] else "fail"
    return res


def exp4(by_mode, job_failures=None, step_rcs=None):
    """by_mode: {1: lines, ...}; job_failures: {mode: [ABEND lines of the
    driver's job]} (a driver ABEND fails the run); step_rcs: {mode: {'RUN':
    rc, 'CHECK': rc}}."""
    ends = {m: one_end(m, lines, (step_rcs or {}).get(m)) for m, lines in sorted(by_mode.items())}
    for m, fails in (job_failures or {}).items():
        if fails and m in ends:
            ends[m]["problems"].append(f"driver job failed: {fails}")
            ends[m]["outcome"] = "fail"
    complete = set(ends) == set(MODES) and all(e["complete"] for e in ends.values())
    kept = [m for m, e in ends.items() if e.get("sp0_kept_by_driver")]
    if not complete:
        outcome = "incomplete"
    else:
        outcome = "pass" if all(e["outcome"] == "pass" for e in ends.values()) else "fail"
    return {"ends": ends, "complete": complete, "pass": outcome == "pass",
            "finding_sp0_stays_with_driver": kept, "outcome": outcome}


def step5(probes, probe_missing, helper_lines, cancelled):
    """Step 5 without any FREE (review R202-2): the helper OSEX4H obtains
    4 KiB of CSA and waits; its address space is cancelled; CSA is measured.
    probes: {'S5BASE'|'S5HELD'|'S5CANCEL'|'S5LATE': checked EXP2P probe}
    (exp2/analyze.checked_probe); probe_missing: {tag: [problems]};
    helper_lines: console lines of OSEX4H; cancelled: the driver saw the
    helper's $HASP395 after `C OSEXP4`.
    Outcome on complete evidence: "finding: CSA not freed by the cancel"
    (CSA free stays at least 4 KiB below the baseline after the cancel and
    60 s later), "CSA freed by the cancel" (back within 4 KiB of the
    baseline both times), else "inconclusive"."""
    recs = [r for r in records(helper_lines) if r["kind"] == "HELPER"]
    missing = []
    holds = [r for r in recs if r.get("ACT") == "HOLD"]
    others = [r.get("ACT") for r in recs if r.get("ACT") != "HOLD"]
    hold = holds[0] if len(holds) == 1 else None
    if hold is None:
        missing.append(f"HELPER ACT=HOLD (found {len(holds)})")
    elif hold.get("RC") != "00000000" or not _is_hex(hold.get("CSA"), 8) or hold["CSA"] == "00000000":
        missing.append("HELPER ACT=HOLD without a block (RC, CSA)")
    if others:
        missing.append(f"other helper records {others} (WEND: it was not cancelled)")
    if not cancelled:
        missing.append("the helper's address space did not end after the cancel")
    for tag in ("S5BASE", "S5HELD", "S5CANCEL", "S5LATE"):
        if not probes.get(tag) or (probe_missing or {}).get(tag):
            missing.append(f"probe {tag} {(probe_missing or {}).get(tag) or 'missing'}")
    out = {"hold": hold, "probes": probes, "missing": missing, "complete": not missing}
    if missing:
        out["outcome"] = f"incomplete: {missing}"
        return out
    base, held, can, late = (probes[t]["csafree"] for t in ("S5BASE", "S5HELD", "S5CANCEL", "S5LATE"))
    out["csa_taken_by_hold"] = base - held
    out["csa_below_base_after_cancel"] = base - can
    out["csa_below_base_60s_later"] = base - late
    if base - held < 4096:
        out["outcome"] = "inconclusive (the held block is not visible in CSA free)"
    elif base - can >= 4096 and base - late >= 4096:
        out["outcome"] = "finding: CSA not freed by the cancel"
    elif abs(base - can) < 4096 and abs(base - late) < 4096:
        out["outcome"] = "CSA freed by the cancel"
    else:
        out["outcome"] = "inconclusive (the probes after the cancel disagree)"
    return out
