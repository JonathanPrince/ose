# Third-party software in OSE builds

This file lists third-party code that is compiled into an OSE-built artifact without being part of the OSE repository. Pins live in `ose.lock.json`. Each component's manifest is under `upstream/<component>/`.

Not covered here:
- the vendored platform (`upstream/platform/`, with its own `LICENSE`);
- the platform's guest components (`dependencies.lock.json`).

| Component | Used in | Files | Licence | Notice |
|---|---|---|---|---|
| musl libc 1.2.5 (`0784374d561435f7c787a555aeab8ede699ed298`) | `OSEUTIL` members `CAT`, `WC`, `HEAD` (OSE-211) | `src/misc/getopt.c`, unchanged | MIT | [`upstream/musl/COPYRIGHT`](upstream/musl/COPYRIGHT), which is also carried in `OSEUTIL.manifest.json` |
| UFSD `libufs` (`dependencies.lock.json` `ufsd`) | `OMVS`, `OMVST` and the OSE test modules | `client/libufs.c` | MIT (`dependencies.lock.json`: `LICENSE@1a63bf52`, redistribution permitted) | the UFSD `LICENSE` at the pin; listed here for completeness (OSE-211 adds no UFSD use) |
