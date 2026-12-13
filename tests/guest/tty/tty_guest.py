"""OSE-208 guest tests for the libose terminal descriptors (single-user lab only).

Runs inside the pinned tools image (tests/guest/tty/run.sh starts it through
guest_run) in the MVSCE/ directory of a leased, disposable DASD volume. One
IPL; reuses the OSE-101 driver's TSO helpers (tests/guest/omvs/omvs_guest.py)
and the OSE-204 driver's screen helpers (tests/guest/ipc/ipc_guest.py).
Design: docs/research/2026-12-12-libose-terminal-descriptors-design.md §9.

  deploy    OSELOAD.xmit -> <admin>.OSE.LOAD (OMVST, TTYT, TTYR among them)
  batch     T-N1 (a): TTYT probe as a batch step: no map, fds 0-1 EBADF
  session T TSO, CALL OMVST:
            T-E1 (a) _fg 'ttyt echo' and (b) _pipe 'ttyt echo' 'ttyr hex',
            the same typed lines, the same bytes; T-D1 the D1 table (and
            H-T7, T-B1 input bytes); T-F1 the TPUT seam at each flush site;
            T-B1 output lines (the TPUTs, R208-8) and the terminator's
            flush; T-M1 (H-T6);
            T-A1 attention in a child's read (H-T1); T-L1 a long line
            (H-T2); T-A2 attention during output (H-T3); T-I1 a background
            child's fd 0 reads 0; R208-3: OSE_SPAWN_NULL refused for fd 1,
            a refused spawn with a NULL fd 0, NULL children that return,
            ABEND and are ended (S13E), each reaped with no pipe operation
  session N T-N1 (b): TTYT probe by a direct TSO CALL: no map, EBADF
  shutdown  clean

REQUIRED holds the checks the card's acceptance test 3 and the design's
contract need. MEASURED reports the hypotheses' outcomes (H-T1..H-T7): a
hypothesis that does not hold is a result for the phase 2 handoff, not a
failed run, unless it breaks a required check. Credentials come from the
environment and are redacted from every saved file. Exit 0 only if every
required check passed and the shutdown was clean.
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
ig = _load("ipc_guest", ROOT / "tests" / "guest" / "ipc" / "ipc_guest.py")
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT, MORE = og.READY, og.PROMPT, og.MORE
norm = ig.norm

CENT = "¢"                         # typed with s3270 -utf8; cp037 X'4A' (H-T7)


def ebc(text):
    """The EBCDIC (cp037) hex of text, as TTYT prints it."""
    return text.encode("cp037").hex().upper()


NL = "15"
# The D1 table (design §2), as (typed line, [(read index, N, hex)]); a line
# with no reads of its own (the escape alone) gives the next line's read.
D1_SCRIPT = [
    ("abc", [(1, 4, ebc("abc") + NL)]),
    (CENT + "d", [(2, 0, ""), (3, 1, NL)]),
    (CENT + "d" + CENT, [(4, 0, "")]),
    ("n", [(5, 2, ebc("n") + NL)]),
    ("abc" + CENT + "d", [(6, 3, ebc("abc")), (7, 1, NL)]),
    ("abc" + CENT + "d" + CENT, [(8, 3, ebc("abc"))]),
    ("n", [(9, 2, ebc("n") + NL)]),
    ("abc" + CENT, [(10, 3, ebc("abc"))]),
    ("n", [(11, 2, ebc("n") + NL)]),
    (CENT, []),
    ("q", [(12, 2, ebc("q") + NL)]),
]
# T-B1 input lines: measured, not required
B1_SCRIPT = [("  sp  ", 13), ("MiXed", 14), ("", 15)]
D1_READS = 15

REQUIRED = {
    "deploy": "setup",
    "n1_batch": "T-N1 (a): batch step, no map: read(0) and write(1) EBADF, isatty(0) 0 EBADF",
    "t_baseline": "setup: no children, no pipes",
    "e1_fg": "T-E1 (a): _fg, fds 0-2 the terminal: the typed lines read with X'15' and echoed",
    "e1_pipe": "T-E1 (b): _pipe, the writer reads the same terminal input; the reader's bytes equal (a)'s",
    "d1_table": "T-D1: every row of the D1 table, with the next read (needs H-T7)",
    "f1_seam": "T-F1: TPUT failure at each flush site gives the §3 result; failed lines never shown",
    "b1_terminator": "§3: a partial line is sent by the terminator after the program returns",
    "b1_fd2": "D3: write(2) reaches the terminal",
    "b1_output": ("T-B1 (R208-8): the TPUTs themselves: L1; an empty line as one blank; a 300-byte "
                  "line as 255 then 45; A X'25' B as one 3-byte line; E2 on fd 2"),
    "m1_lines": "T-M1: all six printf/write(1) lines shown",
    "a1_alive": "T-A1: attention during a child's read: the child ends and the shell takes the next command",
    "i1_background": "T-I1: a background child's fd 0 reads 0 at once, isatty 0 ENOTTY, S_IFCHR; fd 1 the terminal",
    "i1_shell_after": "T-I1: the shell's next command works",
    "null_fd1_refused": "R208-3: OSE_SPAWN_NULL in fds[1] refused with ENOTSUP, nothing started",
    "null_refused_spawn": "R208-3: a refused spawn with fds[0] NULL leaves no child and no pipe",
    "null_return": "R208-3: a NULL child that returns is reaped, no pipe operation",
    "null_abend": "R208-3: a NULL child that ABENDs U0042 is reaped, no pipe operation",
    "null_forced": "R208-3: a NULL child ended by the shell (S13E) is reaped, no pipe operation",
    "null_tables_after": "R208-3: no child and no pipe after the NULL cases; no pipe object ever made",
    "a2_alive": "T-A2: attention during output: the shell takes the next command",
    "n1_call": "T-N1 (b): direct TSO CALL, no map: read(0) and write(1) EBADF",
    "shutdown_clean": "OSE-003",
}
MEASURED = {
    "h_t1": "H-T1: attention ends a child's TGET with RC 8 (read EINTR)",
    "h_t2": "H-T2: a long line comes in parts with RC 12",
    "h_t3": "H-T3: attention during TPUT HOLD fails no write",
    "h_t4": "H-T4: TPUT HOLD from a subtask while the shell waits returns 0",
    "h_t5": "H-T5: HOLD: echoed lines shown before the next prompt",
    "h_t6": "H-T6: printf and write(1) lines in program order",
    "h_t7": "H-T7: a typed cent sign reaches the program as X'4A'",
    "b1_input": "T-B1: what TGET EDIT returns for blanks, mixed case and an empty line",
    "null_freek": "R208-3: free private storage before/after a NULL child that returns",
}

CHECKS, DATA = {}, {}


def field(text, pattern):
    m = re.findall(pattern, text, re.M)   # ^/$ are line anchors (run 20261212T184011Z-1897)
    return m[-1] if m else None


def _nwait(s, pattern, label, timeout):
    """Wait for output while a child runs: no input is typed (the child may
    be in TGET and would read it); "***" pages are kept and cleared."""
    end, pages = time.time() + timeout, []
    while time.time() < end:
        time.sleep(2)
        s.t.do("Wait(3,Output)")
        scr = s.t.screen()
        text = "\n".join(pages + [norm(scr)])
        if re.search(pattern, text, re.M):
            return "\n".join(pages + [norm(s.snap(label))])
        if re.search(MORE, scr, re.M):
            pages.append(norm(s.snap(label + "-more")))
            s.t.do("Enter()")
    s.snap(label + "-timeout")
    return None


def typed(s, text):
    """One input line for a child's TGET (Enter alone for "")."""
    if text:
        s.t.do('String("' + text.replace("\\", "\\\\").replace('"', '\\"') + '")')
    s.t.do("Enter()")


