"""Install and test an MVP package on a leased guest (OSE-014, ADR-0007).

Package-neutral: the package is a directory built by `scripts/build.sh package DIR`
(artifacts/packages/<NAME>/: manifest.json, mvp/cache.line, mvp/desc/NAME,
mvp/packages/NAME). Runs in the pinned tools image, in the MVSCE/ directory of
the leased volume (scripts/pkg-guest.sh starts it through guest_run).

  mvp_guest.py --mode install --pkg DIR --mvp-commit SHA --mvp-patch FILE --evidence DIR
      before IPL: admit the guest's MVP clone (HEAD = pin; only MVP, cache and MVP.ini
      may differ from it), reset MVP and cache to the pin, apply P-02, set
      git_pull = no, register the package files;
      then as the ADMIN user (GUEST_ADMIN_USER): EXEC MVP,ACTION='UPDATE' and
      EXEC MVP,INSTALL='NAME'; verify the module in the target library, the package
      in MVP.PACKAGES and exactly one MVP.MVPDB record; as the non-admin user
      (GUEST_USER): batch run (step RC and exact output) and TSO CALL (exact output);
      finally a repeat INSTALL, whose outcome is recorded (MVP has no uninstall).
  mvp_guest.py --mode check-absent --pkg DIR --evidence DIR
      the package's library is not cataloged and MVP.MVPDB has no record of it
      (after an OSE-009 restore).
Exit 0 only if every check passed and the shutdown was clean (OSE-003 rules).
MVP's own step RC is not trusted on its own: MVP.rexx prints MVP999E and often
returns 0 on failure, so every outcome is also read from the console and spool.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LIB = Path("/ose/scripts/lib")
GUESTJOB = Path(__file__).resolve().parents[2] / "scripts" / "lib" / "guestjob.py"   # shared job helpers
MVPDIR = Path("/work/sysgen/MVSCE/MVP")
JOB_TIMEOUT = 900


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GuestFail(Exception):
    pass


# ------------------------------------------------------------------ package
def load_package(d: Path) -> dict:
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    for rel, h in m["files"].items():
        got = hashlib.sha256((d / rel).read_bytes()).hexdigest()
        if got != h:
            raise GuestFail(f"package file {rel} sha256 {got} differs from manifest.json ({h}): rebuild the package")
    return m


# ------------------------------------------------------------------ MVP clone
def git(*args, check=True):
    p = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(MVPDIR), *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise GuestFail(f"git {' '.join(args)} failed (rc {p.returncode}): {p.stderr.strip()[-300:]}")
    return p.stdout


def prepare_mvp(pin: str, patch: Path, pkgdir: Path, pkg: dict, ev: Path, log):
    head = git("rev-parse", "HEAD").strip()
    if head != pin:
        raise GuestFail(f"guest MVP clone is at {head}, not the pin {pin}")
    changed = set(git("diff", "--name-only", pin).split())
    if not changed <= {"MVP", "cache", "MVP.ini"}:
        raise GuestFail(f"guest MVP clone has unexpected changes against the pin: {sorted(changed)}")
    git("checkout", pin, "--", "MVP", "cache")                  # back to the pin (MVP.ini keeps its password)
    git("apply", "--check", str(patch))
    git("apply", str(patch))
    ini = MVPDIR / "MVP.ini"
    lines = ini.read_text(encoding="utf-8").splitlines()
    lines = [l for l in lines if not re.match(r"\s*git_pull\s*=", l)]
    sect = next((i for i, l in enumerate(lines) if l.strip().lower() == "[default]"), None)
    if sect is None:
        raise GuestFail("MVP.ini has no [DEFAULT] section")
    lines.insert(sect + 1, "git_pull = no")
    ini.write_text("\n".join(lines) + "\n", encoding="utf-8")
    name = pkg["package"]["name"]
    with (MVPDIR / "cache").open("a", encoding="ascii") as f:
        f.write((pkgdir / "mvp" / "cache.line").read_text(encoding="ascii"))
    shutil.copyfile(pkgdir / "mvp" / "desc" / name, MVPDIR / "desc" / name)
    shutil.copyfile(pkgdir / "mvp" / "packages" / name, MVPDIR / "packages" / name)
    after = set(git("diff", "--name-only", pin).split())
    if not after <= {"MVP", "cache", "MVP.ini"} or "MVP" not in after:
        raise GuestFail(f"after preparation the MVP clone differs from the pin in {sorted(after)}")
    (ev / "mvp-clone.txt").write_text(
        f"HEAD {head}\nchanged against the pin: {sorted(after)}\n\n{git('diff', '--stat', pin)}\n"
        f"untracked:\n{git('status', '--porcelain', '--untracked-files=all')}\n", encoding="utf-8")
    log(f"MVP clone at the pin {pin[:8]}, P-02 applied, git_pull = no, {name} registered")


# ------------------------------------------------------------------ jobs
def job_card(job, desc, user, pw):
    return (f"//{job:<8} JOB (MVP),'{desc}',CLASS=A,MSGCLASS=A,\n"
            f"//             MSGLEVEL=(1,1),USER={user},PASSWORD={pw}\n")


STEP_RX = r"IEF142I\s+{job}\s+(?:(\S+)\s+)?(\S+)\s+-\s+STEP WAS EXECUTED\s+-\s+COND CODE\s+(\d{{4}})"


def run(h, hg, mvsce, job, jcl, result, log):
    """Submit, wait for $HASP395, collect step RCs (proc steps too), failures and the
    console lines of the job's run, including MVP999E/MVPnnn messages."""
    if any(re.search(rf"\$HASP395\s+{re.escape(job)}\s+ENDED", l) for l in h.console):
        raise GuestFail(f"job name {job} was used before in this IPL")      # Herc.wait would match the old one
    start = len(h.console)
    printed = len(hg.printer_text(mvsce))          # parse only what this job prints
    hg.submit_ebcdic(b"".join(hg.jcl_cards(jcl)))
    log(f"submitted {job}")
    h.wait(rf"\$HASP395\s+{re.escape(job)}\s+ENDED", JOB_TIMEOUT)
    rx = re.compile(STEP_RX.format(job=re.escape(job)))
    text, steps = "", []
    for _ in range(45):                           # the printer writes after the job ends
        h._poll()
        text = hg.printer_text(mvsce)[printed:]
        steps = [(m.group(1) or "", m.group(2), m.group(3)) for m in rx.finditer(text)]
        if steps or hg.job_failures(text, job):
            break
        time.sleep(2)
    time.sleep(2)
    h._poll()
    text = hg.printer_text(mvsce)[printed:]
    steps = [(m.group(1) or "", m.group(2), m.group(3)) for m in rx.finditer(text)]
    console = h.console[start:]
    mvp_errors = [l for l in console if "MVP999E" in l]
    r = {"steps": steps, "failures": hg.job_failures(text, job), "mvp_errors": mvp_errors,
         "mvp_messages": [l for l in console if re.search(r"\bMVP\d{3}[IEW]\b", l)]}
    result.setdefault("jobs", {})[job] = r
    log(f"{job}: steps {steps} mvp_errors {len(mvp_errors)} failures {r['failures']}")
    return r, text, console


