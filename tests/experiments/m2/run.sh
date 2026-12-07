#!/bin/sh
# OSE-201: M2 experiments EXP-006, EXP-005, EXP-003 and EXP-001 on a
# disposable guest (no authorized code, no START, no system-library change).
# Usage: sh tests/experiments/m2/run.sh [ONLY]     ONLY e.g. 6,5 (default all)
# Env:   DASD_VOLUME    disposable guest volume (default ose-g201-a); it is
#                       REPLACED from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner label (default OSE-201)
# Steps: build (tests/experiments/m2/build.sh), lease the volume, restore the
# baseline into it, one guest run (m2_guest.py), clean shutdown.
# Evidence: artifacts/evidence/ose-201/guest/runs/<UTC>-<pid>/{run,summary.txt},
# every guest password redacted. Exit 0 if every planned experiment produced
# output and the shutdown was clean, whatever the results are.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ONLY=${1:-6,5,3,1}
DASD_VOLUME=${DASD_VOLUME:-ose-g201-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-201}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-201/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-201/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run experiments on $DASD_VOLUME" ;; esac

sh "$ROOT/tests/experiments/m2/build.sh" || die "build failed"
guest_lease_begin
"$PY" -I "$GUEST_PY" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
admin_creds || die "no ADMIN user MVSCE01"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT); experiments $ONLY; disposable volume only"

rc=0
guest_run ose-m2 /ose/tests/experiments/m2/m2_guest.py run \
    --xmit /ose/artifacts/evidence/ose-201/build/M2LOAD.xmit --only "$ONLY" || rc=$?
{
    echo "OSE-201 M2 experiments - disposable volume, single-user lab"
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT experiments $ONLY"
    cat "$ROOT/artifacts/evidence/ose-201/build/sha256.txt"
    grep -h '^CHECK \|^OBS \|^ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "rc=$rc"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
