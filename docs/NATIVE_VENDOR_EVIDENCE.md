# Native vendor evidence follow-up (2026-12-20 IST)

Development candidate, no published version change. The previous Windows
retest passed 290 tests with one skip. Its captured inventory listed 48
CPython-native and 77 installed-distribution native file rows with no
file-read errors. This is not a module loading trace.

## Pinned Pillow wheel

PyPI publishes the CPython 3.14 Windows x64 Pillow 13.0.0 wheel with digest
f7cbb7a64e7ec664775195e4f81923bc8a93d9451b963f844e59118f63147a7a,
matching requirements-windows-secure.txt. The verifier compares an actual
downloaded copy with this digest before reading ZIP members. It compares
all native, notice and embedded SBOM file hashes and sizes to supplied
installed evidence, checking both directions and SBOM JSON equality.
A matching report proves consistency with that wheel, not fresh inspection
of remote installed bytes or verification of a PyPI attestation. The
read-only PE32+ parser gathers direct and delay import names; it cannot
identify static object code, resolve DLL paths or prove dynamic loading.
Parser failures are preserved, not treated as absence of imports.
No wheel content is executed, installed, or extracted.

The reported SBOM associates _imagingft with HarfBuzz 14.5.0, FriBiDi
1.0.17, Raqm 0.11.0 and fribidi-shim. Feature probes reported false for
Raqm and HarfBuzz. The SBOM includes optional components and is not
a proof of static composition or active support. Little CMS reports
2.19.1 in metadata but 2.19 in the runtime API; neither replaces the other.
The wheel comparison plus separate advisory queries preserve both facts.
The reported zlib-ng version is 2.3.3, distinct from CPython's 2.2.5.

The license evidence lists MIT for HarfBuzz, LGPL-2.1-or-later for optional
FriBiDi, GPL-3.0-or-later for optional libimagequant, and other component
notices. Optional SBOM entries do not establish which components are
linked or what binary redistribution terms apply. No license is reclassified
or suppressed. This project remains source-only; third-party license and
redistribution review requires exact wheel provenance and construction
evidence, particularly for static dependencies. No legal clearance.

## CPython vendor installer claims

The official 3.14.11 Windows x64 installer SPDX inventory identifies these
additional components and CPE mappings. Claims are separate from installed
runtime observations, and may have vendor patches or platform differences.

| Component | Vendor SBOM version | Observed/remaining |
|---|---|---|
| bzip2 | 1.0.8 | Installer claim |
| libffi | 3.4.4 | Installer claim |
| XZ | 5.2.5 | Installer claim |
| Tcl/Tk | 9.0.5.0 | Tcl 9.0.5 observed; Tk API 9.0 only |
| mpdecimal | 4.0.0 | libmpdec 4.0.0 observed |
| zlib-ng | 2.2.5 | Runtime agrees |
| zstd | 1.6.0 | Installer claim |
| SQLite | 3.50.4.0 | Runtime 3.50.4 observed, blocked |

The same SPDX file has another mpdecimal entry at 2.5.1; it is not
used as the observed Windows runtime version. These extra claims are
not promoted into the release gate as exact installed identities.
The supplemental verifier's optional advisory mode queries three
Pillow SBOM components (HarfBuzz, Little CMS and FriBiDi) and seven
CPython installer claims. It uses the existing strict NVD query logic;
no match or missing CPE is not a completed audit. The original release
gate remains unchanged and will still block current SQLite.

## SQLite remediation decision

The official Python 3.15.3 Windows installer and embeddable SBOMs
both identify SQLite 3.53.4.0. This is below the conservative 3.54.0
floor, so switching to that released interpreter does not meet the
current policy. SQLite upstream 3.55.0 exists, but it has not been
verified in a supported CPython Windows build for this product. No DLL
replacement, interpreter downgrade, unsupported build, or audit
exception is recommended. An updated supported vendor build and
physical Windows validation remain necessary.

## Run

Use the secure venv Python to download the pinned requirements wheels
with pip download --only-binary=:all: --require-hashes (no install), then
run scripts/verify-pillow-wheel-evidence.py --wheel PATH --evidence PATH
--output PATH --advisories. Exit 0 means the wheel and supplied recorded
artifacts matched, NOT that the advisory or release gates passed. Inspect
the full report including auxiliary advisory matches, unavailable CPEs,
PE parse errors and unresolved static/optional dependencies. The
audit_complete and binary_redistribution_cleared fields are always false.

## Primary references

- https://pypi.org/project/pillow/13.0.0/
- https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe.spdx.json
- https://www.python.org/ftp/python/3.15.3/python-3.15.3-amd64.exe.spdx.json
- https://www.python.org/ftp/python/3.15.3/python-3.15.3-embed-amd64.zip.spdx.json
- https://www.sqlite.org/chronology.html
- https://www.sqlite.org/cves.html
- https://learn.microsoft.com/en-us/windows/win32/debug/pe-format
- https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html
- https://nvd.nist.gov/products/cpe/detail/4f3f444e-633f-4407-ae8e-4efefc791799

Independent security audit, full native linkage and license clearance,
trusted signing, Windows verification and the real competitor benchmark
remain outstanding.