# MVP999E texts that are tolerated, each only when the independent check of the jobs
# MVP submitted passes. "CANNOT CHECK JOB LOG": GET_JOBNUM's MTT() read failed once
# before SUBMIT_WORK_JCL; MVP then checks #nnnJCL against job number -1, i.e. it could
# match an older job of the same name (research 2026-11-27-mvp-package-workflow).
KNOWN_MVP_ERRORS = ("MVP999E - ERROR - CANNOT CHECK JOB LOG",)
ACTRT_RX = re.compile(r"JOB\s+(\d+)\s+IEFACTRT\s+(\S+)\s*/[^/]*/[^/]*/[^/]*/(\S+?)/(\S+)\s*$")


def mvp_submitted_jobs(console, package):
    """The package jobs MVP ran during this install, from the console lines after the
    install job started: {jobname: {"number", "steps": [(step, cc)], "ended"}}. Jobs:
    the package's receive job (named like the package) and each #nnnJCL."""
    jobs = {}
    for l in console:
        m = ACTRT_RX.search(l)
        if m and (m.group(4) == package or re.fullmatch(r"#\d{3}JCL", m.group(4))):
            j = jobs.setdefault(m.group(4), {"number": m.group(1), "steps": [], "ended": False})
            j["steps"].append((m.group(2), m.group(3)))
        m = re.search(r"JOB\s+(\d+)\s+IEF404I\s+(\S+)\s+-\s+ENDED", l)
        if m and m.group(2) in jobs and jobs[m.group(2)]["number"] == m.group(1):
            jobs[m.group(2)]["ended"] = True
    return jobs


