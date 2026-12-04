"""OSE-020 host tests: the UFS370 image patcher and the G-6/G-15 verdicts
(no guest, no Docker). The synthetic image follows ufsd-utils
doc/ufsdisk-spec.md at the pinned 1.0.1; the real images are checked on the
guest run (images.json) and with ufsd-utils itself (build evidence)."""
import importlib.util
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "tests" / "guest" / "ufsd-integrity"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


img_mod = _load("ufsdimg", D / "ufsdimg.py")
oracle = _load("oracle", D / "oracle.py")
ut = oracle.ut

BS = 4096


def synthetic(files):
    """A 64-block image: superblock, 2 inode blocks, root dir in block 4.
    files: name -> (ino, [direct blocks], indirect block)."""
    img = bytearray(64 * BS)
    sb = BS
    struct.pack_into(">II", img, sb, 6, 64)
    struct.pack_into(">I", img, sb + 0x1F0, BS // 128)
    struct.pack_into(">I", img, sb + 0x1F4, 12)
    struct.pack_into(">I", img, sb + 0x1F8, 2)

    def put_inode(ino, mode, size, addr):
        o = 2 * BS + (ino - 1) * 128
        struct.pack_into(">HHI", img, o, mode, 1, size)
        struct.pack_into(">19I", img, o + 0x34, *(addr + [0] * (19 - len(addr))))

    put_inode(2, 0x41ED, 128, [4])                    # size 128 as ufsd-utils leaves it
    entries = [(2, "."), (2, "..")] + [(v[0], n) for n, v in files.items()]
    for i, (ino, name) in enumerate(entries):
        struct.pack_into(">I", img, 4 * BS + i * 64, ino)
        raw = name.encode("cp037")
        img[4 * BS + i * 64 + 4: 4 * BS + i * 64 + 4 + len(raw)] = raw
    for name, (ino, direct, ind) in files.items():
        put_inode(ino, 0x81ED, 100000, direct + [ind] if ind else direct)
    return img


class TestImage(unittest.TestCase):
    def setUp(self):
        self.img = synthetic({"big.bin": (64, list(range(40, 56)), 36), "keep.bin": (62, [30, 31], 0)})

    def test_superblock_and_entries(self):
        self.assertEqual(img_mod.blksize(bytes(self.img)), BS)
        self.assertEqual(img_mod.superblock(bytes(self.img))["volume_size"], 64)
        # every entry is found although the root's size says 128 bytes
        self.assertEqual(img_mod.root_entries(bytes(self.img)), {".": 2, "..": 2, "big.bin": 64, "keep.bin": 62})

    def test_set_indirect_changes_only_addr16(self):
        before = bytes(self.img)
        old = img_mod.set_indirect(self.img, "big.bin", 1000)
        self.assertEqual(old["addr"][16], 36)
        after = img_mod.inode(bytes(self.img), 64)
        self.assertEqual(after["addr"][16], 1000)
        self.assertEqual(after["addr"][:16], list(range(40, 56)))
        diff = [i for i in range(len(before)) if before[i] != self.img[i]]
        o = img_mod.inode_offset(before, 64) + 0x34 + 64
        self.assertTrue(diff and all(o <= i < o + 4 for i in diff))

    def test_refuses_a_file_without_indirect_block(self):
        with self.assertRaises(ValueError):
            img_mod.set_indirect(self.img, "keep.bin", 1000)
        with self.assertRaises(KeyError):
            img_mod.set_indirect(self.img, "nothere", 1000)


def rec(**kw):
    return {k: str(v) for k, v in kw.items()}


class TestG6(unittest.TestCase):
    own, other = ut.sha("R", 6101, 3000), ut.sha("R", 6201, 3000)

    def test_where(self):
        self.assertEqual(oracle.where(rec(rc=0, bytes=3000, sha256=self.other), self.own, self.other), "redirected")
        self.assertEqual(oracle.where(rec(rc=0, bytes=3000, sha256=self.own), self.own, self.other), "own")
        self.assertEqual(oracle.where(rec(rc=36, open="fail"), self.own, self.other), "error")
        self.assertEqual(oracle.where(rec(rc=-1, handle="none"), self.own, self.other), "error")
        self.assertEqual(oracle.where(rec(rc=0, bytes=0, sha256="x"), self.own, self.other), "unknown")
        self.assertEqual(oracle.where(None, self.own, self.other), "unknown")

    def test_landed(self):
        w = ut.sha("R", 6104, 3000)
        self.assertEqual(oracle.landed(rec(sha256="e"), rec(sha256=w), w), "redirected")
        self.assertEqual(oracle.landed(rec(sha256=w), rec(sha256="o"), w), "own")
        self.assertEqual(oracle.landed(rec(sha256="e"), rec(sha256="o"), w), "neither")
        self.assertEqual(oracle.landed(None, None, w), "unknown")

    def test_verdict(self):
        self.assertEqual(oracle.g6_verdict({"a": "own", "b": "redirected"}), "confirmed")
        self.assertEqual(oracle.g6_verdict({"a": "own", "b": "own"}), "refuted")
        self.assertEqual(oracle.g6_verdict({"a": "own", "b": "error"}), "refuted (fails with an error)")
        self.assertEqual(oracle.g6_verdict({"a": "own", "b": "unknown"}), "inconclusive")
        self.assertEqual(oracle.g6_verdict({}), "inconclusive")


class TestG15(unittest.TestCase):
    def read_of(self, k):
        own = ut.pattern("R", 7001, oracle.DIRECT)
        data = ut.pattern("B", 0, 4096) * k + own[k * 4096:]
        import hashlib
        return rec(bytes=65536, sha256=hashlib.sha256(data).hexdigest())

    def test_states(self):
        self.assertEqual(oracle.g15_state(self.read_of(0), "R", 7001), "intact")
        self.assertEqual(oracle.g15_state(self.read_of(16), "R", 7001), "cross-linked 16/16")
        # run 20261204T200442Z-1612: the cache had room for 8 of the 16 blocks
        self.assertEqual(oracle.g15_state(self.read_of(8), "R", 7001), "cross-linked 8/16")
        self.assertEqual(oracle.g15_state(rec(bytes=65536,
                         sha256="0f83482a2d15a51bbdb5e1927e30395c166d1911702549d92ea93946af553e1e"),
                         "R", 7001), "cross-linked 8/16")
        self.assertEqual(oracle.g15_state(rec(bytes=65536, sha256="x"), "R", 7001), "unknown")
        self.assertEqual(oracle.g15_state(rec(bytes=3000, sha256="x"), "R", 7001), "unknown")
        self.assertEqual(oracle.g15_state(rec(open="fail"), "R", 7001), "unknown")
        self.assertEqual(oracle.g15_state(None, "R", 7001), "unknown")

    def test_filler_is_block_periodic(self):
        # the B pattern gives the same 4096-byte block everywhere, so the LIFO
        # order of reused blocks cannot change the oracle's sha
        p = ut.pattern("B", 0, oracle.DIRECT)
        blocks = {p[i:i + 4096] for i in range(0, len(p), 4096)}
        self.assertEqual(len(blocks), 1)


if __name__ == "__main__":
    unittest.main()
