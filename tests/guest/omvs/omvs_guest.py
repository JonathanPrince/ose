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


class Tso:
    """One TSO session over s3270; every screen it waits on is saved, redacted."""

    def __init__(self, tso, ev: Path, tag: str, secrets):
        self.t = tso.S3270(ev / f"{tag}-s3270.log")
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
            self.send("LOGOFF", clear=True)
            self.wait(r"IKJ56470I|TSO Logon ===>|CLEAR the screen or hit ENTER", "logoff", timeout=60, fail=False)
        finally:
            self.t.close()


def call(s: Tso, dsn, member, label, until, timeout=60):
    s.send(f"CALL '{dsn}({member})'", clear=True)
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
        checks["deploy"] = good and {"OMVS", "OMVST", "OSEJSCB"} <= set(members)
        print(f"deploy: members {members}")
        if checks["deploy"]:
            mark = len(h.console)
            for tag, (u, p), fn in (("a", (au, ap), session_admin), ("c", (au, ap), session_relogon),
                                    ("b", (user, pw), session_user)):
                s = Tso(tso, ev, tag, secrets)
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
