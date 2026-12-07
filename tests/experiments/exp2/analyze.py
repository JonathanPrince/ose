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

Review R202-7 adds, against the saved console (the driver's `h.console`,
the run's mvslog.txt):
- every probe, start and stop names a cycle, and the cycles are exactly
  1..C, each with probes;
- the step probes' running counts rise and the last is the number started
  in the cycle; every probe after the stops has running 0;
- each start's UP line is on the console; R202-8: every command the driver
  sent (each START, each stop form tried) is bound to exactly one echo, in
  send order, no echo used twice and none of those texts left unbound; each
  successful START is its bound echo, then the one `$HASP373 OSEXP2
  STARTED` of its STC, then its one UP line;
- the failed START's lines are a slice of the console that begins with the
  echo of its command, holds `IEE328I S ... COMMAND ABORTED` and no EXP2 UP;
- each stop is re-derived from the console: its command is a stop form of
  its own instance (STOP_FORMS with the START's identifier, or `P OSEXP2`
  without one) and was echoed after the instance's UP line; exactly one
  `EXP2 END asid=<its ASID> how=<how>` of its STC follows the echo and
  agrees with the event's `how`; exactly one `$HASP395 OSEXP2 ENDED` of its
  STC follows that END line if and only if the event says it ended; the
  host times are ordered t_sent <= t_end <= t_ended;
- diagnostic cycles must start the same number as cycle 1 to be complete.

Review R202-9 replaces the echo search by a ledger (bind_echoes): every
experiment command echoed on the console (START/STOP/MODIFY/CANCEL naming
OSEXP2 or an Xnnn identifier) must be, one-to-one and in order, the
commands the events record (each START, including a rejected one the
driver now keeps; each stop's required `tried` forms); each command owns
the span up to the next one's echo, and its evidence (START: $HASP373 and
UP; stop: END and $HASP395; failed START: its lines) must lie in it. The
driver's own send ledger (`commands`), when present, must agree.
"""
import re

LIMIT = 4096                 # bytes: the design's "within 4 KB"
STOP_FORMS = ("P {ident}", "P OSEXP2.{ident}", "F {ident},STOP")   # exp2_guest.py tries them in turn
_ABORTED = re.compile(r"\bIEE328I\s+S\s+COMMAND ABORTED\b")
_IDENT_REJECT = re.compile(r"IEE305I|IEE535I|INVALID")             # exp2_guest.py IDENT_REJECT
_EXP_ECHO = re.compile(r"^\S+\s+\d\d\.\d\d\.\d\d\s+((?:S|P|F|C|START|STOP|MODIFY|CANCEL)\s+"
                       r"\S*(?:OSEXP2|\bX\d{3}\b)\S*)\s*$")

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


def _echo_rx(cmd):
    """MVS's echo of an operator command on the console."""
    return re.compile(rf"^\S+\s+\d\d\.\d\d\.\d\d\s+{re.escape(cmd)}\s*$")


def _ident(start_cmd):
    """S OSEXP2.Xnnn -> Xnnn; S OSEXP2 -> None; anything else -> False."""
    m = re.fullmatch(r"S OSEXP2(?:\.(X\d{3}))?", start_cmd or "")
    return False if m is None else m.group(1)


def _indexes(console, rx):
    return [i for i, line in enumerate(console) if rx.search(line)]


def console_ledger(console):
    """R202-9: every experiment command echoed on the console, in console
    order: [(index, text)]. An experiment command is an operator START, STOP,
    MODIFY or CANCEL (short forms S, P, F, C) naming OSEXP2 or an Xnnn
    identifier. Built from the console, not from the events, so a command
    the events omit (a rejected START, an untried stop form) still appears."""
    out = []
    for i, line in enumerate(console):
        m = _EXP_ECHO.match(line)
        if m:
            out.append((i, m.group(1)))
    return out


def bind_echoes(events, console):
    """R202-8/R202-9: bind the commands the events record, one-to-one and in
    order, to the console's command ledger, and give each its span.

    The recorded commands are each START (successful, failed or rejected)
    and, for each stop, every form in its `tried` list (required, ending
    with its final command), in the order the driver sent them (t_sent; a
    stop's earlier forms before its final one). They must equal the
    ledger's texts exactly, entry by entry: a missing, extra, duplicated or
    reordered echo is a problem. A command's span is from its echo to the
    next experiment command's echo (the driver sends nothing else until the
    command's evidence is in: the UP, or the stop's END and $HASP395), so
    spans never overlap and each is consumed by one command only. An
    earlier, unsuccessful stop form must have no END or $HASP395 of its STC
    in its span. If the events carry the driver's own send ledger
    (`commands`, from rework r4 on), its echoed entries must be the same
    sequence. Returns ({id(event): (echo, end of span)}, problems)."""
    uses, problems = [], []
    for s in events.get("starts", []):
        uses.append((s.get("t_sent"), 0, s.get("cmd"), s, None))
    for s in events.get("stops", []):
        tried = s.get("tried")
        if not isinstance(tried, list) or not tried or tried[-1] != s.get("cmd"):
            problems.append(f"stop STC {s.get('stc')}: tried {tried!r} is not a list ending with its command")
            tried = [s.get("cmd")]
        for j, cmd in enumerate(tried):
            last = j == len(tried) - 1
            uses.append((s.get("t_sent"), j - len(tried) + 1, cmd, s if last else None, None if last else s))
    if not all(_num(t) and isinstance(c, str) and c for t, _j, c, _e, _f in uses):
        problems.append("a command without a send time or text")
        return {}, problems
    uses.sort(key=lambda u: (u[0], u[1]))
    ledger = console_ledger(console)
    texts = [c for _t, _j, c, _e, _f in uses]
    if [t for _i, t in ledger] != texts:
        k = next((k for k, (a, b) in enumerate(zip([t for _i, t in ledger], texts)) if a != b),
                 min(len(ledger), len(texts)))
        problems.append(f"the console's experiment commands ({len(ledger)}) are not the recorded commands "
                        f"({len(texts)}) in order: first difference at #{k}: console "
                        f"{ledger[k] if k < len(ledger) else None}, recorded {texts[k] if k < len(texts) else None}")
        return {}, problems
    cmds = events.get("commands")
    if cmds is not None and [c.get("cmd") for c in cmds if c.get("echoed")] != texts:
        problems.append("the driver's send ledger differs from the console's experiment commands")
    at = {}
    for k, (_t, _j, _c, ev, tried_of) in enumerate(uses):
        span = (ledger[k][0], ledger[k + 1][0] if k + 1 < len(ledger) else len(console))
        if ev is not None:
            at[id(ev)] = span
        if tried_of is not None:
            rx = re.compile(rf"\bSTC\s+{tried_of.get('stc')}\s+(?:\+?EXP2 END|\$HASP395)")
            if any(rx.search(l) for l in console[span[0]:span[1]]):
                problems.append(f"stop STC {tried_of.get('stc')}: an earlier form ended it")
    return at, problems


def _within(span, idx):
    return span is not None and span[0] < idx < span[1]


def _failure_ok(f, console, echo_at):
    """R202-7: the failed START's lines are a console slice starting with the
    echo of its command (R202-8/9: the echo bound to it, inside its span),
    with IEE328I ... COMMAND ABORTED and no EXP2 UP."""
    lines = f.get("lines") or []
    if not lines or not _echo_rx(f.get("cmd") or "").search(lines[0]):
        return False
    if not any(_ABORTED.search(l) for l in lines) or any("EXP2 UP" in l for l in lines):
        return False
    span = echo_at.get(id(f))
    return span is not None and span[0] + len(lines) <= span[1] and console[span[0]:span[0] + len(lines)] == lines


def _rejected_ok(s, console, echo_at):
    """R202-9: a START whose identifier form MVS rejected (the driver keeps
    it, `rejected`): its span has the rejection and no EXP2 UP."""
    span = echo_at.get(id(s))
    if span is None:
        return False
    lines = console[span[0]:span[1]]
    return any(_IDENT_REJECT.search(l) for l in lines[1:]) and not any("EXP2 UP" in l for l in lines)


def _start_problems(s, console, echo_at):
    """R202-8/9: a successful START re-derived from the console: its bound
    echo, then the single `$HASP373 OSEXP2 STARTED` of its STC, then its
    single UP, both inside its span (before the next experiment command)."""
    out = []
    span = echo_at.get(id(s))
    h373 = _indexes(console, re.compile(rf"\bSTC\s+{s.get('stc')}\s+\$HASP373\s+(\S+)\s+STARTED"))
    up = [i for i, l in enumerate(console) if l == s.get("line")]
    if span is None:
        out.append("no echo of its command bound to it")
    if len(h373) != 1:
        out.append(f"{len(h373)} $HASP373 lines of the STC")
    elif not re.search(r"\$HASP373\s+OSEXP2\s+STARTED", console[h373[0]]):
        out.append(f"$HASP373 of another job: {console[h373[0]]!r}")
    if len(up) != 1:
        out.append(f"UP line on the console {len(up)} times")
    if not out and not (_within(span, h373[0]) and _within(span, up[0]) and h373[0] < up[0]):
        out.append("echo, $HASP373 and UP not in that order within the START's span")
    return out


def _stop_problems(s, inst, console, echo_at):
    """R202-7: a stop re-derived from the console (see the module doc)."""
    stc, out = s.get("stc"), []
    ident = _ident(inst.get("cmd"))
    allowed = {"P OSEXP2"} if ident is None else {f.format(ident=ident) for f in STOP_FORMS} if ident else set()
    if s.get("cmd") not in allowed:
        out.append(f"command {s.get('cmd')!r} is not a stop of {inst.get('cmd')!r}")
        return out
    up = [i for i, l in enumerate(console) if l == inst.get("line")]
    span = echo_at.get(id(s))                                # R202-8/9: the echo bound to this stop
    echo = [span[0]] if span is not None and up and span[0] > up[0] else []
    ends = _indexes(console, re.compile(rf"\bSTC\s+{stc}\s+\+?EXP2 END asid=(\w+) how=(\w+)"))
    hasp = _indexes(console, re.compile(rf"\bSTC\s+{stc}\s+\$HASP395 OSEXP2\s+ENDED"))
    if len(up) != 1:
        out.append(f"UP line on the console {len(up)} times")
    if not echo:
        out.append("no echo of the stop command after the UP line")
    if len(ends) > 1 or len(hasp) > 1:
        out.append(f"{len(ends)} EXP2 END / {len(hasp)} $HASP395 lines of the STC")
    if out:
        return out
    for idx, what in ((ends, "EXP2 END"), (hasp, "$HASP395")):          # R202-9: inside the stop's span
        if idx and not _within(span, idx[0]):
            out.append(f"{what} of the STC outside the stop's span")
    if ends:
        m = re.search(r"EXP2 END asid=(\w+) how=(\w+)", console[ends[0]])
        if ends[0] < echo[0]:
            out.append("EXP2 END before the stop command")
        if m.group(1) != inst.get("asid") or m.group(2) != s.get("how") or not _num(s.get("t_end")):
            out.append(f"EXP2 END asid={m.group(1)} how={m.group(2)} disagrees with the event "
                       f"(asid {inst.get('asid')}, how {s.get('how')}, t_end {s.get('t_end')})")
    elif s.get("how") is not None or s.get("t_end") is not None:
        out.append(f"event how={s.get('how')} but no EXP2 END on the console")
    if hasp:
        if not ends or hasp[0] < ends[0]:
            out.append("$HASP395 without a preceding EXP2 END")
        if not _num(s.get("t_ended")):
            out.append("$HASP395 on the console but the event says not ended")
    elif s.get("t_ended") is not None:
        out.append("the event says ended but there is no $HASP395 on the console")
    times = [s.get(k) for k in ("t_sent", "t_end", "t_ended") if s.get(k) is not None]
    if not all(_num(t) for t in times) or times != sorted(times) or not _num(s.get("t_sent")):
        out.append("host times not ordered t_sent <= t_end <= t_ended")
    return out


def _cycle(events, c, missing, base_required, console, echo_at):
    """Check one cycle's probes, starts and stops; return what the outcome needs."""
    pre = "" if c == 1 else f"C{c}"
    probes = [p for p in events.get("probes", []) if p.get("cycle") == c]
    starts = [s for s in events.get("starts", []) if s.get("cycle") == c]
    stops = [s for s in events.get("stops", []) if s.get("cycle") == c]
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

    # R202-9: a START whose identifier form MVS rejected is kept by the driver
    # (`rejected`); allowed only as cycle 1's first START, with its rejection
    rejected = [s for s in starts if s.get("rejected")]
    if rejected and (c != 1 or rejected != starts[:1] or not _rejected_ok(rejected[0], console, echo_at)):
        missing.append(f"cycle {c}: rejected START(s) {[s.get('cmd') for s in rejected]} not the first, "
                       "or without the rejection on the console")
    starts = [s for s in starts if not s.get("rejected")]
    up = [s for s in starts if not s.get("failed")]
    failed = [s for s in starts if s.get("failed")]
    if not up:
        missing.append(f"cycle {c}: no instance started")
    # R202-7: step counts rise to the number started; nothing runs after the stops
    counts = [p.get("running") for p, _pr in steps]
    if counts and (counts != sorted(set(counts)) or counts[-1] != len(up)):
        missing.append(f"cycle {c}: step probes running {counts}, not rising to the {len(up)} started")
    for k, p, _pr in order:
        if k == "END" and p.get("running") != 0:
            missing.append(f"probe {p.get('tag')}: running={p.get('running')} after the stops")
    for s in up:                                            # R202-8: echo, $HASP373, UP
        probs = _start_problems(s, console, echo_at)
        if probs:
            missing.append(f"start {s.get('cmd')}: {probs}")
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
        elif not _failure_ok(failed[0], console, echo_at):
            missing.append("the failed START's lines are not its echo and IEE328I ... COMMAND ABORTED "
                           "on the console")
    elif failed:
        missing.append(f"cycle {c}: START without an instance")
    by_stc = {}
    for s in stops:
        by_stc.setdefault(s.get("stc"), []).append(s)
    for s in up:
        n = len(by_stc.get(s.get("stc"), []))
        if n != 1:
            missing.append(f"STC {s.get('stc')}: {n} stops")
        else:
            probs = _stop_problems(by_stc[s["stc"]][0], s, console, echo_at)
            if probs:
                missing.append(f"stop STC {s.get('stc')}: {probs}")
    strays = sorted(str(k) for k in by_stc if k not in {s.get("stc") for s in up})
    if strays:
        missing.append(f"cycle {c}: stops of instances not started by the driver: STC {strays}")
    return {"base": base, "final": final, "steps": steps, "up": up, "failed": failed, "stops": stops}


def exp2(events, console=None):
    """events: {'probes': [{'tag', 'cycle', 'running', 'rc', 'lines'}...],
                'starts': [{'k', 'cycle', 'cmd', 't_sent', 't_up', 'stc', 'asid', 'jobname',
                            'line', 'failed', 'lines'}...],
                'stops':  [{'stc', 'cycle', 'cmd', 't_sent', 't_end', 't_ended', 'how'}...]};
    console: the run's console lines (the driver's h.console; mvslog.txt).
    Without the console the stops cannot be re-derived: incomplete (R202-7)."""
    missing = []
    console = list(console or [])
    if not console:
        missing.append("no console lines: stops and the failure cannot be re-derived")
    # R202-7: every event names a cycle; the cycles are exactly 1..C, each probed
    ev_cycles = {kind: [e.get("cycle") for e in events.get(kind, [])] for kind in ("probes", "starts", "stops")}
    probed = set(ev_cycles["probes"])
    expected = set(range(1, max([c for c in probed if _int(c) is not None and c > 0], default=1) + 1))
    if any(not (isinstance(c, int) and not isinstance(c, bool)) for v in ev_cycles.values() for c in v) \
            or probed != expected or not set(ev_cycles["starts"]) | set(ev_cycles["stops"]) <= expected:
        seen = {k: sorted(set(map(str, v))) for k, v in ev_cycles.items()}
        missing.append(f"event cycles {seen}"
                       f" are not exactly the probed cycles {sorted(expected)}")
    echo_at, echo_problems = bind_echoes(events, console)      # R202-8
    missing += echo_problems
    c1 = _cycle(events, 1, missing, True, console, echo_at)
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
    cycles = sorted(c for c in expected - {1})
    for c in cycles:
        before = len(diag_missing)
        cc = _cycle(events, c, diag_missing, False, console, echo_at)
        if len(cc["up"]) != len(up):                       # R202-7
            diag_missing.append(f"cycle {c}: {len(cc['up'])} started, not cycle 1's {len(up)}")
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
