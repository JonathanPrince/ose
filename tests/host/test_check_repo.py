"""Unit tests for scripts/check_repo.py, including negative cases."""
import importlib.util
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_repo", ROOT / "scripts" / "check_repo.py")
check_repo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_repo)


class RepoCopy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for rel in check_repo.REQUIRED_FILES + ["tasks/usage.jsonl", "docs/research/README.md"]:
            src = ROOT / rel
            if src.is_file():
                (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, self.tmp / rel)
        for d in ["tasks", "docs/adr", "docs/research", "docs/runbooks", "docs/architecture",
                  "docs/interfaces", "spec", "upstream"]:
            shutil.copytree(ROOT / d, self.tmp / d, dirs_exist_ok=True)
        # the vendored platform files (ADR-0008), so the vendoring check sees a complete copy
        lock = json.loads((ROOT / "ose.lock.json").read_text(encoding="utf-8"))
        skip = set(next(c for c in lock["components"] if c["name"] == "mvp-dev")["not_vendored"])
        manifest = json.loads((ROOT / "upstream/platform/MANIFEST.json").read_text(encoding="utf-8"))
        for f in manifest["files"]:
            if f["path"] not in skip:
                (self.tmp / f["path"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / f["path"], self.tmp / f["path"])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_real_repo_passes(self):
        self.assertEqual(check_repo.run(ROOT), [])

    def test_copy_passes(self):
        self.assertEqual(check_repo.run(self.tmp), [])

    def test_missing_required_file(self):
        (self.tmp / "docs/status.md").unlink()
        self.assertTrue(any("docs/status.md" in e for e in check_repo.run(self.tmp)))

    def test_invalid_task_status(self):
        card = next((self.tmp / "tasks").glob("OSE-002-*.md"))
        text = re.sub(r"^Status:.*$", "Status: DONE", card.read_text(encoding="utf-8"),
                      count=1, flags=re.MULTILINE)
        card.write_text(text, encoding="utf-8")
        self.assertTrue(any("invalid Status 'DONE'" in e for e in check_repo.check_tasks(self.tmp)))

    def test_task_missing_section(self):
        card = next((self.tmp / "tasks").glob("OSE-002-*.md"))
        card.write_text(card.read_text(encoding="utf-8").replace("## Handoff", "## Notes"),
                        encoding="utf-8")
        self.assertTrue(any("'## Handoff'" in e for e in check_repo.check_tasks(self.tmp)))

    # ADR 0012 control 7(c): the reuse-check rule
    def _card(self, num, status, reuse):
        lines = [f"# OSE-{num} - synthetic", f"Status: {status}", "Milestone: M1", "Dependencies: none",
                 "Owner: x", "Risk: low", "Model tier: standard", "Budget: local-only", "Baseline commit: x",
                 "", "## Goal and non-goals"]
        if reuse:
            lines += ["## Reuse check", "Lightweight note."]
        lines += ["## Acceptance tests", "## Escalation triggers", "## Handoff",
                  "## Independent review and gate result"]
        card = self.tmp / "tasks" / f"OSE-{num}-synthetic.md"
        card.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return card

    def _reuse_errors(self):
        return [e for e in check_repo.check_tasks(self.tmp) if "Reuse check" in e]

    def test_reuse_check_missing_from_implemented_onwards_fails(self):
        for status in ("IMPLEMENTED", "REVIEW", "VERIFIED", "MERGED (x)"):
            with self.subTest(status=status):
                self._card("990", status, reuse=False)
                errs = self._reuse_errors()
                self.assertEqual(len(errs), 1)
                self.assertIn("OSE-990-synthetic.md", errs[0])

    def test_reuse_check_not_required_before_implemented(self):
        for status in ("BACKLOG", "READY", "CLAIMED", "BLOCKED"):
            with self.subTest(status=status):
                self._card("990", status, reuse=False)
                self.assertEqual(self._reuse_errors(), [])

    def test_reuse_check_present_passes(self):
        self._card("990", "MERGED", reuse=True)
        self.assertEqual(self._reuse_errors(), [])

    def test_exempt_older_card_passes(self):
        card = next((self.tmp / "tasks").glob("OSE-002-*.md"))
        self.assertNotIn("## Reuse check", card.read_text(encoding="utf-8"))
        self.assertIn("002", check_repo.REUSE_EXEMPT)
        self.assertEqual(self._reuse_errors(), [])

    def test_lower_number_not_on_exempt_list_fails(self):
        # exemption is by the explicit list, not by number or date
        self.assertNotIn("015", check_repo.REUSE_EXEMPT)
        self._card("015", "IMPLEMENTED", reuse=False)
        errs = self._reuse_errors()
        self.assertEqual(len(errs), 1)
        self.assertIn("OSE-015-synthetic.md", errs[0])

    def test_reuse_heading_must_be_a_heading(self):
        card = self._card("990", "IMPLEMENTED", reuse=False)
        card.write_text(card.read_text(encoding="utf-8") + "see ## Reuse check elsewhere\n", encoding="utf-8")
        self.assertEqual(len(self._reuse_errors()), 1)

    def test_exempt_list_names_only_cards_that_existed_at_acceptance(self):
        # every exempt number is a real card; none created after 2026-12-03 (019 onwards)
        have = {c.name[4:7] for c in (ROOT / "tasks").glob("OSE-*.md")}
        self.assertLessEqual(check_repo.REUSE_EXEMPT, have)
        self.assertNotIn("019", check_repo.REUSE_EXEMPT)
        self.assertNotIn("020", check_repo.REUSE_EXEMPT)

    def test_lock_rejects_short_sha_and_missing_keys(self):
        (self.tmp / "dependencies.lock.json").write_text(json.dumps({
            "schema_version": 1,
            "components": [{"name": "ufsd", "commit": "f0a5dd98"}]}), encoding="utf-8")
        errs = check_repo.check_lock(self.tmp)
        self.assertTrue(any("40-hex" in e for e in errs))
        self.assertTrue(any("missing key 'license_spdx'" in e for e in errs))

    def test_lock_accepts_valid_entry(self):
        (self.tmp / "dependencies.lock.json").write_text(json.dumps({
            "schema_version": 1,
            "components": [{
                "name": "ufsd", "source_url": "https://github.com/mvslovers/ufsd",
                "commit": "f0a5dd988e77685e298be0fef5173497ed7c4c74", "version": "1.5.2",
                "license_spdx": "UNRESOLVED", "redistribution": "UNRESOLVED",
                "pinned_by": "test", "verified_date": "2026-11-26", "verified_by": "test",
                "artifacts": [{"url": "x", "sha256": "0" * 64}]}]}), encoding="utf-8")
        self.assertEqual(check_repo.check_lock(self.tmp), [])

    def test_lock_excluded_and_pending_validation(self):
        p = self.tmp / "dependencies.lock.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["excluded"] = [{"name": "x", "source_url": "u", "reason": "r"}]          # no evidence
        d["pending_enforcement"] = [{"component": "nope", "issue": "i", "owner": "OSE-999"}]
        p.write_text(json.dumps(d), encoding="utf-8")
        errs = check_repo.check_lock(self.tmp)
        self.assertTrue(any("excluded[0]: missing 'evidence'" in e for e in errs))
        self.assertTrue(any("unknown component 'nope'" in e for e in errs))

    def test_component_pinned_in_both_locks(self):
        p = self.tmp / "ose.lock.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        plat = json.loads((self.tmp / "dependencies.lock.json").read_text(encoding="utf-8"))
        d["components"].append(next(c for c in plat["components"] if c["name"] == "ufsd"))
        p.write_text(json.dumps(d), encoding="utf-8")
        self.assertTrue(any("'ufsd' is pinned in both locks" in e for e in check_repo.check_lock(self.tmp)))

    def _musl(self, mutate):
        p = self.tmp / "ose.lock.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        mutate(next(c for c in d["components"] if c["name"] == "musl"))
        p.write_text(json.dumps(d), encoding="utf-8")
        return check_repo.check_lock(self.tmp)

    def test_lock_files_key_valid_in_real_lock(self):
        self.assertEqual(self._musl(lambda c: None), [])

    def test_lock_files_key_rejects_unsafe_path_and_bad_hash(self):
        def bad(c):
            c["files"][0]["path"] = "../src/misc/getopt.c"
            c["files"][1]["sha256"] = "abc"
        errs = self._musl(bad)
        self.assertTrue(any("without '..'" in e for e in errs), errs)
        self.assertTrue(any("'COPYRIGHT' needs 64-hex sha256" in e for e in errs), errs)

    def test_lock_files_key_needs_archive_root(self):
        errs = self._musl(lambda c: c.pop("archive_root"))
        self.assertTrue(any("archive_root" in e for e in errs), errs)

    def test_vendored_copy_of_a_cache_pinned_file_fails(self):
        self.assertEqual(check_repo.check_no_vendored_upstream(self.tmp), [])
        p = self.tmp / "src" / "utils" / "lib" / "getopt.c"
        p.parent.mkdir(parents=True)
        p.write_text("/* copy */\n", encoding="utf-8")
        errs = check_repo.check_no_vendored_upstream(self.tmp)
        self.assertTrue(any("src/utils/lib/getopt.c" in e and "ADR-0004" in e for e in errs), errs)

    def test_local_edit_to_a_vendored_platform_file_fails(self):
        p = self.tmp / "scripts/lib/common.sh"
        p.write_bytes(p.read_bytes() + b"# local edit\n")
        errs = check_repo.check_vendored(self.tmp)
        self.assertTrue(any("scripts/lib/common.sh" in e and "differs" in e for e in errs), errs)

    def test_usage_bad_line(self):
        (self.tmp / "tasks/usage.jsonl").write_text('{"task":"OSE-001"}\nnot json\n', encoding="utf-8")
        errs = check_repo.check_usage(self.tmp)
        self.assertTrue(any("missing key 'attempt'" in e for e in errs))
        self.assertTrue(any("invalid JSON" in e for e in errs))

    def test_duplicate_adr_number(self):
        shutil.copy(self.tmp / "docs/adr/0001-repository-as-shared-memory.md",
                    self.tmp / "docs/adr/0001-duplicate.md")
        self.assertTrue(any("duplicate number" in e for e in check_repo.check_adrs(self.tmp)))

    def test_broken_link(self):
        p = self.tmp / "docs/status.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n[x](nowhere.md)\n", encoding="utf-8")
        self.assertTrue(any("nowhere.md" in e for e in check_repo.check_links(self.tmp)))


if __name__ == "__main__":
    unittest.main()
