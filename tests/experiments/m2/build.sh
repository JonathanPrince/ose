#!/bin/sh
# OSE-201: build the M2 experiment programs with the pinned toolchain and
# pack them into one library XMIT for the guest (RECEIVE into <user>.OSE.M2.LOAD).
# Usage: sh tests/experiments/m2/build.sh
# Modules (test programs only, unauthorized; never installed outside a
# disposable guest):
#   EXP1     EXP-001 subtask creation cost and capacity
#   EXPDRV   EXP-003 driver; EXPA, EXPB the attached programs (linked
#            without --rent/--reus, as the design requires)
#   EXP5     EXP-005 ACEE and ASXBPSWD probe
# Same image and reproducibility stamps as tests/guest/omvs/build.sh
# (scripts/build.sh). The sources are compiled once with -Wall; any
# warning fails the build. Output: artifacts/evidence/ose-201/build/
# {EXP1,EXPDRV,EXPA,EXPB,EXP5,M2LOAD.xmit,*.log,sha256.txt}. Exit 0 ok.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
PY=${PYTHON:-$(command -v python3 2>/dev/null || command -v python)}
OUT="$ROOT/artifacts/evidence/ose-201/build"
die() { echo "m2 build: $*" >&2; exit 1; }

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
        o=artifacts/evidence/ose-201/build
        s=tests/experiments/m2
        for f in $s/m2util.c $s/exp1.c $s/exp3com.c $s/exp3drv.c $s/exp3a.c $s/exp3b.c $s/exp5.c; do
            cc370 -O1 -Wall -I $s -c -o /tmp/w.o $f >> $o/wall.log 2>&1
        done
        cc370 -O1 -I $s -o $o/EXP1 $s/exp1.c $s/m2util.c -flinker-output=iebcopy > $o/exp1.log 2>&1
        cc370 -O1 -I $s -o $o/EXPDRV $s/exp3drv.c $s/exp3com.c $s/m2util.c -flinker-output=iebcopy > $o/expdrv.log 2>&1
        cc370 -O1 -I $s -o $o/EXPA $s/exp3a.c $s/exp3com.c $s/m2util.c -flinker-output=iebcopy > $o/expa.log 2>&1
        cc370 -O1 -I $s -o $o/EXPB $s/exp3b.c $s/exp3com.c $s/m2util.c -flinker-output=iebcopy > $o/expb.log 2>&1
        cc370 -O1 -I $s -o $o/EXP5 $s/exp5.c $s/m2util.c -flinker-output=iebcopy > $o/exp5.log 2>&1
        ld370 --pack $o/EXP1.iebcopy $o/EXPDRV.iebcopy $o/EXPA.iebcopy $o/EXPB.iebcopy $o/EXP5.iebcopy \
            -o $o/M2LOAD -xmit > $o/pack.log 2>&1
        sha256sum $o/EXP1 $o/EXPDRV $o/EXPA $o/EXPB $o/EXP5 $o/M2LOAD.xmit > $o/sha256.txt
        for m in EXP1 EXPDRV EXPA EXPB EXP5; do file370 -v $o/$m > $o/file370-$m.txt; done
    ' || { cat "$OUT"/*.log >&2 2>/dev/null; die "build failed (see $OUT/*.log)"; }
if [ -s "$OUT/wall.log" ]; then cat "$OUT/wall.log" >&2; die "warnings (see $OUT/wall.log)"; fi
cat "$OUT/sha256.txt"