def members_listed(text, dsn):
    lines = [l.rstrip() for l in text.split("\n")]
    for i, l in enumerate(lines):
        if l.strip() == dsn:
            for j in range(i + 1, min(i + 12, len(lines))):
                # stay inside this data set's LISTDS block: never read into the next
                # command's output (observed: an absent library followed by MVP.PACKAGES)
                if re.match(r"\s*(LISTDS|LISTCAT)\s", lines[j]) or lines[j].strip() == "END" \
                        or lines[j].startswith("IKJ"):
                    return None
                if lines[j].strip() == "--MEMBERS--":
                    out = []
                    for k in range(j + 1, len(lines)):
                        m = re.fullmatch(r"\s+([A-Z@#${][A-Z0-9@#${]{0,7})(?:\s+ALIAS\(.*)?", lines[k])
                        if not m:
                            break
                        out.append(m.group(1))
                    return out
    return None


def mvpdb_entries(text, name):
    return [l.strip() for l in text.split("\n") if re.fullmatch(rf"\s*{re.escape(name)}\s+\S+\s*", l)]


# The verification job (see verify() in main): both steps must have executed with 0000.
VERIFY_STEPS = [("", "LIST", "0000"), ("", "DB", "0000")]


def job_clean(r, steps=None):
    """The job ran: no JCL error or ABEND, at least one executed step and, if given,
    exactly these (procstep, step, code) steps. Only then is its output evidence (R14-1)."""
    return not r["failures"] and bool(r["steps"]) and (steps is None or [tuple(s) for s in r["steps"]] == steps)


def absent_checks(r, text, lib, name):
    """[(check, ok, detail)] for check-absent. An unread listing or database is no
    evidence of absence, so each absence check also requires the verification job."""
    ran = job_clean(r, VERIFY_STEPS)
    mods = members_listed(text, lib)
    db = mvpdb_entries(text, name)
    gone = re.search(rf"IKJ58503I DATA SET '?{re.escape(lib)}'? NOT IN CATALOG", text)
    return [
        ("absent: verification job LIST and DB executed 0000, no JCL error or ABEND", ran,
         f"steps {r['steps']} failures {r['failures']}"),
        ("absent: target library not cataloged", ran and mods is None and bool(gone), f"members {mods}"),
        ("absent: no MVP.MVPDB record", ran and db == [], str(db)),
    ]


