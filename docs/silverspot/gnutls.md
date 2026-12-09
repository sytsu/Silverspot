<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-09) -->
# GnuTLS 3.8.13 and Nettle 3.10.2

Wine's bcrypt (hashes, ciphers, keys), secur32 (schannel: TLS for a game's network connections) and crypt32 (certificates) call
GnuTLS through a static symbol table on this port (`build/crypto-unix/`). The app linked archives that Madeira built and committed in
`app/Madeira/`: GnuTLS 3.8.9 (released 2025-02) and Nettle 3.10.1. The workflow already built the stack from the tracked tarballs in
`build/gnutls-ios/src/`, but used that build only for the headers and the symbol table.

## What changes

- **GnuTLS 3.8.13** (2026-04-29) and **Nettle 3.10.2** take the place of 3.8.9 and 3.10.1. GMP stays 6.3.0.
- `build-ipa.yml` copies the four archives it builds (`libgmp.a`, `libnettle.a`, `libhogweed.a`, `libgnutls.a`) into `app/Madeira/`
  and fails if `libgnutls.a` is not 3.8.13. The archives are no longer tracked; like FFmpeg's, they are build outputs (`.gitignore`). So
  what the app links is built from the tracked sources, which is what the notices promise.
- The cache key of the stack names the new versions, so the first build after this change builds it again (a few minutes).

GnuTLS's NEWS lists 20 security advisories from 3.8.10 to 3.8.13, six of them rated high: three heap overruns in DTLS reassembly
(schannel can do DTLS), name constraints compared case-sensitively (a certificate a CA excluded could pass), and two on the server side
(RSA-PSK identity truncation, a NULL dereference in PSK binder checks). Others a TLS client and certificate checks meet: a heap
overread in the SCT extension parser, double-frees when exporting a SAN otherName and during certificate import, a multi-entry OCSP
response that bypassed revocation, an overread parsing OpenSSL PEM keys, a missing RSA coprimality check, and a timing side channel in
PKCS#7 padding removal. The PKCS#11 ones do not apply here (no p11-kit).

## Where the tarballs come from

gnupg.org cannot be reached from where this was made; Ubuntu's archive can.

- `nettle-3.10.2.tar.gz` is Ubuntu's `nettle_3.10.2.orig.tar.gz`. Its upstream signature (`.asc`, also in the archive) checks out
  against the signing key Debian ships in `debian/upstream/signing-key.asc` (Niels Möller).
- `gnutls-3.8.13.tar.xz` is Ubuntu's `gnutls28_3.8.13.orig.tar.xz`. Its SHA-512 is the one in the source index of Ubuntu's development
  series (tenacious), whose `InRelease` is signed by the Ubuntu archive key. That orig tarball carries no upstream signature there;
  3.8.12's does, and it checks out against Debian's GnuTLS signing keys.
- GMP is unchanged.

## Tests

- `tests/host/check-silverspot-gnutls-3813.py`: versions, checksums, tarball layout, the untracked archives, the workflow's copy step and
  cache key, the notices, and that the 106 GnuTLS functions Wine's three unix sides look up are declared in 3.8.13's headers.
- Built here for Linux with `build.sh`'s configure flags (host compiler, no iOS SDK): GMP, Nettle and GnuTLS build, and the built
  `libgnutls.a` defines all 106 functions, as Madeira's 3.8.9 archive did.

## Limits

- Not built for iOS here and not tried on a device. The iOS build runs in `build-ipa.yml` on the owner's Mac.
- A local Xcode build now needs `bash build/gnutls-ios/build.sh` and the four archives copied into `app/Madeira/`, as it already needed
  for FFmpeg.
- GnuTLS 3.8.13 itself was checked against Ubuntu's signed index, not against upstream's own signature.
