"""OSE-211 guest tests for the stream utilities cat, wc and head (single-user
lab only).

Runs inside the pinned tools image (tests/guest/utils/run.sh starts it through
guest_run) in the MVSCE/ directory of a leased, disposable DASD volume. One
IPL; reuses the OSE-101/204/208/209/210 drivers' helpers. Design note
docs/research/2026-12-14-stream-only-utilities-design.md §8.2.

  deploy    OSELOAD.xmit -> <admin>.OSE.LOAD (OMVST, CAT, WC, HEAD, PIPEW,
            PIPER, PIPEC1 among them)
  session F CALL OMVST (full screen):
            fu1   cat: a typed line, then escape d: shown, status 0
            fu2   pipew 64 KiB | wc -c: 65536
            fui1  cat waiting for a terminal line, PA1: status 130
            fui2  pipew 64 KiB | cat with fd 1 held by MORE..., PA1: one
                  affected write, cat 130 (F1)
  session L CALL OMVST 'LINEMODE':
            U-1   cat (two typed lines, then cent-d), wc (counts), head -n 2
                  (ends after two lines without cent-d)
            U-2   pipew | wc -c = 65536; pipew | wc -l = the X'15' count of
                  the pattern; pipew | cat | piper: sha256 equal
            U-5   pipew | cat | head -n 1000000 | pipec1 | wc -c: 65536,
                  pipec1's sha256 equal
            U-P   pipew | cat | head -n 1 | piper: piper gets line 1; cat
                  ends 141 with no fd 2 line and no "exit status 141" (U3b)
            U-I   cat waiting for a terminal line, PA1: status 130
            U-B   the U2 rule: cat FILE and cat -u FILE (built-in, U2b), cat -
                  (terminal), cat ./- (the file "-"), /bin/cat x (status 1),
                  cat FILE | wc (refused, 2), cat | cat (126), head -n 0 and
                  wc -q (usage, 2)
            U-M   after TSO DELETE of member HEAD: head is refused before LOAD
                  ("module not in the OSE library"); the shell goes on
            after every case: no child, no live pipe, no pipe bytes; free
            private area back to its level (total and largest block)
  shutdown  clean

Every check is in REQUIRED; MEASURED lists values recorded, not required.
Credentials come from the environment and are redacted from every saved
file. Exit 0 only if every required check passed and the shutdown was clean.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import threading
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
fg = _load("fs_guest", ROOT / "tests" / "guest" / "tty" / "fs_guest.py")
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT = og.READY, og.PROMPT
CENT = tg.CENT

N = 65536
D = "/tmp/u211"                          # the U-B directory

REQUIRED = {
    "deploy": "setup: OMVST, CAT, WC, HEAD, PIPEW, PIPER, PIPEC1, TTYT in the load library",
    "c_ufsd_up": "setup: S UFSD reached UFSD001I READY (U-B needs /tmp; run 20261215T091359Z-52224 had it down)",
    "f_cat": "§8.2 U-1 (full screen): cat copies a typed line; escape d is EOF; status 0",
    "f_wc_pipe": "§8.2 U-2 (full screen): pipew 64 KiB | wc -c prints 65536",
    "f_intr_read": "§8.2 U-I (full screen): PA1 while cat waits for a line: status 130",
    "f_intr_write": "§8.2 U-I (full screen): PA1 while cat's writes are held by MORE...: cat 130",
    "l_baseline": "setup: no children, no pipes",
    "u1_cat": "U-1: cat: two typed lines shown back, cent-d ends it, status 0",
    "u1_wc": "U-1: wc: 'a b' and 'c' then cent-d: 2 3 6",
    "u1_head": "U-1: head -n 2 ends after two typed lines without cent-d, status 0",
    "u2_wc_c": "U-2: pipew 64 KiB | wc -c: 65536, status 0",
    "u2_wc_l": "U-2: pipew 64 KiB | wc -l: the X'15' count of the pattern",
    "u2_cat": "U-2: pipew | cat | piper: sha256 equal at both ends and to the pattern; every stage 0",
    "u5": "U-5: pipew | cat | head -n 1000000 | pipec1 | wc -c: 65536, pipec1 sha256 equal, every stage 0",
    "up_epipe": ("U-P: pipew | cat | head -n 1 | piper: piper reads line 1; cat ends 141; no 'cat:' line "
                 "and no 'omvs: cat: exit status 141' (U3b)"),
    "ui_read": "U-I: PA1 while cat waits for a terminal line: status 130, no 'cat:' line",
    "ub_builtin": "U-B: cat FILE and cat -u FILE (U2b) run the built-in with the same output",
    "ub_dash": "U-B: cat - reads the terminal (U2: '-' is standard input)",
    "ub_dotdash": "U-B: cat ./- opens the file named '-' (built-in)",
    "ub_operand": "U-B: /bin/cat x: 'cat: x: file operands are not supported yet', status 1",
    "ub_argmax": "U-B (R211-10): stream-only cat of 33 and 50 words runs /bin/cat (usage error, 2); 51 words refused by the process path (126)",
    "ub_refused": ("U-B: cat FILE | wc refused (2); cat | cat refused (126); head -n 0 and wc -q usage "
                   "errors (2), each with its message"),
    "um_missing": "U-M: member HEAD deleted: head refused before LOAD, the shell goes on",
    "no_pipe_left": "after every case: no child, no live pipe, no pipe bytes",
    "storage": "after every case: free private area back to its level (total free and largest block)",
    "reap_posts_clean": "no reap POST ABENDed in the session (RPA=0)",
    "l_jscb_clear": "JSCBAUTH clear at READY after the session",
    "shutdown_clean": "OSE-003",
}
MEASURED = {
    "u5_wait_us": "U-5: wait microseconds of the five-stage job",
    "storage_levels": "TOTALK and FREEK lost per case (KiB)",
    "um_status": "U-M: the shell's status for the refused command",
    "f_intr_write_rcs": "full-screen U-I write case: every stage's status",
}

CHECKS, DATA = {}, {}
JOB = re.compile(r"OMVST JOB N=(\d+) REF=(-?\d+) END=(\d+) T=(\d+) ST=(\d+) SP=(\d+) WT=(\d+) PIDS((?: -?\d+)*)")
JOBRC = re.compile(r"OMVST JOBRC((?: -?\d+)*)\s*$", re.M)


S3270_LIMIT = 180       # seconds for one s3270 action (s3270 normally answers at once)


def guard(t, limit=S3270_LIMIT):
    """Bound every action of the vendored S3270 (scripts/lib/tso-smoke.py,
    not edited): do() blocks on readline() with no time limit. When an action
    takes longer than (limit), the s3270 process is killed, readline() sees
    end of file and do() raises "s3270 exited"; the session fails instead of
    hanging (run 20261215T071744Z-51971 waited 1 h 40 min on Ascii())."""
    orig = t.do

    def fire(action):
        DATA.setdefault("s3270_watchdog", []).append(action[:40])
        print(f"s3270 watchdog: no answer to {action[:40]!r} in {limit}s; s3270 killed", file=sys.stderr)
        t.p.kill()

    def do(action, secret=False):
        timer = threading.Timer(limit, fire, ("String(<redacted>)" if secret else action,))
        timer.daemon = True
        timer.start()
        try:
            return orig(action, secret)
        finally:
            timer.cancel()

    t.do = do


def pattern(seed, n):
    """PIPEW's bytes (tests/guest/ipc/pipet.c pattern(), as ig.pattern_sha)."""
    x, out = seed & 0xFFFFFFFF, bytearray(n)
    for i in range(n):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        out[i] = (x >> 16) & 0xFF
    return bytes(out)


