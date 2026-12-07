"""OSE-202 guest driver: EXP-004, resource recovery on exit, ABEND, DETACH
(ends 1-4) and, only with --step5, memory termination of a started address
space holding CSA (step 5). Disposable guest restored from the OSE-009
baseline. Human approvals (tasks/OSE-202): A2 (ends 1-4, unauthorized) and
A3 (step 5's authorized helper; it runs only after its independent review).

Runs in the pinned tools image through scripts/lib/common.sh guest_run:

  exp4_guest.py --evidence DIR --xmit EXP4LOAD.xmit [--step5]

One IPL:
 1. $S PRT1; deploy EXP4LOAD (EXP4D, EXP4C, EXP2P) into <admin>.OSE.EXP4.LOAD.
 2. Ends 1-4: one job each as the ordinary user, EXP4D PARM=RETURN, ABEND,
    S0C4, DETACH; the child's data set <user>.OSE.EXP4.Mn is catalogued by
    the job (DISP=(NEW,CATLG,CATLG)); a COND=EVEN step lists, prints and
    deletes it.
 3. Step 5 (--step5 only; run.sh opens it through step5_gate.py): add
    SYS2.PROCLIB(OSEXP4) and the helper SYS2.LINKLIB(OSEX4H)
    (step5-setup.jcl, admin); probe CSA (EXP2P) S5BASE; `S OSEXP4` (the
    helper takes 4 KiB of CSA and waits); probe S5HELD; `C OSEXP4`; probe
    S5CANCEL, and S5LATE 60 s later. Nothing is freed afterwards (review
    R202-2: no FREE path); delete the helper and its procedure
    (step5-cleanup.jcl) and check that they are gone; run.sh then removes
    the volume.
 4. Clean shutdown.
Every saved file has both guest passwords redacted. Exit 0 if every planned
part ran to its end with complete evidence (analyze.py: never "incomplete"),
the cleanup was confirmed and the shutdown was clean, whatever EXP-004 found.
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
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


m2 = _load("m2_guest", ROOT / "tests" / "experiments" / "m2" / "m2_guest.py")
e2 = _load("exp2_guest", ROOT / "tests" / "experiments" / "exp2" / "exp2_guest.py")
an = _load("exp4_analyze", HERE / "analyze.py")
jobs = _load("exp4_jobs", HERE / "jobs.py")
an2 = e2.an
m1, guestjob = m2.m1, m2.guestjob

JOB_TIMEOUT = 600
MODES = jobs.MODES


def fill(path, values):
    return b"".join(guestjob.jcl_cards(guestjob.fill((HERE / path).read_text(encoding="ascii"), values)))


def deploy_deck(xmit: bytes, values: dict) -> bytes:
    card = guestjob.CARD
    if len(xmit) % card:
        raise ValueError(f"XMIT length {len(xmit)} is not a multiple of {card}")
    records = [xmit[i:i + card] for i in range(0, len(xmit), card)]
    head, tail = (HERE / "deploy.jcl").read_text(encoding="ascii").split("\n{XMIT}\n")
    vals = dict(values, DLM=guestjob.choose_dlm(records))
    return b"".join(guestjob.jcl_cards(guestjob.fill(head, vals)) + records
                    + guestjob.jcl_cards(guestjob.fill(tail, vals)))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000")
    a.add_argument("--only", default="1,2,3,4", help="ends to run (1-4)")
    a.add_argument("--step5", action="store_true", help="run step 5 (authorized helper; after its review only)")
    args = a.parse_args()
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    uu, up = os.environ["GUEST_USER"], os.environ["GUEST_PASS"]
    secrets = [ap, up]
    red = lambda s: re.sub("|".join(map(re.escape, secrets)), "<redacted>", s)  # noqa: E731
    ends = [int(x) for x in args.only.split(",") if x.strip()]
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    loadlib = f"{au}.OSE.EXP4.LOAD"
    xmit = args.xmit.read_bytes()
    result = {"label": "OSE-202 EXP-004, disposable guest", "loadlib": loadlib, "user": uu,
              "xmit_sha256": hashlib.sha256(xmit).hexdigest(), "ends": ends, "step5": args.step5}
    checks, obs, data = {}, {}, {"ends": {}, "step5": {}}
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    s5_added = False
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        m1.console_cmd(h, "$S PRT1")
        good, _t = guestjob.run_job(smoke, h, args.mvsce, "OSE4XDEP",
                                    deploy_deck(xmit, {"USER": au, "PASS": ap, "HLQ": au, "VOLUME": args.volume}),
                                    {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                     "CLEANUP": "0000"}, result)
        checks["deploy"] = good
        if not good:
            raise RuntimeError("deploy failed")
        failures, step_rcs = {}, {}
        for mode in ends:
            job = f"OSE4XE{mode}"
            dsn = f"{uu}.OSE.EXP4.M{mode}"
            _rc, cons, text = m2.run(h, smoke, args.mvsce, job, jobs.end_jcl(job, uu, up, loadlib, mode, dsn),
                                     JOB_TIMEOUT, result)
            lines = [l for l in cons if "EXP4 " in l]
            data["ends"][mode] = lines
            failures[mode] = guestjob.job_failures(text, job)
            rcs = dict(result.get(job, {}).get("step_rcs") or [])
            step_rcs[mode] = rcs
            checks[f"end{mode}_ran"] = result.get(job, {}).get("ended", False) and any("EXP4 END" in l for l in lines)
            checks[f"end{mode}_dataset_deleted"] = rcs.get("CHECK") == "0000"
        obs["exp4"] = an.exp4(data["ends"], failures, step_rcs)
        for mode in ends:                       # review R202-1: an end counts only on complete evidence
            checks[f"end{mode}_complete"] = obs["exp4"]["ends"][mode]["complete"] is True

        if args.step5:
            good, _t = guestjob.run_job(smoke, h, args.mvsce, "OSE4XS5S",
                                        fill("step5-setup.jcl", {"USER": au, "PASS": ap}),
                                        {"PROC": "0000", "ASM": "0000", "LKED": "0000"}, result)
            s5_added = True
            checks["step5_setup"] = good
            if not good:
                raise RuntimeError("step 5 setup failed")
            probes, probe_missing, probe_raw = {}, {}, {}

            def probe(tag):
                rc, cons, _x = m2.run(h, smoke, args.mvsce, "OSE4XPRB",
                                      m2.job_jcl("OSE4XPRB", uu, up, "EXP2P", loadlib, parm=tag), JOB_TIMEOUT,
                                      result)
                lines = [l for l in cons if "EXP2 " in l]
                probe_raw[tag] = {"rc": rc, "lines": lines}
                probes[tag], probe_missing[tag] = an2.checked_probe(lines, rc, tag)
                print(f"probe {tag}: {probes[tag]} {probe_missing[tag]}")

            # review R202-2: HOLD only; nothing is freed after the cancel
            probe("S5BASE")
            mark0 = len(h.console)
            m1.console_cmd(h, "S OSEXP4", tries=1)
            line = m1.og.console_new(h, r"EXP4 HELPER ACT=HOLD", 120, mark0)
            stc = e2.stc_of(line)
            probe("S5HELD")
            mark = len(h.console)
            m1.console_cmd(h, "C OSEXP4", tries=1)
            cancelled = False
            try:
                cancelled = m1.og.console_new(h, rf"STC\s+{stc}\b.*\$HASP395", 120, mark) is not None
            except Exception as e:  # noqa: BLE001
                result["step5_cancel_error"] = f"{type(e).__name__}: {e}"
            time.sleep(15)
            probe("S5CANCEL")
            time.sleep(60)
            probe("S5LATE")
            helper = [l for l in h.console[mark0:] if "EXP4 HELPER" in l]
            data["step5"] = {"probes": probe_raw, "helper": helper, "stc": stc, "cancelled": cancelled}
            obs["step5"] = an.step5(probes, probe_missing, helper, cancelled)
            checks["step5_ran"] = True
            checks["step5_complete"] = obs["step5"]["complete"] is True
    except Exception as e:  # noqa: BLE001
        result["error"] = f"{type(e).__name__}: {e}"
        print(f"ERROR {result['error']}", file=sys.stderr)
    finally:
        if s5_added:
            try:
                good, text = guestjob.run_job(smoke, h, args.mvsce, "OSE4XS5C",
                                              fill("step5-cleanup.jcl", {"USER": au, "PASS": ap}),
                                              {"DELS5": "0000", "LIST": "0000"}, result)
                link = an2.listds_members(text, "SYS2.LINKLIB")
                proc = an2.listds_members(text, "SYS2.PROCLIB")
                left = [m for m in (link or []) if m == "OSEX4H"] \
                    + [m for m in (proc or []) if m == "OSEXP4"]
                checks["step5_removed"] = good and link is not None and proc is not None and not left
                result["step5_cleanup_members_left"] = left
            except Exception as e:  # noqa: BLE001
                result["cleanup_error"] = f"{type(e).__name__}: {e}"
                checks["step5_removed"] = False
        rc = h.stop()
        hlog = ev / "hercules.log"
        if hlog.exists():
            hlog.write_text(red(hlog.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        checks["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        want = ["deploy", "shutdown_clean"] + [f"end{m}_ran" for m in ends] \
            + [f"end{m}_dataset_deleted" for m in ends] + [f"end{m}_complete" for m in ends] \
            + (["step5_ran", "step5_complete", "step5_removed"] if args.step5 else [])
        ok = all(checks.get(k) for k in want) and "error" not in result
        result.update(checks=checks, observations=obs, data=data, hercules_rc=rc, shutdown_missing=missing,
                      total_seconds=round(time.time() - t0), ok=ok)
        (ev / "mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(red(guestjob.printer_text(args.mvsce)), encoding="utf-8")
        (ev / "result.json").write_text(red(json.dumps(result, indent=1, default=str)) + "\n", encoding="utf-8")
        for k, v in checks.items():
            print(f"CHECK {k}: {v}")
        if "exp4" in obs:
            o = obs["exp4"]
            print(f"OBS exp4: outcome={o['outcome']} sp0_kept_in_ends={o['finding_sp0_stays_with_driver']}")
            for m, e in o["ends"].items():
                print(f"OBS exp4 end {m} {e.get('name')}: outcome={e['outcome'][:300]} code={e.get('completion')} "
                      f"sp1={e.get('sp1_released')} enq={e.get('enq_released')} dcb={e.get('dcb_released')} "
                      f"grandchild={e.get('grandchild_released')} sp0_kept={e.get('sp0_kept_by_driver')} "
                      f"missing_k={e.get('total_missing_k')} problems={e['problems']}")
        if "step5" in obs:
            s5 = obs["step5"]
            print(f"OBS exp4 step5: {s5.get('outcome')} taken={s5.get('csa_taken_by_hold')} "
                  f"below_base_after_cancel={s5.get('csa_below_base_after_cancel')} "
                  f"below_base_60s_later={s5.get('csa_below_base_60s_later')}")
        print(f"ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
