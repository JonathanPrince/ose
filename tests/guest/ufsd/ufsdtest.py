"""OSE-006 host side of the UFSTEST client: patterns, decks and result parsing.

Pure functions, no guest access, so they are unit-tested on the host
(tests/host/test_ufsd_guest.py) and used by the guest driver ufsd_guest.py.

Patterns must match src/utils/ufstest/ufstest.c exactly:
  B  byte i = i mod 256 (all 256 values, NULs included)
  R  xorshift32 from seed (0 counts as 1): s ^= s<<13; s ^= s>>17; s ^= s<<5;
     the byte is the low 8 bits of s after each step
  Z  all X'00'
The client prints the sha256 of what it wrote or read; the host computes the
expected value from the same definition, so a matching hash on both sides
is an independent check, not the client agreeing with itself.
"""
import hashlib
import re

M32 = 0xFFFFFFFF


def pattern(kind: str, seed: int, size: int) -> bytes:
    if kind == "B":
        return bytes(i & 0xFF for i in range(size))
    if kind == "Z":
        return bytes(size)
    if kind == "R":
        s = seed or 1
        out = bytearray(size)
        for i in range(size):
            s ^= (s << 13) & M32
            s ^= s >> 17
            s ^= (s << 5) & M32
            out[i] = s & 0xFF
        return bytes(out)
    raise ValueError(f"unknown pattern {kind!r}")


def sha(kind: str, seed: int, size: int) -> str:
    return hashlib.sha256(pattern(kind, seed, size)).hexdigest()


# ------------------------------------------------------------------ decks
def ufstest_job(job: str, user: str, password: str, loadlib: str, commands, region="8192K") -> str:
    """JCL text of one UFSTEST step with the commands in-stream (80-column cards)."""
    for c in commands:
        if len(c) > 72:
            raise ValueError(f"command longer than 72 columns: {c!r}")
        if c.startswith("/*") or c.startswith("//"):
            raise ValueError(f"command looks like JCL: {c!r}")
    return "\n".join([
        f"//{job:8} JOB (OSE),'OSE-006 UFSD',CLASS=A,MSGCLASS=A,",
        f"//             MSGLEVEL=(1,1),USER={user},PASSWORD={password},",
        f"//             REGION={region}",
        f"//UFSTEST  EXEC PGM=UFSTEST,PARM='{job}'",
        f"//STEPLIB  DD  DSN={loadlib},DISP=SHR",
        "//SYSPRINT DD  SYSOUT=*",
        "//SYSTERM  DD  SYSOUT=*",
        "//SYSIN    DD  *",
        *commands,
        "/*",
        "//",
    ]) + "\n"


# ------------------------------------------------------------------ results
_KV = re.compile(r"(\w+)=(\S*)")


def parse_line(line: str) -> dict:
    """'UFST WRITE rc=0 req=10 ... path=/x' -> {'op': 'WRITE', 'rc': '0', ...}."""
    body = line.split("UFST ", 1)[1].strip()
    op, _, rest = body.partition(" ")
    d = {"op": op}
    if op in ("RUN", "ID", "SHA256", "BADCMD"):
        d["value"] = rest.strip()
    else:
        d.update(_KV.findall(rest))
    return d


def segments(printer_text: str) -> dict:
    """Split the printer file into UFSTEST runs, keyed by their RUN label.

    A run starts at 'UFST RUN label' (the job name, from PARM) and ends before
    the next 'UFST RUN' (a run that ABENDs has no 'UFST END'). Each SHA256 line
    is attached to the result line before it as 'sha256'. A label seen twice
    keeps the last run.
    """
    runs, cur = {}, None
    for raw in printer_text.split("\n"):
        i = raw.find("UFST ")
        if i < 0:
            continue
        rec = parse_line(raw[i:])
        if rec["op"] == "RUN":
            cur = {"id": rec["value"], "records": [], "ended": False}
            runs[cur["id"]] = cur
            continue
        if cur is None:
            continue
        if rec["op"] == "SHA256":
            if cur["records"]:
                cur["records"][-1]["sha256"] = rec["value"]
            continue
        if rec["op"] == "END":
            cur["ended"] = True
        cur["records"].append(rec)
    return runs


def find(run: dict, op: str, **match) -> list:
    """Records of one op in a run, filtered on exact field values."""
    return [r for r in (run or {}).get("records", [])
            if r["op"] == op and all(r.get(k) == str(v) for k, v in match.items())]


def one(run: dict, op: str, **match):
    got = find(run, op, **match)
    return got[-1] if got else None


