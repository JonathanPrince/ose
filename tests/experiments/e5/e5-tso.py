"""OSE-007 experiment E-5, case (a): MVSCE02 logs on to TSO and SUBMITs a job
whose card names neither USER= nor PASSWORD= (MVSCE01.E5.CNTL(E5A), job
MVSCE02A). Then waits until that job and the internal-reader job E5PRODB
(case b, submitted by the setup job) have ended and printed.

Runs inside the guest container while tests/experiments/e5/run-e5.sh holds MVS
up (mvs-smoke.py --hold-for-tso). Built on scripts/lib/tso-smoke.py; the
password comes from TSO_PASS and is redacted from every saved screen and from
the s3270 log. Reads the hardcopy log and the printer file only to wait.
Exit 0 only if READY, "JOB MVSCE02A(JOBnnnnn) SUBMITTED" (no message ID on 3.8j), both jobs ending and both jobs'
output on the printer were all seen.
"""
import argparse
import importlib.util
import os
import re
import sys
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("tso_smoke", "/ose/scripts/lib/tso-smoke.py")
tso_smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tso_smoke)
S3270 = tso_smoke.S3270

JOBS = ("MVSCE02A", "E5PRODB")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--host", default="127.0.0.1:3270")
    a.add_argument("--timeout", type=int, default=300)
    args = a.parse_args()
    user, pw = os.environ["TSO_USER"], os.environ["TSO_PASS"]
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    n = 0
    t = S3270(ev / "e5-s3270.log")

    def snap(label):
        nonlocal n
        scr = t.screen()
        n += 1
        (ev / f"e5-tso-{n:02d}-{label}.txt").write_text(scr.replace(pw, "<redacted>") + "\n", encoding="utf-8")
        return scr

    def wait_for(pattern, label, timeout=60, poke=None):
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
        raise TimeoutError(f"{label}: no {pattern!r} within {timeout}s")

    def wait_file(path, pattern, timeout):
        end = time.time() + timeout
        rx = re.compile(pattern, re.M)
        while time.time() < end:
            if path.exists() and rx.search(path.read_text(encoding="latin-1")):
                return True
            time.sleep(3)
        return False

    seen = {"ready": False, "submitted": False, "logoff": False}
    try:
        end = time.time() + args.timeout
        ok = False
        while time.time() < end and not ok:
            ok, _ = t.do(f"Connect({args.host})")
            if not ok:
                time.sleep(5)
        if not ok:
            raise RuntimeError(f"cannot connect to {args.host}")
        t.do("Wait(60,InputField)")
        snap("connected")
        t.do("Enter()")
        wait_for(r"TSO Logon ===>", "vtam-logon", poke=r"CLEAR the screen or hit ENTER")
        t.do(f'String("LOGON {user}/{pw}")', secret=True)
        t.do("Enter()")
        wait_for(r"^\s*READY\s*$", "ready", timeout=120, poke=r"\*\*\*\s*$")
        seen["ready"] = True
        t.do("Clear()")
        t.do('String("SUBMIT \'MVSCE01.E5.CNTL(E5A)\'")')
        t.do("Enter()")
        # MVS 3.8j prints no message ID here (observed 2026-12-01, first E-5 run)
        wait_for(r"JOB MVSCE02A\(JOB\d+\) SUBMITTED", "submitted", timeout=60, poke=r"\*\*\*\s*$")
        seen["submitted"] = True
        t.do("Clear()")
        t.do('String("LOGOFF")')
        t.do("Enter()")
        wait_for(r"IKJ56470I|TSO Logon ===>|CLEAR the screen or hit ENTER", "logoff", timeout=60)
        seen["logoff"] = True
    except Exception as e:  # noqa: BLE001
        print(f"e5-tso: ERROR {e}", file=sys.stderr)
    finally:
        t.close()
    # both jobs must end (or be refused) and reach the printer before shutdown
    log, prt = args.mvsce / "mvslog.txt", args.mvsce / "printers" / "prt00e.txt"
    for job in JOBS:
        seen[f"{job}-ended"] = wait_file(log, rf"\$HASP39[56]\s+{job}\s", 300)
        seen[f"{job}-printed"] = wait_file(prt, rf"IEF(142I|272I|404I|453I)\s+{job}\s", 180)
    time.sleep(20)                                  # let the printer finish the job log
    print("e5-tso: " + " ".join(f"{k}={v}" for k, v in seen.items()))
    (ev / "e5-tso-result.txt").write_text("\n".join(f"{k}: {v}" for k, v in seen.items()) + "\n")
    sys.exit(0 if all(seen.values()) else 1)


if __name__ == "__main__":
    main()
