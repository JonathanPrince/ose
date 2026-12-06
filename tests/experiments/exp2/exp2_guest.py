"""OSE-202 guest driver: EXP-002, address space by START (cost and capacity),
on a disposable guest restored from the OSE-009 baseline. Human approval A1
(2026-12-05, tasks/OSE-202): SYS2.PROCLIB(OSEXP2) on the disposable image
and operator STARTs from the console up to the failure point.

Runs in the pinned tools image through scripts/lib/common.sh guest_run:

  exp2_guest.py --evidence DIR --xmit EXP2LOAD.xmit

One IPL:
 1. $S PRT1; deploy EXP2LOAD into <admin>.OSE.EXP2.LOAD (OSE2XDEP); add
    SYS2.PROCLIB(OSEXP2) (OSE2XPRC, admin).
 2. Baseline probe: EXP2P as the ordinary user (batch), three snapshots of
    CSA free, SQA left and the ASVT, median.
 3. START one instance at a time, `S OSEXP2.Xnnn`, until 1, 5, 10, 20, 30 ...
    instances run; after each step the same probe. The first START tells
    whether the identifier form is accepted; if MVS rejects it, `S OSEXP2`
    is used instead (the rejected START is kept, `rejected`; every send is in
    events `commands`). A START that writes no `EXP2 UP` within
    START_WAIT seconds is the failure point: its console lines are kept
    and no further START is issued.
 4. Stop every instance, one at a time (`P Xnnn`; `P OSEXP2` without
    identifiers), and wait for its `$HASP395 ... ENDED`.
 5. Probe until the assigned ASIDs are back to the baseline (at most three
    probes, 15 s apart).
 5a. DIAGNOSTIC outside the design (--cycles, default 3; human approval
    2026-12-05 after the SQA escalation of run 20261205T163237Z-1028): start
    the same number again, probe, stop all, probe; once per further cycle.
 6. Delete SYS2.PROCLIB(OSEXP2) (OSE2XCLN, admin) and check the member list.
 7. Clean shutdown.

Escalation (card): any sign that a START ran something other than OSEXP2
stops the run (no further START). Every saved file has both guest
passwords redacted. Exit 0 if the experiment ran to its end with complete
evidence (analyze.exp2 not "incomplete", reviews R202-4/7: probes, starts,
the failure and every stop bound to the saved console), the procedure was
removed and the shutdown was clean, whatever EXP-002 found.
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
an = _load("exp2_analyze", HERE / "analyze.py")
m1, guestjob = m2.m1, m2.guestjob

STEPS = (1, 5, 10)            # then every 10 more
START_WAIT = 60               # seconds for an instance's EXP2 UP
STOP_WAIT = 60                # seconds for an instance's $HASP395 after the stop command
POLL = 0.05                   # run 20261205T163237Z-1028 polled 0.25 s: every latency read 250 ms
# MVS rejecting the identifier form of START (first START only) ends that
# wait early. Every other START waits START_WAIT seconds for its EXP2 UP.
IDENT_REJECT = re.compile(r"IEE305I|IEE535I|INVALID")
STOP_FORMS = an.STOP_FORMS       # the analysis checks each stop against them (R202-7)
STOP_TRY = 20                 # seconds per stop form while the working form is not yet known


def fill(path, values):
    """A JCL template of this directory, filled, as EBCDIC cards."""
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


def wait_new(h, rx, after, timeout, stop_rx=None):
    """First console line after index `after` matching rx: (index, line,
    host time first seen); or, if stop_rx matches first, (index, line, None).
    (None, None, None) on timeout."""
    end = time.time() + timeout
    seen = after
    while True:
        h._poll()
        now = time.time()
        for i in range(seen, len(h.console)):
            line = h.console[i]
            if rx.search(line):
                return i, line, now
            if stop_rx is not None and stop_rx.search(line):
                return i, line, None
        seen = len(h.console)
        if now >= end:
            return None, None, None
        time.sleep(POLL)


def stc_of(line):
    m = re.search(r"\bSTC\s+(\d+)\b", line or "")
    return int(m.group(1)) if m else None


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000")
    a.add_argument("--max-steps", type=int, default=12, help="safety bound on the number of probe steps")
    a.add_argument("--cycles", type=int, default=3,
                   help="start/stop cycles; cycles 2.. are a diagnostic outside the design (human 2026-12-05)")
    args = a.parse_args()
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    uu, up = os.environ["GUEST_USER"], os.environ["GUEST_PASS"]
    secrets = [ap, up]
    red = lambda s: re.sub("|".join(map(re.escape, secrets)), "<redacted>", s)  # noqa: E731
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    loadlib = f"{au}.OSE.EXP2.LOAD"
    xmit = args.xmit.read_bytes()
    result = {"label": "OSE-202 EXP-002, disposable guest", "loadlib": loadlib, "user": uu,
              "xmit_sha256": hashlib.sha256(xmit).hexdigest()}
    # commands: every send attempt of an experiment command, echoed or not (R202-9)
    events = {"probes": [], "starts": [], "stops": [], "commands": [], "ident_form": None, "stop_form": None}
    checks, obs = {}, {}
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    running = []              # every instance started: {'stc', 'ident', 'asid', 'cycle'}
    cycle = [1]

    def stopped_stcs():
        return {s["stc"] for s in events["stops"]}

    def live():
        gone = stopped_stcs()
        return [r for r in running if r["stc"] not in gone]

    def probe(tag):
        rc, cons, _text = m2.run(h, smoke, args.mvsce, "OSE2XPRB",
                                 m2.job_jcl("OSE2XPRB", uu, up, "EXP2P", loadlib, parm=tag), m2.JOB_TIMEOUT, result)
        lines = [l for l in cons if "EXP2 " in l]
        pr = an.probe(lines)
        events["probes"].append({"tag": tag, "cycle": cycle[0], "running": len(live()), "rc": rc, "probe": pr,
                                 "lines": lines})
        print(f"probe {tag}: running={len(live())} {pr}")
        return pr

    def send_cmd(cmd, tries=3):
        """Send an operator command and wait for MVS's own echo of it
        (m1_guest.echo_rx); resend only when there was none, i.e. MVS never
        received it (OSE-021 run 3 lost a command entered in the same second
        as another). Returns (console index before the send that was echoed,
        host time of that send, attempts, host time the echo was first seen)."""
        rx = re.compile(m1.echo_rx(cmd))
        for n in range(tries):
            mark = len(h.console)
            t_sent = time.time()
            h.send("/" + cmd)
            _i, _l, t_echo = wait_new(h, rx, mark, 15)
            events["commands"].append({"cmd": cmd, "t_sent": t_sent, "echoed": t_echo is not None})
            if t_echo is not None:
                return mark, t_sent, n + 1, t_echo
            print(f"operator command {cmd!r} not echoed (attempt {n + 1})")
        raise TimeoutError(f"operator command {cmd!r} never reached the MVS console")

    def start_one():
        k = len(events["starts"]) + 1
        ident = f"X{k:03d}"
        use_ident = events["ident_form"] is not False
        cmd = f"S OSEXP2.{ident}" if use_ident else "S OSEXP2"
        mark, t_sent, attempts, t_echo = send_cmd(cmd)
        first = use_ident and events["ident_form"] is None
        i, line, t_up = wait_new(h, re.compile(r"EXP2 UP asid=([0-9A-F]{4})"), mark, START_WAIT,
                                 IDENT_REJECT if first else None)
        rec = {"k": k, "cycle": cycle[0], "cmd": cmd, "attempts": attempts, "t_sent": t_sent, "t_echo": t_echo, "t_up": t_up,
               "line": line,
               "stc": stc_of(line), "failed": t_up is None}
        if t_up is not None:
            rec["asid"] = re.search(r"asid=([0-9A-F]{4})", line).group(1)
        else:
            time.sleep(5)
            h._poll()
            rec["lines"] = h.console[mark:]
        events["starts"].append(rec)
        if use_ident and events["ident_form"] is None:
            if t_up is not None:
                events["ident_form"] = True
            elif any(IDENT_REJECT.search(l) for l in rec["lines"]):
                events["ident_form"] = False
                print(f"start: '{cmd}' rejected; using 'S OSEXP2'")
                rec["rejected"] = True          # kept: the analysis binds its echo (R202-9)
                return start_one()
        if t_up is not None:
            # escalation check (card): the address space behind this EXP2 UP
            # must be the job OSEXP2 that this START created
            _j, hasp, _t = wait_new(h, re.compile(rf"STC\s+{rec['stc']}\b.*\$HASP373\s+(\S+)"), mark, 10)
            rec["jobname"] = re.search(r"\$HASP373\s+(\S+)", hasp).group(1) if hasp else None
            if rec["jobname"] != "OSEXP2":
                running.append({"stc": rec["stc"], "ident": ident if use_ident else None, "asid": rec["asid"],
                                "cycle": cycle[0]})
                result["stopped"] = (f"ESCALATE: START {cmd} -> STC {rec['stc']} job {rec['jobname']!r}, "
                                     "not OSEXP2")
                raise RuntimeError(result["stopped"])
            running.append({"stc": rec["stc"], "ident": ident if use_ident else None, "asid": rec["asid"],
                                "cycle": cycle[0]})
        print(f"start {k}: {cmd} stc={rec['stc']} up={t_up is not None} "
              f"latency={None if t_up is None else round(t_up - t_sent, 2)}s")
        return t_up is not None

    def stop_one(inst):
        """Stop one instance. While the working form of the stop command is
        not known (identifier form), try STOP_FORMS in turn, STOP_TRY seconds
        each; the release time is measured from the form that worked."""
        stc = inst["stc"]
        rx_end = re.compile(rf"STC\s+{stc}\b.*EXP2 END asid=\w+ how=(\w+)")
        rx_hasp = re.compile(rf"STC\s+{stc}\b.*\$HASP395")
        if not inst["ident"]:
            forms = ["P OSEXP2"]
        elif events["stop_form"]:
            forms = [events["stop_form"]]
        else:
            forms = list(STOP_FORMS)
        line = t_end = None
        tried = []
        for form in forms:
            cmd = form.format(ident=inst["ident"])
            mark, t_sent, _n, _e = send_cmd(cmd)
            tried.append(cmd)
            _i, line, t_end = wait_new(h, rx_end, mark, STOP_WAIT if len(forms) == 1 else STOP_TRY)
            if t_end is not None:
                if inst["ident"] and not events["stop_form"]:
                    events["stop_form"] = form
                break
        _j, _l2, t_ended = wait_new(h, rx_hasp, mark, STOP_WAIT)
        how = re.search(r"how=(\w+)", line).group(1) if line else None
        events["stops"].append({"stc": stc, "cycle": cycle[0], "cmd": cmd, "tried": tried, "t_sent": t_sent, "t_end": t_end,
                                "t_ended": t_ended, "how": how})
        print(f"stop stc={stc}: {cmd} how={how} ended={t_ended is not None}")
        return t_ended is not None

    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        m1.console_cmd(h, "$S PRT1")
        good, _t = guestjob.run_job(smoke, h, args.mvsce, "OSE2XDEP",
                                    deploy_deck(xmit, {"USER": au, "PASS": ap, "HLQ": au, "VOLUME": args.volume}),
                                    {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                     "CLEANUP": "0000"}, result)
        checks["deploy"] = good
        if not good:
            raise RuntimeError("deploy failed")
        good, _t = guestjob.run_job(smoke, h, args.mvsce, "OSE2XPRC",
                                    fill("setup.jcl", {"USER": au, "PASS": ap, "HLQ": au}),
                                    {"PROC": "0000"}, result)
        checks["proc_added"] = good
        if not good:
            raise RuntimeError("SYS2.PROCLIB(OSEXP2) not added")
        base = probe("BASE")
        if base is None:
            raise RuntimeError("baseline probe failed")
        maxu = base["maxu"]
        targets = list(STEPS)
        while targets[-1] < maxu + 10:
            targets.append(targets[-1] + 10)
        targets = targets[:args.max_steps]
        mark0 = len(h.console)
        failed = False
        for target in targets:
            while len(live()) < target and not failed:
                failed = not start_one()
            probe(f"N{len(live())}")
            if failed:
                break
        checks["failure_point_reached"] = failed

        def stop_all_and_settle(prefix):
            for inst in live():
                stop_one(inst)
            # a START that queued instead of failing may have come up late: stop it too
            late = {stc_of(l) for l in h.console[mark0:] if "EXP2 UP" in l} - {r["stc"] for r in running}
            for stc in sorted(s for s in late if s is not None):
                inst = {"stc": stc, "ident": None, "asid": None, "cycle": cycle[0]}
                running.append(inst)
                stop_one(inst)
            for n in range(3):
                time.sleep(15)
                pr = probe(f"{prefix}END{n}")
                if pr and pr["assigned"] <= base["assigned"]:
                    break

        n1 = len(live())
        stop_all_and_settle("")
        # DIAGNOSTIC outside the design (human approval 2026-12-05, after the
        # SQA escalation of run 20261205T163237Z-1028): repeat the cycle with
        # the same number of instances; probes tagged C<n>...; never part of
        # the design's validity rule (analyze.exp2 uses cycle 1 only)
        for c in range(2, args.cycles + 1):
            cycle[0] = c
            while len(live()) < n1:
                if not start_one():
                    break
            probe(f"C{c}N{len(live())}")
            stop_all_and_settle(f"C{c}")
        checks["all_stopped"] = all(s["t_ended"] is not None for s in events["stops"]) and not live()
    except Exception as e:  # noqa: BLE001
        result["error"] = f"{type(e).__name__}: {e}"
        print(f"ERROR {result['error']}", file=sys.stderr)
        for inst in running:
            if not any(s["stc"] == inst["stc"] for s in events["stops"]):
                try:
                    stop_one(inst)
                except Exception as e2:  # noqa: BLE001
                    print(f"stop after error failed: {e2}", file=sys.stderr)
    finally:
        try:
            if checks.get("proc_added"):
                good, text = guestjob.run_job(smoke, h, args.mvsce, "OSE2XCLN",
                                              fill("cleanup.jcl", {"USER": au, "PASS": ap}),
                                              {"DELPROC": "0000", "LIST": "0000"}, result)
                members = an.listds_members(text, "SYS2.PROCLIB")
                checks["proc_removed"] = good and members is not None and "OSEXP2" not in members
                result["cleanup_proclib_members"] = members
        except Exception as e:  # noqa: BLE001
            result["cleanup_error"] = f"{type(e).__name__}: {e}"
            checks["proc_removed"] = False
        rc = h.stop()
        hlog = ev / "hercules.log"
        if hlog.exists():
            hlog.write_text(red(hlog.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        checks["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        obs["exp2"] = an.exp2(events, h.console)              # R202-7: stops re-derived
        checks["evidence_complete"] = obs["exp2"]["complete"] is True      # review R202-4
        ok = all(checks.get(k) for k in ("deploy", "proc_added", "all_stopped", "proc_removed", "shutdown_clean",
                                         "evidence_complete")) and "error" not in result
        result.update(checks=checks, observations=obs, events=events, hercules_rc=rc, shutdown_missing=missing,
                      total_seconds=round(time.time() - t0), ok=ok)
        (ev / "mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(red(guestjob.printer_text(args.mvsce)), encoding="utf-8")
        (ev / "result.json").write_text(red(json.dumps(result, indent=1, default=str)) + "\n", encoding="utf-8")
        for k, v in checks.items():
            print(f"CHECK {k}: {v}")
        o = obs["exp2"]
        print(f"OBS exp2: outcome={o['outcome'][:200]} max_concurrent={o['max_concurrent']} maxu={o['maxu']} "
              f"ident_form={events['ident_form']} stop_form={events['stop_form']}")
        print(f"OBS exp2 latency_ms={o['latency_ms']} release_ms={o['release_ms']}")
        print(f"OBS exp2 returned={o['returned']} finding={o['finding']} problems={o['problems']}")
        if o["diagnostic_missing"]:
            print(f"OBS exp2 diagnostic incomplete: {o['diagnostic_missing'][:5]}")
        for s in o["steps"]:
            print(f"OBS exp2 step {s}")
        for d in o["diagnostic_cycles"]:
            print(f"OBS exp2 diagnostic cycle (outside the design) {d}")
        if o["start_failure"]:
            print(f"OBS exp2 start_failure cmd={o['start_failure']['cmd']} "
                  f"lines={o['start_failure'].get('lines', [])[:12]}")
        print(f"ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
