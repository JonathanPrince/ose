"""OSE-102 guest test plan and oracle for the POSIX file layer (POSIXT).

Pure Python (host-tested by tests/host/test_posix_guest.py): the POSIXT
commands of every test, the result each one must produce, the job JCL, and
the parser for POSIXT's printed "PSXT ..." lines. tests/guest/posix/
posix_guest.py runs the jobs on the guest and applies these checks.

Each test is a list of (command, check) steps. POSIXT prints "PSXT CMD n=k"
before command k, so results are paired with commands by position, never by
guessing from field values. Expected values come from POSIX and the mapping
documented in src/libose (osemap.h, osefs.c), not from a previous run.
Errno values are compared by NAME (POSIXT prints them), so the oracle does
not depend on libc370's numbering. sha256 values come from the OSE-006
pattern definitions (tests/guest/ufsd/ufsdtest.py).

Single-user lab only (ADR 0009).
"""
import hashlib
import importlib.util
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("ufsdtest", HERE.parent / "ufsd" / "ufsdtest.py")
ut = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ut)

D = "/tmp/ose102"                       # on Sysgen's UFSD.SCRATCH disk (/tmp, RW, 2 MB)
LOADLIB = "MVSCE01.OSE.POSIXT.LOAD"
EMPTY_SHA = hashlib.sha256(b"").hexdigest()


def sha_slice(kind, seed, size, a, b):
    return hashlib.sha256(ut.pattern(kind, seed, size)[a:b]).hexdigest()


# ------------------------------------------------------------------ parsing
_KV = re.compile(r"(\w+)=(\S*)")


def parse(printer_text: str) -> dict:
    """{run label: {"auth": rec, "cmds": [[rec, ...] per command], "end": rec|None,
    "active": rec|None}} from the printer file. A SHA256 line is attached to
    the record before it as 'sha256'; ENTRY lines stay records of their own."""
    runs, cur, group = {}, None, None
    for raw in printer_text.split("\n"):
        i = raw.find("PSXT ")
        if i < 0:
            continue
        body = raw[i + 5:].strip()
        op, _, rest = body.partition(" ")
        if op == "RUN":
            cur = {"label": rest.strip(), "auth": None, "cmds": [], "end": None, "active": None}
            runs[cur["label"]] = cur
            group = None
            continue
        if cur is None:
            continue
        rec = {**dict(_KV.findall(rest)), "op": op}     # a printed field never replaces op
        if op == "SHA256":
            target = group[-1] if group else None
            if target is not None:
                target["sha256"] = rest.strip()
            continue
        if op == "CMD":
            group = []
            cur["cmds"].append(group)
        elif op == "AUTH":
            cur["auth"] = rec
        elif op == "END":
            cur["end"] = rec
        elif op == "ACTIVE":
            cur["active"] = rec
        elif group is not None:
            group.append(rec)
    return runs


# ------------------------------------------------------------------ checks
# A check takes the records of one command and returns (ok, detail).

def _first(g, op=None):
    for r in g or []:
        if op is None or r["op"] == op:
            return r
    return None


def ok(op, **fields):
    """The command's first `op` record has err=0 and the given field values."""
    def c(g):
        r = _first(g, op)
        good = r is not None and r.get("err") == "0" and all(r.get(k) == str(v) for k, v in fields.items())
        return good, r
    c.desc = f"{op} ok {fields}" if fields else f"{op} ok"
    return c


def err(op, name, **fields):
    """The command's first `op` record failed with errno `name`."""
    def c(g):
        r = _first(g, op)
        good = r is not None and r.get("err") == name and all(r.get(k) == str(v) for k, v in fields.items())
        return good, r
    c.desc = f"{op} {name}"
    return c


def opened(op="OPEN"):
    def c(g):
        r = _first(g, op)
        return (r is not None and r.get("ret") == "fd" and r.get("err") == "0"), r
    c.desc = f"{op} gives a descriptor"
    return c


