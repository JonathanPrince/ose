#!/bin/sh
# OSE-202: build the EXP-004 programs with the pinned toolchain and pack them
# into one library XMIT for the guest (RECEIVE into <admin>.OSE.EXP4.LOAD).
# Usage: sh tests/experiments/exp4/build.sh
# Modules (test programs only, unauthorized; never installed outside a
# disposable guest):
#   EXP4D    the driver (batch; PARM RETURN, ABEND, S0C4, DETACH or JOIN,
#            optionally /NOSP1: the control without subpool 1)
#   EXP4C    the child it attaches by name
#   EXP2P    EXP-002's read-only common-storage probe (for step 5)
# The step 5 helper OSEX4H (authorized) is NOT built here: it is assembled
# on the guest from tests/experiments/exp4/step5-setup.jcl.
# Same image, stamps and -Wall rule as tests/experiments/m2/build.sh (OSE-201),
# whose m2util.c is linked in. Output: artifacts/evidence/ose-202/build-exp4/
# {EXP4D,EXP4C,EXP2P,EXP4LOAD.xmit,*.log,sha256.txt}. Exit 0 ok.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
PY=${PYTHON:-$(command -v python3 2>/dev/null || command -v python)}
OUT="$ROOT/artifacts/evidence/ose-202/build-exp4"
die() { echo "exp4 build: $*" >&2; exit 1; }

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
        o=artifacts/evidence/ose-202/build-exp4
        s=tests/experiments/exp4
        e=tests/experiments/exp2
        m=tests/experiments/m2
        for f in $s/exp4d.c $s/exp4c.c $e/exp2p.c $m/m2util.c; do
            cc370 -O1 -Wall -I $m -I $s -c -o /tmp/w.o $f >> $o/wall.log 2>&1
        done
        cc370 -O1 -I $m -I $s -o $o/EXP4D $s/exp4d.c $m/m2util.c -flinker-output=iebcopy > $o/exp4d.log 2>&1
        cc370 -O1 -I $m -I $s -o $o/EXP4C $s/exp4c.c $m/m2util.c -flinker-output=iebcopy > $o/exp4c.log 2>&1
        cc370 -O1 -I $m -o $o/EXP2P $e/exp2p.c $m/m2util.c -flinker-output=iebcopy > $o/exp2p.log 2>&1
        ld370 --pack $o/EXP4D.iebcopy $o/EXP4C.iebcopy $o/EXP2P.iebcopy -o $o/EXP4LOAD -xmit > $o/pack.log 2>&1
        sha256sum $o/EXP4D $o/EXP4C $o/EXP2P $o/EXP4LOAD.xmit > $o/sha256.txt
        for x in EXP4D EXP4C EXP2P; do file370 -v $o/$x > $o/file370-$x.txt; done
    ' || { cat "$OUT"/*.log >&2 2>/dev/null; die "build failed (see $OUT/*.log)"; }
if [ -s "$OUT/wall.log" ]; then cat "$OUT/wall.log" >&2; die "warnings (see $OUT/wall.log)"; fi
cat "$OUT/sha256.txt"
