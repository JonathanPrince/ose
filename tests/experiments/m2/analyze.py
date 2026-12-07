"""OSE-201 analysis of the M2 experiment output (pure; host-tested).

Each function turns the lines one experiment printed into the outcome its
design defines (docs/research/experiments/EXP-00n-*.md), and nothing more.
Fail closed (reviews R201-1, R201-4): every record AND every field an
outcome depends on is checked for presence and form (hex width, integer
range, allowed values, internal consistency, exactly one record where one
is expected). Anything missing, unparsable or duplicated makes the result
"incomplete: ..." (with what is wrong), never one of the design's outcomes.
Lines are found by their prefix anywhere in a console or printer line, so
job and time stamps in front of them do not matter.
"""
import re

_KV = re.compile(r"(\w+)=(\S*)")
_INT = re.compile(r"-?\d+")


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
    """A decimal integer field (strict: optional '-', digits only), else default."""
    if isinstance(v, str) and _INT.fullmatch(v):
        return int(v)
    return default


def _hex(v):
    try:
        return int(v, 16)
    except (TypeError, ValueError):
        return None


def _is_hex(v, width):
    return isinstance(v, str) and re.fullmatch(rf"[0-9A-F]{{{width}}}", v) is not None


def _is_int(v, lo=None, hi=None):
    i = _int(v)
    return i is not None and (lo is None or i >= lo) and (hi is None or i <= hi)


def _bad_fields(rec, spec):
    """spec: field -> ('hex', width) | ('int', lo, hi) | ('word',) | ('in', values).
    The names of the fields of rec that are absent or not of that form."""
    bad = []
    for f, t in spec.items():
        v = rec.get(f)
        ok = (_is_hex(v, t[1]) if t[0] == "hex" else _is_int(v, t[1], t[2]) if t[0] == "int"
              else v in t[1] if t[0] == "in" else bool(v))
        if not ok:
            bad.append(f)
    return bad


# ------------------------------------------------------------------ EXP-001
EXP1_STACKS = ("4096", "65536")                # the design's two stack sizes


def exp1_series(cap):
    """The step sizes the design runs up to cap: 1, 10, 50, 100, then doubling."""
    out, n = [], 1
    while n <= cap:
        out.append(n)
        n = 10 if n == 1 else 50 if n == 10 else 100 if n == 50 else n * 2
    return out


