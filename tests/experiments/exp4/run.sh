#!/bin/sh
# OSE-202: EXP-004 (resource recovery on exit, ABEND, DETACH; step 5 memory
# termination) on a disposable guest.
# Usage: sh tests/experiments/exp4/run.sh [ENDS]      ENDS e.g. 1,2 (default 1,2,3,4)
# Env:   DASD_VOLUME    disposable guest volume (default ose-g202-b); it is
#                       REPLACED from BASE_SNAPSHOT before the run
#        BASE_SNAPSHOT  OSE-009 baseline (default h009-base-20261127t165549z-1614)
#        OSE_TASK       lease owner label (default OSE-202)
#        STEP5_REVIEW   set ONLY when the independent review of the step 5
#                       helper (tests/experiments/exp4/step5-setup.jcl,
#                       OSEX4H, authorized) is recorded: the review branch and
#                       the approved commit, e.g. review/OSE-202-r2@abc1234.
#                       step5_gate.py checks the branch, the commit, the
#                       review's own approval line and that the G2 files are
#                       unchanged (AGENTS.md; human approval A3 2026-12-05).
#                       After a step 5 run the volume is removed.
# Evidence: artifacts/evidence/ose-202/guest/runs/<UTC>-<pid>/{run,summary.txt},
# every guest password redacted. Exit 0 if every planned part ran to its end,
# the cleanup was confirmed and the shutdown was clean, whatever EXP-004 found.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ENDS=${1:-1,2,3,4}
DASD_VOLUME=${DASD_VOLUME:-ose-g202-b}
BASE_SNAPSHOT=${BASE_SNAPSHOT:-h009-base-20261127t165549z-1614}
OSE_TASK=${OSE_TASK:-OSE-202}
STEP5_REVIEW=${STEP5_REVIEW:-}
export DASD_VOLUME OSE_TASK
. "$ROOT/scripts/lib/common.sh"
OUT="$ROOT/artifacts/evidence/ose-202/guest/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
RUN_ID=${OUT##*/}
GUEST_EV=/work/evidence/ose-202/runs/$RUN_ID
case "$DASD_VOLUME" in ose-sysgen-*) die "refusing to run experiments on $DASD_VOLUME" ;; esac
STEP5_ARG=
if [ -n "$STEP5_REVIEW" ]; then
    # review R202-3: the review branch must exist, contain the commit and
    # the review's own approval line, and the G2 files must be that commit's
    "$PY" -I "$ROOT/tests/experiments/exp4/step5_gate.py" "$ROOT" "$STEP5_REVIEW" \
        || die "step 5 not approved (tests/experiments/exp4/step5_gate.py)"
    STEP5_ARG=--step5
fi

sh "$ROOT/tests/experiments/exp4/build.sh" || die "build failed"
guest_lease_begin
"$PY" -I "$GUEST_PY" snapshot verify --name "$BASE_SNAPSHOT" || die "baseline snapshot not usable"
if docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1; then
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN"
else
    "$PY" -I "$GUEST_PY" restore --volume "$DASD_VOLUME" --name "$BASE_SNAPSHOT" --token "$OSE_LEASE_TOKEN" --create
fi || die "restore of $BASE_SNAPSHOT into $DASD_VOLUME failed"
admin_creds || die "no ADMIN user MVSCE01"
mkdir -p "$OUT"
log "run $RUN_ID on $DASD_VOLUME (baseline $BASE_SNAPSHOT); EXP-004 ends $ENDS step5=${STEP5_ARG:-no}; disposable volume only"

rc=0
# shellcheck disable=SC2086
guest_run ose-e4 /ose/tests/experiments/exp4/exp4_guest.py run \
    --xmit /ose/artifacts/evidence/ose-202/build-exp4/EXP4LOAD.xmit --only "$ENDS" $STEP5_ARG || rc=$?
{
    echo "OSE-202 EXP-004 - disposable volume, single-user lab"
    echo "run $RUN_ID volume $DASD_VOLUME baseline $BASE_SNAPSHOT ends $ENDS step5 ${STEP5_REVIEW:-not run}"
    cat "$ROOT/artifacts/evidence/ose-202/build-exp4/sha256.txt"
    grep -h '^CHECK \|^OBS \|^ok=' "$OUT/run/console.txt" 2>/dev/null || true
    echo "rc=$rc"
} > "$OUT/summary.txt"
if [ -n "$STEP5_ARG" ]; then
    # review R202-2: there is no FREE path; a CSA block the cancel left stays
    # until shutdown, and the volume that ran the authorized helper is
    # discarded (the next run restores a fresh one from BASE_SNAPSHOT)
    if docker volume rm "$DASD_VOLUME" >/dev/null; then
        echo "step 5: volume $DASD_VOLUME discarded" >> "$OUT/summary.txt"
    else
        echo "step 5: volume $DASD_VOLUME NOT discarded: remove it by hand" >> "$OUT/summary.txt"
        rc=1
    fi
fi
cat "$OUT/summary.txt"
[ "$rc" -eq 0 ]
