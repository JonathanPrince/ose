#!/bin/sh
# OSE-008 EXP-007 on a disposable guest (negative test; human approval 2026-12-01).
# Usage: tests/experiments/e7/run-e7.sh SNAPSHOT VOLUME
#   SNAPSHOT  a verified guest snapshot (artifacts/guest/snapshots/<name>)
#   VOLUME    a NEW Docker volume name; it is created from SNAPSHOT under a lease
# One IPL, driven by e7-driver.py inside the container (see its docstring for the
# cases and the stop rule). Evidence: artifacts/evidence/ose-008-exp007/<UTC>-<pid>/,
# every password redacted, only counts kept. Raw output, console included, lives
# only in RUN_OUT/raw and is removed on every exit (tests/experiments/e5/e5-cleanup.sh).
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
SNAP=${1:?snapshot}; VOL=${2:?new volume}
DASD_VOLUME=$VOL; export DASD_VOLUME
OSE_TASK=OSE-008-EXP-007; export OSE_TASK
. "$ROOT/scripts/lib/common.sh"
docker volume inspect "$VOL" >/dev/null 2>&1 && die "volume $VOL exists: EXP-007 needs a new disposable volume"
"$PY" -I "$GUEST_PY" snapshot verify --name "$SNAP" || die "snapshot $SNAP does not verify"

RUN_OUT="$ROOT/artifacts/evidence/ose-008-exp007/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$RUN_OUT" ] || die "$RUN_OUT exists"
mkdir -p "$RUN_OUT"
guest_lease_begin
. "$ROOT/tests/experiments/e5/e5-cleanup.sh"
e5_raw_guard "$RUN_OUT/raw"
mkdir -p "$RUN_OUT/raw"
"$PY" -I "$GUEST_PY" restore --volume "$VOL" --name "$SNAP" --token "$OSE_LEASE_TOKEN" --create
tools_image
set -- $(creds); u=$1; p=$2
admin_creds || die "no ADMIN user"
NAME=$(guest_container ose-e7)
EV="/work/evidence/e7-runs/${RUN_OUT##*/}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
log "starting $NAME on $VOL; evidence $RUN_OUT"
set +e
# shellcheck disable=SC2046
MSYS_NO_PATHCONV=1 docker run --name "$NAME" --user 1000:1000 $(guest_labels) \
    -e E7_USER="$u" -e E7_PASS="$p" -e E7_ADMIN_USER="$GUEST_ADMIN_USER" -e E7_ADMIN_PASS="$GUEST_ADMIN_PASS" \
    -v "$(hostpath "$ROOT"):/ose:ro" -v "$VOL:/work" -w /work/sysgen/MVSCE "$TOOLS_IMAGE" \
    python3 -I /ose/tests/experiments/e7/e7-driver.py --evidence "$EV" > "$RUN_OUT/raw/console.txt" 2>&1
drv_rc=$?
set -e
MSYS_NO_PATHCONV=1 docker run --rm -v "$VOL:/work:ro" -v "$(hostpath "$RUN_OUT/raw"):/out" "$HERC_IMAGE" \
    sh -c 'cp -R "$0/." /out/ && cp /work/sysgen/MVSCE/printers/prt00e.txt /out/prt00e.txt' "$EV"
E5_PW_USER=$p E5_PW_ADMIN=$GUEST_ADMIN_PASS "$PY" -I "$ROOT/tests/experiments/e7/e7-analyze.py" \
    "$RUN_OUT/raw" "$RUN_OUT/evidence" > "$RUN_OUT/analysis.txt" \
    || die "analysis failed: raw output removed, no evidence kept"
cat "$RUN_OUT/evidence/console.txt"
echo "e7: driver rc=$drv_rc evidence=$RUN_OUT"
[ "$drv_rc" -eq 0 ]
