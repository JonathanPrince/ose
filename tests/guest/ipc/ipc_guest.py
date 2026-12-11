"""OSE-204 guest tests for the bounded pipe (single-user lab only).

Runs inside the pinned tools image (tests/guest/ipc/run.sh starts it through
guest_run) in the MVSCE/ directory of a leased, disposable DASD volume. One
IPL; reuses the OSE-101 driver's TSO helpers (tests/guest/omvs/omvs_guest.py)
and the OSE-203 driver's screen helpers (tests/guest/process/process_guest.py).
Design: docs/research/2026-12-10-bounded-pipe-design.md §8.

  deploy    OSELOAD.xmit -> MVSCE01.OSE.LOAD (OMVST, PIPEW, PIPER among the
            members)
  session A TSO as MVSCE01, CALL OMVST, the test-build built-in _pipe:
            64 KiB through the pipe, sha256 equal (acceptance 1) and the
            transfer time (OSE-205); the reader sleeps 5 s first: the writer
            WAITed and the address space's CPU time grew less than the bound
            (acceptance 2); EOF after the last byte and EPIPE (acceptance 3);
            the writer ABENDs: EOF after the published bytes; the reader
            ABENDs: EPIPE; both blocked and the shell ends them (_endall)
            (acceptance 4); failed pr_thread cleanups, U3908 at two seams for
            each end (R204-1, R204-5); the EXP-004 testlock oracle on each
            child's atexit lock while it runs and after its reap (R204-6);
            a program's own pipe() (in-program); pipe() left open at return,
            exit(3) and an ABEND (R204-4). After every case: no live pipe and
            no pipe bytes (_pstatus), and the free private area (OSEJSCB
            FREEK) as before the case, apart from the documented
            abnormal-end residue
  session H TSO as MVSCE01, CALL OMVST, last: H-P1, a POST of the ECB of a
            reader DETACHed while it waited (_hp1); what the POST did
  shutdown  clean

Every check is in REQUIRED with the card item it settles. MEASURED lists
results that are reported, not required (H-P1, the ABEND residue difference,
throughput). Credentials come from the environment and are redacted from
every saved file. Exit 0 only if every required check passed and the
shutdown was clean.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIB = ROOT / "scripts" / "lib"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


og = _load("omvs_guest", ROOT / "tests" / "guest" / "omvs" / "omvs_guest.py")
pg = _load("process_guest", ROOT / "tests" / "guest" / "process" / "process_guest.py")
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT = og.READY, og.PROMPT
norm, nwait, cmd = pg.norm, pg.nwait, pg.cmd

N = 65536                               # 16 x the 4096-byte ring (acceptance 1: >= 10x)
CPU_BOUND_US = 1_000_000                # acceptance 2: ASCBEJST growth over a 5 s sleep
RESIDUE_MAX_K = 280                     # EXP-004: largest abnormal-end residue measured

REQUIRED = {
    "deploy": "setup",
    "a_baseline": "setup: no children, no pipes",
    "a_transfer_sha": "acceptance 1: 64 KiB, the reader's sha256 equals the writer's and the pattern's",
    "a_transfer_eof": "acceptance 3: read returns 0 exactly after 65536 bytes",
    "a_backpressure_waits": "acceptance 2: the writer WAITed (wwaits > 0) while the reader slept",
    "a_backpressure_cpu": "acceptance 2: ASCBEJST grew less than the bound over the 5 s sleep",
    "a_backpressure_sha": "acceptance 1/2: the data is intact after the backpressure",
    "a_epipe": "acceptance 3: the reader closes; the writer gets EPIPE",
    "a_writer_abend_eof": "acceptance 4: the writer ABENDs; the reader gets EOF after the published bytes",
    "a_reader_abend_epipe": "acceptance 4: the reader ABENDs; the writer gets EPIPE",
    "a_forced_both_blocked": "acceptance 4: both blocked, the shell ends them (S13E), pipe freed",
    "a_cleanup_w1": "R204-1/5: writer's pr_thread close ABENDs before the flag; reap closes, reader EOF",
    "a_cleanup_w2": "R204-5: writer's close ABENDs after the flag, before the wake; reap wakes, reader EOF",
    "a_cleanup_r1": "R204-1/5: reader's close ABENDs before the flag; reap closes, writer EPIPE",
    "a_cleanup_r2": "R204-5: reader's close ABENDs after the flag, before the wake; reap wakes, writer EPIPE",
    "a_pcf": "R204-1: _pstatus counts the four failed cleanups (PCF=4)",
    "a_close_seam_w": "R204-10: the writer ABENDs in libose's close() after the flag, before the wake; "
                      "pr_thread completes it (PCL=1), the reader gets EOF at the bytes written",
    "a_close_seam_r": "R204-10: the reader ABENDs in close() after the flag, before the wake; "
                      "the cleanup completes it, the writer gets EPIPE",
    "a_reap_posts_clean": "R204-10: no reap POST ABENDed in the session (RPA=0)",
    "a_enq_normal": "R204-6: testlock 0 on both atexit locks while running and after the reap (normal)",
    "a_enq_abend": "R204-6: the same with the writer ABENDing",
    "a_enq_failed_cleanup": "R204-6: the same with a failed cleanup (seam 2)",
    "a_no_pipe_left": "acceptance 4: after every case no live pipe and no pipe bytes",
    "a_storage_normal": "acceptance 4: free private area (TOTALK) back to its level after every normal case",
    "a_storage_abnormal": "acceptance 4: abnormal cases lose at most the EXP-004 residue per abnormal end",
    "a_in_program": "in-program pipe(): data, EOF, EPIPE, fstat S_IFIFO, lseek ESPIPE",
    "a_own_return": "R204-4/11: a pipe() left open at return: terminator frees it, FREEK and TOTALK as before",
    "a_own_exit": "R204-4/11: a pipe() left open at exit(3): the same",
    "a_jscb_clear": "design §6: JSCBAUTH clear at READY after the session",
    "h_hp1_s202": "H-P1/R204-12: a POST of the DETACHed waiter's ECB (wait bit, RCLOSED|FORCED) ended in "
                  "ABEND S202, caught (TRY=202000); the shell closed the pipe (RC=0 LIVE=0) and continued",
    "shutdown_clean": "OSE-003",
}
MEASURED = {
    "throughput": "64 KiB transfer time (PIPEW US=) and MiB/s",
    "hp1": "H-P1: what a POST of a DETACHed waiter's ECB did",
    "own_abend_residue": "R204-4: FREEK lost by a caught ABEND with a pipe() open, against the same without",
}

CHECKS, DATA = {}, {}
_tags = [0]


def kept(before, after):
    """R204-11: nothing lost: the largest free block (FREEK) and all free
    subpool 0 (TOTALK) at least as before (EXP-004: the largest block alone
    cannot tell a release from a loss)."""
    return (before is not None and after is not None
            and after[0] >= before[0] and after[1] >= before[1])


def hp1_result(text, alive):
    """R204-12: (ok, facts) for _hp1's lines. ok only if the reader waited
    (wait bit), was ended with its ECB unchanged and RCLOSED|FORCED set, the
    POST of that ECB ended in S202 caught by try(), the pipe was closed and
    freed, and the shell is still running."""
    w = re.findall(r"OMVST HP1 WAITING PID=\d+ RECB=([0-9A-F]{8})", text)
    e = re.findall(r"OMVST HP1 ENDED \d+ RECB=([0-9A-F]{8}) FLAGS=([0-9A-F]+)", text)
    p = re.findall(r"OMVST HP1 POST TRY=([0-9A-F]{6}) RECB=([0-9A-F]{8})", text)
    c = re.findall(r"OMVST HP1 CLOSE RC=(-?\d+) LIVE=(\d+)", text)
    f = {"waiting_ecb": w[-1] if w else None, "ended": e[-1] if e else None,
         "post": p[-1] if p else None, "close": c[-1] if c else None, "alive": bool(alive)}
    ok = (bool(w) and int(w[-1], 16) & 0x80000000 != 0
          and bool(e) and e[-1][0] == w[-1] and int(e[-1][1], 16) & 0x06 == 0x06
          and bool(p) and p[-1] == ("202000", w[-1])
          and bool(c) and c[-1] == ("0", "0") and bool(alive))
    return ok, f


def pattern_sha(seed, n):
    """sha256 of PIPEW's pattern (tests/guest/ipc/pipet.c pattern())."""
    x, out = seed & 0xFFFFFFFF, bytearray(n)
    for i in range(n):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        out[i] = (x >> 16) & 0xFF
    return hashlib.sha256(bytes(out)).hexdigest()


