# Security review: v1.0.0 baseline and v1.1.0 changes
Date: 2026-12-19. Reviewer: development assistant, not an independent third party.
Scope: static inspection of the local source, selective regression tests, release
pipeline and configuration boundaries. No exploitation of external systems.

| ID | Finding | Severity estimate | Remediation / evidence |
|---|---|---|---|
| WENS-01 | Notepad and Calculator used bare executable names on Windows, permitting ambient executable resolution | High in an untrusted working directory | Resolve fixed System32 executables and use their parent as subprocess working directory. Mocked dispatch regression test. |
| WENS-02 | External model server inherited unrelated environment variables, potentially including credentials | Medium | Minimal runtime environment with explicit model key and bounded PATH. External binary remains trusted, not sandboxed. |
| WENS-03 | Browser verification accepted a different HTTPS URL after redirects | Medium | Reject changed final URL before asserting page evidence. Redirect traffic may already have occurred; not network isolation. |
| WENS-04 | Ambiguous URL syntax and invalid port were not uniformly rejected | Medium | Reject backslashes and invalid port before any dispatch. |
| WENS-05 | Mutable GitHub action tags and release write permission throughout build | High supply-chain exposure | Pin current upstream action refs to full Git commit IDs, disable checkout credential persistence, separate build and draft-publish jobs. |
| WENS-06 | No automated known-vulnerability gate or build dependency SBOM | High assurance gap | Add pip-audit on resolved build site-packages and separate optional-dependency/static scanner jobs. Block draft creation on build dependency scan failure. Actual scans pending CI. |
| WENS-07 | Installer checksum was not accompanied by build provenance or Authenticode signing | High assurance gap | GitHub provenance attestation generation and verification gate added; PE metadata and verification script prepared. Windows CA-trusted signature remains blocked on external certificate/provider approval. |

## Tests and limitations
- 176 unit tests pass on Linux, including four new security regression tests.
- The previously released v1.0.0 Windows results were 171 passing, one skipped;
  managed CPU/GPU startup, authentication and file-list preview were observed.
- Live scanner installation in the review environment failed (PyPI file host
  connection timeout). No clean scan or absence of CVEs is claimed. The CI scan
  has not run for this revision. Optional dependencies are scanned separately.
- The CycloneDX SBOM is a **Python build environment dependency inventory**, not
  a complete binary composition inventory. It includes build dependencies and
  does not enumerate Windows system DLLs, bundled Python/Tcl native binaries,
  separately installed models, browser binaries or llama.cpp.
- Known vulnerabilities or incomplete scans must be examined before release;
  do not bypass failures or apply blanket ignores. Static heuristic findings
  require contextual review (e.g. deliberate fixed subprocess calls).
- Action pinning reduces mutable-tag risk, not malicious dependencies, compromised
  runners or maintainer credentials. Build inputs still have version ranges.
- Local storage is trusted; hash chains are not signatures and cannot prevent
  wholesale modification, deletion or replay by a same-user attacker.
- Foreground verification has a race and does not sandbox UI actions. Local
  models can propose incorrect or extra actions; human review remains mandatory.
- Browser requests can contact approved HTTPS endpoints and follow redirects
  before final-URL verification. Do not use against untrusted/private services.
- A malicious selected runtime/model, compromised OS, local port race,
  abrupt process death and same-user DLL substitution are outside guarantees.
- Windows v1.1.0 build, scanner results, provenance and signature gate remain
  unverified on the target runner. This is not a certification or penetration test.
- Independent assessment requires a separate auditor with access to a pristine
  Windows VM and release candidate, signed report, reproduction tests and
  retest of remediations. Do not claim independent clearance until received.

## References
- https://github.com/pypa/pip-audit
- https://github.com/PyCQA/bandit
- https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations
- https://pyinstaller.org/en/latest/usage.html
