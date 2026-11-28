#!/bin/sh
# OSE-003: pinned MVS/CE sysgen in the ADR-0003 container.
# Usage: scripts/sysgen.sh [run|status|export|negative-pin]
#   run           start (or continue) the sysgen in the leased DASD volume, wait, export
#   status        show the container state and the last wrapper log lines
#   export        copy MVSCE/ (DASD, conf) and every run's evidence not yet on the host
#   negative-pin  test 7: restart from step 9 with a wrong MVP pin; must fail before install
# Exit codes: 0 ok, 1 failure, 2 usage, 10 pin validation failed (sysgen not started),
#             20 sysgen failed after ATTEMPTS, 30 post-run pin check failed,
#             40 evidence redaction did not complete cleanly: all of the run's container
#                evidence is withheld in /work/withheld/<run> in the volume, never exported.
# Evidence (R14-6): each run or negative-pin invocation gets a new run identity
# <UTC>-<pid>[-negpin]. The container writes /work/evidence/runs/<id>/ (redacted,
# R14-7, then SHA256SUMS); it is copied, never over an existing copy, to
# artifacts/evidence/ose-003/sysgen-runs/<id>/ and verified against those hashes.
# The run's host-side files (run-summary.txt, container-*.log, redacted too) are
# hashed in HOST-SHA256SUMS. sysgen-runs/index.txt gets one appended line per run.
# The run happens in a Docker volume, not on the Windows bind mount: Hercules
# DASD I/O through Docker Desktop's file sharing is slow, and NTFS is not the
# file system sysgen was written for.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/lib/common.sh"
NAME=$(guest_container ose-sysgen-run)   # per volume (OSE-009)
OUTDIR="${OSE_SYSGEN_OUT:-$ROOT/artifacts/sysgen}"   # tests point this elsewhere
RUNS="$EVID/sysgen-runs"
REDACT="$ROOT/scripts/lib/redact_evidence.py"

new_run() { # [kind]: sets RUN_ID and RUN_EV, a host directory that did not exist before
    RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$$${1:+-$1}"
    RUN_EV="$RUNS/$RUN_ID"
    mkdir -p "$RUNS"
    mkdir "$RUN_EV" 2>/dev/null || die "evidence directory $RUN_EV already exists: refusing to overwrite it"
}

prepare() {
    fetch sysgen https://github.com/MVS-sysgen/sysgen.git "$SYSGEN_COMMIT"
    docker image inspect "$HERC_IMAGE" >/dev/null 2>&1 || die "image $HERC_IMAGE missing: run scripts/host/hercules-image.sh"
    docker volume inspect "$DASD_VOLUME" >/dev/null 2>&1 || {
        docker volume create "$DASD_VOLUME" >/dev/null
        # the volume root belongs to root; hand it to uid 1000 once
        MSYS_NO_PATHCONV=1 docker run --rm -v "$DASD_VOLUME:/work" "$HERC_IMAGE" sh -c 'chown 1000:1000 /work' 2>/dev/null \
            || MSYS_NO_PATHCONV=1 docker run --rm --user 0 -v "$DASD_VOLUME:/work" "$HERC_IMAGE" chown 1000:1000 /work
        log "created DASD volume $DASD_VOLUME"
    }
}

start() { # extra env as KEY=VALUE args
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    envs=""
    for kv in "$@"; do envs="$envs -e $kv"; done
    # shellcheck disable=SC2086
    MSYS_NO_PATHCONV=1 docker run -d --name "$NAME" --user 1000:1000 $(guest_labels) \
        -e SYSGEN_COMMIT="$SYSGEN_COMMIT" -e RAKF_COMMIT="$RAKF_COMMIT" -e MVP_COMMIT="$MVP_COMMIT" \
        -e OSE_RUN_ID="$RUN_ID" $envs \
        -v "$(hostpath "$ROOT"):/ose:ro" -v "$DASD_VOLUME:/work" -w /work \
        "$HERC_IMAGE" bash /ose/scripts/lib/sysgen-in-container.sh >/dev/null
    log "started container $NAME"
}

