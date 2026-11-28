"""OSE-014 host tests for scripts/lib/pkgxmit.py (binary members in an FB/80 PDS
XMIT, ADR-0007). A synthetic NETDATA stream stands in for xmit370's output, so
these tests need no toolchain; the end-to-end build with the pinned xmit370 and
file370 decoding is run in the toolchain image (see the OSE-014 card)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pkgxmit", ROOT / "scripts" / "lib" / "pkgxmit.py")
px = importlib.util.module_from_spec(spec)
spec.loader.exec_module(px)


def segs(payload: bytes, flags_first=0x80, flags_last=0x40, control=False, size=40):
    """Split one logical record into NETDATA segments of at most `size` data bytes."""
    out = bytearray()
    chunks = [payload[i:i + size] for i in range(0, len(payload), size)] or [b""]
    for n, c in enumerate(chunks):
        f = (0x20 if control else 0) | (flags_first if n == 0 else 0) | (flags_last if n == len(chunks) - 1 else 0)
        out += bytes([len(c) + 2, f]) + c
    return bytes(out)


def stream(data_records, nonce_lines=None):
    inmr01 = segs("INMR01".encode("cp037") + b"\x00" * 10, control=True)
    body = b"".join(segs(r, size=37) for r in data_records)      # odd size: records straddle segments
    inmr06 = segs("INMR06".encode("cp037"), control=True)
    s = inmr01 + body + inmr06
    return s + b"\x40" * (-len(s) % 80)                               # card padding after INMR06


class DataMap(unittest.TestCase):
    def test_reconstructs_data_and_skips_control_records(self):
        recs = [b"A" * 100, b"B" * 53]
        data, offsets = px.data_map(stream(recs))
        self.assertEqual(data, b"A" * 100 + b"B" * 53)
        self.assertEqual(len(offsets), len(data))

    def test_offsets_point_at_the_data_bytes(self):
        x = stream([bytes(range(200))])
        data, offsets = px.data_map(x)
        self.assertEqual(bytes(x[o] for o in offsets), data)

    def test_incomplete_stream_is_refused(self):
        x = stream([b"A" * 50])
        with self.assertRaises(px.PkgError):
            px.data_map(x[:len(x) // 2])

    def test_bad_segment_length_is_refused(self):
        with self.assertRaises(px.PkgError):
            px.data_map(b"\x01\x00" + b"\x40" * 78)


class Substitute(unittest.TestCase):
    NONCE = "PKGXTEST0001"

    def build(self, raw: bytes, member="LOAD", extra=b""):
        lines = px.placeholder_lines(self.NONCE, member, len(raw) // 80)
        payload = b"\x00" * 12 + b"".join(px.record_image(l) for l in lines) + extra   # 12-byte block header stand-in
        return stream([b"DIRECTORY" * 5, payload])

    def test_binary_records_replace_placeholders_exactly(self):
        raw = bytes((i * 7) % 256 for i in range(80 * 5))
        out = px.substitute(self.build(raw), {"LOAD": raw}, self.NONCE)
        data, _ = px.data_map(out)
        self.assertIn(raw, data)
        self.assertNotIn(self.NONCE.encode("cp037"), data)
        self.assertEqual(len(out), len(self.build(raw)))                   # no length changes anywhere

    def test_everything_else_is_untouched(self):
        raw = b"\xff" * 160
        before = self.build(raw)
        after = px.substitute(before, {"LOAD": raw}, self.NONCE)
        _, offsets = px.data_map(before)
        data_before, _ = px.data_map(before)
        start = data_before.find(px.record_image(px.placeholder_lines(self.NONCE, "LOAD", 2)[0]))
        changed = {i for i in range(len(before)) if before[i] != after[i]}
        allowed = {offsets[start + k] for k in range(160)}
        self.assertTrue(changed <= allowed)

    def test_missing_placeholder_is_refused(self):
        raw = b"\x01" * 80
        with self.assertRaises(px.PkgError):
            px.substitute(stream([b"no placeholders here" * 4]), {"LOAD": raw}, self.NONCE)

    def test_duplicate_placeholder_is_refused(self):
        raw = b"\x01" * 80
        img = px.record_image(px.placeholder_lines(self.NONCE, "LOAD", 1)[0])
        with self.assertRaises(px.PkgError):
            px.substitute(stream([img + img]), {"LOAD": raw}, self.NONCE)

    def test_placeholder_lines_are_unique_and_fit(self):
        lines = px.placeholder_lines(self.NONCE, "LOAD", 5000)
        self.assertEqual(len(set(lines)), 5000)
        self.assertTrue(all(len(px.record_image(l)) == 80 for l in lines[:3]))


class BuildArguments(unittest.TestCase):
    def test_raw_member_must_be_whole_records(self):
        with self.assertRaises(px.PkgError):
            px.build(Path("unused.xmit"), "X.Y", "2026-11-27", {}, {"LOAD": b"x" * 81}, xmit370="does-not-run")

    def test_member_cannot_be_both_text_and_raw(self):
        with self.assertRaises(px.PkgError):
            px.build(Path("unused.xmit"), "X.Y", "2026-11-27", {"LOAD": "a"}, {"LOAD": b"x" * 80}, xmit370="x")

    def test_failing_xmit370_writes_nothing(self):
        out = Path(__import__("tempfile").mkdtemp()) / "o.xmit"
        with self.assertRaises((px.PkgError, OSError)):
            px.build(out, "X.Y", "2026-11-27", {}, {"LOAD": b"x" * 80}, xmit370="definitely-not-a-program-xyz")
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