def wrote(kind, seed, size):
    def c(g):
        r = _first(g, "WRITE")
        good = (r is not None and r.get("open") == "fd" and r.get("wr") == str(size) and r.get("err") == "0"
                and r.get("close") == "0" and r.get("sha256") == ut.sha(kind, seed, size))
        return good, r
    c.desc = f"WRITE {kind}/{seed} {size} bytes, sha256 of the pattern"
    return c


def read_back(kind, seed, size):
    def c(g):
        r = _first(g, "READ")
        good = (r is not None and r.get("open") == "fd" and r.get("bytes") == str(size) and r.get("err") == "0"
                and r.get("lastret") == "0" and r.get("sha256") == ut.sha(kind, seed, size))
        return good, r
    c.desc = f"READ {size} bytes equal to pattern {kind}/{seed}, then 0 (EOF)"
    return c


def stat_is(op, typ, size=None, mode=None, nlink=None):
    def c(g):
        r = _first(g, op)
        good = r is not None and r.get("err") == "0" and r.get("type") == typ
        if size is not None:
            good = good and r.get("size") == str(size)
        if mode is not None:
            good = good and r.get("mode") == mode
        if nlink is not None:
            good = good and r.get("nlink") == str(nlink)
        good = good and r.get("mtime", "0").isdigit() and int(r.get("mtime", "0")) > 0
        return good, r
    c.desc = f"{op} type {typ} size {size} mode {mode}"
    return c


def cwd_is(path):
    def c(g):
        r = _first(g, "GETCWD")
        return (r is not None and r.get("ret") == "ok" and r.get("cwd") == path), r
    c.desc = f"getcwd = {path}"
    return c


def seekops(*want):
    """want: (ret, err) or (ret, err, sha256) per op, in order."""
    def c(g):
        head = _first(g)
        ops = [r for r in g or [] if r["op"] == "SEEKOP"]
        good = head is not None and head.get("ret") == "fd" and len(ops) == len(want)
        for r, w in zip(ops, want):
            good = good and r.get("ret") == str(w[0]) and r.get("err") == w[1]
            if len(w) > 2:
                good = good and r.get("sha256") == w[2]
        return good, ops
    c.desc = f"lseek/read sequence {want}"
    return c


def listing(*names):
    def c(g):
        got = sorted(r.get("name") for r in g or [] if r["op"] == "ENTRY")
        r = _first(g, "LIST")
        good = (r is not None and r.get("err") == "0" and got == sorted(names)
                and r.get("count") == str(len(names)) and r.get("close") == "0")
        return good, {"entries": got, "list": r}
    c.desc = f"listing {sorted(names)}"
    return c


def fields(op, **f):
    def c(g):
        r = _first(g, op)
        return (r is not None and all(r.get(k) == str(v) for k, v in f.items())), r
    c.desc = f"{op} {f}"
    return c


def fill_full(size):
    """FILL: the last file is short and its writer was told ENOSPC; every
    file reads back exactly what its writer was told (nothing silently lost)."""
    def c(g):
        fill = _first(g, "FILL")
        chk = _first(g, "FILLCHECK")
        short = [r for r in g or [] if r["op"] == "FILLW"]
        bad = [r for r in g or [] if r["op"] == "FILLBAD"]
        good = (fill is not None and fill.get("full") == "1" and chk is not None and chk.get("bad") == "0"
                and not bad and len(short) == 1 and short[0].get("err") == "ENOSPC"
                and int(short[0].get("wr", "-1")) < size)
        return good, {"fill": fill, "check": chk, "short": short, "bad": bad}
    c.desc = "disk full: ENOSPC reported, every file holds what its writer was told"
    return c


def filln_full():
    def c(g):
        r = _first(g, "FILLN")
        good = r is not None and r.get("err") == "ENOSPC" and int(r.get("created", "0")) > 0
        return good, r
    c.desc = "inodes exhausted: open gives ENOSPC"
    return c


def badfd(fd):
    def c(g):
        r = _first(g, "BADFD")
        keys = ("close", "read", "write", "lseek", "fstat")
        good = r is not None and r.get("fd") == str(fd) and all(r.get(k) == "-1/EBADF" for k in keys)
        return good, r
    c.desc = f"fd {fd}: every call EBADF"
    return c