def job(s, line, label, endpat, timeout=240):
    return ig.run(s, line, label, rf"(?:{endpat})[\s\S]*^\s*\$\s*$", timeout)


def jobinfo_text(scr, label):
    m, r = JOB.findall(scr or ""), JOBRC.findall(scr or "")
    if not m or not r:
        DATA[label] = None
        return None
    n, ref, end, t, st, sp, wt, pids = m[-1]
    d = {"n": int(n), "ref": int(ref), "ended": int(end), "status": int(st), "wt_us": int(wt),
         "pids": [int(x) for x in pids.split()], "rcs": [int(x) for x in r[-1].split()]}
    DATA[label] = d
    return d


def jobinfo(s, label):
    return jobinfo_text(ig.run(s, "_job", label, JOBRC.pattern), label)


def rc(s, label):
    scr = ig.run(s, "_rc", label, r"OMVST RC=-?\d+")
    v = tg.field(scr, r"OMVST RC=(-?\d+)")
    return int(v) if v is not None else None


def shas(text):
    return {t: h for t, h in re.findall(r"(PIPEW|PIPER|PIPEC\d) SHA=([0-9a-f]{64})", text)}


def messages(text):
    return [l.strip() for l in text.split("\n") if l.strip().startswith("omvs: ")]


def lines_of(text):
    return [l.strip() for l in text.split("\n")]


