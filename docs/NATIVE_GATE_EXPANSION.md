# Next-release native advisory gate hardening

Candidate only, 2026-12-20 IST. Published version remains v1.1.11. Do not tag
v1.2.0 or assert full security clearance from this patch.

## Confirmed evidence
Maintainer-supplied Windows inventory showed SQLite 3.50.4 with upstream
2025-07-30 source ID 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3
and ENABLE_FTS3/4/5. Upstream documents CVE-2026-11822 and CVE-2026-11824
fixes in 3.53.2. Affected runtime component, no exploit demonstrated in WENS;
no direct SQLite use found in operator_core. An exact version floor is
conservative and does not assume backports or remediation of all later CVEs.
Do not replace DLLs manually.

## Changes
- The tagged source release gate retains Python/OpenSSL/Expat checks and
  adds SQLite plus eight independently mapped Pillow feature libraries:
  AVIF, FreeType, libjpeg-turbo, OpenJPEG, libtiff, Little CMS, HarfBuzz, WebP.
  Uses observed feature versions rather than API compatibility versions.
- A SQLite version older than 3.53.2 blocks the scoped gate even if NVD has
  zero matches. Missing version, failed lookup, reported CVE, incomplete
  response or zero matches without a non-deprecated exact-version CPE
  dictionary entry also blocks. At most one transport retry per component;
  seven-second spacing; no automatic approval or advisory suppression.
- The NVD product mappings are based on official dictionary/search examples.
  A dictionary entry plus no indexed CVEs is not proof of vulnerability
  absence, especially for vendor builds and transitive libraries.
- Partial SBOM records runtime versions separately from Pillow observations.
  It does not claim full linkage, provenance or redistributability. Both
  audit_complete and binary_redistribution_cleared remain false.
- Runtime-only install/start checks do not import SQLite or Pillow for the
  advisory lookup. The release audit uses the already installed secure venv.
- Correct evidence collector treatment of legitimate direct .exe RECORD
  entries in the interpreter's own Scripts directory. Out-of-root paths
  remain refused. Collect SQLite source ID and compile options.

## Run without creating a release
Use the installed Windows v1.1.11 source QA interpreter and the updated
scripts/native_release_gate.py --audit-only --output PATH. This reads
observed runtime versions, makes public NVD queries, saves external SBOM
and audit evidence and returns nonzero on gate failure. The command is not
an audit bypass. It does not install, publish, or modify the runtime.
The formerly observed SQLite 3.50.4 must fail the new gate regardless of
NVD availability. A run can take several minutes; source release CI keeps
its 30-minute limit. Network failures and missing CPE entries need review.

## Remaining boundaries
zlib-ng (both builds), Tcl/Tk, bzip2, libffi, XZ/liblzma, libmpdec,
libtommath, zstd, other Pillow static/transitive libraries, Microsoft
runtime, optional external tools, exact build provenance and license rights
remain open. No binary release clearance, independent audit or signature.
The existing source-only public release remains unchanged. If official
supported Python supplies an adequately patched runtime, retest Windows
and all advisory gates; if not, do not cut a new stable release that
suggests these findings are resolved.

Sources:
- https://www.sqlite.org/cves.html
- https://www.sqlite.org/releaselog/3_50_4.html
- https://nvd.nist.gov/developers/products
- https://nvd.nist.gov/developers/vulnerabilities
- https://nvd.nist.gov/products/cpe/detail/1002083 (libavif)
- https://nvd.nist.gov/products/cpe/detail/1403591 (libjpeg-turbo)
- https://nvd.nist.gov/products/cpe/detail/f15ccfc6-5a99-4ffc-8ca7-34e2d7ff0a9d (FreeType vendor/product example)
- https://nvd.nist.gov/vuln/detail/cve-2020-27823 (OpenJPEG)
- https://nvd.nist.gov/products/cpe/detail/1128334 (Little CMS)
- https://nvd.nist.gov/products/cpe/detail/6c84ae18-f046-467c-8f05-e5dcce42fba6 (HarfBuzz)
- https://nvd.nist.gov/products/cpe/detail/1425604 (WebP)
- https://nvd.nist.gov/vuln/search?cpeFilterMode=cpe&cpeName=cpe%3A2.3%3Aa%3Alibtiff%3Alibtiff%3A3.6.0%3Abeta%3A%2A%3A%2A%3A%2A%3A%2A%3A%2A%3A%2A&resultType=records (libtiff)