def rmtree_ok():
    def c(g):
        r = _first(g, "RMTREE")
        return (r is not None and r.get("failed") == "0" and int(r.get("removed", "0")) > 0), r
    c.desc = "tree removed through the layer"
    return c


def any_record():
    def c(g):
        return bool(g), g
    c.desc = "a result"
    return c


# ------------------------------------------------------------------ the tests
P1 = ("R", 102, 10000)                  # f1
F1 = f"{D}/f1"


def t001():
    """Directories and the working directory."""
    return [
        (f"MKDIR {D}", ok("MKDIR")),
        (f"CHDIR {D}", ok("CHDIR")),
        ("GETCWD 256", cwd_is(D)),
        ("MKDIR sub", ok("MKDIR")),
        ("MKDIR ./sub/../sub2", ok("MKDIR")),
        (f"STAT {D}/sub2", stat_is("STAT", "d", mode="755")),
        ("STAT sub/", stat_is("STAT", "d")),
        ("CHDIR sub", ok("CHDIR")),
        ("GETCWD 256", cwd_is(f"{D}/sub")),
        ("CHDIR ..", ok("CHDIR")),
        ("GETCWD 256", cwd_is(D)),
        ("CHDIR ../../..", ok("CHDIR")),
        ("GETCWD 256", cwd_is("/")),
        (f"CHDIR {D}", ok("CHDIR")),
        ("RMDIR sub2", ok("RMDIR")),
        ("STAT sub2", err("STAT", "ENOENT")),
        ("LIST .", listing(".", "..", "sub")),
    ]


def t002():
    """Files: write, read, stat, fstat, binary data, listing."""
    return [
        (f"WRITE f1 WCT {P1[0]} {P1[1]} {P1[2]} 4096", wrote(*P1)),
        ("STAT f1", stat_is("STAT", "f", size=10000, mode="644", nlink=1)),
        ("FSTAT f1", stat_is("FSTAT", "f", size=10000)),
        ("READ f1 4096", read_back(*P1)),
        ("READ f1 777", read_back(*P1)),
        ("WRITE bin WCT B 0 4096 1000", wrote("B", 0, 4096)),
        ("READ bin 4096", read_back("B", 0, 4096)),
        ("WRITE zero WCT Z 0 1000 1000", wrote("Z", 0, 1000)),
        ("READ zero 300", read_back("Z", 0, 1000)),
        ("WRITE big WCT R 202 65536 8192", wrote("R", 202, 65536)),
        ("READ big 8192", read_back("R", 202, 65536)),
        ("WRITE empty WC B 0 0 4096", wrote("B", 0, 0)),
        ("STAT empty", stat_is("STAT", "f", size=0)),
        ("READ empty 4096", read_back("B", 0, 0)),
        ("WRITE one WCX B 0 1 1", wrote("B", 0, 1)),
        ("READ one 1", read_back("B", 0, 1)),
        (f"LIST {D}", listing(".", "..", "sub", "f1", "bin", "zero", "big", "empty", "one")),
    ]


def t003():
    """lseek: emulated on read descriptors, refused on write descriptors."""
    k, s, n = P1
    p = lambda a, b: sha_slice(k, s, n, a, b)  # noqa: E731
    return [
        ("SEEK f1 R100,S0:S,R50,S5000:S,R10,S-10:C,R20,S-1:E,R10",
         seekops((100, "0", p(0, 100)), (0, "0"), (50, "0", p(0, 50)), (5000, "0"),
                 (10, "0", p(5000, 5010)), (5000, "0"), (20, "0", p(5000, 5020)),
                 (9999, "0"), (1, "0", p(9999, 10000)))),
        ("SEEK f1 S10000:S,S20000:S,R10,S-1:S,S0:S,R1,S3:X",
         seekops((10000, "0"), (20000, "0"), (0, "0", EMPTY_SHA), (-1, "EINVAL"), (0, "0"),
                 (1, "0", p(0, 1)), (-1, "EINVAL"))),
        ("WSEEK f2 W100,S0:C,S100:S,S0:E,S0:S,S200:S,W50",
         seekops((100, "0"), (100, "0"), (100, "0"), (100, "0"), (-1, "ENOSYS"), (-1, "ENOSYS"),
                 (50, "0"))),
        ("READ f2 4096", read_back("B", 0, 150)),
    ]


