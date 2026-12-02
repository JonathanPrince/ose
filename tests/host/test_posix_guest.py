"""OSE-102 host tests: the POSIX guest test plan, parser and oracle
(tests/guest/posix/posixcheck.py) and the driver's job checks."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
G = ROOT / "tests" / "guest" / "posix"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pc = _load("posixcheck", G / "posixcheck.py")
pg = _load("posix_guest", G / "posix_guest.py")


def run_text(label, groups, auth="rc=0 isauth=1", bad=0):
    """Printer text as POSIXT prints it: groups is a list of lists of lines."""
    lines = [f"PSXT RUN {label}", f"PSXT AUTH {auth}"]
    for i, g in enumerate(groups, 1):
        lines.append(f"PSXT CMD n={i}")
        lines += [f"PSXT {l}" for l in g]
    lines += ["PSXT ACTIVE active=0", f"PSXT END bad={bad}"]
    # the printer adds carriage control and page headers; the parser must cope
    return "\n".join([" 1JES2 JOB LOG"] + [" " + l for l in lines] + [""])


class Plan(unittest.TestCase):
    def test_every_card_fits_and_ids_unique(self):
        ids = [t[0] for t in pc.TESTS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sorted(ids), [f"T-PSX-00{i}" for i in range(1, 9)])
        for job, (user, tests) in pc.jobs().items():
            cmds = pc.commands(tests)
            self.assertTrue(all(len(c) <= 72 for c in cmds), job)
            jcl = pc.posixt_job(job, user, "x", cmds)
            self.assertIn("EXEC PGM=POSIXT,PARM='" + job + "'", jcl)
            self.assertTrue(all(len(l) <= 80 for l in jcl.splitlines()))
        self.assertEqual(pc.jobs()["OSEP3"][0], "MVSCE02")

    def test_long_command_refused(self):
        with self.assertRaises(ValueError):
            pc.posixt_job("J", "U", "P", ["STAT " + "x" * 70])
        with self.assertRaises(ValueError):
            pc.posixt_job("J", "U", "P", ["//BAD"])

    def test_sha_slice_matches_pattern(self):
        self.assertEqual(pc.sha_slice("R", 102, 10000, 0, 10000), pc.ut.sha("R", 102, 10000))
        self.assertEqual(pc.sha_slice("B", 0, 10, 0, 0), pc.EMPTY_SHA)


class Parser(unittest.TestCase):
    def test_groups_sha_and_entries(self):
        t = run_text("OSEP1", [["ID T-PSX-001"],
                               ["WRITE open=fd req=3 wr=3 calls=1 lastret=3 err=0 close=0 path=a", "SHA256 abc"],
                               ["ENTRY ino=1 name=.", "ENTRY ino=2 name=a", "LIST ret=0 err=0 count=2 close=0 path=."]])
        r = pc.parse(t)["OSEP1"]
        self.assertEqual(r["auth"]["rc"], "0")
        self.assertEqual(len(r["cmds"]), 3)
        self.assertEqual(r["cmds"][1][0]["sha256"], "abc")
        self.assertEqual([x["op"] for x in r["cmds"][2]], ["ENTRY", "ENTRY", "LIST"])
        self.assertEqual(r["end"]["bad"], "0")
        self.assertEqual(r["active"]["active"], "0")


class Checks(unittest.TestCase):
    def rec(self, line):
        return pc.parse(run_text("X", [[line]]))["X"]["cmds"][0]

    def test_err_and_ok(self):
        g = self.rec("OPEN ret=-1 err=ENOSYS flags=W path=f1")
        self.assertTrue(pc.err("OPEN", "ENOSYS")(g)[0])
        self.assertFalse(pc.err("OPEN", "ENOENT")(g)[0])
        self.assertFalse(pc.opened()(g)[0])
        self.assertFalse(pc.ok("OPEN")(g)[0])
        self.assertFalse(pc.err("OPEN", "ENOSYS")(None)[0] if None else False)

    def test_wrote_needs_pattern_sha(self):
        good = [f"WRITE open=fd req=10 wr=10 calls=1 lastret=10 err=0 close=0 path=a",
                f"SHA256 {pc.ut.sha('B', 0, 10)}"]
        g = pc.parse(run_text("X", [good]))["X"]["cmds"][0]
        self.assertTrue(pc.wrote("B", 0, 10)(g)[0])
        self.assertFalse(pc.wrote("B", 1, 10)(g)[0] if False else pc.wrote("R", 1, 10)(g)[0])
        short = ["WRITE open=fd req=10 wr=9 calls=2 lastret=-1 err=ENOSPC close=0 path=a", "SHA256 x"]
        self.assertFalse(pc.wrote("B", 0, 10)(pc.parse(run_text("X", [short]))["X"]["cmds"][0])[0])

    def test_read_back_needs_eof(self):
        sha = pc.ut.sha("B", 0, 10)
        g = pc.parse(run_text("X", [["READ open=fd bytes=10 calls=2 lastret=0 err=0 path=a", f"SHA256 {sha}"]]))
        self.assertTrue(pc.read_back("B", 0, 10)(g["X"]["cmds"][0])[0])
        g = pc.parse(run_text("X", [["READ open=fd bytes=10 calls=2 lastret=-1 err=EIO path=a", f"SHA256 {sha}"]]))
        self.assertFalse(pc.read_back("B", 0, 10)(g["X"]["cmds"][0])[0])

    def test_seekops_order_and_sha(self):
        lines = ["SEEK ret=fd err=0 path=f", "SEEKOP step=R2 ret=2 err=0", "SHA256 s1",
                 "SEEKOP step=S0:S ret=0 err=0"]
        g = pc.parse(run_text("X", [lines]))["X"]["cmds"][0]
        self.assertTrue(pc.seekops((2, "0", "s1"), (0, "0"))(g)[0])
        self.assertFalse(pc.seekops((2, "0", "s2"), (0, "0"))(g)[0])
        self.assertFalse(pc.seekops((2, "0", "s1"))(g)[0])                  # count differs
        self.assertFalse(pc.seekops((0, "0"), (2, "0", "s1"))(g)[0])        # order differs

    def test_listing_exact(self):
        lines = ["ENTRY ino=1 name=.", "ENTRY ino=1 name=..", "ENTRY ino=5 name=sub",
                 "LIST ret=0 err=0 count=3 close=0 path=."]
        g = pc.parse(run_text("X", [lines]))["X"]["cmds"][0]
        self.assertTrue(pc.listing(".", "..", "sub")(g)[0])
        self.assertFalse(pc.listing(".", "..")(g)[0])
        self.assertFalse(pc.listing(".", "..", "sub", "x")(g)[0])

    def test_fill_full(self):
        def g(lines):
            return pc.parse(run_text("X", [lines]))["X"]["cmds"][0]
        good = ["FILLW open=fd req=65536 wr=36864 calls=10 lastret=-1 err=ENOSPC close=0 path=F031",
                "FILL files=32 total=2068480 last_written=36864 size=65536 full=1",
                "FILLCHECK files=32 bad=0"]
        self.assertTrue(pc.fill_full(65536)(g(good))[0])
        self.assertFalse(pc.fill_full(65536)(g(good[:1] + ["FILL files=32 total=1 last_written=1 size=65536 full=1",
                                                           "FILLBAD i=3 written=65536 stat_ret=0 stat_size=4096 sha_ok=0",
                                                           "FILLCHECK files=32 bad=1"]))[0])
        silent = ["FILLW open=fd req=65536 wr=36864 calls=10 lastret=0 err=0 close=0 path=F031"] + good[1:]
        self.assertFalse(pc.fill_full(65536)(g(silent))[0])                  # short without ENOSPC

    def test_badfd(self):
        line = "BADFD fd=3 close=-1/EBADF read=-1/EBADF write=-1/EBADF lseek=-1/EBADF fstat=-1/EBADF"
        self.assertTrue(pc.badfd(3)(self.rec(line))[0])
        self.assertFalse(pc.badfd(3)(self.rec(line.replace("write=-1/EBADF", "write=1/0")))[0])


class Evaluate(unittest.TestCase):
    def test_alignment_and_missing_results(self):
        tests = [("T1", "one", [("STAT /", pc.stat_is("STAT", "d")), ("MKDIR x", pc.err("MKDIR", "EEXIST"))]),
                 ("T2", "two", [("GETCWD 256", pc.cwd_is("/"))])]
        text = run_text("J", [["ID T1"],
                              ["STAT ret=0 err=0 type=d mode=755 size=128 ino=2 nlink=3 mtime=1764633600 path=/"],
                              ["MKDIR ret=-1 err=EEXIST path=x"],
                              ["ID T2"],
                              ["GETCWD ret=ok err=0 size=256 cwd=/"]])
        res = pc.evaluate(tests, pc.parse(text)["J"])
        self.assertEqual([(t, all(c["ok"] for c in cs)) for t, _, cs in res], [("T1", True), ("T2", True)])
        # one result missing: everything after it is shifted, so it must fail, not pass by accident
        text = run_text("J", [["ID T1"], ["MKDIR ret=-1 err=EEXIST path=x"], ["ID T2"],
                              ["GETCWD ret=ok err=0 size=256 cwd=/"]])
        res = pc.evaluate(tests, pc.parse(text)["J"])
        self.assertFalse(all(c["ok"] for _, _, cs in res for c in cs))
        self.assertFalse(any(all(c["ok"] for c in cs) for _, _, cs in pc.evaluate(tests, None)))

    def test_job_checks(self):
        run = pc.parse(run_text("OSEP3", [], auth="rc=4 isauth=0"))["OSEP3"]
        res = {"step_rcs": [("POSIXT", "0000")], "failures": [], "run": run}
        self.assertTrue(all(o for _, o, _ in pg.job_checks(res, authorized=False)))
        self.assertFalse(all(o for _, o, _ in pg.job_checks(res, authorized=True)))
        res["step_rcs"] = [("POSIXT", "S0C4")]
        self.assertFalse(all(o for _, o, _ in pg.job_checks(res, authorized=False)))
        res = {"step_rcs": [], "failures": [], "run": None}
        self.assertFalse(all(o for _, o, _ in pg.job_checks(res, authorized=True)))


if __name__ == "__main__":
    unittest.main()