wait_rc() {
    rc=$(docker wait "$NAME")
    docker logs "$NAME" > "$RUN_EV/container-$1.log" 2>&1 || true
    echo "$rc"
}

seal_host() { # rc: redact and hash this run's host-side files, then record the run
    # only RC 0 means clean (R14-7 round 2); otherwise this run's host-side files are
    # moved out of the evidence tree, to artifacts/withheld/<run>/, before anything is hashed
    "$PY" -I "$REDACT" --report "$RUN_EV/host-redaction.txt" "$RUN_EV"/container-*.log "$RUN_EV"/*summary.txt \
        > /dev/null || {
        hw="$ROOT/artifacts/withheld/$RUN_ID"; mkdir -p "$hw"
        for f in "$RUN_EV"/container-*.log "$RUN_EV"/*summary.txt "$RUN_EV/host-redaction.txt"; do
            [ -e "$f" ] && { mv -f "$f" "$hw/" || rm -f "$f"; }
        done
        echo "host redaction failed: host-side files withheld in artifacts/withheld/$RUN_ID" > "$RUN_EV/HOST-WITHHELD.txt"
        log "EVIDENCE: host redaction failed; host-side files of $RUN_ID withheld in $hw"; return 1; }
    ( cd "$RUN_EV" && sha256sum ./container-*.log ./*summary.txt ./host-redaction.txt > HOST-SHA256SUMS ) || return 1
    printf '%s rc=%s volume=%s\n' "$RUN_ID" "$1" "$DASD_VOLUME" >> "$RUNS/index.txt"
}

fetch_runs() { # volume, run id or "all"
    # R14-8: stage 1, in the container: scripts/lib/publish-runs.sh copies only runs whose
    # seal verifies in the volume, through staging, to artifacts/sysgen/evidence/runs/<id>.
    # An unsealed run is never copied. Stage 2, on the host: each published run is verified
    # again, its files staged and verified, then added to sysgen-runs/<id> (which already
    # holds this run's host-side files); a file already there must be identical.
    want=$2 frc=0   # not rc: the caller's rc is global in sh
    mkdir -p "$OUTDIR/evidence/runs"
    MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 -v "$1:/work:ro" -v "$(hostpath "$OUTDIR"):/out" \
        -v "$(hostpath "$ROOT"):/ose:ro" "$HERC_IMAGE" \
        sh /ose/scripts/lib/publish-runs.sh /work/evidence/runs /out/evidence/runs "$want" || frc=1
    found=0
    for d in "$OUTDIR"/evidence/runs/*/; do
        [ -d "$d" ] || continue
        d=${d%/} id=$(basename "$d")
        [ "$want" = all ] || [ "$want" = "$id" ] || continue
        found=1
        sh "$ROOT/scripts/lib/publish-runs.sh" --verify "$d" || { log "EVIDENCE: run $id is not a valid seal; not copied"; frc=1; continue; }
        st="$RUNS/.staging/$id"
        rm -r -f -- "$st"; mkdir -p "$st" "$RUNS/$id"
        cp -p "$d"/* "$st"/ && sh "$ROOT/scripts/lib/publish-runs.sh" --verify "$st" \
            || { log "EVIDENCE: staged copy of run $id is not valid"; rm -r -f -- "$st"; frc=1; continue; }
        for f in "$st"/*; do
            t="$RUNS/$id/$(basename "$f")"
            if [ -e "$t" ]; then
                cmp -s "$f" "$t" || { log "EVIDENCE: $t differs from the sealed run; kept, not replaced"; frc=1; }
            else
                mv "$f" "$t" || frc=1
            fi
        done
        rm -r -f -- "$st"
        ( cd "$RUNS/$id" && sha256sum -c --quiet SHA256SUMS ) || { log "EVIDENCE: host copy of run $id differs"; frc=1; }
    done
    rmdir "$RUNS/.staging" 2>/dev/null || true
    [ "$found" = 1 ] || [ "$want" = all ] || { log "EVIDENCE: run $want not found in volume $1"; frc=1; }
    return "$frc"
}

export_out() { # run id, or all
    mkdir -p "$OUTDIR" "$EVID"
    MSYS_NO_PATHCONV=1 docker run --rm --user 1000:1000 -v "$DASD_VOLUME:/work:ro" -v "$(hostpath "$OUTDIR"):/out" \
        "$HERC_IMAGE" sh -c 'rm -rf /out/MVSCE; if [ -d /work/sysgen/MVSCE ]; then cp -a /work/sysgen/MVSCE /out/; fi'
    fetch_runs "$DASD_VOLUME" "$1" || return 1
    log "exported MVSCE/ to artifacts/sysgen and $1 run evidence to artifacts/evidence/ose-003/sysgen-runs/"
}

case "${1:-run}" in
    run)
        guest_lease_begin            # OSE-009: exclusive use of $DASD_VOLUME
        mkdir -p "$EVID"; prepare; new_run
        t0=$(date +%s); start ATTEMPTS="${ATTEMPTS:-3}" TIMEOUT="${TIMEOUT:-3600}"
        rc=$(wait_rc run); t1=$(date +%s)
        echo "sysgen run $RUN_ID rc=$rc elapsed=$((t1 - t0))s" | tee "$RUN_EV/run-summary.txt"
        export_out "$RUN_ID" || { [ "$rc" -ne 0 ] || rc=1; }
        seal_host "$rc" || { [ "$rc" -ne 0 ] || rc=1; }
        log "evidence: artifacts/evidence/ose-003/sysgen-runs/$RUN_ID"
        exit "$rc" ;;
    status)
        docker ps -a --filter "name=$NAME" --format '{{.Names}} {{.Status}}'
        MSYS_NO_PATHCONV=1 docker run --rm -v "$DASD_VOLUME:/work:ro" "$HERC_IMAGE" sh -c 'l=$(ls -1d /work/evidence/runs/*/ 2>/dev/null | tail -1); echo "latest run: $l"; tail -5 "${l}wrapper.log"' ;;
    export) export_out all ;;
    negative-pin)
        # On a copy of the leased volume: a --step restart restores step-8 DASD,
        # which must not touch the finished system. R09-1: the copy target is a
        # guest volume too, so it is leased on its own BEFORE it is removed,
        # recreated or started, and each lease keeps its own identity for cleanup.
        SRC=$DASD_VOLUME
        NEG="${SRC}-negpin"
        guest_lease_begin                 # OSE-009: the source volume (read)
        guest_lease_begin "$NEG"          # OSE-009: the target volume (replaced, then run)
        mkdir -p "$EVID"; prepare; new_run negpin
        docker volume rm -f "$NEG" >/dev/null 2>&1 || true
        docker volume create "$NEG" >/dev/null
        MSYS_NO_PATHCONV=1 docker run --rm --user 0 -v "$SRC:/from:ro" -v "$NEG:/to" "$HERC_IMAGE" \
            sh -c 'cp -a /from/. /to/ && chown -R 1000:1000 /to && rm -rf /to/evidence'
        DASD_VOLUME=$NEG
        NAME=$(guest_container ose-sysgen-run)   # the container belongs to the target volume
        start ATTEMPTS=1 TIMEOUT="${TIMEOUT:-3600}" MVP_PIN_OVERRIDE=0000000000000000000000000000000000000000 \
            CONTINUE_FLAG= SYSGEN_STEP=step_09_mvp
        rc=$(wait_rc negative-pin)
        echo "negative-pin $RUN_ID rc=$rc" | tee "$RUN_EV/negative-pin-summary.txt"
        fetch_runs "$NEG" "$RUN_ID" || die "negative-pin: evidence export failed"
        seal_host "$rc" || die "negative-pin: evidence sealing failed"
        log "evidence: artifacts/evidence/ose-003/sysgen-runs/$RUN_ID"
        [ "$rc" -ne 0 ] || die "negative-pin: sysgen succeeded with a wrong MVP pin" ;;
    *) echo "usage: $0 [run|status|export|negative-pin]" >&2; exit 2 ;;
esac