def t004():
    """open(): the flag table; nothing is truncated without O_TRUNC."""
    return [
        ("OPEN f1 W", err("OPEN", "ENOSYS")),
        ("OPEN f1 WC", err("OPEN", "ENOSYS")),
        ("READ f1 4096", read_back(*P1)),            # still whole: nothing truncated
        ("OPEN f1 WCX", err("OPEN", "EEXIST")),
        ("OPEN f1 B", err("OPEN", "ENOSYS")),
        ("OPEN f1 WA", err("OPEN", "ENOSYS")),
        ("OPEN f1 WCA", err("OPEN", "ENOSYS")),
        ("OPEN f1 RT", err("OPEN", "ENOSYS")),
        ("STAT f1", stat_is("STAT", "f", size=10000)),
        ("OPEN missing R", err("OPEN", "ENOENT")),
        ("OPEN missing W", err("OPEN", "ENOENT")),
        ("OPEN missing RC", err("OPEN", "ENOSYS")),
        ("OPEN nodir/x WC", err("OPEN", "ENOENT")),
        ("OPEN sub R", err("OPEN", "EISDIR")),
        ("OPEN sub WCT", err("OPEN", "EISDIR")),
        ("OPEN empty WC", opened()),
        ("OPEN f1 R", opened()),
        ("OPEN f1 RC", opened()),
        ("WRITE f3 WCT R 7 3000 1000", wrote("R", 7, 3000)),
        ("WRITE f3 WT R 8 500 500", wrote("R", 8, 500)),
        ("READ f3 4096", read_back("R", 8, 500)),
    ]


def t005():
    """Error mapping and limits."""
    return [
        ("OPEN f1/x WC", err("OPEN", "ENOTDIR")),
        ("STAT f1/x", err("STAT", "ENOTDIR")),
        ("STAT f1/", err("STAT", "ENOTDIR")),
        ("MKDIR f1/x", err("MKDIR", "ENOTDIR")),
        ("MKDIR f1/x/y", err("MKDIR", "ENOTDIR")),
        # UFSD itself would add a directory entry to f1 (run 1): f1 must be untouched
        ("STAT f1", stat_is("STAT", "f", size=10000, nlink=1)),
        ("READ f1 4096", read_back(*P1)),
        ("MKDIR sub", err("MKDIR", "EEXIST")),
        ("MKDIR f1", err("MKDIR", "EEXIST")),
        ("MKDIR /", err("MKDIR", "EEXIST")),
        ("MKDIR nodir/x", err("MKDIR", "ENOENT")),
        ("RMDIR f1", err("RMDIR", "ENOTDIR")),
        ("UNLINK sub", err("UNLINK", "EISDIR")),
        ("UNLINK f1/", err("UNLINK", "ENOTDIR")),
        # review R102-1: "a/.." only when a exists and is a directory; a
        # trailing "/" never creates a file; rmdir never takes "x/." or "x/.."
        (f"STAT {D}/missing/../f1", err("STAT", "ENOENT")),
        ("STAT f1/../f1", err("STAT", "ENOTDIR")),
        ("OPEN f1/../f1 R", err("OPEN", "ENOTDIR")),
        ("CHDIR missing/..", err("CHDIR", "ENOENT")),
        ("STAT sub/../f1", stat_is("STAT", "f", size=10000)),
        ("OPEN new/ WC", err("OPEN", "EISDIR")),
        ("OPEN new/ W", err("OPEN", "ENOENT")),
        ("STAT new", err("STAT", "ENOENT")),             # nothing was created
        ("RMDIR sub/..", err("RMDIR", "EINVAL")),
        ("RMDIR sub/.", err("RMDIR", "EINVAL")),
        (f"STAT {D}", stat_is("STAT", "d")),             # the parent is still there
        ("WRITE sub/inner WCT B 0 10 10", wrote("B", 0, 10)),
        ("RMDIR sub", err("RMDIR", "ENOTEMPTY")),
        ("RMDIR /", err("RMDIR", "EBUSY")),
        ("UNLINK missing", err("UNLINK", "ENOENT")),
        ("RMDIR missing", err("RMDIR", "ENOENT")),
        ("CHDIR f1", err("CHDIR", "ENOTDIR")),
        ("CHDIR missing", err("CHDIR", "ENOENT")),
        ("GETCWD 11", err("GETCWD", "ERANGE")),       # "/tmp/ose102" is 11 characters
        ("GETCWD 12", cwd_is(D)),
        (f"NAME {D} 59", fields("NAME", ret="fd", err="0")),
        (f"NAME {D} 60", fields("NAME", ret="-1", err="ENAMETOOLONG")),
        ("LONGPATH 251", fields("LONGPATH", ret="-1", err="ENOENT")),
        ("LONGPATH 252", fields("LONGPATH", ret="-1", err="ENAMETOOLONG")),
        ("BADFD 2", badfd(2)),
        ("BADFD 3", badfd(3)),
        ("BADFD 99", badfd(99)),
        ("MKDIR many", ok("MKDIR")),
        (f"MANY {D}/many 40", fields("MANY", asked=40, opened=32, err="EMFILE", first=3, last=34)),
        ("OPEN f1 R", opened()),                     # every slot was freed again
        ("CHDIR /", ok("CHDIR")),
        (f"RMTREE {D}", rmtree_ok()),
        (f"STAT {D}", err("STAT", "ENOENT")),
        ("TERM", fields("TERM", active=0)),
        ("STAT /tmp", stat_is("STAT", "d")),         # a new session opens on demand
    ]