def fg(s, line, label, timeout=60):
    """_fg 'line' at the prompt; the child's pid once OMVST FG is shown."""
    scr = ig.run(s, f"_fg '{line}'", label, r"OMVST FG \d+|not started", timeout)
    pid = field(scr, r"OMVST FG (\d+)")
    DATA[label] = {"pid": pid}
    return int(pid) if pid else None


_ENDED = [""]                           # text shown up to the child's end


def ended(s, pid, label, timeout=60):
    scr = _nwait(s, rf"^\s*\[{pid}\] [^\n]*$", label, timeout) or ""
    _ENDED[0] = scr
    return field(scr, rf"^\s*\[{pid}\] ([^\n]*)$")


def before_end(text, pid):
    """The part of text that belongs to child pid: after the previous
    child's status line, up to pid's own ("[pid] ..." lines, ended())."""
    m = list(re.finditer(rf"^\s*\[{pid}\] [^\n]*$", text, re.M))
    if not m:
        return ""
    head = text[:m[-1].start()]
    prev = list(re.finditer(r"^\s*\[\d+\] [^\n]*$", head, re.M))
    return head[prev[-1].end():] if prev else head


def drain_to_prompt(s, label):
    """After a case: back at the shell prompt (an _echo answered)."""
    try:
        ig.mark(s, label)
        return True
    except Exception as e:  # noqa: BLE001
        DATA[label + "_error"] = str(e)[:200]
        return False


