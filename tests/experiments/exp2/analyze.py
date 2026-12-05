"""OSE-202 analysis of EXP-002 (pure; host-tested).

Turns what the guest driver recorded (exp2_guest.py `events`) into the
measurements and the outcome the design defines
(docs/research/experiments/EXP-002-address-space-start.md), nothing more:

- command-to-WTO latency (median, p95), from the driver's own clock: the
  time it sent `S OSEXP2...` and the time it first saw that instance's
  `EXP2 UP` line on the console (poll interval 0.05 s: the resolution; a
  value at the resolution means "at most that");
- CSA and SQA per address space, from the probe medians (EXP2P) after each
  step, against the baseline probe;
- the maximum number of concurrent instances and the console lines of the
  START that did not produce an instance;
- time to release: from the driver sending the stop command to the
  instance's `$HASP395 ... ENDED`; the probe after the last stop shows
  whether the ASIDs are free again;
- validity: every started instance wrote its WTO, every stopped instance
  ended, and common storage after the last stop is within 4 KiB of the
  baseline (CSA free and SQA left, each). Common storage not returned is
  the design's finding.
"""
import re

LIMIT = 4096                 # bytes: the design's "within 4 KB"

_KV = re.compile(r"(\w+)=(\S*)")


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
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def probe(lines):
    """The PROBE record of one EXP2P job (its console lines) as ints, or None."""
    for r in records(lines):
        if r["kind"] == "PROBE":
            return {k: (_int(v) if k != "tag" and k != "kind" else v) for k, v in r.items()}
    return None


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


def exp2(events):
    """events: {'probes': [{'tag', 'running', 'probe'}...],
                'starts': [{'k', 'cmd', 't_sent', 't_up', 'stc', 'asid', 'failed', 'lines'}...],
                'stops':  [{'stc', 'cmd', 't_sent', 't_end', 't_ended', 'how'}...]}"""
    probes_all = events.get("probes", [])
    probes = [p for p in probes_all if p.get("cycle", 1) == 1]
    starts = [s for s in events.get("starts", []) if s.get("cycle", 1) == 1]
    stops = [s for s in events.get("stops", []) if s.get("cycle", 1) == 1]
    base = next((p["probe"] for p in probes if p["tag"] == "BASE" and p.get("probe")), None)
    final = next((p["probe"] for p in reversed(probes) if p["tag"].startswith("END") and p.get("probe")), None)

    up = [s for s in starts if not s.get("failed") and s.get("t_up") is not None]
    failed = [s for s in starts if s.get("failed")]
    lat_ms = [round((s["t_up"] - s["t_sent"]) * 1000) for s in up]

    steps = []
    for p in probes:
        pr, n = p.get("probe"), p.get("running") or 0
        if not (pr and base) or not p["tag"].startswith("N") or n <= 0:
            continue
        csa = base["csafree"] - pr["csafree"]
        sqa = base["sqaleft"] - pr["sqaleft"]
        steps.append({"running": n, "csa_used": csa, "sqa_used": sqa,
                      "csa_per_as": round(csa / n), "sqa_per_as": round(sqa / n),
                      "asids_added": pr["assigned"] - base["assigned"]})

    rel_ms = [round((s["t_ended"] - s["t_sent"]) * 1000) for s in stops if s.get("t_ended") is not None]
    problems, finding = [], None
    if base is None:
        problems.append("no baseline probe")
    if final is None:
        problems.append("no probe after the last stop")
    no_wto = [s for s in starts if not s.get("failed") and s.get("t_up") is None]
    if no_wto:
        problems.append(f"{len(no_wto)} started instance(s) wrote no EXP2 UP line")
    not_ended = [s["stc"] for s in stops if s.get("t_ended") is None]
    if not_ended:
        problems.append(f"stopped instance(s) did not end: STC {not_ended}")
    by_timer = [s["stc"] for s in stops if s.get("how") not in (None, "STOP")]
    if by_timer:
        problems.append(f"instance(s) ended other than by the stop command: STC {by_timer}")
    unstopped = {s["stc"] for s in up} - {s["stc"] for s in stops}
    if unstopped:
        problems.append(f"instance(s) never stopped: STC {sorted(unstopped)}")
    returned = None
    if base and final:
        returned = {"csa_not_returned": base["csafree"] - final["csafree"],
                    "sqa_not_returned": base["sqaleft"] - final["sqaleft"],
                    "asids_still_assigned": final["assigned"] - base["assigned"]}
        if returned["csa_not_returned"] > LIMIT or returned["sqa_not_returned"] > LIMIT:
            finding = (f"common storage not returned after all instances ended: CSA "
                       f"{returned['csa_not_returned']} bytes, SQA {returned['sqa_not_returned']} bytes")
            problems.append(finding)
    # DIAGNOSTIC outside the design: cycles 2.. (same count started and
    # stopped again); the probe after each cycle against the baseline
    diag = []
    cycles = sorted({p.get("cycle", 1) for p in probes_all} - {1})
    for c in cycles:
        cp = [p for p in probes_all if p.get("cycle") == c and p.get("probe")]
        peak = next((p["probe"] for p in cp if re.match(rf"C{c}N\d+$", p["tag"])), None)
        end = next((p["probe"] for p in reversed(cp) if p["tag"].startswith(f"C{c}END")), None)
        cs = [s for s in events.get("starts", []) if s.get("cycle") == c]
        diag.append({"cycle": c, "started": len([s for s in cs if not s.get("failed")]),
                     "peak_running": next((p["running"] for p in cp if re.match(rf"C{c}N\d+$", p["tag"])), None),
                     "sqa_used_at_peak": base["sqaleft"] - peak["sqaleft"] if base and peak else None,
                     "csa_not_returned": base["csafree"] - end["csafree"] if base and end else None,
                     "sqa_not_returned": base["sqaleft"] - end["sqaleft"] if base and end else None,
                     "asids_still_assigned": end["assigned"] - base["assigned"] if base and end else None})
    return {"diagnostic_cycles": diag, "baseline": base, "final": final, "maxu": base.get("maxu") if base else None,
            "max_concurrent": len(up), "start_failure": failed[0] if failed else None,
            "latency_ms": _summary(lat_ms), "release_ms": _summary(rel_ms), "steps": steps,
            "returned": returned, "valid": not problems, "problems": problems, "finding": finding}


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
