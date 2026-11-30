"""OSE-016: scripts/platform/vendor.py, vendoring of the mvp-dev release (ADR-0008)."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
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
            "not_vendored": ["README.md", "LICENSE", "MANIFEST.json", "VERSION"]}]}, indent=2) + "\n")

    def git(self, *args):
        return subprocess.run([GIT, "-C", str(self.rel), "-c", "core.autocrlf=false", "-c", "user.name=t",
                               "-c", "user.email=t@invalid", *args], check=True, capture_output=True, text=True).stdout

    def release(self, version, files):
        """Commit files plus a schema-2 manifest in the fake platform repo; tag v<version>."""
        for p in self.rel.iterdir():
            if p.name != ".git":
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        files = {"README.md": b"platform readme\n", "LICENSE": b"MIT License\n",
                 "VERSION": (version + "\n").encode(), **files}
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
        self.assertEqual(self.imp("v1.0.0", "--adopt-existing"), 0)
        self.assertEqual((self.ose / "scripts/a.sh").read_bytes(), b"echo a\n")
        self.assertFalse((self.ose / "README.md").exists())                 # not vendored
        self.assertEqual((self.ose / "upstream/platform/LICENSE").read_bytes(), b"MIT License\n")
        pin = json.loads((self.ose / "ose.lock.json").read_text())["components"][0]
        self.assertEqual((pin["version"], pin["tag"], pin["commit"]), ("1.0.0", "v1.0.0", commit))
        self.assertEqual(pin["manifest_sha256"], h((self.ose / "upstream/platform/MANIFEST.json").read_bytes()))
        self.assertEqual(vendor.check(self.ose), [])

    def test_local_edit_or_missing_file_or_tampered_manifest_fails_the_check(self):
        self.release("1.0.0", {"scripts/a.sh": b"echo a\n", "docs/x.md": b"x\n"})
        self.imp("v1.0.0", "--adopt-existing")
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
        self.imp("v1.0.0", "--adopt-existing")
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
        self.assertEqual(self.imp("v1.0.0", "--adopt-existing"), 1)
        self.assertFalse((self.ose / "scripts/a.sh").exists())

    def test_manifest_with_an_escaping_path_is_refused(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n"})
        m = json.loads((self.rel / "MANIFEST.json").read_text())
        m["files"].append({"path": "../outside.txt", "sha256": h(b"x")})
        (self.rel / "MANIFEST.json").write_text(json.dumps(m))
        self.git("commit", "-q", "-am", "escape")
        self.git("tag", "-f", "v1.0.0")
        self.assertEqual(self.imp("v1.0.0", "--adopt-existing"), 1)
        self.assertFalse((self.tmp / "outside.txt").exists())

    def test_tag_and_manifest_version_must_agree(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n"})
        self.git("tag", "v2.0.0")
        self.assertEqual(self.imp("v2.0.0", "--adopt-existing"), 1)

    # --- R16 regressions: every refusal leaves OSE byte-for-byte unchanged

    def snapshot(self):
        return {str(f.relative_to(self.ose)): f.read_bytes() for f in sorted(self.ose.rglob("*")) if f.is_file()}

    def base(self):
        self.release("1.0.0", {"scripts/a.sh": b"a\n", "scripts/drop.sh": b"drop\n"})
        self.assertEqual(self.imp("v1.0.0", "--adopt-existing"), 0)
        return self.snapshot()

    def refused(self, before, *args):
        self.assertEqual(self.imp(*args), 1)
        self.assertEqual(self.snapshot(), before)

    def retag(self, version):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        self.git("tag", "-f", "v" + version)

    def edit_manifest(self, fn):
        m = json.loads((self.rel / "MANIFEST.json").read_text())
        fn(m)
        (self.rel / "MANIFEST.json").write_text(json.dumps(m))

    def test_R16_1_manifest_missing_a_tracked_file_is_refused(self):
        before = self.base()
        self.release("1.1.0", {"scripts/a.sh": b"a2\n", "scripts/drop.sh": b"drop\n"})
        self.edit_manifest(lambda m: m.update(files=[f for f in m["files"] if f["path"] != "scripts/drop.sh"]))
        self.retag("1.1.0")                                     # drop.sh is still tracked
        self.refused(before, "v1.1.0")
        self.assertTrue((self.ose / "scripts/drop.sh").is_file())

    def test_R16_1_version_file_must_agree_with_tag_and_manifest(self):
        before = self.base()
        self.release("1.1.0", {"scripts/a.sh": b"a2\n", "scripts/drop.sh": b"drop\n"})
        (self.rel / "VERSION").write_bytes(b"2.0.0\n")

        def fix(m):                                             # internally hash-consistent
            for f in m["files"]:
                if f["path"] == "VERSION":
                    f["sha256"] = h(b"2.0.0\n")
        self.edit_manifest(fix)
        self.retag("1.1.0")
        self.refused(before, "v1.1.0")

    def test_R16_1_path_listed_twice_is_refused(self):
        before = self.base()
        self.release("1.1.0", {"scripts/a.sh": b"a2\n", "scripts/drop.sh": b"drop\n"})
        self.edit_manifest(lambda m: m["files"].append(dict(m["files"][0])))
        self.retag("1.1.0")
        self.refused(before, "v1.1.0")

    def link_dir(self, link, target):
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        else:
            os.symlink(target, link, target_is_directory=True)

        def unlink():
            if os.path.lexists(link):
                os.rmdir(link) if sys.platform == "win32" else os.unlink(link)
        self.addCleanup(unlink)

    def test_R16_2_junction_or_symlink_out_of_ose_is_refused(self):
        self.base()
        outside = self.tmp / "outside"
        self.link_dir(self.ose / "docs", outside)
        before = self.snapshot()
        self.release("1.1.0", {"scripts/a.sh": b"a\n", "scripts/drop.sh": b"drop\n", "docs/new.md": b"n\n"})
        self.refused(before, "v1.1.0")
        self.assertEqual(list(outside.iterdir()), [])
        # a vendored file reached through the link does not satisfy the check either
        (outside / "x.md").write_bytes(b"x\n")
        m = json.loads((self.ose / "upstream/platform/MANIFEST.json").read_text())
        m["files"].append({"path": "docs/x.md", "sha256": h(b"x\n")})
        raw = (json.dumps(m) + "\n").encode()
        (self.ose / "upstream/platform/MANIFEST.json").write_bytes(raw)
        lock = json.loads((self.ose / "ose.lock.json").read_text())
        lock["components"][0]["manifest_sha256"] = h(raw)
        (self.ose / "ose.lock.json").write_text(json.dumps(lock))
        errs = vendor.check(self.ose)
        self.assertTrue(any("docs/x.md" in e and "link or junction" in e for e in errs), errs)

    def test_R16_2_existing_file_where_a_directory_is_needed_is_refused(self):
        self.base()
        (self.ose / "docs").write_bytes(b"OSE-owned file\n")
        before = self.snapshot()
        self.release("1.1.0", {"aaa.sh": b"first in sort order\n", "scripts/a.sh": b"a2\n",
                               "scripts/drop.sh": b"drop\n", "docs/new.md": b"n\n"})
        self.refused(before, "v1.1.0")
        self.assertFalse((self.ose / "aaa.sh").exists())

    def test_R16_3_tampered_kept_manifest_cannot_delete_an_ose_file(self):
        self.base()
        native = self.ose / "src" / "ose-native.c"
        native.parent.mkdir()
        native.write_bytes(b"int main(void) { return 0; }\n")
        mp = self.ose / "upstream/platform/MANIFEST.json"
        m = json.loads(mp.read_text())
        m["files"].append({"path": "src/ose-native.c", "sha256": h(native.read_bytes())})
        mp.write_text(json.dumps(m))
        before = self.snapshot()
        self.refused(before, "v1.0.0")
        self.refused(before, "v1.0.0", "--adopt-existing")      # adoption does not bypass it
        self.assertTrue(native.is_file())

    def test_R16_3_missing_kept_manifest_needs_the_cut_over_flag(self):
        self.base()
        (self.ose / "upstream/platform/MANIFEST.json").unlink()
        self.refused(self.snapshot(), "v1.0.0")

    # --- R16-2 (staging), R16-5 (completion metadata last)

    def test_R16_2_existing_stage_names_and_hard_links_are_never_written(self):
        self.base()
        squatter = self.ose / "scripts" / ".a.sh.vendor-tmp"           # the old predictable name
        squatter.write_bytes(b"OSE-owned\n")
        outside = self.tmp / "outside.txt"
        outside.write_bytes(b"outside\n")
        os.link(outside, self.ose / "scripts" / ".drop.sh.vendor-tmp")
        self.release("1.1.0", {"scripts/a.sh": b"a2\n", "scripts/drop.sh": b"drop2\n"})
        self.assertEqual(self.imp("v1.1.0"), 0)
        self.assertEqual(squatter.read_bytes(), b"OSE-owned\n")
        self.assertEqual(outside.read_bytes(), b"outside\n")
        self.assertEqual((self.ose / "scripts" / ".drop.sh.vendor-tmp").read_bytes(), b"outside\n")
        self.assertEqual(vendor.check(self.ose), [])
        leftovers = [f.name for f in self.ose.rglob("*") if f.name.endswith(".vendor-tmp")]
        self.assertEqual(sorted(leftovers), [".a.sh.vendor-tmp", ".drop.sh.vendor-tmp"])

    def test_R16_2_failed_staging_changes_nothing(self):
        self.base()
        (self.ose / "scripts" / ".a.sh.vendor-tmp").write_bytes(b"OSE-owned\n")
        before = self.snapshot()
        self.release("1.1.0", {"scripts/a.sh": b"a2\n", "scripts/drop.sh": b"drop\n", "new/dir/n.sh": b"n\n"})
        real, calls = vendor.stage, []

        def flaky(dest, data):
            calls.append(dest)
            if len(calls) == 2:
                raise OSError("disk full (simulated)")
            return real(dest, data)
        with mock.patch.object(vendor, "stage", flaky):
            self.refused(before, "v1.1.0")
        self.assertFalse((self.ose / "new").exists())                   # created directories removed

    def assert_incomplete(self, old_pin):
        self.assertEqual(json.loads((self.ose / "ose.lock.json").read_text())["components"][0], old_pin)
        self.assertIn('"version": "1.0.0"', (self.ose / "upstream/platform/MANIFEST.json").read_text())
        self.assertTrue((self.ose / "scripts/drop.sh").is_file())        # the obsolete file remains
        self.assertNotEqual(vendor.check(self.ose), [])                  # and the check says so
        self.assertEqual([f for f in self.ose.rglob("*.vendor-tmp")], [])

    def test_R16_5_failed_removal_keeps_the_old_pin_and_fails_the_check(self):
        self.base()
        old_pin = json.loads((self.ose / "ose.lock.json").read_text())["components"][0]
        self.release("1.1.0", {"scripts/a.sh": b"a2\n"})                # drops scripts/drop.sh

        def denied(path):
            raise PermissionError(f"in use (simulated): {path}")
        with mock.patch.object(vendor, "remove", denied):
            self.assertEqual(self.imp("v1.1.0"), 1)
        self.assert_incomplete(old_pin)
        self.assertEqual(self.imp("v1.1.0"), 0)                         # repeating completes it
        self.assertFalse((self.ose / "scripts/drop.sh").exists())
        self.assertEqual(vendor.check(self.ose), [])

    @unittest.skipUnless(sys.platform == "win32", "open files block deletion only on Windows")
    def test_R16_5_real_open_file_on_windows(self):
        self.base()
        old_pin = json.loads((self.ose / "ose.lock.json").read_text())["components"][0]
        self.release("1.1.0", {"scripts/a.sh": b"a2\n"})
        with open(self.ose / "scripts/drop.sh", "rb"):
            self.assertEqual(self.imp("v1.1.0"), 1)
            self.assert_incomplete(old_pin)

    # --- R16-4: older supported Pythons (3.9+) keep the check and its junction protection

    def older_pythons(self):
        found = []
        for minor in (9, 10, 11):
            for cmd in (["py", f"-3.{minor}"], [f"python3.{minor}"]):
                exe = shutil.which(cmd[0])
                if exe and subprocess.run([exe, *cmd[1:], "-c", "0"], capture_output=True).returncode == 0:
                    found.append([exe, *cmd[1:]])
                    break
        return found

    def test_R16_4_check_and_link_detection_on_older_python(self):
        pys = self.older_pythons()
        if not pys:
            self.skipTest("no Python 3.9-3.11 on this host")
        target = self.tmp / "target"
        self.link_dir(self.tmp / "link", target)
        probe = ("import importlib.util, sys; from pathlib import Path; "
                 "s = importlib.util.spec_from_file_location('v', sys.argv[1]); v = importlib.util.module_from_spec(s); "
                 "s.loader.exec_module(v); print(v.is_link(Path(sys.argv[2])), v.is_link(Path(sys.argv[3])), "
                 "v.check(Path(sys.argv[4])))")
        for py in pys:
            out = subprocess.run([*py, "-I", "-c", probe, str(ROOT / "scripts/platform/vendor.py"),
                                  str(self.tmp / "link"), str(target), str(ROOT)], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, (py, out.stderr))
            self.assertEqual(out.stdout.strip(), "True False []", py)
            rc = subprocess.run([*py, "-I", str(ROOT / "scripts/check_repo.py")], capture_output=True, text=True)
            self.assertEqual(rc.returncode, 0, (py, rc.stdout, rc.stderr))

    def test_real_repo_vendoring_matches_its_pin(self):
        self.assertEqual(vendor.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