# ---- T-N1 (a): batch

def batch_deck(user, pw, dsn):
    return b"".join(guestjob.jcl_cards("\n".join([
        "//OSETTYN  JOB (OSE),'OSE-208 T-N1',CLASS=A,MSGCLASS=A,",
        f"//             MSGLEVEL=(1,1),USER={user},PASSWORD={pw}",
        "//TTYT     EXEC PGM=TTYT,PARM='probe'",
        f"//STEPLIB  DD  DSN={dsn},DISP=SHR",
        "//SYSPRINT DD  SYSOUT=*",
        "//SYSTERM  DD  SYSOUT=*",
        "//",
    ])))


PROBE = (r"TTYT PROBE R0=(-?\d+) E0=(\w+) W1=(-?\d+) E1=(\w+) TTY0=(\d) ET0=(\w+) TTY1=(\d) M0=(\d+)")


def probe_dict(text):
    m = re.findall(PROBE, text or "")
    if not m:
        return None
    k = ("r0", "e0", "w1", "e1", "tty0", "et0", "tty1", "m0")
    return dict(zip(k, m[-1]))


def closed_probe(p):
    return (p is not None and p["r0"] == "-1" and p["e0"] == "EBADF" and p["w1"] == "-1"
            and p["e1"] == "EBADF" and p["tty0"] == "0" and p["et0"] == "EBADF")


# ---- session T

