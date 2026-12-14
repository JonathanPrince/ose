"""OSE-209 guest tests for foreground pipelines in the native shell
(single-user lab only).

Runs inside the pinned tools image (tests/guest/pipe/run.sh starts it through
guest_run) in the MVSCE/ directory of a leased, disposable DASD volume. One
IPL; reuses the OSE-101 driver's TSO helpers (tests/guest/omvs/omvs_guest.py),
the OSE-204 driver's screen and status helpers (tests/guest/ipc/ipc_guest.py)
and the OSE-208 driver's terminal helpers (tests/guest/tty/tty_guest.py).
Design: docs/research/2026-12-13-foreground-pipelines-design.md §12.

  deploy    OSELOAD.xmit -> <admin>.OSE.LOAD (OMVST, PIPEW, PIPER, PIPEC1-3,
            PROCT, TTYT, TTYR, HELLO among them)
  session J TSO, CALL OMVST, foreground jobs typed at the prompt:
            F-2   pipew | piper: 64 KiB, sha256 equal at both ends, status 0
            F-5   pipew | pipec1 | pipec2 | pipec3 | piper (5 stages, 4
                  pipes; H-F1): every sha256 equal, status 0
            F-P   refused before any spawn: a duplicate module, 6 stages, a
                  built-in (and exit) in a pipeline, a background pipeline,
                  an `&` inside a line, an empty stage, an unknown command;
                  no pipe made, no child
            F-R   a refused stage: on the left (module already running in
                  the background), in the middle (E2BIG), and the last
                  (nothing started); cooperative started stages end with
                  EOF within T_end; stages to the left are not started
            F-E   (R209-2) a refused left stage while the started right
                  stage does not read (piper r sleep=600): after T_end the
                  shell ends only that stage (ose_endset), status 126; a
                  background child running at the same time is neither
                  ended nor reaped (_pstatus, then wait $!)
            F-A   an ABENDing first, middle and last stage with cooperative
                  peers: its message, EOF or EPIPE for the peers, status
                  134 only for the last
            F-B   a background child that ends during a foreground job is
                  not reported by the job; wait $! reaps it with its status
            F-I   attention during a pipe-only job (absorbed) and during a
                  job whose first stage reads the terminal (EINTR)
            F-S   (P1 a) a simple command is a one-stage job: ttyt echo
                  reads and writes the terminal through libose with no
                  _fg; a module already loaded is refused through the
                  spawn path; JSCBAUTH clear inside a command
            F-T   (H-F2) spawn and wait time of a one-stage job (_job)
            after every case: no child, no live pipe, no pipe bytes
            (_pstatus); the free private area (OSEJSCB TOTALK) back to its
            level apart from the documented residue of abnormal or forced
            ends
  shutdown  clean

Every check is in REQUIRED with the design item it settles; MEASURED lists
values reported, not required. Credentials come from the environment and
are redacted from every saved file. Exit 0 only if every required check
passed and the shutdown was clean.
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
tg = _load("tty_guest", ROOT / "tests" / "guest" / "tty" / "tty_guest.py")
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT = og.READY, og.PROMPT

N = 65536
EPIPE, EACCES = 32, 13                  # libc370 errno.h
# Residue allowed per case as (TOTALK, FREEK) KiB lost, each figure against
# its own metric (R209-4): total free and the largest free block, on which
# the 512 KiB spawn floor depends. Two policies (R209-5):
# - a forced end (F-E, S13E): 280 total (EXP-004 / budget §2) and 480
#   largest block (budget §2/§3, one forced end, human decision 2026-12-13),
#   488 since OSE-210 (human decision 2026-12-14: the larger shell module
#   left 488 in case fe in runs 20261214T150744Z-14208 and
#   20261214T160904Z-15195, total free unchanged at 264);
# - a caught ABEND (F-A, try() returns into the shell): 0 and 0, as every
#   caught ABEND measured (budget §2), so fragmentation there is a failure.
FORCED_RESIDUE = (ig.RESIDUE_MAX_K, 488)
CAUGHT_RESIDUE = (0, 0)
T_END_TICKS = 50                        # omvs.c: 50 x 100 ms
LONG = "x" * 110                        # a word longer than PR_PARM_MAX (E2BIG)

REQUIRED = {
    "deploy": "setup",
    "j_baseline": "setup: no children, no pipes",
    "f2_sha": "F-2: pipew | piper moves 64 KiB intact (sha256 at both ends and of the pattern)",
    "f2_status": "F-2: status 0, two stages, no message",
    "f5_sha": "F-5 (H-F1): the 5-stage job moves 64 KiB intact through every stage",
    "f5_status": "F-5: status 0, five stages started",
    "fp_refused": "F-P: duplicate module, 6 stages, built-in, exit, background pipeline, & in a line, "
                  "empty stage, unknown command: each refused with its message and status",
    "fp_nothing_started": "F-P: no pipe made and no child after the refusals",
    "fr_left": "F-R: left stage refused (module running in the background): the started stages read "
               "EOF and end within T_end; the job's status is the last stage's",
    "fr_middle": "F-R: middle stage refused (E2BIG): the started last stage reads EOF; the first is "
                 "not started",
    "fr_last": "F-R: last stage refused: nothing started, status 126, no pipe left",
    "fe_ended": "F-E (R209-2): after T_end the shell ends only the started stage (ose_endset), "
                "status 126",
    "fe_background_kept": "F-E: the background child is neither ended nor reaped by the job; "
                          "wait $! reaps it with its status",
    "fa_first": "F-A: the first stage ABENDs; its message; the reader EOF after the published bytes; "
                "status 0",
    "fa_middle": "F-A: a middle stage ABENDs; the writer EPIPE, the reader EOF; status 0",
    "fa_last": "F-A: the last stage ABENDs; the writer EPIPE; status 134",
    "fb_background": "F-B: a background child ending during a job is not reported by it; wait $! reaps it",
    "fi_pipe_only": "F-I: attention during a pipe-only job is absorbed; the job runs to its end (status 0, "
                    "the writer waited, no byte left in the freed pipe); the shell takes the next command",
    "fi_terminal_reader": "F-I: attention during a job whose first stage reads the terminal: that "
                          "read EINTR, the job ends, the shell takes the next command",
    "fs_terminal": "F-S (P1 a): a simple command is a one-stage job with fds 0-1 the terminal",
    "fs_loaded_refused": "F-S: a module already loaded is refused through the spawn path",
    "fs_jscb_clear": "F-S: JSCBAUTH is clear inside a typed command",
    "no_pipe_left": "acceptance 3: after every case no child, no live pipe, no pipe bytes",
    "storage": ("acceptance 3: free private area back to its level, apart from the documented residue "
                "(total free and largest block, each against its own bound)"),
    "reap_posts_clean": "no reap POST ABENDed in the session (RPA=0)",
    "j_jscb_clear": "design §10: JSCBAUTH clear at READY after the session",
    "shutdown_clean": "OSE-003",
}
MEASURED = {
    "fr_tend_ticks": "§8 Not settled: 100 ms ticks the cooperative started stages took to end (T_end 50)",
    "ft_one_stage": "H-F2: spawn and wait microseconds of a one-stage job (hello)",
    "fe_residue": "F-E: TOTALK and FREEK lost by the forced end",
    "throughput_5": "F-5: wait microseconds of the 5-stage job",
    "fi_lines_after_attention": ("F-I: the stages' TPUT lines written after the attention, before the shell's "
                                 "next TGET, are shown (lost in run 20261213T161935Z-38034, shown in 20261213T163729Z-38248)"),
}

CHECKS, DATA = {}, {}
JOB = re.compile(r"OMVST JOB N=(\d+) REF=(-?\d+) END=(\d+) T=(\d+) ST=(\d+) SP=(\d+) WT=(\d+) PIDS((?: -?\d+)*)")


def job(s, line, label, endpat, timeout=240):
    """line at the prompt; the text from the mark to the shell's next
    prompt after endpat (every "***" page kept). The shell prompts only
    after every stage of the job is reaped and its messages are shown, so
    endpat need only be a line that comes before that prompt."""
    return ig.run(s, line, label, rf"(?:{endpat})[\s\S]*^\s*\$\s*$", timeout)


def jobinfo(s, label):
    scr = ig.run(s, "_job", label, JOB.pattern)
    m = JOB.findall(scr)
    if not m:
        DATA[label] = None
        return None
    n, ref, end, t, st, sp, wt, pids = m[-1]
    d = {"n": int(n), "ref": int(ref), "ended": int(end), "ticks": int(t), "status": int(st),
         "sp_us": int(sp), "wt_us": int(wt), "pids": [int(x) for x in pids.split()]}
    DATA[label] = d
    return d


def rc(s, label):
    scr = ig.run(s, "_rc", label, r"OMVST RC=-?\d+")
    v = tg.field(scr, r"OMVST RC=(-?\d+)")
    return int(v) if v is not None else None


def shas(text):
    """{tag: sha} of every "<TAG> SHA=" line."""
    return {t: h for t, h in re.findall(r"(PIPEW|PIPER|PIPEC\d) SHA=([0-9a-f]{64})", text)}


def num(text, pattern):
    v = tg.field(text, pattern)
    return int(v) if v is not None else None


def messages(text):
    return [l.strip() for l in text.split("\n") if l.strip().startswith("omvs: ")]


def after_case(s, label, before, allow=(0, 0)):
    """No child, no live pipe, no pipe bytes; at most allow = (TOTALK, FREEK)
    KiB lost, total free and largest block each against its own bound."""
    p = ig.pstatus(s, label + "_ps")
    k = ig.freek(s, label + "_freek")
    clean = p is not None and p["children"] == 0 and p["pipes"] == 0 and p["bytes"] == 0
    DATA.setdefault("no_pipe_left", {})[label] = clean
    DATA.setdefault("pstatus", {})[label] = p
    if before and k:
        total, largest = before[1] - k[1], before[0] - k[0]
        DATA.setdefault("totalk_loss", {})[label] = total
        DATA.setdefault("freek_loss", {})[label] = largest
        DATA.setdefault("storage_ok", {})[label] = total <= allow[0] and largest <= allow[1]
    else:
        DATA.setdefault("storage_ok", {})[label] = False
    return k or before


def spawn_bg(s, line, label):
    text = ig.run(s, f"{line} &", label, r"^\s*\[\d+\]\s*$|not started: [^\n]*", 45)
    m = re.findall(r"^\s*\[(\d+)\]\s*$", text, re.M)
    DATA[label] = int(m[-1]) if m else tg.field(text, r"not started: ([^\n]*)")
    return int(m[-1]) if m else None


def wait_bg(s, pid, label, timeout=120):
    t = ig.run(s, "wait $!", label, rf"\[{pid}\] (?:exit status|ended by|not run)[^\n]*", timeout)
    return ig.statuses(t).get(pid), t


# ---- the cases

def case_f2(s, base):
    text = job(s, f"pipew w n={N} seed=21 | piper r", "f2", r"PIPER R (?:EOF|ERR)[^\n]*")
    j = jobinfo(s, "f2_job")
    h = shas(text)
    want = ig.pattern_sha(21, N)
    DATA["f2"] = {"sha": h, "eof": num(text, r"PIPER R EOF BYTES=(\d+)"), "msgs": messages(text)}
    CHECKS["f2_sha"] = h.get("PIPEW") == want and h.get("PIPER") == want and DATA["f2"]["eof"] == N
    CHECKS["f2_status"] = (j is not None and j["n"] == 2 and j["ref"] == -1 and j["status"] == 0
                           and all(p > 0 for p in j["pids"]) and not DATA["f2"]["msgs"])
    return after_case(s, "f2", base)


def case_f5(s, base):
    line = (f"pipew w n={N} seed=22 | pipec1 c id=1 | pipec2 c id=2 | pipec3 c id=3 | piper r")
    text = job(s, line, "f5", r"PIPER R (?:EOF|ERR)[^\n]*", 300)
    j = jobinfo(s, "f5_job")
    h = shas(text)
    want = ig.pattern_sha(22, N)
    eofs = re.findall(r"PIPEC(\d) C EOF BYTES=(\d+)", text)
    DATA["f5"] = {"sha": h, "copiers": eofs, "eof": num(text, r"PIPER R EOF BYTES=(\d+)"),
                  "msgs": messages(text)}
    CHECKS["f5_sha"] = (len(h) == 5 and all(v == want for v in h.values())
                        and sorted(eofs) == [("1", str(N)), ("2", str(N)), ("3", str(N))]
                        and DATA["f5"]["eof"] == N)
    CHECKS["f5_status"] = (j is not None and j["n"] == 5 and j["ref"] == -1 and j["status"] == 0
                           and len(j["pids"]) == 5 and all(p > 0 for p in j["pids"]) and not DATA["f5"]["msgs"])
    CHECKS["throughput_5"] = j["wt_us"] if j else None
    return after_case(s, "f5", base)


FP_CASES = [
    # the screen is 80 columns: match only what fits on the message's first line
    ("pipew w | pipew w", r"pipew: one module cannot run twice at the same time", 126),
    ("pipew w | pipec1 c | pipec2 c | pipec3 c | piper r | hello", r"a pipeline has at most 5 commands", 2),
    ("pipew w | cd /", r"cd: a built-in cannot run in a pipeline", 2),
    ("exit | piper r", r"exit: a built-in cannot run in a pipeline", 2),
    ("pipew w | piper r &", r"background pipelines are not supported", 2),
    ("echo a&b", r"syntax error: & only at the end of a command", 2),
    ("pipew w || piper r", r"syntax error: a command of the pipeline is empty", 2),
    ("pipew w |", r"syntax error: a command of the pipeline is empty", 2),
    ("nosuch | piper r", r"nosuch: command not found", 127),
]


def case_fp(s, base):
    p0 = ig.pstatus(s, "fp_ps0")
    got = []
    for i, (line, msg, want) in enumerate(FP_CASES):
        text = job(s, line, f"fp{i}", msg, 60)
        r = rc(s, f"fp{i}_rc")
        ok = re.search(msg, text) is not None and r == want
        got.append({"line": line, "rc": r, "ok": ok, "msgs": messages(text)})
    DATA["fp"] = got
    p1 = ig.pstatus(s, "fp_ps1")
    CHECKS["fp_refused"] = all(g["ok"] for g in got)
    CHECKS["fp_nothing_started"] = (p0 is not None and p1 is not None and p1["made"] == p0["made"]
                                    and p1["children"] == 0 and p1["last_pid"] == p0["last_pid"])
    return after_case(s, "fp", base)


def case_fr(s, base):
    bg = spawn_bg(s, "piper r sleep=90", "fr_bg")     # outlives the three cases below
    # left refused: piper is running in the background
    text = job(s, "piper r | pipec1 c id=1 | pipec2 c id=2", "fr_left",
               r"PIPEC2 C (?:EOF|ERR)[^\n]*", 120)
    j = jobinfo(s, "fr_left_job")
    DATA["fr_left"] = {"msgs": messages(text), "c1": num(text, r"PIPEC1 C EOF BYTES=(\d+)"),
                       "c2": num(text, r"PIPEC2 C EOF BYTES=(\d+)")}
    CHECKS["fr_left"] = (j is not None and j["ref"] == 0 and j["ended"] == 0 and j["ticks"] < T_END_TICKS
                         and j["status"] == 0 and j["pids"][0] == 0 and j["pids"][1] > 0 and j["pids"][2] > 0
                         and any("piper: not started: process table full, or module already running" in m
                                 for m in DATA["fr_left"]["msgs"])
                         and DATA["fr_left"]["c1"] == 0 and DATA["fr_left"]["c2"] == 0)
    ticks = [j["ticks"]] if j else []
    # middle refused: more than 100 characters of words
    text = job(s, f"pipew w n=4096 seed=23 | pipec1 c id=1 {LONG} | pipec3 c id=3", "fr_mid",
               r"PIPEC3 C (?:EOF|ERR)[^\n]*", 120)
    j = jobinfo(s, "fr_mid_job")
    DATA["fr_mid"] = {"msgs": messages(text), "c3": num(text, r"PIPEC3 C EOF BYTES=(\d+)"),
                      "w_seen": "PIPEW" in text}
    CHECKS["fr_middle"] = (j is not None and j["ref"] == 1 and j["ended"] == 0 and j["status"] == 0
                           and j["pids"][0] == 0 and j["pids"][1] == 0 and j["pids"][2] > 0
                           and any("pipec1: not started: more than 49 words or 100 characters" in m
                                   for m in DATA["fr_mid"]["msgs"])
                           and DATA["fr_mid"]["c3"] == 0 and not DATA["fr_mid"]["w_seen"])
    if j:
        ticks.append(j["ticks"])
    p0 = ig.pstatus(s, "fr_last_ps0")
    # last refused: nothing is started
    text = job(s, "pipew w n=4096 | piper r", "fr_last", r"piper: not started[^\n]*", 60)
    j = jobinfo(s, "fr_last_job")
    p1 = ig.pstatus(s, "fr_last_ps1")
    CHECKS["fr_last"] = (j is not None and j["ref"] == 1 and j["status"] == 126 and j["pids"] == [0, 0]
                         and p0 is not None and p1 is not None and p1["pipes"] == 0
                         and p1["children"] == p0["children"] and p1["last_pid"] == p0["last_pid"]
                         and "PIPEW" not in text)
    CHECKS["fr_tend_ticks"] = ticks
    st, _ = wait_bg(s, bg, "fr_bg_wait", 180) if bg else (None, "")
    DATA["fr_bg_status"] = st
    CHECKS["fr_left"] = CHECKS["fr_left"] and st == "exit status 0"
    return after_case(s, "fr", base)


def case_fe(s, base):
    bg = spawn_bg(s, "proct 45 0 BG", "fe_bg")
    text = job(s, "proct 1 0 X | piper r sleep=600", "fe", r"omvs: ending the started commands[^\n]*", 120)
    j = jobinfo(s, "fe_job")
    p = ig.pstatus(s, "fe_ps_during")
    DATA["fe"] = {"msgs": messages(text)}
    ended_msg = any(re.search(r"ending the started commands of this pipeline \(pids \d+\)", m)
                    for m in DATA["fe"]["msgs"])
    CHECKS["fe_ended"] = (j is not None and j["ref"] == 0 and j["ended"] == 1 and j["ticks"] == T_END_TICKS
                          and j["status"] == 126 and j["pids"][0] == 0 and j["pids"][1] > 0 and ended_msg
                          and any("proct: not started" in m for m in DATA["fe"]["msgs"])
                          and p is not None and p["pipes"] == 0 and p["children"] == 1 and p["running"] == 1)
    st, wt = wait_bg(s, bg, "fe_bg_wait", 120) if bg else (None, "")
    DATA["fe_bg_status"] = st
    CHECKS["fe_background_kept"] = (bg is not None and st == "exit status 0" and "PROCT BG ARGC=" in wt
                                    and f"[{bg}]" not in text)
    k = after_case(s, "fe", base, FORCED_RESIDUE)
    CHECKS["fe_residue"] = {"totalk": DATA["totalk_loss"].get("fe"), "freek": DATA["freek_loss"].get("fe")}
    return k


def case_fa(s, base):
    text = job(s, f"pipew w n={N} seed=25 abend=20000 | piper r", "fa1", r"PIPER R (?:EOF|ERR)[^\n]*")
    j = jobinfo(s, "fa1_job")
    at = num(text, r"PIPEW W ABEND AT=(\d+)")
    eof = num(text, r"PIPER R EOF BYTES=(\d+)")
    DATA["fa1"] = {"at": at, "eof": eof, "msgs": messages(text)}
    CHECKS["fa_first"] = (j is not None and j["status"] == 0 and at is not None and eof == at
                          and shas(text).get("PIPER") == ig.pattern_sha(25, at)
                          and "omvs: pipew: ended by ABEND U0204" in DATA["fa1"]["msgs"])
    base = after_case(s, "fa1", base, CAUGHT_RESIDUE)
    # the prompt after the end pattern comes only once every stage is reaped
    text = job(s, f"pipew w n={N} seed=26 | pipec1 c id=1 abend=8100 | piper r", "fa2",
               r"PIPEC1 C ABEND AT=\d+")
    j = jobinfo(s, "fa2_job")
    at = num(text, r"PIPEC1 C ABEND AT=(\d+)")
    werr = tg.field(text, r"PIPEW W ERR=(\d+) AT=(\d+)")
    eof = num(text, r"PIPER R EOF BYTES=(\d+)")
    DATA["fa2"] = {"at": at, "werr": werr, "eof": eof, "msgs": messages(text)}
    CHECKS["fa_middle"] = (j is not None and j["status"] == 0 and at is not None and eof == at
                           and werr is not None and int(werr[0]) == EPIPE
                           and "omvs: pipec1: ended by ABEND U0204" in DATA["fa2"]["msgs"]
                           and "omvs: pipew: exit status 2" in DATA["fa2"]["msgs"]
                           and DATA["fa2"]["msgs"].index("omvs: pipew: exit status 2")
                           < DATA["fa2"]["msgs"].index("omvs: pipec1: ended by ABEND U0204"))
    base = after_case(s, "fa2", base, CAUGHT_RESIDUE)
    text = job(s, f"pipew w n={N} seed=27 | piper r abend=4096", "fa3", r"PIPEW W (?:ERR|DONE)[^\n]*")
    j = jobinfo(s, "fa3_job")
    werr = tg.field(text, r"PIPEW W ERR=(\d+) AT=(\d+)")
    DATA["fa3"] = {"werr": werr, "msgs": messages(text)}
    CHECKS["fa_last"] = (j is not None and j["status"] == 134 and werr is not None and int(werr[0]) == EPIPE
                         and "omvs: piper: ended by ABEND U0204" in DATA["fa3"]["msgs"])
    return after_case(s, "fa3", base, CAUGHT_RESIDUE)


def case_fb(s, base):
    bg = spawn_bg(s, "proct 4 7 B", "fb_bg")
    text = job(s, f"pipew w n={N} seed=28 | piper r sleep=10", "fb", r"PIPER R (?:EOF|ERR)[^\n]*")
    j = jobinfo(s, "fb_job")
    p = ig.pstatus(s, "fb_ps")
    st, wt = wait_bg(s, bg, "fb_wait") if bg else (None, "")
    DATA["fb"] = {"status_bg": st, "job_reported_bg": bg is not None and f"[{bg}]" in text,
                  "proct_ran": "PROCT B ARGC=" in text + wt}
    CHECKS["fb_background"] = (bg is not None and j is not None and j["status"] == 0
                               and not DATA["fb"]["job_reported_bg"] and DATA["fb"]["proct_ran"]
                               and p is not None and p["children"] == 1 and p["running"] == 0
                               and st == "exit status 7")
    return after_case(s, "fb", base)


def case_fi(s, base):
    # (a) a pipe-only job: attention absorbed while the shell waits
    tag = ig.mark(s, "fi1-m")
    s.send(f"pipew w n={N} seed=29 | piper r sleep=8")
    time.sleep(4)
    s.t.do("PA(1)")
    text = tg._nwait(s, r"PIPER R (?:EOF|ERR)[^\n]*", "fi1", 120) or ""
    text = ig.after(text, tag)
    alive = tg.drain_to_prompt(s, "fi1_after") or tg.drain_to_prompt(s, "fi1_after2")
    j = jobinfo(s, "fi1_job")
    h = shas(text)
    DATA["fi1"] = {"sha": h, "alive": alive}
    # Judged by what the shell sees, not by the stages' report lines: in run
    # 20261213T161935Z-38034 no TPUT line written by the stages after the
    # attention reached the screen (TSO; cf. OSE-208 finding 4, H-T3); in
    # run 20261213T163729Z-38248 they all did, so it varies between runs
    CHECKS["fi_lines_after_attention"] = h.get("PIPER") == ig.pattern_sha(29, N) == h.get("PIPEW")
    base = after_case(s, "fi1", base)
    p = DATA["pstatus"].get("fi1")
    CHECKS["fi_pipe_only"] = (alive and j is not None and j["status"] == 0 and j["n"] == 2 and j["ref"] == -1
                              and j["wt_us"] >= 7_000_000 and p is not None and p["left"] == 0 and p["lww"] > 0
                              and p["made"] == p["freed"])
    # (b) the first stage reads the terminal
    tag = ig.mark(s, "fi2-m")
    s.send("ttyt dump n=1 | ttyr hex")
    time.sleep(4)
    s.t.do("PA(1)")
    text = tg._nwait(s, r"TTYR HEX BYTES=\d+[^\n]*", "fi2", 60)
    if text is None:                    # the read did not end: give it a line
        DATA["fi2_typed"] = True
        tg.typed(s, "after-pa1")
        text = tg._nwait(s, r"TTYR HEX BYTES=\d+[^\n]*", "fi2b", 60) or ""
    text = ig.after(text, tag)
    alive = tg.drain_to_prompt(s, "fi2_after") or tg.drain_to_prompt(s, "fi2_after2")
    j = jobinfo(s, "fi2_job")
    d1 = tg.field(text, r"TTYT D1 N=(-?\d+) E=(\w+)")
    DATA["fi2"] = {"d1": d1, "alive": alive}
    CHECKS["fi_terminal_reader"] = (alive and d1 is not None and d1[0] == "-1" and d1[1] == "EINTR"
                                    and j is not None and j["n"] == 2 and j["status"] == 0)
    return after_case(s, "fi2", base)


def case_fs(s, base):
    lines = ["hello", "world"]
    want = "".join(tg.ebc(x) + tg.NL for x in lines)
    tag = ig.mark(s, "fs1-m")
    s.send("ttyt echo n=2")
    time.sleep(4)
    for x in lines:
        tg.typed(s, x)
        time.sleep(2)
    text = tg._nwait(s, r"TTYT ECHO READS=\d+ BYTES=\d+ X=\w*", "fs1", 60) or ""
    text = ig.after(text, tag)
    alive = tg.drain_to_prompt(s, "fs1_after")
    j = jobinfo(s, "fs1_job")
    got = tg.field(text, r"TTYT ECHO READS=(\d+) BYTES=(\d+) X=(\w*)")
    echoed = all(len(re.findall(rf"^\s*{x}\s*$", text, re.M)) >= 2 for x in lines)
    DATA["fs1"] = {"echo": got, "echoed": echoed}
    CHECKS["fs_terminal"] = (alive and got is not None and got[0] == "2" and got[2] == want and echoed
                             and j is not None and j["n"] == 1 and j["status"] == 0 and "OMVST FG" not in text)
    base = after_case(s, "fs1", base)
    ig.run(s, "_preload PIPEC3", "fs2_pre", r"OMVST PRELOAD PIPEC3 EPA=")
    text = job(s, "pipec3 c", "fs2", r"pipec3: not started[^\n]*", 60)
    r = rc(s, "fs2_rc")
    un = ig.run(s, "_unload PIPEC3", "fs2_unload", r"OMVST UNLOAD PIPEC3 RC=-?\d+")
    st = ig.run(s, "_status", "fs2_status", r"OMVST STATUS RUNS=")
    status = oc.last_status(st)
    DATA["fs2"] = {"msgs": messages(text), "rc": r, "status": status}
    CHECKS["fs_loaded_refused"] = ("omvs: pipec3: not started: a module of that name is already loaded"
                                   in DATA["fs2"]["msgs"] and r == 126 and "OMVST UNLOAD PIPEC3 RC=0" in un
                                   and status is not None and status["refused"] == EACCES)
    text = job(s, "osejscb", "fs3", r"OSEJSCB JSCBAUTH=\d[^\n]*", 60)
    bit = tg.field(text, r"OSEJSCB JSCBAUTH=(\d)")
    DATA["fs3"] = bit
    CHECKS["fs_jscb_clear"] = bit == "0"
    return after_case(s, "fs", base)


def case_ft(s):
    out = []
    for i in range(3):
        job(s, f"hello {i}", f"ft{i}", rf"OSE-004 HELLO RC={i}", 60)
        j = jobinfo(s, f"ft{i}_job")
        if j:
            out.append((j["sp_us"], j["wt_us"]))
    CHECKS["ft_one_stage"] = out


def session_j(s, dsn):
    og.call(s, dsn, "OMVST", "j-start", PROMPT)
    p = ig.pstatus(s, "j_pstatus_0")
    CHECKS["j_baseline"] = p is not None and p["children"] == 0 and p["pipes"] == 0
    base = ig.freek(s, "j_freek0")
    for fn in (case_f2, case_f5, case_fp, case_fr, case_fe, case_fa, case_fb, case_fi, case_fs):
        try:
            base = fn(s, base)
        except Exception as e:  # noqa: BLE001
            DATA[f"{fn.__name__}_error"] = str(e)[:300]
            print(f"{fn.__name__}: ERROR {e}", file=sys.stderr)
            tg.drain_to_prompt(s, f"{fn.__name__}_recover")
    try:
        case_ft(s)
    except Exception as e:  # noqa: BLE001
        DATA["case_ft_error"] = str(e)[:300]
    p = ig.pstatus(s, "j_pstatus_end")
    CHECKS["reap_posts_clean"] = p is not None and p["rpa"] == 0
    left = DATA.get("no_pipe_left", {})
    stor = DATA.get("storage_ok", {})
    CHECKS["no_pipe_left"] = len(left) >= 12 and all(left.values())
    CHECKS["storage"] = len(stor) >= 12 and all(stor.values())
    ig.clear_more(s)
    s.send("exit")
    s.wait(READY, "j-exit", 60, fail=False)
    pr = og.probe(s, dsn, "j-ready", fail=False)
    DATA["j_probe_ready"] = pr
    CHECKS["j_jscb_clear"] = pr is not None and pr[0] == 0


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
        CHECKS["deploy"] = good and {"OMVST", "PIPEW", "PIPER", "PIPEC1", "PIPEC2", "PIPEC3", "PROCT", "TTYT",
                                     "TTYR", "HELLO", "OSEJSCB"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            mark0 = len(h.console)
            s = og.Tso(tso, ev, "j", secrets)
            s.herc = h
            try:
                s.logon(au, ap)
                session_j(s, dsn)
            except Exception as e:  # noqa: BLE001
                DATA["session_j_error"] = str(e)
                print(f"session j: ERROR {e}", file=sys.stderr)
            finally:
                s.logoff()
                (ev / "j-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
            window = h.console[mark0:]
            DATA["console_abend_lines"] = [oc.redact(l, secrets) for l in window
                                           if re.search(r"ABEND|IEA995I|IEF450I|S806|CSV", l)]
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        print(f"ERROR {e}", file=sys.stderr)
    finally:
        rc_h = h.stop()
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        CHECKS["shutdown_clean"] = not (h.quit_fallback or rc_h != 0 or h.exited_early or missing)
        failed = [k for k in REQUIRED if CHECKS.get(k) is not True]
        ok = not failed
        result.update(checks=CHECKS, data=DATA, failed=failed, ok=ok,
                      measured={k: CHECKS.get(k) for k in MEASURED},
                      required_count=len(REQUIRED), passed_count=len(REQUIRED) - len(failed), hercules_rc=rc_h,
                      shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k in REQUIRED:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        for k in MEASURED:
            print(f"MEASURED {k} ({MEASURED[k]}): {CHECKS.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(DATA), secrets)}")
        print(f"pipe: ok={ok} hercules rc={rc_h} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
