# Windows native advisory gate follow-up (2026-12-20 IST)

Status: development candidate only. No new release or redistribution clearance.

## Maintainer-observed Windows evidence

The candidate ran 284 tests (283 passed, one skipped), and its advisory-only
run returned exit 1. Report: 14 SQLite identifiers, five unindexed components,
five preliminary zero-match rows, and one unavailable HarfBuzz row. The
Little CMS 2.19 dictionary rows were RC-only: the earlier prefix check
incorrectly counted those as stable-version coverage. The follow-up excludes
non-generic update/edition/platform rows. No CVE match, missing version,
unindexed CPE, transport failure or malformed response is suppressed.

## SQLite component review

The observed CPython 3.14.11 runtime uses SQLite 3.50.4, with FTS3/4/5 and
R-Tree enabled. The recorded compile options do not list
ENABLE_FTS3_PARENTHESIS or ENABLE_SESSION. This is useful context but not
proof of all build flags, possible extension loading, or absence of
vulnerability. Source search in operator_core and declared requirements
did not identify a direct SQLite dependency, SQL interface or database
import. Transitive/optional dependencies or external tooling have not
been fully evaluated. No application-level exploit was demonstrated.

| Reported CVE | Upstream disposition or prerequisite | WENS review status |
|---|---|---|
| 2025-70873 | Optional ZIP extension, fix listed at 3.52.0 | Extension availability and CLI scope unverified |
| 2026-11822 | FTS5, fix 3.53.2 | FTS5 observed; SQL/database attack path unverified |
| 2026-11824 | FTS5, fix 3.53.2 | Same upstream issue as above; not counted as a separate confirmed WENS defect |
| 2026-119371 | CTE resource exhaustion, fix 3.54.0 | SQL/database attack path unverified |
| 2026-119372 | FTS3/4 parenthesis option, fix 3.54.0 | Required compile option not listed; not cleared |
| 2026-119373 | FTS5 memory safety, fix 3.54.0 | FTS5 observed; attack path unverified |
| 2026-119374 | FTS5 memory safety, fix 3.54.0 | FTS5 observed; attack path unverified |
| 2026-119375 | WAL-related disclosure, fix 3.54.0 | Untrusted database/WAL attack path unverified |
| 2026-119376 | Expression resource exhaustion, fix 3.54.0 | Untrusted SQL/view attack path unverified |
| 2026-119377 | Authorizer bypass, fix 3.54.0 | Relevant authorizer/SQL usage unverified |
| 2026-119378 | R-Tree memory safety, fix 3.54.0 | R-Tree observed; attack path unverified |
| 2026-119379 | Session extension memory safety, fix 3.54.0 | Required compile option not listed; not cleared |
| 2026-119586 | Shell recovery workflow, not core SQLite according to upstream | No WENS recovery-shell path identified; external CLI scope unresolved |
| 2026-119591 | Resource exhaustion, fix 3.54.0 | Untrusted SQL/view attack path unverified |

The advisory floor is therefore raised to **3.54.0 for these reviewed core
findings**. It is not an all-CVE remediation version; in particular the
NVD shell finding includes versions through 3.54.1. All reported matches
remain blocking, including shell/extension matches, until a separately
reviewed, exact-component applicability process is available. There is no
auto-ignore or approval mechanism here. The official CPython runtime needs
a supported vendor-built remediation and a new physical Windows audit.
Do not swap DLLs manually, relax the baseline, or assume the next Python
patch contains a particular SQLite version.

## HarfBuzz and native dependency evidence

Pillow 13.0.0 upstream describes HarfBuzz-linked wheels and lists a HarfBuzz
14.5.0 dependency update. This is release metadata, not proof of the version
in the installed Windows binary. Missing Raqm/HarfBuzz feature detection
does not establish that HarfBuzz is absent. Both feature flags and SQLite
module/default-defensive observations are now recorded. The installed
distribution evidence collector now captures bounded JSON documents in its
PEP 770 dist-info/sboms directory and hashes them. Documents remain vendor
claims until their origin and exact installed wheel are verified. A missing
SBOM is not a negative component finding. No embedded SBOM is trusted as
automatic clearance or direct runtime linkage evidence.

Use the same secure Windows QA interpreter for the audit-only gate and
collect-runtime-evidence.py. Retain the raw output for independent review.
Still unresolved: zlib-ng (two builds), Tcl and Tk exact build, bzip2, libffi,
XZ, libmpdec, libtommath, zstd, other embedded/transitive libraries,
Microsoft runtime, optional tools, provenance and license clearance.
The gate is intentionally fail-closed; Windows tests must be rerun.
Independent audit and trusted code signing are not performed by this patch.

## References

- https://sqlite.org/cves.html
- https://nvd.nist.gov/vuln/detail/CVE-2026-119586
- https://nvd.nist.gov/developers/products
- https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html
- https://github.com/python-pillow/Pillow/releases/tag/13.0.0
- https://packaging.python.org/en/latest/specifications/recording-installed-packages/
