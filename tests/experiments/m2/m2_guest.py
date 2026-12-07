"""OSE-201 guest driver: M2 experiments EXP-006, EXP-005, EXP-003, EXP-001
on a disposable guest restored from the OSE-009 baseline. No authorized
code, no START, no system-library change.

Runs in the pinned tools image through scripts/lib/common.sh guest_run:

  m2_guest.py --evidence DIR --xmit M2LOAD.xmit

One IPL:
 1. $S PRT1 (echo-confirmed); deploy M2LOAD into <admin>.OSE.M2.LOAD.
 2. EXP-006 (read-only): Hercules `facility query all` (an emulator display
    command; its lines go to hercules.log) and the MVS display `D A,L`.
 3. EXP-005: EXP5 as the ordinary user (GUEST_USER, MVSCE02) in batch
    (PARM BATCH) and under TSO (CALL ... 'TSO'). Only the ASXBPSWD count is
    ever printed; the analysis stops the run on a count > 0 (design and
    OSE-007 escalation rule): EXP-003 and EXP-001 are then not run.
 4. EXP-003: EXPDRV as the ordinary user in batch.
 5. EXP-001: EXP1 as the ordinary user in batch (longest; last).
 6. Clean shutdown.

Every saved file has both guest passwords redacted. Each exp<n>_ran check is
analyze.accepted(): RC 0000 and complete, well-formed records (reviews
R201-1, R201-4). Exit 0 if every planned experiment was accepted and the
shutdown was clean, whatever the experiments found.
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
MACLIB = ROOT / "artifacts" / "cache" / "src" / "maclib370" / "amodgen"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


og = _load("omvs_guest", ROOT / "tests" / "guest" / "omvs" / "omvs_guest.py")
m1 = _load("m1_guest", ROOT / "tests" / "guest" / "m1" / "m1_guest.py")
an = _load("m2_analyze", HERE / "analyze.py")
guestjob = og.guestjob
READY = og.READY

EXP1_TIMEOUT = 3600
JOB_TIMEOUT = 600


def deploy_deck(xmit: bytes, values: dict) -> bytes:
    """Same method as tests/guest/omvs/omvs_guest.py deploy_deck, this card's JCL."""
    card = guestjob.CARD
    if len(xmit) % card:
        raise ValueError(f"XMIT length {len(xmit)} is not a multiple of {card}")
    records = [xmit[i:i + card] for i in range(0, len(xmit), card)]
    head, tail = (HERE / "deploy.jcl").read_text(encoding="ascii").split("\n{XMIT}\n")
    vals = dict(values, DLM=guestjob.choose_dlm(records))
    return b"".join(guestjob.jcl_cards(guestjob.fill(head, vals)) + records
                    + guestjob.jcl_cards(guestjob.fill(tail, vals)))


def job_jcl(job, user, pw, pgm, loadlib, parm=None, region="8192K"):
    p = f",PARM='{parm}'" if parm else ""
    return "\n".join([
        f"//{job:8} JOB (OSE),'OSE-201 M2',CLASS=A,MSGCLASS=A,",
        f"//             MSGLEVEL=(1,1),USER={user},PASSWORD={pw},",
        f"//             REGION={region}",
        f"//RUN      EXEC PGM={pgm}{p}",
        f"//STEPLIB  DD  DSN={loadlib},DISP=SHR",
        "//SYSPRINT DD  SYSOUT=*",
        "//SYSTERM  DD  SYSOUT=*",
        "//STDOUT   DD  SYSOUT=*",
        "//STDERR   DD  SYSOUT=*",
        "//",
    ]) + "\n"


