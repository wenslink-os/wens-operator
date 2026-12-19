# v1.1.8 Windows source delivery and native security record

## v1.1.7 findings

The supplied Windows release evidence matched its declared asset hashes and
installer provenance. The app held 89 native files and the outer installer
archive 57; 47 distinct Microsoft runtime DLL names/hashes appeared across them.
OpenSSL 3.0.16 was identified by the actual runtime metadata and local source
hash matches. The NVD CPE query for that version returned 38 CVE records on
2026-12-19; it is not a determination of WENS exploitability. OpenSSL 3.0
public security support ended on 2026-09-07. A Python package SBOM cannot
establish coverage for these native libraries.

Microsoft rights were not established. Instead of deleting DLLs from an
existing executable or asserting redistribution rights, the tagged release
now produces a source ZIP and PowerShell setup. No Python, Microsoft, Pillow
or other native binaries are distributed by this WENS installer. The user
obtains Python from its original distributor and wheels directly from PyPI.
The legacy frozen EXE is an internal-only developer build, not a release asset.
This changes the installation experience: Python is a prerequisite, and the
first setup requires Internet access. Optional OCR, browser, speech and model
components remain separately installed; they are not claimed audited here.

## Runtime selection and checks

- Standard GIL-enabled Windows x64 CPython 3.14.11 or later security patch in
  the same series; CI uses 3.14.11 exactly. The official Windows build
  reference tags OpenSSL 3.5.10, zlib-ng 2.2.5, Tcl/Tk 9.0.5.0, and the
  Expat source header specifies 2.11.0. The setup verifies observed runtime
  minimums; it does not claim the user's runtime originates from Python.org
  solely from its version. Obtain the official runtime separately.
- OpenSSL 3.5 LTS >= 3.5.10, Expat >= 2.11.0, zlib-ng >= 2.2.5,
  Tcl >= 9.0.5; reject older or unsupported baselines.
- Use exact Windows CPython 3.14 wheel SHA-256 pins from PyPI metadata for
  Pillow, pywinauto, comtypes, pywin32 and six, and the existing locked pip.
  No source distribution fallback. A fresh local environment is required.
- The source ZIP validator rejects native and nested archive suffixes,
  binaries disguised as text, path escapes, symlinks and duplicate names.
  CI installs from the actual extracted source ZIP and smoke-tests the GUI.
- Full resolved Python package audit remains mandatory. A partial external
  runtime CycloneDX SBOM and NVD CPE queries for CPython, OpenSSL and Expat
  are separate evidence. A nonempty match list, incomplete response or
  unavailable lookup fails the tagged release gate; no advisory is ignored.
  No match does not prove absence of vulnerabilities or advisory database
  coverage. Unqueried external components remain explicitly unresolved.
- Candidate source ZIP, evidence and checksums are attested/checksummed;
  draft-only release policy remains. No self-contained EXE is released.

On 2026-12-19 a live NVD query of the selected upstream Python 3.14.11,
OpenSSL 3.5.10 and Expat 2.11.0 versions found no indexed match. This was
a query of intended versions only, not an audit of a real Windows build.
The tagged workflow repeats queries for actual runtime observations.

References:
- https://www.python.org/downloads/release/python-31411/
- https://github.com/python/cpython/blob/v3.14.11/PCbuild/get_externals.bat
- https://github.com/python/cpython/blob/v3.14.11/Modules/expat/expat.h
- https://openssl-library.org/post/2025-02-20-openssl-3.5-lts/
- https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
- https://learn.microsoft.com/en-us/cpp/windows/universal-crt-deployment
- https://nvd.nist.gov/developers/vulnerabilities

## Installation

After provenance and checksum verification, extract the source ZIP to a new
directory. Install official Python 3.14.11 (standard 64-bit) separately, then:

    .\scripts\install-source-windows.ps1
    .\scripts\start-source-windows.ps1

No admin privilege or system DLL deletion is requested. Existing WENS workspaces
and the old application installation are not replaced. The existing developer
installation script and CLI remain available for development/legacy use, not
the reviewed release setup.

Windows CI, real Windows runtime observations and source installer operation
must be verified. Broader native security review (including the native payload
inside externally downloaded libraries), independent review and trusted
code signing remain open. No legal or independent security clearance is
claimed. Do not publish the older frozen candidates based on the source path.

## v1.1.8 pre-tag runtime normalization correction

Windows source-package CI run 50489807937 rejected the OpenSSL baseline before
installation. The original code incorrectly sliced CPython's five-element
OpenSSL version tuple. A live local OpenSSL 3.5.10 runtime returned
(3, 5, 0, 10, 0) and packed integer 0x305000a0. The official Python 3.14.11
Windows x64 embeddable ZIP's libcrypto DLL also contains the OpenSSL 3.5.10
release string. The corrected gate verifies the release text and the OpenSSL
3 packed integer together; it rejects inconsistent or pre-release data and
retains the same minimum 3.5.10 LTS policy. CI now prints the observed runtime
JSON before enforcing the baseline. The exact GitHub runner runtime has not
yet been observed in a successful new run.

Reference: https://docs.openssl.org/3.5/man3/OpenSSL_version/