def after_case(s, label, before):
    p = ig.pstatus(s, label + "_ps")
    k = ig.freek(s, label + "_freek")
    clean = p is not None and p["children"] == 0 and p["pipes"] == 0 and p["bytes"] == 0
    DATA.setdefault("no_pipe_left", {})[label] = clean
    if before and k:
        total, largest = before[1] - k[1], before[0] - k[0]
        DATA.setdefault("storage_levels", {})[label] = (total, largest)
        DATA.setdefault("storage_ok", {})[label] = total <= 0 and largest <= 0
    else:
        DATA.setdefault("storage_ok", {})[label] = False
    return k or before


def interactive(s, line, inputs, label, eof=True, settle=4):
    """line at the prompt, then each input line for the program's reads;
    cent-d at the end if eof. The text shown from the mark to the prompt."""
    tag = ig.mark(s, label + "-m")
    s.send(line)
    time.sleep(settle)
    for x in inputs:
        tg.typed(s, x)
        time.sleep(2)
    if eof:
        tg.typed(s, CENT + "d")
    time.sleep(settle)
    ig.mark(s, label + "-end")          # the program has ended: this reaches the shell
    text = tg.norm(s.snap(label))
    return ig.after(text, tag) if f"[_echo {tag}]" in text else text


# ---- session L (line mode)

def case_u1(s, base):
    text = interactive(s, "cat", ["hello", "world"], "u1cat")
    j = jobinfo(s, "u1cat_job")
    ls = lines_of(text)
    DATA["u1cat"] = {"hello": ls.count("hello"), "world": ls.count("world"), "msgs": messages(text)}
    CHECKS["u1_cat"] = (ls.count("hello") >= 2 and ls.count("world") >= 2 and j is not None
                        and j["status"] == 0 and j["rcs"] == [0] and not any(l.startswith("cat:") for l in ls))
    base = after_case(s, "u1cat", base)
    text = interactive(s, "wc", ["a b", "c"], "u1wc")
    j = jobinfo(s, "u1wc_job")
    DATA["u1wc"] = {"lines": [l for l in lines_of(text) if re.fullmatch(r"\d+ \d+ \d+", l)]}
    CHECKS["u1_wc"] = "2 3 6" in DATA["u1wc"]["lines"] and j is not None and j["rcs"] == [0]
    base = after_case(s, "u1wc", base)
    text = interactive(s, "head -n 2", ["one", "two"], "u1head", eof=False)
    j = jobinfo(s, "u1head_job")
    ls = lines_of(text)
    DATA["u1head"] = {"one": ls.count("one"), "two": ls.count("two")}
    CHECKS["u1_head"] = (ls.count("one") >= 2 and ls.count("two") >= 2 and j is not None
                         and j["rcs"] == [0] and j["status"] == 0)
    return after_case(s, "u1head", base)


def case_u2(s, base):
    text = job(s, f"pipew w n={N} seed=31 | wc -c", "u2c", r"^\s*\d+\s*$")
    j = jobinfo(s, "u2c_job")
    nums = re.findall(r"^\s*(\d+)\s*$", text, re.M)
    DATA["u2c"] = {"nums": nums, "msgs": messages(text)}
    CHECKS["u2_wc_c"] = str(N) in nums and j is not None and j["rcs"] == [0, 0] and not DATA["u2c"]["msgs"]
    base = after_case(s, "u2c", base)
    want = pattern(31, N).count(0x15)
    text = job(s, f"pipew w n={N} seed=31 | wc -l", "u2l", r"^\s*\d+\s*$")
    j = jobinfo(s, "u2l_job")
    nums = re.findall(r"^\s*(\d+)\s*$", text, re.M)
    DATA["u2l"] = {"nums": nums, "want": want}
    CHECKS["u2_wc_l"] = str(want) in nums and j is not None and j["rcs"] == [0, 0]
    base = after_case(s, "u2l", base)
    text = job(s, f"pipew w n={N} seed=32 | cat | piper r", "u2cat", r"PIPER R (?:EOF|ERR)[^\n]*")
    j = jobinfo(s, "u2cat_job")
    h = shas(text)
    DATA["u2cat"] = {"sha": h, "msgs": messages(text)}
    w = ig.pattern_sha(32, N)
    CHECKS["u2_cat"] = (h.get("PIPEW") == w and h.get("PIPER") == w and j is not None
                        and j["rcs"] == [0, 0, 0] and not DATA["u2cat"]["msgs"])
    return after_case(s, "u2cat", base)


