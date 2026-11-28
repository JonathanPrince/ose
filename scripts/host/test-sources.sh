#!/bin/sh
# OSE-014: fetch the pinned sysgen and MVP sources that the pin and MVP-patch
# host tests read (tests/host/test_pins.py, test_mvp_patch.py). Without them
# those tests skip. Usage: scripts/host/test-sources.sh
#
# Clones go to the shared source cache ($OSE_CACHE_DIR, default
# artifacts/cache/src) through the same pinned fetch as the build scripts:
# checkout at the lock's commit, core.autocrlf=false, clean tree, or failure.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
. "$ROOT/scripts/lib/common.sh"

fetch sysgen https://github.com/MVS-sysgen/sysgen "$SYSGEN_COMMIT"
fetch MVP https://github.com/MVS-sysgen/MVP "$MVP_COMMIT"
log "test sources at their pins in $CACHE: sysgen $SYSGEN_COMMIT, MVP $MVP_COMMIT"
