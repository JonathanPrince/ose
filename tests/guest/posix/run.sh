#!/bin/sh
# OSE-102: POSIX file layer guest tests T-PSX-001..007 (single-user lab only,
# ADR 0009).
# Usage: sh tests/guest/posix/run.sh
# Env:   DASD_VOLUME    disposable guest volume (default ose-g102-a); it is
#                       REPLACED from the snapshot BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
# Steps: build POSIXT (tests/guest/posix/build.sh), lease the volume, restore
# the baseline into it, then one guest session: IPL, S UFSD, deploy POSIXT,
# jobs OSEP1 (MVSCE01), OSEP2 (MVSCE01, full disk), OSEP3 (MVSCE02,
# unauthorized), P UFSD, clean shutdown.
# Evidence: artifacts/evidence/ose-102/guest/runs/<UTC>-<pid>/{run,summary.txt}.
# Exit 0 only if every test passed and the shutdown was clean.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g102-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=OSE-102
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-102/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-102/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run disruptive tests on $DASD_VOLUME" ;; esac

sh "$ROOT/tests/guest/posix/build.sh" || die "POSIXT build failed"
guest_lease_begin
"$PY" -I "$ROOT/scripts/guest/guest.py" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$ROOT/scripts/guest/guest.py" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$ROOT/scripts/guest/guest.py" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT)"

rc=0
guest_run ose-posix /ose/tests/guest/posix/posix_guest.py run \
    --xmit /ose/artifacts/evidence/ose-102/build/POSIXT.xmit || rc=$?
{
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$ROOT/artifacts/evidence/ose-102/build/sha256.txt"
    grep -h '^RESULT \|^posix: ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "rc=$rc"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
