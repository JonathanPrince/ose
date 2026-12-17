"""OSE-212 guest tests: output redirection `>` and `>>` for shell built-ins
(single-user lab only).

Runs inside the pinned tools image (tests/guest/redir/run.sh starts it
through guest_run) in the MVSCE/ directory of a leased, disposable DASD
volume. One IPL; reuses the OSE-101/204/208/209/210/211 drivers' helpers.
Design note docs/research/2026-12-15-builtin-output-redirection-design.md
§11; decisions A (A1), G, W, O, S (human, 2026-12-15).

  deploy    OSELOAD.xmit -> <admin>.OSE.LOAD
  S UFSD    (the targets are UFSD files)
  session L CALL OMVST 'LINEMODE', in /tmp/r212:
            R-W   echo > f, echo >> f, pwd > p, ls d > l, export > e,
                  cat FILE > g (text, twice), each file's sha256 by _sha;
                  nothing of the output on the terminal
            R-B   cat bin > bin2 byte-exact (binary, no final X'15'); echo >>
                  on a 20000-byte binary file (A1 over several buffers);
                  cat bin >> a
            R-E   > t truncates, >> n creates (no command word)
            R-F   failures, status 1, file unchanged: > a directory, > a
                  missing directory, >> a directory, cat f1 >> f1; no
                  backup (.ose0) left
            R-R   refusals, status 2, nothing created, no process started:
                  hello > r, cat > r, echo a | cat > r, echo a > r &,
                  wait > r, echo a < b, echo a 2> r, echo a > r > s, echo a >
            R-Q   quoted operators stay text: echo 'a > b' prints a > b
            R-C   with a child running (proct in the background): echo a > c
                  refused (status 1), c not created
            after every case: no child, no live pipe; storage back to level
  session F CALL OMVST (full screen): echo > file and _sha; a refusal
  shutdown  clean

Every check is in REQUIRED. Credentials come from the environment and are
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


ug = _load("utils_guest", ROOT / "tests" / "guest" / "utils" / "utils_guest.py")
og, ig, tg, fg = ug.og, ug.ig, ug.tg, ug.fg
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT = og.READY, og.PROMPT
CHECKS, DATA = ug.CHECKS, ug.DATA         # after_case() writes into ug's dicts

D = "/tmp/r212"
M5 = "omvs: output redirection is only for built-ins until M-5"

REQUIRED = {
    "deploy": "setup: OMVST, PROCT and OSEJSCB in the load library",
    "c_ufsd_up": "setup: S UFSD reached UFSD001I READY",
    "l_baseline": "setup: no children, no pipes",
    "rw_echo": "R-W: echo alpha > f, echo beta >> f: f is alpha X'15' beta X'15'; nothing shown",
    "rw_pwd": "R-W: pwd > p: p is the directory and X'15'",
    "rw_ls": "R-W: ls d > l: l is a X'15' b X'15'",
    "rw_export": "R-W: export V212=one, export > e: e holds export V212='one'; nothing shown; status 0",
    "rw_cat_text": "R-W: cat f1 f1 > g: g is f1 twice",
    "rb_binary": "R-B: cat bin > bin2: byte-exact (5000 bytes, binary, no final X'15')",
    "rb_append_big": "R-B: echo z >> big (20000 bytes): big then z X'15'; no backup left",
    "rb_append_cat": "R-B: echo x > a, cat bin >> a: x X'15' then bin",
    "re_empty": "R-E: > t truncates t to 0 bytes; >> n creates an empty n; status 0",
    "rf_fail": "R-F: > directory, > missing directory, >> directory: status 1, an 'omvs: <file>:' message",
    "rf_same": "R-F: cat f1 >> f1: 'input file is output file', status 1, f1 unchanged",
    "rf_no_backup": "R-F: no .ose0 backup left in the directory",
    "rr_refused": "R-R: each refusal has its message and status 2",
    "rr_nothing": "R-R: no refused line created a file or started a process",
    "rq_quoted": "R-Q: echo 'a > b' prints a > b, no file b",
    "rc_child": "R-C: with a child running, echo a > c is refused (status 1) and c is not created",
    "no_pipe_left": "after every case: no child, no live pipe, no pipe bytes",
    "storage": "after every case: free private area back to its level (total free and largest block)",
    "l_jscb_clear": "JSCBAUTH clear at READY after the session",
    "f_echo": "full screen: echo fs > fsf writes fs X'15'; a refused line gives its message",
    "shutdown_clean": "OSE-003",
}


def e(text):
    return text.encode("cp037")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def binpat(n, start=0):
    return bytes((start + i) & 0xFF for i in range(n))


def mkfile_bytes(n):
    return b"".join(e(f"line {i}") + b"\x15" for i in range(1, n + 1))


def run(s, line, label, until=r"[\s\S]", timeout=60):
    """line, its screen text and the shell's status."""
    text = ug.job(s, line, label, until, timeout)
    return text, ug.rc(s, label + "_rc")