def clear_more(s):
    """A full screen ends in "***": clear it before input that must reach the
    shell (run 20261211T151159Z-661: exit went into the *** prompt)."""
    for _ in range(3):
        if not re.search(og.MORE, s.t.screen(), re.M):
            return
        s.t.do("Enter()")
        time.sleep(2)


def mark(s, label):
    """A unique _echo line; returns its tag. Output after it belongs to the
    next case (earlier screens may still hold older results)."""
    _tags[0] += 1
    tag = f"C{_tags[0]:03d}"
    cmd(s, f"_echo {tag}", label, re.escape(f"[_echo {tag}]"))
    return tag


def after(scr, tag):
    i = scr.rfind(f"[_echo {tag}]")
    return scr[i:] if i >= 0 else scr


def found(text, tag, until):
    """until in the text after the mark; if the mark is no longer in the
    text (a full page was cleared after it), everything shown is newer."""
    m = f"[_echo {tag}]"
    return re.search(until, after(text, tag) if m in text else text, re.M) is not None


def run(s, line, label, until, timeout=120):
    """mark, then line; the text after the mark (or all text shown since,
    see found()) once until matched. Pages ending in "***" are kept."""
    tag = mark(s, label + "-m")
    for _ in range(3):                  # a full screen ends in "***": clear it first
        if not re.search(og.MORE, s.t.screen(), re.M):
            break
        s.t.do("Enter()")
        time.sleep(2)
    s.send(line)
    end, pages = time.time() + timeout, []
    while time.time() < end:
        time.sleep(2)
        s.t.do("Wait(3,Output)")
        scr = s.t.screen()
        text = "\n".join(pages + [norm(scr)])
        if found(text, tag, until):
            time.sleep(1)
            text = "\n".join(pages + [norm(s.snap(label))])
            return after(text, tag)
        if re.search(og.MORE, scr, re.M):
            pages.append(norm(s.snap(label + "-more")))
            s.t.do("Enter()")
    s.snap(label + "-timeout")
    raise TimeoutError(f"{s.tag} {label}: no {until!r} within {timeout}s")


