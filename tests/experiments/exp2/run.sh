#!/bin/sh
# OSE-202: EXP-002 (address space by START) on a disposable guest. Human
# approval A1 (2026-12-05): SYS2.PROCLIB(OSEXP2) on the disposable image and
# operator STARTs from the console up to the failure point.
# Usage: sh tests/experiments/exp2/run.sh
# Env:   DASD_VOLUME    disposable guest volume (default ose-g202-a); it is
#                       REPLACED from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner label (default OSE-202)
# Steps: build (tests/experiments/exp2/build.sh), lease the volume, restore the
# baseline into it, one guest run (exp2_guest.py: add the procedure, START up
# to the failure point, stop all, probe, delete the procedure), clean shutdown.
# Evidence: artifacts/evidence/ose-202/guest/runs/<UTC>-<pid>/{run,summary.txt},
# every guest password redacted. Exit 0 if the experiment ran to its end, the
# procedure was removed and the shutdown was clean, whatever EXP-002 found.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g202-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-202}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-202/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-202/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run experiments on $DASD_VOLUME" ;; esac

sh "$ROOT/tests/experiments/exp2/build.sh" || die "build failed"
guest_lease_begin
"$PY" -I "$GUEST_PY" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
admin_creds || die "no ADMIN user MVSCE01"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT); EXP-002; disposable volume only"

rc=0
guest_run ose-e2 /ose/tests/experiments/exp2/exp2_guest.py run \
    --xmit /ose/artifacts/evidence/ose-202/build-exp2/EXP2LOAD.xmit || rc=$?
{
    echo "OSE-202 EXP-002 - disposable volume, single-user lab"
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$ROOT/artifacts/evidence/ose-202/build-exp2/sha256.txt"
    grep -h '^CHECK \|^OBS \|^ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "rc=$rc"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
