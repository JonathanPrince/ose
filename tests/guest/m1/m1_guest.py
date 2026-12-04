"""OSE-105 M1 acceptance suite (single-user lab only, ADR 0009).

Runs inside the pinned tools image (tests/guest/m1/run.sh starts it through
guest_run) in the MVSCE/ directory of a leased, disposable DASD volume. Two
phases, each one IPL, as OSE-006:

  phase 1  deploy OSELOAD.xmit (the OSE-101..104 build) as MVSCE01; S UFSD;
           session 1 (MVSCE01):
             M1-1  OMVS starts with its banner and exits 0; hello runs;
                   echo, pwd, mkdir, cd, ls, cat, cp, rm work in the
                   production OMVS
             M1-2  OMVST writes the files kept for phase 2 under /tmp/m1/keep:
                   a text file, a binary file holding every byte value, its
                   cp copy and a subdirectory with a copy of the text; the
                   sha256 of each is recorded
             M1-4  a command that ABENDs (abendt, U0042) is reported and the
                   shell goes on
             M1-5  full disk: cp of a 256 KiB file is repeated until the
                   2 MB /tmp disk is full; the cp that runs out is reported
                   ("No space left on device", exit 1); after rm the space
                   is usable again and the kept files are unchanged
           UFSD's session count is back at its start value.
           session 2 (MVSCE01):
             M1-6  UFSD stopped under a running shell (P UFSD): cat and ls
                   report "I/O error" with a non-zero exit, the shell goes
                   on and exits 0; a shell started while UFSD is down
                   reports the same for ls; JSCBAUTH clear at READY
           S UFSD again; session 3 (MVSCE01): the kept files are listed and
           the shell works again. P UFSD, clean shutdown.
  phase 2  IPL; S UFSD; session 4 (MVSCE01):
             M1-3  the kept files read back byte for byte after the IPL
                   (sha256 equal to phase 1's, binary equal to the host's
                   own sha256 of the pattern; cat of the text); a new cp
                   round-trip; OMVS starts and exits 0 again
           P UFSD, clean shutdown.

In both phases: no UFSD ABEND on the console (none is deliberate in this
suite; any IEA995I counts, see ufsd_abends) and JSCBAUTH clear at READY
after every shell.

Reuses the OSE-101..104 harness (tests/guest/omvs/omvs_guest.py: Tso, call,
probe, shell_cmd, cmd_lines, ufsd_start, ufsd_sessions, deploy_deck) and
OSE-006's UFSD ABEND pattern unchanged. Credentials come from the
environment and are redacted from every saved file. Exit 0 only if every
required check of the phase passed and the shutdown was clean.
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
ug = _load("ufsd_guest", ROOT / "tests" / "guest" / "ufsd" / "ufsd_guest.py")
oc, guestjob = og.oc, og.guestjob
READY, PROMPT = og.READY, og.PROMPT

M1 = "/tmp/m1"
KEEP = M1 + "/keep"
FULL = M1 + "/full"
BIN_SIZE = 70000
TEXT_LINES = 40
FILL_SIZE = 262144
FILL_MAX = 12                   # 12 x 256 KiB > the 2 MB /tmp disk
KEEP_LIST = ["bin", "bincp", "sub", "text"]
IOERR = "I/O error"
NOSPC = "No space left on device"
UFSD_DOWN = og.UFSD_DOWN

# Every check a phase must pass, with the card acceptance item / M1 row part.
REQUIRED = {
    1: {
        "deploy": "setup",
        "c_ufsd_up": "setup",
        "m1_omvs_start_exit": "M1 row: OMVS starts and exits cleanly",
        "m1_hello": "M1 row: hello works",
        "m1_basic_commands": "M1 row: basic commands work",
        "m1_keep_written": "acceptance 2 (files written before the IPL)",
        "m1_binary_roundtrip": "M1 row: binary data round-trips",
        "m1_command_abend_reported": "M1 row: command ABEND reported",
        "m1_disk_full_reported": "M1 row: full disk reported",
        "m1_disk_full_recovered": "M1 row: full disk reported (space reusable, kept files intact)",
        "m1_sessions_closed": "M1 row: OMVS exits cleanly (UFSD session count)",
        "m1_ufsd_stopped_reported": "M1 row: UFSD stopped reported",
        "m1_ufsd_down_at_start_reported": "M1 row: UFSD stopped reported",
        "m1_ufsd_restart_works": "M1 row: UFSD stopped reported (recovery)",
        "m1_jscbauth_clear": "single-user lab: JSCBAUTH clear at READY",
        "m1_no_ufsd_abend": "acceptance 1 (no UFSD ABEND)",
        "shutdown_clean": "acceptance 1 (clean shutdown)",
    },
    2: {
        "c_ufsd_up": "setup",
        "m1_keep_listed": "acceptance 2",
        "m1_keep_bytes_equal": "acceptance 2 (byte for byte)",
        "m1_keep_text_cat": "acceptance 2",
        "m1_binary_roundtrip_after_ipl": "M1 row: binary data round-trips",
        "m1_omvs_start_exit": "M1 row: OMVS starts and exits cleanly",
        "m1_jscbauth_clear": "single-user lab: JSCBAUTH clear at READY",
        "m1_no_ufsd_abend": "acceptance 1 (no UFSD ABEND)",
        "shutdown_clean": "acceptance 1 (clean shutdown)",
    },
}


def verdict(phase: int, checks: dict):
    req = REQUIRED[phase]
    missing = [k for k in req if k not in checks]
    failed = [k for k in req if k in checks and checks[k] is not True]
    return not missing and not failed, missing, failed


def pattern_sha(n: int) -> str:
    return hashlib.sha256(bytes(i & 0xFF for i in range(n))).hexdigest()


class Steps:
    """One shell command at a time: output lines and exit status (OMVST _rc,
    or None in the production OMVS), all recorded in data[key]."""

    def __init__(self, s, data, key, test_build):
        self.s, self.test_build = s, test_build
        self.log = data.setdefault(key, [])

    def run(self, cmd, label, timeout=60):
        out = og.cmd_lines(self.s, cmd, label, timeout)
        rc = None
        if self.test_build:
            r = og.cmd_lines(self.s, "_rc", label + "-rc")
            m = re.fullmatch(r"OMVST RC=(-?\d+)", r[-1]) if r else None
            rc = int(m.group(1)) if m else None
        self.log.append({"cmd": cmd, "out": out, "rc": rc})
        return out, rc

    def want(self, cmd, label, out, rc=0, timeout=60):
        got, grc = self.run(cmd, label, timeout)
        good = got == out and (grc == rc or not self.test_build)
        self.log[-1]["ok"] = good
        if not good:
            print(f"step {label}: {cmd!r} -> {got} rc {grc}; want {out} rc {rc}")
        return good


def shell_exit(s, label):
    scr = og.shell_cmd(s, "exit", label, READY, timeout=90)
    return oc.exit_codes(scr)[-1:] == [0]


def clear_probe(s, dsn, label, data):
    p = og.probe(s, dsn, label, fail=False)
    data.setdefault("probes", {})[label] = p
    return p is not None and p[0] == 0


def sha_of(st: Steps, path, label):
    out, rc = st.run(f"_sha {path}", label, timeout=120)
    if rc != 0 or not out or len(out) != 2:
        return None, None
    m1 = re.fullmatch(r"OMVST SHA (\S+) BYTES=(\d+)", out[0])
    m2 = re.fullmatch(r"OMVST H=([0-9a-f]{64})", out[1])
    return (int(m1.group(2)) if m1 else None), (m2.group(1) if m2 else None)


# ------------------------------------------------------------------ phase 1
def p1_session_1(s, dsn, checks, data):
    clear = [clear_probe(s, dsn, "p1-baseline", data)]
    n0 = og.ufsd_sessions(s.herc, data, "p1-before")

    # M1-1: the production shell
    scr = og.call(s, dsn, "OMVS", "p1-omvs-start", PROMPT)
    banner = "SINGLE-USER LAB ONLY" in scr and "file access available" in scr
    st = Steps(s, data, "p1_omvs_steps", test_build=False)
    out, _ = st.run("hello", "p1-hello")
    hello_ok = bool(out) and "OSE-004 HELLO RC=0" in out
    basic = [st.want("echo M1   acceptance", "p1-echo", ["M1 acceptance"]),
             st.want(f"mkdir {M1}", "p1-mkdir", []),
             st.want(f"mkdir {KEEP}", "p1-mkdir-keep", []),
             st.want(f"mkdir {FULL}", "p1-mkdir-full", []),
             st.want(f"cd {M1}", "p1-cd", []),
             st.want("pwd", "p1-pwd", [M1]),
             st.want("ls", "p1-ls", ["full", "keep"])]
    exit1 = shell_exit(s, "p1-omvs-exit")
    clear.append(clear_probe(s, dsn, "p1-after-omvs", data))

    # M1-2: the files kept for phase 2, and a binary round-trip now
    og.call(s, dsn, "OMVST", "p1-keep-start", PROMPT)
    st = Steps(s, data, "p1_keep_steps", test_build=True)
    want = pattern_sha(BIN_SIZE)
    data["bin_sha256"] = want
    made = [st.want(f"cd {KEEP}", "p1-cd-keep", []),
            st.want(f"_mkfile text {TEXT_LINES}", "p1-mkfile", [f"OMVST MKFILE text LINES={TEXT_LINES}"]),
            st.want(f"_mkbin bin {BIN_SIZE}", "p1-mkbin", [f"OMVST MKBIN bin BYTES={BIN_SIZE}"]),
            st.want("cp bin bincp", "p1-cp-bin", []),
            st.want("mkdir sub", "p1-mkdir-sub", []),
            st.want("cp text sub", "p1-cp-text", []),
            st.want("ls", "p1-ls-keep", KEEP_LIST)]
    shas = {}
    for f in ("text", "bin", "bincp", "sub/text"):
        shas[f] = sha_of(st, f, f"p1-sha-{f.replace('/', '-')}")
    data["keep_sha256"] = {f: {"bytes": n, "sha256": h} for f, (n, h) in shas.items()}
    exit2 = shell_exit(s, "p1-keep-exit")
    clear.append(clear_probe(s, dsn, "p1-after-keep", data))
    checks["m1_keep_written"] = (all(made) and exit2 and all(h for _, h in shas.values())
                                 and shas["text"] == shas["sub/text"])
    checks["m1_binary_roundtrip"] = shas["bin"] == (BIN_SIZE, want) and shas["bincp"] == (BIN_SIZE, want)

    # M1-1 again in the production OMVS: cat, cp, rm on the files just made
    og.call(s, dsn, "OMVS", "p1-omvs2-start", PROMPT)
    st = Steps(s, data, "p1_omvs2_steps", test_build=False)
    lines = [f"line {i}" for i in range(1, TEXT_LINES + 1)]
    basic += [st.want(f"cat {KEEP}/text", "p1-cat", lines, timeout=120),
              st.want(f"cp {KEEP}/text {M1}/scratch", "p1-cp", []),
              st.want(f"ls {M1}", "p1-ls-m1", ["full", "keep", "scratch"]),
              st.want(f"rm {M1}/scratch", "p1-rm", []),
              st.want(f"ls {M1}", "p1-ls-m1-after", ["full", "keep"])]
    exit3 = shell_exit(s, "p1-omvs2-exit")
    clear.append(clear_probe(s, dsn, "p1-after-omvs2", data))
    checks["m1_omvs_start_exit"] = banner and exit1 and exit3
    checks["m1_hello"] = hello_ok
    checks["m1_basic_commands"] = all(basic)

    # M1-4: a command that ABENDs is reported; the shell goes on
    og.call(s, dsn, "OMVST", "p1-abend-start", PROMPT)
    scr = og.shell_cmd(s, "abendt", "p1-abendt", r"abendt: ended by ABEND U0042", timeout=90)
    reported = "ABENDT START" in scr
    st = Steps(s, data, "p1_abend_steps", test_build=True)
    out, rc = st.run("hello 5", "p1-hello-after-abend")
    goes_on = bool(out) and "OSE-004 HELLO RC=5" in out
    alive = st.want("pwd", "p1-pwd-after-abend", ["/"])
    exit4 = shell_exit(s, "p1-abend-exit")
    clear.append(clear_probe(s, dsn, "p1-after-abend", data))
    checks["m1_command_abend_reported"] = reported and goes_on and alive and exit4

    # M1-5: full disk
    og.call(s, dsn, "OMVST", "p1-full-start", PROMPT)
    st = Steps(s, data, "p1_full_steps", test_build=True)
    fill_want = pattern_sha(FILL_SIZE)
    setup = [st.want(f"cd {FULL}", "p1-cd-full", []),
             st.want(f"_mkbin big {FILL_SIZE}", "p1-mkbin-big", [f"OMVST MKBIN big BYTES={FILL_SIZE}"],
                     timeout=180)]
    full_at, full_out, full_rc = None, None, None
    made = []
    for i in range(1, FILL_MAX + 1):
        out, rc = st.run(f"cp big f{i}", f"p1-fill-{i}", timeout=240)
        made.append(f"f{i}")
        if rc != 0:
            full_at, full_out, full_rc = i, out, rc
            break
    data["full"] = {"copies": full_at, "out": full_out, "rc": full_rc}
    checks["m1_disk_full_reported"] = (all(setup) and full_at is not None and full_at > 1
                                       and full_out == [f"cp: error writing 'f{full_at}': {NOSPC}"]
                                       and full_rc == 1)
    # the partial copy holds less than the whole file
    pn, ph = sha_of(st, f"f{full_at}", "p1-sha-partial") if full_at else (None, None)
    data["full"]["partial_bytes"] = pn
    removed = all(st.want(f"rm {f}", f"p1-rm-{f}", []) for f in made)
    reuse = [st.want("cp big again", "p1-cp-again", [], timeout=240),
             sha_of(st, "again", "p1-sha-again") == (FILL_SIZE, fill_want),
             st.want("rm again", "p1-rm-again", []),
             st.want("rm big", "p1-rm-big", []),
             st.want("ls", "p1-ls-full-empty", [])]
    intact = all(sha_of(st, f"{KEEP}/{f}", f"p1-sha-keep-{f}") == (shas[f][0], shas[f][1])
                 for f in ("text", "bin", "bincp"))
    exit5 = shell_exit(s, "p1-full-exit")
    clear.append(clear_probe(s, dsn, "p1-after-full", data))
    checks["m1_disk_full_recovered"] = (removed and all(reuse) and intact and exit5
                                        and pn is not None and pn < FILL_SIZE)
    n1 = og.ufsd_sessions(s.herc, data, "p1-after-session-1")
    checks["m1_sessions_closed"] = n0 is not None and n1 == n0
    data["clear_session_1"] = clear
    return all(clear)


def p1_session_2(s, dsn, checks, data, h):
    """M1-6: UFSD stopped under a running shell and before a shell starts."""
    clear = []
    og.call(s, dsn, "OMVST", "p1-stop-start", PROMPT)
    st = Steps(s, data, "p1_stop_steps", test_build=True)
    before = [st.want(f"cd {KEEP}", "p1-stop-cd", []),
              st.want("ls", "p1-stop-ls", KEEP_LIST)]
    mark = len(h.console)
    h.send("/P UFSD")
    try:
        data["p1_ufsd_stop"] = og.console_new(h, UFSD_DOWN, 180, mark)
        down = True
    except TimeoutError as e:
        data["p1_ufsd_stop"] = str(e)
        down = False
    cat_out, cat_rc = st.run("cat text", "p1-down-cat")
    ls_out, ls_rc = st.run("ls", "p1-down-ls")
    goes_on = st.want("echo still here", "p1-down-echo", ["still here"])
    exit1 = shell_exit(s, "p1-down-exit")
    clear.append(clear_probe(s, dsn, "p1-after-down", data))
    checks["m1_ufsd_stopped_reported"] = (all(before) and down
                                          and cat_out == [f"cat: text: {IOERR}"] and cat_rc == 1
                                          and bool(ls_out) and all(IOERR in l for l in ls_out)
                                          and ls_rc not in (0, None)
                                          and goes_on and exit1)

    og.call(s, dsn, "OMVST", "p1-down2-start", PROMPT)
    st = Steps(s, data, "p1_down2_steps", test_build=True)
    out, rc = st.run(f"ls {KEEP}", "p1-down2-ls")
    exit2 = shell_exit(s, "p1-down2-exit")
    clear.append(clear_probe(s, dsn, "p1-after-down2", data))
    checks["m1_ufsd_down_at_start_reported"] = (bool(out) and all(IOERR in l for l in out)
                                                and rc not in (0, None) and exit2)
    data["clear_session_2"] = clear
    return all(clear)


def p1_session_3(s, dsn, checks, data):
    og.call(s, dsn, "OMVS", "p1-restart-start", PROMPT)
    st = Steps(s, data, "p1_restart_steps", test_build=False)
    ok = [st.want(f"ls {KEEP}", "p1-restart-ls", KEEP_LIST),
          st.want(f"cat {KEEP}/sub/text", "p1-restart-cat", [f"line {i}" for i in range(1, TEXT_LINES + 1)],
                  timeout=120)]
    exit1 = shell_exit(s, "p1-restart-exit")
    clear = clear_probe(s, dsn, "p1-after-restart", data)
    checks["m1_ufsd_restart_works"] = all(ok) and exit1
    return clear


# ------------------------------------------------------------------ phase 2
def p2_session(s, dsn, checks, data, expect):
    clear = [clear_probe(s, dsn, "p2-baseline", data)]
    n0 = og.ufsd_sessions(s.herc, data, "p2-before")
    og.call(s, dsn, "OMVST", "p2-start", PROMPT)
    st = Steps(s, data, "p2_steps", test_build=True)
    listed = [st.want(f"cd {KEEP}", "p2-cd", []),
              st.want("ls", "p2-ls", KEEP_LIST),
              st.want("ls sub", "p2-ls-sub", ["text"])]
    got = {f: sha_of(st, f, f"p2-sha-{f.replace('/', '-')}") for f in ("text", "bin", "bincp", "sub/text")}
    data["keep_sha256_after_ipl"] = {f: {"bytes": n, "sha256": h} for f, (n, h) in got.items()}
    want_bin = pattern_sha(BIN_SIZE)
    same = all(expect.get(f) and got[f] == (expect[f]["bytes"], expect[f]["sha256"]) and got[f][1]
               for f in got)
    checks["m1_keep_listed"] = all(listed)
    checks["m1_keep_bytes_equal"] = (same and got["bin"] == (BIN_SIZE, want_bin)
                                     and got["bincp"] == (BIN_SIZE, want_bin))
    rt = [st.want("cp bin bin2", "p2-cp", []),
          sha_of(st, "bin2", "p2-sha-bin2") == (BIN_SIZE, want_bin),
          st.want("rm bin2", "p2-rm", [])]
    checks["m1_binary_roundtrip_after_ipl"] = all(rt)
    exit1 = shell_exit(s, "p2-exit")
    clear.append(clear_probe(s, dsn, "p2-after-omvst", data))

    scr = og.call(s, dsn, "OMVS", "p2-omvs-start", PROMPT)
    banner = "SINGLE-USER LAB ONLY" in scr and "file access available" in scr
    st = Steps(s, data, "p2_omvs_steps", test_build=False)
    cat = st.want(f"cat {KEEP}/text", "p2-cat", [f"line {i}" for i in range(1, TEXT_LINES + 1)], timeout=120)
    exit2 = shell_exit(s, "p2-omvs-exit")
    clear.append(clear_probe(s, dsn, "p2-after-omvs", data))
    checks["m1_keep_text_cat"] = cat
    n1 = og.ufsd_sessions(s.herc, data, "p2-after")
    checks["m1_omvs_start_exit"] = banner and exit1 and exit2 and n0 is not None and n1 == n0
    return all(clear)


# ------------------------------------------------------------------ driver
def tso_session(tso, ev, h, secrets, tag, user, pw, fn, data):
    s = og.Tso(tso, ev, tag, secrets)
    s.herc = h
    try:
        s.logon(user, pw)
        return fn(s)
    except Exception as e:  # noqa: BLE001
        data[f"session_{tag}_error"] = str(e)
        print(f"session {tag}: ERROR {e}", file=sys.stderr)
        return False
    finally:
        s.logoff()
        (ev / f"{tag}-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")


def operator(tag, fn, data):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        data[f"{tag}_error"] = str(e)
        print(f"{tag}: ERROR {e}", file=sys.stderr)


def ufsd_stop(h, data, key):
    # only lines after the command: Herc.wait also matches earlier ones
    mark = len(h.console)
    h.send("/P UFSD")
    data[key] = og.console_new(h, UFSD_DOWN, 180, mark)


def echo_rx(cmd):
    """MVS's own hardcopy echo of an operator command on h.console
    (mvslog.txt, e.g. '0000  4.21.08           S UFSD'). Hercules' echo
    is in hercules.log only, so a match means MVS received the command."""
    return r"(^|\s)" + re.escape(cmd) + r"\s*$"


def console_cmd(h, cmd, tries=3, timeout=15):
    """For idempotent operator commands only ($S PRT1): send, wait for MVS's
    echo on new lines, resend if none. Returns the attempts used. Run 3
    phase 2: $S PRT1 and S UFSD entered in the same second (the old PRINTER1
    wait matched an IPL line already seen) and MVS logged only $S PRT1;
    run 4 phase 2 logged only S UFSD. Waiting for this echo serializes the
    commands, so S UFSD is entered on an idle console."""
    for n in range(tries):
        mark = len(h.console)
        h.send("/" + cmd)
        try:
            og.console_new(h, echo_rx(cmd), timeout, mark)
            return n + 1
        except TimeoutError:
            print(f"operator command {cmd!r} not echoed (attempt {n + 1})")
    raise TimeoutError(f"operator command {cmd!r} never reached the MVS console")


def ufsd_start(h, checks, data, key, timeout=240):
    """S UFSD exactly once (review R105-3), then READY on new lines. A start
    is never resent: no console state proves an unanswered S UFSD was
    discarded rather than delayed, so a second one could start UFSD twice.
    The caller enters it on an idle console (console_cmd above, or after
    P UFSD has ended UFSD). If READY does not come, the check fails closed
    and the record says whether MVS echoed the command."""
    checks["c_ufsd_up"] = False
    mark = len(h.console)
    h.send("/S UFSD")
    data[key + "_sent"] = 1
    try:
        line = og.console_new(h, og.UFSD_READY + r"|UFSD0\d\dE", timeout, mark)
    except TimeoutError:
        echoed = any(re.search(echo_rx("S UFSD"), l) for l in h.console[mark:])
        data[key] = (f"no READY within {timeout}s; MVS echo of S UFSD "
                     f"{'seen' if echoed else 'not seen'}; not resent (R105-3)")
        return
    data[key] = line
    checks["c_ufsd_up"] = re.search(og.UFSD_READY, line) is not None


def ufsd_restart(h, checks, data):
    ufsd_start(h, checks, data, "ufsd_restart")


def ufsd_abends(window):
    """Console lines that may show a UFSD ABEND (OSE-006 pattern), with no
    exemption (review R105-1): every IEA995I symptom dump counts, also one
    near the deliberate abendt U0042, which has produced no console line in
    any run so far. If abendt ever does, the check fails and a person
    decides; it never passes by guessing whose dump it was."""
    return [l for l in window if re.search(ug.UFSD_ABEND, l)]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--phase", type=int, choices=(1, 2), required=True)
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, help="phase 1: OSELOAD.xmit")
    a.add_argument("--expect", type=Path, help="phase 2: phase 1's result.json")
    a.add_argument("--volume", default="PUB000", help="RECEIVE VOLUME()")
    args = a.parse_args()
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    secrets = [ap, os.environ.get("GUEST_PASS", "")]
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    tso = guestjob.load("tso_smoke", LIB / "tso-smoke.py")
    dsn = f"{au}.OSE.LOAD"
    phase = args.phase
    result = {"phase": phase, "dsn": dsn, "admin": au, "label": "single-user lab only"}
    checks, data = {}, {}
    expect = {}
    if phase == 1:
        xmit = args.xmit.read_bytes()
        result["xmit_sha256"] = hashlib.sha256(xmit).hexdigest()
        print(f"xmit {args.xmit} sha256 {result['xmit_sha256']}")
    else:
        p1 = json.loads(args.expect.read_text(encoding="utf-8"))
        expect = p1.get("data", {}).get("keep_sha256", {})
        result["expect_from"] = str(args.expect)
        result["expect"] = expect
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    clear = []
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        data["prt1_sent"] = console_cmd(h, "$S PRT1")   # echoed before S UFSD (R105-3)
        mark = len(h.console)
        if phase == 1:
            values = {"USER": au, "PASS": ap, "HLQ": au, "VOLUME": args.volume}
            good, text = guestjob.run_job(smoke, h, args.mvsce, "OSEODEP", og.deploy_deck(xmit, values),
                                          {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                           "CLEANUP": "0000"}, result)
            members = og.hello.members_listed(text, dsn)
            for _ in range(30):         # run 1: step RCs print before SYSTSPRT
                if members:
                    break
                time.sleep(2)
                members = og.hello.members_listed(guestjob.printer_text(args.mvsce), dsn)
            data["members"] = members
            checks["deploy"] = good and {"OMVS", "OMVST", "OSEJSCB", "HELLO", "ABENDT"} <= set(members)
        operator("ufsd-start", lambda: ufsd_start(h, checks, data, "ufsd_start"), data)
        if checks.get("c_ufsd_up") and (phase == 2 or checks.get("deploy")):
            if phase == 1:
                clear.append(tso_session(tso, ev, h, secrets, "s1", au, ap,
                                         lambda s: p1_session_1(s, dsn, checks, data), data))
                clear.append(tso_session(tso, ev, h, secrets, "s2", au, ap,
                                         lambda s: p1_session_2(s, dsn, checks, data, h), data))
                ck = {}
                operator("ufsd-restart", lambda: ufsd_restart(h, ck, data), data)
                data["ufsd_restart_up"] = ck.get("c_ufsd_up")
                if ck.get("c_ufsd_up"):
                    clear.append(tso_session(tso, ev, h, secrets, "s3", au, ap,
                                             lambda s: p1_session_3(s, dsn, checks, data), data))
                else:
                    checks["m1_ufsd_restart_works"] = False
            else:
                clear.append(tso_session(tso, ev, h, secrets, "s4", au, ap,
                                         lambda s: p2_session(s, dsn, checks, data, expect), data))
        if checks.get("c_ufsd_up") and data.get("ufsd_restart_up") is not False:   # run 1: always stop
            operator("ufsd-stop", lambda: ufsd_stop(h, data, "ufsd_stop"), data)
        checks["m1_jscbauth_clear"] = bool(clear) and all(clear)
        h._poll()
        window = h.console[mark:]
        data["ufsd_abend_lines"] = [oc.redact(l, secrets) for l in ufsd_abends(window)]
        checks["m1_no_ufsd_abend"] = not data["ufsd_abend_lines"]
        data["console_abend_lines"] = [oc.redact(l, secrets) for l in window
                                       if re.search(r"ABEND|IEA995I|IEF450I", l)]
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        print(f"ERROR {e}", file=sys.stderr)
    finally:
        rc = h.stop()
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        checks["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        ok, missing_checks, failed = verdict(phase, checks)
        data["resources"] = og.RESOURCES
        result.update(checks=checks, data=data, missing=missing_checks, failed=failed, ok=ok,
                      hercules_rc=rc, shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(oc.redact(guestjob.printer_text(args.mvsce), secrets), encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k, why in REQUIRED[phase].items():
            print(f"CHECK {k} ({why}): {checks.get(k, 'MISSING')}")
        print(f"phase{phase}: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
