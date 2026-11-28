#!/bin/sh
# OSE-014 R14-8: publish sealed Sysgen run evidence, verified before it becomes visible.
# Usage: publish-runs.sh SRC_RUNS DEST_RUNS ID|all     copy sealed runs SRC_RUNS/<id> to DEST_RUNS/<id>
#        publish-runs.sh --verify DIR                  check that DIR is a complete seal
# Runs inside the Hercules image (SRC = /work/evidence/runs in the volume) and on the host.
#
# A run is sealed when DIR/SHA256SUMS exists, every hash matches, and the files it
# lists are exactly the regular files in DIR (no unlisted file, no subdirectory,
# link or other entry). An unsealed run (still being written, or left by a wrapper
# that could not seal it) is never copied anywhere: nothing of it reaches DEST.
# A sealed run is copied into DEST_RUNS/.staging/<id>, verified there, and only
# then renamed to DEST_RUNS/<id>. Staging is never evidence: a leftover one from a
# failed attempt is removed and redone, so a retry succeeds once the source is
# sealed. A published DEST_RUNS/<id> that verifies is retained evidence and is
# never replaced. One that does not verify was never published by this script (a
# partial copy from before R14-8): it is moved to DEST_RUNS/.rejected/ and the
# run is copied again.
# Exit: 0 all requested runs published or already retained and valid, 1 otherwise, 2 usage.
set -u

verify() { # DIR
    vd=$1   # not d: sh has no locals, and the caller's loop uses d
    [ -d "$vd" ] || { echo "publish-runs: $vd: not a directory"; return 1; }
    [ -f "$vd/SHA256SUMS" ] || { echo "publish-runs: $vd: unsealed (no SHA256SUMS)"; return 1; }
    other=$(cd "$vd" && find . -mindepth 1 ! -type f -print -quit)
    [ -z "$other" ] || { echo "publish-runs: $vd: not a plain run directory ($other)"; return 1; }
    listed=$(sed -E 's/^[0-9a-f]{64} [ *]//' "$vd/SHA256SUMS" | LC_ALL=C sort)
    actual=$(cd "$vd" && find . -type f ! -name SHA256SUMS | LC_ALL=C sort)
    [ "$listed" = "$actual" ] || { echo "publish-runs: $vd: files differ from SHA256SUMS"; return 1; }
    [ -n "$actual" ] || { echo "publish-runs: $vd: empty seal"; return 1; }
    (cd "$vd" && sha256sum -c --quiet SHA256SUMS >/dev/null 2>&1) \
        || { echo "publish-runs: $vd: a hash does not match SHA256SUMS"; return 1; }
}

if [ "${1:-}" = --verify ]; then
    [ $# -eq 2 ] || { echo "usage: $0 --verify DIR" >&2; exit 2; }
    verify "$2"; exit $?
fi
[ $# -eq 3 ] || { echo "usage: $0 SRC_RUNS DEST_RUNS ID|all" >&2; exit 2; }
src=$1 dest=$2 want=$3
case "$want" in all) ;; *[!A-Za-z0-9._-]*|''|.*) echo "publish-runs: invalid run id '$want'" >&2; exit 2 ;; esac
mkdir -p "$dest/.staging" || exit 1
bad=0 found=0
for d in "$src"/*/; do
    [ -d "$d" ] || continue
    id=$(basename "$d")
    [ "$want" = all ] || [ "$want" = "$id" ] || continue
    found=1
    if [ -e "$dest/$id" ]; then
        if verify "$dest/$id" >/dev/null; then continue; fi   # retained evidence: never replaced
        # not a valid seal, so never a published run: a partial copy made before R14-8.
        # Kept aside (not deleted, not under DEST_RUNS/<id>) and the run is copied again.
        rej="$dest/.rejected/$id.$(date -u +%Y%m%dT%H%M%SZ).$$"
        mkdir -p "$dest/.rejected" && mv "$dest/$id" "$rej" \
            || { echo "publish-runs: cannot move invalid $dest/$id aside"; bad=1; continue; }
        echo "publish-runs: $dest/$id was not a valid seal; moved to $rej"
    fi
    verify "${d%/}" || { echo "publish-runs: run $id not copied"; bad=1; continue; }
    st="$dest/.staging/$id"
    if [ -e "$st" ]; then rm -r -f -- "$st" || { echo "publish-runs: cannot clear staging $st"; bad=1; continue; }; fi
    cp -R -p "${d%/}" "$st" || { echo "publish-runs: copy of $id failed"; rm -r -f -- "$st"; bad=1; continue; }
    verify "$st" || { echo "publish-runs: staged copy of $id is not valid"; rm -r -f -- "$st"; bad=1; continue; }
    mv "$st" "$dest/$id" || { echo "publish-runs: cannot publish $id"; bad=1; continue; }
    echo "publish-runs: published $id"
done
rmdir "$dest/.staging" 2>/dev/null || true
[ "$found" = 1 ] || [ "$want" = all ] || { echo "publish-runs: run $want not found in $src"; bad=1; }
exit "$bad"