def tso_call(tso, ev, user, pw, dsn, parm, want, label):
    t = tso.S3270(ev / f"tso-{label}-s3270.log")
    n = 0
    seen = {"ready": False, "output": False, "logoff": False}

    def snap(tag):
        nonlocal n
        scr = t.screen()
        n += 1
        (ev / f"tso-{label}-{n:02d}-{tag}.txt").write_text(scr.replace(pw, "<redacted>") + "\n", encoding="utf-8")
        return scr

    def wait_for(pattern, tag, timeout=60, poke=None, fail=True):
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(2)
            t.do("Wait(3,Output)")
            scr = t.screen()
            if re.search(pattern, scr, re.M):
                return snap(tag)
            if poke and re.search(poke, scr, re.M):
                t.do("Enter()")
        snap(tag + "-timeout")
        if fail:
            raise TimeoutError(f"TSO {tag}: no {pattern!r} within {timeout}s")
        return None

    try:
        ok, end = False, time.time() + 300
        while time.time() < end and not ok:
            ok, _ = t.do("Connect(127.0.0.1:3270)")
            if not ok:
                time.sleep(5)
        if not ok:
            raise RuntimeError("cannot connect to 127.0.0.1:3270")
        t.do("Wait(60,InputField)")
        snap("connected")
        t.do("Enter()")
        wait_for(r"TSO Logon ===>", "vtam-logon", poke=r"CLEAR the screen or hit ENTER")
        t.do(f'String("LOGON {user}/{pw}")', secret=True)
        t.do("Enter()")
        wait_for(r"^\s*READY\s*$", "ready", timeout=120, poke=r"\*\*\*\s*$")
        seen["ready"] = True
        t.do("Clear()")
        t.do(f'String("CALL \'{dsn}\' \'{parm}\'")')
        t.do("Enter()")
        seen["output"] = wait_for(rf"^\s*{re.escape(want)}\s*$", "call", timeout=60, poke=r"\*\*\*\s*$",
                                  fail=False) is not None
        t.do("Clear()")
        t.do('String("LOGOFF")')
        t.do("Enter()")
        wait_for(r"IKJ56470I|TSO Logon ===>|CLEAR the screen or hit ENTER", "logoff", timeout=60)
        seen["logoff"] = True
    except Exception as e:  # noqa: BLE001
        seen["error"] = str(e)
    finally:
        t.close()
    return seen


