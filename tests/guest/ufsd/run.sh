#!/bin/sh
# OSE-006: UFSD cross-address-space guest tests T-UFSD-001..008.
# Usage: sh tests/guest/ufsd/run.sh [TESTS]
#   TESTS  optional comma-separated subset (e.g. T001,T002); default all
# Env:   DASD_VOLUME  disposable guest volume (default ose-g006-a); it is
#                     REPLACED from the snapshot BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
# Steps: build UFSTEST (tests/guest/ufsd/build.sh), lease the volume, restore
# the baseline into it, phase 1 (IPL; T001 T002 T004 T005 T006 T007, T003
# write; clean shutdown), phase 2 (IPL; T003 read-back, T008; shutdown).
# Evidence: artifacts/evidence/ose-006/guest/runs/<UTC>-<pid>/{phase1,phase2,summary.txt}.
# Exit 0 only if both phases passed (no FAIL, no UFSD ABEND, clean shutdowns).
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g006-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=OSE-006
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
TESTS=${1:-}
OUT="$ROOT/artifacts/evidence/ose-006/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-006/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run disruptive tests on $DASD_VOLUME" ;; esac

sh "$ROOT/tests/guest/ufsd/build.sh" || die "UFSTEST build failed"
guest_lease_begin
"$PY" -I "$ROOT/scripts/guest/guest.py" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$ROOT/scripts/guest/guest.py" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$ROOT/scripts/guest/guest.py" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT)"

rc1=0; rc2=0
guest_run ose-ufsd /ose/tests/guest/ufsd/ufsd_guest.py phase1 --phase 1 \
    --xmit /ose/artifacts/evidence/ose-006/build/UFSTEST.xmit ${TESTS:+--tests "$TESTS"} || rc1=$?
guest_run ose-ufsd /ose/tests/guest/ufsd/ufsd_guest.py phase2 --phase 2 ${TESTS:+--tests "$TESTS"} || rc2=$?
{
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$ROOT/artifacts/evidence/ose-006/build/sha256.txt"
    grep -h '^RESULT \|^phase[12]: ok=' "$OUT/phase1/console.txt" "$OUT/phase2/console.txt" 2>/dev/null || true
    echo "phase1 rc=$rc1 phase2 rc=$rc2"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ]
