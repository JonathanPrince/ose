#!/usr/bin/env python3
"""OSE repository consistency checks (ADR-0001). Standard library only.

Usage: python3 scripts/check_repo.py [REPO_ROOT]
Exit status: 0 if all checks pass, 1 if any check fails.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

REQUIRED_FILES = [
    "AGENTS.md",
    "README.md",
    "spec/OSE-SPEC.md",
    "docs/status.md",
    "docs/compatibility.md",
    "docs/conventions.md",
    "docs/adr/README.md",
    "tasks/README.md",
    "tasks/TEMPLATE.md",
    "tasks/BOOTSTRAP.md",
    "dependencies.lock.json",
    "ose.lock.json",
]
TASK_STATUSES = {"BACKLOG", "READY", "CLAIMED", "IMPLEMENTED", "REVIEW",
                 "VERIFIED", "MERGED", "BLOCKED"}
TASK_FIELDS = ["Status", "Milestone", "Dependencies", "Owner", "Risk",
               "Model tier", "Budget", "Baseline commit"]
TASK_SECTIONS = ["## Goal", "## Acceptance tests", "## Escalation triggers",
                 "## Handoff", "## Independent review"]
# ADR 0012 control 7(c): cards created after its acceptance (2026-12-03) need
# "## Reuse check" from IMPLEMENTED onwards. Older cards are exempt by this
# explicit list (every card that existed at acceptance), never by date guessing.
# Presence only; reviewers judge the substance (control 7(b)).
REUSE_SECTION = re.compile(r"^## Reuse check\s*$", re.MULTILINE)
REUSE_STATUSES = {"IMPLEMENTED", "REVIEW", "VERIFIED", "MERGED"}
REUSE_EXEMPT = frozenset(["001", "002", "003", "004", "005", "006", "007", "008",
                          "009", "010", "011", "012", "013", "014", "016", "017",
                          "018", "101", "102", "103", "104", "105"])
ADR_STATUSES = {"Proposed", "Accepted", "Rejected", "Superseded", "Deprecated"}
LOCK_KEYS = ["name", "source_url", "commit", "version", "license_spdx",
             "redistribution", "pinned_by", "verified_date", "verified_by"]
LOCK_FILES = ["dependencies.lock.json", "ose.lock.json"]
EXCLUDED_KEYS = ["name", "source_url", "reason", "evidence"]
PENDING_KEYS = ["component", "issue", "owner"]
USAGE_KEYS =["task", "attempt", "date", "role", "tier"]
LINK_FILES = ["README.md", "AGENTS.md", "docs/status.md", "tasks/BOOTSTRAP.md",
              "docs/adr/README.md", "docs/research/README.md"]
SHA1 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def _field(text: str, name: str) -> str | None:
    m = re.search(rf"^{re.escape(name)}:[ \t]*(.*)$", text, re.MULTILINE)
    return m.group(1).strip() if m else None


def check_required(root: Path) -> list[str]:
    return [f"missing required file: {p}" for p in REQUIRED_FILES
            if not (root / p).is_file()]


def check_tasks(root: Path) -> list[str]:
    errs: list[str] = []
    for card in sorted((root / "tasks").glob("OSE-*.md")):
        text = card.read_text(encoding="utf-8")
        m = re.match(r"OSE-(\d{3})-[a-z0-9-]+\.md$", card.name)
        if not m:
            errs.append(f"{card.name}: name must be OSE-NNN-lower-slug.md")
            continue
        first = text.splitlines()[0] if text else ""
        if not first.startswith(f"# OSE-{m.group(1)} "):
            errs.append(f"{card.name}: first line must start with '# OSE-{m.group(1)} '")
        for f in TASK_FIELDS:
            if _field(text, f) is None:
                errs.append(f"{card.name}: missing header field '{f}:'")
        status = _field(text, "Status")
        if status is not None:
            word = status.split()[0] if status.split() else ""
            if word not in TASK_STATUSES:
                errs.append(f"{card.name}: invalid Status '{word}'")
            if (word in REUSE_STATUSES and m.group(1) not in REUSE_EXEMPT
                    and not REUSE_SECTION.search(text)):
                errs.append(f"{card.name}: missing section '## Reuse check' "
                            f"(ADR 0012, required from IMPLEMENTED)")
        for s in TASK_SECTIONS:
            if s not in text:
                errs.append(f"{card.name}: missing section '{s}'")
    return errs


def check_adrs(root: Path) -> list[str]:
    errs: list[str] = []
    seen: set[str] = set()
    for adr in sorted((root / "docs" / "adr").glob("*.md")):
        if adr.name == "README.md":
            continue
        m = re.match(r"(\d{4})-[a-z0-9-]+\.md$", adr.name)
        if not m:
            errs.append(f"adr {adr.name}: name must be NNNN-lower-slug.md")
            continue
        if m.group(1) in seen:
            errs.append(f"adr {adr.name}: duplicate number {m.group(1)}")
        seen.add(m.group(1))
        text = adr.read_text(encoding="utf-8")
        status = _field(text, "Status")
        if status is None or not status.split() or status.split()[0] not in ADR_STATUSES:
            errs.append(f"adr {adr.name}: missing or invalid 'Status:'")
    return errs


def check_lock(root: Path) -> list[str]:
    """Both locks: the platform's (vendored) and OSE's own (ADR-0008)."""
    errs: list[str] = []
    names: dict[str, set[str]] = {}
    for name in LOCK_FILES:
        errs.extend(_check_one_lock(root, name, names))
    both = names.get(LOCK_FILES[0], set()) & names.get(LOCK_FILES[1], set())
    for n in sorted(both):
        errs.append(f"component '{n}' is pinned in both locks")
    return errs


def _check_one_lock(root: Path, lockname: str, seen: dict[str, set[str]]) -> list[str]:
    path = root / lockname
    if not path.is_file():
        return []  # reported by check_required
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"{lockname}: invalid JSON: {e}"]
    errs: list[str] = []
    if data.get("schema_version") != 1:
        errs.append(f"{lockname}: schema_version must be 1")
    comps = data.get("components")
    if not isinstance(comps, list):
        return errs + [f"{lockname}: 'components' must be a list"]
    names: set[str] = set()
    seen[lockname] = names
    for i, c in enumerate(comps):
        label = f"{lockname} component[{i}]"
        if not isinstance(c, dict):
            errs.append(f"{label}: must be an object")
            continue
        label = f"{lockname} {c.get('name', f'[{i}]')}"
        for k in LOCK_KEYS:
            if k not in c:
                errs.append(f"{label}: missing key '{k}'")
        if c.get("name") in names:
            errs.append(f"{label}: duplicate name")
        names.add(c.get("name"))
        if "commit" in c and not SHA1.match(str(c["commit"])):
            errs.append(f"{label}: commit must be a full 40-hex SHA")
        if "verified_date" in c and not DATE.match(str(c["verified_date"])):
            errs.append(f"{label}: verified_date must be YYYY-MM-DD")
        for a in c.get("artifacts", []) or []:
            if not SHA256.match(str(a.get("sha256", ""))):
                errs.append(f"{label}: artifact {a.get('url')} needs 64-hex sha256")
        # OSE-211: optional per-file pins of a source consumed from the cache
        # (ADR-0004 decision 5; scripts/upstream/fetch.py)
        files = c.get("files")
        if files is not None:
            if not isinstance(files, list) or not files:
                errs.append(f"{label}: 'files' must be a non-empty list")
                files = []
            for f in files:
                path = f.get("path") if isinstance(f, dict) else None
                if not _safe_rel(path):
                    errs.append(f"{label}: file path {path!r} must be relative, '/'-separated, without '..'")
                if not isinstance(f, dict) or not SHA256.match(str(f.get("sha256", ""))):
                    errs.append(f"{label}: file {path!r} needs 64-hex sha256")
            if not _safe_rel(c.get("archive_root")):
                errs.append(f"{label}: 'files' needs a safe 'archive_root'")
    for i, x in enumerate(data.get("excluded", []) or []):
        for k in EXCLUDED_KEYS:
            if not isinstance(x, dict) or not x.get(k):
                errs.append(f"{lockname} excluded[{i}]: missing '{k}'")
    for i, x in enumerate(data.get("pending_enforcement", []) or []):
        for k in PENDING_KEYS:
            if not isinstance(x, dict) or not x.get(k):
                errs.append(f"{lockname} pending_enforcement[{i}]: missing '{k}'")
        if isinstance(x, dict) and x.get("component") not in names:
            errs.append(f"{lockname} pending_enforcement[{i}]: unknown component "
                        f"'{x.get('component')}'")
    return errs


def _safe_rel(path) -> bool:
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        return False
    parts = path.split("/")
    return not any(p in ("", ".", "..") for p in parts) and ":" not in parts[0]


def check_no_vendored_upstream(root: Path) -> list[str]:
    """OSE-211: a source consumed from the cache is never copied into src/ (ADR-0004 decision 4)."""
    errs: list[str] = []
    try:
        data = json.loads((root / "ose.lock.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []  # reported by check_lock
    src = root / "src"
    if not src.is_dir():
        return []
    for c in data.get("components", []) or []:
        for f in (c.get("files") or []) if isinstance(c, dict) else []:
            name = Path(str(f.get("path", ""))).name if isinstance(f, dict) else ""
            if not name or not name.endswith((".c", ".h")):
                continue
            for hit in sorted(src.rglob(name)):
                errs.append(f"{hit.relative_to(root).as_posix()}: '{name}' is pinned in ose.lock.json "
                            f"({c.get('name')}) and must come from the cache, not be vendored (ADR-0004)")
    return errs


def check_usage(root: Path) -> list[str]:
    path = root / "tasks" / "usage.jsonl"
    if not path.is_file():
        return []
    errs: list[str] = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            errs.append(f"usage.jsonl:{n}: invalid JSON: {e}")
            continue
        if not isinstance(obj, dict):
            errs.append(f"usage.jsonl:{n}: must be an object")
            continue
        for k in USAGE_KEYS:
            if k not in obj:
                errs.append(f"usage.jsonl:{n}: missing key '{k}'")
    return errs


def check_links(root: Path) -> list[str]:
    errs: list[str] = []
    for rel in LINK_FILES:
        f = root / rel
        if not f.is_file():
            continue
        for target in LINK.findall(f.read_text(encoding="utf-8")):
            if re.match(r"^[a-z]+:", target):
                continue  # external URL; not checked offline
            if not (f.parent / target).exists():
                errs.append(f"{rel}: broken relative link '{target}'")
    return errs


def check_vendored(root: Path) -> list[str]:
    """The vendored mvp-dev release matches its pin (ADR-0008; scripts/platform/vendor.py)."""
    spec = importlib.util.spec_from_file_location(
        "ose_vendor", Path(__file__).resolve().parent / "platform" / "vendor.py")
    vendor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vendor)
    return [f"platform: {e}" for e in vendor.check(root)]


CHECKS = [check_required, check_tasks, check_adrs, check_lock, check_usage, check_links,
          check_vendored, check_no_vendored_upstream]


def run(root: Path) -> list[str]:
    errs: list[str] = []
    for chk in CHECKS:
        errs.extend(chk(root))
    return errs


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
    errs = run(root)
    for e in errs:
        print(f"FAIL {e}")
    print(f"check_repo: {len(errs)} problem(s)" if errs else "check_repo: OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
