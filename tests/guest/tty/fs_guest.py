"""OSE-210 step 4: the full-screen shell on the guest (single-user lab only).

Runs inside the pinned tools image (tests/guest/tty/fs_run.sh starts it
through guest_run) in the MVSCE/ directory of a leased, disposable DASD
volume. One IPL, s3270 in cp037 (decision F2 (b)). Design note
docs/research/2026-12-12-omvs-full-screen-design.md §14 (S-1..S-16) and
§16; card acceptance 3.

  deploy     OSELOAD.xmit -> <admin>.OSE.LOAD (OMVST, TTYT, TTYR among them)
  session A  CALL OMVST (no operand: full screen)
    s1       the §2 layout: output area, ===>, status INPUT, PF lines with
             ESC=, the banner; _fsstat ON=1 and the GTTERM size (H-S1)
    cmd      echo at the input line; _rc
    s7       ttyt echo n=1: INPUT while the reader waits; "abc" read through
             the channel and written back (read(0)/write(1), H-S7)
    s8       ttyr hex: A + escape i + B, then escape d (EOF): C105C215 (H-S8)
    s9       ttyt flood n=600: MORE... holds the writer; PA1 gives it one
             EINTR (F1, H-S9); the rest arrives with PF8
    s9b      ttyt flood n=3000: PA1 twice, the end offered, "y": the job is
             ended (S13E), status 130
    s3t      typeahead: a line typed while flood runs is accepted, a second
             is NOT ACCEPTED, the unread one is discarded at the job's end
    keys     PF12/PF11 retrieve, PF1 help, PF6 and PF9 not provided, PF2
             SUBCOMMAND and PF3 back, NOPFSHOW/PFSHOW subcommands, PF4/PF5,
             PF7/PF8, PF10, Clear, PA2, PA3 (H-S4, H-S5)
    bg       ttyt flood n=3 &, then wait
    pipe     ttyt flood n=3 | ttyr echo n=3
    s16      ttyt mix (printf and write(1)) and _tput: where each line shows,
             and the screen after TSO's own output (H-S11)
    s6       _fsstat: polls and INPUT waits of the RUNNING loop (H-S6 is
             CPU time; not measured here, see the card)
    s10      exit: READY, TIME answers
  session B  s11: QUIT as a subcommand (PF2): READY, TIME
  session C  s12: CALL OMVST '_FSFAIL(k)' for E1 GTTERM, E2 storage, E3
             STFSMODE, E4 STTMPMD, E5 TPUT: a line-mode prompt with the
             message, exit, READY; and CALL OMVST 'LINEMODE'
  session D  s13: _abend in full screen: recovered, line mode, READY, TIME
  session E  s14: _fsfail 3, 1, 2 then exit: the L6 message, READY; TIME
  session F  s15: _fsabendx (H-S10): what TSO shows after an unrecovered
             ABEND in full screen; then TIME
  shutdown   clean

REQUIRED holds the acceptance checks; MEASURED the hypotheses whose outcome
is recorded either way. Credentials come from the environment and are
redacted from every saved file. Exit 0 only if every required check passed
and the shutdown was clean.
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
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT = og.READY, og.PROMPT
ESC = "¢"                                         # the default escape character (F2 (b))

REQUIRED = {
    "deploy": "setup: OMVST, TTYT, TTYR in the load library",
    "s1_layout": "S-1: full screen with ===>, INPUT, ESC= PF lines and the banner",
    "s1_fsstat": "S-1: _fsstat ON=1 with the GTTERM size",
    "cmd": "the input line runs a built-in (echo) and _rc 0",
    "s7_reader": "S-7: INPUT while the child reads; its read(0)/write(1) reach the screen",
    "s8_escape": "S-8: escape i and escape d through the channel (C105C215, EOF)",
    "s9_intr": "S-9 / F1: PA1 affects exactly one write of the foreground writer (EINTR before any byte, or its short count after some; human decision 2026-12-14)",
    "r9_settle": "R210-9: after a burst of draws the recovery write keeps typed, unsent input; it then runs",
    "s9_end": "F1: a second PA1 offers the end; y ends the job, status 130",
    "s3_typeahead": "§3: typeahead accepted, NOT ACCEPTED, unread line discarded at the end",
    "keys": "§4: retrieve, help, not-provided keys, SUBCOMMAND, PFSHOW, scroll, refresh",
    "clear_pa2": "H-S5: Clear and PA2 redraw the screen",
    "bg": "a background child's output reaches the screen; wait reaps it",
    "pipe": "a two-stage pipeline under the screen",
    "s10_exit": "S-10: exit leaves full screen; READY and TIME",
    "s11_quit": "S-11: QUIT subcommand; READY and TIME",
    "s12_entry": "S-12: each entry failure E1-E5 gives line mode and a usable TSO",
    "linemode": "§9: LINEMODE gives the line-mode shell",
    "s13_abend": "S-13: a caught ABEND in full screen ends in line mode; TIME",
    "s14_leave": "S-14: a failed L2/L3/L4 gives the L6 message and READY",
    "h_s6": "H-S6 (R210-12): CPU of the 100 ms polling loop over 300 s, against the idle shell, under 2 % (TSO TIME, 1 s resolution)",
    "shutdown_clean": "OSE-003",
}
MEASURED = {
    "h_s3": "H-S3 as revised: attention is the AID X'6C' (PA1) record, not TGET RC 8",
    "h_s6_pct": "H-S6: the polling cost in % of the window (the record behind the required h_s6)",
    "h_s10": "H-S10: after an unrecovered ABEND in full screen TSO is usable (TIME)",
    "h_s11": "H-S11: printf/TPUT lines under the screen, and the redraw after them",
    "s14_tso_after": "S-14: TSO usable (TIME) after the failed restorations",
}

CHECKS, DATA = {}, {}
HOLDS = []            # labels where TSO's *** hold was seen (line-mode output under the screen)


def s3270_string(text):
    return 'String("' + text.replace("\\", "\\\\").replace('"', '\\"') + '")'


# ---- the screen of the full-screen shell (§2)
def parts(scr):
    """(output lines, input field text, status, PF lines), or None."""
    lines = scr.split("\n")
    i = next((k for k, l in enumerate(lines) if l.startswith("===>")), None)
    if i is None:
        return None
    nxt = lines[i + 1] if i + 1 < len(lines) else ""
    m = re.search(r"(\S+(?: \S+)*)\s*$", nxt)
    status = m.group(1) if m and len(nxt) - len(nxt.lstrip()) > 20 else ""
    return lines[:i], lines[i][4:].strip(), status, lines[i + 2:]


def status(scr):
    p = parts(scr or "")
    return p[2] if p else ""


def at_prompt(scr):
    p = parts(scr or "")
    if not p:
        return False
    out = [l for l in p[0] if l.strip()]
    return bool(out) and out[-1].strip() == "$" and p[2] == "INPUT"


def look(s):
    s.t.do("Wait(2,Output)")
    return s.t.screen()


def wait_fs(s, pattern, label, timeout=60, more=True, refresh=True):
    """Until pattern is on the screen. MORE... is advanced with PF8 (more);
    INPUT with no prompt (a quiet job) is refreshed with PF10 (refresh);
    TSO's *** hold (line-mode output under the screen) with Enter."""
    end = time.time() + timeout
    last = 0.0
    while time.time() < end:
        time.sleep(1)
        scr = look(s)
        if re.search(pattern, scr, re.M):
            return s.snap(label)
        if re.search(og.MORE, scr, re.M):
            s.snap(label + "-tso-hold")
            HOLDS.append(label)
            s.t.do("Enter()")
            continue
        st = status(scr)
        if more and ("MORE" in st or st == "INTERRUPT SENT"):   # INTERRUPT SENT hides MORE...
            s.t.do("PF(8)")
            continue
        if refresh and st == "INPUT" and not at_prompt(scr) and time.time() - last > 3:
            s.t.do("PF(10)")
            last = time.time()
    s.snap(label + "-timeout")
    return None


