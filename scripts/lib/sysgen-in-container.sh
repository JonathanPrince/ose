#!/bin/bash
# OSE-003: the in-container half of scripts/sysgen.sh. Implements
# upstream/sysgen/MANIFEST.md steps 1-3b inside the Hercules image, as uid 1000,
# with the repository at /ose (read for patches, pins.py and the lock) and the
# leased DASD volume at /work. Evidence goes to /work/evidence/runs/$OSE_RUN_ID.
#
# Environment: SYSGEN_COMMIT RAKF_COMMIT MVP_COMMIT (pins), ATTEMPTS (sysgen
# retries with --CONTINUE, default 3), TIMEOUT (per-step seconds, default 3600),
# MVP_PIN_OVERRIDE (test 7 negative run only: a wrong MVP commit written into
# mvslovers.conf after validation), CONTINUE_FLAG (default --CONTINUE; set it
# empty for a --step restart), SYSGEN_STEP (sysgen --step value, for that restart),
# OSE_RUN_ID (this invocation's evidence identity, from scripts/sysgen.sh).
#
# Evidence (R14-6): every invocation writes to its own new directory,
# /work/evidence/runs/$OSE_RUN_ID, and refuses one that already exists. The
# resume checkpoint is sysgen's own .step in /work/sysgen and is not evidence.
# R14-7: on every exit (success, failure, refusal) the directory is redacted
# by scripts/lib/redact_evidence.py and only then checksummed (SHA256SUMS);
# nothing is written to it afterwards. A file that cannot be cleaned is moved
# to /work/withheld/$OSE_RUN_ID, which is never exported, and the RC is 40.
set -euo pipefail
ATTEMPTS=${ATTEMPTS:-3}
TIMEOUT=${TIMEOUT:-3600}
O=${OSE_ROOT:-/ose}
PYTHON=${PYTHON:-python3}
LOCK=$O/dependencies.lock.json
PINS=${PINS:-"$PYTHON -I $O/scripts/lib/pins.py --lock $LOCK"}
P01=${P01:-$O/upstream/sysgen/patches/0001-pin-mvp-and-rakf-commits.patch}
S=${SYSGEN_DIR:-/work/sysgen}
RUN_ID=${OSE_RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)-$$}
case "$RUN_ID" in *[!A-Za-z0-9._-]*|'') echo "invalid OSE_RUN_ID '$RUN_ID'" >&2; exit 1 ;; esac
E=${EVIDENCE_DIR:-${EVIDENCE_ROOT:-/work/evidence/runs}/$RUN_ID}
W=${WITHHELD_DIR:-/work/withheld/$RUN_ID}
[ ! -e "$E" ] || { echo "evidence directory $E already exists: refusing to overwrite an earlier run" >&2; exit 1; }
mkdir -p "$E"
seal() { # R14-7 then R14-6: redact, then hash; nothing is written to $E after this
    local rc=$? r=0
    trap - EXIT
    "$PYTHON" -I "$O/scripts/lib/redact_evidence.py" --users "$S/users.conf" --withheld "$W" \
        --report "$E/redaction.txt" "$E" || r=$?
    # R14-7 round 2: only RC 0 means every file is clean. Any other status (3: a file
    # was withheld; 4: the redactor caught an exception; anything else: it crashed or
    # could not start) withholds everything left in $E, so no file that may still be
    # raw is hashed or exported. If moving fails, the files are deleted instead.
    if [ "$r" -ne 0 ]; then
        mkdir -p "$W" && find "$E" -mindepth 1 -maxdepth 1 -exec mv -f {} "$W"/ \;
        find "$E" -mindepth 1 -delete 2>/dev/null || true
        if [ -n "$(find "$E" -mindepth 1 -print -quit 2>/dev/null)" ]; then
            echo "cannot empty $E after redactor rc=$r: evidence not sealed" >&2; exit 40
        fi
        echo "redactor rc=$r: all evidence of this run withheld in $W (guest volume only)" > "$E/WITHHELD.txt"
        echo "redactor rc=$r: all evidence withheld in $W" >&2; rc=40
    fi
    (cd "$E" && find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum > SHA256SUMS) \
        || { [ "$rc" -ne 0 ] || rc=1; }
    exit "$rc"
}
trap seal EXIT
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" | tee -a "$E/wrapper.log"; }
(cd / && git config --global --add safe.directory '*')