def flush(s, label, want, timeout=40):
    """Child TPUT lines can reach the screen only after the next input (OSE-203
    run 20261210T084059Z-1668): send _echo lines until want matched in the
    text shown since the first of them (every page kept); that text."""
    _tags[0] += 1
    tag = f"C{_tags[0]:03d}"
    # from the input line, not the shell's reply: the child's lines come
    # with the next input, before the reply (run 20261211T151159Z-661)
    scr = cmd(s, f"_echo {tag}", label + "-f0", re.escape(f"[_echo {tag}]"))
    m = list(re.finditer(rf"^_echo {tag}\s*$", scr, re.M))
    text = scr[m[-1].start():] if m else after(scr, tag)
    end, n = time.time() + timeout, 0
    while time.time() < end and not re.search(want, text):
        time.sleep(3)
        n += 1
        t2 = f"{tag}F{n}"
        text += "\n" + cmd(s, f"_echo {t2}", f"{label}-f{n}", re.escape(f"[_echo {t2}]"))
    return text


def pstatus(s, label):
    scr = run(s, "_pstatus", label, r"OMVST PS6 LRW=\d+ LWW=\d+ LEFT=\d+ RPA=\d+ END")
    p1 = re.findall(r"OMVST PS1 CH=(\d+) RUN=(\d+) ABN=(\d+) PID=(\d+) DRC=(-?\d+)", scr)
    p5 = re.findall(r"OMVST PS5 PIPES=(\d+) BYTES=(\d+) PCF=(\d+) MADE=(\d+) FREED=(\d+)", scr)
    p6 = re.findall(r"OMVST PS6 LRW=(\d+) LWW=(\d+) LEFT=(\d+) RPA=(\d+) END", scr)
    if not (p1 and p5 and p6):
        DATA[label] = None
        return None
    d = dict(zip(("children", "running", "abnormal", "last_pid", "detach_rc"), map(int, p1[-1])))
    d.update(zip(("pipes", "bytes", "pcf", "made", "freed"), map(int, p5[-1])))
    d.update(zip(("lrw", "lww", "left", "rpa"), map(int, p6[-1])))
    DATA[label] = d
    return d


def freek(s, label):
    scr = run(s, "osejscb", label, r"OSEJSCB JSCBAUTH=\d[^\n]*FREEK=\d+ TOTALK=\d+")
    m = re.findall(r"FREEK=(\d+) TOTALK=(\d+)", scr)
    v = (int(m[-1][0]), int(m[-1][1])) if m else None
    DATA[label] = v
    return v


def statuses(text):
    return {int(p): st.strip() for p, st in re.findall(r"^\s*\[(\d+)\] ((?:exit status|ended by|not run)[^\n]*)",
                                                       text, re.M)}


def pcloses(text):
    return {int(p): (int(c), cc) for p, c, cc in re.findall(r"OMVST PCLOSE (\d+) PCL=(-?\d+) PCC=(\w+)", text)}


