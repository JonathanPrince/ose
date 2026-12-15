"""OSE-101 guest acceptance 1-3 for the OMVS shell skeleton (single-user lab only).

Runs inside the pinned tools image (tests/guest/omvs/run.sh starts it through
guest_run) in the MVSCE/ directory of a leased, disposable DASD volume. One IPL:

  deploy    MVSCE01 (ADMIN) job OSEODEP: OSELOAD.xmit -> MVSCE01.OSE.LOAD
            (members OMVS, OMVST, OSEJSCB), confirmed by LISTDS
  session A TSO as MVSCE01 (ADMIN, holds SVC244 READ):
            probe; OMVS start/prompt/exit; five more starts, then a probe
            whose task count and largest free block are compared (R101-3);
            exit 7; unknown command; bad exit operand; hooks absent in OMVS;
            OMVST _echo, _jscb, _auth; attention (PA1); _abend (recovered);
            _abendx (unrecovered, measured); next OMVS start clears it;
            _staxfail (exit left queued; PA1 at READY afterwards) and
            _clearfail (the failure ends of R101-2 and R101-1); OMVST
            CALLed with _nostax must refuse to start (R101-6)
            (OSEJSCB probe after every case: bit, tasks, storage)
  session C TSO as MVSCE01 again, after session A's LOGOFF: probe (the
            LOGOFF remedy that the _clearfail message tells the user to use)
  session B TSO as MVSCE02 (no SVC244 grant): probe; OMVS refuses file
            access; OMVST _auth gains nothing; no ABEND
  session E OSE-103, TSO as MVSCE01: OMVST _status (TCBJLB, modules run);
            hello, /bin/hello 7 (exit status shown), other spellings of the
            path, arguments naming other modules; REFUSED words never reach
            LINK; br14 (IEFBR14, only in the link list) fails S806; abendt
            ABENDs U0042 and the shell goes on; osejscb reads JSCBAUTH while
            it runs; a copy already loaded is refused; LOAD follows the
            directory entry (_swap); probe at READY; the production OMVS has
            hello only
  4b        OSE-103: batch job OSEX103U as MVSCE02 tries to replace OMVS and
            HELLO in the OSE library; RAKF must refuse both (S913)
  session F TSO as MVSCE01: OMVS hello still works (nothing was replaced)
  UFSD      OSE-104: S UFSD (the baseline's UFS, /tmp read-write)
  session G OSE-104, TSO as MVSCE01: every built-in with its exact output
            and exit status (_rc), success and error paths; cp of a binary
            file (sha256 of both sides); export, and ENVT reading the
            variables through getenv() and failing to change them; JSCBAUTH
            clear at READY. UFSD's own session count (F UFSD,SESSIONS) is
            back at its start value after exit. Review R104-1: the session
            close refused authorization (_termauthfail) or ABENDing
            (_termabend) must not return to READY normally (U3905), with
            JSCBAUTH clear, and UFSD shows the session still open. After
            LOGOFF, F UFSD,SESSIONS PRUNE (recorded), then P UFSD.
  (session B also checks that a file built-in is refused without the grant)
  shutdown  clean, as OSE-003 requires

The scenario is the OSE-101 card's acceptance 1, 2, 2a and 3; omvscheck.REQUIRED
maps each check to its item. Reuses Herc/IPL_SEQUENCE/shutdown_check from
scripts/lib/mvs-smoke.py and S3270 from scripts/lib/tso-smoke.py unchanged.
Credentials come from the environment and are redacted from every saved file.
Exit 0 only if every required check passed and the shutdown was clean.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import subprocess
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


guestjob = _load("guestjob", LIB / "guestjob.py")
oc = _load("omvscheck", HERE / "omvscheck.py")
hello = _load("hello_guest", ROOT / "tests" / "guest" / "hello" / "hello_guest.py")

READY = r"^\s*READY\s*$"
PROMPT = r"^\s*\$\s*$"          # TSO shows TPUT lines from column 2
MORE = r"\*\*\*\s*$"


def deploy_deck(xmit: bytes, values: dict) -> bytes:
    if len(xmit) % guestjob.CARD:
        raise ValueError(f"XMIT length {len(xmit)} is not a multiple of {guestjob.CARD}")
    records = [xmit[i:i + guestjob.CARD] for i in range(0, len(xmit), guestjob.CARD)]
    head, tail = (HERE / "deploy.jcl").read_text(encoding="ascii").split("\n{XMIT}\n")
    vals = dict(values, DLM=guestjob.choose_dlm(records))
    return b"".join(guestjob.jcl_cards(guestjob.fill(head, vals)) + records
                    + guestjob.jcl_cards(guestjob.fill(tail, vals)))


# The s3270 host code page of every OSE TSO session: decision F2 (b), CP037
# with no conversion (OSE-210, 2026-12-14; probe G-CP run
# 20261214T073331Z-64393: cc370 literals are CP037, and only s3270 cp037
# shows and types them as written). s3270's default, "bracket", shows
# cc370's [ ] as Y-acute and diaeresis.
CODE_PAGE = "cp037"


def cp_s3270(tso, cp=CODE_PAGE):
    """tso.S3270 (scripts/lib/tso-smoke.py, vendored, not edited) started
    with -codepage (cp); the same methods otherwise."""
    base = tso.S3270

    class S3270(base):
        def __init__(self, log):          # noqa: D401 - same contract as the base
            self.p = subprocess.Popen(["s3270", "-utf8", "-codepage", cp], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.log = log.open("w", encoding="utf-8")

    return S3270


class Tso:
    """One TSO session over s3270 in code page (cp); every screen it waits
    on is saved, redacted."""

    def __init__(self, tso, ev: Path, tag: str, secrets, cp=CODE_PAGE):
        self.t = cp_s3270(tso, cp)(ev / f"{tag}-s3270.log")
        self.ev, self.tag, self.secrets, self.n = ev, tag, secrets, 0
        self.transcript = []

    def snap(self, label):
        scr = self.t.screen()
        self.n += 1
        text = oc.redact(scr, self.secrets)
        (self.ev / f"{self.tag}-{self.n:02d}-{label}.txt").write_text(text + "\n", encoding="utf-8")
        self.transcript.append(f"--- {label}\n{text}")
        return text

    def wait(self, pattern, label, timeout=60, fail=True):
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(2)
            self.t.do("Wait(3,Output)")
            scr = self.t.screen()
            if re.search(pattern, scr, re.M):
                return self.snap(label)
            if re.search(MORE, scr, re.M):
                self.t.do("Enter()")
        self.snap(label + "-timeout")
        if fail:
            raise TimeoutError(f"{self.tag} {label}: no {pattern!r} within {timeout}s")
        return None

    def send(self, text, clear=False):
        if clear:
            self.t.do("Clear()")
        self.t.do(f'String("{text}")')
        self.t.do("Enter()")

    def logon(self, user, pw):
        ok = False
        for _ in range(60):
            ok, _ = self.t.do("Connect(127.0.0.1:3270)")
            if ok:
                break
            time.sleep(5)
        if not ok:
            raise RuntimeError("cannot connect to 127.0.0.1:3270")
        self.t.do("Wait(60,InputField)")
        self.t.do("Enter()")
        self.wait(r"TSO Logon ===>", "vtam-logon")
        self.t.do(f'String("LOGON {user}/{pw}")', secret=True)
        self.t.do("Enter()")
        self.wait(READY, "ready", timeout=120)

    def logoff(self):
        try:
            # a step that failed may leave the shell running: leave it first,
            # or LOGOFF is read as a shell command (OSE-103 run 2)
            lines = [l for l in self.t.screen().split("\n") if l.strip()]
            if lines and re.match(PROMPT, lines[-1]):
                self.send("exit")
                self.wait(READY, "logoff-exit-shell", timeout=60, fail=False)
            self.send("LOGOFF", clear=True)
            self.wait(r"IKJ56470I|TSO Logon ===>|CLEAR the screen or hit ENTER", "logoff", timeout=60, fail=False)
        finally:
            self.t.close()


SHELLS = ("OMVS", "OMVST")


def call(s: Tso, dsn, member, label, until, timeout=60, parm=None):
    """CALL a member. OSE-210 (design 2026-12-12 §9): the shell starts in
    full screen unless told LINEMODE, and these line-mode suites drive a
    TGET/TPUT line-mode shell, so OMVS and OMVST get 'LINEMODE' unless parm
    says otherwise (parm "" for none)."""
    if parm is None:
        parm = "LINEMODE" if member in SHELLS else ""
    s.send(f"CALL '{dsn}({member})'" + (f" '{parm}'" if parm else ""), clear=True)
    return s.wait(until, label, timeout)


RESOURCES = {}       # probe label -> oc.last_resources(), saved into result.json


def probe(s: Tso, dsn, label, fail=True):
    """CALL OSEJSCB and return (bit, testauth) or None; keeps the full line."""
    s.send(f"CALL '{dsn}(OSEJSCB)'", clear=True)
    scr = s.wait(r"OSEJSCB JSCBAUTH=\d[\s\S]*OSEJSCB-ADDR[\s\S]*^\s*READY\s*$", f"probe-{label}", 60, fail=False)
    if scr is None:
        if "ENDED DUE TO ERROR+" in s.t.screen():
            s.send("?")             # TSO's second-level message: the ABEND code
            s.wait(READY, f"probe-{label}-why", 30, fail=False)
        if fail:
            raise TimeoutError(f"{s.tag} probe-{label}: no OSEJSCB line")
        scr = s.wait(READY, f"probe-{label}-ready", 30, fail=False) or ""
    RESOURCES[label] = oc.last_resources(scr)
    return oc.last_probe(scr)


def shell_cmd(s: Tso, text, label, until, timeout=45):
    # a full screen ends in "***": the next Enter only clears it, so text typed
    # there is lost (OSE-103 run 1). Clear it first.
    for _ in range(3):
        if not re.search(MORE, s.t.screen(), re.M):
            break
        s.t.do("Enter()")
        time.sleep(2)
    s.send(text)
    scr = s.wait(until, label, timeout)
    time.sleep(1)               # let the prompt TPUT finish before the next input
    return scr


def session_admin(s: Tso, dsn, checks, data):
    p = probe(s, dsn, "baseline")
    data["probe_baseline"] = p
    checks["baseline_clear"] = p is not None and p[0] == 0

    # 1: start, prompt, exit; JSCBAUTH clear afterwards
    scr = call(s, dsn, "OMVS", "omvs-start", PROMPT)
    banner = "SINGLE-USER LAB ONLY" in scr and "file access available" in scr
    scr = shell_cmd(s, "exit", "omvs-exit", READY)
    checks["start_prompt_exit"] = banner and oc.exit_codes(scr)[-1:] == [0]
    p = probe(s, dsn, "after-exit")
    data["probe_after_exit"] = p
    checks["exit_clear"] = p is not None and p[0] == 0

    good = 0
    for i in range(5):
        call(s, dsn, "OMVS", f"repeat-{i}-start", PROMPT)
        scr = shell_cmd(s, "exit", f"repeat-{i}-exit", READY)
        good += oc.exit_codes(scr)[-1:] == [0] and not re.search(r"ABEND|IKJ56641I|IEA\d+", scr)
    checks["repeat_starts"] = good == 5
    data["probe_after_repeats"] = probe(s, dsn, "after-repeats")

    call(s, dsn, "OMVS", "cmds-start", PROMPT)
    scr = shell_cmd(s, "frobnicate", "cmd-unknown", r"frobnicate: command not found")
    checks["unknown_command"] = True
    scr = shell_cmd(s, "exit abc", "cmd-badexit", r"exit: operand must be a number")
    checks["bad_exit_operand"] = True
    scr = shell_cmd(s, "_jscb", "cmd-hook-in-omvs", r"_jscb: command not found")
    checks["hooks_absent_in_omvs"] = "OMVST" not in scr
    scr = shell_cmd(s, "exit 7", "cmd-exit7", READY)
    checks["exit_code_7"] = oc.exit_codes(scr)[-1:] == [7]

    # test build: echo, state, authorization held then cleared
    call(s, dsn, "OMVST", "hooks-start", PROMPT)
    scr = shell_cmd(s, "_echo Mixed Case  text", "hook-echo", r"OMVST ECHO len=")
    data["echo"] = oc.ECHO.findall(scr)
    shell_cmd(s, "_jscb", "hook-jscb", r"OMVST JSCB JSCBAUTH")
    scr = shell_cmd(s, "_auth", "hook-auth", r"OMVST AUTH-ENDED")
    st = oc.states(scr)
    data["auth_states"] = st
    checks["hook_auth_held_then_cleared"] = (st.get("AUTH-HELD", (0,))[0] == 1
                                             and st.get("AUTH-ENDED", (1,))[0] == 0)
    scr = shell_cmd(s, "exit", "hooks-exit", READY)

    # 2/2a: attention
    call(s, dsn, "OMVST", "attn-start", PROMPT)
    time.sleep(1)
    s.t.do("PA(1)")
    scr = s.wait(r"omvs: attention", "attn-message", timeout=45, fail=False) or ""
    checks["attention_message"] = "omvs: attention" in scr
    scr = s.wait(READY, "attn-ready", timeout=45, fail=False) or ""
    data["attention_end"] = oc.states(scr).get("END")
    p = probe(s, dsn, "after-attention")
    data["probe_after_attention"] = p
    checks["attention_clear"] = p is not None and p[0] == 0

    # 2/2a: ABEND inside the shell's recovery
    call(s, dsn, "OMVST", "abend-start", PROMPT)
    scr = shell_cmd(s, "_abend", "abend", READY, timeout=60)
    m = oc.RECOVERED.search(scr)
    data["abend_recovered"] = m.groups() if m else None
    data["abend_states"] = oc.states(scr)
    checks["abend_recovered_message"] = bool(m) and m.group(2) == "3901"
    checks["abend_recovered_verified_message"] = oc.CLEARED in scr and oc.exit_codes(scr)[-1:] == [134]
    p = probe(s, dsn, "after-recovered-abend")
    data["probe_after_recovered_abend"] = p
    checks["abend_recovered_clear"] = p is not None and p[0] == 0

    # 2a: ABEND that bypasses the shell's recovery (measured, either result recorded)
    call(s, dsn, "OMVST", "abendx-start", PROMPT)
    scr = shell_cmd(s, "_abendx", "abendx", READY, timeout=90)
    st = oc.states(scr)
    data["abendx_states"] = st
    data["abendx_screen_abend_lines"] = [l.strip() for l in scr.split("\n") if re.search(r"ABEND|IKJ\d+I|IEA\d+", l)]
    checks["abendx_held_before_abend"] = st.get("ABENDX-HELD", (0,))[0] == 1
    checks["abendx_ready"] = True
    p = probe(s, dsn, "after-unrecovered-abend")
    data["probe_after_unrecovered_abend"] = p          # the open lab risk: recorded, not required
    # whatever was left, the next shell start must clear it
    call(s, dsn, "OMVS", "clear-start", PROMPT)
    shell_cmd(s, "exit", "clear-exit", READY)
    p = probe(s, dsn, "after-next-start")
    data["probe_after_next_start"] = p
    checks["next_start_clears"] = p is not None and p[0] == 0

    # R101-2: a failed STAX cancel must not end normally. The test build skips
    # the cancel, so the exit (CVTBRET) is still queued when U3904 ends the
    # task; PA1 at READY must then do no harm, and the session must still work.
    call(s, dsn, "OMVST", "staxfail-start", PROMPT)
    scr = shell_cmd(s, "_staxfail", "staxfail", READY, timeout=90)
    data["staxfail_states"] = oc.states(scr)
    data["staxfail_screen_lines"] = [l.strip() for l in scr.split("\n") if re.search(r"omvs:|ENDED|ABEND", l)]
    checks["staxfail_caught"] = oc.fatal_end_ok(scr, auth_set=False, stax_rc=99)
    p = probe(s, dsn, "after-staxfail")
    data["probe_after_staxfail"] = p
    checks["staxfail_clear"] = p is not None and p[0] == 0
    time.sleep(1)
    s.t.do("PA(1)")
    time.sleep(5)
    pa1 = s.snap("staxfail-pa1-at-ready")
    p = probe(s, dsn, "after-staxfail-pa1", fail=False)
    data["probe_after_staxfail_pa1"] = p
    checks["staxfail_pa1_safe"] = (p is not None and p[0] == 0
                                   and not re.search(r"ABEND|IEA\d+|ENDED DUE TO ERROR", pa1))

    # R101-6: no attention exit, no shell
    s.send(f"CALL '{dsn}(OMVST)' '_nostax'", clear=True)
    scr = s.wait(READY, "nostax", timeout=60)
    m = oc.NOSTAX.search(scr)
    data["nostax"] = m.group(1) if m else None
    checks["nostax_refused"] = (bool(m) and oc.exit_codes(scr)[-1:] == [1]
                                and not re.search(PROMPT, scr, re.M))

    # R101-1: a clear that leaves JSCBAUTH set must not end normally. The
    # session may stay authorized afterwards; session C checks the LOGOFF.
    call(s, dsn, "OMVST", "clearfail-start", PROMPT)
    scr = shell_cmd(s, "_clearfail", "clearfail", READY, timeout=90)
    data["clearfail_states"] = oc.states(scr)
    data["clearfail_screen_lines"] = [l.strip() for l in scr.split("\n") if re.search(r"omvs:|ENDED|ABEND", l)]
    checks["clearfail_caught"] = (oc.states(scr).get("CLEARFAIL-HELD", (0,))[0] == 1
                                  and oc.fatal_end_ok(scr, auth_set=True))
    data["probe_after_clearfail"] = probe(s, dsn, "after-clearfail", fail=False)   # recorded only

    stable = ("baseline", "after-exit", "after-repeats", "after-attention", "after-recovered-abend",
              "after-unrecovered-abend", "after-next-start", "after-staxfail", "after-staxfail-pa1")
    checks["resources_stable"] = oc.resources_stable({k: RESOURCES.get(k) for k in stable}, "baseline")


def session_relogon(s: Tso, dsn, checks, data):
    p = probe(s, dsn, "after-relogon")
    data["probe_after_relogon"] = p
    checks["logoff_clears"] = p is not None and p[0] == 0


def session_user(s: Tso, dsn, checks, data):
    p = probe(s, dsn, "u-baseline")
    data["u_probe_baseline"] = p
    scr = call(s, dsn, "OMVS", "u-omvs-start", PROMPT)
    checks["mvsce02_refused_message"] = "file access refused" in scr and "no SVC 244 grant" in scr
    # OSE-104: a file built-in needs the grant; without it the shell says so
    # and never calls the file layer
    scr = shell_cmd(s, "ls /", "u-ls", r"ls: file access refused")
    checks["c_no_grant_refused"] = " ls: file access refused: this user has no SVC 244 grant" in scr
    scr = shell_cmd(s, "exit", "u-omvs-exit", READY)
    no_abend = not re.search(r"ABEND|IKJ56641I", scr)
    call(s, dsn, "OMVST", "u-hooks-start", PROMPT)
    scr = shell_cmd(s, "_auth", "u-hook-auth", r"OMVST AUTH-ENDED")
    st = oc.states(scr)
    data["u_auth_states"] = st
    scr2 = shell_cmd(s, "exit", "u-hooks-exit", READY)
    no_abend = no_abend and not re.search(r"ABEND|IKJ56641I", scr + scr2)
    p = probe(s, dsn, "u-after")
    data["u_probe_after"] = p
    checks["mvsce02_no_authority"] = (st.get("AUTH-HELD", (1,))[0] == 0 and p is not None and p[0] == 0)
    checks["mvsce02_no_abend"] = no_abend


# ------------------------------------------------------------------ OSE-103
# Words that must never reach LINK (acceptance 2, 4a): case, data set and
# member syntax, an "assignment", a trailing slash, an unregistered name.
REFUSED = ["HELLO", "IEFBR14", "'SYS1.LINKLIB(IEFBR14)'", "hello(IEFBR14)", "/sys1/linklib/iefbr14",
           "PATH=/sys1", "/bin/hello/", "/bin/HELLO", "env", "/tmp/hello"]


# OSE-209 (decision P1 (a)): a typed external command is a one-stage
# foreground job (ose_spawn), no longer an on-task ext_run. Oracle changes,
# each for that reason: a refusal is reported as the spawn path reports it
# ("<word>: not started: <reason>"), _status REFUSED is the spawn's errno
# (EACCES 13 for the OSE-103 refusals; LOADCODE is not available, 000); a
# command word's quotes are removed before the lookup, as POSIX does, so the
# "command not found" message names the unquoted word; and ose_spawn adds
# PWD to the child's environment (OSE-203 R203-9), so envt imports one
# variable more.
EACCES = 13


def unquoted(word):
    return word.replace("'", "").replace('"', "")


def status(s: Tso, label):
    scr = shell_cmd(s, "_status", label, r"OMVST STATUS RUNS=")
    return oc.last_status(scr)


def session_ext(s: Tso, dsn, checks, data):
    """OSE-103 as MVSCE01: registered commands run, nothing else is LINKed."""
    call(s, dsn, "OMVST", "x-start", PROMPT)
    st = status(s, "x-status-0")
    data["x_status_0"] = st
    checks["x_library_dcb"] = st is not None and st["jlb"] != "000000" and st["runs"] == 0

    # 1: hello runs, prints, and its exit status is shown when not 0
    scr = shell_cmd(s, "hello", "x-hello", r"OSE-004 HELLO RC=0")
    st = status(s, "x-status-hello")
    data["x_status_hello"] = st
    ok1 = st is not None and st["runs"] == 1 and st["rc"] == 0 and st["abend"] == "000000"
    scr = shell_cmd(s, "/bin/hello 7", "x-hello7", r"/bin/hello: exit status 7")
    checks["x_hello_runs"] = ok1 and "OSE-004 HELLO RC=7" in scr
    checks["x_exit_status_shown"] = "/bin/hello: exit status 7" in scr

    # 4a: other spellings of the same path run the same module; arguments that
    # name other modules are only arguments
    shell_cmd(s, "/bin/../bin/./hello 11", "x-dotdot", r"OSE-004 HELLO RC=11")
    shell_cmd(s, "../../bin/hello 13", "x-relative", r"OSE-004 HELLO RC=13")
    scr = shell_cmd(s, "hello 12 IEFBR14 'SYS1.LINKLIB(IEFBR14)' /bin/br14", "x-args", r"OSE-004 HELLO RC=12")
    st = status(s, "x-status-args")
    data["x_status_args"] = st
    # five LINKs so far: hello, 7, 11, 13, 12
    checks["x_args_do_not_redirect"] = (st is not None and st["runs"] == 5 and st["rc"] == 12
                                        and st["load_code"] == "000")

    # 2/4a: unregistered words never reach LINK
    con0 = len(s.herc.console)
    seen = []
    for i, w in enumerate(REFUSED):
        scr = shell_cmd(s, w, f"x-refused-{i}", re.escape(f"{unquoted(w)}: {oc.NOT_FOUND}"), timeout=30)
        seen.append(w)
    st = status(s, "x-status-refused")
    data["x_status_refused"] = st
    window = s.herc.console[con0:]
    data["x_refused_console"] = [l for l in window if re.search(r"806|CSV\d+|IEW\d+|ABEND", l)]
    checks["x_refused_no_link"] = (seen == REFUSED and st is not None and st["runs"] == 5
                                   and not data["x_refused_console"])

    # 2: a registered module that is not in the OSE library is not taken from
    # anywhere else (IEFBR14 is a system module): BLDL against the library
    # refuses it and no LINK is issued (run 2: LINK with the DCB alone ran it)
    con0 = len(s.herc.console)
    scr = shell_cmd(s, "br14", "x-br14", r"br14: not started: module not in the OSE library")
    st = status(s, "x-status-br14")
    data["x_status_br14"] = st
    data["x_br14_console"] = [l for l in s.herc.console[con0:] if re.search(r"806|CSV\d+|IEFBR14|ABEND", l)]
    checks["x_no_linklist_fallback"] = (st is not None and st["runs"] == 5 and st["refused"] == EACCES
                                        and not data["x_br14_console"])

    # 3: a module that ABENDs returns to the shell, which goes on
    scr = shell_cmd(s, "abendt", "x-abendt", r"abendt: ended by ABEND U0042", timeout=60)
    abend_seen = "ABENDT START" in scr
    scr = shell_cmd(s, "hello 21", "x-after-abend", r"OSE-004 HELLO RC=21")
    st = status(s, "x-status-abend")
    data["x_status_abend"] = st
    checks["x_abend_reported_shell_survives"] = abend_seen and st is not None and st["rc"] == 21

    # review R103-1: the shell runs only the copy it fetched itself. After a run
    # no copy stays loaded; with a copy of the same name already in the job pack
    # area (here loaded by the test hook) the command is refused, not run.
    scr = shell_cmd(s, "_jpa HELLO", "x-jpa-after-runs", r"OMVST JPA HELLO FOUND=")
    j0 = oc.last_jpa(scr)
    data["x_jpa_after_runs"] = j0
    checks["x_unloaded_after_run"] = j0 is not None and j0[1] == 0
    scr = shell_cmd(s, "_preload HELLO", "x-preload", r"OMVST PRELOAD HELLO EPA=")
    data["x_preload"] = [l.strip() for l in scr.split("\n") if "OMVST PRELOAD" in l][-1:]
    scr = shell_cmd(s, "_jpa HELLO", "x-jpa-preloaded", r"OMVST JPA HELLO FOUND=[12]")
    j1 = oc.last_jpa(scr)
    data["x_jpa_preloaded"] = j1
    scr = shell_cmd(s, "hello 61", "x-hello-preloaded",
                    r"hello: not started: a module of that name is already loaded")
    ran61 = "HELLO RC=61" in scr
    st = status(s, "x-status-preloaded")
    data["x_status_preloaded"] = st
    scr = shell_cmd(s, "_unload HELLO", "x-unload", r"OMVST UNLOAD HELLO RC=")
    unload_ok = "OMVST UNLOAD HELLO RC=0" in scr
    scr = shell_cmd(s, "hello 62", "x-hello-after-unload", r"OSE-004 HELLO RC=62")
    st2 = status(s, "x-status-after-unload")
    data["x_status_after_unload"] = st2
    checks["x_loaded_copy_refused"] = (j1 is not None and j1[1] in (1, 2) and not ran61 and st is not None
                                       and st["refused"] == EACCES and st["runs"] == 7 and unload_ok
                                       and st2 is not None and st2["runs"] == 8 and st2["rc"] == 62)

    # review R103-1 round r2: the LOAD is bound to the BLDL directory entry
    # (DE=), not to the name. _swap gives the next HELLO entry OSEJSCB's TTR
    # and user data; if LOAD fetches by the entry, OSEJSCB's code runs under
    # the name HELLO and HELLO's does not. The swap is one-shot: the next
    # hello is HELLO again, and no copy stays loaded.
    scr = shell_cmd(s, "_swap HELLO OSEJSCB", "x-swap", r"OMVST SWAP HELLO OSEJSCB RC=")
    swap_ok = "OMVST SWAP HELLO OSEJSCB RC=0" in scr
    scr = shell_cmd(s, "hello 63", "x-hello-swapped", r"OSEJSCB-ADDR|HELLO RC=63|hello: ")
    data["x_hello_swapped"] = [l.strip() for l in scr.split("\n")
                               if "OSEJSCB" in l or "HELLO" in l or l.strip().startswith("hello:")][-4:]
    tail = scr[scr.rfind("OMVST SWAP HELLO OSEJSCB"):] if "OMVST SWAP HELLO OSEJSCB" in scr else scr
    ran_other = oc.last_probe(tail) is not None and "OSEJSCB-ADDR" in tail
    ran_hello63 = "HELLO RC=63" in scr
    st3 = status(s, "x-status-swapped")
    data["x_status_swapped"] = st3
    scr = shell_cmd(s, "hello 64", "x-hello-after-swap", r"OSE-004 HELLO RC=64")
    hello64 = "OSE-004 HELLO RC=64" in scr
    st4 = status(s, "x-status-after-swap")
    data["x_status_after_swap"] = st4
    scr = shell_cmd(s, "_jpa HELLO", "x-jpa-after-swap", r"OMVST JPA HELLO FOUND=")
    j2 = oc.last_jpa(scr)
    data["x_jpa_after_swap"] = j2
    checks["x_load_bound_to_entry"] = (swap_ok and ran_other and not ran_hello63
                                       and st3 is not None and st3["runs"] == 9 and st3["rc"] == 0
                                       and st3["refused"] == 0
                                       and hello64 and st4 is not None and st4["runs"] == 10
                                       and st4["rc"] == 64 and j2 is not None and j2[1] == 0)

    # 6: JSCBAUTH while a command runs (the command reads it) and at READY after
    scr = shell_cmd(s, "osejscb", "x-osejscb", r"OSEJSCB-ADDR")
    p = oc.last_probe(scr)
    data["x_probe_in_command"] = p
    checks["x_jscbauth_clear_in_command"] = p is not None and p[0] == 0
    scr = shell_cmd(s, "exit", "x-exit", READY)
    p = probe(s, dsn, "x-after-commands")
    data["x_probe_at_ready"] = p
    checks["x_jscbauth_clear_at_ready"] = p is not None and p[0] == 0 and oc.exit_codes(scr)[-1:] == [0]

    # the production shell: hello only
    call(s, dsn, "OMVS", "x-omvs-start", PROMPT)
    shell_cmd(s, "hello 31", "x-omvs-hello", r"OSE-004 HELLO RC=31")
    absent = True
    for w in ("osejscb", "abendt", "br14", "_status"):
        scr = shell_cmd(s, w, f"x-omvs-{w.strip('_')}", re.escape(f"{w}: {oc.NOT_FOUND}"), timeout=30, )
        absent = absent and f"{w}: {oc.NOT_FOUND}" in scr
    shell_cmd(s, "exit", "x-omvs-exit", READY)
    checks["x_test_entries_absent_in_omvs"] = absent


UPDATE_JOB = """//OSEX103U JOB (OSE),'OSE-103 4B',CLASS=A,MSGCLASS=A,
//             MSGLEVEL=(1,1),USER={USER},PASSWORD={PASS}
//* OSE-103 acceptance 4b: an ordinary user tries to replace the shell
//* (which carries the registry) and a registered module in the OSE
//* library. RAKF must refuse both (pinned profiles: DATASET * READ).
//UPDHELLO EXEC PGM=IEBGENER
//SYSPRINT DD  SYSOUT=*
//SYSIN    DD  DUMMY
//SYSUT1   DD  *
OSE-103 4B
/*
//SYSUT2   DD  DSN={DSN}(HELLO),DISP=SHR
//UPDOMVS  EXEC PGM=IEBGENER,COND=EVEN
//SYSPRINT DD  SYSOUT=*
//SYSIN    DD  DUMMY
//SYSUT1   DD  *
OSE-103 4B
/*
//SYSUT2   DD  DSN={DSN}(OMVS),DISP=SHR
//
"""


def update_attempt(smoke, h, mvsce, user, pw, dsn, data, checks):
    """4b: MVSCE02 tries to update the registry carrier OMVS and HELLO."""
    job = "OSEX103U"
    mark = len(h.console)
    deck = b"".join(guestjob.jcl_cards(guestjob.fill(UPDATE_JOB, {"USER": user, "PASS": pw, "DSN": dsn})))
    guestjob.submit_ebcdic(deck)
    h.wait(rf"\$HASP395\s+{job}\s+ENDED", 300)
    text, rcs, fails = "", [], []
    for _ in range(30):
        text = guestjob.printer_text(mvsce)
        rcs = smoke.step_rcs(mvsce / "printers" / "prt00e.txt", job)
        fails = guestjob.job_failures(text, job)
        if len(rcs) + len(fails) >= 2:
            break
        time.sleep(2)
    cons = [l for l in h.console[mark:] if re.search(rf"{job}|ICH408I|RAKF|IEC\d+I|913", l)]
    data["x_update_job"] = {"step_rcs": rcs, "failures": fails, "console": cons}
    print(f"{job}: rcs {rcs} failures {fails}")
    refused = [f for f in fails if "913" in f]
    checks["x_mvsce02_update_refused"] = (not any(c == "0000" for _, c in rcs) and len(refused) == 2)


# ------------------------------------------------------------------ OSE-104
UFSD_READY = r"UFSD001I UFSD .* READY"
UFSD_DOWN = r"UFSD099I UFSD SHUTDOWN COMPLETE"
D104 = "/tmp/t4"
BIN_SIZE = 70000


def cmd_lines(s: Tso, cmd, label, timeout=60):
    """Type one shell command; return its output lines (the leading blank of
    TPUT lines removed) between the typed line and the next prompt, or None.
    Screens that end in *** are collected and continued."""
    for _ in range(3):
        if not re.search(MORE, s.t.screen(), re.M):
            break
        s.t.do("Enter()")
        time.sleep(2)
    s.send(cmd.replace('"', '\\"'))        # s3270 String("..."): quote the quotes
    pages = []
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1)
        s.t.do("Wait(3,Output)")
        lines = [l.rstrip() for l in s.t.screen().split("\n")]
        while lines and not lines[-1]:
            lines.pop()
        if lines and re.search(MORE, lines[-1]):
            pages.append(lines[:-1])
            s.t.do("Enter()")
            continue
        seen = [l for p in pages for l in p] + lines
        # the typed line; after a *** page TSO shows it again with a leading blank
        idx = [i for i, l in enumerate(seen) if l in (cmd, " " + cmd)]
        if idx and len(seen) > idx[-1] + 1 and seen[-1].strip() == "$":
            s.snap(label)
            time.sleep(0.5)
            return [l[1:] if l.startswith(" ") else l for l in seen[idx[-1] + 1:-1]]
    s.snap(label + "-timeout")
    return None


def run_rc(s: Tso, cmd, label):
    """The command's output lines and its exit status (OMVST _rc)."""
    out = cmd_lines(s, cmd, label)
    rc_out = cmd_lines(s, "_rc", label + "-rc")
    m = re.fullmatch(r"OMVST RC=(-?\d+)", rc_out[-1]) if rc_out else None
    return out, (int(m.group(1)) if m else None)


def console_new(h, pattern, timeout, after):
    """The first console line after index `after` that matches; Herc.wait
    would also match lines seen before (an earlier SESSIONS answer)."""
    rx = re.compile(pattern)
    end = time.time() + timeout
    while True:
        for l in h.console[after:]:
            if rx.search(l):
                return l
        if time.time() >= end:
            raise TimeoutError(f"no {pattern!r} on the console within {timeout}s")
        h._poll()
        time.sleep(1)


def ufsd_sessions(h, data, label):
    """UFSD's own count of active sessions (UFSD050I), or None."""
    mark = len(h.console)
    h.send("/F UFSD,SESSIONS")
    try:
        line = console_new(h, r"UFSD050I ACTIVE SESSIONS: (\d+)", 60, mark)
    except TimeoutError:
        data.setdefault("ufsd_sessions", {})[label] = None
        return None
    n = int(re.search(r"UFSD050I ACTIVE SESSIONS: (\d+)", line).group(1))
    data.setdefault("ufsd_sessions", {})[label] = n
    return n


def session_cmds(s: Tso, dsn, checks, data):
    """OSE-104 acceptance 1, 2 and 4 in OMVST, with UFSD up."""
    n0 = ufsd_sessions(s.herc, data, "g-before")
    call(s, dsn, "OMVST", "g-start", PROMPT)
    steps = data["g_steps"] = []

    def step(cmd, label, want_out, want_rc):
        out, rc = run_rc(s, cmd, label)
        good = out == want_out and rc == want_rc
        steps.append({"cmd": cmd, "out": out, "rc": rc, "ok": good})
        if not good:
            print(f"step {label}: {cmd!r} -> {out} rc {rc}; want {want_out} rc {want_rc}")
        return good

    def all_of(results):
        return all(results)                 # every step ran; none short-circuited

    D = D104
    checks["c_pwd"] = all_of([step("pwd", "pwd", ["/"], 0),
                              step("pwd x", "pwd-args", ["pwd: too many arguments"], 1)])
    checks["c_mkdir"] = all_of([
        step(f"mkdir {D}", "mkdir", [], 0),
        step(f"mkdir {D}", "mkdir-exists", [f"mkdir: cannot create directory '{D}': File exists"], 1),
        step("mkdir", "mkdir-none", ["mkdir: missing operand"], 1),
        step("mkdir /tmp/no/x", "mkdir-noparent",
             ["mkdir: cannot create directory '/tmp/no/x': No such file or directory"], 1)])
    checks["c_cd"] = all_of([
        step(f"cd {D}", "cd", [], 0),
        step("pwd", "pwd-after-cd", [D], 0),
        step("cd /nope", "cd-missing", ["cd: /nope: No such file or directory"], 1),
        step("cd a b", "cd-args", ["cd: too many arguments"], 1),
        step("pwd", "pwd-unchanged", [D], 0)])
    made = step("_mkfile f1 3", "mkfile", ["OMVST MKFILE f1 LINES=3"], 0)
    checks["c_cat"] = made and all_of([
        step("cat f1", "cat", ["line 1", "line 2", "line 3"], 0),
        step("cat nofile", "cat-missing", ["cat: nofile: No such file or directory"], 1),
        # OSE-211 U2: "cat" alone now runs /bin/cat (reads the terminal), so the
        # built-in's no-operand message is no longer reachable; U2b: -u accepted
        step("cat -x f1", "cat-badopt", ["cat: invalid option -- 'x'"], 1),
        step("cat -u f1", "cat-u", ["line 1", "line 2", "line 3"], 0),
        step(f"cat {D}", "cat-dir", [f"cat: {D}: Is a directory"], 1)])
    checks["c_ls"] = all_of([
        step("ls", "ls", ["f1"], 0),
        step("ls -a", "ls-a", [".", "..", "f1"], 0),
        step("ls nofile", "ls-missing", ["ls: cannot access 'nofile': No such file or directory"], 2),
        step("ls -l", "ls-opt", ["ls: invalid option -- 'l'"], 2)])

    # acceptance 2: every byte value through cp, compared by sha256
    want = hashlib.sha256(bytes(i & 0xFF for i in range(BIN_SIZE))).hexdigest()
    data["g_bin_sha256"] = want
    made = step(f"_mkbin b1 {BIN_SIZE}", "mkbin", [f"OMVST MKBIN b1 BYTES={BIN_SIZE}"], 0)
    copied = step("cp b1 b2", "cp", [], 0)
    sha1 = step("_sha b1", "sha-b1", [f"OMVST SHA b1 BYTES={BIN_SIZE}", f"OMVST H={want}"], 0)
    sha2 = step("_sha b2", "sha-b2", [f"OMVST SHA b2 BYTES={BIN_SIZE}", f"OMVST H={want}"], 0)
    checks["c_cp_binary"] = made and copied and sha1 and sha2
    checks["c_cp"] = copied and all_of([
        step("cp nofile x", "cp-missing", ["cp: cannot stat 'nofile': No such file or directory"], 1),
        step("cp b1", "cp-one", ["cp: missing destination file operand after 'b1'"], 1),
        step("cp b1 b1", "cp-same", ["cp: 'b1' and 'b1' are the same file"], 1),
        step(f"cp {D} x", "cp-dir", [f"cp: -r not specified; omitting directory '{D}'"], 1),
        step("mkdir d", "mkdir-d", [], 0),
        step("cp f1 d", "cp-todir", [], 0),
        step("ls d", "ls-d", ["f1"], 0),
        step("cat d/f1", "cat-copy", ["line 1", "line 2", "line 3"], 0),
        step("cp f1 b1 x", "cp-notdir", ["cp: target 'x' is not a directory"], 1)])
    checks["c_rm"] = all_of([
        step("rm b2", "rm", [], 0),
        step("ls", "ls-after-rm", ["b1", "d", "f1"], 0),
        step("rm b2", "rm-missing", ["rm: cannot remove 'b2': No such file or directory"], 1),
        step("rm d", "rm-dir", ["rm: cannot remove 'd': Is a directory"], 1),
        step("rm", "rm-none", ["rm: missing operand"], 1)])
    echo_ok = all_of([step("echo hello   world", "echo", ["hello world"], 0),
                      step("echo 'a  b' \"c\"", "echo-quoted", ["a  b c"], 0)])
    cmd_lines(s, "_putfail", "putfail")     # the next built-in line fails
    checks["c_echo"] = echo_ok and step("echo x", "echo-fail", ["echo: write error (TPUT rc=8)"], 1)

    # acceptance 4: the shell's variables reach a command; it cannot change them
    seta = all_of([step("export OSE104A=alpha", "export", [], 0),
                   step("export OSE104B='two words'", "export-quoted", [], 0),
                   step("export 9x=1", "export-bad", ["export: '9x=1': not a valid identifier"], 1)])
    seen = step("envt OSE104A OSE104B NOPE", "envt",
                ["ENVT IMPORTED 3", "ENVT OSE104A=alpha", "ENVT OSE104B=two words", "ENVT NOPE UNSET",
                 "ENVT CHANGED 3", "omvs: envt: exit status 3"], 3)
    unchanged = step("export", "export-list", ["export OSE104A='alpha'", "export OSE104B='two words'"], 0)
    gone = all_of([step("unset OSE104B", "unset", [], 0),
                   step("envt OSE104A OSE104B", "envt-unset",
                        ["ENVT IMPORTED 2", "ENVT OSE104A=alpha", "ENVT OSE104B UNSET", "ENVT CHANGED 2",
                         "omvs: envt: exit status 2"], 2)])
    checks["c_env_visible"] = seta and seen and gone
    checks["c_env_not_changed"] = seen and unchanged

    scr = shell_cmd(s, "exit", "g-exit", READY)
    p = probe(s, dsn, "g-after")
    data["g_probe_at_ready"] = p
    checks["c_jscbauth_clear_at_ready"] = p is not None and p[0] == 0 and oc.exit_codes(scr)[-1:] == [0]
    n = ufsd_sessions(s.herc, data, "g-after-exit")
    checks["c_fs_closed_at_exit"] = n0 is not None and n == n0

    # review R104-1: a session close that is refused or ABENDs ends the shell
    # without a normal return to READY; UFSD shows the session still open
    left = 0
    for hook, label, why in (("_termauthfail", "termauthfail", oc.FS_AUTH_REFUSED),
                             ("_termabend", "termabend", oc.FS_CLOSE_ABEND)):
        call(s, dsn, "OMVST", f"{label}-start", PROMPT)
        _out, rc = run_rc(s, "ls /", f"{label}-ls")         # opens the session
        hooked = cmd_lines(s, hook, label) or []
        scr = shell_cmd(s, "exit", f"{label}-exit", READY, timeout=90)
        data[f"{label}_screen_lines"] = [l.strip() for l in scr.split("\n") if re.search(r"omvs:|OMVST|ABEND", l)]
        p = probe(s, dsn, f"after-{label}")
        data[f"probe_after_{label}"] = p
        n = ufsd_sessions(s.herc, data, f"after-{label}")
        left += 1
        checks[f"c_fs_{label}_caught"] = (rc == 0 and hooked[-1:] == [f"OMVST TERMHOOK {1 if left == 1 else 2}"]
                                         and why in scr and oc.fs_fatal_ok(scr)
                                         and p is not None and p[0] == 0
                                         and n0 is not None and n == n0 + left)


def ufsd_start(h, checks, data):
    h.send("/S UFSD")
    line = h.wait(UFSD_READY + r"|UFSD0\d\dE", 240)
    data["ufsd_start"] = line
    checks["c_ufsd_up"] = re.search(UFSD_READY, line) is not None


def ufsd_stop(h, data):
    # sessions left by session G's R104-1 cases; its TSO session has ended
    mark = len(h.console)
    h.send("/F UFSD,SESSIONS PRUNE")
    try:
        data["ufsd_prune"] = console_new(h, r"UFSD053I|UFSD021E", 60, mark)
    except TimeoutError as e:
        data["ufsd_prune"] = str(e)
    ufsd_sessions(h, data, "after-prune")
    h.send("/P UFSD")
    data["ufsd_stop"] = h.wait(UFSD_DOWN, 180)


def session_verify(s: Tso, dsn, checks, data):
    """4b: after the refused update the registry and the module are unchanged."""
    call(s, dsn, "OMVS", "v-omvs-start", PROMPT)
    scr = shell_cmd(s, "hello 41", "v-hello", r"OSE-004 HELLO RC=41")
    scr2 = shell_cmd(s, "exit", "v-exit", READY)
    checks["x_registry_unchanged_after_attempt"] = ("OSE-004 HELLO RC=41" in scr and "hello: exit status 41" in scr
                                                    and oc.exit_codes(scr2)[-1:] == [0])


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000", help="RECEIVE VOLUME()")
    args = a.parse_args()
    user, pw = os.environ["GUEST_USER"], os.environ["GUEST_PASS"]
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    secrets = [pw, ap]
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    tso = guestjob.load("tso_smoke", LIB / "tso-smoke.py")
    dsn = f"{au}.OSE.LOAD"
    xmit = args.xmit.read_bytes()
    result = {"dsn": dsn, "xmit_sha256": hashlib.sha256(xmit).hexdigest(), "admin": au, "user": user}
    checks, data = {}, {}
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
        good, text = guestjob.run_job(smoke, h, args.mvsce, "OSEODEP", deploy_deck(xmit, values),
                                      {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                       "CLEANUP": "0000"}, result)
        members = hello.members_listed(text, dsn)
        data["members"] = members
        checks["deploy"] = good and {"OMVS", "OMVST", "OSEJSCB", "HELLO", "ABENDT", "ENVT"} <= set(members)
        print(f"deploy: members {members}")
        if checks["deploy"]:
            mark = len(h.console)
            for tag, (u, p), fn in (("a", (au, ap), session_admin), ("c", (au, ap), session_relogon),
                                    ("b", (user, pw), session_user), ("e", (au, ap), session_ext),
                                    ("4b", (None, None), None), ("f", (au, ap), session_verify),
                                    ("ufsd-start", (None, None), None), ("g", (au, ap), session_cmds),
                                    ("ufsd-stop", (None, None), None)):
                if fn is None:          # operator and batch steps between TSO sessions
                    try:
                        if tag == "4b":     # OSE-103 4b: a batch job as MVSCE02
                            update_attempt(smoke, h, args.mvsce, user, pw, dsn, data, checks)
                        elif tag == "ufsd-start":
                            ufsd_start(h, checks, data)
                        else:
                            ufsd_stop(h, data)
                    except Exception as e:  # noqa: BLE001
                        data[f"{tag}_error"] = str(e)
                        print(f"{tag}: ERROR {e}", file=sys.stderr)
                    continue
                if tag == "g" and not checks.get("c_ufsd_up"):
                    continue
                s = Tso(tso, ev, tag, secrets)
                s.herc = h
                try:
                    s.logon(u, p)
                    fn(s, dsn, checks, data)
                except Exception as e:  # noqa: BLE001
                    data[f"session_{tag}_error"] = str(e)
                    print(f"session {tag}: ERROR {e}", file=sys.stderr)
                finally:
                    s.logoff()
                    (ev / f"{tag}-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
            window = h.console[mark:]
            data["console_svc244_lines"] = sum(1 for l in window if "SVC244" in l)
            data["console_abend_lines"] = [oc.redact(l, secrets) for l in window if re.search(r"ABEND|IEA995I|IEF450I", l)]
            data["resources"] = RESOURCES
            data["state_jscb"] = sorted(set(oc.STATE_JSCB.findall("\n".join(
                (ev / f).read_text(encoding="utf-8") for f in sorted(os.listdir(ev)) if f.startswith("a-") and f.endswith(".txt")))))
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        print(f"ERROR {e}", file=sys.stderr)
    finally:
        rc = h.stop()
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        stopped, missing = smoke.shutdown_check(h.console, mark)
        checks["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        ok, missing_checks, failed = oc.verdict(checks)
        result.update(checks=checks, data=data, missing=missing_checks, failed=failed, ok=ok,
                      hercules_rc=rc, shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(oc.redact(guestjob.printer_text(args.mvsce), secrets), encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k in oc.REQUIRED:
            print(f"CHECK {k} ({oc.REQUIRED[k]}): {checks.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(data), secrets)}")
        print(f"omvs: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