def filesha(s, path, label):
    """(bytes, sha256) of a file by the _sha hook, or (None, None)."""
    text = ug.job(s, f"_sha {path}", label, r"OMVST H=[0-9a-f]{64}|OMVST SHA \S+ ERR=[^\n]*", 60)
    n = tg.field(text, rf"OMVST SHA {re.escape(path)} BYTES=(\d+)")
    h = tg.field(text, r"OMVST H=([0-9a-f]{64})")
    DATA.setdefault("sha", {})[label] = (n, h)
    return (int(n), h) if n is not None and h is not None else (None, None)


def is_file(s, path, want, label):
    n, h = filesha(s, path, label)
    return n == len(want) and h == sha(want)


def missing(s, path, label):
    text = ug.job(s, f"_sha {path}", label, r"OMVST H=[0-9a-f]{64}|OMVST SHA \S+ ERR=[^\n]*", 60)
    return f"OMVST SHA {path} ERR=" in text


def shown(text, word):
    """word alone on a line of the screen (output, not the echoed command)."""
    return word in ug.lines_of(text)


# ---- session L (line mode)

def setup(s):
    out = []
    for line in (f"mkdir {D}", f"cd {D}", "mkdir d", "_mkfile d/a 1", "_mkfile d/b 1", "_mkfile f1 2",
                 "_mkbin bin 5000", "_mkbin big 20000", "_mkfile t 3"):
        out.append((line, run(s, line, "setup")[1]))
    DATA["setup"] = out
    return all(r == 0 for _, r in out)


def case_w(s, base):
    t1, r1 = run(s, "echo alpha > f", "rw1")
    t2, r2 = run(s, "echo beta >> f", "rw2")
    CHECKS["rw_echo"] = (r1 == 0 and r2 == 0 and not shown(t1, "alpha") and not shown(t2, "beta")
                         and is_file(s, "f", e("alpha") + b"\x15" + e("beta") + b"\x15", "rw_f"))
    t, r = run(s, "pwd > p", "rw3")
    CHECKS["rw_pwd"] = r == 0 and not shown(t, D) and is_file(s, "p", e(D) + b"\x15", "rw_p")
    t, r = run(s, "ls d > l", "rw4")
    CHECKS["rw_ls"] = (r == 0 and not shown(t, "a") and not shown(t, "b")
                       and is_file(s, "l", e("a") + b"\x15" + e("b") + b"\x15", "rw_l"))
    run(s, "export V212=one", "rw5set")    # the session may start with no variables
    t, r = run(s, "export > e", "rw5")
    t2, r2 = run(s, "cat e", "rw5cat", r"export V212='one'")
    # output lines are "export NAME='value'"; the typed command "export > e" is not one
    DATA["rw_export"] = {"rc": r, "shown": [l for l in ug.lines_of(t) if re.match(r"export \w+=", l)],
                         "file": [l for l in ug.lines_of(t2) if l.startswith("export ")][:8]}
    CHECKS["rw_export"] = (r == 0 and r2 == 0 and not DATA["rw_export"]["shown"]
                           and "export V212='one'" in DATA["rw_export"]["file"])
    t, r = run(s, "cat f1 f1 > g", "rw6")
    CHECKS["rw_cat_text"] = r == 0 and not shown(t, "line 1") and is_file(s, "g", mkfile_bytes(2) * 2, "rw_g")
    return ug.after_case(s, "rw", base)


def case_b(s, base):
    t, r = run(s, "cat bin > bin2", "rb1")
    CHECKS["rb_binary"] = r == 0 and is_file(s, "bin2", binpat(5000), "rb_bin2")
    t, r = run(s, "echo z >> big", "rb2")
    CHECKS["rb_append_big"] = (r == 0 and is_file(s, "big", binpat(20000) + e("z") + b"\x15", "rb_big")
                               and missing(s, "big.ose0", "rb_big_bk"))
    run(s, "echo x > a", "rb3")
    t, r = run(s, "cat bin >> a", "rb4")
    CHECKS["rb_append_cat"] = r == 0 and is_file(s, "a", e("x") + b"\x15" + binpat(5000), "rb_a")
    return ug.after_case(s, "rb", base)


