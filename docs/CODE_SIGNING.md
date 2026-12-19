# Code signing policy and readiness (2026-12-19)

**Authenticode status: unsigned.** No signing certificate, organization ID or
provider token has been obtained. The published v1.0.0 installer is unsigned.
The planned v1.1.0 release adds PE product metadata, SHA-256 checksums, SBOM and
GitHub artifact provenance, but provenance does not make Windows Authenticode
or SmartScreen publisher trust valid.

## Free external route
Apply at https://signpath.org/apply for the Foundation's free OSS service.
Review https://signpath.org/terms and
https://docs.signpath.io/trusted-build-systems/github before submitting.
The MIT repository, public release and documented uninstall are relevant
eligibility evidence. The provider also requires verified reputation, project
ownership, explicit reviewer/approver roles, MFA, provenance and approval for
each release. A new project may not qualify. The provider decides; no approval
is claimed and no application has been submitted.

Proposed application details for the owner to confirm:
- Project: WENS Operator
- Repository: https://github.com/wenslink-os/wens-operator
- Public release: https://github.com/wenslink-os/wens-operator/releases/tag/v1.0.0
- License: MIT
- Maintainer: wenslink-os (confirm account and named reviewer/approver)
- Purpose: explicitly approved local automation tasks, not security exploitation.
- Owned artifacts: WENS Operator application and its installer; upstream
  binaries must not be signed as our own.
- Privacy: user-approved URL/browser requests and locally configured model
  inference; optional external runtimes and dependencies have their own policies.
- MFA and reviewer assignment: owner must verify; never assert without evidence.
- Uninstall: close the app and remove the version directory under
  LOCALAPPDATA/WENSLink/WENS Operator; workspace files remain separate.

After provider approval, configure its trusted GitHub build connector and
artifact policy for owned PE files. Submit unsigned owned application binary
for signing before embedding it in the installer, then submit the resulting
installer for signing, with manual approval. Do not modify a signed file after
signing. Recompute checksums and attest the exact final release artifact. Never
store provider credentials in commits, local scripts or support chats. The
current release workflow does not yet submit signing requests, because provider
configuration and approval are absent. No self-signed certificate will be
represented as public publisher trust.

## Verification
Use the script on a downloaded installer and the checksum manifest. For an
unsigned but attested artifact, explicitly allow unsigned:
```powershell
.\scripts\verify-release.ps1 -Installer "G:\WENS-Operator\Release-v1.1.0\WENS-Operator-Setup-v1.1.0.exe" -ChecksumFile "G:\WENS-Operator\Release-v1.1.0\SHA256SUMS.txt" -AllowUnsigned -VerifyProvenance
```
This checks the matching checksum, Windows Authenticode status (must be unsigned
or valid), and GitHub provenance. For a signed release, do not use AllowUnsigned;
supply the trusted publisher certificate thumbprint independently obtained from
the provider. A valid signature must match that expected thumbprint.
