# Changelog

## Unreleased (planned 1.2.0)
- Narrow English planning and local-model read-intent validation.
- Reduce guarded file I/O, receipt verification and Calculator observation overhead.
- Record repeated Windows benchmark evidence and its measurement boundaries.
- Retain the published version number and native, independent audit and signing gates. See [candidate review](RELEASE_CANDIDATE_120.md).

## 1.1.11
- Recognize full-sentence English app and read-only inventory requests, including polite forms and punctuation, without contacting a model.
- Share the bounded grammar across Workflow, Draft and CLI; do not add app targets or rewrite user payloads.
- Add frozen benchmark regressions and separate developer-authored holdout cases.

## 1.1.10
- Limit the optional isolated browser to one exact approved HTTPS document GET. Never follow redirects, load subresources, or retry denied requests.
- Add unit regressions and a local HTTPS Chromium network smoke gate.

## 1.1.9
- Resolve standard local Windows Tesseract installation without editing PATH; use the shared resolver in Dashboard and CLI.
- Prefer the standard installation over PATH, ignore implicit current directory and shell scripts, and reject missing explicit overrides without fallback.
- Report read-only Tesseract discovery in doctor; keep source-only Windows delivery and native security gates.

## 1.1.8
- Replace public frozen release candidate with source-only Windows setup ZIP; exclude all bundled native binaries.
- Pin Windows x64 CPython 3.14 wheel hashes, enforce runtime security baseline and validate source setup.
- Add external native SBOM, NVD CPE audit and fail-closed tagged source release gate; maintain draft status.
- Restrict frozen EXE builder to internal QA while redistribution and native security reviews remain open.

## 1.1.7
- Collect text notices only; preserve original bytes and component source paths.
- Map app and installer native files to local source hashes, PE metadata and version-bound upstream references; retain unresolved rights and component review flags.
- Verify embedded app notice and native hashes against the installer payload. Public release remains subject to manual review.

## 1.1.6
- Pin build and scanner pip bootstrap to a verified wheel digest; fail if the installed version differs.
- Audit resolved Windows build dependencies in normal CI before uploading its installer artifact, in addition to the tagged-release audit.
- Preserve complete dependency audit and SBOM evidence on failure; no vulnerability ignore rules or release bypass.

## 1.1.5
- Read foreground thread keyboard focus directly, and separate menu, capture, active window and missing focus errors.
- Add a positive, read-only modern Notepad editor UI Automation fallback bound to process, ancestry and runtime ID.
- Preserve exact screenshot/OCR confirmation, per-character identity checks, and no post-dispatch retry.

## 1.1.4
- Address the reported stable second Notepad frame by allowing one narrowly scoped caret-like rebaseline with identical OCR words/boxes, unchanged focus, and two fresh exact confirmations.
- Record original and confirmed screenshot hashes and whether a re-review occurred; no raw PNG is persisted and no input is retried.

## 1.1.3
- Native typing now verifies the keyboard focus HWND/thread/process and rejects active menus or capture.
- Rapid, bounded exact-PNG hash confirmation tolerates a returning blink phase without masking pixels or accepting different content.
- Check window and focus before each character; preserve uncertain/no-retry behavior on partial input.

## 1.1.2
- Remove PyAutoGUI/MouseInfo from desktop dependencies and build; use native guarded Win32 input.
- Include actual third-party notices, a Python build-environment inventory and frozen native-file hashes in the installer payload and as a release sidecar.
- Keep releases in draft until manual license and signing review.

## 1.1.1
- Pin Pillow 13.0.0 to address the reported 42 advisories in Pillow 12.3.0.
- Preserve the unfiltered Bandit report and require a source-bound, documented review for every finding; reject new or changed findings on main and tagged releases.
- Report failed post-input desktop observations as uncertain without input retry, resolve OCR executable paths and reject Windows script dispatch.

## 1.1.0
- Harden Windows application resolution, external runtime environment and browser final URL evidence.
- Pin GitHub action versions, separate release write privileges, add audit gate, Python dependency SBOM and build provenance.
- Add consistent PE metadata, release verification script, signing readiness policy and reference benchmark.
- Independent audit, Windows target validation, live CI audit and trusted Authenticode signing remain open.

## 1.0.0
- Add explicitly owned authenticated loopback model server lifecycle and CPU/low-RAM/GPU-requested profiles.
- Add fixed Windows Character Map, System Information and Task Manager launches.
- Add dependency inspection and receipt-based read-only recovery previews.
- Add planning-only benchmark and tag-triggered draft release build with checksum.
- Windows managed server, actual GPU offload and public release require target validation.

## 0.9.1
- Accept one validated bare local-model command when a JSON array is not returned.
- Preserve strict action validation, explicit approval and rejection of unfinished responses.

## 0.9.0
- Add exact receipt-bound task memory, explicit remember/forget and preview-only recall.
- Add deterministic sequences, effect labels and file dependency preflight warnings.
- Add local model fallback without sending memory or history, and receipt-based recovery diagnosis without automatic retry.
- Add dashboard Tools controls and CLI commands.