def wait_status(s, want, label, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.5)
        scr = look(s)
        if re.search(want, status(scr)):
            return s.snap(label)
    s.snap(label + "-timeout")
    return None


def typed(s, text, key="Enter()"):
    erase_field(s)                       # a NOT ACCEPTED line stays in the field (§3)
    s.t.do(s3270_string(text))
    s.t.do(key)


def cmd(s, text, pattern, label, timeout=60, **kw):
    typed(s, text)
    return wait_fs(s, pattern, label, timeout, **kw)


def prompt(s, label, timeout=60):
    """Back at the prompt (INPUT, last output line $)."""
    end = time.time() + timeout
    while time.time() < end:
        scr = look(s)
        if at_prompt(scr):
            return s.snap(label)
        st = status(scr)
        if "MORE" in st:
            s.t.do("PF(8)")
        elif re.search(og.MORE, scr, re.M):
            HOLDS.append(label)
            s.t.do("Enter()")
        elif st == "INPUT":
            s.t.do("PF(10)")
        time.sleep(1)
    s.snap(label + "-timeout")
    return None


def erase_field(s):
    s.t.do("Home()")
    s.t.do("EraseEOF()")


def rc_is(s, n, label):
    scr = cmd(s, "_rc", r"OMVST RC=\d+", label, 30) or ""
    m = re.findall(r"OMVST RC=(\d+)", scr)
    return bool(m) and m[-1] == str(n)


