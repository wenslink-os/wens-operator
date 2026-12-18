# Changelog

## 0.2.0
- Added optional Windows foreground-window OCR, exact labels, confidence filtering, duplicate-label rejection, guard checks and bounded re-observation.
- Added a distinct uncertain result and new visible-label evidence; no dispatched input is automatically replayed.
- Added optional offline Vosk microphone/WAV speech preview, without autonomous execution.
- Added non-blocking OS-backed workspace locking, Windows source setup scripts, and version CLI.
- Expanded the automated suite to 42 tests, including real synthetic-image Tesseract OCR and cross-process locking. The Windows input backend and microphone are not physically validated.
- Added CI jobs for real OCR and Windows source setup. The revised CI has not yet been run on GitHub.