def t006():
    """Full file system: ENOSPC, and nothing silently truncated."""
    f, i = f"{D}f", f"{D}i"
    return [
        (f"MKDIR {f}", ok("MKDIR")),
        (f"FILL {f} 65536 4096 60", fill_full(65536)),
        (f"RMTREE {f}", rmtree_ok()),
        (f"MKDIR {i}", ok("MKDIR")),
        (f"FILLN {i} 200", filln_full()),
        (f"RMTREE {i}", rmtree_ok()),
        (f"WRITE {D}r WCT R 9 65536 4096", wrote("R", 9, 65536)),   # space is usable again
        (f"UNLINK {D}r", ok("UNLINK")),
    ]


STUBBED = ("dup", "dup2", "pipe", "ftruncate", "access", "chown", "link", "symlink", "readlink",
           "chmod", "fchmod", "utime", "fileno", "fdopen")


def stubs_ok():
    """review R102-2: every declared but unsupported call returns -1/ENOSYS;
    creat, fsync, isatty and umask behave as documented."""
    def c(g):
        stub = {r.get("call"): r for r in g or [] if r["op"] == "STUB"}
        good = sorted(stub) == sorted(STUBBED) and all(r.get("ret") == "-1" and r.get("err") == "ENOSYS"
                                                       for r in stub.values())
        one = lambda op, **f: next((r for r in g or [] if r["op"] == op  # noqa: E731
                                    and all(r.get(k) == v for k, v in f.items())), None)
        good = (good and one("CREAT", ret="fd", err="0") is not None
                and one("CWRITE", ret="3", err="0") is not None
                and one("FSYNC", ret="0", err="0") is not None
                and one("FSYNC99", ret="-1", err="EBADF") is not None
                and one("ISATTY", fd="file", ret="0", err="ENOTTY") is not None
                and one("ISATTY", fd="1", ret="0", err="EBADF") is not None
                and one("UMASK", first="22", second="77") is not None)
        return good, g
    c.desc = "ENOSYS stubs; creat, fsync, isatty, umask"
    return c


def t008():
    """Declared but unsupported calls return ENOSYS; creat, fsync, isatty, umask."""
    s = f"{D}s"
    return [
        (f"MKDIR {s}", ok("MKDIR")),
        (f"STUBS {s}/c", stubs_ok()),
        (f"STAT {s}/c", stat_is("STAT", "f", size=3)),   # creat made it, the write reached it
        (f"RMTREE {s}", rmtree_ok()),
    ]


