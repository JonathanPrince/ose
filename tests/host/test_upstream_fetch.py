"""OSE-211: scripts/upstream/fetch.py (ADR-0004 cache route), offline.

Each case builds a fake asset and a fake lock in a temporary directory and
runs the script with --asset, so nothing is downloaded.
"""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FETCH = ROOT / "scripts" / "upstream" / "fetch.py"
GETOPT = b"int getopt(void) { return -1; }\n"
COPY = b"MIT licence text\n"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Fetch(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.cache = self.t / "cache"
        self.asset = self.t / "x-1.0.tar.gz"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.t)

    def tar(self, members):
        """members: list of (name, bytes) or (name, ('sym', target))."""
        with tarfile.open(self.asset, "w:gz") as t:
            for name, data in members:
                ti = tarfile.TarInfo(name)
                if isinstance(data, tuple):
                    ti.type = tarfile.SYMTYPE
                    ti.linkname = data[1]
                    t.addfile(ti)
                else:
                    ti.size = len(data)
                    t.addfile(ti, io.BytesIO(data))

    def lock(self, asset_sha=None, getopt_sha=None):
        c = {"name": "x", "version": "1.0", "archive_root": "x-1.0",
             "artifacts": [{"url": "https://example.invalid/x-1.0.tar.gz",
                            "sha256": asset_sha or hashlib.sha256(self.asset.read_bytes()).hexdigest()}],
             "files": [{"path": "src/misc/getopt.c", "sha256": getopt_sha or sha(GETOPT)},
                       {"path": "COPYRIGHT", "sha256": sha(COPY)}]}
        p = self.t / "lock.json"
        p.write_text(json.dumps({"schema_version": 1, "components": [c]}), encoding="utf-8")
        return p

    def run_fetch(self, lock, *extra):
        return subprocess.run([sys.executable, "-I", str(FETCH), "--lock", str(lock),
                               "--cache", str(self.cache), *extra, "x"],
                              capture_output=True, text=True, timeout=60)

    def good(self, extra=()):
        self.tar([("x-1.0/src/misc/getopt.c", GETOPT), ("x-1.0/COPYRIGHT", COPY),
                  ("x-1.0/src/other.c", b"not wanted\n"), *extra])

    def test_accepted_asset_extracts_only_named_files(self):
        self.good()
        lock = self.lock()
        r = self.run_fetch(lock, "--asset", str(self.asset))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = self.cache / "x" / "1.0"
        self.assertEqual((out / "src/misc/getopt.c").read_bytes(), GETOPT)
        self.assertEqual((out / "COPYRIGHT").read_bytes(), COPY)
        got = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
        self.assertEqual(got, ["COPYRIGHT", "src/misc/getopt.c"])
        v = self.run_fetch(lock, "--verify")
        self.assertEqual(v.returncode, 0, v.stderr)
        self.assertEqual(v.stdout.strip(), out.as_posix())

    def test_asset_hash_mismatch_refused(self):
        self.good()
        r = self.run_fetch(self.lock(asset_sha="0" * 64), "--asset", str(self.asset))
        self.assertEqual(r.returncode, 1)
        self.assertIn("asset sha256", r.stderr)
        self.assertFalse((self.cache / "x" / "1.0").exists())

    def test_file_hash_mismatch_refused(self):
        self.good()
        r = self.run_fetch(self.lock(getopt_sha="1" * 64), "--asset", str(self.asset))
        self.assertEqual(r.returncode, 1)
        self.assertIn("src/misc/getopt.c sha256", r.stderr)
        self.assertFalse((self.cache / "x" / "1.0").exists())

    def test_symlink_member_refused(self):
        self.tar([("x-1.0/src/misc/getopt.c", ("sym", "/etc/passwd")), ("x-1.0/COPYRIGHT", COPY)])
        r = self.run_fetch(self.lock(), "--asset", str(self.asset))
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a regular file", r.stderr)

    def test_dotdot_path_in_lock_refused(self):
        self.good()
        lock = self.lock()
        d = json.loads(lock.read_text(encoding="utf-8"))
        d["components"][0]["files"][0]["path"] = "../../escape.c"
        lock.write_text(json.dumps(d), encoding="utf-8")
        r = self.run_fetch(lock, "--asset", str(self.asset))
        self.assertEqual(r.returncode, 1)
        self.assertIn("unsafe path", r.stderr)
        self.assertFalse((self.t / "escape.c").exists())

    def test_dotdot_member_is_never_extracted(self):
        # a '..' member is not a listed name, so it is ignored, never written
        self.good(extra=[("x-1.0/../../evil.c", b"evil\n")])
        r = self.run_fetch(self.lock(), "--asset", str(self.asset))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(any(p.name == "evil.c" for p in self.t.rglob("*")))

    def test_duplicate_member_refused(self):
        self.good(extra=[("x-1.0/src/misc/getopt.c", GETOPT)])
        r = self.run_fetch(self.lock(), "--asset", str(self.asset))
        self.assertEqual(r.returncode, 1)
        self.assertIn("appears twice", r.stderr)

    def test_missing_member_refused(self):
        self.tar([("x-1.0/COPYRIGHT", COPY)])
        r = self.run_fetch(self.lock(), "--asset", str(self.asset))
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not in the asset", r.stderr)

    def test_verify_detects_changed_cache_file(self):
        self.good()
        lock = self.lock()
        self.assertEqual(self.run_fetch(lock, "--asset", str(self.asset)).returncode, 0)
        p = self.cache / "x" / "1.0" / "src/misc/getopt.c"
        p.write_bytes(GETOPT + b"/* edited */\n")
        v = self.run_fetch(lock, "--verify")
        self.assertEqual(v.returncode, 1)
        self.assertIn("differs from the lock", v.stderr)
        p.unlink()
        v = self.run_fetch(lock, "--verify")
        self.assertEqual(v.returncode, 1)
        self.assertIn("is missing", v.stderr)

    def test_real_lock_entry_is_well_formed(self):
        d = json.loads((ROOT / "ose.lock.json").read_text(encoding="utf-8"))
        c = next(c for c in d["components"] if c["name"] == "musl")
        self.assertEqual(c["commit"], "0784374d561435f7c787a555aeab8ede699ed298")
        self.assertEqual(c["archive_root"], "musl-1.2.5")
        self.assertEqual([f["path"] for f in c["files"]], ["src/misc/getopt.c", "COPYRIGHT"])
        lic = (ROOT / "upstream" / "musl" / "COPYRIGHT").read_bytes()
        self.assertEqual(sha(lic), c["files"][1]["sha256"], "upstream/musl/COPYRIGHT must equal the pinned blob")


if __name__ == "__main__":
    unittest.main()