def tso_time(s, label):
    s.send("TIME", clear=True)
    scr = s.wait(r"TIME-\d\d:\d\d:\d\d[^\n]*\n[\s\S]*READY", label, 60, fail=False) or ""
    return re.search(r"TIME-\d\d:\d\d:\d\d", scr) is not None


def start_fs(s, dsn, label, parm=""):
    s.send(f"CALL '{dsn}(OMVST)'" + (f" '{parm}'" if parm else ""), clear=True)
    return wait_fs(s, r"^===>", label, 60, more=False, refresh=False)


def leave_fs(s, label):
    typed(s, "exit")
    return s.wait(READY, label, 60, fail=False)


# ---- session A
def session_a(s, dsn):
    d = DATA.setdefault("a", {})
    scr = start_fs(s, dsn, "a-start") or ""
    scr = prompt(s, "a-prompt") or scr
    p = parts(scr)
    d["status0"] = status(scr)
    CHECKS["s1_layout"] = bool(p) and p[2] == "INPUT" and "ESC=" in "\n".join(p[3]) \
        and "OMVS (OSE-101" in scr and "SINGLE-USER LAB ONLY" in scr
    st = cmd(s, "_fsstat", r"OMVST FS ON=", "a-fsstat", 30) or ""
    m = re.search(r"OMVST FS ON=(\d) R=(\d+) C=(\d+) L=(\d+)", st)
    d["fsstat0"] = m.groups() if m else None
    CHECKS["s1_fsstat"] = bool(m) and m.group(1) == "1" and int(m.group(2)) >= 24 and m.group(3) == "80"

    # the input line runs a built-in
    prompt(s, "a-p1")
    scr = cmd(s, "echo hello fs", r"^hello fs\s*$", "a-echo", 30) or ""
    CHECKS["cmd"] = bool(scr) and rc_is(s, 0, "a-echo-rc")

    # S-7: the reader waits -> INPUT; its line comes back through the ring
    prompt(s, "a-p2")
    typed(s, "ttyt echo n=1")
    w = wait_status(s, r"^INPUT$", "a-s7-input", 20)
    d["s7_input_seen"] = w is not None
    typed(s, "abc")
    scr = wait_fs(s, r"TTYT ECHO READS=\d+ BYTES=\d+ X=\w*", "a-s7-done", 60) or ""
    m = re.search(r"TTYT ECHO READS=(\d+) BYTES=(\d+) X=(\w*)", scr)
    d["s7"] = m.groups() if m else None
    CHECKS["s7_reader"] = w is not None and bool(m) and m.groups() == ("1", "4", "81828315") \
        and re.search(r"^abc\s*$", scr, re.M) is not None

    # S-8: escape conversion (A escape-i B) and escape-d (EOF)
    prompt(s, "a-p3")
    typed(s, "ttyr hex")
    wait_status(s, r"^INPUT$", "a-s8-input", 20)
    typed(s, f"A{ESC}iB")
    time.sleep(2)
    typed(s, f"{ESC}d")
    scr = wait_fs(s, r"TTYR HEX BYTES=\d+ .*X=\w*", "a-s8-done", 60) or ""
    m = re.search(r"TTYR HEX BYTES=(\d+) .*X=(\w*)", scr)
    d["s8"] = m.groups() if m else None
    CHECKS["s8_escape"] = bool(m) and m.groups() == ("4", "C105C215")

    # S-9 / F1: one affected write for the blocked writer (EINTR, or a short
    # count if part of the line was copied; human decision 2026-12-14)
    prompt(s, "a-p4")
    typed(s, "ttyt flood n=1000")
    w = wait_status(s, r"MORE", "a-s9-more", 30)
    d["s9_more"] = w is not None
    s.t.do("PA(1)")
    time.sleep(1)
    w2 = s.snap("a-s9-pa1")
    d["s9_status_after_pa1"] = status(w2)
    scr = wait_fs(s, r"TTYT FLOOD OK=\d+ ERR=\d+ E=\w+ SHORT=\d+", "a-s9-done", 300) or ""
    m = re.search(r"TTYT FLOOD OK=(\d+) ERR=(\d+) E=(\w+) SHORT=(\d+)", scr)
    d["s9"] = m.groups() if m else None
    # one interrupt, one write affected: EINTR before any byte, or a partial
    # count (POSIX write() interrupted after some bytes)
    CHECKS["s9_intr"] = d["s9_more"] and bool(m) and m.groups() in (("999", "1", "EINTR", "0"),
                                                                     ("999", "1", "0", "1"))
    CHECKS["h_s3"] = CHECKS["s9_intr"] and d["s9_status_after_pa1"].startswith("INTERRUPT")

    # F1: a second interrupt offers the end
    prompt(s, "a-p5", 120)
    typed(s, "ttyt flood n=3000")
    wait_status(s, r"MORE", "a-s9b-more", 30)
    s.t.do("PA(1)")
    time.sleep(1)
    s.t.do("PA(1)")
    q = wait_fs(s, r"end the foreground command \(pids \d+\)\?", "a-s9b-ask", 30, more=False, refresh=False)
    d["s9b_asked"] = q is not None
    typed(s, "y")
    scr = wait_fs(s, r"omvs: ended \d+ processes", "a-s9b-ended", 60, more=True) or ""
    d["s9b_ended"] = re.findall(r"omvs: ended (\d+) processes", scr)
    prompt(s, "a-p6")
    CHECKS["s9_end"] = d["s9b_asked"] and d["s9b_ended"][-1:] == ["1"] and rc_is(s, 130, "a-s9b-rc")

    # §3: typeahead, NOT ACCEPTED, discard at the end
    prompt(s, "a-p7")
    typed(s, "ttyt flood n=1000")
    wait_status(s, r"MORE", "a-s3-more", 30)
    typed(s, "zzz")
    time.sleep(1)
    a1 = status(s.snap("a-s3-first"))
    typed(s, "yyy")
    time.sleep(1)
    a2 = status(s.snap("a-s3-second"))
    erase_field(s)
    scr = wait_fs(s, r"input not read by the command was discarded", "a-s3-done", 300) or ""
    d["s3"] = {"after_first": a1, "after_second": a2}
    CHECKS["s3_typeahead"] = "NOT ACCEPTED" not in a1 and "NOT ACCEPTED" in a2 and bool(scr)

    # §4 keys
    prompt(s, "a-p8", 120)
    k = {}
    cmd(s, "echo first", r"^first\s*$", "a-k-first", 30)
    cmd(s, "echo second", r"^second\s*$", "a-k-second", 30)
    s.t.do("PF(12)")
    p = parts(look(s)) or ([], "", "", [])
    k["pf12"] = p[1]
    s.t.do("PF(12)")
    p = parts(look(s)) or ([], "", "", [])
    k["pf12_2"] = p[1]
    s.t.do("PF(11)")
    p = parts(look(s)) or ([], "", "", [])
    k["pf11"] = p[1]
    erase_field(s)
    s.t.do("PF(1)")
    k["pf1"] = wait_fs(s, r"omvs: HELP", "a-k-pf1", 20, more=False, refresh=False) is not None
    s.t.do("PF(6)")
    k["pf6"] = wait_fs(s, r"TSO: not provided", "a-k-pf6", 20, more=False, refresh=False) is not None
    s.t.do("PF(9)")
    k["pf9"] = wait_fs(s, r"not provided; one session", "a-k-pf9", 20, more=False, refresh=False) is not None
    s.t.do("PF(2)")
    k["pf2"] = wait_status(s, r"^SUBCOMMAND$", "a-k-pf2", 20) is not None
    s.t.do("PF(3)")
    k["pf3"] = wait_status(s, r"^INPUT$", "a-k-pf3", 20) is not None
    typed(s, "nopfshow", "PF(2)")
    time.sleep(2)
    k["nopfshow"] = not any("ESC=" in l for l in (parts(s.snap("a-k-nopf")) or ([], "", "", []))[3])
    typed(s, "pfshow", "PF(2)")
    time.sleep(2)
    k["pfshow"] = any("ESC=" in l for l in (parts(s.snap("a-k-pf")) or ([], "", "", []))[3])
    s.t.do("PF(4)")
    time.sleep(2)
    top = s.snap("a-k-top")             # the banner may have left a LINES scrollback
    k["pf4_top"] = not at_prompt(top) and "MORE" in status(top)
    s.t.do("PF(5)")
    time.sleep(2)
    k["pf5_bottom"] = at_prompt(s.snap("a-k-bottom"))
    s.t.do("PF(7)")
    time.sleep(2)
    k["pf7_back"] = not at_prompt(s.snap("a-k-back"))
    s.t.do("PF(8)")
    time.sleep(2)
    s.t.do("PF(5)")
    time.sleep(2)
    s.t.do("PF(10)")
    k["pf10"] = at_prompt(s.snap("a-k-pf10"))
    s.t.do("Clear()")
    k["clear"] = wait_fs(s, r"^===>", "a-k-clear", 20, more=False, refresh=False) is not None
    s.t.do("PA(2)")
    k["pa2"] = wait_fs(s, r"^===>", "a-k-pa2", 20, more=False, refresh=False) is not None
    s.t.do("PA(3)")
    k["pa3"] = wait_fs(s, r"^===>", "a-k-pa3", 20, more=False, refresh=False) is not None
    d["keys"] = k
    CHECKS["keys"] = (k["pf12"] == "echo second" and k["pf12_2"] == "echo first" and k["pf11"] == "echo second"
                      and all(k[x] for x in ("pf1", "pf6", "pf9", "pf2", "pf3", "nopfshow", "pfshow",
                                              "pf4_top", "pf5_bottom", "pf7_back", "pf10")))
    CHECKS["clear_pa2"] = k["clear"] and k["pa2"]

    # background, wait
    prompt(s, "a-p9")
    scr = cmd(s, "ttyt flood n=3 &", r"^\[\d+\]", "a-bg", 30) or ""
    m = re.search(r"^\[(\d+)\]", scr, re.M)
    scr2 = cmd(s, "wait", r"\[\d+\] exit status \d+", "a-bg-wait", 60) or ""
    CHECKS["bg"] = bool(m) and f"[{m.group(1)}] exit status 0" in scr2 and "FLOOD 3" in scr2 \
        and "TTYT FLOOD OK=3 ERR=0" in scr2
    d["bg_wlog"] = wlog(s, "a-bg-wlog", bool(scr2))

    # pipeline
    prompt(s, "a-p10")
    scr = cmd(s, "ttyt flood n=3 | ttyr echo n=3", r"TTYT ECHO READS=\d+", "a-pipe", 60) or ""
    scr = prompt(s, "a-pipe-prompt") or scr
    CHECKS["pipe"] = "TTYT FLOOD OK=3 ERR=0" in scr and re.search(r"TTYT ECHO READS=\d+ BYTES=\d+", scr) \
        is not None and re.search(r"^FLOOD 3\s*$", scr, re.M) is not None

    # S-16 / H-S11
    prompt(s, "a-p11")
    hs = {}
    n0 = len(HOLDS)
    scr = cmd(s, "ttyt mix", r"TTYT MIX DONE", "a-mix", 60) or ""
    scr = prompt(s, "a-mix-prompt") or scr
    hs["mix_screen"] = [l for l in (parts(scr) or [[]])[0] if re.search(r"P\d|W\d|MIX", l)]
    hs["w_lines_in_scrollback"] = all(re.search(rf"^W{i}\s*$", scr, re.M) for i in (1, 2, 3))
    hs["p_lines_in_scrollback"] = any(re.search(rf"^P{i}\s*$", scr, re.M) for i in (1, 2, 3))
    scr = cmd(s, "_tput HELLO-TPUT", r"OMVST TPUT RC=\d+", "a-tput", 30) or ""
    scr = prompt(s, "a-tput-prompt") or scr
    hs["tput_rc"] = re.findall(r"OMVST TPUT RC=(\d+)", scr)
    hs["holds"] = HOLDS[n0:]
    hs["redrawn"] = at_prompt(scr)
    d["h_s11"] = hs
    CHECKS["h_s11"] = hs["w_lines_in_scrollback"] and hs["redrawn"]

    # H-S6 (counts only)
    scr = cmd(s, "_fsstat", r"OMVST FS ON=", "a-fsstat2", 30) or ""
    m = re.search(r"OMVST FS ON=\d R=\d+ C=\d+ L=\d+ GEN=(\d+) P=(\d+) W=(\d+) D=(\d+)", scr)
    d["fsstat_end"] = m.groups() if m else None
    # (CPU: session h)

    # S-10
    prompt(s, "a-p12")
    r = leave_fs(s, "a-exit")
    CHECKS["s10_exit"] = r is not None and tso_time(s, "a-time")


