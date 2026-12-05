"""OSE-201 analysis of the M2 experiment output (pure; host-tested).

Each function turns the lines one experiment printed into the outcome its
design defines (docs/research/experiments/EXP-00n-*.md), and nothing more.
Fail closed (review R201-1): a record the outcome depends on that is missing
or unparsable makes the result "incomplete: ..." (with what is missing),
never one of the design's outcomes.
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
            "complete": start is not None and end is not None and bool(stacks),
            "valid": not problems, "problems": problems, "diagnostic": diag}


# ------------------------------------------------------------------ EXP-003
def _hex(v):
    try:
        return int(v, 16)
    except (TypeError, ValueError):
        return None


def _cc(rec):
    """The system completion code of an END record (sys=, three hex digits)."""
    return _hex(rec.get("sys")) if rec else None


EXP3_RUNTIME = ("DRV", "A1", "A2", "B")
EXP3_ENDS = ("A1", "A2", "B")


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
    missing = [f"STATIC {w}" for w in ("A1", "A2") if not (static.get(w, {}).get("static")
                                                          and static[w].get("value"))]
    missing += [f"RUNTIME {w}" for w in EXP3_RUNTIME if not (runtime.get(w, {}).get("ppa")
                                                            and runtime[w].get("grt"))]
    missing += [n for n, r in (("CROSSREAD", read), ("CROSSWRITE", write), ("READBACK", back)) if r is None]
    missing += [f"END {w}" for w in EXP3_ENDS if _cc(ends.get(w)) is None
                or _int(ends.get(w, {}).get("user"), None) is None]
    out["missing"] = missing
    out["abended"] = [k for k in EXP3_ENDS if k in ends and k not in missing
                      and ((_cc(ends[k]) or 0) != 0 or (_int(ends[k].get("user")) or 0) != 0)]
    out["complete"] = not missing
    if missing or out["abended"]:
        why = f"incomplete: missing {missing}" if missing else f"incomplete: abended {out['abended']}"
        out.update(h3a=why, h3b=why, h3c=why)
        return out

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
        missing = []
        if d["env"].get("asxb") != "ok":
            missing.append("ENV asxb=ok")
        if not d.get("asxbuser", {}).get("try"):
            missing.append("ASXBUSER")
        if acee.get("try") is None or (acee.get("try") == "00000000"
                                       and not (acee.get("eye") and _int(acee.get("sp")) is not None
                                                and acee.get("usri") and acee.get("grpn"))):
            missing.append("ACEE (try, eye, sp, usri, grpn)")
        count = _int(pw.get("count"))
        if pw.get("try") is None or pw.get("readable") not in ("0", "1") or count is None \
                or (pw.get("readable") == "1" and count < 0):
            missing.append("PSWD (try, readable, count)")
        res = {
            "acee_present": acee.get("try") == "00000000" and acee.get("eye") == "ok",
            "acee_user": acee.get("usri"), "acee_group": acee.get("grpn"), "acee_sp": _int(acee.get("sp")),
            "asxbuser": d.get("asxbuser", {}).get("user"),
            "pswd_readable": pw.get("readable") == "1", "pswd_count": _int(pw.get("count")),
            "pswd_try": pw.get("try"),
        }
        res["missing"] = missing
        res["complete"] = not missing
        if missing:
            res["pswd"] = f"incomplete: missing {missing}"
        elif res["pswd_readable"] and res["pswd_count"] > 0:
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


# Facility names and descriptions in Hercules' table that belong to dual
# address space / cross-memory (review R201-2: "006_ASN_LX_REUSE  ASN-and-LX-
# Reuse Facility"; pinned hyperion featchk.h:876-877: it requires the Dual
# Address-Space feature). Underscores and hyphens both separate words there.
XM_FACILITY = re.compile(r"(^|[^A-Z])(ASN|LX)([^A-Z]|$)|DUAL[-_ ]?ADDRESS|CROSS[-_ ]?MEMORY|PROGRAM[-_ ]CALL|"
                         r"LINKAGE[-_ ](STACK|TABLE|INDEX)|ACCESS[-_ ]REGISTER|SECONDARY[-_ ]SPACE", re.I)
# One row of `facility query all` (pinned hyperion facility.c:1628-1648):
# "%3d %02X %02X %c%c%c%c%c %-27s%c%s", S/R = Y or -, D/C = 1 or 0, then '*'
# when current differs from default; such rows are HHC00891W, not I.
FAC_ROW = re.compile(r"HHC00891[IW]\s+(\d+)\s+[0-9A-F]{2}\s+[0-9A-F]{2}\s+([Y-])([Y-])([01])([01])(\*?)\s+"
                     r"(\S+)\s+\*?(.*?)\s*$")


def facility_rows(lines):
    rows = []
    for l in lines:
        m = FAC_ROW.search(l)
        if m:
            rows.append({"bit": int(m.group(1)), "supported": m.group(2) == "Y", "required": m.group(3) == "Y",
                         "default": m.group(4) == "1", "current": m.group(5) == "1",
                         "modified": m.group(6) == "*", "name": m.group(7), "description": m.group(8),
                         "status": m.group(2) + m.group(3) + m.group(4) + m.group(5) + m.group(6)})
    return rows


def exp6(hercules_lines, console_lines, scan_hits):
    arch = [l for l in hercules_lines if re.search(r"HHC00811I|HHC02204I|HHC01417I", l)]
    facilities = [l for l in hercules_lines if re.search(r"HHC00151I|HHC00898W|HHC00890I|HHC00891[IW]", l)]
    rows = facility_rows(hercules_lines)
    relevant = [r for r in rows if XM_FACILITY.search(r["name"]) or XM_FACILITY.search(r["description"])]
    active = [r for r in relevant if r["current"]]
    contrary = list(scan_hits) + [l for l in console_lines if XM_WORDS.search(l)] \
        + [f"facility {r['name']} ({r['description']}) status {r['status']}: current" for r in active]
    out = {"architecture": arch, "facility_lines": facilities, "facility_rows": len(rows),
           "scan_hits": list(scan_hits), "relevant_facilities": relevant,
           "relevant_inactive": [r for r in relevant if not r["current"]], "contrary": contrary}
    missing = []
    if not rows:
        missing.append("facility table rows (HHC00891I/W)")
    if not console_lines:
        missing.append("D A,L display")
    if not arch:
        missing.append("architecture mode lines")
    out["missing"] = missing
    out["complete"] = not missing
    if contrary:
        out["outcome"] = "contrary evidence"
    elif missing:
        out["outcome"] = f"incomplete: missing {missing}"
    else:
        out["outcome"] = "none found in the inspected structures"
    return out


# ------------------------------------------------------------------ acceptance
def accepted(exp, rc, obs):
    """Did experiment `exp` ("6", "5", "3", "1") produce complete evidence
    (review R201-1)? rc: the step RC of its batch job (EXP-005: OSEM2E5B;
    its TSO half has no job), None for EXP-006, which runs no job. Every job
    must end RC 0000. A design outcome on complete evidence (a finding or
    contrary evidence included) is accepted; incomplete evidence never is."""
    if exp == "6":
        return bool(obs) and obs.get("complete") is True
    if rc != "0000" or not obs:
        return False
    if exp == "5":
        return {"BATCH", "TSO"} <= set(obs) and all(obs[w].get("complete") is True for w in ("BATCH", "TSO"))
    if exp == "3":
        return obs.get("complete") is True and not obs.get("abended")
    if exp == "1":
        return obs.get("complete") is True
    return False