def _latsum(vals):
    """exp1.c's own summary of the sorted latencies (min, median, p95, max)."""
    v = sorted(vals)
    m = len(v)
    return {"min": v[0], "median": v[(m - 1) // 2], "p95": v[(m * 95 + 99) // 100 - 1], "max": v[-1]}


def exp1(lines):
    """Per stack size: steps, capacity, latency summaries, storage per
    subtask; and the design's validity rules. Complete only if START and
    END are well formed and each of the two stack sizes has its whole
    series (1, 10, 50, 100, doubling) up to the first failed step or to the
    cap (then CAPPED), each step with STEP, the three PROBEs, LATSUM and
    exactly `created` LAT values that agree with LATSUM."""
    recs = records(lines, "EXP1")
    missing = []
    starts = [r for r in recs if r["kind"] == "START"]
    ends = [r for r in recs if r["kind"] == "END"]
    start = starts[0] if len(starts) == 1 else None
    end = ends[0] if len(ends) == 1 else None
    if start is None:
        missing.append(f"START (found {len(starts)})")
    elif _bad_fields(start, {"asid": ("hex", 4), "tcbs": ("int", 0, None), "freek": ("int", 0, None),
                             "totalk": ("int", 0, None), "cap": ("int", 1, None)}):
        missing.append("START fields")
        start = None
    if end is None:
        missing.append(f"END (found {len(ends)})")
    elif _bad_fields(end, {"freek": ("int", 0, None), "totalk": ("int", 0, None), "tcbs": ("int", 0, None)}):
        missing.append("END fields")
        end = None

    stacks = {}
    raw = {}                                  # (stack, n) -> kind -> [records]
    for r in recs:
        if r["kind"] not in ("STEP", "PROBE", "LATSUM", "LAT", "CAPPED"):
            continue                          # BEGIN, START, END; R*: diagnostic repeats, below
        if r.get("stack") not in EXP1_STACKS:
            missing.append(f"{r['kind']} with unexpected stack={r.get('stack')}")
            continue
        s = stacks.setdefault(r["stack"], {"steps": {}, "capacity": None, "capped": None})
        if r["kind"] == "CAPPED":
            if s["capped"] is not None or not _is_int(r.get("last_n"), 1):
                missing.append(f"stack {r['stack']}: CAPPED duplicated or malformed")
            s["capped"] = _int(r.get("last_n"))
            continue
        raw.setdefault((r["stack"], r.get("n")), {}).setdefault(r["kind"], []).append(r)

    for size in EXP1_STACKS:
        s = stacks.setdefault(size, {"steps": {}, "capacity": None, "capped": None})
        series = exp1_series(_int(start["cap"])) if start else []
        seen = set()
        failed = False
        for n in series:
            key = (size, str(n))
            seen.add(str(n))
            got = raw.get(key, {})
            where = f"stack {size} n={n}"
            st = {"n": n}
            s["steps"][str(n)] = st
            steps = got.get("STEP", [])
            if len(steps) != 1 or _bad_fields(steps[0], {"created": ("int", 0, n), "fail": ("in", ("0", "1")),
                                                         "endbad": ("int", 0, None)}):
                missing.append(f"{where}: STEP")
                break
            made = _int(steps[0]["created"])
            st.update(created=made, fail=steps[0]["fail"] == "1", endbad=_int(steps[0]["endbad"]))
            if st["fail"] != (made < n):
                missing.append(f"{where}: STEP fail={steps[0]['fail']} with created={made}")
            probes = got.get("PROBE", [])
            for at in ("before", "full", "after"):
                p = [r for r in probes if r.get("at") == at]
                if len(p) != 1 or _bad_fields(p[0], {"freek": ("int", 0, None), "tcbs": ("int", 0, None)}):
                    missing.append(f"{where}: PROBE at={at}")
                    continue
                st[f"freek_{at}"], st[f"tcbs_{at}"] = _int(p[0]["freek"]), _int(p[0]["tcbs"])
            if len(probes) != 3:
                missing.append(f"{where}: {len(probes)} PROBE records, not 3")
            lat = []
            for r in got.get("LAT", []):
                vals = r.get("us", "").split(",")
                if not _is_int(r.get("i"), 0) or not all(_is_int(v, 0) for v in vals):
                    missing.append(f"{where}: LAT i={r.get('i')} malformed")
                    continue
                lat.extend(int(v) for v in vals)
            st["lat_all"] = lat
            if len(lat) != made:
                missing.append(f"{where}: {len(lat)} latencies for {made} subtasks")
            sums = got.get("LATSUM", [])
            if made > 0:
                spec = {k: ("int", 0, None) for k in ("min", "median", "p95", "max")}
                if len(sums) != 1 or _bad_fields(sums[0], spec):
                    missing.append(f"{where}: LATSUM")
                else:
                    st["lat_us"] = {k: _int(sums[0][k]) for k in spec}
                    if len(lat) == made and st["lat_us"] != _latsum(lat):
                        missing.append(f"{where}: LATSUM does not match the LAT values")
            elif sums:
                missing.append(f"{where}: LATSUM with no subtask created")
            if made and st.get("freek_before") is not None and st.get("freek_full") is not None:
                st["k_per_subtask"] = round((st["freek_before"] - st["freek_full"]) / made, 2)
            if made and st.get("tcbs_full") is not None and st.get("tcbs_before") is not None:
                st["tcbs_added"] = st["tcbs_full"] - st["tcbs_before"]
            if st["fail"]:
                s["capacity"] = made
                failed = True
                break
        if start and not failed and series and not any(m.startswith(f"stack {size} ") for m in missing):
            if s["capped"] != series[-1]:
                missing.append(f"stack {size}: no failure up to cap and no CAPPED last_n={series[-1]}")
        elif s["capped"] is not None:
            missing.append(f"stack {size}: CAPPED after a failed step")
        extra = sorted({n for (z, n) in raw if z == size} - seen, key=lambda v: _int(v, -1))
        if extra and start:
            missing.append(f"stack {size}: records for steps outside the series: n={extra}")

    problems = []
    for size, s in stacks.items():
        for st in s["steps"].values():
            if st.get("endbad"):
                problems.append(f"stack {size} n={st['n']}: {st['endbad']} subtask(s) did not end RC 0 or stay")
    leak_k = None
    if start and end:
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
    complete = not missing
    if not complete:
        outcome = f"incomplete: {missing}"
    else:
        outcome = "valid" if not problems else "invalid"
    return {"start": start, "end": end, "stacks": stacks, "leak_k": leak_k, "missing": missing,
            "complete": complete, "outcome": outcome, "valid": (not problems) if complete else None,
            "problems": problems, "diagnostic": diag}


# ------------------------------------------------------------------ EXP-003
def _cc(rec):
    """The system completion code of an END record (sys=, three hex digits)."""
    return _hex(rec.get("sys")) if rec else None


EXP3_RUNTIME = ("DRV", "A1", "A2", "B")
EXP3_ENDS = ("A1", "A2", "B")
EXP3_LEN = 4096                                # bytes of A1's block (exp3.h)


def _one(recs, kind, key=None, val=None):
    found = [r for r in recs if r["kind"] == kind and (key is None or r.get(key) == val)]
    return found[0] if len(found) == 1 else None, len(found)


def exp3(lines):
    recs = records(lines, "EXP3")
    missing = []

    def need(kind, key, val, spec, label):
        r, k = _one(recs, kind, key, val)
        if r is None:
            missing.append(f"{label} (found {k})")
            return None
        bad = _bad_fields(r, spec)
        if bad:
            missing.append(f"{label} {bad}")
            return None
        return r

    static = {w: need("STATIC", "who", w, {"static": ("hex", 6), "main": ("hex", 6), "value": ("int", None, None)},
                      f"STATIC {w}") for w in ("A1", "A2")}
    runtime = {w: need("RUNTIME", "who", w, {"tcb": ("hex", 6), "ppa": ("hex", 6), "crt": ("hex", 6),
                                             "grt": ("hex", 6)}, f"RUNTIME {w}") for w in EXP3_RUNTIME}
    # R201-5: each record is bound to the actor the hypothesis names (exp3a.c
    # prints BLOCK and READBACK as A1, exp3b.c CROSSREAD/CROSSWRITE as B)
    block = need("BLOCK", None, None, {"who": ("in", ("A1",)), "addr": ("hex", 6), "mark": ("hex", 2)}, "BLOCK")
    read = need("CROSSREAD", None, None, {"who": ("in", ("B",)), "addr": ("hex", 6), "try": ("hex", 8),
                                          "mark_a": ("int", 0, EXP3_LEN)}, "CROSSREAD")
    write = need("CROSSWRITE", None, None, {"who": ("in", ("B",)), "addr": ("hex", 6), "try": ("hex", 8)},
                 "CROSSWRITE")
    back = need("READBACK", None, None, {"who": ("in", ("A1",)), "bytes": ("in", (str(EXP3_LEN),)),
                                         "mark_a": ("int", 0, EXP3_LEN), "mark_b": ("int", 0, EXP3_LEN)},
                "READBACK")
    # the same block throughout: A1's BLOCK is what B read and wrote
    if block and read and write and not (read["addr"] == write["addr"] == block["addr"]):
        missing.append(f"addresses differ: BLOCK {block['addr']} CROSSREAD {read['addr']} "
                       f"CROSSWRITE {write['addr']}")
    # a byte of A1's block is either A1's mark or B's, never both
    if back and _int(back["mark_a"]) + _int(back["mark_b"]) > EXP3_LEN:
        missing.append(f"READBACK mark_a={back['mark_a']} + mark_b={back['mark_b']} > {EXP3_LEN}")
    ends = {w: need("END", "role", w, {"cc": ("hex", 6), "sys": ("hex", 3), "user": ("int", 0, 4095)},
                    f"END {w}") for w in EXP3_ENDS}
    for w, e in list(ends.items()):           # exp3drv.c:83-84: sys and user are derived from cc
        if e and _hex(e["cc"]) != (_hex(e["sys"]) << 12) | _int(e["user"]):
            missing.append(f"END {w} cc={e['cc']} disagrees with sys={e['sys']} user={e['user']}")
            ends[w] = None
    static = {k: v for k, v in static.items() if v}
    runtime = {k: v for k, v in runtime.items() if v}
    ends = {k: v for k, v in ends.items() if v}
    out = {"ends": ends, "static": static, "runtime": runtime, "block": block, "crossread": read,
           "crosswrite": write, "readback": back, "missing": missing}
    out["abended"] = [k for k in EXP3_ENDS if k in ends and (_cc(ends[k]) != 0 or _int(ends[k]["user"]) != 0)]
    out["complete"] = not missing
    if missing or out["abended"]:
        why = f"incomplete: missing {missing}" if missing else f"incomplete: abended {out['abended']}"
        out.update(h3a=why, h3b=why, h3c=why)
        return out

    a1, a2 = static["A1"], static["A2"]
    sep = a1["static"] != a2["static"] and a1["value"] == "1" and a2["value"] == "1"
    out["h3a"] = "confirmed" if sep else "refuted"

    ok = "00000000"
    if read["try"] != ok or write["try"] != ok:
        out["h3b"] = "refused"
    elif _int(read["mark_a"]) == EXP3_LEN and _int(back["mark_a"]) == 0 and _int(back["mark_b"]) == EXP3_LEN:
        out["h3b"] = "confirmed"            # B read all of A1's mark; A1 reads back only B's
    else:
        out["h3b"] = "inconclusive"

    # H-3c compares programs that were alive at the same time: A1 with A2 and
    # A1 with B. A2 has ended (and its module was freed) before B is attached,
    # so B can be loaded where A2 was; equal addresses of A2 and B say nothing
    # (OSE-201 run 20261205T135624Z-191: A2 and B both had ppa=155F48).
    pairs = [("A1", "A2"), ("A1", "B")]
    differ = all(runtime[x]["ppa"] != runtime[y]["ppa"] and runtime[x]["grt"] != runtime[y]["grt"]
                 for x, y in pairs)
    out["h3c"] = "confirmed" if differ else "refuted"
    out["h3c_pairs"] = [f"{x}-{y}" for x, y in pairs]
    return out


# ------------------------------------------------------------------ EXP-005
EXP5_ENVS = ("BATCH", "TSO")
EXP5_RECORDS = ("ENV", "ASXBUSER", "ACEE", "PSWD")


def exp5(lines, user=None):
    """Per environment (PARM: BATCH or TSO): the ACEE and the ASXBPSWD
    count. The password is never in the lines; only the count is.
    user: the identity the job and the TSO session ran under; when given,
    the ACEE hypothesis needs ACEEUSRI to be it."""
    by, cur, stray = {}, None, 0
    for r in records(lines, "EXP5"):
        if r["kind"] == "ENV":
            cur = by.setdefault(r.get("where", "?"), {})
            cur.setdefault("ENV", []).append(r)
        elif cur is not None:
            cur.setdefault(r["kind"], []).append(r)
        else:
            stray += 1
    out = {}
    for where, d in by.items():
        missing = [f"unexpected environment {where}"] if where not in EXP5_ENVS else []
        if stray:
            missing.append(f"{stray} record(s) before the first ENV")
        one = {}
        for k in EXP5_RECORDS:
            got = d.get(k, [])
            if len(got) != 1:
                missing.append(f"{k} (found {len(got)})")
            one[k] = got[0] if len(got) == 1 else {}
        missing += [f"unexpected record {k}" for k in d if k not in EXP5_RECORDS]
        env, ux, acee, pw = one["ENV"], one["ASXBUSER"], one["ACEE"], one["PSWD"]
        if env and (env.get("asxb") != "ok" or not _is_hex(env.get("asid"), 4)):
            missing.append("ENV asxb=ok, asid")
        if ux:
            if not _is_hex(ux.get("try"), 8) or not ux.get("user") \
                    or (ux["try"] == "00000000") == (ux["user"] == "-"):
                missing.append("ASXBUSER (try, user)")
        # ACEE: the hypothesis needs a readable ACEE with its eye-catcher;
        # eye=bad means the pointer is not an ACEE, so its fields say nothing
        acee_ok = False
        if acee:
            if not _is_hex(acee.get("try"), 8) or not _is_hex(acee.get("addr"), 6):
                missing.append("ACEE (try, addr)")
            elif acee["try"] != "00000000":
                missing.append(f"ACEE not readable (try={acee['try']})")
            elif acee["addr"] != "000000":
                bad = _bad_fields(acee, {"eye": ("in", ("ok",)), "sp": ("int", 0, 255), "usri": ("word",),
                                         "grpn": ("word",)})
                if bad:
                    missing.append(f"ACEE {bad}")
                else:
                    acee_ok = True
        if pw:
            r_ok = _is_hex(pw.get("try"), 8) and pw.get("readable") in ("0", "1") and _is_int(pw.get("count"))
            if not r_ok or (pw["readable"] == "1") != (pw["try"] == "00000000") \
                    or (pw["readable"] == "1" and not _is_int(pw["count"], 0, 8)) \
                    or (pw["readable"] == "0" and pw["count"] != "-1"):
                missing.append("PSWD (try, readable, count 0-8)")
        res = {
            "acee_present": acee_ok,
            "acee_user": acee.get("usri") if acee_ok else None, "acee_group": acee.get("grpn") if acee_ok else None,
            "acee_sp": _int(acee.get("sp")) if acee_ok else None,
            "asxbuser": ux.get("user"),
            "pswd_readable": pw.get("readable") == "1", "pswd_count": _int(pw.get("count")),
            "pswd_try": pw.get("try"),
        }
        res["missing"] = missing
        res["complete"] = not missing
        if missing:
            res["acee"] = res["pswd"] = f"incomplete: missing {missing}"
        else:
            if not acee_ok:
                res["acee"] = "refuted: no ACEE"
            elif res["acee_sp"] != 255 or (user is not None and res["acee_user"] != user):
                res["acee"] = f"refuted: user {res['acee_user']} subpool {res['acee_sp']}"
            else:
                res["acee"] = "confirmed"
            res["pswd"] = "FINDING: readable, count > 0" if res["pswd_readable"] and res["pswd_count"] > 0 \
                else "no exposure"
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
FAC_ROW = re.compile(r"HHC00891[IW]\s+(\d+)\s+([0-9A-F]{2})\s+([0-9A-F]{2})\s+([Y-])([Y-])([01])([01])(\*?)\s+"
                     r"(\S+)\s+\*?(.*?)\s*$")
# The table's frame (saved run 20261205T135938Z-332 hercules.log:307-318, 579-582):
# a title "<arch> Facility Table", the column header, a dash rule, the rows,
# then a blank line and the "SRDC* = ..." legend. The legend after the rows
# is the end of the table: without it the table was cut off.
FAC_TITLE = re.compile(r"HHC00891I\s+\S+ Facility Table\s*$")
FAC_HEAD = re.compile(r"HHC00891I\s+Bit\s+By\s+Bi\s+SRDC\*\s+Facility\s+Description\s*$")
FAC_RULE = re.compile(r"HHC00891I\s+---\s+--\s+--\s+-----\s+-+\s+-+\s*$")
FAC_LEGEND = re.compile(r"HHC00891I\s+SRDC\* = Supported, Required, Default, Current, Modified\.\s*$")
FAC_BLANK = re.compile(r"HHC00891I\s*$")


def _fac_row(m):
    return {"bit": int(m.group(1)), "byte": int(m.group(2), 16), "mask": int(m.group(3), 16),
            "supported": m.group(4) == "Y", "required": m.group(5) == "Y",
            "default": m.group(6) == "1", "current": m.group(7) == "1",
            "modified": m.group(8) == "*", "name": m.group(9), "description": m.group(10),
            "status": "".join(m.group(i) for i in range(4, 9))}


def facility_rows(lines):
    """Every row-shaped line, wherever it is (no framing check)."""
    return [_fac_row(m) for m in (FAC_ROW.search(l) for l in lines) if m]


def facility_table(lines):
    """The LAST `facility query all` table in the log: (rows, problems).
    problems is empty only if the table is framed (title, header, rule,
    rows, closing legend), every HHC00891 line inside it is a row or blank,
    bit numbers never decrease (one bit may have several named rows: bit 41
    has five in the saved run), names are unique, and each row's byte and bit mask agree with its
    bit number (facility.c prints bit, bit/8, 0x80 >> bit%8)."""
    titles = [i for i, l in enumerate(lines) if FAC_TITLE.search(l)]
    if not titles:
        return [], ["facility table title"]
    i = titles[-1]
    head = next((j for j in range(i + 1, len(lines)) if FAC_HEAD.search(lines[j])), None)
    if head is None or head + 1 >= len(lines) or not FAC_RULE.search(lines[head + 1]):
        return [], ["facility table column header and rule"]
    rows, problems, end = [], [], None
    for j in range(head + 2, len(lines)):
        l = lines[j]
        if FAC_LEGEND.search(l):
            end = j
            break
        if "HHC00891" not in l or FAC_BLANK.search(l):
            continue                         # other messages (HHC00007I ...) and blank rows
        m = FAC_ROW.search(l)
        if not m:
            problems.append(f"facility table line not a row: {l.strip()[:60]}")
            continue
        r = _fac_row(m)
        if rows and r["bit"] < rows[-1]["bit"]:          # one bit can have several named rows
            problems.append(f"facility bit {r['bit']} out of order")
        if any(x["name"] == r["name"] for x in rows):
            problems.append(f"facility {r['name']} listed twice")
        if r["byte"] != r["bit"] // 8 or r["mask"] != 0x80 >> (r["bit"] % 8):
            problems.append(f"facility bit {r['bit']}: byte/mask disagree")
        rows.append(r)
    if end is None:
        problems.append("facility table end (legend after the rows): table cut off")
    if not rows:
        problems.append("facility table rows")
    elif rows[0]["bit"] != 0:
        problems.append(f"facility table starts at bit {rows[0]['bit']}, not 0")
    # Not detectable here: rows deleted from inside an intact frame (that
    # would need a pinned list of the facilities; review R201-4 asked for a
    # boundary, not a hard-coded count).
    return rows, problems


ARCH = re.compile(r"HHC00811I Processor (\S+): architecture mode (\S+)")


def exp6(hercules_lines, console_lines, scan_hits):
    arch = [l for l in hercules_lines if re.search(r"HHC00811I|HHC02204I|HHC01417I", l)]
    modes = [m.groups() for m in (ARCH.search(l) for l in hercules_lines) if m]
    facilities = [l for l in hercules_lines if re.search(r"HHC00151I|HHC00898W|HHC00890I|HHC00891[IW]", l)]
    rows, table_problems = facility_table(hercules_lines)
    relevant = [r for r in rows if XM_FACILITY.search(r["name"]) or XM_FACILITY.search(r["description"])]
    active = [r for r in relevant if r["current"]]
    contrary = list(scan_hits) + [l for l in console_lines if XM_WORDS.search(l)] \
        + [f"facility {r['name']} ({r['description']}) status {r['status']}: current" for r in active] \
        + [f"processor {cpu} architecture mode {mode}" for cpu, mode in modes if mode != "S/370"]
    out = {"architecture": arch, "architecture_modes": modes, "facility_lines": facilities,
           "facility_rows": len(rows), "scan_hits": list(scan_hits), "relevant_facilities": relevant,
           "relevant_inactive": [r for r in relevant if not r["current"]], "contrary": contrary}
    missing = list(table_problems)
    if not any(re.search(r"\bIEE10[24]I\b.*\bACTIVITY\b", l) for l in console_lines):
        missing.append("D A,L display (IEE102I/IEE104I ACTIVITY)")
    if not modes:
        missing.append("architecture mode lines (HHC00811I)")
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
    (reviews R201-1, R201-4)? rc: the step RC of its batch job (EXP-005:
    OSEM2E5B; its TSO half has no job), None for EXP-006, which runs no job.
    Every job must end RC 0000. A design outcome on complete evidence (a
    finding or contrary evidence included) is accepted; incomplete evidence
    never is. EXP-006 contrary evidence on an incomplete table is not."""
    if exp == "6":
        return bool(obs) and obs.get("complete") is True
    if rc != "0000" or not obs:
        return False
    if exp == "5":
        return set(obs) == set(EXP5_ENVS) and all(obs[w].get("complete") is True for w in EXP5_ENVS)
    if exp == "3":
        return obs.get("complete") is True and not obs.get("abended")
    if exp == "1":
        return obs.get("complete") is True
    return False
