# OSE stable command surface (spec section 4). Targets exit nonzero on failure.
# Implemented: check, test-host, build (OSE-004), doctor, fetch, sysgen, smoke (OSE-003), test-guest (OSE-006).
# The rest name their owning task.
PYTHON ?= python3

.PHONY: check test-host doctor fetch build sysgen smoke deploy test-guest test-security package restore lease-status

check:
	$(PYTHON) scripts/check_repo.py

test-host:
	$(PYTHON) -m unittest discover -s tests/host -v

define notyet
	@echo "make $@: not implemented yet (owner: $(1)); see docs/status.md" >&2; exit 2
endef

doctor:
	sh scripts/doctor.sh

# pinned sources and the Hercules build-host image (ADR-0003 option A)
fetch:
	sh scripts/host/hercules-image.sh

build:
	sh scripts/build.sh all
sysgen:
	sh scripts/sysgen.sh run

# two cold IPLs, JES2 and TSO smoke (OSE-003 tests 3-5)
smoke:
	sh scripts/smoke.sh all

# OSE-004 acceptance 2 (deploy + listing job); `sh scripts/deploy.sh run` does 3-4
deploy:
	sh scripts/deploy.sh deploy
# OSE-006 UFSD guest tests T-UFSD-001..008 on a disposable volume restored from
# the OSE-009 baseline (DASD_VOLUME, BASE_SNAPSHOT; TESTS=T001,T002 for a subset)
test-guest:
	sh tests/guest/ufsd/run.sh $(TESTS)
test-security: ; $(call notyet,OSE-007 (plan only in M0b))
# OSE-014: an MVP package from DIR/package.ini (make package DIR=examples/mvp-tally)
package:
	sh scripts/build.sh package $(DIR)
# OSE-009 guest harness (scripts/guest/guest.py; runbook guest-lease-snapshot-restore)
#   make restore DASD_VOLUME=v SNAPSHOT=name OSE_LEASE_TOKEN=token   (verifies, then restores)
restore:
	$(PYTHON) -I scripts/guest/guest.py restore --volume "$(DASD_VOLUME)" --name "$(SNAPSHOT)" --token "$(OSE_LEASE_TOKEN)"
lease-status:
	$(PYTHON) -I scripts/guest/guest.py lease status
