"""OSE-014 host tests for MVP patch P-02 (upstream/mvp/patches/0001-*.patch,
ADR-0007): `MVP UPDATE` skips `git pull` when MVP.ini says `git_pull = no`, and
behaves exactly as upstream otherwise.

  T-MVP-001  the patch applies to MVP at the pin and stays small
  T-MVP-002  patched + git_pull = no: UPDATE runs without any git call
  T-MVP-003  patched, no git_pull key: UPDATE still runs git pull (upstream default)
  T-MVP-004  unpatched + git_pull = no: git pull runs (the patch is what stops it)
The MVP script runs in-process at the pin (runpy) with subprocess stubbed, so no
real git, network or guest is used. Skipped without the MVP cache (make fetch).
"""
import configparser
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "upstream" / "mvp" / "patches" / "0001-offline-update-without-git-pull.patch"
CACHE = ROOT / "artifacts" / "cache" / "src" / "MVP"   # scripts/host/test-sources.sh
LOCK = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))
PIN = next(c["commit"] for c in LOCK["components"] if c["name"] == "mvp")


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


@unittest.skipUnless((CACHE / ".git").exists() and shutil.which("git"), "needs git and the pinned MVP clone: sh scripts/host/test-sources.sh")
class MvpPatch(unittest.TestCase):
    def tree(self, patched: bool):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        t = d / "MVP"
        self.assertEqual(git("-c", "core.autocrlf=false", "clone", "-q", "--no-checkout", str(CACHE), str(t)).returncode, 0)
        git("config", "core.autocrlf", "false", cwd=t)
        self.assertEqual(git("checkout", "-q", "--detach", PIN, cwd=t).returncode, 0)
        if patched:
            r = git("apply", str(PATCH), cwd=t)
            self.assertEqual(r.returncode, 0, r.stderr)
        return t

    def run_update(self, t: Path, git_pull=None):
        cfg = configparser.ConfigParser()
        cfg.read(t / "MVP.ini")
        cfg["DEFAULT"]["password"] = "TESTPW1"
        if git_pull is not None:
            cfg["DEFAULT"]["git_pull"] = git_pull
        with (t / "MVP.ini").open("w", encoding="utf-8") as f:
            cfg.write(f)
        calls = []

        def fake_check_output(args, *a, **k):
            calls.append(("check_output", list(args)))
            return b"/usr/bin/git\n"

        def fake_call(args, *a, **k):
            calls.append(("call", list(args)))
            return 0
        out = io.StringIO()
        cwd = os.getcwd()
        argv = ["MVP", "UPDATE", "--print-only"]
        try:
            with mock.patch.object(subprocess, "check_output", fake_check_output), \
                    mock.patch.object(subprocess, "call", fake_call), \
                    mock.patch.object(sys, "argv", [str(t / "MVP"), *argv[1:]]), \
                    contextlib.redirect_stdout(out):
                runpy.run_path(str(t / "MVP"), run_name="__main__")
        finally:
            os.chdir(cwd)
        return calls, out.getvalue()

    def test_T_MVP_001_patch_applies_at_the_pin_and_is_small(self):
        t = self.tree(patched=False)
        r = git("apply", "--check", str(PATCH), cwd=t)
        self.assertEqual(r.returncode, 0, r.stderr)
        changed = [l for l in PATCH.read_text(encoding="utf-8").splitlines()
                   if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        self.assertLessEqual(len(changed), 12, changed)
        self.assertNotIn("\r", PATCH.read_bytes().decode("utf-8"))

    def test_T_MVP_002_offline_update_makes_no_git_call(self):
        calls, out = self.run_update(self.tree(patched=True), git_pull="no")
        self.assertEqual(calls, [], out)
        self.assertIn("git pull skipped", out)
        self.assertIn("./ ADD NAME=CACHE", out)           # the catalogue job is still produced

    def test_T_MVP_003_default_still_pulls(self):
        calls, out = self.run_update(self.tree(patched=True))
        self.assertTrue(any(kind == "call" and "pull" in args for kind, args in calls), (calls, out[:200]))

    def test_T_MVP_004_unpatched_pulls_even_with_the_option(self):
        calls, out = self.run_update(self.tree(patched=False), git_pull="no")
        self.assertTrue(any(kind == "call" and "pull" in args for kind, args in calls), (calls, out[:200]))


if __name__ == "__main__":
    unittest.main()
