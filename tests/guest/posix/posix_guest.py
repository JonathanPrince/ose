"""OSE-102 guest driver: the POSIX file layer tests T-PSX-001..007.

Single-user lab only (ADR 0009). Runs inside the pinned tools image
(tests/guest/posix/run.sh starts it through scripts/lib/common.sh
guest_run), in the MVSCE/ directory of a leased, disposable DASD volume
restored from the baseline snapshot.

Reuses, unchanged: Herc, IPL_SEQUENCE, step_rcs and shutdown_check from
scripts/lib/mvs-smoke.py; decks and spool helpers from scripts/lib/
guestjob.py; the console/operator/UFSD helpers (class Guest) and users_conf
from the OSE-006 driver tests/guest/ufsd/ufsd_guest.py. The test plan and
oracle are in posixcheck.py.

  posix_guest.py --xmit POSIXT.xmit --evidence DIR
      IPL, S UFSD, deploy POSIXT, jobs OSEP1 (T001-T005, MVSCE01), OSEP2
      (T006, MVSCE01), OSEP3 (T007, MVSCE02), F UFSD,SESSIONS, P UFSD,
      clean shutdown

Passwords come from /work/sysgen/users.conf and are redacted from every saved
file. Result: result.json, one entry per test with its checks. Exit 0 only if
every test passed, no UFSD ABEND was seen and the shutdown was clean.
"""
import argparse
import hashlib
import importlib.util
import json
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
ufsdg = _load("ufsd_guest", HERE.parent / "ufsd" / "ufsd_guest.py")
pc = _load("posixcheck", HERE / "posixcheck.py")


class Guest(ufsdg.Guest):
    def job(self, job, user, commands, timeout=900):
        u, p = self.users[user]
        m = self.mark()
        deck = pc.posixt_job(job, u, p, commands, self.loadlib)
        for n in range(3):
            self.submit(deck)
            try:
                self.wait_from(m, rf"\$HASP100\s+{re.escape(job)}\s+ON\s+READER", 30)
                break
            except TimeoutError:
                print(f"{job}: not read by JES2 (attempt {n + 1})")
        else:
            raise TimeoutError(f"{job} never reached JES2")
        print(f"submitted {job} as {user} ({len(commands)} commands)")
        ended = self.wait_from(m, rf"\$HASP395\s+{re.escape(job)}\s+ENDED", timeout)
        run, rcs, fails, last, stable = None, [], [], -1, 0
        for _ in range(120):             # the printer writes after the job ends
            text = guestjob.printer_text(self.mvsce)
            run = pc.parse(text).get(job)
            rcs = self.smoke.step_rcs(self.mvsce / "printers" / "prt00e.txt", job)
            fails = guestjob.job_failures(text, job)
            if run and run["end"]:
                break
            stable = stable + 1 if len(text) == last else 0
            last = len(text)
            if (rcs or fails) and stable >= 3:
                break
            time.sleep(2)
        print(f"{job}: rc={dict(rcs).get('POSIXT')} failures={fails} commands={len(run['cmds']) if run else 0}")
        return {"job": job, "user": user, "ended": ended, "step_rcs": rcs, "failures": fails, "run": run,
                "console": [l for l in self.console_since(m) if job in l]}


def deploy_deck(xmit: bytes, values: dict) -> bytes:
    card = guestjob.CARD
    if len(xmit) % card:
        raise ValueError(f"XMIT length {len(xmit)} is not a multiple of {card}")
    records = [xmit[i:i + card] for i in range(0, len(xmit), card)]
    head, tail = (HERE / "deploy.jcl").read_text(encoding="ascii").split("\n{XMIT}\n")
    vals = dict(values, DLM=guestjob.choose_dlm(records))
    return b"".join(guestjob.jcl_cards(guestjob.fill(head, vals)) + records
                    + guestjob.jcl_cards(guestjob.fill(tail, vals)))


