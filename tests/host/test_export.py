"""OSE-014 host tests for scripts/export/export.py (the platform export, spec 5.1
items 4-5). The export tool itself stays in OSE; it is not part of the export."""
import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("export_under_test", ROOT / "scripts" / "export" / "export.py")
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)


class Scanner(unittest.TestCase):
    def test_literal_password_is_caught(self):
        for s in ("//J JOB 1,USER=IBMUSER,PASSWORD=SECRET1", "PASSWORD=ABC12345,"):
            self.assertTrue(ex.PASSWORD_RX.search(s), s)

    def test_placeholders_pass(self):
        for s in ("PASSWORD={pw}", "PASSWORD={PASS}", "PASSWORD=&PASS", "PASSWORD=$p", "PASSWORD=<redacted>",
                  "USER=MVP,PASSWORD=\"||GET_PW()", "PASSWORD=", "PASSWORD={args.password}",
                  # R14-2: quoted variables/templates, code identifiers, prose
                  "PASSWORD='{pw}'", 'password = "$GUEST_PASS"', "PASSWORD='&PASS'", 'password="%s"',
                  "password=pw)", "password = self.get_rakf_admin()", "password=args.password",
                  "password = pw", "password: str", "//* USER AND PASSWORD ARE FILLED IN", "PASSWORD=`",
                  "PASSWORD=PASS"):
            self.assertFalse(ex.PASSWORD_RX.search(s), s)

    def test_R14_2_quoted_and_case_varied_literals_are_caught(self):
        for s in ("// PASSWORD='TESTPW'", '// PASSWORD="TESTPW"', "password=TESTPW", "Password=TESTPW",
                  "password = 'testpw'", 'password: "s3cret!"', '"password": "TESTPW"', "PASSWORD = 'TESTPW'",
                  "pAsSwOrD='TestPw1'", "PASSWORD=TESTPW,",
                  "password = TESTPW", "password: TESTPW", "PASSWORD = TESTPW", "password\t=\tTESTPW"):
            self.assertTrue(ex.PASSWORD_RX.search(s), s)

    def test_R14_2_config_files_refuse_any_unquoted_literal(self):
        for f, s in (("a.ini", "password = testpw"), ("b.conf", "db_password=hunter2"), (".env", "PASSWORD=x9"),
                     ("c.yml", "  password: s3cret"), ("d.properties", "guest.password = abc")):
            self.assertTrue(ex.credential(f, s), (f, s))
        for f, s in (("a.ini", "password = ${GUEST_PASS}"), ("a.ini", "password ="), ("a.ini", "password = {pw}"),
                     ("a.ini", "# no password here"), ("x.py", "password = pw")):
            self.assertFalse(ex.credential(f, s), (f, s))

    def test_R14_2_export_refuses_before_writing(self):
        """A committed fixture repository per credential form: export fails, nothing is written."""
        import subprocess
        fixtures = [("example.jcl", "//J JOB 1\n" + form + "\n") for form in
                    ("// PASSWORD=TESTPW", "// PASSWORD='TESTPW'", '// PASSWORD="TESTPW"', "// password=TESTPW")]
        fixtures += [  # R14-2 round 2: unquoted with whitespace; config files in any case
            ("runtime.ini", "[runtime]\npassword = TESTPW\n"),
            ("runtime.ini", "[runtime]\npassword = testpw\n"),
            ("guest.yaml", "guest:\n  password: testpw\n"),
            ("example.jcl", "//J JOB 1\n// PASSWORD = TESTPW\n"),
        ]
        for fname, body in fixtures:
            form = f"{fname}: {body!r}"
            tmp = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, tmp, True)
            src = tmp / "src"
            (src / "upstream/debian").mkdir(parents=True)
            shutil.copy(ROOT / "dependencies.lock.json", src)
            shutil.copy(ROOT / "upstream/debian/packages.lock.json", src / "upstream/debian")
            (src / fname).write_text(body)
            (tmp / "files.txt").write_text(fname + "\n")
            for cmd in (["init", "-q"], ["add", "-A"],
                        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "f"]):
                subprocess.run(["git", "-C", str(src), *cmd], check=True, capture_output=True)
            saved = ex.ROOT, ex.FILES
            ex.ROOT, ex.FILES = src, tmp / "files.txt"
            try:
                with self.assertRaises(ex.ExportError, msg=form) as cm:
                    ex.export(tmp / "out", "t", "0.0.0", allow_dirty=False)
            finally:
                ex.ROOT, ex.FILES = saved
            self.assertIn("looks like a credential", str(cm.exception))
            self.assertFalse((tmp / "out").exists(), form)
            self.assertFalse((tmp / "out.partial").exists(), form)