def case_u5(s, base):
    line = f"pipew w n={N} seed=33 | cat | head -n 1000000 | pipec1 c id=1 | wc -c"
    text = job(s, line, "u5", r"^\s*\d+\s*$", 300)
    j = jobinfo(s, "u5_job")
    h = shas(text)
    nums = re.findall(r"^\s*(\d+)\s*$", text, re.M)
    w = ig.pattern_sha(33, N)
    DATA["u5"] = {"sha": h, "nums": nums, "msgs": messages(text)}
    CHECKS["u5"] = (str(N) in nums and h.get("PIPEW") == w and h.get("PIPEC1") == w and j is not None
                    and j["n"] == 5 and j["rcs"] == [0, 0, 0, 0, 0] and not DATA["u5"]["msgs"])
    CHECKS["u5_wait_us"] = j["wt_us"] if j else None
    return after_case(s, "u5", base)


def case_up(s, base):
    pat = pattern(34, N)
    first = pat[:pat.index(0x15) + 1]
    text = job(s, f"pipew w n={N} seed=34 | cat | head -n 1 | piper r", "up", r"PIPER R (?:EOF|ERR)[^\n]*")
    j = jobinfo(s, "up_job")
    eof = tg.field(text, r"PIPER R EOF BYTES=(\d+)")
    msgs = messages(text)
    DATA["up"] = {"eof": eof, "want": len(first), "sha": shas(text), "msgs": msgs, "rcs": j and j["rcs"]}
    CHECKS["up_epipe"] = (eof == str(len(first)) and shas(text).get("PIPER") == hashlib.sha256(first).hexdigest()
                          and j is not None and len(j["rcs"]) == 4 and j["rcs"][1] == 141 and j["rcs"][2] == 0
                          and j["rcs"][3] == 0 and j["status"] == 0
                          and not any("cat: exit status" in m for m in msgs)
                          and not any(l.startswith("cat:") for l in lines_of(text)))
    return after_case(s, "up", base)


def case_ui(s, base):
    tag = ig.mark(s, "ui-m")
    s.send("cat")
    time.sleep(5)
    s.t.do("PA(1)")
    time.sleep(4)
    alive = tg.drain_to_prompt(s, "ui_after") or tg.drain_to_prompt(s, "ui_after2")
    j = jobinfo(s, "ui_job")
    text = ig.after(s.snap("ui-text"), tag)
    DATA["ui"] = {"alive": alive, "msgs": messages(text)}
    CHECKS["ui_read"] = (alive and j is not None and j["rcs"] == [130] and j["status"] == 130
                         and not any(l.startswith("cat:") for l in lines_of(text)))
    return after_case(s, "ui", base)


def out_rc(s, line, label, until, timeout=60):
    text = job(s, line, label, until, timeout)
    return text, rc(s, label + "_rc")


