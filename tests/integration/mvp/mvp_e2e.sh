#!/bin/sh
# OSE-014 end to end (spec 5.1 items 2 and 3): both example packages, one after the
# other, through the same shared harness on one disposable guest.
# Usage: tests/integration/mvp/mvp_e2e.sh
#   BASE_SNAPSHOT  verified baseline snapshot (OSE-009) to start from (required)
#   VOL            the disposable guest (default ose-g014-e2e; replaced)
#   EXAMPLES       package directories (default "examples/mvp-hello examples/mvp-tally")
# For each example: build (scripts/build.sh package), restore the baseline into VOL,
# install and test through MVP (scripts/pkg-guest.sh install), restore the baseline
# again (the recovery path: MVP has no uninstall), check the package is gone
# (scripts/pkg-guest.sh check-absent). Results: artifacts/evidence/ose-014/e2e/<UTC>-<pid>/
# summary.txt, one RESULT line per step. Exit 0 only if every step passed.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
. "$ROOT/scripts/lib/common.sh"
[ -n "${BASE_SNAPSHOT:-}" ] || die "set BASE_SNAPSHOT (guest.py snapshot list)"
VOL=${VOL:-ose-g014-e2e}
EXAMPLES=${EXAMPLES:-"examples/mvp-hello examples/mvp-tally"}
RUN=$(date -u +%Y%m%dT%H%M%SZ)-$$
OUT="$ROOT/artifacts/evidence/ose-014/e2e/$RUN"
[ ! -e "$OUT" ] || die "$OUT exists"
mkdir -p "$OUT"
export OSE_TASK=OSE-014-e2e
GPY() { "$PY" -I "$GUEST_PY" "$@"; }
step() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$OUT/summary.txt"; }
fails=0
result() { # name expected-rc got-rc
    if [ "$2" = "$3" ]; then echo "RESULT $1: ok (rc $3)" | tee -a "$OUT/summary.txt"
    else echo "RESULT $1: FAIL (expected rc $2, got $3)" | tee -a "$OUT/summary.txt"; fails=$((fails + 1)); fi
}
GPY snapshot verify --name "$BASE_SNAPSHOT" > "$OUT/base-verify.txt" 2>&1 || { cat "$OUT/base-verify.txt"; die "baseline snapshot invalid"; }
guest_lease_begin "$VOL"; TOK=$(lease_token "$VOL")
docker volume rm "$VOL" >/dev/null 2>&1 || true

for ex in $EXAMPLES; do
    name=$(sed -n 's/^name *= *\([A-Z0-9]*\) *$/\1/p' "$ROOT/$ex/package.ini" | head -1)
    [ -n "$name" ] || die "$ex: no package name"
    step "$name: build $ex"
    set +e; sh "$ROOT/scripts/build.sh" package "$ex" > "$OUT/$name-build.txt" 2>&1; r=$?; set -e
    result "$name build" 0 "$r"
    step "$name: restore $BASE_SNAPSHOT into $VOL (clean guest)"
    set +e; GPY restore --volume "$VOL" --name "$BASE_SNAPSHOT" --token "$TOK" --create > "$OUT/$name-restore1.txt" 2>&1; r=$?; set -e
    result "$name clean guest" 0 "$r"
    step "$name: install and test through MVP"
    set +e; DASD_VOLUME=$VOL OSE_LEASE_TOKEN=$TOK sh "$ROOT/scripts/pkg-guest.sh" install "$name" > "$OUT/$name-install.txt" 2>&1; r=$?; set -e
    grep -E "^CHECK " "$OUT/$name-install.txt" >> "$OUT/summary.txt" || true
    result "$name install and runtime checks" 0 "$r"
    step "$name: recovery: restore $BASE_SNAPSHOT"
    set +e; GPY restore --volume "$VOL" --name "$BASE_SNAPSHOT" --token "$TOK" > "$OUT/$name-restore2.txt" 2>&1; r=$?; set -e
    result "$name restore" 0 "$r"
    step "$name: package gone after the restore"
    set +e; DASD_VOLUME=$VOL OSE_LEASE_TOKEN=$TOK sh "$ROOT/scripts/pkg-guest.sh" check-absent "$name" > "$OUT/$name-absent.txt" 2>&1; r=$?; set -e
    grep -E "^CHECK " "$OUT/$name-absent.txt" >> "$OUT/summary.txt" || true
    result "$name absent after restore" 0 "$r"
done
step "done: $fails failure(s); evidence $OUT"
[ "$fails" -eq 0 ]
