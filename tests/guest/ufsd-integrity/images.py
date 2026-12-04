"""OSE-020: build the five test disks (run by build.sh in the tools image).

  python3 -I images.py --out DIR --asset ufsd-utils-linux-amd64.tar.gz \
      --conf artifacts/cache/src/sysgen/mvslovers.conf

ufsd-utils is the pinned 1.0.1 release asset that sysgen itself uses
(dependencies.lock.json "ufsd-utils"; licence UNRESOLVED, so it is used
locally only and nothing it produces is redistributed). Its sha256 must
match the one sysgen's mvslovers.conf pins for linux-amd64.

Disks (512K, blksize 4096, root owned by IBMUSER/ADMIN):
  g6a g6b g6c   empty; G-6 mounts them at /G6A /G6B /G6C
  g15a g15b     big.bin and big2.bin of 100000 bytes (16 direct blocks and a
                single indirect block) and keep.bin of 20000 bytes; then
                addr[16] of big.bin and big2.bin points at BAD_BLOCK, outside
                the data set, so UFSD's read of the indirect block fails
                (G-15 path (a)); keep.bin is the untouched control.
Writes DIR/<disk>.img, DIR/images.json (patterns, inode numbers, the
inodes before the patch) and prints sha256 of every image.
"""
import argparse
import configparser
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ufsdimg  # noqa: E402

sys.path.insert(0, str(HERE.parent / "ufsd"))
import ufsdtest as ut  # noqa: E402

SIZE = "512K"
BAD_BLOCK = 1000           # a 512K disk has 128 blocks; any track rounding stays far below
FILES = {"g15a": [("big.bin", "R", 7001, 100000), ("big2.bin", "R", 7002, 100000),
                  ("keep.bin", "R", 7003, 20000)],
         "g15b": [("big.bin", "R", 7101, 100000), ("big2.bin", "R", 7102, 100000),
                  ("keep.bin", "R", 7103, 20000)]}
PATCH = ["big.bin", "big2.bin"]
DISKS = ["g6a", "g6b", "g6c", "g15a", "g15b"]


def tool(asset: Path, conf: Path, tmp: Path) -> Path:
    want = configparser.ConfigParser()
    want.read(conf, encoding="utf-8")
    pin = want["ufsd-utils"]["sha256-linux-amd64"]
    got = hashlib.sha256(asset.read_bytes()).hexdigest()
    if got != pin:
        raise SystemExit(f"ufsd-utils asset sha256 {got} != pinned {pin}")
    with tarfile.open(asset) as t:          # one regular file; read it, never extract paths
        member = t.getmember("ufsd-utils-linux-amd64")
        if not member.isfile():
            raise SystemExit("ufsd-utils asset: member is not a regular file")
        exe = tmp / "ufsd-utils-linux-amd64"
        exe.write_bytes(t.extractfile(member).read())
    exe.chmod(0o755)
    return exe


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--asset", type=Path, required=True)
    a.add_argument("--conf", type=Path, required=True)
    args = a.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    man = {"size": SIZE, "bad_block": BAD_BLOCK, "disks": {}}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        exe = tool(args.asset, args.conf, tmp)
        for d in DISKS:
            img = args.out / f"{d}.img"
            img.unlink(missing_ok=True)
            subprocess.run([str(exe), "create", str(img), "--size", SIZE, "--blksize", "4096",
                            "--owner", "IBMUSER", "--group", "ADMIN"], check=True, capture_output=True)
            entry = {"files": {}}
            for name, kind, seed, size in FILES.get(d, []):
                src = tmp / name
                src.write_bytes(ut.pattern(kind, seed, size))
                subprocess.run([str(exe), "cp", "-b", str(src), f"{img}:/{name}"], check=True,
                               capture_output=True)
                entry["files"][name] = {"kind": kind, "seed": seed, "size": size,
                                        "sha256": ut.sha(kind, seed, size),
                                        "sha256_direct": ut.sha(kind, seed, min(size, 16 * 4096))}
            data = bytearray(img.read_bytes())
            names = ufsdimg.root_entries(bytes(data))
            for name in entry["files"]:
                entry["files"][name]["ino"] = names[name]
            if d in FILES:
                entry["patched"] = {n: ufsdimg.set_indirect(data, n, BAD_BLOCK) for n in PATCH}
                img.write_bytes(bytes(data))
            entry["superblock"] = ufsdimg.superblock(bytes(data))
            entry["sha256"] = hashlib.sha256(bytes(data)).hexdigest()
            man["disks"][d] = entry
            print(f"{entry['sha256']}  {img.name}")
    (args.out / "images.json").write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