def case_e(s, base):
    t1, r1 = run(s, "> t", "re1")
    t2, r2 = run(s, ">> n", "re2")
    CHECKS["re_empty"] = r1 == 0 and r2 == 0 and is_file(s, "t", b"", "re_t") and is_file(s, "n", b"", "re_n")
    return ug.after_case(s, "re", base)


def case_f(s, base):
    out = []
    for line, path in (("echo x > d", "d"), ("echo x > /nosuch212/f", "/nosuch212/f"), ("echo x >> d", "d")):
        t, r = run(s, line, f"rf{len(out)}", re.escape(f"omvs: {path}:"))
        out.append({"line": line, "rc": r, "msg": [l for l in ug.lines_of(t) if l.startswith(f"omvs: {path}:")]})
    DATA["rf"] = out
    CHECKS["rf_fail"] = all(x["rc"] == 1 and x["msg"] for x in out)
    t, r = run(s, "cat f1 >> f1", "rf_same", r"input file is output file")
    CHECKS["rf_same"] = (r == 1 and "cat: f1: input file is output file" in ug.lines_of(t)
                         and is_file(s, "f1", mkfile_bytes(2), "rf_f1"))
    CHECKS["rf_no_backup"] = all(missing(s, f"{x}.ose0", f"rf_bk_{x}") for x in ("f", "big", "a", "f1", "n"))
    return ug.after_case(s, "rf", base)


def case_r(s, base):
    p0 = ig.pstatus(s, "rr_ps0")
    out = []
    for line, msg in (("hello 1 > r1", M5), ("cat > r2", M5), ("cat - > r3", M5), ("echo a | cat > r4", M5),
                      ("echo a > r5 &", M5), ("wait > r6", M5),
                      ("echo a < r7", "omvs: redirection '<' is not supported"),
                      ("echo a 2> r8", "omvs: redirection 'n>' is not supported"),
                      ("echo a >| r9", "omvs: redirection '>|' is not supported"),
                      ("echo a > r10 > r11", "omvs: only one output redirection is supported"),
                      ("echo a >", "omvs: syntax error: no file name after '>'"),
                      ("exit > r12", M5), ("_job > r13", M5)):          # R212-2: before their own handling
        t, r = run(s, line, f"rr{len(out)}", re.escape(msg))
        out.append({"line": line, "rc": r, "ok": r == 2 and msg in ug.lines_of(t)})
    DATA["rr"] = out
    CHECKS["rr_refused"] = all(x["ok"] for x in out)
    p1 = ig.pstatus(s, "rr_ps1")
    gone = [missing(s, f"r{i}", f"rr_gone{i}") for i in range(1, 14)]
    DATA["rr_gone"] = gone
    CHECKS["rr_nothing"] = (all(gone) and p0 is not None and p1 is not None and p1["children"] == 0
                            and p1["last_pid"] == p0["last_pid"])
    return ug.after_case(s, "rr", base)


def case_q(s, base):
    t, r = run(s, "echo 'a > b'", "rq", r"^\s*a > b\s*$")
    CHECKS["rq_quoted"] = r == 0 and "a > b" in ug.lines_of(t) and missing(s, "b", "rq_b")
    return ug.after_case(s, "rq", base)


def case_c(s, base):
    t, r = run(s, "proct 30 0 R &", "rc_spawn", r"^\s*\[\d+\]\s*$|not started")
    started = re.search(r"^\s*\[\d+\]\s*$", t, re.M) is not None
    t2, r2 = run(s, "echo a > c", "rc_echo", r"file access is not available while processes exist")
    run(s, "wait", "rc_wait", r"PROCT R ARGC=\d+", 90)
    DATA["rc"] = {"started": started, "rc": r2}
    CHECKS["rc_child"] = (started and r2 == 1
                          and any("file access is not available while processes exist" in l for l in ug.lines_of(t2))
                          and missing(s, "c", "rc_c"))
    return ug.after_case(s, "rc", base)


