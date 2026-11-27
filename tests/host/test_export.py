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
                  "USER=MVP,PASSWORD=\"||GET_PW()", "PASSWORD=", "PASSWORD={args.password}"):
            self.assertFalse(ex.PASSWORD_RX.search(s), s)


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
        for g in ("README.md", "THIRD-PARTY.md", "HOSTS.md", "LIMITATIONS.md", "Makefile", "VERSION"):
            self.assertTrue((out / g).is_file(), g)
        self.assertIn("test-host:\n\t", (out / "Makefile").read_text())     # recipe lines start with a tab
        # the cache-dependent pin/MVP-patch tests must be runnable from the export alone
        self.assertIn("test-sources:\n\tsh scripts/host/test-sources.sh\n", (out / "Makefile").read_text())
        self.assertTrue((out / "scripts/host/test-sources.sh").is_file())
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
