"""Regression tests for the OSE-003 review findings R03-1..R03-5 (2026-11-27).

Every test runs on the host with fakes: no Docker, no guest, no network.
  R03-1  sysgen-in-container.sh refuses a resumed tree that is not SYSGEN_COMMIT + P-01
  R03-2  doctor.sh fails when the in-container checks cannot run or do not finish
  R03-3  mvs-smoke.py requires the ordered shutdown messages after the shutdown request
  R03-4  mvs-smoke.py ignores handshake files from earlier runs
  R03-5  upstream/debian/packages.lock.json is valid and debpins.py checks hashes before install
  R14-6  each sysgen-in-container.sh invocation has its own evidence directory and refuses a used one
  R14-7  Sysgen evidence is redacted (real DEBUG record formats) before it is hashed
  R14-8  run evidence is verified as a complete seal before any copy reaches the host
The shell tests need bash and git; they are skipped (not passed) when bash is missing.
"""
import contextlib
import hashlib
import io
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def find_bash():
    if os.environ.get("OSE_BASH"):
        return os.environ["OSE_BASH"]
    b = shutil.which("bash")
    if b and "system32" not in b.lower():          # not the WSL launcher on Windows
        return b
    for c in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
        if Path(c).exists():
            return c
    return None


BASH = find_bash()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def posix(p: Path) -> str:
    return str(p).replace("\\", "/")


# --- R03-3 and R03-4: mvs-smoke.py ---------------------------------------------
SHUTDOWN = ["$HASP099 ALL AVAILABLE FUNCTIONS COMPLETE",
            "IEF196I $HASP085 JES2 TERMINATION COMPLETE",
            "IEE334I HALT     EOD SUCCESSFUL"]


class FakeClock:
    def __init__(self, on_sleep=None):
        self.now, self.sleeps, self.on_sleep = 0.0, 0, on_sleep

    def time(self):
        self.now += 0.01
        return self.now

    def sleep(self, n):
        self.sleeps += 1
        self.now += n
        if self.on_sleep:
            self.on_sleep(self.sleeps)

    def strftime(self, *a):
        return "00:00:00"


def fake_herc(console_before=(), on_stop=(), exited_early=False, rc=0):
    class FakeHerc:
        def __init__(self, *a):
            self.console = list(console_before)
            self.quit_fallback = False
            self.stop_mark = None
            self.exited_early = False

        def wait(self, pattern, timeout):
            return "simulated IPL message"

        def send(self, cmd):
            pass

        def _poll(self):
            return []

        def stop(self):
            self.stop_mark = len(self.console)
            self.exited_early = exited_early
            if not exited_early:
                self.console += list(on_stop)
            return rc
    return FakeHerc


class MvsSmoke(unittest.TestCase):
    def setUp(self):
        self.mod = load_module("mvs_smoke_under_test", ROOT / "scripts" / "lib" / "mvs-smoke.py")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_main(self, herc, *extra, clock=None):
        self.mod.Herc = herc
        if clock:
            self.mod.time = clock
        argv = sys.argv
        sys.argv = ["mvs-smoke.py", "--mvsce", str(self.tmp), "--evidence", str(self.tmp), "--tag", "t", *extra]
        try:
            self.mod.main()
        except SystemExit as e:
            return e.code
        finally:
            sys.argv = argv
        return None

    # R03-3
    def test_exit_zero_without_shutdown_messages_fails(self):
        self.assertEqual(self.run_main(fake_herc(on_stop=[])), 1)
        self.assertIn("shutdown_missing: ['$HASP099', '$HASP085', 'IEE334I']",
                      (self.tmp / "t-result.txt").read_text())

    def test_premature_exit_fails_even_with_messages(self):
        self.assertEqual(self.run_main(fake_herc(console_before=SHUTDOWN, exited_early=True)), 1)

    def test_messages_from_before_the_request_do_not_count(self):
        self.assertEqual(self.run_main(fake_herc(console_before=SHUTDOWN, on_stop=[])), 1)

    def test_out_of_order_fails(self):
        self.assertEqual(self.run_main(fake_herc(on_stop=list(reversed(SHUTDOWN)))), 1)

    def test_partial_shutdown_fails(self):
        self.assertEqual(self.run_main(fake_herc(on_stop=SHUTDOWN[:2])), 1)

    def test_nonzero_rc_fails(self):
        self.assertEqual(self.run_main(fake_herc(on_stop=SHUTDOWN, rc=1)), 1)

    def test_clean_shutdown_passes(self):
        self.assertEqual(self.run_main(fake_herc(on_stop=["noise", *SHUTDOWN])), 0)

    # R03-4
    def plant_stale(self):
        for n in ("t-ready", "t-tso-done", "t-OLD-ready", "t-OLD-tso-done"):
            (self.tmp / n).write_text("previous run\n")

    def test_stale_done_marker_is_not_trusted(self):
        self.plant_stale()
        clock = FakeClock()
        rc = self.run_main(fake_herc(on_stop=SHUTDOWN), "--hold-for-tso", "300", "--run-id", "NEW", clock=clock)
        self.assertGreater(clock.sleeps, 0, "the driver did not wait for this run's TSO smoke")
        self.assertEqual(rc, 1, "no TSO completion for this run must fail")
        self.assertFalse(any((self.tmp / n).exists() for n in ("t-tso-done", "t-OLD-tso-done", "t-OLD-ready")))

    def test_delayed_worker_for_this_run_is_waited_for(self):
        self.plant_stale()
        done = self.tmp / "t-NEW-tso-done"
        clock = FakeClock(on_sleep=lambda n: n == 20 and done.write_text("done\n"))
        rc = self.run_main(fake_herc(on_stop=SHUTDOWN), "--hold-for-tso", "300", "--run-id", "NEW", clock=clock)
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(clock.sleeps, 20)
        self.assertEqual((self.tmp / "t-NEW-ready").read_text(), "NEW\n")

    def test_hold_requires_run_id(self):
        self.assertEqual(self.run_main(fake_herc(on_stop=SHUTDOWN), "--hold-for-tso", "300"), 2)