def wlog(s, tag, ok):
    """The shell's silent fs_wait step log (_wlog), after a key if it stalled."""
    if not ok:
        s.snap(f"{tag}-stalled")
        s.t.do("PF(10)")
        time.sleep(3)
        s.snap(f"{tag}-pf10")
        if not at_prompt(s.snap(f"{tag}-pf10b")):
            s.t.do("Enter()")
            time.sleep(3)
    prompt(s, f"{tag}-p")
    scr = cmd(s, "_wlog", r"OMVST WL END", tag, 30) or ""
    return re.findall(r"OMVST WL (?!END)([^\n]*?)\s*$", scr, re.M)


def session_g(s, dsn):
    """H-S13: which consecutive full-screen writes reach the terminal."""
    d = DATA.setdefault("g", {})
    start_fs(s, dsn, "g-start")
    prompt(s, "g-prompt")
    for n, g in ((3, 0), (3, 300), (3, 1000)):
        typed(s, f"_drawtest {n} {g}")
        time.sleep(6)
        first = s.snap(f"g-draw-{g}")
        shown = re.findall(r"OMVST DRAW (\d) OF", first)
        rcs = re.findall(r"OMVST DRAWTEST N=\d G=\d+ RCS([ \d/]*)", first)
        s.t.do("PF(10)")
        after = wait_fs(s, r"OMVST DRAWTEST", f"g-draw-{g}-pf10", 20, more=False, refresh=False) or ""
        d[f"gap{g}"] = {"shown_before_key": shown, "report_before_key": bool(rcs),
                        "prompt_before_key": at_prompt(first),
                        "rcs": re.findall(r"OMVST DRAWTEST N=\d G=\d+ RCS([ \d/]*)", after)}
        prompt(s, f"g-p-{g}")
    typed(s, "wait")
    time.sleep(6)
    w = s.snap("g-wait-none")
    d["wait_none_prompt_before_key"] = at_prompt(w)
    d["wait_none_status"] = status(w)
    # `wait` right after a background child's last line: session a stayed
    # RUNNING for 60 s (run 20261214T133100Z-7747); the silent step log
    # (_wlog) shows where, without changing the timing as _wtrace did
    prompt(s, "g-p-bg")
    cmd(s, "ttyt flood n=3 &", r"TTYT FLOOD OK", "g-bg", 30)
    w = cmd(s, "wait", r"\[\d+\] exit status \d+", "g-bgwait", 20)
    d["bgwait"] = {"reaped_before_key": w is not None, "wlog": wlog(s, "g-bgwait-wlog", w is not None)}
    # R210-9: the recovery write after a burst keeps what the user is typing.
    # Its delay is 6 s here (_settle), so the driver can type before it.
    prompt(s, "g-p-settle")
    typed(s, "_settle 6000")
    time.sleep(2)
    prompt(s, "g-p-settle2")
    typed(s, "_drawtest 3 0")            # three writes at once: a burst
    time.sleep(1.5)
    erase_field(s)
    s.t.do(s3270_string("echo kept"))    # typed, Enter not pressed
    before = s.snap("g-settle-typed")
    time.sleep(9)
    after = s.snap("g-settle-after")
    pa = parts(after)
    d["settle"] = {"typed_before": (parts(before) or [None, None])[1], "field_after": pa[1] if pa else None,
                   "status_after": status(after)}
    s.t.do("Enter()")
    scr = wait_fs(s, r"^kept\s*$", "g-settle-enter", 20) or ""
    d["settle"]["ran"] = re.search(r"^kept\s*$", scr, re.M) is not None
    prompt(s, "g-p-settle3")
    scr = cmd(s, "_fsstat", r"OMVST FS ON=", "g-settle-stat", 20) or ""
    m = re.findall(r"OMVST FS ON=\d .* S=(\d+)", scr)
    d["settle"]["settles"] = int(m[-1]) if m else None
    prompt(s, "g-p-settle4")
    typed(s, "_settle 500")
    time.sleep(2)
    CHECKS["r9_settle"] = (d["settle"]["field_after"] == "echo kept" and d["settle"]["ran"]
                           and (d["settle"]["settles"] or 0) >= 1)
    leave_fs(s, "g-exit")