## 0.8.1
- English-first Global Edition presentation and documentation.
- Isolate optional legacy Assamese aliases from the English command parser; preserve Unicode content and previous workflows.
- Retain v0.8.0 semantic discovery and verified native Calculator functionality.

## 0.8.0
- Add current-user Start menu app discovery with bounded output and receipt digest.
- Add foreground UI Automation control inventory and exact enabled-selector verification.
- Add native Calculator InvokePattern workflow with authenticated identity and display verification; no OCR or pointer dispatch.
- Other application semantic inputs remain read-only in this release.

## 0.7.1
- Fix Windows Paint launch using the fixed Store AppID when the legacy executable is absent.
- Preflight the Explorer executable and workspace directory; report launch-specific diagnostics.
- Generate a distinct versioned setup executable per build and update CI artifact paths.
- Retain dispatch-only evidence and do not automatically retry.

## 0.7.0
- Add explicit receipt-bound workflow recordings and preview-first replay.
- Add persistent one-shot read-only scheduling, manual due-job execution and opt-in CLI watcher.
- Add resource snapshots, a low-memory local draft guard, receipt outcome counts and conservative recovery guidance.
- Add allowlisted Windows Paint and workspace Explorer dispatch.
- New Windows app launches, GUI and frozen installer require Windows validation.

## 0.6.0
- Add deterministic natural-language drafts and opt-in bounded loopback model proposals.
- Add read-only visible-app inventory, Calculator identity verification, workspace filename/text search and multi-field temporary browser checks.
- Add automatic receipt-chain and file-hash checks, persistent run summaries and dashboard audit.
- Windows GUI/browser/installer and real local model integration require physical-machine or CI validation.

## 0.5.1
- Fix queued Tk modification events invalidating the unchanged startup preview. Preserve invalidation on actual edits.
- Frozen self-test checks startup preview and edit invalidation, writes a diagnostic report and exits without an error dialog. Build waits at most 90 seconds for the smoke test.

## 0.5.0
- Authenticate a single Calculator window, recover its position before input, request foreground activation and explicitly clear the calculation.
- Add exclusive workspace file copies, saved workflow search and isolated temporary text-field filling without submission.
- Add optional CPU-based local Assamese speech preview with multilingual Whisper.
- Add Windows PyInstaller build and per-user setup source with CI artifact job.
- Real Windows focus recovery, Assamese speech and installer binary need Windows validation.

## 0.4.0
- Add a threaded Tk dashboard with explicit preview, approval, per-step progress, saved workflows and cooperative stop.
- Add an English voice preview to the dashboard and English/Assamese typed workflows to the CLI and GUI.
- Add optional isolated Chromium page text checks, regression tests and Windows smoke jobs.

## 0.3.0
- Add deterministic English and Assamese arithmetic previews and bounded Windows Calculator click sequences.
- Check the native display with optional OCR corroboration and record step outcomes. Stop on ambiguity or a changed window.
- Add opt-in English Vosk command grammar and preview-only arithmetic plans.
- Windows multi-step interaction and voice recognition accuracy require local validation.

## 0.2.4
- Add optional Windows UI Automation for authenticated Calculator digit buttons with exact AutomationId, process, visible/enabled and client bounds checks.
- Verify numeric Calculator output against its native display element, never an OCR keypad digit.
- Preserve bounded re-observation and OCR for non-numeric targets. Real Windows UIA retest required.

## 0.2.3
- Identify Microsoft Calculator hosted in the trusted System32 ApplicationFrameHost by its visible child process and Windows package family.
- Reject unknown or ambiguous hosted applications; preserve PID and package identity in foreground checks.
- Physical Notepad typing plus OCR verification passed on Windows in v0.2.2. Hosted Calculator input still requires physical retest.

## 0.2.2
- Permit only Notepad unsaved-document marker transitions after typing begins, retaining exact identity/focus checks.
- Allow the same limited transition for OCR postconditions after typing.
- Record safe error reasons when desktop input is uncertain. This addresses a physical Windows test that typed only one character; physical retest is required.

## 0.2.1
- Fixed OCR TSV parsing so literal quote characters cannot merge subsequent rows.
- Added explicit microphone recording prompt, PCM peak/RMS/duration diagnostics, and optional input device selection.
- Windows foreground screen capture and OCR were observed on a user PC. Voice recognition and input dispatch still require hardware validation.

## 0.2.0
- Added optional Windows foreground-window OCR, exact labels, confidence filtering, duplicate-label rejection, guard checks and bounded re-observation.
- Added a distinct uncertain result and new visible-label evidence; no dispatched input is automatically replayed.
- Added optional offline Vosk microphone/WAV speech preview, without autonomous execution.
- Added non-blocking OS-backed workspace locking, Windows source setup scripts, and version CLI.
- Expanded the automated suite to 42 tests, including real synthetic-image Tesseract OCR and cross-process locking. The Windows input backend and microphone are not physically validated.
- Added CI jobs for real OCR and Windows source setup. The revised CI has not yet been run on GitHub.