def pipe_case(s, label, w, r, timeout=180):
    """_pipe "w" "r" in the foreground; a dict of what it printed."""
    text = run(s, f"_pipe '{w}' '{r}'", label,
               r"OMVST PIPE DONE RW=\d+ WW=\d+ LEFT=\d+ LIVE=\d+|OMVST PIPE NEW RC=\d+|not started", timeout)
    d = {"text_tail": [l for l in text.split("\n") if l.strip()][-24:]}
    m = re.findall(r"OMVST PIPE W=(\d+) R=(\d+)", text)
    d["pw"], d["pr"] = (int(m[-1][0]), int(m[-1][1])) if m else (None, None)
    m = re.findall(r"OMVST PIPE DONE RW=(\d+) WW=(\d+) LEFT=(\d+) LIVE=(\d+)", text)
    d["done"] = tuple(map(int, m[-1])) if m else None
    d["status"] = statuses(text)
    d["pclose"] = pcloses(text)
    for tag in ("PIPEW", "PIPER"):
        m = re.findall(rf"{tag} SHA=([0-9a-f]{{64}})", text)
        d[f"{tag}_sha"] = m[-1] if m else None
    m = re.findall(r"PIPEW W DONE BYTES=(\d+) US=(\d+)", text)
    d["w_done"] = tuple(map(int, m[-1])) if m else None
    m = re.findall(r"PIPEW W ERR=(\d+) AT=(\d+)", text)
    d["w_err"] = tuple(map(int, m[-1])) if m else None
    m = re.findall(r"PIPEW W ABEND AT=(\d+)", text)
    d["w_abend_at"] = int(m[-1]) if m else None
    m = re.findall(r"PIPER R EOF BYTES=(\d+)", text)
    d["r_eof"] = int(m[-1]) if m else None
    m = re.findall(r"PIPER R ABEND AT=(\d+)", text)
    d["r_abend_at"] = int(m[-1]) if m else None
    m = re.findall(r"PIPEW W CSEAM AT=(\d+)", text)
    d["w_cseam_at"] = int(m[-1]) if m else None
    m = re.findall(r"PIPER R CSEAM AT=(\d+)", text)
    d["r_cseam_at"] = int(m[-1]) if m else None
    m = re.findall(r"PIPER R CLOSE AT=(\d+)", text)
    d["r_close_at"] = int(m[-1]) if m else None
    m = re.findall(r"PIPER EJST(\d)=([0-9A-F]{16}) TRY=(\w+)", text)
    d["ejst"] = {k: (int(v, 16), t) for k, v, t in m}
    m = re.findall(r"PIPER SLEPT US=(\d+)", text)
    d["slept_us"] = int(m[-1]) if m else None
    DATA[label] = d
    return d


def wstat(d, which):
    pid = d["pw"] if which == "w" else d["pr"]
    return d["status"].get(pid, "") if pid else ""


def after_case(s, label, before, abnormal):
    """No live pipe, no pipe bytes; the free private area as before, or, for
    `abnormal` children ended abnormally, at most the EXP-004 residue per end
    (RESIDUE_MAX_K each). Compared on TOTALK (all of subpool 0 obtainable);
    the largest block (FREEK) is recorded too: after a residue it also shows
    fragmentation (run 20261211T122352Z-83: _endall of two children, TOTALK
    -524 KiB, FREEK -872 KiB)."""
    p = pstatus(s, label + "_ps")
    k = freek(s, label + "_freek")
    clean = p is not None and p["pipes"] == 0 and p["bytes"] == 0 and p["children"] == 0
    DATA.setdefault("no_pipe_left", {})[label] = clean
    if before and k:
        DATA.setdefault("freek_loss", {})[label] = before[0] - k[0]
        loss = before[1] - k[1]
        DATA.setdefault("totalk_loss", {})[label] = loss
        DATA.setdefault("storage_ok", {})[label] = loss <= RESIDUE_MAX_K * int(abnormal)
    return k