if [ ! -d "$S/.git" ]; then
    log "step 1: sysgen $SYSGEN_COMMIT, LF-safe, patch P-01"
    git -c core.autocrlf=false clone -q --no-checkout $O/artifacts/cache/src/sysgen "$S"
    git -C "$S" config core.autocrlf false
    git -C "$S" checkout -q "$SYSGEN_COMMIT"
    git -C "$S" apply --check "$P01"
    git -C "$S" apply "$P01"
    git -C "$S" diff --stat | tee -a "$E/wrapper.log"

    log "step 2: pre-stage RAKF and MVP at their pins"
    rm -rf "$S/temp/RAKF" "$S/MVSCE/MVP"; mkdir -p "$S/temp" "$S/MVSCE"
    git -c core.autocrlf=false clone -q --no-checkout https://github.com/mvslovers/RAKF "$S/temp/RAKF"
    git -C "$S/temp/RAKF" config core.autocrlf false
    git -C "$S/temp/RAKF" checkout -q --detach "$RAKF_COMMIT"
    git -c core.autocrlf=false clone -q --no-checkout https://github.com/MVS-sysgen/MVP "$S/MVSCE/MVP"
    git -C "$S/MVSCE/MVP" config core.autocrlf false
    git -C "$S/MVSCE/MVP" checkout -q --detach "$MVP_COMMIT"
else
    log "steps 1-2: existing tree in the volume, resuming it only if step 1b admits it"
fi

# step 1b (R03-1), on every invocation, fresh or resumed: the tree that is about
# to run must be exactly SYSGEN_COMMIT plus the reviewed patch P-01. HEAD must
# equal the pin, and the tracked working files (staged into a scratch index,
# objects in a scratch store) must hash to the same tree as the pin with P-01
# applied. Untracked build products (temp/, MVSCE/, logs) are not part of the
# comparison; the RAKF and MVP clones among them are checked by step 3.
#
# Fail closed (R03-1 round 2): this function runs in a `|| exit 10` context,
# where bash ignores `set -e`, so every command's status is checked explicitly
# and any failure refuses the tree. The patch must exist, apply, and change the
# tree; both trees must be well-formed object IDs.
SCRATCH=
b1_fail() { log "step 1b FAILED: $*"; [ -n "$SCRATCH" ] && rm -rf "$SCRATCH"; SCRATCH=; return 1; }
b1_git() { # GIT_INDEX_FILE-name git-args...: git in $S with the scratch index and object store
    local idx=$1; shift
    GIT_OPTIONAL_LOCKS=0 GIT_INDEX_FILE="$SCRATCH/$idx" GIT_OBJECT_DIRECTORY="$SCRATCH/obj" \
        GIT_ALTERNATE_OBJECT_DIRECTORIES="$S/.git/objects" git -C "$S" "$@"
}
verify_sysgen_tree() {
    local head cur exp pin_tree
    head=$(git -C "$S" rev-parse --verify -q HEAD) || b1_fail "no HEAD in $S" || return 1
    [ "$head" = "$SYSGEN_COMMIT" ] || b1_fail "sysgen HEAD $head is not the pin $SYSGEN_COMMIT" || return 1
    [ -f "$P01" ] && [ -r "$P01" ] && [ -s "$P01" ] || b1_fail "patch P-01 missing, unreadable or empty: $P01" || return 1
    SCRATCH=$(mktemp -d) && [ -d "$SCRATCH" ] || b1_fail "mktemp failed" || return 1
    mkdir -p "$SCRATCH/obj" || b1_fail "cannot create scratch object store" || return 1

    b1_git cur read-tree HEAD             || b1_fail "read-tree HEAD failed" || return 1
    b1_git cur add -u                     || b1_fail "staging the tracked files failed" || return 1
    cur=$(b1_git cur write-tree)          || b1_fail "write-tree (working files) failed" || return 1
    b1_git exp read-tree "$SYSGEN_COMMIT" || b1_fail "read-tree $SYSGEN_COMMIT failed" || return 1
    pin_tree=$(b1_git exp write-tree)     || b1_fail "write-tree (pin) failed" || return 1
    b1_git exp apply --cached "$P01"      || b1_fail "P-01 does not apply to $SYSGEN_COMMIT: $P01" || return 1
    exp=$(b1_git exp write-tree)          || b1_fail "write-tree (pin + P-01) failed" || return 1

    for t in "$cur" "$exp" "$pin_tree"; do
        printf '%s' "$t" | grep -Eqx '[0-9a-f]{40}([0-9a-f]{24})?' || b1_fail "malformed tree id '$t'" || return 1
    done
    [ "$exp" != "$pin_tree" ] || b1_fail "P-01 changes nothing: $P01" || return 1
    if [ "$cur" != "$exp" ]; then
        log "step 1b FAILED: tracked files are not $SYSGEN_COMMIT + P-01 (tree $cur, expected $exp); differing paths:"
        b1_git cur diff --stat "$exp" "$cur" | tee -a "$E/wrapper.log"
        rm -rf "$SCRATCH"; SCRATCH=; return 1
    fi
    rm -rf "$SCRATCH"; SCRATCH=
    log "step 1b ok: HEAD $head, tracked tree $cur = pin + P-01"
}
verify_sysgen_tree || exit 10

