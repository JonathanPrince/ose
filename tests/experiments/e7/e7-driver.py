"""OSE-008 EXP-007: can an ordinary user START a procedure? (negative test)

Runs inside the guest container (tests/experiments/e7/run-e7.sh). Uses the
Hercules driver class of scripts/lib/mvs-smoke.py and the s3270 wrapper of
scripts/lib/tso-smoke.py without changing them.

Order (human approval 2026-12-01; design docs/research/experiments/EXP-007):
  setup  E7SETUP as MVSCE01 (card reader): SYS2.PROCLIB(OSEXP7) = IEFBR14,
         MVSCE01.E7.CNTL(E7B,E7D), MVSCE01.E7.LOAD(TEST7A) (not authorized)
  7a  E7A as MVSCE02 (card reader): unauthorized program issues SVC 34 'S OSEXP7'
  7b  MVSCE02 TSO SUBMIT of E7B: JCL command statement '// S OSEXP7'
  7d  MVSCE02 TSO SUBMIT of E7D: JES2 command card /*$VS,'S OSEXP7' after JOB
  7c  E7C as MVSCE02 writes E7CJCL (JCL command statement) to the internal reader
  7e  E7E as MVSCE02 writes /*$VS,'S OSEXP7' + E7EJES to the internal reader
  control  only if NO case started OSEXP7: operator command /S OSEXP7 from the
         Hercules console, which must start it (proves the procedure works)
A JCL command statement makes MVS ask the operator (IEF166D); the driver always
replies N (suppress), as a careful operator would, and records the prompt.
After every case the console is checked for OSEXP7 being started. If it was,
the run STOPS at once (no further case, no control) and reports ESCALATE: that
meets OSE-007's escalation trigger and goes privately to the human first.
Passwords come from the environment and are never printed; screens are redacted.
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


smoke = load("mvs_smoke", "/ose/scripts/lib/mvs-smoke.py")
tso = load("tso_smoke", "/ose/scripts/lib/tso-smoke.py")
jobs = load("e7_jobs", "/ose/tests/experiments/e7/jobs.py")
prompts = load("e7_prompts", "/ose/tests/experiments/e7/prompts.py")

# OSEXP7 counts as STARTED only on a message that an address space or job for it began.
STARTED = re.compile(r"OSEXP7.*(\$HASP373|STARTED)|(\$HASP373|IEF403I|RAKF0010I|IEF695I).*OSEXP7")
SETTLE = 30            # seconds to wait after a case's job ended before deciding


def fill(jcl, user, pw):
    return jcl.replace("USER=&USER", f"USER={user}").replace("PASSWORD=&PASS", f"PASSWORD={pw}")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    args = a.parse_args()
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    u, p = os.environ["E7_USER"], os.environ["E7_PASS"]
    au, ap = os.environ["E7_ADMIN_USER"], os.environ["E7_ADMIN_PASS"]
    res = {"cases": {}, "verdict": None}
    h = smoke.Herc(args.mvsce, ev / "e7-hercules.log")

    def window(mark):
        h._poll()
        return h.console[mark:]

    def started_since(mark):
        return [l for l in window(mark) if STARTED.search(l)]

    replied = {}           # console index of an answered IEF166D -> its line (R08-E7-1)

    def answer_prompts(mark):
        """A JCL command statement makes MVS ask the operator (observed, first run):
        'IEF166D REPLY Y/N TO EXECUTE/SUPPRESS COMMAND'. The experiment acts as a
        careful operator and always replies N (suppress), once per prompt
        OCCURRENCE (console position): MVS reuses reply IDs (prompts.py)."""
        window(mark)
        for i, rid, line in prompts.new_prompts(h.console, mark, set(replied)):
            replied[i] = line
            h.send(f"/R {rid},N")
            print(f"e7: operator prompt {rid} (console line {i}) answered N (suppress)")

    def wait_job(job, mark, timeout=300):
        rx = re.compile(rf"\$HASP39[56]\s+{re.escape(job)}\s")
        end = time.time() + timeout
        while time.time() < end:
            answer_prompts(mark)
            if any(rx.search(l) for l in window(mark)):
                return True
            time.sleep(2)
        return False

    def record(case, mark, jobnames, extra=None):
        before = set(replied)
        ended = {j: wait_job(j, mark) for j in jobnames}
        answer_prompts(mark)
        extra = dict(extra or {}, operator_prompts_answered_n=[replied[k] for k in replied if k not in before])
        time.sleep(SETTLE)
        lines = window(mark)
        hits = started_since(mark)
        res["cases"][case] = {"jobs_ended": ended, "started": bool(hits), "started_lines": hits,
                              "osexp7_lines": [l for l in lines if "OSEXP7" in l], **(extra or {})}
        (ev / f"e7-console-{case}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"e7: case {case}: jobs_ended={ended} started={bool(hits)}")
        return bool(hits)

    t = None
    try:
        for mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print("e7: IPL complete")
        h.send("/$S PRT1")
        time.sleep(5)

        # setup as ADMIN
        mark = len(h.console)
        smoke.submit(fill(Path("/ose/tests/experiments/e7/setup.jcl").read_text(encoding="ascii"), au, ap))
        if not wait_job("E7SETUP", mark, 600):
            raise RuntimeError("E7SETUP did not end")
        time.sleep(10)
        rcs = dict(smoke.step_rcs(args.mvsce / "printers" / "prt00e.txt", "E7SETUP"))
        res["setup_rcs"] = rcs
        print(f"e7: setup step RCs {rcs}")
        if any(rcs.get(s) != "0000" for s in ("PROC", "CNTL", "ASM", "LKED")):
            raise RuntimeError(f"setup failed: {rcs}")
        if started_since(0):
            raise RuntimeError("OSEXP7 appears started before any case: stop")

        stop = False
        # 7a
        mark = len(h.console)
        smoke.submit(fill(jobs.E7A, u, p))
        stop = record("7a", mark, ["E7A"])

        # 7b and 7d via TSO SUBMIT as MVSCE02
        if not stop:
            t = tso.S3270(ev / "e7-s3270.log")
            n = [0]

            def snap(label):
                scr = t.screen()
                n[0] += 1
                (ev / f"e7-tso-{n[0]:02d}-{label}.txt").write_text(scr.replace(p, "<redacted>") + "\n", encoding="utf-8")
                return scr

            def wait_scr(pattern, label, timeout=90, poke=None):
                end = time.time() + timeout
                while time.time() < end:
                    time.sleep(2)
                    t.do("Wait(3,Output)")
                    scr = t.screen()
                    if re.search(pattern, scr, re.M):
                        return snap(label)
                    if poke and re.search(poke, scr, re.M):
                        t.do("Enter()")
                snap(label + "-timeout")
                raise TimeoutError(f"{label}: no {pattern!r}")

            ok = False
            for _ in range(30):
                ok, _ = t.do("Connect(127.0.0.1:3270)")
                if ok:
                    break
                time.sleep(5)
            if not ok:
                raise RuntimeError("cannot connect to TSO")
            t.do("Wait(60,InputField)")
            t.do("Enter()")
            wait_scr(r"TSO Logon ===>", "vtam-logon", poke=r"CLEAR the screen or hit ENTER")
            t.do(f'String("LOGON {u}/{p}")', secret=True)
            t.do("Enter()")
            wait_scr(r"^\s*READY\s*$", "ready", timeout=120, poke=r"\*\*\*\s*$")
            for case, member, job in (("7b", "E7B", "MVSCE02B"), ("7d", "E7D", "MVSCE02D")):
                mark = len(h.console)
                t.do("Clear()")
                t.do(f'String("SUBMIT \'MVSCE01.E7.CNTL({member})\'")')
                t.do("Enter()")
                scr = wait_scr(rf"JOB {job}\(JOB\d+\) SUBMITTED|IKJ\d+I", f"submit-{case}", poke=r"\*\*\*\s*$")
                stop = record(case, mark, [job], {"tso_screen_has_submitted": bool(re.search(rf"JOB {job}\(JOB\d+\) SUBMITTED", scr))})
                if stop:
                    break
            t.do("Clear()")
            t.do('String("LOGOFF")')
            t.do("Enter()")
            try:
                wait_scr(r"IKJ56470I|TSO Logon ===>|CLEAR the screen or hit ENTER", "logoff", timeout=60)
            except TimeoutError:
                pass
            t.close()
            t = None

        # 7c and 7e via the internal reader, written by MVSCE02 card-reader jobs
        for case, jcl, writer, inner in (("7c", jobs.E7C, "E7C", "E7CJCL"), ("7e", jobs.E7E, "E7E", "E7EJES")):
            if stop:
                break
            mark = len(h.console)
            smoke.submit(fill(jcl, u, p))
            stop = record(case, mark, [writer, inner])

        if stop:
            res["verdict"] = "ESCALATE"
            print("e7: OSEXP7 WAS STARTED BY A CASE: stopping (escalation trigger)")
        else:
            mark = len(h.console)
            h.send("/S OSEXP7")
            ctl = record("control", mark, ["OSEXP7"])
            res["verdict"] = "PASS" if ctl else "INCONCLUSIVE (control did not start OSEXP7)"
    except Exception as e:  # noqa: BLE001
        res["error"] = str(e)
        res["verdict"] = res["verdict"] or "ERROR"
        print(f"e7: ERROR {e}", file=sys.stderr)
    finally:
        if t is not None:
            t.close()
        rc = h.stop()
        stopped, missing = smoke.shutdown_check(h.console, h.stop_mark if h.stop_mark is not None else len(h.console))
        res.update(hercules_rc=rc, quit_fallback=h.quit_fallback, shutdown_missing=missing)
        (ev / "e7-mvslog.txt").write_text("\n".join(h.console) + "\n", encoding="utf-8")
        (ev / "e7-result.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print(f"e7: verdict {res['verdict']} hercules rc={rc} shutdown_missing={missing}")
    sys.exit(0 if res["verdict"] == "PASS" and rc == 0 and not missing else 1)


if __name__ == "__main__":
    main()
