#!/bin/sh
# OSE-006: build the UFSD test client UFSTEST (src/utils/ufstest/ufstest.c)
# with the pinned toolchain, linked with libufs from the pinned UFSD source.
# Usage: sh tests/guest/ufsd/build.sh
# Needs: scripts/build.sh toolchain and libc (artifacts/toolchain). Output:
# artifacts/evidence/ose-006/build/{UFSTEST,UFSTEST.xmit,link.log,sha256.txt}.
# The toolchain image and reproducibility stamps are the ones scripts/build.sh
# uses (vendored platform file, not edited here). Exit 0 ok, 1 failure.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
PY=${PYTHON:-$(command -v python3 2>/dev/null || command -v python)}
UFSD_COMMIT=$("$PY" -I -c 'import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
print(next(c["commit"] for c in d["components"] if c["name"]=="ufsd"))' "$ROOT/dependencies.lock.json")
SRC="$ROOT/artifacts/cache/src/ufsd"
OUT="$ROOT/artifacts/evidence/ose-006/build"
die() { echo "ufsd build: $*" >&2; exit 1; }

[ -f "$ROOT/artifacts/toolchain/bin/cc370" ] || die "run 'sh scripts/build.sh toolchain' first"
[ -f "$ROOT/artifacts/toolchain/cc370/lib/libc.a" ] || die "run 'sh scripts/build.sh libc' first"
if [ ! -d "$SRC/.git" ]; then
    git -c core.autocrlf=false clone -q https://github.com/mvslovers/ufsd.git "$SRC" || die "clone ufsd failed"
    git -C "$SRC" config core.autocrlf false
fi
git -C "$SRC" -c core.autocrlf=false checkout -q "$UFSD_COMMIT" || die "checkout ufsd@$UFSD_COMMIT failed"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$UFSD_COMMIT" ] || die "ufsd is not at the pin $UFSD_COMMIT"
[ -z "$(git -C "$SRC" status --porcelain)" ] || die "ufsd working tree is not clean"

DEB_DIGEST=$("$PY" -I "$ROOT/scripts/lib/debpins.py" digest toolchain) || die "debpins: lock invalid"
IMAGE_TAG="ose-toolchain:ose004-$DEB_DIGEST"
docker image inspect "$IMAGE_TAG" >/dev/null 2>&1 || die "no image $IMAGE_TAG: run 'sh scripts/build.sh toolchain' first"
hostpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi; }

rm -rf "$OUT"; mkdir -p "$OUT"
# Stamps as in scripts/build.sh, so the module reproduces byte for byte.
MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 \
    -e ASMDATE=10/21/26 -e ASMTIME=13.55 -e LDDATE=26294 -e LDTIME=135500 \
    -e PATH=/ose/artifacts/toolchain/bin:/usr/local/bin:/usr/bin:/bin \
    -v "$(hostpath "$ROOT"):/ose" -w /ose "$IMAGE_TAG" sh -euc '
        o=artifacts/evidence/ose-006/build
        u=artifacts/cache/src/ufsd
        cc370 -O1 -I $u/include -o $o/UFSTEST src/utils/ufstest/ufstest.c $u/client/libufs.c \
            -flinker-output=xmit > $o/link.log 2>&1
        sha256sum $o/UFSTEST $o/UFSTEST.xmit > $o/sha256.txt
        file370 -v $o/UFSTEST > $o/file370-lmod.txt
    ' || { cat "$OUT/link.log" >&2 2>/dev/null; die "build failed (see $OUT/link.log)"; }
echo "ufsd $UFSD_COMMIT" >> "$OUT/sha256.txt"
cat "$OUT/sha256.txt"