def job_checks(res, authorized):
    """Checks every job must pass besides its commands' results."""
    run = res["run"] or {}
    auth = run.get("auth") or {}
    end = run.get("end") or {}
    out = [
        ("job ended with step RC 0000 (no ABEND)", dict(res["step_rcs"]).get("POSIXT") == "0000"
         and not res["failures"], (res["step_rcs"], res["failures"])),
        ("POSIXT reached its end and understood every command", end.get("bad") == "0", end),
    ]
    if authorized:
        out.append(("authorized through SVC 244 (clib_apf_setup)", auth.get("rc") == "0"
                    and auth.get("isauth") == "1", auth))
    else:
        out.append(("not authorized (clib_apf_setup refused)", auth.get("rc") not in (None, "0")
                    and auth.get("isauth") == "0", auth))
        out.append(("no UFSD session was opened", (run.get("active") or {}).get("active") == "0",
                    run.get("active")))
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--users", type=Path, default=Path("/work/sysgen/users.conf"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    args = a.parse_args()
    users = ufsdg.users_conf(args.users)
    secrets = [p for _, p in users.values()]
    red = lambda s: re.sub("|".join(map(re.escape, secrets)), "<redacted>", s)  # noqa: E731
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = _load("mvs_smoke", LIB / "mvs-smoke.py")
    result = {"loadlib": pc.LOADLIB, "tests": [], "jobs": []}
    ok, tainted = True, False
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    g = Guest(smoke, h, args.mvsce, users, pc.LOADLIB)
    try:
        for _, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        result["ipl_seconds"] = round(time.time() - t0)
        print(f"IPL complete after {result['ipl_seconds']}s")
        g.send("$S PRT1")
        h.wait(r"\$HASP(160|170|000).*PRINTER1|\$HASP150|PRINTER1", 60)
        line, msgs = g.start_ufsd()
        result["ufsd_start"] = msgs
        if not re.search(ufsdg.UFSD_READY, line):
            raise RuntimeError(f"UFSD did not start: {line}")
        result["ufsd_mounts"] = g.command("F UFSD,MOUNT LIST", r"UFSD069I")
        xmit = args.xmit.read_bytes()
        result["xmit_sha256"] = hashlib.sha256(xmit).hexdigest()
        u, p = users["MVSCE01"]
        m = g.mark()
        guestjob.submit_ebcdic(deploy_deck(xmit, {"USER": u, "PASS": p, "HLQ": u, "VOLUME": "PUB000"}))
        g.wait_from(m, r"\$HASP395\s+OSEPDEP\s+ENDED", 600)
        time.sleep(5)
        rcs = smoke.step_rcs(args.mvsce / "printers" / "prt00e.txt", "OSEPDEP")
        want = {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000", "CLEANUP": "0000"}
        result["deploy"] = {"step_rcs": rcs, "expected": want}
        print(f"deploy: {rcs}")
        if dict(rcs) != want:
            raise RuntimeError(f"deploy failed: {rcs}")
        for job, (user, tests) in pc.jobs().items():
            print(f"===== {job} as {user}: {', '.join(t for t, _, _ in tests)}")
            try:
                res = g.job(job, user, pc.commands(tests))
            except Exception as e:  # noqa: BLE001
                res = {"job": job, "user": user, "error": f"{type(e).__name__}: {e}", "run": None,
                       "step_rcs": [], "failures": []}
                print(f"{job}: ERROR {res['error']}", file=sys.stderr)
            jc = [{"check": n, "ok": bool(o), "detail": d}
                  for n, o, d in job_checks(res, authorized=user != "MVSCE02")]
            result["jobs"].append({**{k: v for k, v in res.items() if k != "run"}, "checks": jc})
            for tid, title, checks in pc.evaluate(tests, res["run"]):
                checks = jc + checks          # a job failure fails each of its tests
                outcome = "PASS" if all(c["ok"] for c in checks) else "FAIL"
                for c in checks:
                    if not c["ok"]:
                        print(f"{tid}: CHECK FAIL {c['check']} {c['detail']}")
                print(f"{tid}: {outcome} ({sum(c['ok'] for c in checks)}/{len(checks)})")
                result["tests"].append({"id": tid, "title": title, "job": job, "outcome": outcome,
                                        "checks": checks})
            abends = g.unexpected_abends()
            if abends:
                tainted = True
                result.setdefault("ufsd_abends", []).extend(abends)
        result["ufsd_sessions_after"] = g.command("F UFSD,SESSIONS", r"UFSD05\dI")
        line, msgs = g.stop_ufsd()
        result["ufsd_stop"] = msgs
    except Exception as e:  # noqa: BLE001
        ok = False
        result["error"] = f"{type(e).__name__}: {e}"
        print(f"ERROR {result['error']}", file=sys.stderr)
    finally:
        rc = h.stop()
        hlog = ev / "hercules.log"
        if hlog.exists():
            hlog.write_text(red(hlog.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        stopped, missing = smoke.shutdown_check(h.console, mark)
        result.update(hercules_rc=rc, quit_fallback=h.quit_fallback, exited_before_shutdown=h.exited_early,
                      shutdown_messages=stopped, shutdown_missing=missing, total_seconds=round(time.time() - t0),
                      tainted=tainted)
        if h.quit_fallback or rc != 0 or h.exited_early or missing or tainted:
            ok = False
        if not result["tests"] or any(t["outcome"] != "PASS" for t in result["tests"]):
            ok = False
        (ev / "mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(red(guestjob.printer_text(args.mvsce)), encoding="utf-8")
        result["ok"] = bool(ok)
        (ev / "result.json").write_text(red(json.dumps(result, indent=1, default=str)) + "\n", encoding="utf-8")
        for t in result["tests"]:
            print(f"RESULT {t['id']} {t['outcome']} {t['title']}")
        print(f"posix: ok={ok} tainted={tainted} hercules rc={rc} shutdown_missing={missing} "
              f"total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
