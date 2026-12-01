# Sourced by run-e5.sh (review R07-E5-1). e5_raw_guard DIR installs an EXIT trap
# that removes DIR (raw, possibly credential-bearing guest output) on every exit,
# normal or not, and then hands over to the OSE-009 lease cleanup
# (guest_lease_end) when a lease is held. Call it after guest_lease_begin, whose
# own EXIT trap it replaces and chains to.
e5_raw_guard() {
    E5_RAW=$1
    trap e5_end EXIT
}
e5_end() {
    rc=$?
    set +e                     # the caller runs with set -e; the trap must not abort halfway
    if [ -n "${E5_RAW:-}" ] && [ -e "$E5_RAW" ]; then
        rm -rf "$E5_RAW"
        if [ -e "$E5_RAW" ]; then
            echo "e5: raw output $E5_RAW could not be removed: delete it by hand" >&2
            [ "$rc" -ne 0 ] || rc=3
        fi
    fi
    if [ -n "${GUEST_LEASES:-}" ] && command -v guest_lease_end >/dev/null 2>&1; then
        (exit "$rc")
        guest_lease_end        # exits with rc, or nonzero if a lease was kept
    fi
    exit "$rc"
}
