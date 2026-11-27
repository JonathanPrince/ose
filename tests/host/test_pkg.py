"""OSE-014 host tests for the package harness: scripts/pkg/pkg.py (package.ini,
install job, MVP description, statistics date) and the pure helpers of
scripts/guest/mvp_guest.py (spool parsing). No toolchain, Docker or guest."""
import importlib.util
import os
import shutil
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


pkg = load("pkg_under_test", "scripts/pkg/pkg.py")
mg = load("mvp_guest_under_test", "scripts/guest/mvp_guest.py")

GOOD = """[package]
name = DEMO
version = 1.0
maintainer = me
homepage = https://example.invalid
summary = a demo
description = line one
    line two
[build]
sources = s.c
module = DEMOMOD
[install]
library = SYSGEN.DEMO.LOAD
volume = PUB001
[test]
batch_parm = 4
batch_rc = 0004
batch_output = OUT 4
tso_parm = 7
tso_output = OUT 7
"""


class PackageIni(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        (self.d / "s.c").write_text("int main(){return 0;}\n")

    def cfg(self, text):
        (self.d / "package.ini").write_text(text)
        return pkg.load_config(self.d)

    def test_examples_are_valid(self):
        for ex in ("examples/mvp-hello", "examples/mvp-tally"):
            c = pkg.load_config(ROOT / ex)
            pkg.install_jcl(c)

    def test_examples_are_independent(self):
        a, b = pkg.load_config(ROOT / "examples/mvp-hello"), pkg.load_config(ROOT / "examples/mvp-tally")
        for k in ("name", "module", "library"):
            self.assertNotEqual(a[k], b[k], k)
        self.assertNotEqual(a["test"]["batch_output"], b["test"]["batch_output"])

    def test_good_config(self):
        c = self.cfg(GOOD)
        self.assertEqual(c["description"], "line one line two")
        self.assertEqual(c["sources"], ["s.c"])

    def test_invalid_values_are_refused(self):
        for old, new in (("name = DEMO", "name = 1DEMO"), ("name = DEMO", "name = TOOLONGNAME"),
                         ("module = DEMOMOD", "module = demo"), ("library = SYSGEN.DEMO.LOAD", "library = NODOTS"),
                         ("volume = PUB001", "volume = PUB0012"), ("batch_rc = 0004", "batch_rc = 4"),
                         ("batch_parm = 4", "batch_parm = it's"), ("sources = s.c", "sources = missing.c"),
                         ("summary = a demo", "summary = " + "x" * 61)):
            with self.subTest(new=new), self.assertRaises(pkg.PkgError):
                self.cfg(GOOD.replace(old, new))

    def test_missing_key_is_refused(self):
        with self.assertRaises(pkg.PkgError):
            self.cfg(GOOD.replace("module = DEMOMOD\n", ""))

    def test_install_job(self):
        j = pkg.install_jcl(self.cfg(GOOD))
        self.assertIn("DELETE SYSGEN.DEMO.LOAD NONVSAM", j)
        self.assertIn("//XMITIN   DD  DSN=MVP.WORK(LOAD),DISP=SHR", j)
        self.assertIn("VOL=SER=PUB001", j)
        self.assertTrue(j.startswith("//#001JCL JOB "))
        for line in j.splitlines():
            if line.startswith("//") and not line.startswith("//*"):
                self.assertLessEqual(len(line), 71, line)

    def test_desc_text(self):
        t = pkg.desc_text(self.cfg(GOOD))
        self.assertTrue(t.startswith("Package: DEMO\nVersion: 1.0\nMaintainer: me\nDepends:\n"))
        self.assertIn("Description: a demo\n line one line two\n", t)

    def test_stats_date_from_lddate(self):
        # set and restore only LDDATE (never patch the whole environment: OSE-009 R09-6)
        old = os.environ.get("LDDATE")
        try:
            os.environ["LDDATE"] = "26294"
            self.assertEqual(pkg.stats_date(), "2026-10-21")
            os.environ["LDDATE"] = "bad"
            with self.assertRaises(pkg.PkgError):
                pkg.stats_date()
        finally:
            if old is None:
                os.environ.pop("LDDATE", None)
            else:
                os.environ["LDDATE"] = old


class GuestParsing(unittest.TestCase):
    def test_step_rx_handles_plain_and_proc_steps(self):
        import re
        text = ("IEF142I PKGRUN RUN - STEP WAS EXECUTED - COND CODE 0004\n"
                "IEF142I MVPINS MVPINS EXEC - STEP WAS EXECUTED - COND CODE 0000\n")
        rx = re.compile(mg.STEP_RX.format(job="PKGRUN"))
        self.assertEqual([m.group(3) for m in rx.finditer(text)], ["0004"])
        rx = re.compile(mg.STEP_RX.format(job="MVPINS"))
        self.assertEqual([(m.group(1), m.group(2), m.group(3)) for m in rx.finditer(text)],
                         [("MVPINS", "EXEC", "0000")])

    def test_members_listed(self):
        text = "SYSGEN.DEMO.LOAD\n--RECFM-LRECL-BLKSIZE-DSORG\n  U  **  15040  PO\n--MEMBERS--\n  DEMOMOD\n  OTHER  ALIAS(X)\nEND\n"
        self.assertEqual(mg.members_listed(text, "SYSGEN.DEMO.LOAD"), ["DEMOMOD", "OTHER"])
        self.assertIsNone(mg.members_listed("IKJ58503I DATA SET SYSGEN.DEMO.LOAD NOT IN CATALOG\n", "SYSGEN.DEMO.LOAD"))

    def test_absent_library_does_not_borrow_the_next_listing(self):
        # the exact spool of the 2026-11-27 check-absent run: an absent library, then MVP.PACKAGES
        text = (" LISTDS 'SYSGEN.HELLOC.LOAD' MEMBERS\nSYSGEN.HELLOC.LOAD\n"
                "IKJ58503I DATA SET 'SYSGEN.HELLOC.LOAD' NOT IN CATALOG\n"
                " LISTDS 'MVP.PACKAGES' MEMBERS\nMVP.PACKAGES\n--RECFM-LRECL-BLKSIZE-DSORG\n  FB  80  800  PO\n"
                "--VOLUMES--\n  MVS000\n--MEMBERS--\n  $\n  ADDSUBS\nEND\n")
        self.assertIsNone(mg.members_listed(text, "SYSGEN.HELLOC.LOAD"))
        self.assertEqual(mg.members_listed(text, "MVP.PACKAGES"), ["$", "ADDSUBS"])
        import re
        self.assertTrue(re.search(r"IKJ58503I DATA SET '?SYSGEN\.HELLOC\.LOAD'? NOT IN CATALOG", text))

    # check-absent spool of the 2026-11-27 run (HELLOC): absent library, MVP.PACKAGES, DB copy
    ABSENT = (" LISTDS 'SYSGEN.HELLOC.LOAD' MEMBERS\nSYSGEN.HELLOC.LOAD\n"
              "IKJ58503I DATA SET 'SYSGEN.HELLOC.LOAD' NOT IN CATALOG\n"
              " LISTDS 'MVP.PACKAGES' MEMBERS\nMVP.PACKAGES\n--MEMBERS--\n  $\n  ADDSUBS\nEND\n"
              "IEF142I MVPCHK LIST - STEP WAS EXECUTED - COND CODE 0000\n"
              "REVIEW 52.5\n"
              "IEF142I MVPCHK DB - STEP WAS EXECUTED - COND CODE 0000\n")

    def outcome(self, text):
        """What run() records for MVPCHK from this spool text."""
        import re
        gj = load("guestjob_under_test", "scripts/lib/guestjob.py")
        rx = re.compile(mg.STEP_RX.format(job="MVPCHK"))
        r = {"steps": [(m.group(1) or "", m.group(2), m.group(3)) for m in rx.finditer(text)],
             "failures": gj.job_failures(text, "MVPCHK")}
        return {n: ok for n, ok, _ in mg.absent_checks(r, text, "SYSGEN.HELLOC.LOAD", "HELLOC")}

    def test_R14_1_absent_with_a_read_database_passes(self):
        self.assertTrue(all(self.outcome(self.ABSENT).values()))

    def test_R14_1_unread_database_is_not_absence(self):
        cut = self.ABSENT.split("REVIEW 52.5\n")[0]
        damaged = {
            "DB ABEND, no DB completion": cut + "IEF450I MVPCHK DB - ABEND S013 U0000 - TIME=14.03.43\n",
            "DB never ran": cut,
            "JCL error": cut + "IEF452I MVPCHK - JOB NOT RUN - JCL ERROR\n",
            "DB nonzero": cut + "IEF142I MVPCHK DB - STEP WAS EXECUTED - COND CODE 0012\n",
        }
        for why, text in damaged.items():
            got = self.outcome(text)
            self.assertFalse(any(got.values()), f"{why}: {got}")

    def test_job_clean(self):
        ok = {"steps": [("", "LIST", "0000"), ("", "DB", "0000")], "failures": []}
        self.assertTrue(mg.job_clean(ok, mg.VERIFY_STEPS))
        self.assertTrue(mg.job_clean({"steps": [["", "LIST", "0000"], ["", "DB", "0000"]], "failures": []},
                                     mg.VERIFY_STEPS))          # lists, as from JSON
        self.assertFalse(mg.job_clean({**ok, "failures": ["IEF450I MVPCHK DB - ABEND S0C4"]}))
        self.assertFalse(mg.job_clean({"steps": [], "failures": []}))
        self.assertFalse(mg.job_clean({"steps": [("", "LIST", "0000")], "failures": []}, mg.VERIFY_STEPS))

    def test_mvpdb_entries(self):
        text = "REVIEW 52.5\nDEMO 1.0\n  DEMO 1.0  \n//S EXEC MVP,INSTALL='DEMO'\nDEMO\n"
        self.assertEqual(mg.mvpdb_entries(text, "DEMO"), ["DEMO 1.0", "DEMO 1.0"])

    CONSOLE = [  # as observed on the guest, 2026-11-27 (install of HELLOC)
        "4000 14.03.43 JOB   15  IEFACTRT CLEANUP /IDCAMS  /00:00:00.04/00:00:00.07/00000/HELLOC",
        "4000 14.03.43 JOB   15  IEFACTRT RECV370 /RECV370 /00:00:00.06/00:00:00.18/00000/HELLOC",
        "4000 14.03.43 JOB   15  IEF404I HELLOC - ENDED - TIME=14.03.43",
        "FFFF 14.03.45 JOB   14  +MVP999E - ERROR - CANNOT CHECK JOB LOG",
        "4000 14.03.45 JOB   16  IEFACTRT CLEANUP /IDCAMS  /00:00:00.03/00:00:00.06/00000/#001JCL",
        "4000 14.03.45 JOB   16  IEFACTRT RECV    /RECV370 /00:00:00.11/00:00:00.23/00000/#001JCL",
        "4000 14.03.45 JOB   16  IEF404I #001JCL - ENDED - TIME=14.03.45",
        "4000 14.03.47 JOB   14  IEFACTRT EXEC    /IKJEFT01/00:00:01.17/00:00:05.14/00000/MVPINS",
    ]

    def test_mvp_submitted_jobs_from_real_console(self):
        j = mg.mvp_submitted_jobs(self.CONSOLE, "HELLOC")
        self.assertEqual(set(j), {"HELLOC", "#001JCL"})
        self.assertTrue(all(v["ended"] for v in j.values()))
        self.assertEqual(j["#001JCL"]["steps"], [("CLEANUP", "00000"), ("RECV", "00000")])

    def test_failed_or_unfinished_install_job_is_visible(self):
        bad = [l.replace("/00000/#001JCL", "/00008/#001JCL") for l in self.CONSOLE]
        j = mg.mvp_submitted_jobs(bad, "HELLOC")
        self.assertIn(("RECV", "00008"), j["#001JCL"]["steps"])
        unfinished = [l for l in self.CONSOLE if "IEF404I #001JCL" not in l]
        self.assertFalse(mg.mvp_submitted_jobs(unfinished, "HELLOC")["#001JCL"]["ended"])
        no_install_job = [l for l in self.CONSOLE if "#001JCL" not in l]
        self.assertNotIn("#001JCL", mg.mvp_submitted_jobs(no_install_job, "HELLOC"))

    def test_only_the_exact_known_error_is_tolerated(self):
        self.assertTrue(any(k in self.CONSOLE[3] for k in mg.KNOWN_MVP_ERRORS))
        for other in ("+MVP999E - ERROR - HELLOC FAILED TO INSTALL", "+MVP999E - ERROR - INSTALL ABORTING"):
            self.assertFalse(any(k in other for k in mg.KNOWN_MVP_ERRORS), other)

    def test_job_card_fits(self):
        card = mg.job_card("MVPINS", "MVP INSTALL", "MVSCE01", "PW123456")
        for line in card.splitlines():
            self.assertLessEqual(len(line), 71)


if __name__ == "__main__":
    unittest.main()