def session_b(s, dsn):
    start_fs(s, dsn, "b-start")
    prompt(s, "b-prompt")
    typed(s, "quit", "PF(2)")
    r = s.wait(READY, "b-ready", 60, fail=False)
    CHECKS["s11_quit"] = r is not None and tso_time(s, "b-time")


def session_c(s, dsn):
    d = DATA.setdefault("c", {})
    ok = True
    for k, step, word in ((0, "E1", "GTTERM"), (9, "E2", "no storage"), (1, "E3", "STFSMODE"),
                          (2, "E4", "STTMPMD"), (4, "E5", "TPUT FULLSCR")):
        s.send(f"CALL '{dsn}(OMVST)' '_FSFAIL({k})'", clear=True)
        scr = s.wait(PROMPT, f"c-{step}", 60, fail=False) or ""
        msg = re.search(r"omvs: full screen (?:not available|ended)[^\n]*", scr)
        s.send("exit")
        r = s.wait(READY, f"c-{step}-exit", 60, fail=False)
        t = tso_time(s, f"c-{step}-time")
        d[step] = {"msg": msg.group(0) if msg else None, "ready": r is not None, "time": t}
        ok = ok and bool(msg) and word in msg.group(0) and r is not None and t
    CHECKS["s12_entry"] = ok
    scr = og.call(s, dsn, "OMVST", "c-linemode", PROMPT, parm="LINEMODE") or ""
    s.send("exit")
    r = s.wait(READY, "c-linemode-exit", 60, fail=False)
    CHECKS["linemode"] = "===>" not in scr and r is not None