class FileList(unittest.TestCase):
    def test_list_has_no_forbidden_or_missing_paths(self):
        files = ex.file_list()
        self.assertGreater(len(files), 40)
        for f in files:
            self.assertTrue((ROOT / f).is_file(), f)
            self.assertFalse(f.startswith(ex.FORBIDDEN), f)

    def test_platform_entry_points_are_included_and_ose_only_ones_are_not(self):
        files = set(ex.file_list())
        for f in ("scripts/pkg-guest.sh", "scripts/lib/pkgxmit.py", "scripts/guest/guest.py",
                  "examples/mvp-hello/package.ini", "examples/mvp-tally/src/tally.c", "scripts/lib/guestjob.py"):
            self.assertIn(f, files)
        for f in ("scripts/deploy.sh", "scripts/audit-listing.sh", "tests/guest/hello/hello_guest.py",
                  "docs/status.md", "scripts/export/export.py"):
            self.assertNotIn(f, files)

    def test_forbidden_entry_is_refused(self):
        saved = ex.FILES
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        try:
            for bad in ("artifacts/evidence/x", "tasks/OSE-001.md", "../outside", "docs/status.md"):
                (tmp / "files.txt").write_text(bad + "\n")
                ex.FILES = tmp / "files.txt"
                with self.assertRaises(ex.ExportError, msg=bad):
                    ex.file_list()
        finally:
            ex.FILES = saved


class Export(unittest.TestCase):
    def test_export_manifest_matches_copied_files(self):
        out = Path(tempfile.mkdtemp()) / "exp"
        self.addCleanup(shutil.rmtree, out.parent, True)
        m = ex.export(out, "t", "0.0.0", allow_dirty=True)
        self.assertEqual(len(m["files"]), len(ex.file_list()))
        for f in m["files"]:
            self.assertEqual(hashlib.sha256((out / f["path"]).read_bytes()).hexdigest(), f["sha256"])
            self.assertEqual((out / f["path"]).read_bytes(), (ROOT / f["source"]).read_bytes())
        saved = json.loads((out / "MANIFEST.json").read_text())
        self.assertEqual(saved["source_commit"], m["source_commit"])
        for g in ("README.md", "THIRD-PARTY.md", "HOSTS.md", "LIMITATIONS.md", "Makefile", "VERSION", "LICENSE"):
            self.assertTrue((out / g).is_file(), g)
        self.assertTrue((out / "LICENSE").read_text().startswith("MIT License\n"))
        self.assertIn(ex.REPO_URL, (out / "README.md").read_text())
        self.assertIn("test-host:\n\t", (out / "Makefile").read_text())     # recipe lines start with a tab
        # the cache-dependent pin/MVP-patch tests must be runnable from the export alone
        self.assertIn("test-sources:\n\tsh scripts/host/test-sources.sh\n", (out / "Makefile").read_text())
        self.assertTrue((out / "scripts/host/test-sources.sh").is_file())
        # R14-4: the generic build selects a package project; HELLO only by name
        mk = (out / "Makefile").read_text()
        self.assertIn("build:\n\tsh scripts/build.sh package $(DIR)\n", mk)
        self.assertIn("hello:\n\tsh scripts/build.sh hello\n", mk)
        self.assertNotIn("build.sh all", mk)
        self.assertFalse(any(p.name in ("status.md",) for p in out.rglob("*")))

    def test_existing_target_is_refused(self):
        out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out, True)
        with self.assertRaises(ex.ExportError):
            ex.export(out, "t", "0.0.0", allow_dirty=True)

    def test_third_party_lists_every_lock_component(self):
        lock = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))
        text = ex.third_party()
        for c in lock["components"]:
            self.assertIn(f"| {c['name']} |", text)


if __name__ == "__main__":
    unittest.main()