def enq_case(s, label, w, r, hook=None):
    """R204-6: -b, the GRT addresses, testlock while running, wait, testlock."""
    if hook:
        cmd(s, f"_pipehook {hook}", label + "-hook", r"OMVST PIPEHOOK")
    n0 = len(s.transcript)
    text = run(s, f"_pipe -b '{w}' '{r}'", label, r"OMVST PIPE W=\d+ R=\d+|not started|PIPE NEW RC")
    m = re.findall(r"OMVST PIPE W=(\d+) R=(\d+)", text)
    if not m:
        DATA[label] = {"error": "not started", "text": text[-400:]}
        return False
    pw, pr = int(m[-1][0]), int(m[-1][1])
    # the GRT lines can come before the flush's first mark (run
    # 20261211T145733Z-961): read every screen since the _pipe as well
    both = r"PIPEW GRT=[0-9A-F]{8}[\s\S]*PIPER GRT=|PIPER GRT=[0-9A-F]{8}[\s\S]*PIPEW GRT="
    seen = "\n".join([text] + s.transcript[n0:])
    seen = seen[seen.rfind("_pipe -b "):]      # nothing older than this case's command
    if not re.search(both, seen):
        seen += "\n" + flush(s, label + "-grt", both)
    grt = dict(re.findall(r"(PIPEW|PIPER) GRT=([0-9A-F]{8})", seen))
    during, later = {}, {}
    for k, a in grt.items():
        t = run(s, f"_testlock {a}", f"{label}-tl-{k}", rf"OMVST TESTLOCK {a} RC=-?\d+")
        during[k] = int(re.findall(rf"OMVST TESTLOCK {a} RC=(-?\d+)", t)[-1])
    t = run(s, "wait", label + "-wait", rf"\[{pw}\] [^\n]+[\s\S]*\[{pr}\] [^\n]+|\[{pr}\] [^\n]+[\s\S]*\[{pw}\] [^\n]+",
            150)
    st = statuses(t)
    for k, a in grt.items():
        t2 = run(s, f"_testlock {a}", f"{label}-tl2-{k}", rf"OMVST TESTLOCK {a} RC=-?\d+")
        later[k] = int(re.findall(rf"OMVST TESTLOCK {a} RC=(-?\d+)", t2)[-1])
    DATA[label] = {"pw": pw, "pr": pr, "grt": grt, "during": during, "after": later,
                   "status": st, "pclose": pcloses(t)}
    return (len(grt) == 2 and all(v == 0 for v in during.values()) and all(v == 0 for v in later.values())
            and pw in st and pr in st)


def spawn_wait(s, line, label, timeout=90):
    """`line &` then `wait $!`; (pid, status, text)."""
    text = run(s, f"{line} &", label, r"^\s*\[\d+\]\s*$|not started: [^\n]*", 45)
    m = re.findall(r"^\s*\[(\d+)\]\s*$", text, re.M)
    if not m:
        return None, None, text
    pid = int(m[-1])
    t = run(s, "wait $!", label + "-wait", rf"\[{pid}\] (?:exit status|ended by|not run)[^\n]*", timeout)
    return pid, statuses(t).get(pid), text + "\n" + t


