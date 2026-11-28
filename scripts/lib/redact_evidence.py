"""OSE-014 R14-7: remove credentials from Sysgen evidence before it is checksummed,
exported or copied anywhere else.

Usage: redact_evidence.py [--users FILE] [--withheld DIR] [--report FILE] PATH...

Every regular file under each PATH is rewritten in place (bytes outside the
replaced text are preserved; files are read as latin-1, which is lossless):

  1. the Sysgen DEBUG record "Password set to X"      -> "Password set to <redacted>"
  2. the Sysgen DEBUG record "Adding user: NAME PW .." -> "Adding user: NAME <redacted> .."
  3. PASSWORD=<v>, PASSWORD='<v>', password: "<v>" (JCL, console text)
                                                       -> PASSWORD=<redacted>
  4. each known password value as a standalone token   -> <redacted>
     Known values: the second field of every users.conf record (--users) and the
     values that rules 1 and 2 removed. Values shorter than MIN_TOKEN characters
     are removed only by rules 1-3, because a short token (SYS1, say) also occurs
     in ordinary log text.

Each file is then checked again: if a known value is still present as a token,
or a rule 1-3 pattern still matches, the file is moved to --withheld (a directory
that is never exported) and the exit status is 1. Nothing prints a password.

Exit codes: 0 every file clean, 2 usage, 3 at least one file withheld, 4 an error
(I/O or other exception) stopped redaction. Only 0 means clean: callers must
treat every other status, including an uncaught crash, as "not redacted".
"""
import argparse
import os
import re
import shutil
import sys
from pathlib import Path

MIN_TOKEN = 4
MARK = "<redacted>"
PASSWORD_SET = re.compile(r"(Password set to )(?!<redacted>)(\S+)")
ADDING_USER = re.compile(r"(Adding user: [^\s]+[ \t]+)(?!<redacted>)([^\s]+)")
# an unquoted value must follow = or : directly (JCL form), so prose such as
# "supply USER= and PASSWORD= on JOB card" is left alone; rule 4 still removes
# a known value wherever it stands
KEYWORD = re.compile(r"(?i)(password[ \t]*[=:](?:[ \t]*(?=['\"]))?)(?!<redacted>)('[^'\n]*'|\"[^\"\n]*\"|[^\s,)'\"]+)")
RULES = (PASSWORD_SET, ADDING_USER, KEYWORD)


def users_conf_passwords(path):
    values = set()
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding="latin-1").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            f = line.split()
            if len(f) > 1:
                values.add(f[1])
    return values


def token_rx(values):
    vals = sorted({v for v in values if len(v) >= MIN_TOKEN and v != MARK}, key=len, reverse=True)
    if not vals:
        return None
    return re.compile(r"(?i)(?<![\w.@#$])(?:" + "|".join(map(re.escape, vals)) + r")(?![\w.@#$])")


def redact_text(text, values):
    """Return (new text, replacements, values found by rules 1 and 2)."""
    found = set()
    n = 0

    def sub(rx, t):
        nonlocal n

        def rep(m):
            nonlocal n
            n += 1
            v = m.group(2).strip("'\"")
            if rx is not KEYWORD and v:
                found.add(v)
            return m.group(1) + MARK
        return rx.sub(rep, t)

    for rx in RULES:
        text = sub(rx, text)
    trx = token_rx(values | found)
    if trx:
        text, k = trx.subn(MARK, text)
        n += k
    return text, n, found


def residual(text, values):
    if any(rx.search(text) for rx in RULES):
        return True
    trx = token_rx(values)
    return bool(trx and trx.search(text))


def files_under(paths):
    for p in map(Path, paths):
        if p.is_file():
            yield p
        elif p.is_dir():
            yield from sorted(f for f in p.rglob("*") if f.is_file() and not f.is_symlink())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--users", help="users.conf whose second field is a password")
    ap.add_argument("--withheld", help="directory for files that cannot be cleaned (default: delete them)")
    ap.add_argument("--report", help="write per-file replacement counts (no values) here")
    ap.add_argument("paths", nargs="+")
    a = ap.parse_args(argv)
    values = users_conf_passwords(a.users)
    files = list(files_under(a.paths))
    texts = {f: f.read_bytes().decode("latin-1") for f in files}
    # first pass collects values that rules 1-2 reveal, so every file is cleaned of all of them
    for t in texts.values():
        values |= redact_text(t, set())[2]
    report, withheld = [], []
    for f, t in texts.items():
        new, n, _ = redact_text(t, values)
        if n:
            tmp = f.with_name(f.name + ".redact-tmp")
            tmp.write_bytes(new.encode("latin-1"))
            os.replace(tmp, f)
        if residual(new, values):
            withheld.append(f)
            if a.withheld:
                dest = Path(a.withheld) / f.name
                Path(a.withheld).mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(dest))
            else:
                f.unlink()
        report.append(f"{n:6d}  {f.as_posix()}{'  WITHHELD' if f in withheld else ''}")
    lines = [f"redact_evidence: {len(files)} files, {sum(int(r.split()[0]) for r in report)} replacements,"
             f" {len(values)} known values, {len(withheld)} withheld"] + [r for r in report if not r.startswith("     0")]
    print("\n".join(lines))
    if a.report:
        Path(a.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 3 if withheld else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:     # never 0 or 3: the caller must treat the evidence as raw
        print(f"redact_evidence: {type(e).__name__}: redaction incomplete", file=sys.stderr)
        sys.exit(4)