def run(h, smoke, mvsce, job, jcl, timeout, result):
    """Submit a job; wait for its end and its step RC. Returns (rc, console
    lines since the submit, printer text)."""
    mark = len(h.console)
    guestjob.submit_ebcdic(b"".join(guestjob.jcl_cards(jcl)))
    print(f"submitted {job}")
    try:
        m1.og.console_new(h, rf"\$HASP395\s+{job}\s+ENDED", timeout, mark)
    except TimeoutError:
        result[job] = {"ended": False}
        print(f"{job}: did not end within {timeout}s")
        return None, h.console[mark:], guestjob.printer_text(mvsce)
    rcs, text = [], ""
    for _ in range(60):
        text = guestjob.printer_text(mvsce)
        rcs = smoke.step_rcs(mvsce / "printers" / "prt00e.txt", job)
        if rcs or guestjob.job_failures(text, job):
            break
        time.sleep(2)
    result[job] = {"ended": True, "step_rcs": rcs, "failures": guestjob.job_failures(text, job)}
    print(f"{job}: step rcs {rcs} failures {result[job]['failures']}")
    return (rcs[0][1] if rcs else None), h.console[mark:], text


def job_lines(text, job, tag):
    """Lines of `tag` in this job's part of the printer file (between its
    first and last mention by name, which brackets its output)."""
    lines = text.split("\n")
    idx = [i for i, l in enumerate(lines) if job in l]
    if not idx:
        return []
    return [l for l in lines[idx[0]:idx[-1] + 1] if f"{tag} " in l]


def exp6(g, h, data, obs):
    data["exp6_d_a_l"] = g.command("D A,L", r"IEE10[24]I|ACTIVE", settle=6)
    h.send("facility query all")
    time.sleep(8)
    texts = {}
    for name in ("CVT", "IHAASCB", "IHAASXB", "IHAPSA"):
        p = MACLIB / f"{name}.macro"
        if p.exists():
            texts[name] = p.read_text(encoding="latin-1")
    data["exp6_macros_scanned"] = sorted(texts)
    obs["exp6_scan_hits"] = an.macro_scan(texts)