def session_a(s, dsn):
    og.call(s, dsn, "OMVST", "a-start", PROMPT)
    p = pstatus(s, "a_pstatus_0")
    CHECKS["a_baseline"] = p is not None and p["children"] == 0 and p["pipes"] == 0 and p["made"] == 0
    k0 = freek(s, "a_freek_0")

    # acceptance 1 and 3 (EOF); the first case also warms the heaps up
    d = pipe_case(s, "a_transfer", f"pipew w n={N} seed=1", "piper r")
    want = pattern_sha(1, N)
    DATA["a_transfer_want"] = want
    CHECKS["a_transfer_sha"] = d["PIPEW_sha"] == want and d["PIPER_sha"] == want
    CHECKS["a_transfer_eof"] = (d["r_eof"] == N and wstat(d, "r") == "exit status 0"
                                and wstat(d, "w") == "exit status 0" and d["done"] is not None and d["done"][3] == 0)
    if d["w_done"]:
        us = d["w_done"][1]
        DATA["throughput"] = {"bytes": d["w_done"][0], "us": us,
                              "mib_s": round(d["w_done"][0] / 1048576 / (us / 1e6), 3) if us else None}
    k = after_case(s, "a_transfer", None, False)
    base = k or k0

    # acceptance 2
    d = pipe_case(s, "a_backpressure", f"pipew w n={N} seed=2", "piper r sleep=5")
    e0, e1 = d["ejst"].get("0"), d["ejst"].get("1")
    grow = None
    if e0 and e1 and e0[1] == "000000" and e1[1] == "000000":
        grow = (e1[0] - e0[0]) >> 12           # TOD units: bit 51 = 1 microsecond
    DATA["a_backpressure_cpu_us"] = grow
    CHECKS["a_backpressure_waits"] = d["done"] is not None and d["done"][1] > 0
    CHECKS["a_backpressure_cpu"] = grow is not None and 0 <= grow < CPU_BOUND_US and (d["slept_us"] or 0) >= 4_500_000
    CHECKS["a_backpressure_sha"] = d["PIPEW_sha"] == pattern_sha(2, N) == d["PIPER_sha"] and d["r_eof"] == N
    base = after_case(s, "a_backpressure", base, False) or base

    # acceptance 3: EPIPE
    d = pipe_case(s, "a_epipe", f"pipew w n={N} seed=3", "piper r close=4096")
    CHECKS["a_epipe"] = (d["r_close_at"] is not None and d["w_err"] is not None and d["w_err"][0] == 32
                         and wstat(d, "w") == "exit status 2" and wstat(d, "r") == "exit status 0")
    base = after_case(s, "a_epipe", base, False) or base

    # acceptance 4: the writer ABENDs, the reader ABENDs
    d = pipe_case(s, "a_writer_abend", f"pipew w n={N} seed=4 abend=20000", "piper r")
    at = d["w_abend_at"]
    CHECKS["a_writer_abend_eof"] = (at is not None and d["r_eof"] == at and wstat(d, "w") == "ended by ABEND U0204"
                                    and wstat(d, "r") == "exit status 0"
                                    and d["PIPER_sha"] == pattern_sha(4, at)
                                    and d["pclose"].get(d["pw"], (None,))[0] == 1)
    k = after_case(s, "a_writer_abend", base, 1)
    d = pipe_case(s, "a_reader_abend", f"pipew w n={N} seed=5", "piper r abend=8192")
    CHECKS["a_reader_abend_epipe"] = (d["r_abend_at"] is not None and d["w_err"] is not None
                                      and d["w_err"][0] == 32 and wstat(d, "r") == "ended by ABEND U0204"
                                      and wstat(d, "w") == "exit status 2")
    k = after_case(s, "a_reader_abend", k or base, 1)

    # acceptance 4: both blocked, the forced end
    text = run(s, f"_pipe -b 'pipew w n={N} seed=6' 'piper r sleep=60'", "a_forced",
               r"OMVST PIPE W=\d+ R=\d+|not started")
    started = re.search(r"OMVST PIPE W=[1-9]\d* R=[1-9]", text) is not None
    time.sleep(8)                               # the writer fills the ring and WAITs
    mid = pstatus(s, "a_forced_ps_mid")
    t = run(s, "_endall", "a_forced_endall", r"OMVST ENDALL -?\d+")
    p = pstatus(s, "a_forced_ps_after")
    DATA["a_forced_endall"] = re.findall(r"OMVST ENDALL (-?\d+)", t)
    CHECKS["a_forced_both_blocked"] = (started and mid is not None and mid["running"] == 2
                                       and mid["bytes"] == 4096 and "OMVST ENDALL 2" in t
                                       and p is not None and p["children"] == 0 and p["pipes"] == 0
                                       and p["detach_rc"] == 0)
    k = after_case(s, "a_forced", k or base, 2)

    # R204-1, R204-5: failed cleanups, two seams, both ends
    seams = {}
    for seam, end in ((1, "w"), (2, "w"), (1, "r"), (2, "r")):
        lbl = f"a_cleanup_{end}{seam}"
        cmd(s, f"_pipehook {seam} {end}", lbl + "-hook", rf"OMVST PIPEHOOK {seam} {end}")
        if end == "w":
            d = pipe_case(s, lbl, f"pipew w n={N} seed=7 abend=8000", "piper r")
            hooked, other = d["pw"], d["pr"]
            peer_ok = d["r_eof"] == d["w_abend_at"] and wstat(d, "r") == "exit status 0"
        else:
            d = pipe_case(s, lbl, f"pipew w n={N} seed=8", "piper r abend=4096")
            hooked, other = d["pr"], d["pw"]
            peer_ok = d["w_err"] is not None and d["w_err"][0] == 32 and wstat(d, "w") == "exit status 2"
        pc = d["pclose"]
        seams[lbl] = (peer_ok and pc.get(hooked) == (0, "000F44") and pc.get(other, (None,))[0] == 1
                      and d["done"] is not None and d["done"][3] == 0)
        k = after_case(s, lbl, k or base, 1)
    for lbl, ok in seams.items():
        CHECKS[lbl] = ok
    p = pstatus(s, "a_pcf")
    CHECKS["a_pcf"] = p is not None and p["pcf"] == 4

    # R204-10: an ABEND inside libose's close() between the flag and the wake
    d = pipe_case(s, "a_close_seam_w", f"pipew w n={N} seed=10 cseam=8000", "piper r")
    at = d["w_cseam_at"]
    CHECKS["a_close_seam_w"] = (at is not None and wstat(d, "w") == "ended by ABEND U3909"
                                and d["r_eof"] == at and wstat(d, "r") == "exit status 0"
                                and d["PIPER_sha"] == pattern_sha(10, at)
                                and d["pclose"].get(d["pw"]) == (1, "000000")
                                and d["done"] is not None and d["done"][3] == 0)
    k = after_case(s, "a_close_seam_w", k or base, 1)
    d = pipe_case(s, "a_close_seam_r", f"pipew w n={N} seed=11", "piper r cseam=4096")
    CHECKS["a_close_seam_r"] = (d["r_cseam_at"] is not None and wstat(d, "r") == "ended by ABEND U3909"
                                and d["w_err"] is not None and d["w_err"][0] == 32
                                and wstat(d, "w") == "exit status 2"
                                and d["pclose"].get(d["pr"]) == (1, "000000")
                                and d["done"] is not None and d["done"][3] == 0)
    k = after_case(s, "a_close_seam_r", k or base, 1)
    p = pstatus(s, "a_close_seam_ps")
    CHECKS["a_close_seam_w"] = CHECKS["a_close_seam_w"] and p is not None and p["pcf"] == 4
    CHECKS["a_close_seam_r"] = CHECKS["a_close_seam_r"] and p is not None and p["pcf"] == 4

    # R204-6: the EXP-004 oracle
    CHECKS["a_enq_normal"] = enq_case(s, "a_enq_normal", f"pipew w n={N} seed=9 hold=10", "piper r hold=10")
    after_case(s, "a_enq_normal", None, False)
    CHECKS["a_enq_abend"] = enq_case(s, "a_enq_abend", f"pipew w n={N} seed=9 hold=10 abend=20000",
                                     "piper r hold=10")
    after_case(s, "a_enq_abend", None, True)
    CHECKS["a_enq_failed_cleanup"] = enq_case(s, "a_enq_failed", f"pipew w n={N} seed=9 hold=10 abend=20000",
                                              "piper r hold=10", hook="2 w")
    k = after_case(s, "a_enq_failed", None, True)
    d = DATA.get("a_enq_failed") or {}
    if isinstance(d, dict) and d.get("pclose", {}).get(d.get("pw")) != (0, "000F44"):
        CHECKS["a_enq_failed_cleanup"] = False

    # in-program pipe()
    n0 = len(s.transcript)
    pid, st, text = spawn_wait(s, "pipew self", "a_self")
    # the child's lines can appear between "&" and "wait", outside both
    # captures (run 20261211T124022Z-1947): every screen since the spawn
    text = "\n".join([text] + s.transcript[n0:])
    DATA["a_self"] = {"pid": pid, "status": st, "lines": re.findall(r"PIPEW SELF [^\n]*", text)}
    CHECKS["a_in_program"] = st == "exit status 0" and "PIPEW SELF EPIPE W=-1 ERRNO=32 OK=1" in text \
        and re.search(r"PIPEW SELF FDS=\d+,\d+ W=4096 FSTAT=0 FIFO=1 SIZE=4096", text) is not None \
        and "SAME=1 SEEK=29 EOF=0" in text

    # R204-4: a pipe() left open; warm up with the control first
    spawn_wait(s, "pipew own end=ret nopipe=1", "a_own_warm")
    b = freek(s, "a_own_ret_before")
    pid, st, _ = spawn_wait(s, "pipew own end=ret", "a_own_ret")
    a = freek(s, "a_own_ret_after")
    CHECKS["a_own_return"] = st == "exit status 0" and kept(b, a)
    b = freek(s, "a_own_exit_before")
    pid, st, _ = spawn_wait(s, "pipew own end=exit", "a_own_exit")
    a = freek(s, "a_own_exit_after")
    CHECKS["a_own_exit"] = st == "exit status 3" and kept(b, a)
    b1 = freek(s, "a_own_abend_before")
    _, st1, _ = spawn_wait(s, "pipew own end=abend", "a_own_abend")
    a1 = freek(s, "a_own_abend_after")
    b2 = freek(s, "a_own_ctl_before")
    _, st2, _ = spawn_wait(s, "pipew own end=abend nopipe=1", "a_own_ctl")
    a2 = freek(s, "a_own_ctl_after")
    if b1 and a1 and b2 and a2:
        DATA["own_abend_residue"] = {"with_pipe_k": b1[0] - a1[0], "without_k": b2[0] - a2[0],
                                     "difference_k": (b1[0] - a1[0]) - (b2[0] - a2[0]),
                                     "status": [st1, st2]}

    CHECKS["a_no_pipe_left"] = bool(DATA.get("no_pipe_left")) and all(DATA["no_pipe_left"].values())
    so = DATA.get("storage_ok", {})
    normal = ("a_backpressure", "a_epipe")
    CHECKS["a_storage_normal"] = all(so.get(x) is True for x in normal)
    abn = ("a_writer_abend", "a_reader_abend", "a_forced",
           "a_cleanup_w1", "a_cleanup_w2", "a_cleanup_r1", "a_cleanup_r2", "a_close_seam_w", "a_close_seam_r")
    CHECKS["a_storage_abnormal"] = all(so.get(x) is True for x in abn)
    p = pstatus(s, "a_final_ps")
    CHECKS["a_reap_posts_clean"] = p is not None and p["rpa"] == 0
    clear_more(s)
    s.send("exit")
    end = nwait(s, READY, "a-exit", 60, fail=False) or ""
    DATA["a_exit"] = [l for l in end.split("\n") if l.strip()][-6:]
    pr = og.probe(s, dsn, "a-ready", fail=False)
    DATA["a_probe_ready"] = pr
    CHECKS["a_jscb_clear"] = pr is not None and pr[0] == 0