def case_ub(s, base):
    d = DATA.setdefault("ub", {})
    setup = []
    for line in (f"mkdir {D}", f"cd {D}", "_mkfile f1 2", "_mkfile - 1"):
        ig.run(s, line, "ub-setup", r"[\s\S]", 60)
        setup.append((line, rc(s, "ub-setup-rc")))
    d["setup"] = setup
    t1, r1 = out_rc(s, "cat f1", "ub_cat", r"line 2")
    t2, r2 = out_rc(s, "cat -u f1", "ub_catu", r"line 2")
    d["builtin"] = (lines_of(t1).count("line 2"), r1, lines_of(t2).count("line 2"), r2)
    CHECKS["ub_builtin"] = r1 == 0 and r2 == 0 and "line 1" in lines_of(t1) and "line 1" in lines_of(t2)
    text = interactive(s, "cat -", ["dash"], "ub_dash")
    j = jobinfo(s, "ub_dash_job")
    d["dash"] = lines_of(text).count("dash")
    CHECKS["ub_dash"] = d["dash"] >= 2 and j is not None and j["rcs"] == [0]
    t3, r3 = out_rc(s, "cat ./-", "ub_dotdash", r"line 1")
    CHECKS["ub_dotdash"] = r3 == 0 and "line 1" in lines_of(t3)
    t4, r4 = out_rc(s, "/bin/cat x", "ub_operand", r"file operands are not supported yet")
    CHECKS["ub_operand"] = r4 == 1 and "cat: x: file operands are not supported yet" in lines_of(t4)
    refused = []
    for line, msg, want in (
            ("cat f1 | wc", "omvs: cat: a file operand needs the built-in cat, which cannot run in a pipeline", 2),
            ("cat | cat", "omvs: cat: one module cannot run twice at the same time", 126),
            ("head -n 0", "head: invalid number of lines: 0", 2),
            ("wc -q", "wc: invalid option -- 'q'", 2)):
        t, r = out_rc(s, line, f"ub_ref{len(refused)}", re.escape(msg[:60]))
        refused.append({"line": line, "rc": r, "ok": r == want and any(l.startswith(msg[:60]) for l in lines_of(t))})
    d["refused"] = refused
    CHECKS["ub_refused"] = all(x["ok"] for x in refused)
    # R211-10: a stream-only cat routes by the process limit (49 words after
    # argv[0]), not the built-in's 32. "-x" first: /bin/cat stops with its
    # usage error before any read; the built-in would say "more than 32
    # words" (33 words) or "invalid option", status 1.
    argmax = []
    for words, msg, want in (
            (33, "cat: invalid option -- 'x'", 2),
            (50, "cat: invalid option -- 'x'", 2),
            (51, "omvs: cat: not started: more than 49 words or 100 characters", 126)):
        line = "cat -x" + " -" * (words - 2)
        t, r = out_rc(s, line, f"ub_arg{words}", re.escape(msg))
        argmax.append({"words": words, "rc": r, "ok": r == want and msg in lines_of(t)
                       and not any("more than 32 words" in l for l in lines_of(t))})
    d["argmax"] = argmax
    CHECKS["ub_argmax"] = all(x["ok"] for x in argmax)
    ig.run(s, "cd /", "ub-cd", r"[\s\S]", 60)
    d["cd_back"] = rc(s, "ub-cd-rc")
    return after_case(s, "ub", base)


def session_l(s, dsn, base_label="l"):
    og.call(s, dsn, "OMVST", "l-start", PROMPT)
    p = ig.pstatus(s, "l_pstatus_0")
    CHECKS["l_baseline"] = p is not None and p["children"] == 0 and p["pipes"] == 0
    base = ig.freek(s, "l_freek0")
    for fn in (case_u1, case_u2, case_u5, case_up, case_ui, case_ub):
        try:
            base = fn(s, base)
        except Exception as e:  # noqa: BLE001
            DATA[f"{fn.__name__}_error"] = str(e)[:300]
            print(f"{fn.__name__}: ERROR {e}", file=sys.stderr)
            tg.drain_to_prompt(s, f"{fn.__name__}_recover")
    p = ig.pstatus(s, "l_pstatus_end")
    CHECKS["reap_posts_clean"] = p is not None and p["rpa"] == 0
    left, stor = DATA.get("no_pipe_left", {}), DATA.get("storage_ok", {})
    CHECKS["no_pipe_left"] = len(left) >= 9 and all(left.values())
    CHECKS["storage"] = len(stor) >= 9 and all(stor.values())
    CHECKS["storage_levels"] = DATA.get("storage_levels")
    ig.clear_more(s)
    s.send("exit")
    s.wait(READY, "l-exit", 60, fail=False)
    pr = og.probe(s, dsn, "l-ready", fail=False)
    CHECKS["l_jscb_clear"] = pr is not None and pr[0] == 0


def session_m(s, dsn):
    """U-M: delete member HEAD, then head is refused before LOAD."""
    s.send(f"DELETE '{dsn}(HEAD)'", clear=True)
    dl = s.wait(READY, "m-delete", 60, fail=False) or ""
    DATA["um_delete"] = [l.strip() for l in dl.split("\n") if l.strip()][-4:]
    og.call(s, dsn, "OMVST", "m-start", PROMPT)
    text = job(s, "head", "um", r"head: not started[^\n]*", 60)
    r = rc(s, "um_rc")
    after = job(s, "echo still", "um_after", r"^\s*still\s*$", 60)
    CHECKS["um_status"] = r
    CHECKS["um_missing"] = ("omvs: head: not started: module not in the OSE library" in messages(text)
                            and r in (126, 127) and "still" in lines_of(after))
    ig.clear_more(s)
    s.send("exit")
    s.wait(READY, "m-exit", 60, fail=False)


