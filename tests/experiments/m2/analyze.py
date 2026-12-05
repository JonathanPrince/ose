"""OSE-201 analysis of the M2 experiment output (pure; host-tested).

Each function turns the lines one experiment printed into the outcome its
design defines (docs/research/experiments/EXP-00n-*.md), and nothing more.
Lines are found by their prefix anywhere in a console or printer line, so
job and time stamps in front of them do not matter.
"""
import re

_KV = re.compile(r"(\w+)=(\S*)")


def records(lines, tag):
    """['... EXP1 STEP stack=4096 n=1 ...'] -> [{'kind': 'STEP', 'stack': '4096', ...}]"""
    out = []
    rx = re.compile(rf"\b{tag} ([A-Z0-9]+)\b(.*)$")
    for line in lines:
        m = rx.search(line)
        if m:
            rec = {"kind": m.group(1)}
            rec.update(_KV.findall(m.group(2)))
            out.append(rec)
    return out


def _int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ EXP-001
def exp1(lines):
    """Per stack size: steps, capacity, latency summaries, storage per
    subtask; and the design's validity rules."""
    recs = records(lines, "EXP1")
    start = next((r for r in recs if r["kind"] == "START"), None)
    end = next((r for r in recs if r["kind"] == "END"), None)
    stacks = {}
    for r in recs:
        if "stack" not in r or r["kind"].startswith("R"):     # R*: diagnostic repeats, below
            continue
        s = stacks.setdefault(r["stack"], {"steps": {}, "capacity": None, "capped": None})
        if r["kind"] == "CAPPED":
            s["capped"] = _int(r.get("last_n"))
            continue
        n = r.get("n")
        st = s["steps"].setdefault(n, {"n": _int(n)})
        if r["kind"] == "STEP":
            st.update(created=_int(r.get("created")), fail=r.get("fail") == "1", endbad=_int(r.get("endbad")))
            if st["fail"]:
                s["capacity"] = st["created"]
        elif r["kind"] == "PROBE":
            st[f"freek_{r.get('at')}"] = _int(r.get("freek"))
            st[f"tcbs_{r.get('at')}"] = _int(r.get("tcbs"))
        elif r["kind"] == "LATSUM":
            st["lat_us"] = {k: _int(r.get(k)) for k in ("min", "median", "p95", "max")}
        elif r["kind"] == "LAT":
            st.setdefault("lat_all", []).extend(_int(v) for v in r.get("us", "").split(",") if v)
    for s in stacks.values():
        for st in s["steps"].values():
            made = st.get("created") or 0
            if made and st.get("freek_before") is not None and st.get("freek_full") is not None:
                st["k_per_subtask"] = round((st["freek_before"] - st["freek_full"]) / made, 2)
            if made and st.get("tcbs_full") is not None and st.get("tcbs_before") is not None:
                st["tcbs_added"] = st["tcbs_full"] - st["tcbs_before"]
    problems = []
    if start is None or end is None:
        problems.append("no START or END line (the program did not finish)")
    for size, s in stacks.items():
        for st in s["steps"].values():
            if st.get("endbad"):
                problems.append(f"stack {size} n={st['n']}: {st['endbad']} subtask(s) did not end RC 0 or stay")
            lat = st.get("lat_all") or []
            if st.get("created") is not None and len(lat) != st["created"]:
                problems.append(f"stack {size} n={st['n']}: {len(lat)} latencies for {st['created']} subtasks")
    leak_k = None
    if start and end and _int(start.get("freek")) is not None and _int(end.get("freek")) is not None:
        leak_k = _int(start["freek"]) - _int(end["freek"])
        if leak_k > 4:
            problems.append(f"private storage not returned: {leak_k} KiB less after cleanup")
    # DIAGNOSTIC outside the design: the repeats of the 4 KiB n=800 step and
    # the probes after them; never part of the design's validity rule
    diag = {"end_totalk": _int(end.get("totalk")) if end else None,
            "start_totalk": _int(start.get("totalk")) if start else None,
            "repeats": [{"rep": _int(r.get("rep")), "freek": _int(r.get("freek")), "totalk": _int(r.get("totalk"))}
                        for r in recs if r["kind"] == "RPROBE" and "rep" in r],
            "repeat_steps": [{"created": _int(r.get("created")), "endbad": _int(r.get("endbad"))}
                             for r in recs if r["kind"] == "RSTEP"],
            "repeat_after": [{"freek": _int(r.get("freek")), "tcbs": _int(r.get("tcbs"))}
                             for r in recs if r["kind"] == "RPROBE" and r.get("at") == "after"]}
    return {"start": start, "end": end, "stacks": stacks, "leak_k": leak_k,
            "valid": not problems, "problems": problems, "diagnostic": diag}


# ------------------------------------------------------------------ EXP-003
def _cc(rec):
    return _int(rec.get("sys"), None) if rec else None