def session_l(s, dsn):
    og.call(s, dsn, "OMVST", "l-start", PROMPT)
    p = ig.pstatus(s, "l_pstatus_0")
    CHECKS["l_baseline"] = p is not None and p["children"] == 0 and p["pipes"] == 0
    DATA["setup_ok"] = setup(s)
    base = ig.freek(s, "l_freek0")
    for fn in (case_w, case_b, case_e, case_f, case_r, case_q, case_c):
        try:
            base = fn(s, base)
        except Exception as ex:  # noqa: BLE001
            DATA[f"{fn.__name__}_error"] = str(ex)[:300]
            print(f"{fn.__name__}: ERROR {ex}", file=sys.stderr)
            tg.drain_to_prompt(s, f"{fn.__name__}_recover")
    left, stor = DATA.get("no_pipe_left", {}), DATA.get("storage_ok", {})
    CHECKS["no_pipe_left"] = len(left) >= 7 and all(left.values())
    CHECKS["storage"] = len(stor) >= 7 and all(stor.values())
    DATA["storage_levels"] = DATA.get("storage_levels")
    run(s, "cd /", "l-cd")
    ig.clear_more(s)
    s.send("exit")
    s.wait(READY, "l-exit", 60, fail=False)
    pr = og.probe(s, dsn, "l-ready", fail=False)
    CHECKS["l_jscb_clear"] = pr is not None and pr[0] == 0


# ---- session F (full screen)

def session_f(s, dsn):
    d = DATA.setdefault("f", {})
    fg.start_fs(s, dsn, "f-start")
    fg.prompt(s, "f-p0")
    fg.cmd(s, f"echo fs > {D}/fsf", r"\$", "f-echo", 60)
    fg.prompt(s, "f-p1")
    ok_rc = fg.rc_is(s, 0, "f-echo-rc")
    scr = fg.cmd(s, f"_sha {D}/fsf", r"OMVST H=[0-9a-f]{64}|ERR=", "f-sha", 60) or ""
    h = tg.field(scr, r"OMVST H=([0-9a-f]{64})")
    fg.prompt(s, "f-p2")
    scr2 = fg.cmd(s, f"hello 1 > {D}/fsr", re.escape(M5), "f-ref", 60) or ""
    fg.prompt(s, "f-p3")
    ref_rc = fg.rc_is(s, 2, "f-ref-rc")
    d.update(sha=h, rc_ok=ok_rc, ref=bool(scr2), ref_rc=ref_rc)
    CHECKS["f_echo"] = ok_rc and h == sha(e("fs") + b"\x15") and bool(scr2) and ref_rc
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
        CHECKS["deploy"] = good and {"OMVST", "PROCT", "OSEJSCB"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            og.ufsd_start(h, CHECKS, DATA)
            mark0 = len(h.console)
            s = og.Tso(tso, ev, "r", secrets)
            ug.guard(s.t)
            s.herc = h
            try:
                s.logon(au, ap)
                for name, fn in (("session_l", session_l), ("session_f", session_f)):
                    if DATA.get("s3270_watchdog"):
                        DATA[f"{name}_error"] = "skipped: s3270 ended by the watchdog"
                        continue
                    try:
                        fn(s, dsn)
                    except Exception as ex:  # noqa: BLE001
                        DATA[f"{name}_error"] = str(ex)[:300]
                        print(f"{name}: ERROR {ex}", file=sys.stderr)
                        ig.clear_more(s)
                        s.send("exit")
                        s.wait(READY, f"{name}-recover", 60, fail=False)
            finally:
                s.logoff()
                (ev / "r-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
                if CHECKS.get("c_ufsd_up"):
                    try:
                        og.ufsd_stop(h, DATA)
                    except Exception as ex:      # noqa: BLE001
                        DATA["ufsd_stop_error"] = str(ex)[:300]
            window = h.console[mark0:]
            DATA["console_abend_lines"] = [oc.redact(l, secrets) for l in window
                                           if re.search(r"ABEND|IEA995I|IEF450I|S806|CSV", l)]
    except Exception as ex:  # noqa: BLE001
        result["error"] = str(ex)
        print(f"ERROR {ex}", file=sys.stderr)
    finally:
        rc_h = h.stop()
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing_ = smoke.shutdown_check(h.console, mark)
        CHECKS["shutdown_clean"] = not (h.quit_fallback or rc_h != 0 or h.exited_early or missing_)
        failed = [k for k in REQUIRED if CHECKS.get(k) is not True]
        ok = not failed
        result.update(checks=CHECKS, data=DATA, failed=failed, ok=ok, required_count=len(REQUIRED),
                      passed_count=len(REQUIRED) - len(failed), hercules_rc=rc_h,
                      shutdown_missing=missing_, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k in REQUIRED:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(DATA), secrets)}")
        print(f"redir: ok={ok} hercules rc={rc_h} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