def session_h(s, dsn):
    """Last: H-P1. A POST of the ECB of a reader DETACHed while it waited."""
    og.call(s, dsn, "OMVST", "h-start", PROMPT)
    text = run(s, "_hp1", "h_hp1", r"OMVST HP1 CLOSE RC=-?\d+ LIVE=\d+|ENDED DUE TO ERROR|" + READY, 120)
    DATA["hp1"] = {
        "waiting": re.findall(r"OMVST HP1 WAITING [^\n]*", text),
        "ended": re.findall(r"OMVST HP1 ENDED [^\n]*", text),
        "post": re.findall(r"OMVST HP1 POST [^\n]*", text),
        "close": re.findall(r"OMVST HP1 CLOSE [^\n]*", text),
        "tail": [l for l in text.split("\n") if l.strip()][-12:],
    }
    alive = re.search(READY + "|ENDED DUE TO ERROR", norm(s.t.screen()), re.M) is None
    DATA["hp1"]["shell_alive_after"] = alive
    CHECKS["h_hp1_s202"], DATA["hp1"]["facts"] = hp1_result(text, alive)
    if alive:
        clear_more(s)
        s.send("exit")
        nwait(s, READY + "|ENDED DUE TO ERROR", "h-exit", 60, fail=False)
    DATA["h_probe"] = og.probe(s, dsn, "h-ready", fail=False)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000", help="RECEIVE VOLUME()")
    args = a.parse_args()
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    secrets = [x for x in (ap, os.environ.get("GUEST_PASS", "")) if x]
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    tso = guestjob.load("tso_smoke", LIB / "tso-smoke.py")
    dsn = f"{au}.OSE.LOAD"
    xmit = args.xmit.read_bytes()
    result = {"dsn": dsn, "xmit_sha256": hashlib.sha256(xmit).hexdigest(), "admin": au}
    print(f"xmit {args.xmit} sha256 {result['xmit_sha256']}")
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        h.send("/$S PRT1")
        h.wait(r"\$HASP(160|170|000).*PRINTER1|\$HASP150|PRINTER1", 60)
        values = {"USER": au, "PASS": ap, "HLQ": au, "VOLUME": args.volume}
        good, text = guestjob.run_job(smoke, h, args.mvsce, "OSEODEP", og.deploy_deck(xmit, values),
                                      {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                       "CLEANUP": "0000"}, result)
        members = hello.members_listed(text, dsn)
        DATA["members"] = members
        CHECKS["deploy"] = good and {"OMVST", "OSEJSCB", "PIPEW", "PIPER"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            mark0 = len(h.console)
            for tag, fn in (("a", session_a), ("h", session_h)):
                s = og.Tso(tso, ev, tag, secrets)
                s.herc = h
                try:
                    s.logon(au, ap)
                    fn(s, dsn)
                except Exception as e:  # noqa: BLE001
                    DATA[f"session_{tag}_error"] = str(e)
                    print(f"session {tag}: ERROR {e}", file=sys.stderr)
                    # leave the shell: a second exit ends any child (OSE-203 §4)
                    for _ in range(2):
                        if re.search(READY, norm(s.t.screen()), re.M):
                            break
                        clear_more(s)
                        s.send("exit")
                        nwait(s, READY + "|exit again to end them", f"{tag}-error-exit", 60, fail=False)
                finally:
                    s.logoff()
                    (ev / f"{tag}-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
            window = h.console[mark0:]
            DATA["console_abend_lines"] = [oc.redact(l, secrets) for l in window
                                           if re.search(r"ABEND|IEA995I|IEF450I|S806|CSV", l)]
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        print(f"ERROR {e}", file=sys.stderr)
    finally:
        rc = h.stop()
        mark_ = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark_)
        CHECKS["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        failed = [k for k in REQUIRED if CHECKS.get(k) is not True]
        ok = not failed
        result.update(checks=CHECKS, data=DATA, failed=failed, ok=ok, measured=sorted(MEASURED),
                      required_count=len(REQUIRED), passed_count=len(REQUIRED) - len(failed), hercules_rc=rc,
                      shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k in REQUIRED:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        for k in MEASURED:
            print(f"MEASURED {k} ({MEASURED[k]}): {oc.redact(json.dumps(DATA.get(k)), secrets)}")
        print(f"DATA {oc.redact(json.dumps(DATA), secrets)}")
        print(f"ipc: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
