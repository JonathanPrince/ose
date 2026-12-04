#!/bin/sh
# OSE-020: UFSD integrity gaps G-6 (unmount with open handles) and G-15
# (block double allocation after an I/O failure) on a disposable guest.
# Usage: sh tests/guest/ufsd-integrity/run.sh
# Env:   DASD_VOLUME    disposable guest volume (default ose-g020-a); REPLACED
#                       from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner label (default OSE-020)
# Steps: build UFSTEST (tests/guest/ufsd/build.sh, unchanged) and the five
# test disk images (images.py with the pinned ufsd-utils asset), lease the
# volume, restore the baseline into it, one guest run (integrity_guest.py).
# Evidence: artifacts/evidence/ose-020/guest/runs/<UTC>-<pid>/{run,summary.txt}.
# Exit 0 if every planned observation was made, UFSD did not ABEND and the
# shutdown was clean, whatever the G-6/G-15 verdicts are.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g020-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-020}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-020/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-020/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run disruptive tests on $DASD_VOLUME" ;; esac
BUILD="$ROOT/artifacts/evidence/ose-020/build"

sh "$ROOT/tests/guest/ufsd/build.sh" || die "UFSTEST build failed"
mkdir -p "$BUILD"
cp "$ROOT/artifacts/evidence/ose-006/build/UFSTEST.xmit" "$ROOT/artifacts/evidence/ose-006/build/sha256.txt" "$BUILD/"
MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 -v "$(hostpath "$ROOT"):/ose" -w /ose "$HERC_IMAGE" \
    python3 -I tests/guest/ufsd-integrity/images.py --out artifacts/evidence/ose-020/build \
    --asset artifacts/cache/assets/ufsd-utils-linux-amd64.tar.gz \
    --conf artifacts/cache/src/sysgen/mvslovers.conf > "$BUILD/images.txt" || die "image build failed"

guest_lease_begin
"$PY" -I "$ROOT/scripts/guest/guest.py" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$ROOT/scripts/guest/guest.py" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$ROOT/scripts/guest/guest.py" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT); disposable volume only"

rc=0
guest_run ose-integrity /ose/tests/guest/ufsd-integrity/integrity_guest.py run \
    --xmit /ose/artifacts/evidence/ose-020/build/UFSTEST.xmit \
    --images /ose/artifacts/evidence/ose-020/build || rc=$?
{
    echo "OSE-020 UFSD integrity (G-6, G-15) - disposable volume, single-user lab"
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$BUILD/sha256.txt" "$BUILD/images.txt"
    grep -h '^CHECK \|^OBS \|^ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "rc=$rc"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