def exp5_tso(tso, ev, h, secrets, user, pw, loadlib, data):
    mark = len(h.console)

    def body(s):
        s.send(f"CALL '{loadlib}(EXP5)' 'TSO'", clear=True)
        s.wait(READY, "exp5-call", timeout=90, fail=False)
        m1.og.console_new(h, r"EXP5 PSWD", 60, mark)
        return True

    m1.tso_session(tso, ev, h, secrets, "exp5", user, pw, body, data)
    h._poll()
    return h.console[mark:]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000")
    a.add_argument("--only", default="", help="comma-separated subset of 6,5,3,1")
    args = a.parse_args()
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    uu, up = os.environ["GUEST_USER"], os.environ["GUEST_PASS"]
    secrets = [ap, up]
    red = lambda s: re.sub("|".join(map(re.escape, secrets)), "<redacted>", s)  # noqa: E731
    only = {x.strip() for x in args.only.split(",") if x.strip()} or {"6", "5", "3", "1"}
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    tso = guestjob.load("tso_smoke", LIB / "tso-smoke.py")
    loadlib = f"{au}.OSE.M2.LOAD"
    xmit = args.xmit.read_bytes()
    result = {"label": "OSE-201 M2 experiments, disposable guest", "loadlib": loadlib, "user": uu,
              "xmit_sha256": hashlib.sha256(xmit).hexdigest(), "only": sorted(only)}
    data, obs, checks = {}, {}, {}
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    ug = m1.ug
    g = ug.Guest(smoke, h, args.mvsce, {}, loadlib)
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        data["prt1_sent"] = m1.console_cmd(h, "$S PRT1")
        good, text = guestjob.run_job(smoke, h, args.mvsce, "OSEM2DEP",
                                      deploy_deck(xmit, {"USER": au, "PASS": ap, "HLQ": au,
                                                         "VOLUME": args.volume}),
                                      {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                       "CLEANUP": "0000"}, result)
        checks["deploy"] = good
        if not good:
            raise RuntimeError("deploy failed")
        if "6" in only:
            exp6(g, h, data, obs)
        stop = False
        if "5" in only:
            rc, cons, _text = run(h, smoke, args.mvsce, "OSEM2E5B",
                                  job_jcl("OSEM2E5B", uu, up, "EXP5", loadlib, parm="BATCH"), JOB_TIMEOUT, result)
            lines5 = [l for l in cons if "EXP5 " in l]
            lines5 += exp5_tso(tso, ev, h, secrets, uu, up, loadlib, data)
            lines5 = [l for l in lines5 if "EXP5 " in l]
            data["exp5_lines"] = lines5
            obs["exp5"] = an.exp5(lines5, user=uu)
            checks["exp5_ran"] = an.accepted("5", rc, obs["exp5"])
            stop = any(v.get("pswd", "").startswith("FINDING") for v in obs["exp5"].values())
            if stop:
                result["stopped"] = "EXP-005 finding: ASXBPSWD readable with count > 0; report privately first"
                print("EXP-005 FINDING: stop (report privately to the human first)")
        if "3" in only and not stop:
            rc, cons, _text = run(h, smoke, args.mvsce, "OSEM2E3",
                                  job_jcl("OSEM2E3", uu, up, "EXPDRV", loadlib), JOB_TIMEOUT, result)
            lines3 = [l for l in cons if "EXP3 " in l]
            data["exp3_lines"] = lines3
            obs["exp3"] = an.exp3(lines3)
            checks["exp3_ran"] = an.accepted("3", rc, obs["exp3"])
        if "1" in only and not stop:
            rc, _cons, text = run(h, smoke, args.mvsce, "OSEM2E1",
                                  job_jcl("OSEM2E1", uu, up, "EXP1", loadlib), EXP1_TIMEOUT, result)
            lines1 = job_lines(text, "OSEM2E1", "EXP1")
            data["exp1_lines"] = lines1
            obs["exp1"] = an.exp1(lines1)
            checks["exp1_ran"] = an.accepted("1", rc, obs["exp1"])
    except Exception as e:  # noqa: BLE001
        result["error"] = f"{type(e).__name__}: {e}"
        print(f"ERROR {result['error']}", file=sys.stderr)
    finally:
        rc = h.stop()
        hlog = ev / "hercules.log"
        herc_lines = []
        if hlog.exists():
            txt = red(hlog.read_text(encoding="utf-8", errors="replace"))
            hlog.write_text(txt, encoding="utf-8")
            herc_lines = txt.split("\n")
        if "6" in only:
            obs["exp6"] = an.exp6(herc_lines, data.get("exp6_d_a_l", []), obs.get("exp6_scan_hits", []))
            checks["exp6_ran"] = an.accepted("6", None, obs["exp6"])
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        checks["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        planned = [f"exp{n}_ran" for n in sorted(only, reverse=True)
                   if not (result.get("stopped") and n in ("3", "1"))]
        ok = checks.get("deploy") is True and checks["shutdown_clean"] and all(checks.get(k) for k in planned)
        result.update(checks=checks, observations=obs, data=data, hercules_rc=rc, shutdown_missing=missing,
                      total_seconds=round(time.time() - t0), ok=ok)
        (ev / "mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(red(guestjob.printer_text(args.mvsce)), encoding="utf-8")
        (ev / "result.json").write_text(red(json.dumps(result, indent=1, default=str)) + "\n", encoding="utf-8")
        for k, v in checks.items():
            print(f"CHECK {k}: {v}")
        for k in ("exp6", "exp5", "exp3"):
            if k in obs:
                o = obs[k]
                if k == "exp6":
                    print(f"OBS exp6: {o['outcome']}")
                elif k == "exp5":
                    for w, r in o.items():
                        print(f"OBS exp5 {w}: acee={r['acee']} present={r['acee_present']} user={r['acee_user']} sp={r['acee_sp']} "
                              f"pswd={r['pswd']} count={r['pswd_count']}")
                else:
                    print(f"OBS exp3: h3a={o['h3a']} h3b={o['h3b']} h3c={o['h3c']} abended={o['abended']}")
        if "exp1" in obs:
            o = obs["exp1"]
            print(f"OBS exp1: outcome={o['outcome']} leak_k={o['leak_k']} problems={o['problems']}")
            for size, s in o["stacks"].items():
                print(f"OBS exp1 stack={size}: capacity={s['capacity']} capped={s['capped']}")
            d = o["diagnostic"]
            print(f"OBS exp1 diagnostic (outside the design): start_totalk={d['start_totalk']} "
                  f"end_totalk={d['end_totalk']} repeats={d['repeats']}")
        print(f"ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