# ------------------------------------------------------------------ LOOP criteria (T007, T008)
# A LOOP writer sends n chunks; chunk i is the tag byte, the counter i in 8
# decimal digits, then the tag again. CHECKLOOP reports per file: bytes,
# chunks, bad (torn or short chunks), misplaced (a whole chunk whose counter
# is not its index) and tag_<x> (whole chunks per writer tag). Each criterion
# is a tuple (name, ok, detail, corrupt): corrupt=True marks a failure that
# means the file system lost or damaged acknowledged data (taint and escalate),
# as opposed to missing evidence, which only fails the test.
_START = re.compile(r"UFST900I LOOP (\S) STARTED")
_END = re.compile(r"UFST901I LOOP (\S) ENDED")


def _num(rec, key):
    v = (rec or {}).get(key, "")
    return int(v) if v.isdigit() else None


def loop_events(lines, tag):
    """Indexes of writer tag's first LOOP start and first LOOP end message in
    console lines (None when absent)."""
    def first(rx):
        return next((i for i, l in enumerate(lines) if (m := rx.search(l)) and m.group(1) == tag), None)
    return first(_START), first(_END)


def overlap(lines, a, b):
    """Both writers started and ended, and each started before the other
    ended: the two LOOPs ran at the same time."""
    (sa, ea), (sb, eb) = loop_events(lines, a), loop_events(lines, b)
    detail = {f"start_{a}": sa, f"end_{a}": ea, f"start_{b}": sb, f"end_{b}": eb}
    if None in (sa, ea, sb, eb):
        return False, dict(detail, why="a start or end message is missing")
    return sa < ea and sb < eb and sa < eb and sb < ea, detail


def loop_complete(loop, n, chunk):
    """A writer's LOOP record shows all n chunks acknowledged without error."""
    ok = (loop is not None and loop.get("rc") == "0" and loop.get("ferror") == "0"
          and _num(loop, "chunks") == n and _num(loop, "of") == n and _num(loop, "bytes") == n * chunk)
    return ok


def _readback(ck, chunk):
    """Parsed CHECKLOOP result or None when it is missing or not usable."""
    keys = ("bytes", "chunks", "bad", "misplaced")
    if not ck or ck.get("rc") != "0" or any(_num(ck, k) is None for k in keys):
        return None
    v = {k: _num(ck, k) for k in keys}
    v["tags"] = {k[4:]: int(x) for k, x in ck.items() if k.startswith("tag_") and x.isdigit()}
    v["whole"] = (v["bad"] == 0 and v["misplaced"] == 0 and v["bytes"] == v["chunks"] * chunk
                  and sum(v["tags"].values()) == v["chunks"])
    return v


def loop_file(ck, chunk, n, tags):
    """Criteria for a file whose writers (tags) all acknowledged n chunks."""
    v = _readback(ck, chunk)
    if v is None:
        return [("read-back result present and valid", False, ck, False)]
    foreign = set(v["tags"]) - set(tags)
    return [("read-back result present and valid", True, ck, False),
            ("no torn or misplaced chunk", v["whole"] and not foreign, ck, True),
            (f"all {n} acknowledged chunks present", v["chunks"] == n and v["bytes"] == n * chunk, ck, True)]


def interrupted_write(loop, stat, ck, lines, tag, command, chunk):
    """Criteria for a file a LOOP writer was writing when the operator sent
    command (P UFSD or C UFSD). The writer may fail or, if the server drains
    its work, finish; either way every acknowledged byte must be on disk in
    whole chunks, and at most the one chunk in flight (sent, reply lost) may
    be there beyond what was acknowledged."""
    s, e = loop_events(lines, tag)
    rx = re.compile(r"(^|\s)" + re.escape(command) + r"\s*$")
    c = next((i for i, l in enumerate(lines) if rx.search(l)), None)
    out = [(f"{command} reached MVS while writer {tag} was active",
            None not in (s, c, e) and s < c < e, {"start": s, "command": c, "end": e}, False)]
    ack = _num(loop, "bytes")
    out.append(("writer reported what it acknowledged, in whole chunks",
                ack is not None and ack % chunk == 0 and loop.get("tag") == tag, loop, False))
    v = _readback(ck, chunk)
    size = _num(stat, "size") if stat and stat.get("rc") == "0" else None
    out.append(("read-back results (STAT, CHECKLOOP) present and valid",
                v is not None and size is not None, (stat, ck), False))
    if ack is None or v is None or size is None:
        return out
    got = v["bytes"]
    detail = {"acknowledged": ack, "stat_size": size, "read": got, "checkloop": ck}
    out += [("no torn or misplaced chunk", v["whole"] and set(v["tags"]) <= {tag}, detail, True),
            ("STAT size equals the bytes read", size == got, detail, True),
            ("every acknowledged byte retained", got >= ack, detail, True),
            ("nothing beyond the one chunk in flight", got <= ack + chunk, detail, True)]
    return out