def session_d(s, dsn):
    start_fs(s, dsn, "d-start")
    prompt(s, "d-prompt")
    typed(s, "_abend")
    scr = s.wait(r"omvs: recovered from ABEND[\s\S]*READY", "d-ready", 90, fail=False) or ""
    DATA["s13"] = re.findall(r"omvs: recovered from ABEND[^\n]*", scr)
    CHECKS["s13_abend"] = bool(scr) and "U3901" in scr and tso_time(s, "d-time")


def session_e(s, dsn):
    d = DATA.setdefault("e", {})
    ok = True
    for k, want in ((3, "rc=99/0/0"), (2, "rc=0/0/99"), (1, "rc=0/99/0")):
        start_fs(s, dsn, f"e-{k}-start")
        prompt(s, f"e-{k}-prompt")
        cmd(s, f"_fsfail {k}", r"OMVST FSFAIL", f"e-{k}-armed", 30)
        typed(s, "exit")
        scr = s.wait(r"not fully restored[\s\S]*READY", f"e-{k}-ready", 60, fail=False) or ""
        m = re.search(r"STLINENO/STFSMODE/STTMPMD (rc=\d+/\d+/\d+)", scr)
        d[str(k)] = m.group(1) if m else None
        ok = ok and bool(m) and m.group(1) == want
        s.t.do("Clear()")
        time.sleep(2)
    CHECKS["s14_leave"] = ok
    CHECKS["s14_tso_after"] = tso_time(s, "e-time")