# ------------------------------------------------------------------ main
def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mode", choices=("install", "check-absent"), required=True)
    a.add_argument("--pkg", type=Path, required=True)
    a.add_argument("--mvp-commit")
    a.add_argument("--mvp-patch", type=Path)
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    args = a.parse_args()
    user, pw = os.environ["GUEST_USER"], os.environ["GUEST_PASS"]
    au, ap = os.environ.get("GUEST_ADMIN_USER", ""), os.environ.get("GUEST_ADMIN_PASS", "")
    if not au or not ap:
        a.error("GUEST_ADMIN_USER/GUEST_ADMIN_PASS are required (MVP needs an ADMIN user)")
    if args.mode == "install" and not (args.mvp_commit and args.mvp_patch):
        a.error("--mode install needs --mvp-commit and --mvp-patch")
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    result = {"mode": args.mode, "checks": {}}
    lines = []

    def log(msg):
        msg = msg.replace(pw, "<redacted>").replace(ap, "<redacted>")
        print(msg, flush=True)
        lines.append(msg)

    def check(name, ok, detail=""):
        result["checks"][name] = {"ok": bool(ok), "detail": detail}
        log(f"CHECK {name}: {'ok' if ok else 'FAIL'} {detail}")
        return ok

    smoke = load("mvs_smoke", LIB / "mvs-smoke.py")
    hg = load("guestjob", GUESTJOB)
    pkg = load_package(args.pkg)
    c = pkg["package"]
    name, lib, module, ver = c["name"], c["library"], c["module"], c["version"]
    result["package"] = {"name": name, "version": ver, "library": lib, "module": module}
    if args.mode == "install":
        prepare_mvp(args.mvp_commit, args.mvp_patch, args.pkg, pkg, ev, log)
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / f"{args.mode}-hercules.log")
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        log(f"IPL complete after {round(time.time() - t0)}s")
        h.send("/$S PRT1")
        h.wait(r"\$HASP(160|170|000).*PRINTER1|\$HASP150|PRINTER1", 60)
        def verify(job):   # each verification job needs its own name (see run)
            return (job_card(job, "MVP CHECK", au, ap)
                    + "//LIST     EXEC PGM=IKJEFT01\n//SYSTSPRT DD  SYSOUT=*\n//SYSTSIN  DD  *\n"
                    + f" LISTDS '{lib}' MEMBERS\n LISTDS 'MVP.PACKAGES' MEMBERS\n/*\n"
                    + "//DB       EXEC PGM=IEBGENER\n//SYSPRINT DD  SYSOUT=*\n//SYSIN    DD  DUMMY\n"
                    + "//SYSUT1   DD  DSN=MVP.MVPDB,DISP=SHR\n//SYSUT2   DD  SYSOUT=*\n//\n")
        if args.mode == "install":
            # 1. register the package with MVP's offline UPDATE (P-02)
            r, _, _ = run(h, hg, args.mvsce, "MVPUPD",
                          job_card("MVPUPD", "MVP UPDATE", au, ap) + "//MVPUPD   EXEC MVP,ACTION='UPDATE'\n//\n",
                          result, log)
            herc_log = (ev / f"{args.mode}-hercules.log").read_text(encoding="utf-8", errors="replace")
            check("update: MVP job ran, no JCL error or ABEND", job_clean(r), f"{r['steps']} {r['failures']}")
            check("update: no MVP999E", not r["mvp_errors"], str(r["mvp_errors"][:3]))
            check("update: git pull skipped (P-02)", "MVP103I - git pull skipped" in herc_log)
            check("update: MVP clone still at the pin", git("rev-parse", "HEAD").strip() == args.mvp_commit)
            # 2. install through MVP
            r, _, console = run(h, hg, args.mvsce, "MVPINS",
                                job_card("MVPINS", "MVP INSTALL", au, ap) + f"//MVPINS   EXEC MVP,INSTALL='{name}'\n//\n",
                                result, log)
            check("install: MVP job steps 0000, no JCL error or ABEND",
                  job_clean(r) and all(s[2] == "0000" for s in r["steps"]), f"{r['steps']} {r['failures']}")
            # the jobs MVP submitted, checked independently of MVP (it may not have checked them itself)
            sub = mvp_submitted_jobs(console, name)
            result["mvp_submitted_jobs"] = sub
            jobs_ok = (name in sub and "#001JCL" in sub
                       and all(j["ended"] and j["steps"] and all(cc == "00000" for _, cc in j["steps"])
                               for j in sub.values()))
            check("install: MVP-submitted jobs ran in this install, all steps 00000", jobs_ok, str(sub))
            unknown = [l for l in r["mvp_errors"] if not any(k in l for k in KNOWN_MVP_ERRORS)]
            known = [l for l in r["mvp_errors"] if l not in unknown]
            result["mvp_known_errors"] = known
            check("install: no MVP999E other than known upstream defects", not unknown, str(unknown[:3]))
            if known:
                check("install: known MVP999E only with independently verified jobs", jobs_ok, str(known))
            # 3. verify the installation by listing
            r, text, _ = run(h, hg, args.mvsce, "MVPCHK", verify("MVPCHK"), result, log)
            check("installed: verification job LIST and DB executed 0000, no JCL error or ABEND",
                  job_clean(r, VERIFY_STEPS), f"{r['steps']} {r['failures']}")
            mods = members_listed(text, lib)
            pkgs = members_listed(text, "MVP.PACKAGES")
            db = mvpdb_entries(text, name)
            result.update(library_members=mods, mvp_packages_has=bool(pkgs and name in pkgs), mvpdb=db)
            check("installed: module in the target library", mods is not None and module in mods, f"{lib}: {mods}")
            check("installed: package in MVP.PACKAGES", bool(pkgs and name in pkgs))
            check("installed: exactly one MVP.MVPDB record", db == [f"{name} {ver}"], str(db))
            # 4. runtime as the non-admin user
            t = c["test"]
            run_jcl = (job_card("PKGRUN", "PACKAGE RUN", user, pw)
                       + f"//RUN      EXEC PGM={module},PARM='{t['batch_parm']}'\n"
                       + f"//STEPLIB  DD  DSN={lib},DISP=SHR\n//SYSPRINT DD  SYSOUT=*\n//\n")
            r, text, _ = run(h, hg, args.mvsce, "PKGRUN", run_jcl, result, log)
            out_lines = [l.strip() for l in text.split("\n") if l.strip() == t["batch_output"]]
            check("runtime: batch step RC, no JCL error or ABEND",
                  job_clean(r) and [s[2] for s in r["steps"]] == [t["batch_rc"]],
                  f"{r['steps']} want {t['batch_rc']} failures {r['failures']}")
            check("runtime: batch output exact", len(out_lines) >= 1, repr(t["batch_output"]))
            tso = load("tso_smoke", LIB / "tso-smoke.py")
            seen = tso_call(tso, ev, user, pw, f"{lib}({module})", t["tso_parm"], t["tso_output"], "run")
            result["tso"] = seen
            check("runtime: TSO CALL output exact", seen["ready"] and seen["output"] and seen["logoff"], str(seen))
            # 5. a second install of an installed package: record what MVP does
            r, text, console = run(h, hg, args.mvsce, "MVPIN2",
                                   job_card("MVPIN2", "MVP REINSTALL", au, ap) + f"//MVPIN2   EXEC MVP,INSTALL='{name}'\n//\n",
                                   result, log)
            said = [l.strip() for l in text.split("\n") if "INSTALLED" in l.upper()][:5]
            result["repeat_install"] = {"messages": said, "mvp_errors": r["mvp_errors"], "steps": r["steps"]}
            check("repeat install: MVP job steps 0000, no JCL error or ABEND",
                  job_clean(r) and all(s[2] == "0000" for s in r["steps"]), f"{r['steps']} {r['failures']}")
            r2, text2, _ = run(h, hg, args.mvsce, "MVPCK2", verify("MVPCK2"), result, log)
            check("repeat install: verification job LIST and DB executed 0000, no JCL error or ABEND",
                  job_clean(r2, VERIFY_STEPS), f"{r2['steps']} {r2['failures']}")
            db2 = mvpdb_entries(text2, name)
            mods2 = members_listed(text2, lib)
            check("repeat install: still exactly one MVP.MVPDB record", db2 == [f"{name} {ver}"], str(db2))
            check("repeat install: module still installed", mods2 is not None and module in mods2)
        else:
            r, text, _ = run(h, hg, args.mvsce, "MVPCHK", verify("MVPCHK"), result, log)
            for n, ok, detail in absent_checks(r, text, lib, name):
                check(n, ok, detail)
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        check("run completed", False, str(e))
    finally:
        rc = h.stop()
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        stopped, missing = smoke.shutdown_check(h.console, mark)
        clean = rc == 0 and not h.quit_fallback and not h.exited_early and not missing
        check("clean shutdown", clean, f"rc {rc} missing {missing}")
        red = lambda s: s.replace(pw, "<redacted>").replace(ap, "<redacted>")  # noqa: E731
        (ev / f"{args.mode}-mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / f"{args.mode}-prt00e.txt").write_text(red(hg.printer_text(args.mvsce)), encoding="utf-8")
        hl = ev / f"{args.mode}-hercules.log"
        if hl.exists():
            hl.write_text(red(hl.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        result["ok"] = all(v["ok"] for v in result["checks"].values())
        (ev / f"{args.mode}-result.json").write_text(red(json.dumps(result, indent=1)) + "\n", encoding="utf-8")
        log(f"{args.mode}: ok={result['ok']} total {round(time.time() - t0)}s")
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
