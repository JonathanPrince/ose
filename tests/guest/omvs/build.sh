#!/bin/sh
# OSE-101: build the OMVS shell skeleton (single-user lab only, ADR 0009).
# Usage: sh tests/guest/omvs/build.sh
# Builds five load modules with the pinned toolchain:
#   OMVS     the shell
#   OMVST    the shell with -DOMVS_TEST_HOOKS (guest tests only)
#   OSEJSCB  the read-only JSCBAUTH probe (guest tests only)
#   HELLO    OSE-004 hello (src/utils/hello), the registered /bin/hello
#   ABENDT   test module that ABENDs U0042 (OSE-103, test registry only)
#   ENVT     test command that prints getenv() results (OSE-104, test
#            registry only)
#   PROCT, PROCU  OSE-203 test command (one source, two names): waits,
#            prints its argv and environment, ends by a given mode
#   LDRCT    OSE-203 collision setup: LOADs the foreign CTHREAD, calls OMVST
#   CTHREAD  OSE-203 foreign thread driver: libc370's driver linked as a
#            module of its own (test library only)
#   PIPEW, PIPER  OSE-204 pipe test command (one source, two names),
#            linked with the OSE file layer and the pipe (src/ipc)
#   TTYT, TTYR  OSE-208 terminal descriptor test command (one source, two
#            names), linked with the OSE file layer with its TPUT seam
#   PIPEC1, PIPEC2, PIPEC3  OSE-209: the pipe test command under three more
#            names (filter stages of a 5-stage foreground job)
#   FSPROBE  OSE-210 probe G-CP and the first full-screen hypotheses (test
#            library only), linked with the screen model and omvsfs.c
#   CAT, WC, HEAD  OSE-211 package OSEUTIL (src/utils/oseutil.ini): the
#            stream utilities /bin/cat, /bin/wc, /bin/head, linked with the
#            OSE file layer and musl getopt.c from the pinned cache (never
#            downloaded here: scripts/upstream/fetch.py --verify musl). Also
#            packed alone into OSEUTIL.xmit, described by OSEUTIL.manifest.json.
# OMVS and OMVST include the OSE-102 file layer (src/libose) and libufs
# from the pinned UFSD source (OSE-104 built-ins). The OSE sources are
# compiled once more with -Wall alone; any warning fails the build.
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
UFSD_COMMIT=$("$PY" -I -c 'import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
print(next(c["commit"] for c in d["components"] if c["name"]=="ufsd"))' "$ROOT/dependencies.lock.json")
SRC="$ROOT/artifacts/cache/src/ufsd"
if [ ! -d "$SRC/.git" ]; then
    git -c core.autocrlf=false clone -q https://github.com/mvslovers/ufsd.git "$SRC" || die "clone ufsd failed"
    git -C "$SRC" config core.autocrlf false
fi
git -C "$SRC" -c core.autocrlf=false checkout -q "$UFSD_COMMIT" || die "checkout ufsd@$UFSD_COMMIT failed"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$UFSD_COMMIT" ] || die "ufsd is not at the pin $UFSD_COMMIT"
[ -z "$(git -C "$SRC" status --porcelain)" ] || die "ufsd working tree is not clean"
docker image inspect "$IMAGE_TAG" >/dev/null 2>&1 || die "no image $IMAGE_TAG: run 'sh scripts/build.sh toolchain' first"
# OSE-211: musl getopt.c from the cache, re-checked against ose.lock.json (ADR 0004)
"$PY" -I "$ROOT/scripts/upstream/fetch.py" --verify musl >/dev/null \
    || die "musl getopt.c is missing or differs from ose.lock.json: run 'python -I scripts/upstream/fetch.py musl'"
MUSL="artifacts/cache/musl/$("$PY" -I -c 'import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
print(next(c["version"] for c in d["components"] if c["name"]=="musl"))' "$ROOT/ose.lock.json")"
# OSE-211: the OSEUTIL members from src/utils/oseutil.ini ("CAT=cat/cat.c ...")
UTIL_MEMBERS=$("$PY" -I -c 'import configparser,sys
p=configparser.ConfigParser(interpolation=None); p.optionxform=str
p.read(sys.argv[1],encoding="utf-8")
print(" ".join(k+"="+v for k,v in p["members"].items()))' "$ROOT/src/utils/oseutil.ini") || die "src/utils/oseutil.ini unreadable"
UTIL_SHARED=$("$PY" -I -c 'import configparser,sys
p=configparser.ConfigParser(interpolation=None); p.optionxform=str
p.read(sys.argv[1],encoding="utf-8")
print(" ".join("src/utils/"+f for f in p["shared"]["sources"].split()))' "$ROOT/src/utils/oseutil.ini") || die "src/utils/oseutil.ini unreadable"
hostpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi; }

rm -rf "$OUT"; mkdir -p "$OUT"
MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 \
    -e ASMDATE=10/21/26 -e ASMTIME=13.55 -e LDDATE=26294 -e LDTIME=135500 \
    -e PATH=/ose/artifacts/toolchain/bin:/usr/local/bin:/usr/bin:/bin \
    -e MUSL="$MUSL" -e UTIL_MEMBERS="$UTIL_MEMBERS" -e UTIL_SHARED="$UTIL_SHARED" \
    -v "$(hostpath "$ROOT"):/ose" -w /ose "$IMAGE_TAG" sh -euc '
        o=artifacts/evidence/ose-101/build
        s=src/omvs
        u=artifacts/cache/src/ufsd
        lib="$s/omvsterm.c $s/omvsauth.c"
        inc="-I src/libose/include -I src/libose -I $u/include -I $s"
        own="$s/omvs.c $s/omvsline.c $s/omvsreg.c $s/omvsexec.c $s/omvsargs.c $s/omvsenv.c $s/omvscmd.c $lib"
        own="$own $s/omvsredir.c"      # OSE-212: the redirection target
        # OSE-203: the process prototype (src/process)
        p=src/process
        own="$own $p/prargv.c $p/prenv.c $p/prbind.c $p/prstat.c $p/prtab.c $p/prspawn.c"
        # OSE-204: the bounded pipe (src/ipc) and libose pipe descriptors
        ipc="src/ipc/osepipe.c src/ipc/osepipw.c src/ipc/osetty.c"
        own="$own $ipc"
        fs="src/libose/osefs.c src/libose/osemap.c src/libose/osestub.c src/libose/osepfd.c"
        # OSE-208: the terminal descriptors
        fs="$fs src/libose/osetfd.c src/libose/osetfdw.c"
        # OSE-210: the TTY descriptors and the screen model of the full-screen shell
        fs="$fs src/libose/osettyf.c"
        own="$own $s/omvsscr.c $s/omvsfs.c"
        # warnings: the OSE sources alone, both builds; none allowed
        for f in $own $fs; do
            cc370 -O1 -Wall $inc -c -o /tmp/w.o $f >> $o/wall.log 2>&1
            cc370 -O1 -Wall -DOMVS_TEST_HOOKS $inc -c -o /tmp/w.o $f >> $o/wall.log 2>&1
        done
        cc370 -O1 -Wall -DOSE_PFD_SEAM $inc -c -o /tmp/w.o src/libose/osepfd.c >> $o/wall.log 2>&1
        cc370 -O1 -Wall -DOSE_TFD_SEAM $inc -c -o /tmp/w.o src/libose/osetfd.c >> $o/wall.log 2>&1
        for d in "" -DOMVS_TEST_HOOKS; do
            cc370 -O1 -Wall $d $inc -c -o /tmp/w.o $s/omvsfs.c >> $o/wall.log 2>&1
        done
        cc370 -O1 -Wall -I $s -c -o /tmp/w.o tests/guest/tty/fsprobe.c >> $o/wall.log 2>&1
        # OSE-211: the utilities, their library and the unchanged musl getopt.c
        uinc="$inc -I src/utils/lib -I src/utils/lib/musl"
        for f in $UTIL_SHARED $MUSL/src/misc/getopt.c; do
            cc370 -O1 -Wall $uinc -c -o /tmp/w.o $f >> $o/wall.log 2>&1
        done
        for mf in $UTIL_MEMBERS; do
            cc370 -O1 -Wall $uinc -c -o /tmp/w.o src/utils/${mf#*=} >> $o/wall.log 2>&1
        done
        for f in tests/guest/omvs/omvsth.c tests/guest/omvs/envt.c src/cmds/oseenv.c src/cmds/oseenvw.c \
                 tests/guest/process/proct.c tests/guest/process/ldrct.c tests/guest/process/ctfgn.c \
                 tests/guest/ipc/pipet.c tests/guest/tty/ttyt.c; do
            cc370 -O1 -Wall -DOMVS_TEST_HOOKS -DOSE_PFD_SEAM -DOSE_TFD_SEAM $inc -I src/cmds -c -o /tmp/w.o $f >> $o/wall.log 2>&1
        done
        cc370 -O1 $inc -o $o/OMVS $own $fs $u/client/libufs.c -flinker-output=iebcopy > $o/omvs.log 2>&1
        cc370 -O1 -DOMVS_TEST_HOOKS $inc -o $o/OMVST $own $fs tests/guest/omvs/omvsth.c $u/client/libufs.c \
            -flinker-output=iebcopy > $o/omvst.log 2>&1
        cc370 -O1 -o $o/OSEJSCB $s/osejscb.c $lib -flinker-output=iebcopy > $o/osejscb.log 2>&1
        # OSE-103: the registered external commands (HELLO from OSE-004,
        # unchanged) and the test module ABENDT
        cc370 -O1 -o $o/HELLO src/utils/hello/hello.c -flinker-output=iebcopy > $o/hello.log 2>&1
        cc370 -O1 -I $s -o $o/ABENDT tests/guest/omvs/abendt.c $s/omvsterm.c \
            -flinker-output=iebcopy > $o/abendt.log 2>&1
        # OSE-104: the test command ENVT, with the command-side environment import
        cc370 -O1 -I $s -I src/cmds -o $o/ENVT tests/guest/omvs/envt.c src/cmds/oseenv.c src/cmds/oseenvw.c \
            $s/omvsterm.c -flinker-output=iebcopy > $o/envt.log 2>&1
        # OSE-203: the process test modules
        for m in PROCT PROCU; do
            cc370 -O1 -I $s -I src/cmds -o $o/$m tests/guest/process/proct.c $s/omvsauth.c src/cmds/oseenv.c src/cmds/oseenvw.c \
                $s/omvsterm.c -flinker-output=iebcopy > $o/proc-$m.log 2>&1
        done
        cc370 -O1 -I $s -o $o/LDRCT tests/guest/process/ldrct.c $s/omvsexec.c $s/omvsterm.c \
            -flinker-output=iebcopy > $o/ldrct.log 2>&1
        # OSE-204: the pipe test modules; only they arm the libose close seam
        for m in PIPEW PIPER PIPEC1 PIPEC2 PIPEC3; do
            cc370 -O1 -DOSE_PFD_SEAM $inc -o $o/$m tests/guest/ipc/pipet.c $fs $ipc $s/omvsterm.c $u/client/libufs.c \
                -flinker-output=iebcopy > $o/pipe-$m.log 2>&1
        done
        # OSE-208: the terminal test modules; only they arm the TPUT seam
        for m in TTYT TTYR; do
            cc370 -O1 -DOSE_TFD_SEAM $inc -o $o/$m tests/guest/tty/ttyt.c $fs $ipc $s/omvsterm.c $u/client/libufs.c \
                -flinker-output=iebcopy > $o/tty-$m.log 2>&1
        done
        # OSE-210: probe G-CP and the full-screen calls (test library only)
        cc370 -O1 -I $s -o $o/FSPROBE tests/guest/tty/fsprobe.c $s/omvsscr.c $s/omvsfs.c $s/omvsterm.c \
            -flinker-output=iebcopy > $o/fsprobe.log 2>&1
        # OSE-211: the OSEUTIL members (unauthorized; the OSE file layer as PIPEC1,
        # without its test seams), then OSEUTIL.xmit of only these members
        util=""
        for mf in $UTIL_MEMBERS; do
            m=${mf%%=*}
            cc370 -O1 $uinc -o $o/$m src/utils/${mf#*=} $UTIL_SHARED $MUSL/src/misc/getopt.c \
                $fs $ipc $s/omvsterm.c $u/client/libufs.c -flinker-output=iebcopy > $o/util-$m.log 2>&1
            util="$util $o/$m.iebcopy"
        done
        ld370 --pack $util -o $o/OSEUTIL -xmit > $o/pack-oseutil.log 2>&1
        cc370 -O1 -c -o /tmp/ctfgn.o tests/guest/process/ctfgn.c > $o/ctfgn.log 2>&1
        ld370 -o $o/CTHREAD --name CTHREAD --entry CTHREAD -L artifacts/toolchain/cc370/lib -l c \
            /tmp/ctfgn.o -iebcopy --map $o/cthread.map >> $o/ctfgn.log 2>&1
        ld370 --pack $o/OMVS.iebcopy $o/OMVST.iebcopy $o/OSEJSCB.iebcopy $o/HELLO.iebcopy \
            $o/ABENDT.iebcopy $o/ENVT.iebcopy $o/PROCT.iebcopy $o/PROCU.iebcopy $o/LDRCT.iebcopy \
            $o/CTHREAD.iebcopy $o/PIPEW.iebcopy $o/PIPER.iebcopy $o/TTYT.iebcopy $o/TTYR.iebcopy \
            $o/PIPEC1.iebcopy $o/PIPEC2.iebcopy $o/PIPEC3.iebcopy $o/FSPROBE.iebcopy $util \
            -o $o/OSELOAD -xmit > $o/pack.log 2>&1
        # assembler listing of the terminal adapter, for review of the SVC 93/96 code
        cc370 -O1 -S -o $o/omvsterm.s $s/omvsterm.c
        as370 -a=$o/omvsterm.lst -o $o/omvsterm.o $o/omvsterm.s > $o/as370.log 2>&1
        # OSE-210: the same for the full-screen calls (SVC 93/94)
        cc370 -O1 -S -o $o/omvsfs.s $s/omvsfs.c
        as370 -a=$o/omvsfs.lst -o $o/omvsfs.o $o/omvsfs.s >> $o/as370.log 2>&1
        sha256sum $o/OMVS $o/OMVST $o/OSEJSCB $o/HELLO $o/ABENDT $o/ENVT $o/PROCT $o/PROCU $o/LDRCT \
            $o/CTHREAD $o/PIPEW $o/PIPER $o/TTYT $o/TTYR $o/PIPEC1 $o/PIPEC2 $o/PIPEC3 $o/FSPROBE \
            $(for f in $util; do echo ${f%.iebcopy}; done) $o/OSELOAD.xmit $o/OSEUTIL.xmit > $o/sha256.txt
        for m in OMVS OMVST OSEJSCB HELLO ABENDT ENVT PROCT PROCU LDRCT CTHREAD PIPEW PIPER TTYT TTYR PIPEC1 PIPEC2 PIPEC3 FSPROBE \
                 $(for mf in $UTIL_MEMBERS; do echo ${mf%%=*}; done); do
            file370 -v $o/$m > $o/file370-$m.txt
        done
    ' || { cat "$OUT"/*.log >&2 2>/dev/null; die "build failed (see $OUT/*.log)"; }
if [ -s "$OUT/wall.log" ]; then cat "$OUT/wall.log" >&2; die "warnings in the OSE sources (see $OUT/wall.log)"; fi
echo "ufsd $UFSD_COMMIT" >> "$OUT/sha256.txt"
# OSE-211: the OSEUTIL manifest (members, hashes, source commit, notices)
"$PY" -I "$ROOT/tests/guest/omvs/oseutil_manifest.py" "$OUT" > "$OUT/OSEUTIL.manifest.json" \
    || die "OSEUTIL manifest failed"
cat "$OUT/sha256.txt"
