#!/bin/sh
# OSE-102: build the POSIX file layer test client POSIXT (single-user lab
# only, ADR 0009): tests/guest/posix/posixt.c with src/libose/*.c and libufs
# from the pinned UFSD source, with the pinned toolchain.
# Usage: sh tests/guest/posix/build.sh
# Needs: scripts/build.sh toolchain and libc (artifacts/toolchain). Output:
# artifacts/evidence/ose-102/build/{POSIXT,POSIXT.xmit,build.log,sha256.txt}.
# Same image and reproducibility stamps as scripts/build.sh and the OSE-006
# build, so the module reproduces byte for byte. The library sources are
# compiled with -Wall; any warning fails the build. Exit 0 ok, 1 failure.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
PY=${PYTHON:-$(command -v python3 2>/dev/null || command -v python)}
UFSD_COMMIT=$("$PY" -I -c 'import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
print(next(c["commit"] for c in d["components"] if c["name"]=="ufsd"))' "$ROOT/dependencies.lock.json")
SRC="$ROOT/artifacts/cache/src/ufsd"
OUT="$ROOT/artifacts/evidence/ose-102/build"
die() { echo "posix build: $*" >&2; exit 1; }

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
MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 \
    -e ASMDATE=10/21/26 -e ASMTIME=13.55 -e LDDATE=26294 -e LDTIME=135500 \
    -e PATH=/ose/artifacts/toolchain/bin:/usr/local/bin:/usr/bin:/bin \
    -v "$(hostpath "$ROOT"):/ose" -w /ose "$IMAGE_TAG" sh -euc '
        o=artifacts/evidence/ose-102/build
        u=artifacts/cache/src/ufsd
        inc="-I src/libose/include -I src/libose -I $u/include"
        # the layer alone, with warnings on: none allowed
        for f in osemap osefs osestub; do
            cc370 -O1 -Wall $inc -c -o $o/$f.o src/libose/$f.c >> $o/wall.log 2>&1
        done
        cc370 -O1 $inc -o $o/POSIXT tests/guest/posix/posixt.c src/libose/osefs.c src/libose/osestub.c \
            src/libose/osemap.c $u/client/libufs.c -flinker-output=xmit > $o/build.log 2>&1
        sha256sum $o/POSIXT $o/POSIXT.xmit > $o/sha256.txt
        file370 -v $o/POSIXT > $o/file370-lmod.txt
    ' || { cat "$OUT"/*.log >&2 2>/dev/null; die "build failed (see $OUT/*.log)"; }
if [ -s "$OUT/wall.log" ]; then cat "$OUT/wall.log" >&2; die "warnings in src/libose (see $OUT/wall.log)"; fi
echo "ufsd $UFSD_COMMIT" >> "$OUT/sha256.txt"
cat "$OUT/sha256.txt"