def t007():
    """Not authorized (MVSCE02, no SVC 244 grant): every call refused with EPERM."""
    return [
        ("STAT /tmp", err("STAT", "EPERM")),
        (f"MKDIR {D}u", err("MKDIR", "EPERM")),
        ("OPEN /tmp/x R", err("OPEN", "EPERM")),
        ("CHDIR /tmp", err("CHDIR", "EPERM")),
        ("LIST /tmp", err("LIST", "EPERM")),
        ("GETCWD 256", cwd_is("/")),                 # needs no session
    ]


TESTS = [
    # (id, title, job, user, steps)
    ("T-PSX-001", "Directories and the working directory", "OSEP1", "MVSCE01", t001),
    ("T-PSX-002", "Files: write, read, stat, fstat, binary data, listing", "OSEP1", "MVSCE01", t002),
    ("T-PSX-003", "lseek emulated on read descriptors, refused on write descriptors", "OSEP1", "MVSCE01", t003),
    ("T-PSX-004", "open() flags; nothing truncated without O_TRUNC", "OSEP1", "MVSCE01", t004),
    ("T-PSX-005", "Error mapping and limits", "OSEP1", "MVSCE01", t005),
    ("T-PSX-006", "Full file system: ENOSPC, nothing silently truncated", "OSEP2", "MVSCE01", t006),
    ("T-PSX-008", "Declared but unsupported calls return ENOSYS; creat, fsync, isatty, umask", "OSEP2",
     "MVSCE01", t008),
    ("T-PSX-007", "Unauthorized caller refused with EPERM", "OSEP3", "MVSCE02", t007),
]


def jobs():
    """{job: (user, [(test id, title, [(command, check)])])} in TESTS order."""
    out = {}
    for tid, title, job, user, fn in TESTS:
        out.setdefault(job, (user, []))[1].append((tid, title, fn()))
    return out


def commands(tests):
    """Flat command list of one job, with an ID line per test (also commands)."""
    cmds = []
    for tid, _, steps in tests:
        cmds.append(f"ID {tid}")
        cmds += [c for c, _ in steps]
    return cmds


def posixt_job(job: str, user: str, password: str, commands, loadlib=LOADLIB, region="8192K") -> str:
    for c in commands:
        if len(c) > 72:
            raise ValueError(f"command longer than 72 columns: {c!r}")
        if c.startswith(("/*", "//")):
            raise ValueError(f"command looks like JCL: {c!r}")
    return "\n".join([
        f"//{job:8} JOB (OSE),'OSE-102 POSIX',CLASS=A,MSGCLASS=A,",
        f"//             MSGLEVEL=(1,1),USER={user},PASSWORD={password},",
        f"//             REGION={region}",
        f"//POSIXT   EXEC PGM=POSIXT,PARM='{job}'",
        f"//STEPLIB  DD  DSN={loadlib},DISP=SHR",
        "//SYSPRINT DD  SYSOUT=*",
        "//SYSTERM  DD  SYSOUT=*",
        "//SYSIN    DD  *",
        *commands,
        "/*",
        "//",
    ]) + "\n"


def evaluate(tests, run):
    """[(test id, title, [check dicts])] for one job's tests against its parsed run.
    Command k of the job is cmds[k-1]; each test's ID line takes one slot."""
    out = []
    cmds = (run or {}).get("cmds", [])
    k = 0
    for tid, title, steps in tests:
        checks = []
        idg = cmds[k] if k < len(cmds) else None
        id_ok = bool(idg) and idg[0].get("op") == "ID"
        k += 1
        if not id_ok:
            checks.append({"check": f"{tid}: ID line", "ok": False, "detail": idg})
        for cmd, chk in steps:
            g = cmds[k] if k < len(cmds) else None
            k += 1
            good, detail = chk(g) if g is not None else (False, "no result")
            checks.append({"check": f"{cmd}: {chk.desc}", "ok": bool(good), "detail": detail})
        out.append((tid, title, checks))
    return out
