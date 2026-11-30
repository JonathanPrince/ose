"""OSE-006 guest driver: UFSD cross-address-space tests T-UFSD-001..008.

Runs inside the pinned tools image (tests/guest/ufsd/run.sh starts it through
scripts/lib/common.sh guest_run), in the MVSCE/ directory of a leased,
disposable DASD volume restored from the baseline snapshot. It reuses the
OSE-003/004 drivers unchanged: Herc, IPL_SEQUENCE, step_rcs and
shutdown_check from scripts/lib/mvs-smoke.py, decks and spool helpers from
scripts/lib/guestjob.py.

Clients: UFSTEST (src/utils/ufstest) as batch jobs. Each job is its own
address space; client A runs as MVSCE01, client B as IBMUSER (both group
ADMIN; of the default users only ADMIN members have READ on FACILITY SVC244,
which STARTED, STCGROUP and UFSROOT are also granted on the pinned image).
MVSCE02 (group USER) is run once as a negative observation.

  ufsd_guest.py --phase 1 --xmit UFSTEST.xmit --evidence DIR [--tests T001,...]
      IPL, S UFSD, deploy UFSTEST, T001 T002 T004 T005 T006 T007, the T003
      write, P UFSD, clean shutdown
  ufsd_guest.py --phase 2 --evidence DIR [--tests ...]
      IPL, S UFSD, the T003 read-back, T008 (disruptive, last), shutdown

Passwords come from /work/sysgen/users.conf (upstream defaults in the
volume, never stored in the repository) and are redacted from every saved
file. Result: <phase>-result.json with one entry per test: outcome PASS,
FAIL or RECORDED (behaviour recorded, no pass criterion), its checks and
observations. Exit 0 only if no test FAILed, no UFSD ABEND or data
corruption was seen (either taints the DASD: escalate) and the shutdown was
clean.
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
JCL = ROOT / "jcl" / "ufsd-tests"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guestjob = _load("guestjob", LIB / "guestjob.py")
ut = _load("ufsdtest", HERE / "ufsdtest.py")

D = "/tmp/ose006"                       # test root on the UFSD.SCRATCH disk (sysgen: /tmp, RW)
UFSD_READY = r"UFSD001I UFSD .* READY"
UFSD_DOWN = r"UFSD099I UFSD SHUTDOWN COMPLETE"
HOLD_SHA256 = hashlib.sha256(b"\xc8" * 100).hexdigest()   # HOLD writes 100 EBCDIC 'H'
UFSD_ABEND = r"(IEA995I|IEF450I\s+UFSD\b.*ABEND|UFSD098E|ABEND.*\bUFSD\b)"


# ------------------------------------------------------------------ guest session
class Guest:
    def __init__(self, smoke, h, mvsce: Path, users: dict, loadlib: str):
        self.smoke, self.h, self.mvsce, self.users, self.loadlib = smoke, h, mvsce, users, loadlib
        self.cancelled = []              # console marks of our own C UFSD commands

    def unexpected_abends(self):
        """UFSD ABEND/error lines, except the S222 and UFSD098E that our own
        C UFSD causes (operator cancel, intercepted by UFSD's recovery)."""
        self.h._poll()
        out = []
        for i, l in enumerate(self.h.console):
            if not re.search(UFSD_ABEND, l):
                continue
            ours = any(m <= i <= m + 40 for m in self.cancelled) and re.search(r"ABEND S222|UFSD098E", l)
            if not ours:
                out.append(l)
        return out

    def mark(self):
        self.h._poll()
        return len(self.h.console)

    def wait_from(self, start, pattern, timeout):
        rx = re.compile(pattern)
        end = time.time() + timeout
        i = start
        while True:
            self.h._poll()
            while i < len(self.h.console):
                if rx.search(self.h.console[i]):
                    return self.h.console[i]
                i += 1
            if time.time() > end:
                raise TimeoutError(f"no {pattern!r} on the console within {timeout}s")
            if self.h.p.poll() is not None:
                raise RuntimeError(f"hercules exited waiting for {pattern!r}")
            time.sleep(1)

    def console_since(self, start, pattern=None):
        self.h._poll()
        lines = self.h.console[start:]
        return [l for l in lines if re.search(pattern, l)] if pattern else lines

    def send(self, cmd, tries=3, echo_timeout=15):
        """Send an operator command and wait until MVS echoes it on the
        console; resend if it does not (a command entered while the console
        is busy can be lost: first OSE-006 run, S UFSD after $S PRT1).
        Returns the console mark taken before the first attempt."""
        m = self.mark()
        rx = r"(^|\s)" + re.escape(cmd) + r"\s*$"
        for n in range(tries):
            self.h.send("/" + cmd)
            try:
                self.wait_from(m, rx, echo_timeout)
                return m
            except TimeoutError:
                print(f"operator command {cmd!r} not echoed (attempt {n + 1})")
        raise TimeoutError(f"operator command {cmd!r} never reached the MVS console")

    def command(self, cmd, expect=None, settle=4, timeout=60):
        """Operator command; returns the console lines that followed it."""
        m = self.send(cmd)
        if expect:
            try:
                self.wait_from(m, expect, timeout)
            except TimeoutError:
                pass
        time.sleep(settle)
        return self.console_since(m)

    def start_ufsd(self, timeout=180):
        m = self.send("S UFSD")
        line = self.wait_from(m, UFSD_READY + "|UFSD002E|UFSD0\\d\\dE", timeout)
        return line, self.console_since(m, r"UFSD\d{3}[IEW]")

    def stop_ufsd(self, timeout=120):
        m = self.send("P UFSD")
        line = self.wait_from(m, UFSD_DOWN, timeout)
        return line, self.console_since(m, r"UFSD\d{3}[IEW]")

    def submit(self, jcl_text: str):
        guestjob.submit_ebcdic(b"".join(guestjob.jcl_cards(jcl_text)))

    def job(self, job, user, commands, wait=True, timeout=900):
        u, p = self.users[user]
        m = self.mark()
        deck = ut.ufstest_job(job, u, p, self.loadlib, commands)
        for n in range(3):
            # a deck sent while the reader still reads the previous one can be
            # lost (first full OSE-006 run: OSEU007B never reached JES2)
            self.submit(deck)
            try:
                self.wait_from(m, rf"\$HASP100\s+{re.escape(job)}\s+ON\s+READER", 30)
                break
            except TimeoutError:
                print(f"{job}: not read by JES2 (attempt {n + 1})")
        else:
            raise TimeoutError(f"{job} never reached JES2")
        print(f"submitted {job} as {user} ({len(commands)} commands)")
        return self.collect(job, m, timeout) if wait else m

    def collect(self, job, mark, timeout=900):
        """Wait for the job's end and its printed UFST lines; one result dict.
        Done when the run printed 'UFST END', or, for a run that did not end
        normally (ABEND, refused authorization), when the printer file has
        stopped growing for three polls after the job's messages appeared."""
        ended = self.wait_from(mark, rf"\$HASP395\s+{re.escape(job)}\s+ENDED", timeout)
        run, rcs, fails, text, last, stable = None, [], [], "", -1, 0
        for _ in range(120):             # the printer writes after the job ends
            text = guestjob.printer_text(self.mvsce)
            run = ut.segments(text).get(job)
            rcs = self.smoke.step_rcs(self.mvsce / "printers" / "prt00e.txt", job)
            fails = guestjob.job_failures(text, job)
            if run and run["ended"]:
                break
            stable = stable + 1 if len(text) == last else 0
            last = len(text)
            if (rcs or fails) and stable >= 3:
                break
            time.sleep(2)
        cons = [l for l in self.console_since(mark) if job in l or "UFST9" in l]
        res = {"job": job, "ended": ended, "step_rcs": rcs, "failures": fails,
               "run": run, "console": cons}
        rc = dict(rcs).get("UFSTEST")
        print(f"{job}: rc={rc} failures={fails} records={len(run['records']) if run else 0}")
        return res


# ------------------------------------------------------------------ test bookkeeping
class Test:
    def __init__(self, tid, title):
        self.tid, self.title = tid, title
        self.checks, self.obs, self.jobs, self.console = [], {}, [], []
        self.recorded_only = False
        self.error = None
        self.corrupt = []                # failed integrity criteria: taint and escalate

    def check(self, name, ok, detail=""):
        self.checks.append({"check": name, "ok": bool(ok), "detail": str(detail)})
        print(f"{self.tid}: CHECK {name} {'ok' if ok else 'FAIL'} {detail}")
        return ok

    def criteria(self, prefix, crits):
        """Record ufsdtest criteria tuples (name, ok, detail, corrupt) as checks."""
        ok = True
        for name, good, detail, corrupt in crits:
            ok = self.check(f"{prefix}: {name}", good, detail) and ok
            if corrupt and not good:
                self.corrupt.append(f"{prefix}: {name}")
        return ok

    def note(self, key, value):
        self.obs[key] = value
        print(f"{self.tid}: OBS {key} = {value}")

    def outcome(self):
        if self.error or any(not c["ok"] for c in self.checks):
            return "FAIL"
        return "RECORDED" if self.recorded_only and not self.checks else "PASS"

    def as_dict(self):
        return {"id": self.tid, "title": self.title, "outcome": self.outcome(), "error": self.error,
                "checks": self.checks, "corruption": self.corrupt, "observations": self.obs,
                "jobs": self.jobs,
                "console": self.console}


def rec(res, op, **match):
    return ut.one(res.get("run"), op, **match)


def step_rc(res):
    return dict(res["step_rcs"]).get("UFSTEST")


def check_write(t, res, path, kind, seed, size, label):
    r = rec(res, "WRITE", path=path)
    want = ut.sha(kind, seed, size)
    ok = r is not None and r.get("rc") == "0" and r.get("wr") == str(size) and r.get("sha256") == want
    return t.check(f"{label} write {path}", ok, r)


def check_read(t, res, path, kind, seed, size, label):
    r = rec(res, "READ", path=path)
    want = ut.sha(kind, seed, size)
    ok = r is not None and r.get("bytes") == str(size) and r.get("sha256") == want
    return t.check(f"{label} read {path}", ok, r)


# ------------------------------------------------------------------ tests
def t001(g, t):
    f = f"{D}/t001.dat"
    a = g.job("OSEU001A", "MVSCE01", [f"MKDIR {D}", f"WRITE {f} R 1001 10000 4096",
                                      f"STAT {f}"])
    t.jobs.append(a)
    b = g.job("OSEU001B", "IBMUSER", [f"STAT {f}", f"READ {f} 4096", f"REMOVE {f}"])
    t.jobs.append(b)
    t.check("client A ran", step_rc(a) == "0000", a["step_rcs"])
    t.check("client B ran", step_rc(b) == "0000", b["step_rcs"])
    t.check("A authorized and opened a session", rec(a, "SESSION", open="ok") is not None)
    t.check("B authorized and opened a session", rec(b, "SESSION", open="ok") is not None)
    check_write(t, a, f, "R", 1001, 10000, "A")
    check_read(t, b, f, "R", 1001, 10000, "B")
    sa, sb = rec(a, "STAT", path=f), rec(b, "STAT", path=f)
    t.check("A and B see the same inode and size", sa and sb and sa.get("ino") == sb.get("ino")
            and sb.get("size") == "10000", (sa, sb))
    if sa:
        t.note("file owner/group as created by an empty-owner session", (sa.get("owner"), sa.get("group")))
    # negative observation: a group USER id cannot become a UFSD client
    n = g.job("OSEU001N", "MVSCE02", [f"STAT {f}"])
    t.jobs.append(n)
    auth = rec(n, "AUTH")
    t.note("MVSCE02 (group USER) AUTH", auth)
    t.note("MVSCE02 step rc / failures", (step_rc(n), n["failures"]))
    t.check("MVSCE02 is not a UFSD client (no session)", rec(n, "SESSION", open="ok") is None,
            n["step_rcs"])


def t002(g, t):
    files = [(f"{D}/t002b.dat", "B", 0, 4096), (f"{D}/t002z.dat", "Z", 0, 1000),
             (f"{D}/t002r.dat", "R", 2002, 65536), (f"{D}/t002e.dat", "B", 0, 0),
             (f"{D}/t002one.dat", "B", 0, 1)]
    a = g.job("OSEU002A", "MVSCE01", [f"WRITE {p} {k} {s} {n} 4096" for p, k, s, n in files])
    b = g.job("OSEU002B", "IBMUSER", [*[f"READ {p} 4096" for p, *_ in files],
                                      *[f"REMOVE {p}" for p, *_ in files]])
    t.jobs += [a, b]
    for p, k, s, n in files:
        check_write(t, a, p, k, s, n, "A")
        check_read(t, b, p, k, s, n, "B")
    t.note("expected sha256 of the 256-value file", ut.sha("B", 0, 4096))


def t003_write(g, t):
    a = g.job("OSEU003A", "MVSCE01", [f"MKDIR {D}/t003", f"WRITE {D}/t003/p1.dat R 3003 150000 4096",
                                      f"WRITE {D}/t003/p2.dat B 0 4096 4096", f"LIST {D}/t003"])
    t.jobs.append(a)
    check_write(t, a, f"{D}/t003/p1.dat", "R", 3003, 150000, "A before shutdown")
    check_write(t, a, f"{D}/t003/p2.dat", "B", 0, 4096, "A before shutdown")


def t003_read(g, t):
    b = g.job("OSEU003B", "IBMUSER", [f"LIST {D}/t003", f"STAT {D}/t003/p1.dat",
                                      f"READ {D}/t003/p1.dat 4096", f"READ {D}/t003/p2.dat 4096"])
    t.jobs.append(b)
    check_read(t, b, f"{D}/t003/p1.dat", "R", 3003, 150000, "B after IPL")
    check_read(t, b, f"{D}/t003/p2.dat", "B", 0, 4096, "B after IPL")
    lst = rec(b, "LIST", path=f"{D}/t003")
    names = sorted(e.get("name") for e in ut.find(b.get("run"), "ENTRY"))
    # a UFSD listing includes "." and ".." (seen in T004)
    t.check("directory listed after IPL", lst is not None and names == [".", "..", "p1.dat", "p2.dat"],
            (lst, names))


def t004(g, t):
    n = 20
    a = g.job("OSEU004A", "MVSCE01", [
        f"MKDIR {D}/t004", f"NAME {D}/t004 59", f"NAME {D}/t004 60", f"NAME {D}/t004 100",
        f"MKDIR {D}/t004/deep", f"DEEP {D}/t004/deep 60 10", f"MKDIR {D}/t004/deep59",
        f"DEEP {D}/t004/deep59 10 59", f"MKDIR {D}/t004/many", f"FILL {D}/t004/many 10 10 {n}",
        f"LIST {D}/t004/many", "SESSIONS 70", f"RMTREE {D}/t004", f"STAT {D}/t004"])
    t.jobs.append(a)
    t.check("job ran", step_rc(a) == "0000", a["step_rcs"])
    n59 = rec(a, "NAME", namelen=59)
    t.check("59-character name created and stat shows 59", n59 and n59.get("rc") == "0"
            and n59.get("stat_namelen") == "59", n59)
    for ln in (60, 100):
        r = rec(a, "NAME", namelen=ln)
        t.note(f"name of {ln} characters", r)
        silent = r is not None and r.get("rc") == "0" and r.get("stat_namelen") != str(ln)
        t.check(f"{ln}-character name refused, not silently shortened", r is not None and r.get("rc") != "0"
                and not silent, r)
    deep = find_all(a, "DEEP")
    dstat = find_all(a, "DEEPSTAT")
    t.note("DEEP results (nested mkdir until the first error)", deep)
    t.note("DEEPSTAT (deepest directory made)", dstat)
    t.check("deep paths stop with an error code and the deepest directory made is usable",
            len(deep) == 2 and all(d.get("rc") != "0" for d in deep)
            and len(dstat) == 2 and all(s.get("rc") == "0" for s in dstat), (deep, dstat))
    fill = rec(a, "FILL")
    lst = rec(a, "LIST", path=f"{D}/t004/many")
    names = [e.get("name") for e in ut.find(a.get("run"), "ENTRY")]
    want = [f"F{i:03d}" for i in range(n)]
    t.check(f"{n} files created", fill and fill.get("files") == str(n) and fill.get("full") == "0", fill)
    t.check(f"directory iteration returns all {n} files once", lst is not None
            and sorted(x for x in names if x and x.startswith("F")) == want, lst)
    t.note("LIST count and entries other than F*", (lst, [x for x in names if not (x or "").startswith("F")]))
    t.note("listing order is sorted", names == sorted(names))
    t.note("SESSIONS 70 (session table limit, G-14)", find_all(a, "SESSIONS"))
    rm = rec(a, "RMTREE")
    t.check("cleanup removed the test tree", rm is not None and rm.get("failed") == "0"
            and rec(a, "STAT", path=f"{D}/t004", rc=28) is not None, rm)


def find_all(res, op):
    return ut.find(res.get("run"), op)


def t005(g, t):
    cmds, plan = [f"MKDIR {D}/t005"], []
    for chunk in (1,):
        plan.append((f"{D}/t005/c{chunk}.dat", 5000, chunk, (1, 4096)))
    for chunk in (247, 248, 249, 252, 253, 4095, 4096, 4097, 8192):
        plan.append((f"{D}/t005/c{chunk}.dat", 100000, chunk, (253, 4096, 8192)))
    for i, (p, size, chunk, reads) in enumerate(plan):
        cmds.append(f"WRITE {p} R {5000 + i} {size} {chunk}")
        cmds += [f"READ {p} {r}" for r in reads]
    a = g.job("OSEU005A", "MVSCE01", cmds)
    t.jobs.append(a)
    reads = ut.find(a.get("run"), "READ")
    for i, (p, size, chunk, rsizes) in enumerate(plan):
        check_write(t, a, p, "R", 5000 + i, size, f"chunk {chunk}")
        got = [r for r in reads if r.get("path") == p]
        want = ut.sha("R", 5000 + i, size)
        t.check(f"read back {p} with chunks {rsizes}", len(got) == len(rsizes)
                and all(r.get("bytes") == str(size) and r.get("sha256") == want for r in got),
                [(r.get("calls"), r.get("bytes")) for r in got])
    b = g.job("OSEU005B", "MVSCE01", [
        f"WRITE {D}/t005/app.dat R 51 1000 1000", f"APPEND {D}/t005/app.dat R 52 500",
        f"STAT {D}/t005/app.dat", f"READ {D}/t005/app.dat 4096",
        f"SEEK {D}/t005/app.dat 10 0", f"SEEK {D}/t005/app.dat 0 2", f"RMTREE {D}/t005"])
    t.jobs.append(b)
    st = rec(b, "STAT", path=f"{D}/t005/app.dat")
    rd = rec(b, "READ", path=f"{D}/t005/app.dat")
    t.note("append mode 'a' (audit U-4: any non-r mode truncates)", {"stat": st, "read": rd})
    what = "no read"
    if rd:
        what = ("truncated: only the appended 500 bytes" if rd.get("sha256") == ut.sha("R", 52, 500)
                else "appended: 1500 bytes" if rd.get("bytes") == "1500" else "other")
    t.note("append outcome", what)
    t.check("append behaviour matches the OSE-005 audit (truncate)", what.startswith("truncated"), what)
    seeks = ut.find(b.get("run"), "SEEK")
    t.note("ufs_fseek results (audit: always -1)", seeks)
    t.check("ufs_fseek matches the OSE-005 audit (-1)", len(seeks) == 2
            and all(s.get("result") == "-1" for s in seeks), seeks)
    rm = rec(b, "RMTREE")
    t.check("cleanup removed the test tree", rm is not None and rm.get("failed") == "0", rm)


def fill_checks(t, res, label, want_rc):
    fill = rec(res, "FILL")
    chk = rec(res, "FILLCHECK")
    failing = ut.find(res.get("run"), "FILLW")
    t.note(f"{label}: FILL", fill)
    t.note(f"{label}: the failing write", failing)
    last = failing[-1] if failing else {}
    t.check(f"{label}: the disk filled and the failing write reported an error",
            fill is not None and fill.get("full") == "1" and last.get("rc") not in ("0", None), last)
    t.check(f"{label}: the error is {want_rc}", last.get("rc") == want_rc, last.get("rc"))
    t.check(f"{label}: nothing silently truncated (stat size and content equal what the writer was told)",
            chk is not None and chk.get("bad") == "0", (chk, ut.find(res.get("run"), "FILLBAD")))
    return fill


def t006(g, t):
    pre = g.command("F UFSD,STATS", r"UFSD016I")
    # (a) no free blocks: large files until a write fails
    a = g.job("OSEU006A", "MVSCE01", [f"MKDIR {D}/t006", f"FILL {D}/t006 65536 4096 400"], timeout=1800)
    t.jobs.append(a)
    fill_checks(t, a, "blocks", "44")         # UFSD_RC_NOSPACE
    b = g.job("OSEU006B", "MVSCE01", [f"RMTREE {D}/t006", f"MKDIR {D}/t006",
                                      f"WRITE {D}/t006/after.dat R 6006 200000 4096",
                                      f"READ {D}/t006/after.dat 4096", f"RMTREE {D}/t006"])
    t.jobs.append(b)
    rms = ut.find(b.get("run"), "RMTREE")
    t.check("blocks: the filled tree was removed", len(rms) == 2 and all(r.get("failed") == "0" for r in rms), rms)
    check_write(t, b, f"{D}/t006/after.dat", "R", 6006, 200000, "blocks: after cleanup")
    check_read(t, b, f"{D}/t006/after.dat", "R", 6006, 200000, "blocks: after cleanup")
    # (b) no free inodes: one-byte files until a create fails
    c = g.job("OSEU006C", "MVSCE01", [f"MKDIR {D}/t006i", f"FILL {D}/t006i 1 1 400"], timeout=1800)
    t.jobs.append(c)
    fill = fill_checks(t, c, "inodes", "48")  # UFSD_RC_NOINODES
    if fill:
        t.note("inodes: create attempts (the last one refused) and one-byte files written "
               "(with everything else on /tmp)", (fill.get("files"), fill.get("total")))
    d = g.job("OSEU006D", "MVSCE01", [f"RMTREE {D}/t006i", f"MKDIR {D}/t006i",
                                      f"WRITE {D}/t006i/after.dat R 6007 1000 4096",
                                      f"READ {D}/t006i/after.dat 4096", f"RMTREE {D}/t006i"])
    t.jobs.append(d)
    rms = ut.find(d.get("run"), "RMTREE")
    t.check("inodes: the filled tree was removed", len(rms) == 2 and all(r.get("failed") == "0" for r in rms), rms)
    check_write(t, d, f"{D}/t006i/after.dat", "R", 6007, 1000, "inodes: after cleanup")
    check_read(t, d, f"{D}/t006i/after.dat", "R", 6007, 1000, "inodes: after cleanup")
    post = g.command("F UFSD,STATS", r"UFSD016I")
    t.console += pre + post


def t007(g, t):
    """Pass only if, for both pairs, the two writers demonstrably ran at the
    same time (console start/end order), both acknowledged all chunks, and the
    read-back holds every chunk whole (review R06-2)."""
    t.console += g.command("$D I", r"\$HASP\d{3}")
    n, chunk = 150, 512
    pairs = [("same", [("OSEU007A", "MVSCE01", f"{D}/t007/s.dat", "A"),
                       ("OSEU007B", "IBMUSER", f"{D}/t007/s.dat", "B")]),
             ("different", [("OSEU007C", "MVSCE01", f"{D}/t007/a.dat", "C"),
                            ("OSEU007D", "IBMUSER", f"{D}/t007/b.dat", "D")])]
    g.job("OSEU007M", "MVSCE01", [f"MKDIR {D}/t007"])
    for label, jobs in pairs:
        marks = [g.job(j, u, [f"LOOP {p} {tag} {n} {chunk} 100"], wait=False) for j, u, p, tag in jobs]
        res = [g.collect(j, m, 1200) for (j, *_), m in zip(jobs, marks)]
        t.jobs += res
        events = g.console_since(min(marks), r"UFST90[01]I")
        t.note(f"{label}: console order of LOOP start/end", events)
        ok, detail = ut.overlap(events, jobs[0][3], jobs[1][3])
        t.check(f"{label}: the two writers overlapped in time", ok, detail)
        for r, (j, u, p, tag) in zip(res, jobs):
            loop = rec(r, "LOOP")
            t.check(f"{label}: {j} acknowledged all {n} chunks", ut.loop_complete(loop, n, chunk), loop)
    chk = g.job("OSEU007R", "IBMUSER", [f"CHECKLOOP {D}/t007/s.dat {chunk}", f"CHECKLOOP {D}/t007/a.dat {chunk}",
                                        f"CHECKLOOP {D}/t007/b.dat {chunk}", f"RMTREE {D}/t007"])
    t.jobs.append(chk)
    same = rec(chk, "CHECKLOOP", path=f"{D}/t007/s.dat")
    t.note("same file: final content (chunks per writer tag, torn chunks)", same)
    t.criteria("same file", ut.loop_file(same, chunk, n, ("A", "B")))
    for p, tag in ((f"{D}/t007/a.dat", "C"), (f"{D}/t007/b.dat", "D")):
        t.criteria(f"different files: {p} (writer {tag})",
                   ut.loop_file(rec(chk, "CHECKLOOP", path=p), chunk, n, (tag,)))


def t008(g, t):
    # (a) a client ABENDs while it holds an open file
    t.console += g.command("F UFSD,SESSIONS", r"UFSD05\dI|UFSD04\dI", settle=3)
    a = g.job("OSEU008A", "MVSCE01", [f"MKDIR {D}/t008", f"HOLD {D}/t008/hold.dat"])
    t.jobs.append(a)
    t.note("HOLD job failures (expect a U0999 ABEND)", a["failures"])
    # SYSPRINT's last block is lost in the ABEND; the client also reports on the console
    hold = [l for l in a["console"] if "UFST902I" in l]
    t.check("client opened the file, wrote, and ABENDed with it open",
            len(hold) == 1 and "RC=0 WRITTEN=100" in hold[0]
            and any("ABEND S000 U0999" in f for f in a["failures"]), (hold, a["failures"]))
    after = g.command("F UFSD,SESSIONS", r"UFSD05\dI|UFSD04\dI", settle=3)
    t.note("SESSIONS after the client ABEND", after)
    b = g.job("OSEU008B", "IBMUSER", [f"STAT {D}/t008/hold.dat", f"READ {D}/t008/hold.dat 4096",
                                      f"WRITE {D}/t008/hold.dat R 8008 3000 4096",
                                      f"READ {D}/t008/hold.dat 4096"])
    t.jobs.append(b)
    t.note("another client on the held file", [rec(b, "STAT"), find_all(b, "READ"), rec(b, "WRITE")])
    reads = find_all(b, "READ")
    t.check("the 100 bytes A acknowledged before its ABEND are on disk",
            bool(reads) and reads[0].get("bytes") == "100" and reads[0].get("sha256") == HOLD_SHA256, reads[:1])
    if reads and reads[0].get("rc") == "0" and reads[0].get("sha256") not in (None, HOLD_SHA256):
        t.corrupt.append("client ABEND: the acknowledged bytes changed")
    check_write(t, b, f"{D}/t008/hold.dat", "R", 8008, 3000, "B after A's ABEND")
    prune = g.command("F UFSD,SESSIONS PRUNE", r"UFSD053I", settle=3)
    t.note("SESSIONS PRUNE", prune)
    t.console += after + prune + g.command("F UFSD,STATS", r"UFSD016I")

    # (b) UFSD stopped (P) while a client writes
    m = g.job("OSEU008C", "MVSCE01", [f"LOOP {D}/t008/stop.dat P 600 512 200"], wait=False)
    g.wait_from(m, r"UFST900I LOOP P STARTED", 300)
    time.sleep(8)
    try:
        line, msgs = g.stop_ufsd()
        t.note("P UFSD during a write", msgs)
    except TimeoutError as e:
        t.note("P UFSD during a write: no UFSD099I", str(e))
    c = g.collect("OSEU008C", m, 900)
    t.jobs.append(c)
    t.note("client result when UFSD stopped", (rec(c, "LOOP"), step_rc(c), c["failures"]))
    t.check("the writing client ended (did not hang) after P UFSD", c["ended"] is not None)
    line, msgs = g.start_ufsd()
    t.note("S UFSD after P", msgs)
    t.check("UFSD restarted after P", re.search(UFSD_READY, line) is not None, line)
    r = g.job("OSEU008D", "IBMUSER", [f"STAT {D}/t008/stop.dat", f"CHECKLOOP {D}/t008/stop.dat 512"])
    t.jobs.append(r)
    t.note("file written until P UFSD, read after restart", [rec(r, "STAT"), rec(r, "CHECKLOOP")])
    t.criteria("P UFSD", ut.interrupted_write(rec(c, "LOOP"), rec(r, "STAT"), rec(r, "CHECKLOOP"),
                                              g.console_since(m), "P", "P UFSD", 512))

    # (c) UFSD cancelled (C) while a client writes
    m = g.job("OSEU008E", "MVSCE01", [f"LOOP {D}/t008/cancel.dat Q 600 512 200"], wait=False)
    g.wait_from(m, r"UFST900I LOOP Q STARTED", 300)
    time.sleep(8)
    mc = g.send("C UFSD")
    g.cancelled.append(mc)
    time.sleep(20)
    t.note("C UFSD during a write", g.console_since(mc, r"UFSD\d{3}|IEF450I|IEA995I|\bUFSD\b"))
    c = g.collect("OSEU008E", m, 900)
    t.jobs.append(c)
    t.note("client result when UFSD was cancelled", (rec(c, "LOOP"), step_rc(c), c["failures"]))
    t.check("the writing client ended (did not hang) after C UFSD", c["ended"] is not None)
    try:
        line, msgs = g.start_ufsd()
    except TimeoutError as e:
        line, msgs = str(e), []
    t.note("S UFSD after C", msgs or line)
    if not re.search(UFSD_READY, line or ""):
        mc = g.mark()
        g.send("S UFSDCLNP")
        time.sleep(30)
        t.note("S UFSDCLNP", g.console_since(mc, r"UFSD|CLNP|IEF"))
        try:
            line, msgs = g.start_ufsd()
        except TimeoutError as e:
            line, msgs = str(e), []
        t.note("S UFSD after UFSDCLNP", msgs or line)
    t.check("UFSD serves again after C", re.search(UFSD_READY, line or "") is not None, line)
    r = g.job("OSEU008F", "IBMUSER", [f"STAT {D}/t008/cancel.dat", f"CHECKLOOP {D}/t008/cancel.dat 512",
                                      f"READ {D}/t003/p1.dat 4096"])
    t.jobs.append(r)
    t.note("file written until C UFSD, read after restart", [rec(r, "STAT"), rec(r, "CHECKLOOP")])
    t.criteria("C UFSD", ut.interrupted_write(rec(c, "LOOP"), rec(r, "STAT"), rec(r, "CHECKLOOP"),
                                              g.console_since(m), "Q", "C UFSD", 512))
    check_read(t, r, f"{D}/t003/p1.dat", "R", 3003, 150000, "unrelated file after C UFSD")
    t.console += g.command("F UFSD,STATS", r"UFSD016I")


PHASES = {
    1: [("T001", "Client A (MVSCE01) writes, client B (IBMUSER) reads identical bytes", t001),
        ("T002", "All 256 byte values and embedded NULs, sha256 on both sides", t002),
        ("T004", "Long names, deep paths, directory iteration, limits", t004),
        ("T005", "Partial and large writes across boundaries; append and seek", t005),
        ("T006", "Full file system: error reported, nothing silently truncated", t006),
        ("T007", "Concurrent writers to the same and to different files", t007),
        ("T003", "Persistence (part 1): write before a clean shutdown", t003_write)],
    2: [("T003", "Persistence (part 2): read back after IPL", t003_read),
        ("T008", "UFSD stopped and cancelled mid-operation; client ABEND holding a handle", t008)],
}


# ------------------------------------------------------------------ main
def users_conf(path: Path) -> dict:
    out = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        f = line.split()
        if len(f) >= 2 and not line.startswith(("#", "*")) and f[0] in ("IBMUSER", "MVSCE01", "MVSCE02"):
            out[f[0]] = (f[0], f[1])
    missing = {"IBMUSER", "MVSCE01", "MVSCE02"} - set(out)
    if missing:
        raise SystemExit(f"users.conf: no entry for {sorted(missing)}")
    return out


def deploy_deck(xmit: bytes, values: dict) -> bytes:
    card = guestjob.CARD
    if len(xmit) % card:
        raise ValueError(f"XMIT length {len(xmit)} is not a multiple of {card}")
    records = [xmit[i:i + card] for i in range(0, len(xmit), card)]
    head, tail = (JCL / "deploy.jcl").read_text(encoding="ascii").split("\n{XMIT}\n")
    vals = dict(values, DLM=guestjob.choose_dlm(records))
    return b"".join(guestjob.jcl_cards(guestjob.fill(head, vals)) + records
                    + guestjob.jcl_cards(guestjob.fill(tail, vals)))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--phase", type=int, choices=(1, 2), required=True)
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--users", type=Path, default=Path("/work/sysgen/users.conf"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path)
    a.add_argument("--tests", default="", help="comma-separated subset, e.g. T001,T002")
    args = a.parse_args()
    users = users_conf(args.users)
    secrets = [p for _, p in users.values()]
    red = lambda s: re.sub("|".join(map(re.escape, secrets)), "<redacted>", s)  # noqa: E731
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = _load("mvs_smoke", LIB / "mvs-smoke.py")
    only = {x.strip() for x in args.tests.split(",") if x.strip()}
    loadlib = "MVSCE01.OSE.UFSTEST.LOAD"
    result = {"phase": args.phase, "loadlib": loadlib, "tests": []}
    ok, tainted = True, False
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / f"phase{args.phase}-hercules.log")
    g = Guest(smoke, h, args.mvsce, users, loadlib)
    try:
        for mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        result["ipl_seconds"] = round(time.time() - t0)
        print(f"IPL complete after {result['ipl_seconds']}s")
        g.send("$S PRT1")
        h.wait(r"\$HASP(160|170|000).*PRINTER1|\$HASP150|PRINTER1", 60)
        line, msgs = g.start_ufsd()
        result["ufsd_start"] = msgs
        print(f"UFSD: {line}")
        if not re.search(UFSD_READY, line):
            raise RuntimeError(f"UFSD did not start: {line}")
        result["ufsd_mounts"] = g.command("F UFSD,MOUNT LIST", r"UFSD069I")
        if args.phase == 1:
            if not args.xmit:
                a.error("--phase 1 needs --xmit")
            xmit = args.xmit.read_bytes()
            result["xmit_sha256"] = hashlib.sha256(xmit).hexdigest()
            u, p = users["MVSCE01"]
            m = g.mark()
            guestjob.submit_ebcdic(deploy_deck(xmit, {"USER": u, "PASS": p, "HLQ": u, "VOLUME": "PUB000"}))
            g.wait_from(m, r"\$HASP395\s+OSEUDEP\s+ENDED", 600)
            time.sleep(5)
            rcs = smoke.step_rcs(args.mvsce / "printers" / "prt00e.txt", "OSEUDEP")
            want = {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000", "CLEANUP": "0000"}
            result["deploy"] = {"step_rcs": rcs, "expected": want}
            print(f"deploy: {rcs}")
            if dict(rcs) != want:
                raise RuntimeError(f"deploy failed: {rcs}")
        for tid, title, fn in PHASES[args.phase]:
            if only and tid not in only:
                continue
            t = Test(tid, title)
            print(f"===== {tid} {title}")
            try:
                fn(g, t)
            except Exception as e:  # noqa: BLE001
                t.error = f"{type(e).__name__}: {e}"
                print(f"{tid}: ERROR {t.error}", file=sys.stderr)
            if t.corrupt:
                tainted = True
                t.note("DATA CORRUPTION: acknowledged data lost or damaged (DASD tainted; escalate)", t.corrupt)
            abends = g.unexpected_abends()
            if abends:
                tainted = True
                t.note("UFSD ABEND or error on the console (DASD tainted; escalate)", abends)
            if g.cancelled and tid == "T008":
                t.note("UFSD ABEND caused by our own C UFSD (expected, not a defect)",
                       [l for l in g.console_since(min(g.cancelled), r"ABEND S222|UFSD098E")])
            print(f"{tid}: {t.outcome()}")
            result["tests"].append(t.as_dict())
        if args.phase == 1:
            line, msgs = g.stop_ufsd()
            result["ufsd_stop"] = msgs
            print(f"UFSD: {line}")
        else:
            try:
                line, msgs = g.stop_ufsd()
                result["ufsd_stop"] = msgs
            except Exception as e:  # noqa: BLE001
                result["ufsd_stop"] = f"{type(e).__name__}: {e}"
    except Exception as e:  # noqa: BLE001
        ok = False
        result["error"] = f"{type(e).__name__}: {e}"
        print(f"ERROR {result['error']}", file=sys.stderr)
    finally:
        rc = h.stop()
        # Herc writes its log raw; redact it too, so no saved file holds a password
        hlog = ev / f"phase{args.phase}-hercules.log"
        if hlog.exists():
            hlog.write_text(red(hlog.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        stopped, missing = smoke.shutdown_check(h.console, mark)
        result.update(hercules_rc=rc, quit_fallback=h.quit_fallback, exited_before_shutdown=h.exited_early,
                      shutdown_messages=stopped, shutdown_missing=missing, total_seconds=round(time.time() - t0),
                      tainted=tainted)
        if h.quit_fallback or rc != 0 or h.exited_early or missing or tainted:
            ok = False
        if any(t["outcome"] == "FAIL" for t in result["tests"]):
            ok = False
        tag = f"phase{args.phase}"
        (ev / f"{tag}-mvslog.txt").write_text(red("\n".join(h.console)) + "\n", encoding="utf-8")
        (ev / f"{tag}-prt00e.txt").write_text(red(guestjob.printer_text(args.mvsce)), encoding="utf-8")
        result["ok"] = bool(ok)
        (ev / f"{tag}-result.json").write_text(red(json.dumps(result, indent=1, default=str)) + "\n",
                                               encoding="utf-8")
        for t in result["tests"]:
            print(f"RESULT {t['id']} {t['outcome']} {t['title']}")
        print(f"{tag}: ok={ok} tainted={tainted} hercules rc={rc} shutdown_missing={missing} "
              f"total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
