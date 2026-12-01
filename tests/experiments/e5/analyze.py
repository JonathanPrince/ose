"""OSE-007 E-5 analysis: identity per job, RAKF PROD messages, password counts.

Usage: python -I analyze.py RAW_DIR OUT_DIR
Passwords come from the environment (E5_PW_USER for MVSCE02, E5_PW_ADMIN for
MVSCE01). They are never printed or written: every file from RAW_DIR is copied
with each password replaced by <redacted> (case-insensitive), and only counts
are kept in summary.json.

RAW_DIR is deleted on EVERY exit, success or failure (review R07-E5-1): raw
guest output may hold passwords and must not persist. Output is built in
OUT_DIR.partial and renamed to OUT_DIR only when complete; on failure the
partial directory is deleted too, so nothing half-redacted is kept.

Probe output (review R07-E5-2): only lines that START with "E5OUT " (after an
optional form feed) are probe output. The REXX source printed in the setup
job's listing contains "E5OUT" inside say statements and is not counted.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

JOBS = ("E5SETUP", "MVSCE02A", "E5PRODB")
PROBE = re.compile(r"^\f?(E5OUT \S.*?)\s*$")


def owner_of_lines(lines):
    """For each line, the last job name seen at or before it (None before any)."""
    cur, out = None, []
    rx = re.compile(r"\b(" + "|".join(JOBS) + r")\b")
    for ln in lines:
        m = rx.search(ln)
        if m:
            cur = m.group(1)
        out.append(cur)
    return out


def analyze(raw: Path, part: Path, pws: dict) -> dict:
    part.mkdir(parents=True)
    summary = {"password_counts": {}, "probe": {}, "rakf0011i": {}, "files": []}
    for f in sorted(p for p in raw.rglob("*") if p.is_file()):
        rel = f.relative_to(raw).as_posix()
        text = f.read_text(encoding="latin-1")
        lines = text.split("\n")
        owners = owner_of_lines(lines)
        counts = {}
        for who, pw in pws.items():
            rx = re.compile(re.escape(pw), re.I)
            per_job = {}
            for ln, own in zip(lines, owners):
                k = len(rx.findall(ln))
                if k:
                    per_job[own or "(none)"] = per_job.get(own or "(none)", 0) + k
            if per_job:
                counts[who] = per_job
            text = rx.sub("<redacted>", text)
        if counts:
            summary["password_counts"][rel] = counts
        if rel.endswith("prt00e.txt"):
            for ln, own in zip(text.split("\n"), owners):
                m = PROBE.match(ln)
                if m:
                    summary["probe"].setdefault(own or "(none)", []).append(m.group(1))
        if rel.endswith("mvslog.txt"):
            for ln in text.split("\n"):
                if "RAKF0011I" in ln:
                    summary["rakf0011i"].setdefault("lines", []).append(ln.strip())
        dst = part / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="latin-1")
        summary["files"].append(rel)
    (part / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    return summary


def main():
    raw, out = Path(sys.argv[1]), Path(sys.argv[2])
    part = out.with_name(out.name + ".partial")
    ok = False
    try:
        pws = {"MVSCE02": os.environ["E5_PW_USER"], "MVSCE01": os.environ["E5_PW_ADMIN"]}
        if not all(len(p) >= 4 for p in pws.values()):
            raise ValueError("unexpected password length")
        if out.exists() or part.exists():
            raise FileExistsError(f"{out} or {part.name} exists")
        summary = analyze(raw, part, pws)
        part.rename(out)
        ok = True
        print(json.dumps({k: v for k, v in summary.items() if k != "files"}, indent=1))
    finally:
        if not ok:
            shutil.rmtree(part, ignore_errors=True)
        shutil.rmtree(raw, ignore_errors=True)
        if raw.exists():
            print(f"analyze: ERROR raw output {raw} could not be removed: delete it by hand", file=sys.stderr)
            sys.exit(3)


if __name__ == "__main__":
    main()