# --- R03-2: doctor.sh -----------------------------------------------------------
FAKE_DOCKER = r"""#!/bin/sh
case "$1" in
  info) exit 0 ;;
  version) echo 27.0.0; exit 0 ;;
  image) exit 0 ;;
  run)
    case "$*" in
      *WANT_VER*) # the in-container checks
        case "$FAKE_MODE" in
          start-fails) echo "docker: Error response from daemon: simulated runtime error" >&2; exit 125 ;;
          dies-midway) echo "ok    OS Debian"; exit 0 ;;
          ok) echo "ok    OS Debian"; echo "doctor-container-checks-complete"; exit 0 ;;
        esac ;;
      *) exit 0 ;;   # the package-pin check
    esac ;;
esac
exit 0
"""


@unittest.skipUnless(BASH, "bash not found (set OSE_BASH)")
class Doctor(unittest.TestCase):
    def run_doctor(self, mode):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        d = tmp / "docker"
        d.write_text(FAKE_DOCKER, newline="\n")
        d.chmod(d.stat().st_mode | stat.S_IEXEC)
        env = dict(os.environ, FAKE_MODE=mode, MIN_FREE_GB="0", PYTHON=posix(Path(sys.executable)))
        cmd = f'PATH="$(cygpath -u "{posix(tmp)}" 2>/dev/null || echo "{posix(tmp)}"):$PATH" sh "{posix(ROOT)}/scripts/doctor.sh"'
        p = subprocess.run([BASH, "-c", cmd], env=env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def test_container_start_failure_fails(self):
        rc, out = self.run_doctor("start-fails")
        self.assertEqual(rc, 1, out)
        self.assertIn("docker run exited 125", out)

    def test_container_dying_midway_fails(self):
        rc, out = self.run_doctor("dies-midway")
        self.assertEqual(rc, 1, out)
        self.assertIn("did not complete", out)

    def test_complete_checks_pass(self):
        rc, out = self.run_doctor("ok")
        self.assertEqual(rc, 0, out)


# --- R03-1: sysgen-in-container.sh ------------------------------------------------
class SysgenTree:
    """A fake sysgen checkout at a pin, with P-01 applied, for sysgen-in-container.sh."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "sysgen"
        self.repo.mkdir()
        g = self.git
        g("init", "-q")
        g("config", "user.email", "t@example.invalid")
        g("config", "user.name", "t")
        g("config", "core.autocrlf", "false")
        (self.repo / "mvslovers.conf").write_text("[mvp]\ncommit = main\n", newline="\n")
        (self.repo / "sysgen.py").write_text("#!/bin/sh\ntouch \"$(dirname \"$0\")/RAN\"\n", newline="\n")
        g("add", "-A")
        g("commit", "-qm", "pin")
        self.pin = g("rev-parse", "HEAD").strip()
        (self.repo / "mvslovers.conf").write_text("[mvp]\ncommit = 4c004a59\n", newline="\n")
        self.patch = self.tmp / "p01.patch"
        self.patch.write_text(g("diff"), newline="\n")
        # the state a real step 1 leaves: pin checked out, P-01 applied, untracked build products
        (self.repo / "temp").mkdir()
        (self.repo / "temp" / "product.bin").write_text("x")

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.repo), *a], check=True, capture_output=True,
                              text=True).stdout

    def run_wrapper(self, ev=None, **extra):
        ev = ev or self.tmp / "evidence"
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        env = dict(os.environ, HOME=posix(home), SYSGEN_DIR=posix(self.repo), EVIDENCE_DIR=posix(ev),
                   P01=posix(self.patch), SYSGEN_COMMIT=self.pin, RAKF_COMMIT="0" * 40, MVP_COMMIT="0" * 40,
                   ATTEMPTS="1", GIT_CONFIG_NOSYSTEM="1", OSE_ROOT=posix(ROOT), PYTHON=posix(Path(sys.executable)),
                   WITHHELD_DIR=posix(self.tmp / "withheld"))
        env.update(extra)
        if "EVIDENCE_ROOT" in extra:
            del env["EVIDENCE_DIR"]
        p = subprocess.run([BASH, posix(ROOT / "scripts" / "lib" / "sysgen-in-container.sh")],
                           env=env, capture_output=True, text=True)
        log = (ev / "wrapper.log").read_text() if (ev / "wrapper.log").exists() else ""
        return p.returncode, log + p.stdout + p.stderr


@unittest.skipUnless(BASH and shutil.which("git"), "bash or git not found")
class ResumeAdmission(SysgenTree, unittest.TestCase):
    """A resumed volume tree is admitted only if it is exactly SYSGEN_COMMIT + P-01."""

    def assert_refused(self, why):
        rc, out = self.run_wrapper()
        self.assertEqual(rc, 10, out)
        self.assertIn("step 1b FAILED", out)
        self.assertIn(why, out)
        self.assertNotIn("step 3:", out, "validation must stop before step 3")
        self.assertFalse((self.repo / "RAN").exists(), "sysgen.py must not run")

    def test_pin_plus_patch_is_admitted(self):
        rc, out = self.run_wrapper()
        self.assertIn("step 1b ok", out)
        # step 3 then fails here because the real pin checker (/ose/...) is absent; sysgen never runs
        self.assertFalse((self.repo / "RAN").exists())

    def test_wrong_head_is_refused(self):
        self.git("stash", "-q")
        (self.repo / "other").write_text("y")
        self.git("add", "other")
        self.git("commit", "-qm", "not the pin")
        self.git("stash", "pop", "-q")
        self.assert_refused("is not the pin")

    def test_missing_patch_is_refused(self):
        self.git("checkout", "-q", "--", "mvslovers.conf")
        self.assert_refused("are not")

    def test_changed_tracked_file_is_refused(self):
        with (self.repo / "sysgen.py").open("a", newline="\n") as f:
            f.write("echo tampered\n")
        self.assert_refused("sysgen.py")

    def test_deleted_tracked_file_is_refused(self):
        (self.repo / "sysgen.py").unlink()
        self.assert_refused("sysgen.py")

    # R03-1 round 2: a patch that cannot be applied must refuse the tree, not
    # silently compare against the unpatched pin (which an unpatched tree matches).
    def unpatch(self):
        self.git("checkout", "-q", "--", "mvslovers.conf")

    def test_missing_patch_file_refuses_unpatched_tree(self):
        self.unpatch()
        self.patch.unlink()
        self.assert_refused("missing, unreadable or empty")

    def test_missing_patch_file_refuses_patched_tree(self):
        self.patch.unlink()
        self.assert_refused("missing, unreadable or empty")

    def test_empty_patch_file_refuses_unpatched_tree(self):
        self.unpatch()
        self.patch.write_text("")
        self.assert_refused("missing, unreadable or empty")

    def test_invalid_patch_refuses_unpatched_tree(self):
        self.unpatch()
        self.patch.write_text("this is not a patch\n", newline="\n")
        self.assert_refused("does not apply")

    def test_non_applying_patch_refuses_unpatched_tree(self):
        self.unpatch()
        self.patch.write_text(self.patch.read_text().replace("-commit = main", "-commit = other"), newline="\n")
        self.assert_refused("does not apply")

    def test_git_failure_refuses(self):
        # break the object store so git read-tree/add fail inside the verifier
        (self.repo / ".git" / "objects").rename(self.tmp / "objects-moved")   # rmtree fails on Windows (read-only objects)
        (self.repo / ".git" / "objects").mkdir()
        rc, out = self.run_wrapper()
        self.assertEqual(rc, 10, out)
        self.assertIn("step 1b FAILED", out)
        self.assertFalse((self.repo / "RAN").exists())


# Synthetic values only: the real formats of the two Sysgen DEBUG records (sysgen.py
# __init__ and add_users), as the OSE-014 cold review found them in exported logs.
FAKE_SYSGEN_LOG = """07:59:48 659 root :: DEBUG :: __init__ :: Version set to ose-003
07:59:48 659 root :: DEBUG :: __init__ :: Password set to ADMPW9X
07:59:48 659 root :: DEBUG :: __init__ :: users files set to /work/sysgen/users.conf
08:52:41 342 root :: DEBUG :: print :: Adding user MVSCE01
08:52:41 342 root :: DEBUG :: add_users :: Adding user: MVSCE01 FAKEPW01 IKJACCNT OPER   ACCT   JCL NOMOUNT ADMIN
08:52:44 926 root :: DEBUG :: add_users :: Adding user: MVSCE02 FAKEPW02 IKJACCNT NOOPER NOACCT JCL NOMOUNT NOADMIN
08:52:45 001 root :: DEBUG :: submit :: //MVSCE02A JOB (1),'ADDUSER',USER=MVSCE01,PASSWORD={pw}
08:52:46 001 root :: DEBUG :: wait :: SYS1.PARMLIB ok; echo fakepw02 later
08:44:52 827 root :: DEBUG :: print :: Applying usermod (44/63) ZP60034: Resolve &SYSUID variable and supply USER= and PASSWORD= on JOB card
""".replace("{pw}", "FAKEPW01")   # built at run time: the export's own credential guard scans this file
FAKE_USERS = ("#IBMUSER SYS1 IKJACCNT OPER ACCT JCL MOUNT\nMVSCE01 FAKEPW01 IKJACCNT OPER ACCT JCL NOMOUNT ADMIN\n"
              "MVSCE02 FAKEPW02 IKJACCNT NOOPER NOACCT JCL NOMOUNT NOADMIN\nIBMUSER SYS1 IKJACCNT OPER ACCT JCL MOUNT\n")
SECRETS = ("ADMPW9X", "FAKEPW01", "FAKEPW02", "fakepw02")


class Redactor(unittest.TestCase):
    def setUp(self):
        self.mod = load_module("redact_under_test", ROOT / "scripts" / "lib" / "redact_evidence.py")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def quiet(self, argv):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.mod.main(argv)

    def test_R14_7_real_record_formats_and_known_values_are_removed(self):
        users = self.tmp / "users.conf"
        users.write_text(FAKE_USERS)
        ev = self.tmp / "ev"
        ev.mkdir()
        (ev / "sysgen-attempt-1.log").write_text(FAKE_SYSGEN_LOG)
        (ev / "other.out").write_text("FAKEPW02 appears alone\n")
        rc = self.quiet(["--users", str(users), "--report", str(self.tmp / "r.txt"), str(ev)])
        self.assertEqual(rc, 0)
        log = (ev / "sysgen-attempt-1.log").read_text()
        for v in SECRETS:
            self.assertNotIn(v, log)
            self.assertNotIn(v, (ev / "other.out").read_text())
            self.assertNotIn(v, (self.tmp / "r.txt").read_text())
        self.assertIn("Password set to <redacted>", log)
        self.assertIn("Adding user: MVSCE01 <redacted> IKJACCNT OPER", log)
        self.assertIn("Adding user: MVSCE02 <redacted> IKJACCNT NOOPER", log)
        self.assertIn("PASSWORD=<redacted>", log)
        self.assertIn("Adding user MVSCE01", log)         # user ids and other text stay
        self.assertIn("SYS1.PARMLIB ok", log)             # short values only by rules 1-3
        self.assertIn("supply USER= and PASSWORD= on JOB card", log)   # real usermod prose, no value
        self.assertEqual(log.count("\n"), FAKE_SYSGEN_LOG.count("\n"))

    def test_R14_7_value_found_by_a_rule_is_removed_from_every_file(self):
        ev = self.tmp / "ev"
        ev.mkdir()
        (ev / "a.log").write_text("x :: Password set to ADMPW9X\n")
        (ev / "b.out").write_text("echo ADMPW9X\n")
        self.assertEqual(self.quiet([str(ev)]), 0)
        self.assertNotIn("ADMPW9X", (ev / "b.out").read_text())

    def test_R14_7_round2_exit_codes_are_distinct(self):
        ev = self.tmp / "ev"
        ev.mkdir()
        (ev / "a.log").write_text("x :: Password set to ADMPW9X\n")
        # an uncleanable file (here: redaction disabled) is withheld with status 3, not 1
        orig = self.mod.redact_text
        self.mod.redact_text = lambda t, v: (t, 0, set())
        try:
            self.assertEqual(self.quiet(["--withheld", str(self.tmp / "w"), str(ev)]), 3)
        finally:
            self.mod.redact_text = orig
        self.assertTrue((self.tmp / "w" / "a.log").exists())
        # a real I/O exception exits 4 from the command line
        (ev / "b.log").write_text("x :: Password set to ADMPW9X\n")
        (ev / "b.log.redact-tmp").mkdir()
        p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "lib" / "redact_evidence.py"), str(ev)],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertNotIn("ADMPW9X", p.stdout + p.stderr)

    def test_R14_7_redaction_is_idempotent_and_keeps_clean_files(self):
        ev = self.tmp / "ev"
        ev.mkdir()
        (ev / "clean.txt").write_bytes(b"no secrets \xff\x00 here\n")
        (ev / "a.log").write_text(FAKE_SYSGEN_LOG)
        self.quiet([str(ev)])
        once = (ev / "a.log").read_bytes()
        self.quiet([str(ev)])
        self.assertEqual((ev / "a.log").read_bytes(), once)
        self.assertEqual((ev / "clean.txt").read_bytes(), b"no secrets \xff\x00 here\n")


@unittest.skipUnless(BASH and shutil.which("git"), "bash or git not found")
class SysgenRunEvidence(SysgenTree, unittest.TestCase):
    """R14-6/R14-7 through the real sysgen-in-container.sh, with a fake sysgen.py."""

    def setUp(self):
        super().setUp()
        (self.repo / "users.conf").write_text(FAKE_USERS)      # untracked, as in the real tree
        script = ("#!/bin/sh\ncat > sysgen.log <<'EOF'\n" + FAKE_SYSGEN_LOG + "EOF\n"
                  "echo step_05_usermods > .step\n"
                  # R14-7 round 2: a real write failure inside the redactor (the reviewer's reproduction)
                  "[ -z \"${FAKE_BLOCK_TMP:-}\" ] || mkdir -p \"$EVIDENCE_ROOT/$OSE_RUN_ID/sysgen-attempt-1.log.redact-tmp\"\n"
                  "exit ${FAKE_SYSGEN_RC:-0}\n")
        # the fake sysgen.py is tracked at the pin, so step 1b admits the tree
        self.git("stash", "-q")
        (self.repo / "sysgen.py").write_text(script, newline="\n")
        self.git("add", "sysgen.py")
        self.git("commit", "-qm", "pin with fake sysgen.py")
        self.pin = self.git("rev-parse", "HEAD").strip()
        self.git("stash", "pop", "-q")
        (self.repo / "sysgen.py").chmod(0o755)
        self.root = self.tmp / "runs"

    def run_id(self, rid, **extra):
        return self.run_wrapper(ev=self.root / rid, EVIDENCE_ROOT=posix(self.root), OSE_RUN_ID=rid,
                                PINS="true", **extra)

    def sums(self, d):
        # "<hash>  ./name" ("<hash> *./name" where sha256sum defaults to binary mode, e.g. Git for Windows)
        return {l.split()[1].lstrip("*"): l.split()[0] for l in (d / "SHA256SUMS").read_text().splitlines()}

    def hashes(self, d):
        return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in d.iterdir()}

    def test_R14_6_failed_then_resumed_runs_keep_separate_evidence(self):
        rc1, out1 = self.run_id("20261128T080000Z-1", FAKE_SYSGEN_RC="1")
        self.assertEqual(rc1, 20, out1)
        d1 = self.root / "20261128T080000Z-1"
        h1 = self.hashes(d1)
        rc2, out2 = self.run_id("20261128T090000Z-2")
        self.assertEqual(rc2, 0, out2)
        d2 = self.root / "20261128T090000Z-2"
        self.assertEqual(h1, self.hashes(d1), "the failed run's evidence changed")
        for d in (d1, d2):
            sums = self.sums(d)
            for f in ("./sysgen-attempt-1.log", "./sysgen-attempt-1.out", "./wrapper.log", "./redaction.txt"):
                self.assertIn(f, sums)
            for name, h in sums.items():
                self.assertEqual(hashlib.sha256((d / name).read_bytes()).hexdigest(), h, name)
        self.assertIn("step 3a FAILED", (d1 / "wrapper.log").read_text())
        self.assertIn("] done", (d2 / "wrapper.log").read_text())

    def test_R14_6_a_used_run_directory_is_refused(self):
        (self.root / "20261128T080000Z-1").mkdir(parents=True)
        (self.root / "20261128T080000Z-1" / "keep.txt").write_text("earlier")
        rc, out = self.run_id("20261128T080000Z-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("refusing to overwrite", out)
        self.assertEqual(os.listdir(self.root / "20261128T080000Z-1"), ["keep.txt"])
        self.assertFalse((self.repo / "sysgen.log").exists(), "sysgen ran")

    def test_R14_7_evidence_is_redacted_before_hashing_on_success_and_failure(self):
        for rid, rc_want, extra in (("20261128T080000Z-1", 20, {"FAKE_SYSGEN_RC": "1"}),
                                    ("20261128T090000Z-2", 0, {})):
            rc, out = self.run_id(rid, **extra)
            self.assertEqual(rc, rc_want, out)
            d = self.root / rid
            for f in d.iterdir():
                text = f.read_text(encoding="latin-1")
                for v in SECRETS:
                    self.assertNotIn(v, text, f"{f.name} in {rid}")
            self.assertIn("Password set to <redacted>", (d / "sysgen-attempt-1.log").read_text())
            for name, h in self.sums(d).items():      # the hashes are of the redacted files
                self.assertEqual(hashlib.sha256((d / name).read_bytes()).hexdigest(), h, name)
        # the raw upstream log stays in the guest's sysgen tree, never under evidence
        self.assertIn("FAKEPW01", (self.repo / "sysgen.log").read_text())

    def test_R14_7_refused_tree_evidence_is_sealed_too(self):
        with (self.repo / "sysgen.py").open("a", newline="\n") as f:
            f.write("echo tampered\n")
        rc, out = self.run_id("20261128T080000Z-1")
        self.assertEqual(rc, 10, out)
        self.assertIn("./wrapper.log", self.sums(self.root / "20261128T080000Z-1"))

    def assert_all_withheld(self, rid, rc, out):
        self.assertEqual(rc, 40, out)
        d = self.root / rid
        self.assertEqual(sorted(f.name for f in d.rglob("*")), ["SHA256SUMS", "WITHHELD.txt"], out)
        self.assertEqual([l.split()[1].lstrip("*") for l in (d / "SHA256SUMS").read_text().splitlines()],
                         ["./WITHHELD.txt"])
        for f in d.rglob("*"):
            for v in SECRETS:
                self.assertNotIn(v, f.read_text(encoding="latin-1"), f.name)
        self.assertTrue((self.tmp / "withheld" / "sysgen-attempt-1.log").exists())

    def test_R14_7_redactor_failure_withholds_everything(self):
        rc, out = self.run_id("20261128T080000Z-1", OSE_ROOT=posix(self.tmp / "no-ose"))
        self.assert_all_withheld("20261128T080000Z-1", rc, out)

    def test_R14_7_round2_redactor_io_exception_withholds_everything(self):
        """The real redactor cannot write its temporary file: nothing raw stays exportable."""
        rc, out = self.run_id("20261128T080000Z-1", FAKE_BLOCK_TMP="1")
        self.assertIn("redactor rc=4", out)
        self.assert_all_withheld("20261128T080000Z-1", rc, out)
        # the raw log is in the guest-only withheld directory, unchanged
        self.assertIn("FAKEPW01", (self.tmp / "withheld" / "sysgen-attempt-1.log").read_text())

    def test_R14_7_round2_every_nonzero_redactor_status_withholds_everything(self):
        stub = self.tmp / "stub-ose"
        (stub / "scripts" / "lib").mkdir(parents=True)
        for n, code in enumerate((1, 3, 4, 2)):
            (stub / "scripts" / "lib" / "redact_evidence.py").write_text(f"import sys\nsys.exit({code})\n")
            rid = f"20261128T08000{n}Z-1"
            shutil.rmtree(self.tmp / "withheld", ignore_errors=True)
            rc, out = self.run_id(rid, OSE_ROOT=posix(stub))
            self.assertIn(f"redactor rc={code}", out)
            self.assert_all_withheld(rid, rc, out)


@unittest.skipUnless(BASH, "bash not found")
class PublishRuns(unittest.TestCase):
    """R14-8: scripts/lib/publish-runs.sh, the export boundary for Sysgen run evidence."""
    RAW = "08:52:41 342 root :: DEBUG :: add_users :: Adding user: MVSCE01 SYNTHPW9 IKJACCNT\n"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "volume" / "runs"
        self.dest = self.tmp / "host" / "runs"
        self.run = self.src / "20261128T080000Z-1"
        self.run.mkdir(parents=True)

    def publish(self, want="20261128T080000Z-1"):
        p = subprocess.run([BASH, posix(ROOT / "scripts" / "lib" / "publish-runs.sh"),
                            posix(self.src), posix(self.dest), want], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    @staticmethod
    def seal(d):
        lines = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  ./{f.name}"
                 for f in sorted(d.iterdir()) if f.name != "SHA256SUMS"]
        (d / "SHA256SUMS").write_text("\n".join(lines) + "\n", newline="\n")

    def host_text(self):
        return "".join(f.read_text(encoding="latin-1") for f in self.tmp.joinpath("host").rglob("*") if f.is_file())

    def test_R14_8_unsealed_run_is_never_copied(self):
        (self.run / "sysgen-attempt-1.log").write_text(self.RAW)     # producer still writing: no seal
        rc, out = self.publish()
        self.assertEqual(rc, 1, out)
        self.assertIn("unsealed", out)
        self.assertFalse((self.dest / "20261128T080000Z-1").exists())
        self.assertNotIn("SYNTHPW9", self.host_text(), "raw text reached the host")

    def test_R14_8_retry_succeeds_once_the_source_is_sealed(self):
        (self.run / "sysgen-attempt-1.log").write_text(self.RAW)
        self.assertEqual(self.publish()[0], 1)
        (self.run / "sysgen-attempt-1.log").write_text(self.RAW.replace("SYNTHPW9", "<redacted>"))
        self.seal(self.run)
        rc, out = self.publish()
        self.assertEqual(rc, 0, out)
        pub = self.dest / "20261128T080000Z-1"
        self.assertIn("<redacted>", (pub / "sysgen-attempt-1.log").read_text())
        self.assertEqual(sorted(f.name for f in pub.iterdir()), ["SHA256SUMS", "sysgen-attempt-1.log"])
        self.assertFalse((self.dest / ".staging").exists())

    def test_R14_8_partial_copy_from_before_the_fix_is_set_aside_and_republished(self):
        old = self.dest / "20261128T080000Z-1"         # the reviewer's cached raw copy, no manifest
        old.mkdir(parents=True)
        (old / "sysgen-attempt-1.log").write_text(self.RAW)
        (self.run / "sysgen-attempt-1.log").write_text("redacted <redacted>\n")
        self.seal(self.run)
        rc, out = self.publish()
        self.assertEqual(rc, 0, out)
        self.assertEqual((old / "sysgen-attempt-1.log").read_text(), "redacted <redacted>\n")
        rejected = list((self.dest / ".rejected").iterdir())
        self.assertEqual(len(rejected), 1)          # kept aside for inspection, outside runs/<id>
        self.assertEqual(rc, 0)

    def test_R14_8_retained_valid_run_is_never_replaced(self):
        kept = self.dest / "20261128T080000Z-1"
        kept.mkdir(parents=True)
        (kept / "a.log").write_text("first copy\n")
        self.seal(kept)
        before = (kept / "a.log").read_bytes(), (kept / "SHA256SUMS").read_bytes()
        (self.run / "a.log").write_text("something else\n")
        self.seal(self.run)
        rc, out = self.publish()
        self.assertEqual(rc, 0, out)
        self.assertEqual(((kept / "a.log").read_bytes(), (kept / "SHA256SUMS").read_bytes()), before)

    def test_R14_8_unlisted_file_or_bad_hash_or_subdirectory_is_refused(self):
        (self.run / "a.log").write_text("clean\n")
        self.seal(self.run)
        cases = (("unlisted", lambda: (self.run / "raw.log").write_text(self.RAW), "differ"),
                 ("bad hash", lambda: (self.run / "a.log").write_text(self.RAW), "does not match"),
                 ("subdir", lambda: (self.run / "sub").mkdir() or (self.run / "sub" / "x").write_text(self.RAW),
                  "not a plain run directory"))
        for name, damage, why in cases:
            shutil.rmtree(self.run)
            self.run.mkdir()
            (self.run / "a.log").write_text("clean\n")
            self.seal(self.run)
            damage()
            rc, out = self.publish()
            self.assertEqual(rc, 1, (name, out))
            self.assertIn(why, out, name)
            self.assertFalse((self.dest / "20261128T080000Z-1").exists(), name)
            self.assertNotIn("SYNTHPW9", self.host_text(), name)

    def test_R14_8_leftover_staging_is_redone(self):
        st = self.dest / ".staging" / "20261128T080000Z-1"
        st.mkdir(parents=True)
        (st / "junk.log").write_text(self.RAW)
        (self.run / "a.log").write_text("clean\n")
        self.seal(self.run)
        rc, out = self.publish()
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(f.name for f in (self.dest / "20261128T080000Z-1").iterdir()), ["SHA256SUMS", "a.log"])
        self.assertNotIn("SYNTHPW9", self.host_text())

    def test_R14_8_all_publishes_sealed_runs_and_reports_unsealed_ones(self):
        (self.run / "a.log").write_text("clean\n")
        self.seal(self.run)
        other = self.src / "20261128T090000Z-2"
        other.mkdir()
        (other / "raw.log").write_text(self.RAW)
        rc, out = self.publish("all")
        self.assertEqual(rc, 1, out)
        self.assertTrue((self.dest / "20261128T080000Z-1" / "a.log").exists())
        self.assertFalse((self.dest / "20261128T090000Z-2").exists())
        self.assertNotIn("SYNTHPW9", self.host_text())


# --- R03-5: Debian package pins ---------------------------------------------------
class DebPins(unittest.TestCase):
    def setUp(self):
        self.mod = load_module("debpins_under_test", ROOT / "scripts" / "lib" / "debpins.py")
        self.data = self.mod.load()

    def test_lock_is_valid(self):
        self.assertEqual(self.mod.check(self.data), [])

    def test_required_packages_pinned(self):
        names = {p["name"]: p for p in self.data["packages"]}
        for n in ("s3270", "netbase", "regina-rexx", "libregina3", "libregina3-dev"):
            self.assertIn(n, names)
        self.assertEqual(names["s3270"]["image"], "tools")

    def test_hash_checked_before_install(self):
        line = self.mod.install_line(self.data, "tools")
        self.assertLess(line.index("sha256sum -c -"), line.index("install -y"))
        for p in self.mod.pinned(self.data, "tools"):
            self.assertIn(p["sha256"], line)
            self.assertIn(f"{p['name']}={p['version']}", line)
        self.assertNotIn("deb.debian.org", line)

    def test_mutable_source_rejected(self):
        bad = dict(self.data, snapshot=dict(self.data["snapshot"],
                                            sources=["deb http://deb.debian.org/debian bookworm main"]))
        self.assertTrue(self.mod.check(bad))

    def test_bad_hash_rejected(self):
        pk = [dict(p) for p in self.data["packages"]]
        pk[0]["sha256"] = "abc"
        self.assertTrue(self.mod.check(dict(self.data, packages=pk)))

    def test_digest_changes_with_pins(self):
        d1 = self.mod.digest(self.data, "tools")
        pk = [dict(p) for p in self.data["packages"]]
        for p in pk:
            if p["name"] == "s3270":
                p["version"] = "9.9"
        self.assertNotEqual(d1, self.mod.digest(dict(self.data, packages=pk), "tools"))

    def test_R14_3_toolchain_image_installs_only_from_the_snapshot(self):
        line = self.mod.install_line(self.data, "toolchain")
        # the base image's live-mirror source file is removed before apt runs
        self.assertLess(line.index("rm -f /etc/apt/sources.list.d/debian.sources"), line.index("apt-get"))
        for s in self.data["snapshot"]["sources"]:
            self.assertIn(s, line)
        self.assertNotIn("deb.debian.org", line)
        for n in ("gcc", "libc6-dev", "make", "python3", "flex", "bison", "git"):
            self.assertIn(f" {n}", line)
        self.assertNotEqual(self.mod.digest(self.data, "toolchain"), self.mod.digest(self.data, "tools"))

    def test_R14_3_build_sh_uses_the_pinned_line_and_a_pin_named_tag(self):
        text = (ROOT / "scripts" / "build.sh").read_text(encoding="utf-8")
        self.assertIn("debpins.py\" install-line toolchain", text)
        self.assertIn("RUN $APT_RUN", text)
        self.assertIn('IMAGE_TAG="ose-toolchain:ose004-$DEB_DIGEST"', text)
        self.assertNotIn("apt-get update", text)       # no apt call outside the pinned line

    @unittest.skipUnless(BASH, "bash not found (set OSE_BASH)")
    def test_R14_4_build_sh_has_no_default_build(self):
        """Without a command build.sh stops with usage (RC 2); it never defaults to HELLO."""
        env = dict(os.environ, PYTHON=posix(Path(sys.executable)))
        r = subprocess.run([BASH, "-c", f'sh "{posix(ROOT)}/scripts/build.sh"'], env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("package DIR", r.stderr)


if __name__ == "__main__":
    unittest.main()
