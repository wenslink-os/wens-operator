# WENS Operator v0.2.4

An independent, MIT-licensed, evidence-first local automation prototype by WENSLink Private Limited. Version 0.2 adds a bounded Windows desktop adapter and optional offline speech preview. It is still a prototype, not a universal desktop agent or proven Jiwa replacement.

## Quick start

Python 3.11+; the core uses only the standard library. No GPU, AI account, or paid API required for supported commands. From the repository root:

```sh
python -m operator_core run "note demo.txt: Hello"
python -m operator_core run "note demo.txt: Hello" --apply
python -m operator_core run "check demo.txt" --apply
python -m operator_core history
python -m operator_core gui
```

Tkinter must be available to launch the optional desktop UI. Windows Python commonly includes it; on Linux the OS may package it separately. Run commands without `--apply` to preview. The default storage directory is `~/.wens-operator`, with note files under `files/`. Choose a separate root via `--root PATH` before the subcommand. Concurrent mutating operations on one root are rejected by an OS-backed workspace lock.

## Supported commands

- `note name.txt: text`, `check name.txt`, `list files`
- `টোকা name.txt: লিখনী`, `পৰীক্ষা name.txt`, `ফাইল দেখুৱাওক`
- `open https://example.com`, `open editor`, `open calculator` (native dispatch, not proof of completion)
- A strict JSON array with up to 20 allowlisted actions. Example: `[{"action":"write_note","name":"hello.txt","text":"Hello"},{"action":"check_file","name":"hello.txt"}]`.
- `rollback RUN_ID --apply`: remove files created in that run only when all still match the verified digests; refuses modified files. Not a general undo system.

## Optional local model

An existing local OpenAI-compatible inference server (for example llama.cpp) can turn natural language into proposals: `python -m operator_core run "show my workspace" --local-port 8080 --model local`. It is never contacted for recognized deterministic commands. The endpoint is fixed to loopback, proxies and redirects are disabled, model responses are validated against the action allowlist, and model-generated plans cannot execute directly. Review the returned JSON and submit it separately with `--apply`. No model is bundled, no cloud API is configured. Model integration is mock-tested only; live server testing is outstanding.

## Evidence and behavior

Each applied action records a SHA-256 chained receipt. File creation is exclusive (no overwrite); verified file actions read back the content or compute its digest. Browser/application actions report `dispatched`, not `verified`. Failed steps stop a workflow; earlier steps may already have succeeded. Receipt hashes detect casual changes but are not signed or externally anchored, so an attacker with write access can rewrite the chain. Receipts omit note text but can contain filenames.

See [security](SECURITY.md) and [research and roadmap](docs/RESEARCH.md). No upstream Jiwa code or assets are included; inspiration is acknowledged.

## Test

```sh
python -m unittest discover -s tests -v
```

CI defines Windows, macOS and Linux test matrices. The v0.2 suite passed locally on Linux, including a real Tesseract OCR test. The updated GitHub CI has not yet run. Windows desktop interaction, microphone recognition, and Tk UI still require physical-machine validation.


## Windows setup (source installation)

Install Python 3.11 or 3.12 (recommended). From the repository directory:

```powershell
powershell -NoProfile -File .\scripts\install-windows.ps1
.\.venv\Scripts\python.exe -m operator_core --version
powershell -NoProfile -File .\scripts\start-windows.ps1
```

For optional OCR and desktop input, run the installer with `-Desktop`. Install a trusted local Tesseract distribution and the language data you need; configure `--tesseract` with its executable path if not in PATH. Speech support uses `-Voice` and an independently downloaded, extracted Vosk model. No models or Tesseract binaries are bundled; installing optional Python packages requires internet or a local package cache. The included installer is a PowerShell source installer, **not a compiled or signed EXE**.

## Windows foreground-window OCR and input

Use a non-sensitive test document in Notepad. Replace the exact title only if your actual title differs. The delay lets you switch focus from PowerShell to the target window.

```powershell
.\.venv\Scripts\python.exe -m operator_core desktop inspect --window "Untitled - Notepad" --delay 5
.\.venv\Scripts\python.exe -m operator_core desktop type "Hello Operator" --window "Untitled - Notepad" --expect "Hello Operator" --delay 5
.\.venv\Scripts\python.exe -m operator_core desktop type "Hello Operator" --window "Untitled - Notepad" --expect "Hello Operator" --delay 5 --apply
```

For a click, use `desktop click "exact visible label"` with the same window and delay options. Inspect and preview before applying. Input is restricted to Notepad and Calculator executables, or a System32 ApplicationFrameHost window with exactly one visible non-host process whose Windows package family is Microsoft.WindowsCalculator_8wekyb3d8bbwe; observation can inspect other explicitly chosen foreground windows. The application must be fully visible on the primary display. Typing is deliberately restricted to 120 printable ASCII characters and the current focused control. OCR labels may be missed or misread. The operator rejects duplicate labels and changed window identity; after typing has begun only a Notepad unsaved-document marker can change in the title, while the handle, PID, executable and bounds must remain identical. It refreshes a moved target once, and never retries a dispatched input. Move the mouse to a primary-screen corner to invoke PyAutoGUI's failsafe. No general mouse/keyboard access is available from the local model planner.

`verified` for a desktop action means a newly visible expected OCR label was observed, not proof of a broader real-world outcome. Without an expectation the result is `dispatched`; if an action may have partly executed or the expected label cannot be observed, the result is `uncertain`. Do not auto-retry. Review the target window. Only screen hashes and hashed target/expectation are written to receipts; the inspect command prints recognized words locally. Screen images stay in memory and are not sent to a cloud service.

## Offline speech preview

Obtain a compatible local model from the [Vosk model catalog](https://alphacephei.com/vosk/models). Prefer a small model for low-RAM computers. Supply the actual extracted folder:

```powershell
.\.venv\Scripts\python.exe -m operator_core voice --model-dir "G:\Models\vosk-model-small-en-us-0.15" --seconds 5
```

For prerecorded audio, add `--wav path-to-16k-mono-16bit.wav` instead of microphone recording. Wait for the explicit recording prompt before speaking. The result includes peak, RMS, and recorded duration for diagnosis, without storing audio. Use `--device INDEX` to choose a microphone (list devices with `python -m sounddevice`). The transcript is parsed into a preview only; it never triggers input. The microphone is explicitly activated for at most 15 seconds. Assamese speech recognition depends on a compatible model and is not validated. Assamese text commands remain supported. Live speech recognition has not been tested here.

The advanced desktop and voice interfaces are currently CLI-based. The existing GUI covers the deterministic core.

### Hybrid Calculator detection

For numeric Calculator clicks, the optional Windows UI Automation adapter uses exact Calculator digit AutomationIds owned by the verified process. This avoids confusing displayed numbers with buttons. It refuses an unavailable or ambiguous button instead of clicking an OCR digit. The optional CalculatorResults accessibility name can verify a new numeric display. Install the updated desktop requirements before testing; UIA remains limited to Calculator digits and is not a general desktop accessibility engine.
