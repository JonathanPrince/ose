"""OSE-202 analysis of EXP-002 (pure; host-tested).

Turns what the guest driver recorded (exp2_guest.py `events`) into the
measurements and the outcome the design defines
(docs/research/experiments/EXP-002-address-space-start.md), nothing more:

- command-to-WTO latency (median, p95), from the driver's own clock: the
  time it sent `S OSEXP2...` and the time it first saw that instance's
  `EXP2 UP` line on the console (poll interval 0.05 s: the resolution; the
  values are "at most" that many polls);
- CSA and SQA per address space, from the probe medians (EXP2P) after each
  step, against the baseline probe;
- the maximum number of concurrent instances and the console lines of the
  START that did not produce an instance;
- time to release: from the driver sending the stop command to the
  instance's `$HASP395 ... ENDED`; the probe after the last stop shows
  whether the ASIDs are free again;
- validity: every started instance wrote its WTO, every stopped instance
  ended by its stop command, and after the last stop common storage is
  within 4 KiB of the baseline (absolute difference; CSA free and SQA left
  each) and the assigned ASIDs are back to the baseline. Common storage or
  ASIDs not returned is the design's finding.

Fail closed (review R202-4, the standard of OSE-201 R201-1/4/5): the
outcome ("valid" / "invalid") is given only on complete evidence. Every
probe must be re-derivable from its own lines (three SNAPs, all read, RC
0000, PROBE = their median, unique tag); the series must be BASE, the step
probes, the probes after the stop; the starts must reach the failure point
(exactly one START without an instance, the last); every instance must be
bound one-to-one: its START (distinct STC, ASID, job OSEXP2), its UP and
exactly one stop of its STC. Anything else is "incomplete: ...".
"""
import re

LIMIT = 4096                 # bytes: the design's "within 4 KB"

_KV = re.compile(r"(\w+)=(\S*)")
_INT = re.compile(r"-?\d+")
SNAP_FIELDS = ("cfree", "cblk", "cbig", "csize", "sqa", "maxu", "asg")
PROBE_FIELDS = ("csafree", "sqaleft", "assigned", "maxu", "good")


def records(lines, tag="EXP2"):
    """['... EXP2 PROBE tag=BASE csafree=1 ...'] -> [{'kind': 'PROBE', 'tag': 'BASE', ...}]"""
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
    if isinstance(v, int) and not isinstance(v, bool):
        return v
    return int(v) if isinstance(v, str) and _INT.fullmatch(v) else default


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def probe(lines):
    """The PROBE record of one EXP2P job (its console lines) as ints, or None
    (not checked: see checked_probe)."""
    for r in records(lines):
        if r["kind"] == "PROBE":
            return {k: (_int(v) if k != "tag" and k != "kind" else v) for k, v in r.items()}
    return None


def checked_probe(lines, rc, tag):
    """(probe, problems): the PROBE of one EXP2P job only if the job ended RC
    0000, it printed exactly the three SNAPs i=0,1,2, each read (try 0) with
    every field an integer in range, exactly one PROBE with this tag and
    good=3, and the PROBE's values are exp2p.c's median (v[n/2] of the
    sorted three) of the SNAPs."""
    problems = []
    recs = records(lines)
    if rc != "0000":
        problems.append(f"RC {rc}")
    snaps = [r for r in recs if r["kind"] == "SNAP"]
    if sorted(r.get("i") for r in snaps) != ["0", "1", "2"]:
        problems.append(f"SNAP i={[r.get('i') for r in snaps]}, not 0,1,2")
    for r in snaps:
        if r.get("try") != "00000000" or not all(_int(r.get(f), -1) >= 0 for f in SNAP_FIELDS) \
                or _int(r.get("maxu"), 0) <= 0 or _int(r.get("asg"), 0) > _int(r.get("maxu"), 0):
            problems.append(f"SNAP i={r.get('i')} not read or malformed")
    probes = [r for r in recs if r["kind"] == "PROBE"]
    if len(probes) != 1:
        problems.append(f"PROBE (found {len(probes)})")
        return None, problems
    p = probes[0]
    if p.get("tag") != tag:
        problems.append(f"PROBE tag={p.get('tag')}, not {tag}")
    if not all(_int(p.get(f), -1) >= 0 for f in PROBE_FIELDS) or p.get("good") != "3":
        problems.append("PROBE fields or good=3")
    if not problems:
        for pf, sf in (("csafree", "cfree"), ("sqaleft", "sqa"), ("assigned", "asg")):
            med = sorted(_int(r[sf]) for r in snaps)[1]
            if _int(p[pf]) != med:
                problems.append(f"PROBE {pf}={p[pf]} is not the SNAP median {med}")
        if any(r["maxu"] != p["maxu"] for r in snaps):
            problems.append("PROBE maxu differs from the SNAPs")
    if problems:
        return None, problems
    return {"tag": p["tag"], **{f: _int(p[f]) for f in PROBE_FIELDS}}, []


