# SignPath Foundation application preparation
Application: https://signpath.org/apply
Terms: https://signpath.org/terms
Status: not submitted. Owner must confirm contact, MFA, reviewer/approver
assignment, and acceptance of provider terms. Eligibility and approval
are decided by the provider.

Project: WENS Operator
Maintainer organization: WENSLink Private Limited (confirm legal identity)
Repository: https://github.com/wenslink-os/wens-operator
Existing release: https://github.com/wenslink-os/wens-operator/releases/tag/v1.0.0
License: MIT for project source; dependency review documented separately.
Purpose: local desktop and workspace automation with explicit execution
approval and outcome receipts. Optional local model and OCR components.
Request: free OSS signing for the project's own Windows application
executable and installer only. Do not sign upstream DLLs, models, or
third-party executables as WENSLink.
Build: GitHub Actions, pinned action revisions, review gates, Windows
smoke test, dependency audit, SBOM, notice inventory, SHA-256 and artifact
provenance. Release pipeline creates draft artifacts pending review.
Privacy: local processing by default; explicitly approved browser
operations and separately configured local model endpoints may be used.
Uninstall: close the app, delete the installed version directory from
LOCALAPPDATA/WENSLink/WENS Operator; workspace is separate.
Signing policy: docs/CODE_SIGNING.md.

The Foundation may not approve a new project without sufficient reputation
and review evidence. Foundation-issued signatures identify SignPath
Foundation as the publisher, not a WENSLink-owned certificate. No signer
certificate is claimed; do not represent an attestation as Authenticode.
Before public release, review unresolved third-party license obligations,
obtain successful Windows runtime tests and verify exact final artifact
signature, checksums and attestation.
