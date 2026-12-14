"""OSE-210 probe G-CP and first full-screen hypotheses (single-user lab only).

Runs inside the pinned tools image (tests/guest/tty/gcp_run.sh starts it
through guest_run) in the MVSCE/ directory of a leased, disposable DASD
volume. One IPL. Design note docs/research/2026-12-12-omvs-full-screen-design.md
§11 (probe G-CP: layers P, T-in, T-out) and §14 (H-S1, H-S2, H-S4, H-S5).

  deploy     OSELOAD.xmit -> <admin>.OSE.LOAD (FSPROBE, OMVST among them)
  for each s3270 code page in CODE_PAGES, one TSO session:
    tso      READY and TIME (IKJ56650I): TSO's own text in this code page
    line     CALL FSPROBE 'line': layer P (the hex of cc370's literals), the
             TPUT EDIT glyph grid X'40'-X'FE' (T-out, line mode), then each
             test character typed for one TGET EDIT (T-in, line mode)
    full     CALL FSPROBE 'full': GTTERM, STFSMODE/STTMPMD ON, the glyph grid
             in full screen (T-out), TGET ASIS NOWAIT (H-S2), then one TGET
             ASIS WAIT per key: the test characters + Enter (T-in, full
             screen), PF1, PF12, PF13, PF24, PA3, "abc" + Enter, then Clear
             and PA2, each of which may not reach the program (run
             20261214T073331Z-64393: Clear left the keyboard locked and no
             record came; the driver then unlocks it with Reset()), PF3
             (H-S4, H-S5); then the leave sequence and READY
    shell    CALL OMVST: the shell's banner and prompt in this code page; exit
  shutdown   clean

The table of the three layers goes to result.json ("gcp") and gcp_table.txt
for the human's decision F2; the probe makes no recommendation. REQUIRED
holds what the probe needs to be complete; MEASURED the hypotheses'
outcomes. Credentials come from the environment and are redacted from
every saved file. Exit 0 only if every required check passed and the
shutdown was clean.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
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

CODE_PAGES = ("bracket", "cp037", "cp1047")      # bracket: s3270's default; --pages chooses
# FSPROBE's LITS, in order (tests/guest/tty/fsprobe.c)
CHARS = ["[", "]", "{", "}", "\\", "|", "!", "^", "~", "¬", "¢", "#", "@", "$"]
# keys after the typed line: (s3270 action, label, the AID 3270 defines)
KEYS = [("PF(1)", "PF1", "F1"), ("PF(12)", "PF12", "7C"), ("PF(13)", "PF13", "C1"),
        ("PF(24)", "PF24", "4C"), ("PA(3)", "PA3", "6B")]
# keys that may not reach a TGET ASIS (H-S5): sent last, after "abc" + Enter
SCREEN_KEYS = [("Clear()", "CLEAR", "6D"), ("PA(2)", "PA2", "6E")]

REQUIRED = {}


def set_pages(pages):
    """The code pages to run and the REQUIRED checks that follow from them."""
    global CODE_PAGES
    CODE_PAGES = tuple(pages)
    REQUIRED.clear()
    REQUIRED["deploy"] = "setup: FSPROBE and OMVST in the load library"
    REQUIRED["shutdown_clean"] = "OSE-003"
    for cp in CODE_PAGES:
        REQUIRED[f"{cp}_logon"] = f"{cp}: TSO logon and READY"
        REQUIRED[f"{cp}_line"] = f"{cp}: FSPROBE line: 14 P rows, 12 grid rows, TIN, LINE DONE"
        REQUIRED[f"{cp}_full"] = f"{cp}: FSPROBE full: grid shown, records read, leave run, FULL DONE, READY after"
        REQUIRED[f"{cp}_after"] = f"{cp}: TSO usable after full screen (TIME answers)"


set_pages(CODE_PAGES)
MEASURED = {
    "h_s1": "H-S1: GTTERM RC 0 and 24x80; STFSMODE, STTMPMD, TPUT FULLSCR RC 0, unauthorized",
    "h_s2": "H-S2: TGET ASIS NOWAIT with no key: RC 4, length 0",
    "h_s4": "H-S4: every key's AID as 3270 defines it, PA3 X'6B'",
    "h_s5": "H-S5: Clear and PA2 each reach the program, which redraws the screen",
    "leave_rc0": "§9a L2-L4: STLINENO, STFSMODE OFF, STTMPMD OFF all RC 0",
}

CHECKS, DATA, GCP = {}, {}, {}


def field(text, pattern):
    m = re.findall(pattern, text or "", re.M)
    return m[-1] if m else None


HOLDS = []            # labels where TSO held the screen ("***") during a wait


class _CpTso:
    """A stand-in for the vendored tso-smoke module whose S3270 starts s3270
    with a given code page (the vendored class has none; it is not edited)."""

    def __init__(self, tso, cp):
        base = tso.S3270

        class S3270(base):
            def __init__(self, log):          # noqa: D401 - same contract as the base
                self.p = subprocess.Popen(["s3270", "-utf8", "-codepage", cp], stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                self.log = log.open("w", encoding="utf-8")

        self.S3270 = S3270


def s3270_string(text):
    return 'String("' + text.replace("\\", "\\\\").replace('"', '\\"') + '")'


def type_chars(s):
    """Type CHARS one by one; the ones s3270 accepted, in order. Backslash
    goes as Key(backslash): String("\\\\") delivered nothing in every code
    page (run 20261214T073331Z-64393, 13 bytes for 14 characters)."""
    ok = []
    for ch in CHARS:
        good, _ = s.t.do("Key(backslash)" if ch == "\\" else s3270_string(ch))
        if good:
            ok.append(ch)
    return ok


def grid(screen, prefix):
    """{byte hex: glyph} from rows '<prefix>h: b b b ...' of an Ascii screen."""
    out = {}
    for line in screen.split("\n"):
        i = line.find(prefix)
        if i < 0:
            continue
        m = re.match(re.escape(prefix) + r"([4-9A-F]): ", line[i:])
        if not m:
            continue
        h = int(m.group(1), 16)
        body = line[i + len(m.group(0)):]
        for k in range(16):
            b = h * 16 + k
            if b == 0xFF:
                break
            g = body[2 * k] if 2 * k < len(body) else " "
            out[f"{b:02X}"] = g
    return out


def lits(screen, prefix):
    """The glyphs shown for the literal row '<prefix>a b c ...'."""
    for line in screen.split("\n"):
        i = line.find(prefix)
        if i >= 0:
            return line[i + len(prefix):].rstrip()
    return None


def wait_text(s, pattern, label, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1)
        s.t.do("Wait(2,Output)")
        scr = s.t.screen()
        if re.search(pattern, scr, re.M):
            return s.snap(label)
        if re.search(og.MORE, scr, re.M):          # TSO screen hold: record it, release it
            s.snap(label + "-more")
            HOLDS.append(label)
            s.t.do("Enter()")
    s.snap(label + "-timeout")
    return None


def tso_text(s, cp, rec):
    s.send("TIME", clear=True)
    # this system answers "TIME-hh:mm:ss AM. CPU-..." with no message id
    scr = s.wait(r"TIME-\d\d:\d\d:\d\d[^\n]*\n[\s\S]*READY", f"{cp}-time", 60, fail=False) or ""
    rec["time_line"] = field(scr, r"(TIME-\d\d:\d\d:\d\d[^\n]*)")
    rec["ready"] = re.search(READY, scr, re.M) is not None
    return rec["time_line"] is not None and rec["ready"]


def line_probe(s, dsn, cp, rec):
    s.send(f"CALL '{dsn}(FSPROBE)' 'line'", clear=True)
    pages, scr = [], ""
    end = time.time() + 90
    while time.time() < end:
        time.sleep(2)
        s.t.do("Wait(3,Output)")
        scr = s.t.screen()
        if re.search(r"FSP TYPE", scr):
            break
        if re.search(og.MORE, scr, re.M):
            pages.append(s.snap(f"{cp}-line-more"))
            s.t.do("Enter()")
    pages.append(s.snap(f"{cp}-line-grid"))
    text = "\n".join(pages)
    typed = type_chars(s)
    s.t.do("Enter()")
    after = s.wait(r"FSP LINE DONE[\s\S]*READY", f"{cp}-line-done", 60, fail=False) or ""
    text += "\n" + after
    p = {CHARS[int(i)]: x for i, x in re.findall(r"FSP P(\d+) X=([0-9A-F]+)", text)}
    g = grid(text, "FSP G")
    tin = field(text, r"FSP TIN RC=(-?\d+) LEN=(\d+) X=([0-9A-F]*)")
    rec.update(p=p, grid_line=g, lits_line=lits(text, "FSP L: "), typed_line=typed,
               tin_line=tin)
    if tin and len(tin[2]) == 2 * len(typed):
        rec["tin_line_by_char"] = {c: tin[2][2 * i:2 * i + 2] for i, c in enumerate(typed)}
    return len(p) == len(CHARS) and len(g) >= 190 and tin is not None and "FSP LINE DONE" in after


def full_probe(s, dsn, cp, rec):
    s.send(f"CALL '{dsn}(FSPROBE)' 'full'", clear=True)
    first = wait_text(s, r"FSPROBE FULL[\s\S]*G\w: ", f"{cp}-full-grid", 60)
    if first is None:
        rec["full_error"] = "no full screen"
        s.t.do("PF(3)")                            # never leave the probe waiting
        s.wait(READY, f"{cp}-full-ready", 90, fail=False)
        return False
    rec["grid_full"] = grid(first, "G")
    rec["lits_full"] = lits(first, "L: ")
    typed = type_chars(s)
    rec["typed_full"] = typed
    s.t.do("Enter()")
    k = 1
    shown = {}
    if wait_text(s, rf"IN{k} RC=", f"{cp}-full-in{k}", 30) is None:
        rec["full_error"] = "IN1 not shown"
    for action, label, _aid in KEYS:
        k += 1
        s.t.do(action)
        scr = wait_text(s, rf"IN{k} RC=", f"{cp}-full-{label}", 30)
        shown[label] = scr is not None and "===>" in scr      # redrawn after the key
    k += 1
    s.t.do(s3270_string("abc"))
    s.t.do("Enter()")
    wait_text(s, rf"IN{k} RC=", f"{cp}-full-abc", 30)
    delivered = {}
    for action, label, _aid in SCREEN_KEYS:
        s.t.do(action)
        scr = wait_text(s, rf"IN{k + 1} RC=", f"{cp}-full-{label}", 30)
        delivered[label] = scr is not None
        shown[label] = scr is not None and "===>" in scr
        if scr is None:
            s.t.do("Reset()")                      # unlock the keyboard; the key is lost
        else:
            k += 1
    rec["screen_keys_delivered"] = delivered
    s.t.do("PF(3)")
    after = s.wait(r"FSP FULL DONE[\s\S]*READY", f"{cp}-full-done", 90, fail=False) or ""
    rec["shown_after_key"] = shown
    on = field(after, r"FSP F ON FS=(-?\d+) TMP=(-?\d+) TPUT=(-?\d+) ROWS=(\d+) COLS=(\d+)")
    gt = field(after, r"FSP F GTTERM RC=(-?\d+) P=(\d+)X(\d+) A=(\d+)X(\d+)")
    nw = field(after, r"FSP F NOWAIT RC=(-?\d+) LEN=(\d+)")
    off = field(after, r"FSP F OFF LN=(-?\d+) FS=(-?\d+) TMP=(-?\d+)")
    ins = re.findall(r"FSP F IN(\d+) RC=(-?\d+) LEN=(\d+) AID=([0-9A-F]{2}) CUR=(\d+) IN=([0-9A-F]*)", after)
    rec.update(gtterm=gt, on=on, nowait=nw, off=off,
               records=[dict(zip(("k", "rc", "len", "aid", "cur", "in"), r)) for r in ins],
               raw=re.findall(r"FSP F R(\d+) X=([0-9A-F]+)", after))
    if ins and len(ins[0][5]) == 2 * len(typed):
        rec["tin_full_by_char"] = {c: ins[0][5][2 * i:2 * i + 2] for i, c in enumerate(typed)}
    return (on is not None and on[:3] == ("0", "0", "0") and off is not None and len(ins) >= 2
            and "FSP FULL DONE" in after and re.search(READY, after, re.M) is not None)


def shell_banner(s, dsn, cp, rec):
    s.send(f"CALL '{dsn}(OMVST)'", clear=True)
    scr = s.wait(PROMPT, f"{cp}-shell", 60, fail=False) or ""
    rec["shell_screen_lines"] = [l for l in scr.split("\n") if l.strip()][:8]
    s.send("exit")
    s.wait(READY, f"{cp}-shell-exit", 60, fail=False)


def session(s, dsn, cp):
    rec = GCP.setdefault(cp, {})
    CHECKS[f"{cp}_logon"] = True
    rec["tso_ok"] = tso_text(s, cp, rec)
    try:
        CHECKS[f"{cp}_line"] = line_probe(s, dsn, cp, rec)
    except Exception as e:  # noqa: BLE001
        rec["line_error"] = str(e)[:300]
    try:
        CHECKS[f"{cp}_full"] = full_probe(s, dsn, cp, rec)
    except Exception as e:  # noqa: BLE001
        rec["full_error"] = str(e)[:300]
    after = {}
    CHECKS[f"{cp}_after"] = tso_text(s, cp + "-after", after)
    rec["after"] = after
    try:
        shell_banner(s, dsn, cp, rec)
    except Exception as e:  # noqa: BLE001
        rec["shell_error"] = str(e)[:300]


def measured():
    rs = [GCP.get(cp, {}) for cp in CODE_PAGES]
    CHECKS["h_s1"] = all(r.get("gtterm") and r["gtterm"][0] == "0" and r["gtterm"][1:3] == ("24", "80")
                         and r.get("on") and r["on"][:3] == ("0", "0", "0") for r in rs)
    CHECKS["h_s2"] = all(r.get("nowait") == ("4", "0") for r in rs)
    ok4 = True
    for r in rs:
        aids = [x["aid"] for x in r.get("records", [])]
        dl = r.get("screen_keys_delivered", {})
        want = (["7D"] + [a for _, _, a in KEYS] + ["7D"]
                + [a for _, lb, a in SCREEN_KEYS if dl.get(lb)] + ["F3"])
        DATA.setdefault("aids", {})[str(rs.index(r))] = aids
        ok4 = ok4 and aids == want
    CHECKS["h_s4"] = ok4
    CHECKS["h_s5"] = all(r.get("shown_after_key", {}).get("CLEAR") and r.get("shown_after_key", {}).get("PA2")
                         for r in rs)
    CHECKS["leave_rc0"] = all(r.get("off") == ("0", "0", "0") for r in rs)


def table():
    """One row per test character: P, then per code page T-in (line, full),
    the glyph of byte P (line, full), and the bytes that show the character."""
    out = ["# G-CP: P = cc370 literal bytes; T-in = typed bytes (TGET EDIT / TGET ASIS);",
           "# show(P) = glyph s3270 shows for byte P (TPUT EDIT / full screen);",
           "# shows-as = grid bytes that s3270 shows as the character (full screen grid).", ""]
    p = next((GCP[cp].get("p") for cp in CODE_PAGES if GCP.get(cp, {}).get("p")), {}) or {}
    for ch in CHARS:
        out.append(f"{ch}  P={p.get(ch, '?')}")
        for cp in CODE_PAGES:
            r = GCP.get(cp, {})
            pb = p.get(ch, "")
            gl, gf = r.get("grid_line", {}), r.get("grid_full", {})
            show_l = gl.get(pb[:2], "?") if len(pb) == 2 else "(multi-byte)"
            show_f = gf.get(pb[:2], "?") if len(pb) == 2 else "(multi-byte)"
            shows_as = [b for b, g in sorted(gf.items()) if g == ch]
            out.append(f"   {cp:8} T-in line={r.get('tin_line_by_char', {}).get(ch, '-')} "
                       f"full={r.get('tin_full_by_char', {}).get(ch, '-')}  show(P) line={show_l!r} "
                       f"full={show_f!r}  shows-as={','.join(shows_as) or '-'}")
    out.append("")
    for cp in CODE_PAGES:
        r = GCP.get(cp, {})
        out.append(f"{cp}: TIME {r.get('time_line')!r}; literal row line {r.get('lits_line')!r} "
                   f"full {r.get('lits_full')!r}")
        out.append(f"{cp}: shell {r.get('shell_screen_lines')!r}")
    return "\n".join(out) + "\n"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000", help="RECEIVE VOLUME()")
    a.add_argument("--pages", default=",".join(CODE_PAGES), help="s3270 code pages, comma-separated")
    args = a.parse_args()
    set_pages([p for p in args.pages.split(",") if p])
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
        CHECKS["deploy"] = good and {"OMVST", "FSPROBE"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            mark0 = len(h.console)
            for cp in CODE_PAGES:
                s = og.Tso(_CpTso(tso, cp), ev, cp, secrets)
                s.herc = h
                try:
                    s.logon(au, ap)
                    session(s, dsn, cp)
                except Exception as e:  # noqa: BLE001
                    DATA[f"session_{cp}_error"] = str(e)
                    print(f"session {cp}: ERROR {e}", file=sys.stderr)
                finally:
                    s.logoff()
                    (ev / f"{cp}-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
            window = h.console[mark0:]
            DATA["console_abend_lines"] = [oc.redact(l, secrets) for l in window
                                           if re.search(r"ABEND|IEA995I|IEF450I|S806|CSV", l)]
            measured()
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
        result.update(checks=CHECKS, data=DATA, gcp=GCP, failed=failed, ok=ok, screen_holds=HOLDS,
                      measured={k: CHECKS.get(k) for k in MEASURED},
                      required_count=len(REQUIRED), passed_count=len(REQUIRED) - len(failed), hercules_rc=rc,
                      shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1, ensure_ascii=False), secrets)
                                        + "\n", encoding="utf-8")
        (ev / "gcp_table.txt").write_text(oc.redact(table(), secrets), encoding="utf-8")
        for k in REQUIRED:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        for k in MEASURED:
            print(f"MEASURED {k} ({MEASURED[k]}): {CHECKS.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(DATA, ensure_ascii=False), secrets)}")
        print(table())
        print(f"gcp: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
