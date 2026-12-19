# WENS Operator security review and remediation, 2026-12-19

**Status: development review only, not an independent audit or certification.**
Baseline: v1.1.9 (maintainer-reported public commit 1fce7ed; local source
mirror ccea6fb51ec94e3fce2c19fd3a2c90a5b186614b). Candidate: v1.1.10.
The local mirror and public commit have different commit IDs; remote source
equivalence must be independently verified before external review.

## Finding and remediation

| ID | Severity / status | Evidence and disposition |
|---|---|---|
| WENS-SEC-01 | Moderate, provisional; candidate fix | The isolated browser in workflow.py previously called route.continue_ for any main-frame HTTPS GET. Playwright documents that redirects do not invoke that route handler again. The final URL assertion rejected verification only after navigation. Thus an approved website could cause a GET to an unapproved destination. No exploitation, credential access, or user-data disclosure was demonstrated. The README previously warned requests might follow redirects. Candidate uses context routing, one exact approved document GET, max_redirects=0, rejects non-2xx and URL mismatches before rendering, rejects all subsequent network requests, and never falls back to continue or retry. Six mock regressions passed. Real Chromium and Windows CI must pass before closing the finding. |
| WENS-SEC-02 | Residual boundary | Workspace private/trusted assumption: path checks use is_symlink and separate opens; Windows junctions, hard links and concurrent directory replacement are not comprehensively defended. Receipt hashes are not signatures; a local writer can rewrite the history. Explicitly excluded from current threat model. Independent reviewer should test reparse points, directory replacement, ACLs, crash consistency and receipt-chain truncation; do not use shared/untrusted workspace or sensitive files. |
| WENS-SEC-03 | Residual boundary | Native input guard checks foreground identity, keyboard focus and OCR stability; an OS scheduling race remains between validation and dispatch. Real Windows focus theft, DPI/multi-monitor, menu/IME, hosted Calculator package and cancellation must be adversarially retested. No administrator, credential, payment or sensitive use. |
| WENS-SEC-04 | Residual boundary | Managed llama.cpp and Tesseract are user-trusted external executables, not sandboxed or authenticated by names. Inspect executable provenance, model parsing and loopback authentication; test process cleanup and cancellation. |
| WENS-SEC-05 | Open release assurance | External dependency and native component audits remain partial. v1.1.9 CI success is maintainer-reported evidence, not a fresh advisory scan. Source delivery is not Authenticode signing. No independent auditor report or full native SBOM exists. |
| WENS-SEC-06 | Open availability risk | Browser document fetch, OCR and native parsing can consume resources. The candidate bounds fetch time, not response bytes or browser process memory. A real resource exhaustion test and resource ceilings remain desirable. |

Severity is preliminary engineering judgment, not CVSS scoring or external
validation. The isolated browser restrictions do not apply to explicit
open_url default-browser dispatch. The browser is not a network sandbox, and
approved HTTPS endpoints themselves may perform side effects or return
untrusted data. No broad assurance about browser engine background traffic,
private networks, or denial-of-service resistance is made.

## Tests and evidence

- Baseline: python -m unittest discover -s tests -q: 254 discovered, 253
  passed, one optional PyInstaller archive integration skipped.
- Candidate: 260 discovered, 259 passed, one skipped. Six new regressions:
  single exact GET, different URL/method/frame/resource, redirect/error,
  network exception, cancellation, response URL mismatch.
- Live localhost HTTPS test using the installed Playwright APIRequestContext
  and disposable test certificate: max_redirects=0 returned HTTP 302; server
  recorded only /start (the redirect target was not contacted). This verifies
  the fetch option, not real Chromium integration.
- Real Chromium smoke attempt: blocked because the Playwright browser bundle
  is absent and the system Chromium launcher has no actual binary. Added a
  CI smoke using a temporary TLS loopback server to validate the true route,
  positive page rendering, blocked image request, and zero redirect-target
  hits. The test uses ignore_https_errors **only** in its local fixture.
- Prior v1.1.9 CI Core tests 50494635805, Security 50494635731, tagged release
  50494937451 reported successful by maintainer. Release published and real
  Calculator 8 x 9 = 72 verified by maintainer. Notepad live verification was
  at v1.1.5; no new Windows live testing performed in this Linux environment.
- Fresh Bandit/pip-audit unavailable here. No scanner results fabricated.
  Candidate retains the unfiltered gate, with version-only installer hash
  update, no new suppression or severity relaxation. CI must verify it.

## Independent audit scope and acceptance

Provide the public repository, pinned tag and artifact hash, release
provenance, SECURITY.md, current SBOMs, historical CI reports, test fixtures
and source review. Auditor should independently test the threat model,
planner untrusted proposals/approval, browser isolation, filesystem attacks,
scheduler/recording tamper and at-most-once execution, receipt limitations,
native input safety, runtime server lifecycle and CVE/licensing chain.
Use disposable accounts/VMs and synthetic documents only; do not test real
user secrets or unauthorized hosts.

Require an external reviewer unaffiliated with development to issue a dated
report identifying exact code revision, methods, evidence, findings, severity,
limitations and residual risk; confirm remediation independently. No
unresolved critical/high findings at release, and documented disposition of
all other findings. A CI pass or automated score is not independent audit.

References:
- NIST SSDF: https://csrc.nist.gov/Pubs/sp/800/218/Final
- Playwright route redirect behavior: https://playwright.dev/python/docs/api/class-page#page-route
- Playwright redirect option: https://playwright.dev/python/docs/api/class-route#route-fetch
- OSTIF audit coordination: https://ostif.org/get-an-audit/
- OpenSSF Scorecard automated checks: https://openssf.org/scorecard/