# ---- session F (full screen)

def session_f(s, dsn):
    d = DATA.setdefault("f", {})
    fg.start_fs(s, dsn, "f-start")
    fg.prompt(s, "f-p0")
    fg.typed(s, "cat")
    time.sleep(3)
    fg.typed(s, "fsline")
    time.sleep(2)
    fg.typed(s, fg.ESC + "d")
    scr = fg.prompt(s, "f-cat-done", 60) or ""
    out = fg.parts(scr)[0] if fg.parts(scr) else []
    d["cat_lines"] = [l.strip() for l in out].count("fsline")
    CHECKS["f_cat"] = d["cat_lines"] >= 2 and fg.rc_is(s, 0, "f-cat-rc")
    scr = fg.cmd(s, f"pipew w n={N} seed=36 | wc -c", rf"^\s*{N}\s*$", "f-wc", 120) or ""
    fg.prompt(s, "f-p1")
    CHECKS["f_wc_pipe"] = bool(scr) and fg.rc_is(s, 0, "f-wc-rc")
    fg.typed(s, "cat")
    time.sleep(4)
    s.t.do("PA(1)")
    fg.prompt(s, "f-intr-read", 60)
    CHECKS["f_intr_read"] = fg.rc_is(s, 130, "f-intr-read-rc")
    # Printable lines (ttyt flood), not PIPEW's binary pattern: run
    # 20261215T071744Z-51971 hung here, s3270 never answered Ascii() on a
    # screen of PIPEW bytes. ttyt goes on after cat ends (its writes then
    # fail EPIPE) and reports on the terminal.
    fg.typed(s, "ttyt flood n=2000 | cat")
    w = fg.wait_status(s, r"MORE", "f-intr-write-more", 60)
    s.t.do("PA(1)")
    time.sleep(2)
    fg.prompt(s, "f-intr-write-done", 300)
    scr = fg.cmd(s, "_job", JOBRC.pattern, "f-job", 30) or ""
    j = jobinfo_text(scr, "f_intr_write_job")
    CHECKS["f_intr_write_rcs"] = j and j["rcs"]
    CHECKS["f_intr_write"] = (w is not None and j is not None and j["n"] == 2 and j["rcs"][1] == 130
                              and fg.rc_is(s, 130, "f-intr-write-rc"))
    fg.leave_fs(s, "f-exit")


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
        CHECKS["deploy"] = good and {"OMVST", "CAT", "WC", "HEAD", "PIPEW", "PIPER", "PIPEC1", "TTYT",
                                     "OSEJSCB"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            og.ufsd_start(h, CHECKS, DATA)       # as OSE-101: S UFSD, then wait for READY
            mark0 = len(h.console)
            s = og.Tso(tso, ev, "u", secrets)
            guard(s.t)
            s.herc = h
            try:
                s.logon(au, ap)
                # Full screen last: a stall there cannot cost the line-mode results.
                for name, fn in (("session_l", session_l), ("session_m", session_m), ("session_f", session_f)):
                    if DATA.get("s3270_watchdog"):
                        DATA[f"{name}_error"] = "skipped: s3270 ended by the watchdog"
                        continue
                    try:
                        fn(s, dsn)
                    except Exception as e:  # noqa: BLE001
                        DATA[f"{name}_error"] = str(e)[:300]
                        print(f"{name}: ERROR {e}", file=sys.stderr)
                        ig.clear_more(s)
                        s.send("exit")
                        s.wait(READY, f"{name}-recover", 60, fail=False)
            finally:
                s.logoff()
                (ev / "u-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
                if CHECKS.get("c_ufsd_up"):
                    try:
                        og.ufsd_stop(h, DATA)    # after LOGOFF: PRUNE (recorded), P UFSD
                    except Exception as e:      # noqa: BLE001
                        DATA["ufsd_stop_error"] = str(e)[:300]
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
        print(f"utils: ok={ok} hercules rc={rc_h} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
