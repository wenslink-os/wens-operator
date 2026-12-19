# Third-party distribution review and draft gate
Date: 2026-12-19. Engineering review, not legal opinion.

- WENS Operator source is MIT. Original third-party copyrights and licenses
  remain in effect. Pillow is MIT-CMU; its upstream copyright/permission
  text must be included when redistributed.
- PyAutoGUI previously installed MouseInfo, whose upstream metadata declares
  GPLv3+. Distribution obligations for a combined application require
  review. This release removes the PyAutoGUI dependency entirely and uses
  a new, original Win32 input implementation. A clean release environment is
  required; the build refuses legacy PyAutoGUI/MouseInfo and excludes both
  from PyInstaller. This does not establish that prior installers complied
  with every applicable license. Existing published artifacts need separate
  review before promoting them. Native Win32 input requires Windows retest.
- PyInstaller has a bootloader exception allowing a bundled application to
  use its own license, subject to dependency terms. It is still not evidence
  of license compatibility of every bundled dependency.

## Build output
The build collects actual notices from installed distribution records,
preserves the original files, checks Pillow's copyright and permission
notice, inventories distribution metadata, checks the local CPython/Tcl/Tk
license locations and hashes the native files in the application directory.
The resulting ThirdPartyNotices directory is included in the installed app
and THIRD-PARTY-NOTICES.zip is uploaded as a checksum-protected release asset.
It includes build-only distributions too; a license classifier is not a
substitute for full license text. Files not located are flagged explicitly.

The workflow creates only a draft. Prior to public distribution, review
inventory.json and the corresponding native files, verify the notices for
all bundled packages/native components, including the native libraries
embedded in Pillow wheels, CPython, Tcl/Tk and Windows system runtime files,
and obtain any missing licenses and source disclosure materials. The
collector does not prove completeness or legal compliance. Do not approve
a draft with unresolved license requirements. The build-environment
CycloneDX SBOM is not a complete binary SBOM.

## Actual validation
Linux unit tests: 182 passed, including five Win32 mock/ABI tests.
Unfiltered Bandit: 10 reviewed low-severity findings, no unreviewed findings.
Notice collector tested with a fixture executable and installed Pillow
13.0.0, copied original upstream license, created and checked ZIP;
missing licenses were explicitly reported. No final Windows payload
or installer tested in this environment.

References:
https://github.com/python-pillow/Pillow/blob/main/LICENSE
https://pypi.org/project/MouseInfo/
https://pyinstaller.org/en/stable/license.html
https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput
https://signpath.org/terms