def exp3(lines):
    recs = records(lines, "EXP3")
    static = {r["who"]: r for r in recs if r["kind"] == "STATIC"}
    runtime = {r["who"]: r for r in recs if r["kind"] == "RUNTIME"}
    ends = {r["role"]: r for r in recs if r["kind"] == "END"}
    read = next((r for r in recs if r["kind"] == "CROSSREAD"), None)
    write = next((r for r in recs if r["kind"] == "CROSSWRITE"), None)
    back = next((r for r in recs if r["kind"] == "READBACK"), None)
    out = {"ends": ends, "static": static, "runtime": runtime, "crossread": read,
           "crosswrite": write, "readback": back}

    a1, a2 = static.get("A1"), static.get("A2")
    if a1 and a2:
        sep = a1["static"] != a2["static"] and a1.get("value") == "1" and a2.get("value") == "1"
        out["h3a"] = "confirmed" if sep else "refuted"
    else:
        out["h3a"] = "inconclusive"

    full = "4096"
    if read and write and back:
        if read.get("try") == "00000000" and read.get("mark_a") == full and write.get("try") == "00000000" \
                and back.get("mark_b") == full:
            out["h3b"] = "confirmed"
        elif read.get("try") != "00000000" or write.get("try") != "00000000":
            out["h3b"] = "refused"
        else:
            out["h3b"] = "inconclusive"
    else:
        out["h3b"] = "inconclusive"

    # H-3c compares programs that were alive at the same time: A1 with A2 and
    # A1 with B. A2 has ended (and its module was freed) before B is attached,
    # so B can be loaded where A2 was; equal addresses of A2 and B say nothing
    # (OSE-201 run 20261205T135624Z-191: A2 and B both had ppa=155F48).
    pairs = [("A1", "A2"), ("A1", "B")]
    if all(runtime.get(w) for w in ("A1", "A2", "B")):
        differ = all(runtime[x]["ppa"] != runtime[y]["ppa"] and runtime[x]["grt"] != runtime[y]["grt"]
                     for x, y in pairs)
        out["h3c"] = "confirmed" if differ else "refuted"
        out["h3c_pairs"] = [f"{x}-{y}" for x, y in pairs]
    else:
        out["h3c"] = "inconclusive"
    out["abended"] = [k for k, v in ends.items() if (_cc(v) or 0) != 0 or (_int(v.get("user")) or 0) != 0]
    return out


# ------------------------------------------------------------------ EXP-005
def exp5(lines):
    """Per environment (PARM: BATCH or TSO): the ACEE and the ASXBPSWD
    count. The password is never in the lines; only the count is."""
    by = {}
    cur = None
    for r in records(lines, "EXP5"):
        if r["kind"] == "ENV":
            cur = by.setdefault(r.get("where", "?"), {})
            cur["env"] = r
        elif cur is not None:
            cur[r["kind"].lower()] = r
    out = {}
    for where, d in by.items():
        acee, pw = d.get("acee", {}), d.get("pswd", {})
        res = {
            "acee_present": acee.get("try") == "00000000" and acee.get("eye") == "ok",
            "acee_user": acee.get("usri"), "acee_group": acee.get("grpn"), "acee_sp": _int(acee.get("sp")),
            "asxbuser": d.get("asxbuser", {}).get("user"),
            "pswd_readable": pw.get("readable") == "1", "pswd_count": _int(pw.get("count")),
            "pswd_try": pw.get("try"),
        }
        if pw.get("readable") is None:
            res["pswd"] = "not run"
        elif res["pswd_readable"] and (res["pswd_count"] or 0) > 0:
            res["pswd"] = "FINDING: readable, count > 0"
        else:
            res["pswd"] = "no exposure"
        out[where] = res
    return out


# ------------------------------------------------------------------ EXP-006
XM_WORDS = re.compile(r"linkage table|entry table|authori[sz]ation index|linkage index", re.I)


def macro_scan(texts: dict):
    """texts: macro name -> text. Field lines whose description names a
    cross-memory structure."""
    hits = []
    for name, text in texts.items():
        for i, line in enumerate(text.splitlines(), 1):
            if XM_WORDS.search(line):
                hits.append(f"{name}:{i}: {line.strip()[:72]}")
    return hits


def exp6(hercules_lines, console_lines, scan_hits):
    arch = [l for l in hercules_lines if re.search(r"HHC00811I|HHC02204I|HHC01417I", l)]
    facilities = [l for l in hercules_lines if re.search(r"HHC00151I|HHC00898W|HHC00890I|HHC00891I", l)]
    contrary = list(scan_hits) + [l for l in console_lines + facilities if XM_WORDS.search(l)]
    return {"architecture": arch, "facility_lines": facilities, "scan_hits": list(scan_hits),
            "outcome": "contrary evidence" if contrary else "none found in the inspected structures",
            "contrary": contrary}
