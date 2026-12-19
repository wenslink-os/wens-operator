# Native dependency notice review, v1.1.7

## Submitted v1.1.6 release candidate

The submitted THIRD-PARTY-NOTICES (1).zip matched release asset SHA-256
1fc8e9a1bbe527d262f0b16468db7c33e9d809f6b42460a3e7c74d1f6e78833d.
All 69 declared notice hashes matched; the build inventory listed 13 Python
distributions and 89 application native files. The other submitted ZIP was an
earlier build with pip 25.0.1, not an identical duplicate. Pillow's actual notice
included bundled library terms. The earlier collector included incidental Python
source and bytecode; the native inventory did not establish OpenSSL's specific
notice or Microsoft runtime redistribution eligibility.

## Changes

- Restrict notice collection to text license-like files and distribution license
  metadata, excluding executable and source-code suffixes and bytecode caches.
- Keep original bytes, per-file digest and relative source location.
- Record CPython runtime library version information, PE resource metadata and
  local exact-file hash matches. Filename and version hints are not origin proof.
- Include hash-verified upstream reference files for matching runtime versions.
  The CPython 3.12.10 PCbuild dependency references include bzip2 1.0.8, libffi
  3.4.4, OpenSSL 3.0.16, XZ 5.2.5, Tcl/Tk and zlib. Do not apply those
  specific hints to unrelated Python versions. The floating CI Python 3.12
  version can differ from 3.12.10, so the report may flag a missing reference.
- Read the one-file installer archive without running it. Compare every
  embedded app native file and notice hash against the reviewed app inventory
  and sidecar; reject discrepancies. Include outer EXE and archive-native-file
  hashes in installer-native-inventory.json in the release sidecar. The
  installed app retains the original app-level inventory, not the outer
  installer inventory (avoids a self-reference).
- Preserve the security gates and draft-only release policy.

## Upstream references

See native-licenses/sources.json for exact source URLs and SHA-256 values.
Additional references:

- https://github.com/python/cpython/blob/v3.12.10/PCbuild/get_externals.bat
- https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
- https://learn.microsoft.com/en-us/cpp/windows/universal-crt-deployment
- https://pyinstaller.org/en/stable/license.html

## Unresolved release conditions

The source match is only a match against files present in the local build
environment. PE version strings can be absent or misleading. Neither proves the
origin of modified binaries or the identity of statically linked components.
A Python package SBOM does not cover all native library versions or advisories.
Actual Windows installer inventory, version-specific notices and native
vulnerability review are still required. Confirm source-disclosure obligations
where applicable and the license terms of each embedded component. Microsoft's
runtime redistribution rights are not established by a Windows installation or
a hash match alone; establish applicable redistribution rights and verify each
file or produce a reviewed alternative build without the affected app-local
runtime copies. Do not remove DLLs blindly. Authenticode signing and an
independent expert security/license review remain outstanding.

Do not publish the candidate based solely on these automated checks. No
independent audit, legal approval or native vulnerability clearance is claimed.
