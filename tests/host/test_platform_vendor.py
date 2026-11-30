"""OSE-016: scripts/platform/vendor.py, vendoring of the mvp-dev release (ADR-0008)."""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("vendor", ROOT / "scripts" / "platform" / "vendor.py")
vendor = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vendor)
GIT = shutil.which("git")


def h(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@unittest.skipUnless(GIT, "git not found")
class Vendor(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rel = self.tmp / "mvp-dev"
        self.ose = self.tmp / "ose"
        self.rel.mkdir()
        self.ose.mkdir()
        self.git("init", "-q")
        (self.ose / "ose.lock.json").write_text(json.dumps({"schema_version": 1, "components": [{
            "name": "mvp-dev", "source_url": str(self.rel), "commit": "0" * 40, "version": "0.0.0",
            "tag": "v0.0.0", "manifest_sha256": "0" * 64,
            "not_vendored": ["README.md", "LICENSE", "MANIFEST.json"]}]}, indent=2) + "\n")

    def git(self, *args):
        return subprocess.run([GIT, "-C", str(self.rel), "-c", "core.autocrlf=false", "-c", "user.name=t",
                               "-c", "user.email=t@invalid", *args], check=True, capture_output=True, text=True).stdout

    def release(self, version, files):
        """Commit files plus a schema-2 manifest in the fake platform repo; tag v<version>."""
        for p in self.rel.iterdir():
            if p.name != ".git":
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        files = {"README.md": b"platform readme\n", "LICENSE": b"MIT License\n", **files}
        for rel, b in files.items():
            (self.rel / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.rel / rel).write_bytes(b)
        m = {"name": "mvp-dev", "version": version, "manifest_schema": 2,
             "files": [{"path": p, "sha256": h(b)} for p, b in sorted(files.items())]}
        (self.rel / "MANIFEST.json").write_text(json.dumps(m, indent=1) + "\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", version)
        self.git("tag", "v" + version)
        return self.git("rev-parse", "HEAD").strip()

    def imp(self, tag, *extra):
        return vendor.main(["import", "--tag", tag, "--root", str(self.ose), *extra])

    def test_import_vendors_files_updates_the_pin_and_check_passes(self):
        commit = self.release("1.0.0", {"scripts/a.sh": b"echo a\n", "docs/x.md": b"x\n"})
        self.assertEqual(self.imp("v1.0.0"), 0)
        self.assertEqual((self.ose / "scripts/a.sh").read_bytes(), b"echo a\n")
        self.assertFalse((self.ose / "README.md").exists())                 # not vendored
        self.assertEqual((self.ose / "upstream/platform/LICENSE").read_bytes(), b"MIT License\n")
        pin = json.loads((self.ose / "ose.lock.json").read_text())["components"][0]
        self.assertEqual((pin["version"], pin["tag"], pin["commit"]), ("1.0.0", "v1.0.0", commit))
        self.assertEqual(pin["manifest_sha256"], h((self.ose / "upstream/platform/MANIFEST.json").read_bytes()))
        self.assertEqual(vendor.check(self.ose), [])

    def test_local_edit_or_missing_file_or_tampered_manifest_fails_the_check(self):
        self.release("1.0.0", {"scripts/a.sh": b"echo a\n", "docs/x.md": b"x\n"})
        self.imp("v1.0.0")
        (self.ose / "scripts/a.sh").write_bytes(b"echo local fork\n")
        (self.ose / "docs/x.md").unlink()
        errs = vendor.check(self.ose)
        self.assertTrue(any("differs" in e and "scripts/a.sh" in e for e in errs), errs)
        self.assertTrue(any("missing: docs/x.md" in e for e in errs), errs)
        mp = self.ose / "upstream/platform/MANIFEST.json"
        mp.write_bytes(mp.read_bytes().replace(b'"1.0.0"', b'"1.0.9"'))
        errs = vendor.check(self.ose)
        self.assertTrue(any("sha256 differs from the ose.lock.json pin" in e for e in errs), errs)

    def test_update_removes_dropped_files_and_adds_new_ones(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n", "scripts/old.sh": b"old\n"})
        self.imp("v1.0.0")
        self.release("1.1.0", {"scripts/a.sh": b"a2\n", "scripts/new.sh": b"new\n"})
        self.assertEqual(self.imp("v1.1.0"), 0)
        self.assertFalse((self.ose / "scripts/old.sh").exists())
        self.assertEqual((self.ose / "scripts/a.sh").read_bytes(), b"a2\n")
        self.assertTrue((self.ose / "scripts/new.sh").is_file())
        self.assertEqual(vendor.check(self.ose), [])

    def test_existing_ose_file_is_not_overwritten_without_adopt(self):
        (self.ose / "scripts").mkdir()
        (self.ose / "scripts/a.sh").write_bytes(b"OSE's own different file\n")
        (self.ose / "scripts/same.sh").write_bytes(b"same\n")
        before = (self.ose / "ose.lock.json").read_bytes()
        self.release("1.0.0", {"scripts/a.sh": b"platform\n", "scripts/same.sh": b"same\n"})
        self.assertEqual(self.imp("v1.0.0"), 1)
        self.assertEqual((self.ose / "scripts/a.sh").read_bytes(), b"OSE's own different file\n")
        self.assertEqual((self.ose / "ose.lock.json").read_bytes(), before)        # nothing changed
        self.assertFalse((self.ose / "upstream/platform/MANIFEST.json").exists())
        self.assertEqual(self.imp("v1.0.0", "--adopt-existing"), 0)                  # the cut-over case
        self.assertEqual((self.ose / "scripts/a.sh").read_bytes(), b"platform\n")

    def test_release_that_does_not_match_its_own_manifest_is_refused(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n"})
        (self.rel / "scripts/a.sh").write_bytes(b"tampered\n")
        self.git("commit", "-q", "-am", "tamper")
        self.git("tag", "-f", "v1.0.0")
        self.assertEqual(self.imp("v1.0.0"), 1)
        self.assertFalse((self.ose / "scripts/a.sh").exists())

    def test_manifest_with_an_escaping_path_is_refused(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n"})
        m = json.loads((self.rel / "MANIFEST.json").read_text())
        m["files"].append({"path": "../outside.txt", "sha256": h(b"x")})
        (self.rel / "MANIFEST.json").write_text(json.dumps(m))
        self.git("commit", "-q", "-am", "escape")
        self.git("tag", "-f", "v1.0.0")
        self.assertEqual(self.imp("v1.0.0"), 1)
        self.assertFalse((self.tmp / "outside.txt").exists())

    def test_tag_and_manifest_version_must_agree(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n"})
        self.git("tag", "v2.0.0")
        self.assertEqual(self.imp("v2.0.0"), 1)

    def test_real_repo_vendoring_matches_its_pin(self):
        self.assertEqual(vendor.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
