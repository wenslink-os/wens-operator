# Security remediation retest: v1.1.1
Date: 2026-12-19. Development review, not independent certification.

## Input evidence
GitHub Actions run 50466338085 from v1.1.0 recorded 42 known vulnerabilities
in the resolved Pillow 12.3.0 package. Every advisory listed 13.0.0 as a fix.
All 11 static Bandit findings were low severity. The user supplied the
desktop dependency and static reports. Other optional dependency jobs did
not report a dependency audit failure in the supplied failure log.

## Remediations
- Pin Pillow==13.0.0 in desktop requirements and the real OCR CI job.
  Existing installations need rebuilding or updating; the v1.0.0 binary is
  unchanged. Pillow and every resolved Linux desktop dependency were checked
  by pip-audit 2.10.1 after this change; no known vulnerabilities were found.
  Windows-only dependencies and the final frozen build are not covered by
  that Linux scan.
- B112: fail closed with a typed observation error and uncertain status
  after dispatch. No automatic input retry or raw exception text.
- B404/B603/B606: ten remaining low-severity findings are explicitly reviewed
  and retained in the unfiltered scanner output. They describe deliberate
  process dispatch, not proven exploitable vulnerabilities. The review ledger
  identifies each finding and its justification; hashes bind it to the
  reviewed source (normalized line endings). No blanket exclusion or nosec
  annotations are used. The separate gate rejects any new or changed finding,
  scan error, absent metrics or change to reviewed files. The raw scanner's
  exit-zero flag is used only to produce the report; the subsequent gate
  determines CI success. Trusted local runtime/OS and PATH assumptions remain.
- OCR resolves the executable to an absolute path, restricts Windows OCR
  to EXE files, sets shell=False and uses the executable directory as cwd.
  Windows inventory uses its fixed system interpreter directory as cwd.

## Actual local tests
- Bandit 1.9.4 unfiltered: 10 low severity, zero medium/high, zero scan errors.
  Review gate passed, and an injected high-severity report failed the gate.
- pip-audit 2.10.1, Linux desktop requirements: 10 resolved packages,
  zero known vulnerabilities at scan time (Pillow 13.0.0).
- This is not proof of absence of unknown vulnerabilities.
- Windows CI and release build/SBOM/provenance remain pending. Trusted
  Authenticode signing and independent external assessment remain pending.

References:
https://github.com/advisories/GHSA-4558-3h8r-v8xp
https://github.com/python-pillow/Pillow/releases/tag/13.0.0
https://bandit.readthedocs.io/en/latest/plugins/b603_subprocess_without_shell_equals_true.html
https://bandit.readthedocs.io/en/latest/plugins/b112_try_except_continue.html
