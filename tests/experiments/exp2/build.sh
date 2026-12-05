#!/bin/sh
# OSE-202: build the EXP-002 programs with the pinned toolchain and pack them
# into one library XMIT for the guest (RECEIVE into <admin>.OSE.EXP2.LOAD).
# Usage: sh tests/experiments/exp2/build.sh
# Modules (test programs only, unauthorized; never installed outside a
# disposable guest):
#   OSEXP2   the started program of SYS2.PROCLIB(OSEXP2) (WTO, wait for STOP)
#   EXP2P    the read-only common-storage and ASVT probe (batch)
# Same image, stamps and -Wall rule as tests/experiments/m2/build.sh (OSE-201),
# whose m2util.c is linked in. Output: artifacts/evidence/ose-202/build-exp2/
# {OSEXP2,EXP2P,EXP2LOAD.xmit,*.log,sha256.txt}. Exit 0 ok.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
PY=${PYTHON:-$(command -v python3 2>/dev/null || command -v python)}
OUT="$ROOT/artifacts/evidence/ose-202/build-exp2"
die() { echo "exp2 build: $*" >&2; exit 1; }

[ -f "$ROOT/artifacts/toolchain/bin/cc370" ] || die "run 'sh scripts/build.sh toolchain' first"
[ -f "$ROOT/artifacts/toolchain/cc370/lib/libc.a" ] || die "run 'sh scripts/build.sh libc' first"
DEB_DIGEST=$("$PY" -I "$ROOT/scripts/lib/debpins.py" digest toolchain) || die "debpins: lock invalid"
IMAGE_TAG="ose-toolchain:ose004-$DEB_DIGEST"
docker image inspect "$IMAGE_TAG" >/dev/null 2>&1 || die "no image $IMAGE_TAG: run 'sh scripts/build.sh toolchain' first"
hostpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi; }

rm -rf "$OUT"; mkdir -p "$OUT"
MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 \
    -e ASMDATE=10/21/26 -e ASMTIME=13.55 -e LDDATE=26294 -e LDTIME=135500 \
    -e PATH=/ose/artifacts/toolchain/bin:/usr/local/bin:/usr/bin:/bin \
    -v "$(hostpath "$ROOT"):/ose" -w /ose "$IMAGE_TAG" sh -euc '
        o=artifacts/evidence/ose-202/build-exp2
        s=tests/experiments/exp2
        m=tests/experiments/m2
        for f in $s/osexp2.c $s/exp2p.c; do
            cc370 -O1 -Wall -I $m -c -o /tmp/w.o $f >> $o/wall.log 2>&1
        done
        cc370 -O1 -I $m -o $o/OSEXP2 $s/osexp2.c $m/m2util.c -flinker-output=iebcopy > $o/osexp2.log 2>&1
        cc370 -O1 -I $m -o $o/EXP2P $s/exp2p.c $m/m2util.c -flinker-output=iebcopy > $o/exp2p.log 2>&1
        ld370 --pack $o/OSEXP2.iebcopy $o/EXP2P.iebcopy -o $o/EXP2LOAD -xmit > $o/pack.log 2>&1
        sha256sum $o/OSEXP2 $o/EXP2P $o/EXP2LOAD.xmit > $o/sha256.txt
        for x in OSEXP2 EXP2P; do file370 -v $o/$x > $o/file370-$x.txt; done
    ' || { cat "$OUT"/*.log >&2 2>/dev/null; die "build failed (see $OUT/*.log)"; }
if [ -s "$OUT/wall.log" ]; then cat "$OUT/wall.log" >&2; die "warnings (see $OUT/wall.log)"; fi
cat "$OUT/sha256.txt"