H6_SECS = 300                                     # each H-S6 window
H6_BOUND = 0.02                                   # design §3: under 2 %


def tso_cpu(s, label):
    """(CPU seconds, service units) from TSO TIME, or None."""
    s.send("TIME", clear=True)
    scr = s.wait(r"TIME-\d\d:\d\d:\d\d[^\n]*\n[\s\S]*READY", label, 60, fail=False) or ""
    m = re.findall(r"CPU-(\d\d):(\d\d):(\d\d) SERVICE-(\d+)", scr)
    if not m:
        return None
    h, mi, se, su = (int(x) for x in m[-1])
    return h * 3600 + mi * 60 + se, su


def session_h(s, dsn):
    """H-S6 (R210-12): the CPU cost of the 100 ms polling loop. Baseline: the
    shell idle at its prompt (TGET WAIT) for H6_SECS; then a reader waiting
    (ttyr hex: INPUT, TGET NOWAIT + usleep every 100 ms) for H6_SECS."""
    d = DATA.setdefault("h", {})
    a = tso_cpu(s, "h-time-a")
    start_fs(s, dsn, "h-start1")
    prompt(s, "h-p1")
    time.sleep(H6_SECS)
    prompt(s, "h-p1b")
    leave_fs(s, "h-exit1")
    b = tso_cpu(s, "h-time-b")
    start_fs(s, dsn, "h-start2")
    prompt(s, "h-p2")
    typed(s, "ttyr hex")
    wait_status(s, r"^INPUT$", "h-input", 20)
    t0 = time.time()
    time.sleep(H6_SECS)
    typed(s, f"{ESC}d")
    wait_fs(s, r"TTYR HEX BYTES=\d+", "h-eof", 60)
    t1 = time.time()
    scr = cmd(s, "_fsstat", r"OMVST FS ON=", "h-fsstat", 30) or ""
    m = re.search(r"OMVST FS ON=\d .* P=(\d+) W=(\d+) D=(\d+) S=(\d+)", scr)
    prompt(s, "h-p2b")
    leave_fs(s, "h-exit2")
    c = tso_cpu(s, "h-time-c")
    d.update({"cpu_su": [a, b, c], "poll_secs": round(t1 - t0, 1), "fsstat": m.groups() if m else None})
    if a and b and c:
        base, poll = b[0] - a[0], c[0] - b[0]
        d["cpu_idle_s"], d["cpu_poll_s"] = base, poll
        d["su_idle"], d["su_poll"] = b[1] - a[1], c[1] - b[1]
        d["poll_cost_s"] = poll - base
        d["poll_cost_pct"] = round(100.0 * (poll - base) / (t1 - t0), 2)
        CHECKS["h_s6"] = (poll - base) <= H6_BOUND * (t1 - t0)
        CHECKS["h_s6_pct"] = d["poll_cost_pct"]
    else:
        CHECKS["h_s6"] = None                   # not measured: the run fails (R210-13)