def _pct(values, p):
    """Nearest-rank percentile (p in 0..100) of a non-empty list."""
    v = sorted(values)
    k = max(0, min(len(v) - 1, -(-p * len(v) // 100) - 1))
    return v[k]


def _summary(values):
    if not values:
        return None
    return {"n": len(values), "min": min(values), "median": _pct(values, 50),
            "p95": _pct(values, 95), "max": max(values)}


def _cycle(events, c, missing, base_required):
    """Check one cycle's probes, starts and stops; return what the outcome needs."""
    pre = "" if c == 1 else f"C{c}"
    probes = [p for p in events.get("probes", []) if p.get("cycle", 1) == c]
    starts = [s for s in events.get("starts", []) if s.get("cycle", 1) == c]
    stops = [s for s in events.get("stops", []) if s.get("cycle", 1) == c]
    checked = []
    for p in probes:
        pr, probs = checked_probe(p.get("lines") or [], p.get("rc"), p.get("tag"))
        if probs:
            missing.append(f"probe {p.get('tag')}: {probs}")
        checked.append((p, pr))
    tags = [p.get("tag") for p in probes]
    if len(set(tags)) != len(tags):
        missing.append(f"cycle {c}: probe tags not unique {tags}")
    step_rx = re.compile(rf"{pre}N(\d+)$")
    end_rx = re.compile(rf"{pre}END\d$")
    order = []
    for p, pr in checked:
        t = p.get("tag") or ""
        kind = "BASE" if t == "BASE" and c == 1 else "N" if step_rx.match(t) else "END" if end_rx.match(t) else None
        if kind is None:
            missing.append(f"cycle {c}: unexpected probe tag {t}")
            continue
        if kind == "N" and int(step_rx.match(t).group(1)) != p.get("running"):
            missing.append(f"probe {t}: running={p.get('running')} disagrees with its tag")
        if kind == "BASE" and p.get("running") != 0:
            missing.append("probe BASE: instances running")
        order.append((kind, p, pr))
    kinds = [k for k, _p, _pr in order]
    want = (["BASE"] if base_required else [])
    if kinds[:len(want)] != want or "N" not in kinds or "END" not in kinds \
            or kinds != want + ["N"] * kinds.count("N") + ["END"] * kinds.count("END"):
        missing.append(f"cycle {c}: probe series {kinds}, not {'BASE, ' if want else ''}steps, ends")
    base = next((pr for k, _p, pr in order if k == "BASE"), None)
    final = next((pr for k, _p, pr in reversed(order) if k == "END"), None)
    steps = [(p, pr) for k, p, pr in order if k == "N"]

    up = [s for s in starts if not s.get("failed")]
    failed = [s for s in starts if s.get("failed")]
    if not up:
        missing.append(f"cycle {c}: no instance started")
    for s in up:
        if not (_int(s.get("stc"), -1) > 0 and re.fullmatch(r"[0-9A-F]{4}", str(s.get("asid")))
                and s.get("jobname") == "OSEXP2" and _num(s.get("t_sent")) and _num(s.get("t_up"))
                and s["t_up"] >= s["t_sent"] and re.search(rf"STC\s+{s.get('stc')}\b.*EXP2 UP asid={s.get('asid')}\b",
                                                           s.get("line") or "")):
            missing.append(f"start {s.get('cmd')}: STC/ASID/job/UP line/times not consistent")
    for key in ("stc", "asid", "cmd"):
        vals = [s.get(key) for s in up]
        if len(set(vals)) != len(vals):
            missing.append(f"cycle {c}: started instances share a {key}")
    if c == 1:
        if len(failed) != 1 or starts[-1:] != failed:
            missing.append(f"cycle 1: {len(failed)} START(s) without an instance; the design needs exactly "
                           "one, the last (the failure point)")
        elif not failed[0].get("lines"):
            missing.append("the failed START has no console lines")
    elif failed:
        missing.append(f"cycle {c}: START without an instance")
    by_stc = {}
    for s in stops:
        by_stc.setdefault(s.get("stc"), []).append(s)
    for s in up:
        n = len(by_stc.get(s.get("stc"), []))
        if n != 1:
            missing.append(f"STC {s.get('stc')}: {n} stops")
    strays = sorted(str(k) for k in by_stc if k not in {s.get("stc") for s in up})
    if strays:
        missing.append(f"cycle {c}: stops of instances not started by the driver: STC {strays}")
    for s in stops:
        if not (_num(s.get("t_sent")) and (s.get("t_ended") is None or (_num(s["t_ended"])
                                                                        and s["t_ended"] >= s["t_sent"]))):
            missing.append(f"stop STC {s.get('stc')}: times not consistent")
    return {"base": base, "final": final, "steps": steps, "up": up, "failed": failed, "stops": stops}


def exp2(events):
    """events: {'probes': [{'tag', 'cycle', 'running', 'rc', 'lines'}...],
                'starts': [{'k', 'cycle', 'cmd', 't_sent', 't_up', 'stc', 'asid', 'jobname',
                            'line', 'failed', 'lines'}...],
                'stops':  [{'stc', 'cycle', 'cmd', 't_sent', 't_end', 't_ended', 'how'}...]}"""
    missing = []
    c1 = _cycle(events, 1, missing, True)
    base, final = c1["base"], c1["final"]
    if base and any(pr and pr["maxu"] != base["maxu"] for p in events.get("probes", [])
                    for pr in [checked_probe(p.get("lines") or [], p.get("rc"), p.get("tag"))[0]]):
        missing.append("ASVTMAXU differs between probes")
    up, failed, stops = c1["up"], c1["failed"], c1["stops"]
    lat_ms = [round((s["t_up"] - s["t_sent"]) * 1000) for s in up if _num(s.get("t_up")) and _num(s.get("t_sent"))]
    steps = []
    for p, pr in c1["steps"]:
        n = p.get("running") or 0
        if not (pr and base) or n <= 0:
            continue
        csa = base["csafree"] - pr["csafree"]
        sqa = base["sqaleft"] - pr["sqaleft"]
        steps.append({"running": n, "csa_used": csa, "sqa_used": sqa,
                      "csa_per_as": round(csa / n), "sqa_per_as": round(sqa / n),
                      "asids_added": pr["assigned"] - base["assigned"]})
    rel_ms = [round((s["t_ended"] - s["t_sent"]) * 1000) for s in stops
              if _num(s.get("t_ended")) and _num(s.get("t_sent"))]

    # DIAGNOSTIC outside the design: cycles 2.. (same count started and
    # stopped again); checked as strictly, reported separately
    diag, diag_missing = [], []
    cycles = sorted({p.get("cycle", 1) for p in events.get("probes", [])} - {1})
    for c in cycles:
        before = len(diag_missing)
        cc = _cycle(events, c, diag_missing, False)
        peak = next((pr for p, pr in reversed(cc["steps"])), None)
        end = cc["final"]
        d = {"cycle": c, "started": len(cc["up"]), "complete": len(diag_missing) == before,
             "peak_running": cc["steps"][-1][0].get("running") if cc["steps"] else None}
        if base and peak and end:
            d.update(sqa_used_at_peak=base["sqaleft"] - peak["sqaleft"],
                     csa_not_returned=base["csafree"] - end["csafree"],
                     sqa_not_returned=base["sqaleft"] - end["sqaleft"],
                     asids_still_assigned=end["assigned"] - base["assigned"])
        diag.append(d)

    out = {"diagnostic_cycles": diag, "diagnostic_missing": diag_missing, "baseline": base, "final": final,
           "maxu": base["maxu"] if base else None, "max_concurrent": len(up),
           "start_failure": failed[0] if len(failed) == 1 else None,
           "latency_ms": _summary(lat_ms), "release_ms": _summary(rel_ms), "steps": steps,
           "missing": missing, "complete": not missing}
    problems, finding = [], None
    if missing:
        out.update(returned=None, valid=None, problems=problems, finding=None,
                   outcome=f"incomplete: {missing}")
        return out
    not_ended = [s["stc"] for s in stops if s.get("t_ended") is None]
    if not_ended:
        problems.append(f"stopped instance(s) did not end: STC {not_ended}")
    by_timer = [s["stc"] for s in stops if s.get("how") != "STOP"]
    if by_timer:
        problems.append(f"instance(s) ended other than by the stop command: STC {by_timer}")
    returned = {"csa_not_returned": base["csafree"] - final["csafree"],
                "sqa_not_returned": base["sqaleft"] - final["sqaleft"],
                "asids_still_assigned": final["assigned"] - base["assigned"]}
    if abs(returned["csa_not_returned"]) > LIMIT or abs(returned["sqa_not_returned"]) > LIMIT \
            or returned["asids_still_assigned"] != 0:
        finding = (f"common storage or ASIDs not returned after all instances ended: CSA "
                   f"{returned['csa_not_returned']} bytes, SQA {returned['sqa_not_returned']} bytes, "
                   f"ASIDs {returned['asids_still_assigned']}")
        problems.append(finding)
    out.update(returned=returned, valid=not problems, problems=problems, finding=finding,
               outcome="valid" if not problems else "invalid")
    return out


def listds_members(text, dsn):
    """The member names TSO LISTDS '<dsn>' MEMBERS printed, from its LAST
    occurrence in the printer text (the cleanup job's), between --MEMBERS--
    and END; None if no such listing. Run 20261205T170557Z-556: a bare
    member-name line elsewhere in the printer file (the setup job's IEBUPDTE
    listing) must not count."""
    lines = text.split("\n")
    start = None
    for i, l in enumerate(lines):
        if l.strip() == f"LISTDS '{dsn}' MEMBERS":
            start = i
    if start is None:
        return None
    members, inside = [], False
    for l in lines[start + 1:]:
        s = l.strip()
        if s == "--MEMBERS--":
            inside = True
        elif inside and (s == "END" or s.startswith("LISTDS ") or not s):
            break
        elif inside:
            members.append(s)
    return members if inside else None
