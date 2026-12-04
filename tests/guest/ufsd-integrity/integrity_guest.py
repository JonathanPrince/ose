"""OSE-020 guest driver: UFSD integrity gaps G-6 and G-15 on a disposable guest.

Runs in the pinned tools image through scripts/lib/common.sh guest_run, in the
MVSCE directory of a leased volume restored from the OSE-009 baseline.

  integrity_guest.py --evidence DIR --xmit UFSTEST.xmit --images DIR

One IPL:
 1. $S PRT1 (echo-confirmed), S UFSD exactly once (OSE-105 helpers), deploy
    UFSTEST (OSE-006 deck), create the five test disks UFSD.OSE020.* from the
    images that images.py built (sysgen's own disk_jobs, pinned sysgen).
 2. G-6 (audit U-7.5). Mount /G6A /G6B /G6C (disk indices 6, 7, 8). Mirror
    the same files on /G6B and /G6C, so equal paths have equal inode numbers.
    A client (IBMUSER) holds a read handle and a write handle on /G6B and has
    its working directory in /G6B/d; during its PAUSE the operator unmounts
    /G6A. Then the client reads, writes and resolves a relative name; a
    second job reads both disks back. The other disk's file contents tell
    whether the handles were redirected.
 3. Record: F UFSD,UNMOUNT PATH=/tmp (the console uppercases operator text;
    the baseline's mount paths are lowercase parmlib paths).
 4. G-15 (audit U-7.6a path (a)). /G15A and /G15B hold big.bin and big2.bin,
    whose indirect-block pointer was set outside the data set, and keep.bin.
    Truncate (fopen "w") big.bin on /G15A and unlink big2.bin, each failing
    in blk_free_all after the direct blocks were freed; then write a file of
    pattern B and read big.bin back. On /G15B the same truncate is followed
    by F UFSD,REBUILD before any reuse. Then P/S UFSD, remount, read back.
 5. P UFSD; clean shutdown.

Operator commands that change state (MOUNT, UNMOUNT, REBUILD, S UFSD) are
sent exactly once (OSE-105 review R105-3). Passwords come from users.conf
in the volume and are redacted from every saved file. Exit 0 if every
planned observation was made (whatever the verdict), UFSD did not ABEND and
the shutdown was clean.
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
SYSGEN = ROOT / "artifacts" / "cache" / "src" / "sysgen"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ug = _load("ufsd_guest", ROOT / "tests" / "guest" / "ufsd" / "ufsd_guest.py")
m1 = _load("m1_guest", ROOT / "tests" / "guest" / "m1" / "m1_guest.py")
oracle = _load("oracle", HERE / "oracle.py")
ut, guestjob = ug.ut, ug.guestjob

HLQ = "UFSD.OSE020"
DISKS = [("g6a", "/G6A"), ("g6b", "/G6B"), ("g6c", "/G6C"), ("g15a", "/G15A"), ("g15b", "/G15B")]
UFSD_MSG = r"UFSD\d{3}[IEW]"
PAUSE = 90


def op(h, cmd, done, timeout=60, settle=3):
    """A state-changing operator command, sent exactly once; returns the UFSD
    and system lines that followed it (also when `done` never came)."""
    mark = len(h.console)
    h.send("/" + cmd)
    try:
        m1.og.console_new(h, done, timeout, mark)
    except TimeoutError:
        pass
    time.sleep(settle)
    h._poll()
    return [l for l in h.console[mark:] if re.search(UFSD_MSG + r"|IEF|IEC|IEA", l)]


def sha3000(seed):
    return ut.sha("R", seed, 3000)


def g6(g, h, data, obs):
    data["g6_mount"] = [op(h, f"F UFSD,MOUNT DSN={HLQ}.{d.upper()},PATH={p},MODE=RW",
                           rf"UFSD060I MOUNTED {re.escape(HLQ)}\.{d.upper()}|UFSD\d{{3}}E", 60)
                        for d, p in DISKS[:3]]
    data["g6_list_before"] = g.command("F UFSD,MOUNT LIST", r"UFSD069I")
    setup = []
    for disk, base in (("/G6B", 6100), ("/G6C", 6200)):
        setup += [f"WRITE {disk}/r R {base + 1} 3000 4096", f"WRITE {disk}/w R {base + 2} 3000 4096",
                  f"MKDIR {disk}/d", f"WRITE {disk}/d/x R {base + 3} 3000 4096"]
    setup += [f"STAT {d}/{n}" for d in ("/G6B", "/G6C") for n in ("r", "w", "d", "d/x")]
    s = g.job("OSE20S1", "IBMUSER", setup)
    data["g6_setup"] = s["run"]
    ino = {r["path"]: r.get("ino") for r in ut.find(s["run"], "STAT")}
    obs["g6_inodes"] = ino
    obs["g6_inodes_aligned"] = all(ino.get(f"/G6B/{n}") and ino.get(f"/G6B/{n}") == ino.get(f"/G6C/{n}")
                                   for n in ("r", "w", "d", "d/x"))
    held = ["KEEP 2 /G6B/r r", "KREAD 2 3000", "KCLOSE 2",         # control: a handle before
            "KEEP 0 /G6B/r r", "KEEP 1 /G6B/w w", "CD /G6B/d", "READ x 4096",
            f"PAUSE {PAUSE}",
            "KREAD 0 3000", "KWRITE 1 R 6104 3000", "KCLOSE 1", "KCLOSE 0",
            "READ x 4096", "STAT x", "WRITE y R 6105 3000 4096", "STAT y"]
    mark = g.job("OSE20H1", "IBMUSER", held, wait=False)
    m1.og.console_new(h, r"UFST904I PAUSE", 600, mark)
    data["g6_unmount"] = op(h, "F UFSD,UNMOUNT PATH=/G6A", r"UFSD064I|UFSD13\dE", 60)
    data["g6_list_after"] = g.command("F UFSD,MOUNT LIST", r"UFSD069I")
    hj = g.collect("OSE20H1", mark, 900)
    data["g6_held"] = hj["run"]
    v = g.job("OSE20V1", "IBMUSER", [f"READ {d}/{n} 4096" for d in ("/G6B", "/G6C")
                                     for n in ("r", "w", "d/x", "d/y")] +
              [f"STAT {d}/d/y" for d in ("/G6B", "/G6C")])
    data["g6_verify"] = v["run"]
    run, ver = hj["run"], v["run"]
    reads = ut.find(run, "READ", path="x")
    parts = {
        "control_handle_before": oracle.where(ut.one(run, "KREAD", slot="2"), sha3000(6101), sha3000(6201)),
        "control_cwd_before": oracle.where(reads[0] if reads else None, sha3000(6103), sha3000(6203)),
        "read_handle": oracle.where(ut.one(run, "KREAD", slot="0"), sha3000(6101), sha3000(6201)),
        "write_handle": oracle.landed(ut.one(ver, "READ", path="/G6B/w"), ut.one(ver, "READ", path="/G6C/w"),
                                      sha3000(6104)),
        "cwd_read": oracle.where(reads[1] if len(reads) > 1 else None, sha3000(6103), sha3000(6203)),
        "cwd_create": oracle.landed(ut.one(ver, "READ", path="/G6B/d/y"), ut.one(ver, "READ", path="/G6C/d/y"),
                                    sha3000(6105)),
    }
    obs["g6_parts"] = parts
    after = {k: parts[k] for k in ("read_handle", "write_handle", "cwd_read", "cwd_create")}
    controls_ok = parts["control_handle_before"] == "own" and parts["control_cwd_before"] == "own"
    obs["g6_controls_ok"] = controls_ok
    obs["g6_verdict"] = oracle.g6_verdict(after) if controls_ok else "inconclusive (controls failed)"
    # the rest of the G-6 disks, and the uppercase observation
    data["g6_unmount_rest"] = [op(h, f"F UFSD,UNMOUNT PATH={p}", r"UFSD064I|UFSD13\dE", 60)
                               for p in ("/G6B", "/G6C")]
    data["unmount_tmp"] = op(h, "F UFSD,UNMOUNT PATH=/tmp", r"UFSD064I|UFSD13\dE", 60)
    obs["unmount_lowercase_path"] = ("refused: " + next(l for l in data["unmount_tmp"] if "UFSD133E" in l)
                                     if any("UFSD133E" in l for l in data["unmount_tmp"])
                                     else "not refused (see unmount_tmp)")
    data["list_after_tmp"] = g.command("F UFSD,MOUNT LIST", r"UFSD069I")


def g15(g, h, data, obs, man):
    data["g15_mount"] = [op(h, f"F UFSD,MOUNT DSN={HLQ}.{d.upper()},PATH={p},MODE=RW",
                            rf"UFSD060I MOUNTED {re.escape(HLQ)}\.{d.upper()}|UFSD\d{{3}}E", 60)
                         for d, p in DISKS[3:]]
    f = {d: man["disks"][d]["files"] for d in ("g15a", "g15b")}
    before = g.job("OSE20F1", "IBMUSER", [c for d in ("/G15A", "/G15B") for c in
                                          (f"STAT {d}/big.bin", f"READ {d}/big.bin 4096",
                                           f"STAT {d}/big2.bin", f"READ {d}/keep.bin 4096")])
    data["g15_before"] = before["run"]
    obs["g15_damaged_read_before"] = {
        d: oracle.g15_state(ut.one(before["run"], "READ", path=f"/{d.upper()}/big.bin"),
                            f[d]["big.bin"]["kind"], f[d]["big.bin"]["seed"]) for d in ("g15a", "g15b")}
    m = len(h.console)
    a = g.job("OSE20F2", "IBMUSER", ["WRITE /G15A/big.bin R 7004 3000 4096", "STAT /G15A/big.bin",
                                     "WRITE /G15A/new.bin B 0 65536 4096", "READ /G15A/big.bin 4096",
                                     "READ /G15A/new.bin 4096", "READ /G15A/keep.bin 4096"])
    data["g15_truncate"] = a["run"]
    u = g.job("OSE20F3", "IBMUSER", ["STAT /G15A/big2.bin", "REMOVE /G15A/big2.bin", "STAT /G15A/big2.bin",
                                     "WRITE /G15A/new2.bin B 0 65536 4096", "READ /G15A/new2.bin 4096",
                                     "READ /G15A/keep.bin 4096"])
    data["g15_unlink"] = u["run"]
    b = g.job("OSE20F4", "IBMUSER", ["WRITE /G15B/big.bin R 7104 3000 4096", "STAT /G15B/big.bin"])
    data["g15b_truncate"] = b["run"]
    data["g15b_rebuild"] = op(h, "F UFSD,REBUILD", r"UFSD07[45]|UFSD071W", 120, settle=20)
    r = g.job("OSE20F5", "IBMUSER", ["WRITE /G15B/new.bin B 0 65536 4096", "READ /G15B/big.bin 4096",
                                     "READ /G15B/new.bin 4096", "READ /G15B/keep.bin 4096"])
    data["g15b_after_rebuild"] = r["run"]
    data["g15_io_errors"] = [l for l in h.console[m:] if "UFSD063E" in l]
    obs["g15_truncate_failed"] = rec_summary(ut.one(a["run"], "WRITE", path="/G15A/big.bin"))
    obs["g15_unlink"] = [rec_summary(x) for x in ut.find(u["run"], "STAT")] + \
        [rec_summary(ut.one(u["run"], "REMOVE"))]
    obs["g15_a_truncate_state"] = oracle.g15_state(ut.one(a["run"], "READ", path="/G15A/big.bin"),
                                                   f["g15a"]["big.bin"]["kind"], f["g15a"]["big.bin"]["seed"])
    obs["g15_b_rebuild_state"] = oracle.g15_state(ut.one(r["run"], "READ", path="/G15B/big.bin"),
                                                  f["g15b"]["big.bin"]["kind"], f["g15b"]["big.bin"]["seed"])
    keep = [ut.one(x["run"], "READ", path=p) for x, p in ((a, "/G15A/keep.bin"), (u, "/G15A/keep.bin"),
                                                          (r, "/G15B/keep.bin"))]
    obs["g15_controls_intact"] = [k is not None and k.get("sha256") in (f["g15a"]["keep.bin"]["sha256"],
                                                                         f["g15b"]["keep.bin"]["sha256"])
                                  for k in keep]
    # after a UFSD restart (state on disk, not only in the in-memory cache)
    data["g15_stop"] = op(h, "P UFSD", ug.UFSD_DOWN, 180)
    ck = {}
    m1.ufsd_start(h, ck, data, "g15_restart")
    obs["g15_restart_up"] = ck.get("c_ufsd_up")
    if ck.get("c_ufsd_up"):
        data["g15_remount"] = [op(h, f"F UFSD,MOUNT DSN={HLQ}.{d.upper()},PATH={p},MODE=RW",
                                  rf"UFSD060I MOUNTED {re.escape(HLQ)}\.{d.upper()}|UFSD\d{{3}}E", 60)
                               for d, p in DISKS[3:]]
        p = g.job("OSE20F6", "IBMUSER", [f"READ /G15A/big.bin 4096", "READ /G15A/new.bin 4096",
                                         "READ /G15B/big.bin 4096", "READ /G15B/new.bin 4096",
                                         "STAT /G15A/big2.bin", "READ /G15A/new2.bin 4096"])
        data["g15_after_restart"] = p["run"]
        obs["g15_a_after_restart"] = oracle.g15_state(ut.one(p["run"], "READ", path="/G15A/big.bin"),
                                                      f["g15a"]["big.bin"]["kind"], f["g15a"]["big.bin"]["seed"])
        obs["g15_b_after_restart"] = oracle.g15_state(ut.one(p["run"], "READ", path="/G15B/big.bin"),
                                                      f["g15b"]["big.bin"]["kind"], f["g15b"]["big.bin"]["seed"])


def rec_summary(r):
    return None if r is None else {k: v for k, v in r.items() if k != "raw"}


def create_disks(g, h, users, images: Path, data):
    mv = _load("mvslovers", SYSGEN / "mvslovers.py")
    disks = [mv.UfsDisk(f"{HLQ}.{d.upper()}", p, "RW", images / f"{d}.img") for d, p in DISKS]
    u, pw = users["IBMUSER"]
    ok = True
    for job in mv.disk_jobs(disks, u, pw, volume="PUB000", hlq=u, jobprefix="OSEDSK"):
        m = len(h.console)
        guestjob.submit_ebcdic(job.bytes())
        g.wait_from(m, rf"\$HASP395\s+{job.name}\s+ENDED", 900)
        time.sleep(5)
        rcs = g.smoke.step_rcs(g.mvsce / "printers" / "prt00e.txt", job.name)
        data.setdefault("disk_jobs", {})[job.name] = rcs
        print(f"{job.name}: {rcs}")
        ok = ok and bool(rcs) and all(c == "0000" for _, c in rcs)
    return ok


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--users", type=Path, default=Path("/work/sysgen/users.conf"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--images", type=Path, required=True)
    args = a.parse_args()
    users = ug.users_conf(args.users)
    secrets = [p for _, p in users.values()]
    red = lambda s: re.sub("|".join(map(re.escape, secrets)), "<redacted>", s)  # noqa: E731
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = ug._load("mvs_smoke", LIB / "mvs-smoke.py")
    man = json.loads((args.images / "images.json").read_text(encoding="utf-8"))
    loadlib = "MVSCE01.OSE.UFSTEST.LOAD"
    result = {"images": {d: e["sha256"] for d, e in man["disks"].items()}}
    data, obs, checks = {}, {}, {}
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    g = ug.Guest(smoke, h, args.mvsce, users, loadlib)
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        data["prt1_sent"] = m1.console_cmd(h, "$S PRT1")
        m1.ufsd_start(h, checks, data, "ufsd_start")
        if not checks.get("c_ufsd_up"):
            raise RuntimeError(f"UFSD did not start: {data.get('ufsd_start')}")
        data["mounts_at_start"] = g.command("F UFSD,MOUNT LIST", r"UFSD069I")
        xmit = args.xmit.read_bytes()
        result["xmit_sha256"] = hashlib.sha256(xmit).hexdigest()
        u, p = users["MVSCE01"]
        m = g.mark()
        guestjob.submit_ebcdic(ug.deploy_deck(xmit, {"USER": u, "PASS": p, "HLQ": u, "VOLUME": "PUB000"}))
        g.wait_from(m, r"\$HASP395\s+OSEUDEP\s+ENDED", 600)
        time.sleep(5)
        rcs = smoke.step_rcs(args.mvsce / "printers" / "prt00e.txt", "OSEUDEP")
        checks["deploy"] = dict(rcs) == {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000",
                                         "RECV": "0000", "CLEANUP": "0000"}
        checks["disks_created"] = create_disks(g, h, users, args.images, data)
        if checks["deploy"] and checks["disks_created"]:
            try:
                g6(g, h, data, obs)
            except Exception as e:  # noqa: BLE001
                data["g6_error"] = f"{type(e).__name__}: {e}"
                print(f"G-6: ERROR {data['g6_error']}", file=sys.stderr)
            try:
                g15(g, h, data, obs, man)
            except Exception as e:  # noqa: BLE001
                data["g15_error"] = f"{type(e).__name__}: {e}"
                print(f"G-15: ERROR {data['g15_error']}", file=sys.stderr)
        h._poll()
        if re.search(ug.UFSD_READY, data.get("g15_restart") or data.get("ufsd_start") or ""):
            data["ufsd_stop"] = op(h, "P UFSD", ug.UFSD_DOWN, 180)
    except Exception as e:  # noqa: BLE001
        result["error"] = f"{type(e).__name__}: {e}"
        print(f"ERROR {result['error']}", file=sys.stderr)
    finally:
        rc = h.stop()
        hlog = ev / "hercules.log"
        if hlog.exists():
            hlog.write_text(red(hlog.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        stopped, missing = smoke.shutdown_check(h.console, mark)
        abends = [l for l in h.console if re.search(ug.UFSD_ABEND, l)]
        checks["no_ufsd_abend"] = not abends
        checks["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        planned = ["g6_verdict", "unmount_lowercase_path", "g15_damaged_read_before", "g15_a_truncate_state",
                   "g15_b_rebuild_state", "g15_unlink"]
        checks["observations_made"] = all(k in obs for k in planned)
        result.update(checks=checks, observations=obs, data=data, ufsd_abend_lines=abends,
                      hercules_rc=rc, shutdown_missing=missing, total_seconds=round(time.time() - t0))
        ok = all(checks.get(k) is True for k in ("deploy", "disks_created", "no_ufsd_abend",
                                                 "shutdown_clean", "observations_made"))
        result["ok"] = ok
        (ev / "mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / "prt00e.txt").write_text(red(guestjob.printer_text(args.mvsce)), encoding="utf-8")
        (ev / "result.json").write_text(red(json.dumps(result, indent=1, default=str)) + "\n", encoding="utf-8")
        for k, v in checks.items():
            print(f"CHECK {k}: {v}")
        for k in planned + ["g6_parts", "g6_controls_ok", "g15_controls_intact", "g15_a_after_restart",
                            "g15_b_after_restart"]:
            print(f"OBS {k}: {obs.get(k, 'MISSING')}")
        print(f"ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
