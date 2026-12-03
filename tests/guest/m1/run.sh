#!/bin/sh
# OSE-105: M1 acceptance suite (single-user lab only, ADR 0009).
# Usage: sh tests/guest/m1/run.sh
# Env:   DASD_VOLUME    a disposable guest volume (default ose-g105-a); it is
#                       REPLACED from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner (default OSE-105)
# Steps: build OSELOAD (tests/guest/omvs/build.sh, the OSE-101..104 build),
# lease the volume, restore the baseline into it, then two phases driven by
# tests/guest/m1/m1_guest.py, each one IPL with a clean shutdown:
#   phase1  deploy; OMVS start/exit, hello, basic commands; files kept for
#           phase 2; binary round-trip; command ABEND, full disk and UFSD
#           stopped reported; UFSD restarted
#   phase2  after the IPL the kept files read back byte for byte
#           (expected values from phase 1's exported result.json)
# Evidence: artifacts/evidence/ose-105/guest/runs/<UTC>-<pid>/{phase1,phase2,
# summary.txt}, every password redacted. Exit 0 only if both phases passed.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g105-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-105}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-105/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-105/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run on $DASD_VOLUME" ;; esac

sh "$ROOT/tests/guest/omvs/build.sh" || die "OMVS build failed"
guest_lease_begin
"$PY" -I "$GUEST_PY" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
admin_creds || die "no ADMIN user MVSCE01"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT); single-user lab only"

rc1=0; rc2=0
guest_run ose-m1 /ose/tests/guest/m1/m1_guest.py phase1 --phase 1 \
    --xmit /ose/artifacts/evidence/ose-101/build/OSELOAD.xmit || rc1=$?
if [ -f "$OUT/phase1/result.json" ]; then
    guest_run ose-m1 /ose/tests/guest/m1/m1_guest.py phase2 --phase 2 \
        --expect "/ose/artifacts/evidence/ose-105/guest/runs/$RUN_ID/phase1/result.json" || rc2=$?
else
    log "phase 1 left no result.json: phase 2 not run"; rc2=1
fi
{
    echo "OSE-105 M1 acceptance - SINGLE-USER LAB ONLY (ADR 0009)"
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$ROOT/artifacts/evidence/ose-101/build/sha256.txt"
    grep -h '^CHECK \|^phase[12]: ok=' "$OUT/phase1/console.txt" "$OUT/phase2/console.txt" 2>/dev/null || true
    echo "phase1 rc=$rc1 phase2 rc=$rc2"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ]