log "step 3: validate before sysgen starts"
{ $PINS check-clone rakf "$S/temp/RAKF" && $PINS check-clone mvp "$S/MVSCE/MVP" \
  && $PINS check-mvp-packages "$S/MVSCE/MVP"; } > "$E/pins-pre.txt" 2>&1 \
  || { cat "$E/pins-pre.txt"; log "step 3 FAILED: sysgen not started"; exit 10; }
cat "$E/pins-pre.txt" | tee -a "$E/wrapper.log"

if [ -n "${MVP_PIN_OVERRIDE:-}" ]; then
    log "test 7 negative run: mvslovers.conf [mvp] commit -> $MVP_PIN_OVERRIDE"
    sed -i "s/^commit = $MVP_COMMIT$/commit = $MVP_PIN_OVERRIDE/" "$S/mvslovers.conf"
    grep -n "^commit = " "$S/mvslovers.conf" | tee -a "$E/wrapper.log"
fi

log "step 3a: sysgen --keep-temp --keep-backup --timeout $TIMEOUT (up to $ATTEMPTS attempts)"
cd "$S"
rc=1
for i in $(seq 1 "$ATTEMPTS"); do
    log "attempt $i start"
    set +e
    ./sysgen.py --keep-temp --keep-backup --timeout "$TIMEOUT" --version ose-003 ${CONTINUE_FLAG---CONTINUE} ${SYSGEN_STEP:+--step "$SYSGEN_STEP"} \
        > "$E/sysgen-attempt-$i.out" 2>&1
    rc=$?
    set -e
    log "attempt $i rc=$rc ($(cat .step 2>/dev/null || echo 'no .step'))"
    cp sysgen.log "$E/sysgen-attempt-$i.log" 2>/dev/null || true   # redacted by seal() on exit
    [ $rc -eq 0 ] && break
done
[ $rc -eq 0 ] || { log "step 3a FAILED after $ATTEMPTS attempts"; exit 20; }

log "step 3b: post-run pin evidence"
{ $PINS check-clone rakf "$S/temp/RAKF" && $PINS check-clone mvp "$S/MVSCE/MVP" \
  && $PINS check-mvp-packages "$S/MVSCE/MVP"; } > "$E/pins-post.txt" 2>&1 \
  || { cat "$E/pins-post.txt"; log "step 3b FAILED: build invalid"; exit 30; }
cat "$E/pins-post.txt" | tee -a "$E/wrapper.log"
grep -nE "pins commit|git clone target .* exists, checking out" "$S/sysgen.log" > "$E/sysgen-pin-lines.txt" || true
log "done"
