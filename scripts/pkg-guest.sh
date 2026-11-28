#!/bin/sh
# OSE-014: install and test a built MVP package on the leased guest volume.
# Usage: scripts/pkg-guest.sh install NAME        (build first: scripts/build.sh package DIR)
#        scripts/pkg-guest.sh check-absent NAME   (after an OSE-009 restore)
# DASD_VOLUME selects the guest. The install runs as the ADMIN user MVSCE01 and the
# runtime checks as MVSCE02 (ADR-0007); both credentials are read at run time from
# the volume and redacted. Evidence: artifacts/evidence/ose-014/guest/runs/<UTC>-<pid>/.
# Exit 0 only if every check passed, the shutdown was clean and the evidence export
# was verified.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/lib/common.sh"
[ $# -eq 2 ] || { echo "usage: $0 install|check-absent NAME" >&2; exit 2; }
mode=$1; name=$2
case "$mode" in install|check-absent) ;; *) echo "usage: $0 install|check-absent NAME" >&2; exit 2 ;; esac
case "$name" in *[!A-Z0-9]*|"") die "package NAME must be 1-8 of A-Z 0-9" ;; esac
[ -f "$ROOT/artifacts/packages/$name/manifest.json" ] || die "no built package $name: run scripts/build.sh package DIR"
P02=upstream/mvp/patches/0001-offline-update-without-git-pull.patch
[ -f "$ROOT/$P02" ] || die "missing $P02"
OUT="${OSE014_EVIDENCE_ROOT:-$ROOT/artifacts/evidence/ose-014/guest}/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
[ ! -e "$OUT" ] || die "$OUT exists"
GUEST_EV=/work/evidence/ose-014/runs/${OUT##*/}
guest_lease_begin                      # OSE-009: exclusive use of $DASD_VOLUME
admin_creds || die "cannot read the ADMIN credentials from $DASD_VOLUME"
guest_run ose-mvp /ose/scripts/guest/mvp_guest.py "$mode-$name" --mode "$mode" \
    --pkg "/ose/artifacts/packages/$name" --mvp-commit "$MVP_COMMIT" --mvp-patch "/ose/$P02"