def case_e1(s):
    lines = ["hello", "world"]
    want = "".join(ebc(x) + NL for x in lines)
    DATA["e1_want"] = want
    # (a) _fg
    pid = fg(s, "ttyt echo n=2", "e1a_fg")
    if pid:
        for i, x in enumerate(lines):
            typed(s, x)
            time.sleep(2)
        scr = _nwait(s, r"TTYT ECHO READS=\d+ BYTES=\d+ X=\w*", "e1a_echo", 40) or ""
        st = ended(s, pid, "e1a_end")
        got = field(scr, r"TTYT ECHO READS=(\d+) BYTES=(\d+) X=(\w*)")
        DATA["e1a"] = {"echo": got, "status": st}
        # each typed line twice after the FG line: the input echo and the program's write
        tail = scr[scr.rfind("OMVST FG"):] if "OMVST FG" in scr else scr
        seen = all(len(re.findall(rf"^\s*{x}\s*$", tail, re.M)) >= 2 for x in lines)
        DATA["e1a_echoed"] = seen
        CHECKS["e1_fg"] = got is not None and got[0] == "2" and got[2] == want and st == "exit status 0" and seen
        # H-T5: the echoed line is on the screen before the next read's report
        CHECKS.setdefault("h_t4", got is not None and seen)
        CHECKS["h_t5"] = seen
    drain_to_prompt(s, "e1a_after")
    # (b) _pipe
    tag = ig.mark(s, "e1b-m")
    s.send("_pipe 'ttyt echo n=2' 'ttyr hex'")
    scr = _nwait(s, r"OMVST PIPE W=\d+ R=\d+", "e1b_started", 40) or ""
    for x in lines:
        typed(s, x)
        time.sleep(2)
    scr = _nwait(s, r"OMVST PIPE DONE[^\n]*", "e1b_done", 90) or ""
    scr = ig.after(scr, tag)
    w = field(scr, r"TTYT ECHO READS=(\d+) BYTES=(\d+) X=(\w*)")
    r = field(scr, r"TTYR HEX BYTES=(\d+) R=(-?\d+) E=(\w+) X=(\w*)")
    sts = ig.statuses(scr)
    DATA["e1b"] = {"w": w, "r": r, "statuses": sts}
    CHECKS["e1_pipe"] = (w is not None and r is not None and w[2] == want and r[3] == want
                         and r[0] == str(len(want) // 2) and r[1] == "0"
                         and sorted(sts.values()) == ["exit status 0", "exit status 0"])
    drain_to_prompt(s, "e1b_after")


def case_d1(s):
    pid = fg(s, f"ttyt dump n={D1_READS}", "d1_fg")
    got, ok, seen_cent = {}, pid is not None, None
    if pid:
        for text, reads in D1_SCRIPT + [(t, [(i, None, None)]) for t, i in B1_SCRIPT]:
            typed(s, text)
            if not reads:
                time.sleep(3)
                continue
            last = reads[-1][0]
            scr = _nwait(s, rf"TTYT D{last} N=-?\d+ E=\w+ X=\w*", f"d1_r{last}", 30) or ""
            for i, n, hx in reads:
                m = field(scr, rf"TTYT D{i} N=(-?\d+) E=(\w+) X=(\w*)")
                got[i] = m
                if n is not None:
                    good = m is not None and int(m[0]) == n and m[2] == hx
                    ok = ok and good
                    if not good:
                        DATA.setdefault("d1_mismatch", []).append({"read": i, "typed": text.encode("unicode_escape").decode(),
                                                                   "want": [n, hx], "got": m})
        scr = _nwait(s, r"TTYT DUMP DONE RC=-?\d+", "d1_done", 30) or ""
        st = ended(s, pid, "d1_end")
        ok = ok and st == "exit status 0"
        DATA["d1_status"] = st
    DATA["d1_reads"] = {str(k): v for k, v in got.items()}
    CHECKS["d1_table"] = ok
    # H-T7: the first cent line read 0 (Ctrl-D) and not the raw bytes
    r2 = got.get(2)
    seen_cent = r2 is not None and r2[0] == "0"
    CHECKS["h_t7"] = seen_cent
    DATA["b1_input"] = {str(i): got.get(i) for _, i in B1_SCRIPT}
    CHECKS["b1_input"] = all(got.get(i) is not None for _, i in B1_SCRIPT)
    drain_to_prompt(s, "d1_after")


def case_f1(s):
    pid = fg(s, "ttyt fail", "f1_fg")
    res = {}
    if pid:
        scr = _nwait(s, r"TTYT F1 R=-?\d+ E=\w+", "f1_f1", 30) or ""
        typed(s, "x")
        scr = _nwait(s, r"TTYT F4 ARMED", "f1_f4", 40) or ""
        st = ended(s, pid, "f1_end")
        for k in ("F1", "F2READ", "F2W1", "F2W2", "F3CLOSE", "F3W"):
            res[k] = field(scr, rf"TTYT {k} R=(-?\d+) E=(\w+)")
        tail = scr[scr.rfind("OMVST FG"):] if "OMVST FG" in scr else scr
        lost = [x for x in ("F1-LOST", "F2-LOST", "F2-NOT", "F3-LOST", "F4-LOST") if x in tail]
        shown = "F2-SHOWN" in tail
        DATA["f1"] = {"results": res, "lost_but_shown": lost, "f2_shown": shown, "status": st}
        want = {"F1": ("-1", "EIO"), "F2READ": ("2", "0"), "F2W1": ("-1", "EIO"), "F2W2": ("9", "0"),
                "F3CLOSE": ("-1", "EIO"), "F3W": ("-1", "EBADF")}
        CHECKS["f1_seam"] = (all(res.get(k) == v for k, v in want.items()) and not lost and shown
                             and st == "exit status 0")
    drain_to_prompt(s, "f1_after")


# The TPUTs 'ttyt lines' makes before PART, as (fd, every byte) (design §3:
# X'15' ends a line and is not sent, an empty line is one blank, a line
# holds 255 bytes, X'25' is an ordinary byte); bytes as on MVS (cp037).
B1_PUTS = [
    (1, "L1".encode("cp037")),
    (1, b"\x40"),
    (1, "k".encode("cp037") * 255),
    (1, "k".encode("cp037") * 45),
    (1, "A".encode("cp037") + b"\x25" + "B".encode("cp037")),
    (2, "E2".encode("cp037")),
]
_HEX = r"([0-9A-F]*)"


def b1_puts(text):
    """TTYT's TPUT report (R208-10: every byte): [(fd, bytes)] in order, or
    None if it is missing, out of order, does not match its count or a
    call's rows do not hold exactly its length. Read from the last P1."""
    i = text.rfind("TTYT P1 F=")
    n = field(text, r"^\s*TTYT PUTS N=(\d+)\s*$")
    if i < 0 or n is None:
        return None
    text = text[i:]
    rows = re.findall(r"^\s*TTYT P(\d+) (?:F=(\d+) L=(\d+)|X=" + _HEX + r")\s*$", text, re.M)
    out, data = [], {}
    for k, f, ln, x in rows:
        k = int(k)
        if f:
            if k != len(out) + 1:
                return None
            out.append((int(f), int(ln)))
            data[k] = ""
        elif k == len(out) and k in data:
            data[k] += x
        else:
            return None
    if len(out) != int(n):
        return None
    res = []
    for k, (f, ln) in enumerate(out, 1):
        if len(data[k]) != 2 * ln:
            return None
        res.append((f, bytes.fromhex(data[k])))
    return res


def b1_output_ok(text):
    """R208-8, R208-10: the TPUTs equal B1_PUTS byte for byte (no omission,
    no other chunking, no split at X'25', no changed byte)."""
    return b1_puts(text) == B1_PUTS


def case_b1(s):
    pid = fg(s, "ttyt lines", "b1_fg")
    if pid:
        st = ended(s, pid, "b1_end")
        scr = drain_text(s, "b1_after", r"^\s*PART\s*$")
        i_done = scr.rfind("TTYT LINES DONE")
        i_part = scr.rfind("PART")
        CHECKS["b1_terminator"] = i_done >= 0 and i_part > i_done and st == "exit status 0"
        CHECKS["b1_fd2"] = re.search(r"^\s*E2\s*$", scr, re.M) is not None
        ks = re.findall(r"k{10,}", scr)
        # the TPUT report decides (R208-8); what the screen shows is recorded
        got = b1_puts(scr)
        DATA["b1_output"] = {"puts": [(f, b.hex().upper()) for f, b in got] if got is not None else None,
                             "want": [(f, b.hex().upper()) for f, b in B1_PUTS], "k_runs": [len(x) for x in ks],
                             "x25_shown": re.findall(r"^\s*(A\s*B|A|B)\s*$", scr, re.M), "status": st}
        CHECKS["b1_output"] = b1_output_ok(scr) and st == "exit status 0"
    else:
        drain_to_prompt(s, "b1_after")


def drain_text(s, label, want):
    """The text shown up to the child's end (ended()), plus, only if want is
    not in it yet, what later input brings (ig.flush shows only output after
    its first _echo; a _fg child's lines are already shown by then: run
    20261212T184011Z-1897)."""
    prior = _ENDED[0]
    if re.search(want, prior, re.M):
        return prior
    try:
        return prior + "\n" + ig.flush(s, label, "(?m)" + want)
    except Exception as e:  # noqa: BLE001
        DATA[label + "_error"] = str(e)[:200]
        return ""


def case_m1(s):
    pid = fg(s, "ttyt mix", "m1_fg")
    if pid:
        st = ended(s, pid, "m1_end")
        scr = drain_text(s, "m1_after", r"TTYT MIX DONE")
        tail = scr[scr.rfind("OMVST FG"):] if "OMVST FG" in scr else scr
        order = re.findall(r"^\s*([PW][123])\s*$", tail, re.M)
        DATA["m1_order"] = order
        CHECKS["m1_lines"] = sorted(set(order)) == ["P1", "P2", "P3", "W1", "W2", "W3"] and st == "exit status 0"
        CHECKS["h_t6"] = order[:6] == ["P1", "W1", "P2", "W2", "P3", "W3"]
    else:
        drain_to_prompt(s, "m1_after")


def case_a1(s):
    pid = fg(s, "ttyt dump n=1", "a1_fg")
    if pid:
        time.sleep(3)
        s.t.do("PA(1)")
        scr = _nwait(s, r"TTYT D1 N=-?\d+ E=\w+", "a1_read", 25)
        if scr is None:                 # H-T1 false: the child still reads
            DATA["a1_typed_after_pa1"] = True
            typed(s, "after-pa1")
            scr = _nwait(s, r"TTYT D1 N=-?\d+ E=\w+", "a1_read2", 30) or ""
        m = field(scr, r"TTYT D1 N=(-?\d+) E=(\w+)")
        st = ended(s, pid, "a1_end")
        DATA["a1"] = {"read": m, "status": st}
        CHECKS["h_t1"] = m is not None and m[0] == "-1" and m[1] == "EINTR"
        alive = drain_to_prompt(s, "a1_after")
        if not alive:                   # PA1 at the first prompt may be absorbed (g_after_wait)
            alive = drain_to_prompt(s, "a1_after2")
        CHECKS["a1_alive"] = alive and st is not None
    else:
        drain_to_prompt(s, "a1_after")


def dump_read(text, i):
    """TTYT dump's report of read i: (N, errno name, hex of every byte), or
    None. A read of more than 24 bytes has its bytes in 'TTYT D<i> R=' rows
    (R208-11); the rows must hold exactly N bytes. Read from the last
    'TTYT D<i> N=' line (a kept page may show it twice)."""
    j = text.rfind(f"TTYT D{i} N=")
    if j < 0:
        return None
    m = re.match(rf"TTYT D{i} N=(-?\d+) E=(\w+) X=" + _HEX, text[j:])
    if not m:
        return None
    n, e, x = int(m.group(1)), m.group(2), m.group(3)
    if n > 24:
        x = "".join(re.findall(rf"^\s*TTYT D{i} R=" + _HEX + r"\s*$", text[j:], re.M))
    if len(x) != 2 * max(n, 0):
        return None
    return (n, e, x)


L1_TYPED = "z" * 300
L1_D1 = (255, "0", L1_TYPED[:255].encode("cp037").hex().upper())
L1_D2 = (46, "0", (L1_TYPED[255:].encode("cp037") + b"\x15").hex().upper())


def h_t2_ok(d1, d2, rc, st):
    """H-T2 (R208-11): the 300-byte line comes as 255 bytes, then the other
    45 and X'15' with no error, the last TGET RC was 12, the child exits 0."""
    return d1 == L1_D1 and d2 == L1_D2 and rc == "12" and st == "exit status 0"


def case_l1(s):
    pid = fg(s, "ttyt dump n=2", "l1_fg")
    if pid:
        typed(s, L1_TYPED)
        scr = _nwait(s, r"TTYT D1 N=-?\d+", "l1_d1", 30) or ""
        scr2 = _nwait(s, r"TTYT D2 N=-?\d+", "l1_d2", 15)
        if scr2 is None:                # the rest was not kept: end the child
            typed(s, "e")
            scr2 = _nwait(s, r"TTYT D2 N=-?\d+", "l1_d2b", 30) or ""
        st = ended(s, pid, "l1_end")
        # rows and DUMP DONE may first appear on the end screen (run 20261212T223052Z-15245)
        mine = before_end(_ENDED[0], pid)
        allt = scr + "\n" + scr2 + "\n" + mine
        d1 = dump_read(scr + "\n" + scr2, 1) or dump_read(allt, 1)
        d2 = dump_read(allt, 2)
        done = r"TTYT DUMP DONE RC=(-?\d+)"
        rc = field(mine, done) or field(scr2 + scr, done)
        DATA["l1"] = {"d1": d1[:2] if d1 else None, "d2": d2[:2] if d2 else None,
                      "d1_bytes_ok": bool(d1) and d1 == L1_D1, "d2_hex": d2[2] if d2 else None,
                      "lastrc": rc, "status": st}
        CHECKS["h_t2"] = h_t2_ok(d1, d2, rc, st)
    drain_to_prompt(s, "l1_after")


def case_a2(s):
    pid = fg(s, "ttyt flood n=60", "a2_fg")
    if pid:
        time.sleep(2)
        s.t.do("PA(1)")
        scr = _nwait(s, r"TTYT FLOOD OK=\d+ ERR=\d+ E=\w+", "a2_flood", 90) or ""
        m = field(scr, r"TTYT FLOOD OK=(\d+) ERR=(\d+) E=(\w+)")
        st = ended(s, pid, "a2_end")
        DATA["a2"] = {"flood": m, "status": st}
        CHECKS["h_t3"] = m is not None and m[1] == "0"
    alive = drain_to_prompt(s, "a2_after") or drain_to_prompt(s, "a2_after2")
    CHECKS["a2_alive"] = alive


def case_i1(s):
    pid = _spawn(s, "ttyt probe", "i1_spawn")
    if pid:
        scr = drain_text(s, "i1_out", PROBE)
        p = probe_dict(scr)
        DATA["i1_probe"] = p
        scr2 = ig.run(s, f"wait {pid}", "i1_wait", rf"^\s*\[{pid}\] [^\n]*$", 60)
        st = field(scr2, rf"^\s*\[{pid}\] ([^\n]*)$")
        DATA["i1_status"] = st
        CHECKS["i1_background"] = (p is not None and p["r0"] == "0" and p["e0"] == "0" and p["tty0"] == "0"
                                   and p["et0"] == "ENOTTY" and p["m0"] == "20600" and p["w1"] == "6"
                                   and p["tty1"] == "1" and st == "exit status 0")
    scr = ig.run(s, "_echo after-i1", "i1_echo", r"\[_echo after-i1\]")
    CHECKS["i1_shell_after"] = "[_echo after-i1]" in scr


def _spawn(s, line, label):
    a = re.escape(f"{line} &"[-14:])
    scr = ig.cmd(s, f"{line} &", label, a + r"(?![\s\S]*" + a + r")[\s\S]*?(^\s*\[\d+\]\s*$|not started: [^\n]*)", 45)
    m = re.findall(r"^\s*\[(\d+)\]\s*$", scr[scr.rfind(line[:20]):], re.M)
    if m:
        return int(m[-1])
    DATA[label] = field(scr, r"not started: ([^\n]*)")
    return None


FORCED_PS = r"OMVST PS1 CH=(\d+) RUN=\d+ ABN=\d+ PID=\d+ DRC=(-?\d+)[\s\S]*?OMVST PS2 [^\n]*COMP=(\w+)"


def forced_case(s, line, label):
    """A NULL child ended by _endall (S13E): ENDALL 1, then no child, DETACH
    RC 0, completion 13E000, and no pipe close reported for it."""
    pid = _spawn(s, line, label)
    if pid is None:
        return False
    time.sleep(3)
    text = ig.run(s, "_endall", label + "-end", r"OMVST ENDALL \d+", 90)
    n = field(text, r"OMVST ENDALL (\d+)")
    ps = ig.run(s, "_pstatus", label + "-ps", r"OMVST PS6 LRW=\d+ LWW=\d+ LEFT=\d+ RPA=\d+ END")
    m = field(ps, FORCED_PS)
    pcl = re.search(rf"OMVST PCLOSE {pid} ", text) is not None
    DATA[label] = {"endall": n, "ps": m, "pclose_line": pcl}
    return n == "1" and m is not None and m[0] == "0" and m[1] == "0" and m[2] == "13E000" and not pcl


def case_null(s):
    p0 = ig.pstatus(s, "null_ps0")
    DATA["null_ps0"] = p0
    scr = ig.run(s, "_spawnnull", "null_fd1", r"OMVST SPAWNNULL RC=-?\d+ ENOTSUP=\d+ PID=\d+ WHY=[^\n]*")
    m = field(scr, r"OMVST SPAWNNULL RC=(-?\d+) ENOTSUP=(\d+) PID=(\d+) WHY=([^\n]*)")
    DATA["null_fd1"] = m
    p1 = ig.pstatus(s, "null_ps1")
    CHECKS["null_fd1_refused"] = (m is not None and m[0] == m[1] and m[2] == "0"
                                  and "only fd 0" in m[3] and p1 is not None and p1["children"] == 0)
    pid = _spawn(s, "nosuchcmd", "null_refused")
    p2 = ig.pstatus(s, "null_ps2")
    CHECKS["null_refused_spawn"] = (pid is None and p2 is not None and p2["children"] == 0
                                    and p2["pipes"] == 0 and p0 is not None and p2["made"] == p0["made"])
    k0 = ig.freek(s, "null_freek0")

    def one(line, label, how, end=None):
        pid = _spawn(s, line, label)
        if pid is None:
            return False, None
        if end:
            time.sleep(3)
            ig.run(s, end, label + "-end", r"OMVST ENDALL \d+", 90)
            text = ig.run(s, "_echo " + label, label + "-st", re.escape(f"[_echo {label}]"))
        else:
            text = ig.run(s, f"wait {pid}", label + "-wait", rf"^\s*\[{pid}\] [^\n]*$", 90)
        st = field(text, rf"^\s*\[{pid}\] ([^\n]*)$")
        pcl = re.search(rf"OMVST PCLOSE {pid} ", text) is not None
        DATA[label] = {"status": st, "pclose_line": pcl}
        return st is not None and re.match(how, st) is not None and not pcl, st

    CHECKS["null_return"] = one("proct 1 0 N", "null_ret", r"exit status 0$")[0]
    k1 = ig.freek(s, "null_freek1")
    CHECKS["null_freek"] = ig.kept(k0, k1)
    DATA["null_freek"] = [k0, k1]
    CHECKS["null_abend"] = one("proct 1 U42 U", "null_u42", r"ended by ABEND U0042$")[0]
    # _endall prints only OMVST ENDALL n, no "[pid] ..." line (omvs.c end_children):
    # judged as OSE-203 p_s13e does, from _pstatus (run 20261212T185236Z-4478)
    CHECKS["null_forced"] = forced_case(s, "proct 60 0 K", "null_kill")
    p3 = ig.pstatus(s, "null_ps3")
    CHECKS["null_tables_after"] = (p3 is not None and p3["children"] == 0 and p3["pipes"] == 0
                                   and p0 is not None and p3["made"] == p0["made"])


def session_t(s, dsn):
    og.call(s, dsn, "OMVST", "t-start", PROMPT)
    p = ig.pstatus(s, "t_pstatus_0")
    DATA["t_pstatus_0"] = p
    CHECKS["t_baseline"] = p is not None and p["children"] == 0 and p["pipes"] == 0
    for fn in (case_e1, case_d1, case_f1, case_b1, case_m1, case_i1, case_null, case_l1, case_a1, case_a2):
        try:
            fn(s)
        except Exception as e:  # noqa: BLE001
            DATA[f"{fn.__name__}_error"] = str(e)[:300]
            print(f"{fn.__name__}: ERROR {e}", file=sys.stderr)
            drain_to_prompt(s, f"{fn.__name__}_recover")
    ig.clear_more(s)
    s.send("exit")
    s.wait(READY, "t-exit", 60, fail=False)


def session_n(s, dsn):
    s.send(f"CALL '{dsn}(TTYT)' 'probe'", clear=True)
    scr = s.wait(PROBE + r"[\s\S]*^\s*READY\s*$", "n-call", 60, fail=False) or ""
    p = probe_dict(scr)
    DATA["n1_call"] = p
    CHECKS["n1_call"] = closed_probe(p)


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
        CHECKS["deploy"] = good and {"OMVST", "TTYT", "TTYR", "PROCT"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            good, text = guestjob.run_job(smoke, h, args.mvsce, "OSETTYN", batch_deck(au, ap, dsn),
                                          {"TTYT": "0000"}, result)
            p = probe_dict(text)
            DATA["n1_batch"] = {"probe": p, "job_ok": good}
            CHECKS["n1_batch"] = good and closed_probe(p)
            mark0 = len(h.console)
            for tag, fn in (("t", session_t), ("n", session_n)):
                s = og.Tso(tso, ev, tag, secrets)
                s.herc = h
                try:
                    s.logon(au, ap)
                    fn(s, dsn)
                except Exception as e:  # noqa: BLE001
                    DATA[f"session_{tag}_error"] = str(e)
                    print(f"session {tag}: ERROR {e}", file=sys.stderr)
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
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        CHECKS["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        failed = [k for k in REQUIRED if CHECKS.get(k) is not True]
        ok = not failed
        result.update(checks=CHECKS, data=DATA, failed=failed, ok=ok,
                      measured={k: CHECKS.get(k) for k in MEASURED},
                      required_count=len(REQUIRED), passed_count=len(REQUIRED) - len(failed), hercules_rc=rc,
                      shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k in REQUIRED:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        for k in MEASURED:
            print(f"MEASURED {k} ({MEASURED[k]}): {CHECKS.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(DATA), secrets)}")
        print(f"tty: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
