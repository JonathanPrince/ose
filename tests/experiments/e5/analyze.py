"""OSE-007 E-5 analysis: identity per job, RAKF PROD messages, password counts.

Usage: python -I analyze.py RAW_DIR OUT_DIR
Passwords come from the environment (E5_PW_USER for MVSCE02, E5_PW_ADMIN for
MVSCE01). They are never printed or written: every file from RAW_DIR is copied
to OUT_DIR with each password replaced by <redacted> (case-insensitive), then
RAW_DIR is deleted. summary.json records only counts.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

JOBS = ("E5SETUP", "MVSCE02A", "E5PRODB")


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


def main():
    raw, out = Path(sys.argv[1]), Path(sys.argv[2])
    pws = {"MVSCE02": os.environ["E5_PW_USER"], "MVSCE01": os.environ["E5_PW_ADMIN"]}
    assert all(len(p) >= 4 for p in pws.values()), "unexpected password length"
    out.mkdir(parents=True, exist_ok=False)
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
                if "E5OUT " in ln:
                    summary["probe"].setdefault(own or "(none)", []).append(ln[ln.index("E5OUT "):].rstrip())
        if rel.endswith("mvslog.txt"):
            for ln in text.split("\n"):
                if "RAKF0011I" in ln:
                    summary["rakf0011i"].setdefault("lines", []).append(ln.strip())
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="latin-1")
        summary["files"].append(rel)

    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(raw)
    print(json.dumps({k: v for k, v in summary.items() if k != "files"}, indent=1))


if __name__ == "__main__":
    main()
