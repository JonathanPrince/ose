"""Shared guest-job helpers: decks for the EBCDIC card reader, submission, and
reading results from the JES2 printer file (OSE-014, spec section 4.1).

Package-neutral: moved unchanged from the OSE-004 driver
tests/guest/hello/hello_guest.py so that every guest driver (hello_guest,
run_listing, marker, mvp_guest) uses one copy and none depends on HELLO.

Load it with importlib from scripts/lib/guestjob.py, located relative to the
caller's own file, so it works both in the container (/ose) and in host tests.
"""
import importlib.util
import re
import socket
import time
from pathlib import Path

CODEPAGE = "cp037"
CARD = 80
DLM_CANDIDATES = ["@@", "$$", "##"] + [a + b for a in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
JOB_TIMEOUT = 600


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ decks
def fill(template: str, values: dict) -> str:
    for k, v in values.items():
        template = template.replace("{" + k + "}", v)
    left = re.findall(r"\{[A-Z]+\}", template)
    if left:
        raise ValueError(f"unfilled placeholders {left}")
    return template


def jcl_cards(text: str) -> list:
    cards = []
    for n, line in enumerate(text.rstrip("\n").split("\n"), 1):
        line = line.rstrip()
        if len(line) > CARD or (line.startswith("//") and not line.startswith("//*") and len(line) > 71):
            raise ValueError(f"JCL line {n} too long: {line!r}")
        cards.append(line.ljust(CARD).encode(CODEPAGE))
    return cards


def choose_dlm(records) -> str:
    starts = {bytes(r[:2]) for r in records}
    for c in DLM_CANDIDATES:
        if c.encode(CODEPAGE) not in starts:
            return c
    raise ValueError("no usable DLM")


def submit_ebcdic(data: bytes, port=3506):
    with socket.create_connection(("127.0.0.1", port), timeout=30) as s:
        s.sendall(data)


# ------------------------------------------------------------------ spool
def printer_text(mvsce: Path) -> str:
    p = mvsce / "printers" / "prt00e.txt"
    return p.read_text(encoding="latin-1").replace("\f", "\n") if p.exists() else ""


def job_failures(text: str, job: str) -> list:
    """JCL errors and ABENDs of the job, from its allocation messages."""
    rx = re.compile(rf"(IEF452I\s+{re.escape(job)}\b.*|IEF450I\s+{re.escape(job)}\b.*ABEND.*|"
                    rf"IEF453I\s+{re.escape(job)}\b.*)")
    return [m.group(0).strip() for m in rx.finditer(text)]


def run_job(mod, h, mvsce, job, deck, steps, result):
    """Submit, wait for $HASP395, then wait until every step's IEF142I is in the spool."""
    submit_ebcdic(deck)
    print(f"submitted {job} ({len(deck) // CARD} cards)")
    ended = h.wait(rf"\$HASP395\s+{re.escape(job)}\s+ENDED", JOB_TIMEOUT)
    rcs, text = [], ""
    for _ in range(90):                 # the printer writes after the job ends
        text = printer_text(mvsce)
        rcs = mod.step_rcs(mvsce / "printers" / "prt00e.txt", job)
        if len(rcs) >= len(steps) or job_failures(text, job):
            break
        time.sleep(2)
    got = dict(rcs)
    fails = job_failures(text, job)
    checks = {s: (got.get(s) == code) for s, code in steps.items()}
    result[job] = {"ended": ended, "step_rcs": rcs, "expected": steps, "failures": fails, "checks": checks}
    for s, code in steps.items():
        print(f"{job}: step {s} expected {code} got {got.get(s)} {'ok' if checks[s] else 'MISMATCH'}")
    for f in fails:
        print(f"{job}: {f}")
    return all(checks.values()) and not fails, text
