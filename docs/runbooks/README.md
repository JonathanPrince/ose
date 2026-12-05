# Runbooks

Procedures a person can follow without AI help (spec §8): build, IPL, shutdown, dump, restore, diagnostics. Each runbook lists its prerequisites, exact commands, expected output and how to tell failure from success. Each was last verified against a named commit and date.

| Runbook | Owner task | Last verified |
|---|---|---|
| build-host.md | OSE-003 | not yet |
| sysgen-and-ipl.md | OSE-003 | not yet |
| guest-lease-snapshot-restore.md | OSE-009 | not yet |
| [hello-compile-deploy.md](hello-compile-deploy.md) | OSE-004 | 2026-11-26, partial (compile only) |
| [ufsd-operator-rules.md](ufsd-operator-rules.md) | OSE-021 | not run as a procedure; rules rest on the OSE-020 guest runs of 2026-12-04 (UFSD `1a63bf52`) |
