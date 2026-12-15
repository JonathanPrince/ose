# Upstream: musl libc (`getopt.c` only)

Pin: `ose.lock.json` component `musl` (release 1.2.5, tag `v1.2.5`, commit `0784374d561435f7c787a555aeab8ede699ed298`). Licence: MIT, copied in [`COPYRIGHT`](COPYRIGHT) from the pin. Reuse class R2 (ADR 0012): compiled unchanged; no patches, so there is no `patches/` directory.

## What is used, and why
- **One file:** `src/misc/getopt.c` (106 lines), the POSIX `getopt()` used by the OSE utilities `cat`, `wc` and `head` (OSE-211).
- **Why this file:** OSE-211 design note §9.3 (`docs/research/2026-12-14-stream-only-utilities-design.md`). It is the interface POSIX defines and later ported utilities expect. It is plain C, it follows XBD 12.2, and libc370 has no `getopt`.
- **Decision:** the human chose it on 2026-12-15 (U4), together with this cache route (U4b).

## How it is consumed (ADR 0004 decisions 4–5)
- It is **not vendored**. `scripts/check_repo.py` fails if a file named `getopt.c` exists under `src/`.
- `python -I scripts/upstream/fetch.py musl` downloads the release asset into `artifacts/cache/musl/`. It then:
  1. checks the asset's sha256 against the lock;
  2. extracts only `musl-1.2.5/src/misc/getopt.c` and `musl-1.2.5/COPYRIGHT`, which must be regular members;
  3. checks each extracted file's sha256 against the lock's `files` key;
  4. writes them to `artifacts/cache/musl/1.2.5/`.
- `tests/guest/omvs/build.sh` never downloads. It runs `fetch.py --verify musl`, which re-checks the hashes offline, and compiles the cached file. It stops with a message naming `fetch.py` if the file is absent or differs.
- **The `files` and `archive_root` lock keys** are OSE-only optional keys. `upstream/README.md` belongs to the vendored platform (ADR 0008) and is not edited in OSE, so they are documented here and in `scripts/upstream/fetch.py`.
  - `files`: a list of `{path, sha256}`, where the path is relative to `archive_root` and the hash is over the upstream bytes.
  - `archive_root`: the asset's top directory.
  - `scripts/check_repo.py` checks both.

## OSE-owned files around it
Two stub headers satisfy the musl-internal includes without editing the file. They are OSE's own code, not musl's:

| Stub header | Provides |
|---|---|
| `src/utils/lib/musl/locale_impl.h` | `#define __lctrans_cur(x) (x)` |
| `src/utils/lib/musl/stdio_impl.h` | `FLOCK`/`FUNLOCK` as no-ops; an empty `weak_alias`, so `getopt` is the only external name for the function |

Build note: the utilities call `getopt` with a leading `:` in the option string and `opterr = 0`. musl's message routine `__getopt_msg` writes through stdio, which is TSO TPUT under libc370, and is therefore never reached. The utilities write their own diagnostics to fd 2.

## Provenance
| Check | Result |
|---|---|
| Asset | `https://musl.libc.org/releases/musl-1.2.5.tar.gz`, sha256 `a9a118bbe84d8764da0ea0d28b3ab3fae8477fc7e4085d90102b8596fc7c75e4`. OSE-211 review r3 matched it against Debian and Buildroot. |
| Signature | `musl-1.2.5.tar.gz.asc`, sha256 `d9030116…6306`. `gpg --verify` gave "Good signature from musl libc <musl@libc.org>", key fingerprint `8364 8929 0BB6 B70F 99FF DA05 56BC DB59 3020 450F` (2026-12-15, OSE-211 phase 2). |
| Signing key | Taken from two sources: `https://musl.libc.org/musl.pub`, and Debian `musl` 1.2.5-3 `debian/upstream/signing-key.asc` from sources.debian.org. The two are byte-identical (sha256 `bf6baaa6…57be`), and the signature verifies with the Debian copy. |
| Tag and commit | `git ls-remote https://git.musl-libc.org/git/musl refs/tags/v1.2.5` gives `0784374d…` (a lightweight tag; commit "release 1.2.5", 2024-02-29). The git blobs of `src/misc/getopt.c`, `COPYRIGHT` and `VERSION` at that commit are byte-identical to the tarball's (OSE-211 rework r3). |

## Reconsider when
- A musl release changes `getopt.c`. A bump is a task of its own (ADR 0004 decision 7).
- libc370 gains a `getopt`.
- A utility needs `getopt_long`.

## Upstream contact
None needed: R2 sends nothing upstream.