def session_f(s, dsn):
    start_fs(s, dsn, "f-start")
    prompt(s, "f-prompt")
    typed(s, "_fsabendx")
    time.sleep(10)
    first = s.snap("f-after-abend")
    for key in ("Enter()", "Clear()", "Enter()"):
        if re.search(READY, look(s), re.M):
            break
        s.t.do(key)
        time.sleep(3)
    DATA["s15"] = {"first_screen_lines": [l for l in first.split("\n") if l.strip()][:12]}
    CHECKS["h_s10"] = tso_time(s, "f-time")


SESSIONS = (("g", session_g), ("a", session_a), ("b", session_b), ("c", session_c), ("d", session_d), ("e", session_e),
            ("f", session_f), ("h", session_h))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000", help="RECEIVE VOLUME()")
    a.add_argument("--sessions", default="gabcdefh", help="which sessions to run (g: H-S13 draw tests and the R210-9 recovery write)")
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
        CHECKS["deploy"] = good and {"OMVST", "TTYT", "TTYR"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            mark0 = len(h.console)
            for tag, fn in SESSIONS:
                if tag not in args.sessions:
                    continue
                s = og.Tso(tso, ev, tag, secrets)
                s.herc = h
                t1 = time.time()
                try:
                    s.logon(au, ap)
                    fn(s, dsn)
                except Exception as e:  # noqa: BLE001
                    DATA[f"session_{tag}_error"] = str(e)[:300]
                    print(f"session {tag}: ERROR {e}", file=sys.stderr)
                finally:
                    try:
                        if parts(s.t.screen()):          # still in the full-screen shell
                            typed(s, "exit")
                            s.wait(READY, f"{tag}-cleanup-exit", 60, fail=False)
                    except Exception:  # noqa: BLE001
                        pass
                    s.logoff()
                    (ev / f"{tag}-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
                    DATA.setdefault("session_seconds", {})[tag] = round(time.time() - t1)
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
        wanted, failed = judge(CHECKS, args.sessions)
        ok = not failed
        result.update(checks=CHECKS, data=DATA, failed=failed, ok=ok, screen_holds=HOLDS,
                      measured={k: CHECKS.get(k) for k in MEASURED}, sessions=args.sessions,
                      required_count=len(wanted), passed_count=len(wanted) - len(failed), hercules_rc=rc,
                      shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1, ensure_ascii=False), secrets)
                                        + "\n", encoding="utf-8")
        for k in wanted:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        for k in MEASURED:
            print(f"MEASURED {k} ({MEASURED[k]}): {CHECKS.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(DATA, ensure_ascii=False), secrets)}")
        print(f"fs: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


# which session each required check belongs to (a run of some sessions only
# checks those); every required check is listed, "" for the run itself
# (R210-13: no default owner, so a new check cannot go unenforced)
_OWNER = {"deploy": "", "shutdown_clean": "",
          "s1_layout": "a", "s1_fsstat": "a", "cmd": "a", "s7_reader": "a", "s8_escape": "a",
          "s9_intr": "a", "s9_end": "a", "s3_typeahead": "a", "keys": "a", "clear_pa2": "a", "bg": "a",
          "pipe": "a", "s10_exit": "a", "s11_quit": "b", "s12_entry": "c", "linemode": "c",
          "s13_abend": "d", "s14_leave": "e", "r9_settle": "g", "h_s6": "h"}


def judge(checks, sessions):
    """(wanted, failed): the required checks of the sessions run, and those
    of them not True (missing, False or None)."""
    missing = [k for k in REQUIRED if k not in _OWNER]
    if missing:
        raise KeyError(f"required checks with no owning session: {missing}")
    wanted = [k for k in REQUIRED if _OWNER[k] == "" or _OWNER[k] in sessions]
    return wanted, [k for k in wanted if checks.get(k) is not True]


if __name__ == "__main__":
    main()
