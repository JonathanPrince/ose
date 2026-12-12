#!/bin/sh
# OSE-208: libose terminal descriptor guest tests (single-user lab only).
# Usage: sh tests/guest/tty/run.sh
# Env:   DASD_VOLUME    a disposable guest volume (default ose-g208-a); it is
#                       REPLACED from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner (default OSE-208)
# Steps: build (tests/guest/omvs/build.sh, which also builds the OSE-208 test
# modules), lease the volume, restore the baseline into it, one IPL driven by
# tty_guest.py (deploy, the batch step, sessions T and N; see its docstring), clean
# shutdown.
# Evidence: artifacts/evidence/ose-208/guest/runs/<UTC>-<pid>/{run,summary.txt},
# every password redacted. Exit 0 only if every required check passed.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g208-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-208}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-208/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-208/runs/$RUN_ID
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
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT)"

rc=0
guest_run ose-tty /ose/tests/guest/tty/tty_guest.py run \
    --xmit /ose/artifacts/evidence/ose-101/build/OSELOAD.xmit || rc=$?
{
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$ROOT/artifacts/evidence/ose-101/build/sha256.txt"
    grep -h '^CHECK \|^MEASURED \|^tty: ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "driver rc=$rc"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
