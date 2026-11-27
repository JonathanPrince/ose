"""Build an XMIT of an FB/80 PDS whose members may be binary (OSE-014, ADR-0007).

MVP XMI packages that carry a load module are an XMIT of an FB/80 PDS with the
load library as a nested, binary XMIT member (research 2026-11-27-mvp-package-
workflow). The pinned `xmit370 create` builds FB/80 PDS XMITs from text only and
refuses binary members by design. This tool keeps xmit370 as the sole author of
the format:

  1. every binary member is given to xmit370 as a text placeholder with the same
     number of 80-byte records, each line unique (a nonce plus member and record
     number), so xmit370 computes all directories, blocks, statistics and NETDATA
     framing for exactly that size;
  2. the NETDATA segment stream is walked (segment = length byte incl. the 2-byte
     header, flags, data; flag 0x20 = control record; segments span the 80-byte
     card boundaries: cc370 internals/xmit-format.md section 1), and each
     placeholder record's 80 data bytes are overwritten in place with the binary
     record. No length or structure field changes.

Text members go through xmit370 unchanged. The result is reproducible for a
fixed --stats-date: the nonce only exists in the placeholders, which are replaced.

  pkgxmit.py -o OUT.xmit --dsn NAME --stats-date YYYY-MM-DD [--xmit370 PATH]
             [--text NAME=FILE ...] [--raw NAME=FILE ...]
A raw FILE must be a whole number of 80-byte records (e.g. an XMIT file).
Exit 0 on success; 1 with a message on any failure (nothing is written then).
"""
import argparse
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

LRECL = 80
CODEPAGE = "cp037"


class PkgError(Exception):
    pass


def placeholder_lines(nonce: str, member: str, count: int):
    return [f"{nonce}{member:<8}{i:08d}" for i in range(count)]


def record_image(line: str) -> bytes:
    """The 80 bytes xmit370 writes for a text line: CP037, padded with X'40'."""
    b = line.encode(CODEPAGE)
    if len(b) > LRECL:
        raise PkgError(f"placeholder longer than {LRECL}: {line!r}")
    return b + b"\x40" * (LRECL - len(b))


def data_map(xmit: bytes):
    """Walk the NETDATA segments. Return (data, offsets): the concatenated data
    bytes of all non-control segments, and for each of those bytes its offset in
    the file. Stops after the INMR06 control record (trailing card padding)."""
    data = bytearray()
    offsets = []
    pos = 0
    inmr06 = "INMR06".encode(CODEPAGE)
    while pos < len(xmit):
        length = xmit[pos]
        if length < 2 or pos + length > len(xmit):
            raise PkgError(f"bad NETDATA segment at offset {pos}: length {length}")
        flags = xmit[pos + 1]
        body = xmit[pos + 2:pos + length]
        if flags & 0x20:
            if body[:6] == inmr06:
                return bytes(data), offsets
        else:
            data += body
            offsets.extend(range(pos + 2, pos + length))
        pos += length
    raise PkgError("no INMR06 control record: not a complete XMIT")


def substitute(xmit: bytes, raw_members: dict, nonce: str) -> bytes:
    """Replace every placeholder record of every raw member with its binary record."""
    data, offsets = data_map(xmit)
    out = bytearray(xmit)
    for member, raw in raw_members.items():
        records = [raw[i:i + LRECL] for i in range(0, len(raw), LRECL)]
        for i, line in enumerate(placeholder_lines(nonce, member, len(records))):
            img = record_image(line)
            at = data.find(img)
            if at < 0:
                raise PkgError(f"{member}: placeholder record {i} not found in the xmit370 output")
            if data.find(img, at + 1) >= 0:
                raise PkgError(f"{member}: placeholder record {i} found twice")
            for k in range(LRECL):
                out[offsets[at + k]] = records[i][k]
    # nothing of the placeholders may survive
    left, _ = data_map(bytes(out))
    if nonce.encode(CODEPAGE) in left:
        raise PkgError("a placeholder survived the substitution")
    return bytes(out)


def build(out: Path, dsn: str, stats_date: str, text: dict, raw: dict, xmit370="xmit370"):
    for name, data in raw.items():
        if not data or len(data) % LRECL:
            raise PkgError(f"raw member {name}: {len(data)} bytes is not a whole number of {LRECL}-byte records")
    overlap = set(text) & set(raw)
    if overlap:
        raise PkgError(f"member(s) given both as text and raw: {sorted(overlap)}")
    nonce = "PKGX" + secrets.token_hex(6).upper()
    with tempfile.TemporaryDirectory() as tmp:
        args = [xmit370, "create", "-o", str(Path(tmp) / "x.xmit"), "--dsn", dsn, "--stats-date", stats_date]
        for name, path in sorted(text.items()):
            args += ["--member", f"{name}={path}"]
        for name, data in sorted(raw.items()):
            ph = Path(tmp) / f"ph-{name}"
            ph.write_text("\n".join(placeholder_lines(nonce, name, len(data) // LRECL)) + "\n",
                          encoding="ascii", newline="\n")
            args += ["--member", f"{name}={ph}"]
        p = subprocess.run(args, capture_output=True, text=True)
        if p.returncode != 0:
            raise PkgError(f"xmit370 create failed (rc {p.returncode}): {p.stderr.strip()[-400:]}")
        result = substitute((Path(tmp) / "x.xmit").read_bytes(), raw, nonce)
    tmp_out = out.with_name(out.name + ".partial")
    tmp_out.write_bytes(result)
    os.replace(tmp_out, out)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", dest="out", type=Path, required=True)
    ap.add_argument("--dsn", required=True)
    ap.add_argument("--stats-date", required=True)
    ap.add_argument("--xmit370", default="xmit370")
    ap.add_argument("--text", action="append", default=[], metavar="NAME=FILE")
    ap.add_argument("--raw", action="append", default=[], metavar="NAME=FILE")
    a = ap.parse_args(argv)
    try:
        def pairs(items):
            d = {}
            for it in items:
                name, sep, path = it.partition("=")
                if not sep or not name:
                    raise PkgError(f"expected NAME=FILE, got {it!r}")
                d[name.upper()] = path
            return d
        text = pairs(a.text)
        raw = {n: Path(p).read_bytes() for n, p in pairs(a.raw).items()}
        res = build(a.out, a.dsn, a.stats_date, text, raw, a.xmit370)
        print(f"pkgxmit: {a.out} ({len(res)} bytes; {len(text)} text, {len(raw)} raw member(s))")
        return 0
    except (PkgError, OSError) as e:
        print(f"pkgxmit: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
