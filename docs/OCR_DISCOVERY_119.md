# v1.1.9 shared Tesseract discovery

The v1.1.8 Windows source installation succeeded with the reviewed Python
3.14.11 / OpenSSL 3.5.10 runtime. On the user's PC, the Calculator workflow
initially failed before input because Tesseract was installed under
C:\Program Files\Tesseract-OCR but was absent from PATH. Adding the folder
to the current session's PATH produced a verified 8*9=72 and valid receipt
chain. The frozen launcher had a PATH adjustment; the source launcher did not.

## Changes

- Use one shared local Tesseract resolver in the core, regardless of how the
  dashboard/CLI was launched. The frozen launcher no longer changes PATH.
- Windows default discovery checks ProgramW6432, ProgramFiles and
  ProgramFiles(x86) for Tesseract-OCR/tesseract.exe, then explicit absolute
  PATH directories for that exact filename. Skip implicit/relative/current
  directories and shell scripts; do not follow a redirected executable to
  another directory during automatic discovery.
- Explicit Windows overrides must be absolute .exe paths and are not silently
  replaced with another executable if invalid. The subprocess uses the
  resolved absolute path, original fixed arguments, validated language,
  shell=False, executable directory and original timeout.
- Doctor reports availability and discovery source without executing Tesseract.
  No global environment mutation or downloading/installing the OCR engine.
  It is still the user's responsibility to install and trust Tesseract, its
  language data and its dependencies. Detection is not provenance or an audit.

## Windows acceptance test

From a fresh verified source installation, in a new PowerShell session with
no temporary Tesseract PATH addition, remove that folder from the session
PATH if it is already present, not the system or persistent user PATH. Then:

    .\.venv-secure\Scripts\python.exe -m operator_core doctor

Expected: tesseract_available=true, tesseract_discovery=standard_install,
tesseract_on_path=false. Start the dashboard via start-source-windows.ps1,
preview and approve calculate eight times nine, focus Calculator and verify
display 72, status verified, and valid receipt chain. Repeat Notepad or
another supported workflow if desired. No user files are overwritten.

The source-only installer, hash-pinned wheels, Python/OpenSSL baseline,
external native audit and draft-only tagged workflow are unchanged. No
self-contained Windows EXE, Authenticode signature, independent security
review or complete third-party native vulnerability clearance is claimed.
