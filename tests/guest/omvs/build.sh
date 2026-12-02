#!/bin/sh
# OSE-101: build the OMVS shell skeleton (single-user lab only, ADR 0009).
# Usage: sh tests/guest/omvs/build.sh
# Builds five load modules with the pinned toolchain:
#   OMVS     the shell
#   OMVST    the shell with -DOMVS_TEST_HOOKS (guest tests only)
#   OSEJSCB  the read-only JSCBAUTH probe (guest tests only)
#   HELLO    OSE-004 hello (src/utils/hello), the registered /bin/hello
#   ABENDT   test module that ABENDs U0042 (OSE-103, test registry only)
# and packs them into one library XMIT for the guest (RECEIVE into
# <user>.OSE.LOAD). Needs: scripts/build.sh toolchain and libc. Output:
# artifacts/evidence/ose-101/build/{OMVS,OMVST,OSEJSCB,OSELOAD.xmit,
# *.log,sha256.txt,omvsterm.lst}. Same image and stamps as scripts/build.sh,
# so the modules reproduce byte for byte. Exit 0 ok, 1 failure.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
PY=${PYTHON:-$(command -v python3 2>/dev/null || command -v python)}
OUT="$ROOT/artifacts/evidence/ose-101/build"
die() { echo "omvs build: $*" >&2; exit 1; }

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
        o=artifacts/evidence/ose-101/build
        s=src/omvs
        lib="$s/omvsterm.c $s/omvsauth.c"
        shell="$s/omvs.c $s/omvsline.c $s/omvsreg.c $s/omvsexec.c $lib"
        cc370 -O1 -Wall -o $o/OMVS $shell -flinker-output=iebcopy > $o/omvs.log 2>&1
        cc370 -O1 -Wall -DOMVS_TEST_HOOKS -o $o/OMVST $shell \
            -flinker-output=iebcopy > $o/omvst.log 2>&1
        cc370 -O1 -o $o/OSEJSCB $s/osejscb.c $lib -flinker-output=iebcopy > $o/osejscb.log 2>&1
        # OSE-103: the registered external commands (HELLO from OSE-004,
        # unchanged) and the test module ABENDT
        cc370 -O1 -o $o/HELLO src/utils/hello/hello.c -flinker-output=iebcopy > $o/hello.log 2>&1
        cc370 -O1 -I $s -o $o/ABENDT tests/guest/omvs/abendt.c $s/omvsterm.c \
            -flinker-output=iebcopy > $o/abendt.log 2>&1
        ld370 --pack $o/OMVS.iebcopy $o/OMVST.iebcopy $o/OSEJSCB.iebcopy $o/HELLO.iebcopy \
            $o/ABENDT.iebcopy -o $o/OSELOAD -xmit > $o/pack.log 2>&1
        # assembler listing of the terminal adapter, for review of the SVC 93/96 code
        cc370 -O1 -S -o $o/omvsterm.s $s/omvsterm.c
        as370 -a=$o/omvsterm.lst -o $o/omvsterm.o $o/omvsterm.s > $o/as370.log 2>&1
        sha256sum $o/OMVS $o/OMVST $o/OSEJSCB $o/HELLO $o/ABENDT $o/OSELOAD.xmit > $o/sha256.txt
        for m in OMVS OMVST OSEJSCB HELLO ABENDT; do file370 -v $o/$m > $o/file370-$m.txt; done
    ' || { cat "$OUT"/*.log >&2 2>/dev/null; die "build failed (see $OUT/*.log)"; }
cat "$OUT/sha256.txt"
