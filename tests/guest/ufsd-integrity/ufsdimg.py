"""OSE-020: read and patch UFS370 disk images (ufsd-utils doc/ufsdisk-spec.md
at the pinned ufsd-utils 1.0.1, 78a1c8a). Pure Python, no I/O but bytes, so
tests/host/test_ufsd_integrity.py can test it on a synthetic image.

Only what OSE-020 needs: find a file in the root directory and set one inode's
single-indirect pointer (addr[16]) to a block outside the data set, so that
UFSD's read of the indirect block fails with a real I/O error (G-15, audit
U-7.6a path (a)). Everything else in the image stays as ufsd-utils wrote it.
"""
import struct

ILIST = 2                 # inode list start sector (spec 4: always 2)
INODE = 128               # bytes per inode (spec 5.1)
DIRENT = 64               # bytes per directory entry (spec 6)
ADDR = 0x34               # addr[0..18] in the inode (spec 5.1)
SINDIRECT = 16            # addr index of the single indirect block (spec 5.5)
ROOT_INO = 2


def blksize(img: bytes) -> int:
    """The image's sector size. The superblock is sector 1, so its offset
    depends on the size it records: try each size ufsd-utils allows
    (512..8192) and take the one whose blksize_shift (0x1F4) agrees."""
    for shift in range(9, 14):
        bs = 1 << shift
        if len(img) >= 2 * bs and struct.unpack_from(">I", img, bs + 0x1F4)[0] == shift:
            return bs
    raise ValueError("no superblock with a matching blksize_shift")


def superblock(img: bytes) -> dict:
    bs = blksize(img)
    f = struct.unpack_from(">IIBBBBIIIII", img, bs)
    return {"blksize": bs, "datablock_start": f[0], "volume_size": f[1],
            "total_freeblock": f[7], "total_freeinode": f[8], "nfreeblock": f[10],
            "inodes_per_block": struct.unpack_from(">I", img, bs + 0x1F0)[0]}


def inode_offset(img: bytes, ino: int) -> int:
    bs = blksize(img)
    ipb = bs // INODE
    return (ILIST + (ino - 1) // ipb) * bs + ((ino - 1) % ipb) * INODE


def inode(img: bytes, ino: int) -> dict:
    o = inode_offset(img, ino)
    mode, nlink, size = struct.unpack_from(">HHI", img, o)
    addr = list(struct.unpack_from(">19I", img, o + ADDR))
    return {"ino": ino, "mode": mode, "nlink": nlink, "size": size, "addr": addr}


def root_entries(img: bytes) -> dict:
    """name -> inode number, from every entry of the root directory's direct
    blocks. The whole block is scanned, not just `size` bytes: ufsd-utils
    1.0.1 adds entries without raising the root's size (observed: size 128
    with five entries), and its own ls scans the block the same way."""
    bs = blksize(img)
    root = inode(img, ROOT_INO)
    out = {}
    for blk in root["addr"][:SINDIRECT]:
        if not blk:
            continue
        for off in range(0, bs, DIRENT):
            ino = struct.unpack_from(">I", img, blk * bs + off)[0]
            raw = img[blk * bs + off + 4: blk * bs + off + DIRENT].split(b"\0", 1)[0]
            if ino:
                out[raw.decode("cp037")] = ino
    return out


def set_indirect(img: bytearray, name: str, block: int) -> dict:
    """Point addr[16] of root-directory file `name` at `block`; returns the
    inode before the change. Refuses a file without an indirect block."""
    ino = root_entries(bytes(img)).get(name)
    if not ino:
        raise KeyError(f"{name} not in the root directory")
    before = inode(bytes(img), ino)
    if not before["addr"][SINDIRECT]:
        raise ValueError(f"{name} has no single indirect block")
    struct.pack_into(">I", img, inode_offset(bytes(img), ino) + ADDR + 4 * SINDIRECT, block)
    return before
