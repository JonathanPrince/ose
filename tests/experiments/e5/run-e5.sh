#!/bin/sh
# OSE-007 experiment E-5 on a disposable guest (human approval 2026-12-01).
# Usage: tests/experiments/e5/run-e5.sh SNAPSHOT VOLUME
#   SNAPSHOT  a verified guest snapshot (artifacts/guest/snapshots/<name>)
#   VOLUME    a NEW Docker volume name; it is created from SNAPSHOT under a lease
# One IPL: the setup job (as MVSCE01) writes MVSCE01.E5.CNTL(E5A) and sends job
# E5PRODB to the internal reader (case b); MVSCE02 logs on to TSO and SUBMITs E5A
# (case a); clean shutdown. Evidence: artifacts/evidence/ose-007-e5/<UTC>-<pid>/,
# with every password redacted and only counts kept (analyze.py). Raw output,
# console included, lives only in RUN_OUT/raw and is removed on every exit
# (e5-cleanup.sh, review R07-E5-1).
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
SNAP=${1:?snapshot}; VOL=${2:?new volume}
DASD_VOLUME=$VOL; export DASD_VOLUME
OSE_TASK=OSE-007-E5; export OSE_TASK
. "$ROOT/scripts/lib/common.sh"
docker volume inspect "$VOL" >/dev/null 2>&1 && die "volume $VOL exists: E-5 needs a new disposable volume"
"$PY" -I "$GUEST_PY" snapshot verify --name "$SNAP" || die "snapshot $SNAP does not verify"

RUN_OUT="$ROOT/artifacts/evidence/ose-007-e5/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$RUN_OUT" ] || die "$RUN_OUT exists"
mkdir -p "$RUN_OUT"
guest_lease_begin
. "$ROOT/tests/experiments/e5/e5-cleanup.sh"
e5_raw_guard "$RUN_OUT/raw"    # raw output is removed on every exit (R07-E5-1)
mkdir -p "$RUN_OUT/raw"
"$PY" -I "$GUEST_PY" restore --volume "$VOL" --name "$SNAP" --token "$OSE_LEASE_TOKEN" --create
tools_image
set -- $(creds); u=$1; p=$2
admin_creds || die "no ADMIN user"
NAME=$(guest_container ose-e5)
EV="/work/evidence/e5-runs/${RUN_OUT##*/}"
run_id="$(date -u +%Y%m%dT%H%M%SZ)-$$"
docker rm -f "$NAME" >/dev/null 2>&1 || true
# shellcheck disable=SC2046
MSYS_NO_PATHCONV=1 docker run -d --name "$NAME" --user 1000:1000 $(guest_labels) \
    -v "$(hostpath "$ROOT"):/ose:ro" -v "$VOL:/work" -w /work/sysgen/MVSCE "$TOOLS_IMAGE" \
    python3 -I /ose/scripts/lib/mvs-smoke.py --mvsce /work/sysgen/MVSCE --evidence "$EV" --tag e5 \
    --jes2 /ose/tests/experiments/e5/setup.jcl --expect ALLOC=0000,GEN=0000 \
    --user "$GUEST_ADMIN_USER" --password "$GUEST_ADMIN_PASS" --hold-for-tso 1500 --run-id "$run_id" >/dev/null
log "started $NAME on $VOL; evidence $RUN_OUT"
ready="$EV/e5-$run_id-ready"; done_f="$EV/e5-$run_id-tso-done"
i=0
until MSYS_NO_PATHCONV=1 docker exec "$NAME" test -f "$ready" 2>/dev/null; do
    i=$((i + 1)); [ $i -lt 600 ] || break
    docker ps -q --filter "name=$NAME" --filter status=running | grep -q . || break
    sleep 3
done
tso_rc=1
if MSYS_NO_PATHCONV=1 docker exec "$NAME" test -f "$ready" 2>/dev/null; then
    set +e
    MSYS_NO_PATHCONV=1 docker exec -e TSO_USER="$u" -e TSO_PASS="$p" "$NAME" \
        python3 -I /ose/tests/experiments/e5/e5-tso.py --evidence "$EV"
    tso_rc=$?
    set -e
    MSYS_NO_PATHCONV=1 docker exec "$NAME" touch "$done_f"
fi
ipl_rc=$(docker wait "$NAME")
# the console goes into raw/ too, so it is redacted like every other file
docker logs "$NAME" > "$RUN_OUT/raw/console.txt" 2>&1 || true
MSYS_NO_PATHCONV=1 docker run --rm -v "$VOL:/work:ro" -v "$(hostpath "$RUN_OUT/raw"):/out" "$HERC_IMAGE" \
    sh -c 'cp -R "$0/." /out/ && cp /work/sysgen/MVSCE/printers/prt00e.txt /out/prt00e.txt' "$EV"
E5_PW_USER=$p E5_PW_ADMIN=$GUEST_ADMIN_PASS "$PY" -I "$ROOT/tests/experiments/e5/analyze.py" \
    "$RUN_OUT/raw" "$RUN_OUT/evidence" > "$RUN_OUT/analysis.txt" \
    || die "analysis failed: raw output removed, no evidence kept"
cat "$RUN_OUT/analysis.txt"
echo "e5: mvs rc=$ipl_rc tso rc=$tso_rc evidence=$RUN_OUT"
[ "$ipl_rc" -eq 0 ] && [ "$tso_rc" -eq 0 ]
