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
