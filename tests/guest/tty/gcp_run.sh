#!/bin/sh
# OSE-210: probe G-CP and the first full-screen hypotheses (single-user lab only).
# Usage: sh tests/guest/tty/gcp_run.sh
# Env:   DASD_VOLUME    a disposable guest volume (default ose-g210-a); it is
#                       REPLACED from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner (default OSE-210)
#        GCP_PAGES      s3270 code pages, comma-separated (default cp037: decision
#                       F2 (b), 2026-12-14; bracket,cp037,cp1047 for the full G-CP)
# Steps: build (tests/guest/omvs/build.sh, which also builds FSPROBE), lease the
# volume, restore the baseline into it, one IPL driven by gcp_guest.py (deploy,
# one TSO session per s3270 code page; see its docstring), clean shutdown.
# Evidence: artifacts/evidence/ose-210/guest/runs/<UTC>-<pid>/{run,summary.txt},
# every password redacted; the G-CP table is run/gcp_table.txt. Exit 0 only if
# every required check passed.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
DASD_VOLUME=${DASD_VOLUME:-ose-g210-a}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-210}
GCP_PAGES=${GCP_PAGES:-cp037}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-210/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-210/runs/$RUN_ID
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
guest_run ose-gcp /ose/tests/guest/tty/gcp_guest.py run \
    --xmit /ose/artifacts/evidence/ose-101/build/OSELOAD.xmit --pages "$GCP_PAGES" || rc=$?
{
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT"
    cat "$ROOT/artifacts/evidence/ose-101/build/sha256.txt"
    grep -h '^CHECK \|^MEASURED \|^gcp: ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "driver rc=$rc"
} > "$OUT/summary.txt"
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
