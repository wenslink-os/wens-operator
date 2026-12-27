# WENS Operator v1.1.11

An independent, MIT-licensed, evidence-first local automation project by WENSLink Private Limited. WENS Operator supports approved workflows, native Windows Calculator automation, application discovery, file search, local AI previews and receipt-based auditing. Its default interface, command examples and documentation are in English. It is an evolving prototype, not a universal desktop agent.

## Why choose WENS Operator?

**Your computer. Your control. Verifiable results.**

Choose WENS when you want bounded, repeatable Windows workflows rather than
a general-purpose agent that can attempt arbitrary machine operations.

- **No mandatory AI subscription**: supported deterministic commands work
  without a model, GPU or paid AI API. Optional inference uses your own local
  server, with its own hardware and model-license requirements.
- **Review before action**: editable plans, explicit approval, allowlisted
  operations and cancellation checkpoints keep the user in charge.
- **Evidence, not just a success message**: supported file and Calculator
  actions check resulting state; an app launch remains dispatch-only.
  Hash-chained receipts help review outcomes but are neither signatures
  nor protection from a privileged local writer.
- **Repeatable work**: receipt-bound recordings, approval-based replay,
  task memory and opt-in one-shot read-only scheduling.
- **Open to inspection**: MIT community source, source-only Windows delivery,
  SHA-256 checksums, build provenance and scoped dependency reports.
  Windows setup requires external runtimes; independent audit and trusted
  executable signing remain outstanding.

WENS is not a replacement for all general computer-use agents or mature RPA
platforms. It intentionally supports fewer actions. Other products also offer
local models, approvals or audit trails; this combination is our design
priority, not an exclusive feature claim.

See [measured comparisons and remaining release gates](docs/COMPETITOR_BENCHMARK_1111.md).

### Development benchmark (planned v1.2.0, not released)

Three supervised Windows desktop rounds: WENS and a Robot Framework 7.5.1
custom UIA adapter each verified 12/12 fixed tasks. WENS median sampled
Python working set was 75.80 MiB versus 80.77 MiB; median wall time was
3.93 s versus 2.06 s. Robot was faster. Wall time includes focus delay;
resource measurements exclude OCR children and desktop applications.
See the [development evidence and open gates](docs/RELEASE_CANDIDATE_120.md).
No stable v1.2.0 release is authorized by these results.

## Quick start

Public Windows installation: use the [source installer](docs/NATIVE_SECURITY_118.md), requiring independently installed standard Windows x64 Python 3.14.11 or later 3.14 patch. It rejects every other Python version. Frozen EXE distribution is on hold.

To run the core from the repository root without an installer, use Python 3.11 or later; it needs only the standard library. CI tests Python 3.11, 3.12 and 3.13 on Windows, macOS and Linux, and 3.14.11 on Windows. No GPU, AI account, or paid API required for supported commands. Example commands:

```sh
python -m operator_core run "note demo.txt: Hello"
python -m operator_core run "note demo.txt: Hello" --apply
python -m operator_core run "check demo.txt" --apply
python -m operator_core history
python -m operator_core gui
```

Tkinter must be available to launch the optional desktop UI. Windows Python commonly includes it; on Linux the OS may package it separately. Run commands without `--apply` to preview. The default storage directory is `~/.wens-operator`, with note files under `files/`. Choose a separate root via `--root PATH` before the subcommand. Concurrent mutating operations on one root are rejected by an OS-backed workspace lock.

## Workflow dashboard

Launch with `python -m operator_core gui`. Enter one command per line and select **Preview**. Review the exact actions and destinations, then select **Approve & run**. Any editor change invalidates the preview. The activity pane shows progress, Calculator countdown, step outcomes and the last 50 receipts. The editor initially contains a harmless file listing.

For a first Windows test use the following three lines. Open Standard Calculator only once. The workflow attempts to authenticate, reposition and focus it, then presses C to clear its current expression. Keep Calculator focused during execution. If Windows denies activation, click its window before the countdown ends. An app launch reports dispatched even when the calculation itself is verified. Use Tesseract on PATH.

```text
open calculator
calculate seven plus five
list files
```

The CLI accepts one quoted command per argument. Add `--apply` only after reviewing the preview.

```sh
python -m operator_core flow "open editor" "open https://example.org/" "list files"
python -m operator_core flow "note demo.txt: Hello" "check demo.txt" --apply
```

- Workflows accept up to 20 actions. The whole plan is parsed before execution. A failed or uncertain step stops the rest. A successful app or default-browser launch only confirms dispatch. A workflow containing a dispatch reports dispatched unless stopped or an error occurs.
- **Stop** or Esc while the dashboard has focus requests cancellation between operations and before Calculator clicks. Move the pointer to a primary-screen corner for PyAutoGUI failsafe when Calculator is focused. Pending actions stop at checkpoints. An OS action already sent, OCR, loading a model or a browser request can finish. Stop does not undo earlier actions or close other apps. Review receipts before any rerun.
- **Save as** deliberately saves editor text in plain text under the workspace as `flow-NAME.txt`. Use simple ASCII names. Existing names are never overwritten. Do not save credentials or sensitive text. Loading a saved flow previews it and requires fresh approval. Removing its file when idle deletes the saved workflow.
- **Offline voice** uses the extracted English Vosk model folder and optional microphone index. Choose **Listen 5s**, wait for the prompt and say "seven plus five" or "list files". A recognized command replaces the editor after confirmation and needs approval. No audio is saved by the dashboard. Optional language extensions are described in [Language support](docs/LANGUAGE_SUPPORT.md). Microphone quality and recognition vary.
- Browser verification is optional. Install with `python -m pip install -r requirements-browser.txt` then `python -m playwright install chromium --only-shell`. Try `verify page https://example.org/ Example Domain`. This uses a fresh headless Chromium page with scripts disabled, reads body text and checks a case-insensitive phrase. Only use trusted public pages. The isolated browser allows one exact approved HTTPS document GET and refuses redirects and further requests. The separate default-browser launch does not enforce these restrictions. The browser does not share your signed-in session. Dynamic sites may fail. This is a text check, not verification of a transaction. The separate `open https://...` action uses your default browser.
- Optional local checks on a graphical desktop: `python -m unittest discover -s tests -p smoke_dashboard.py -v` and `python -m unittest discover -s tests -p smoke_browser.py -v`. The browser test uses an intercepted fixture. These checks are separate from the default unit tests.

## Version 0.6 workflow planning and verification

Use **Draft** in the dashboard to convert supported natural-language aliases into an editable workflow. For example, enter `open the calculator and calculate eight times nine`, click Draft, review the two proposed actions, then approve. An unsupported request can optionally be passed to a trusted local model server. Only the user-entered request and bounded command instructions are sent. No receipt history or file contents are attached. Model output is validated and never executes from Draft.

```powershell
.\.venv\Scripts\python.exe -m operator_core draft "show my files"
.\.venv\Scripts\python.exe -m operator_core draft "open the calculator and calculate eight times nine"
.\.venv\Scripts\python.exe -m operator_core draft "your task description" --local-port 8080 --model local
```

The optional model uses the OpenAI-compatible chat-completions endpoint of your own server on `127.0.0.1`. A CPU-capable llama.cpp server with a small, instruction-tuned GGUF model is one option. Select a model and license appropriate to your use. WENS does not download models or launch servers. A small quantized model may reduce memory requirements, but RAM, speed and accuracy have not been benchmarked. The deterministic rules need no model. See [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/tree/master/tools/server). Do not enter secrets into drafts.

Additional commands:

| Command | Behavior |
|---|---|
| `list apps` | Read-only Windows visible top-level window inventory, executable names only. Other apps are not controllable through this command. |
| `verify app calculator` | Authenticate one visible Calculator without clicking or clearing it. |
| `find files *.txt` | Filename pattern search within the workspace. |
| `search text hello` | Search UTF-8 workspace files for matching text. Return names only. |
| `inspect page https://example.org/` | Read page title and link count in a temporary headless browser. |
| `fill fields https://example.org/ {"Name":"Demo","City":"Demo City"}` | On an authorized static form, preflight all unique fields, fill and verify up to ten text fields, then close the temporary session. No submission. |

Search limits each scan to 1,000 entries, 200 matches and 256 KiB per text file. Truncation and skipped counts are reported. File management remains workspace-only and non-overwriting. The browser uses the same isolated read-only-navigation and no-script restrictions as v0.5. Only explicitly approved HTTPS destinations should be used.

The workflow runner validates the persisted receipt chain and rechecks file hashes after execution. **Audit last run** and CLI audit recheck recorded files without replaying anything. Application dispatch is still reported separately from verification. A previous Calculator receipt does not prove the current display, and the unkeyed receipt chain is not protection against an attacker who can rewrite the entire log.

```powershell
.\.venv\Scripts\python.exe -m operator_core runs --limit 10
.\.venv\Scripts\python.exe -m operator_core audit
```

Runs are grouped from persistent local receipts. Reopening saved workflows or using Draft never authorizes execution. Optional desktop, browser, and voice features still require their respective dependencies. The source-only Windows setup bundle is regenerated per release, and the local AI server is not bundled.

## Version 0.5 additions

- Calculator workflow preparation tries only one visible, non-minimized authenticated Calculator. It may move the window inside the primary screen, focus it and **clear the current calculation**. Review this before approval. A denied focus request requires user focus. No input is sent to an ambiguous window. Once any input is dispatched, no automatic replay occurs. The standalone `task` CLI still uses manual preparation.
- Workspace-only copying: `copy file demo.txt demo-copy.txt`. Maximum 16 MiB. Destination must not exist. User files outside the workspace are not managed.
- Find related saved workflows ranks existing explicitly saved workflow names by overlapping words. Suggestions do not execute automatically.
- Temporary form checks: `fill form https://example.org/ {"label":"Name","value":"Demo"}`. Use an authorized page with a static labeled text field. The exact final URL must match. Scripts are disabled and networking is blocked before filling. The browser verifies the value and closes the temporary session. No submit, login, payment or persistent browser session. Do not enter secrets. The example site above illustrates syntax, not an actual form endpoint.

### Windows source installer (public release path)

Obtain standard Windows x64 CPython 3.14.11 or a later 3.14 security patch from
[python.org](https://www.python.org/downloads/windows/). Verify the source ZIP
checksum and GitHub provenance, extract into a fresh folder, and run:

```powershell
.\scripts\install-source-windows.ps1
.\scripts\start-source-windows.ps1
```

The installer creates a separate local .venv-secure and downloads hash-pinned
desktop wheels directly from PyPI. Tesseract, models and optional voice/browser
dependencies remain external. User workspace and receipts remain under the home
directory. The source installer does not bundle Microsoft or Python DLLs.

The frozen EXE remains internal QA only; do not redistribute it until rights,
native security, independent review and signing are resolved. To build locally:

```powershell
.\scripts\build-windows.ps1 -InternalOnly
```

## Calculator tasks (CLI)

Preview on any platform. To apply on Windows, install desktop dependencies as described below, put Tesseract on PATH, open Standard Calculator on the primary monitor, press C to clear any pending expression and keep Calculator focused until the report appears.

```sh
python -m operator_core task "calculate seven plus five"
python -m operator_core task "7+5" --delay 15 --apply
python -m operator_core history
```

Use two unsigned integers from 0 through 999 with +, -, * or /. Division must terminate within six places. English digit words and plus, minus, times and divided by are supported. Use an English Calculator display and decimal point. Unsupported formats can stop the task.

Before input the runner requires zero and checks all needed controls. Zero alone cannot rule out a pending calculation. Each click requires two matching UIA positions and the original window identity. A moved control can settle before dispatch. For each step the runner checks CalculatorResults and compares recognized numeric OCR tokens within that display when available. Missing OCR tokens permit UIA alone. OCR conflicts stop execution. An unchanged display marks a step dispatched. Only a new expected final display counts as verified. For example 1*5 can return uncertain because the display already read 5 before equals. A verified result does not establish every intermediate operator was accepted. Inspect the display after interruption. Earlier clicks are retained. No automatic replay or undo. Chained receipts include step statuses and hashes. Short expressions may be guessed from their hashes.

With a compatible dynamic-grammar English Vosk model, add `--commands` to the voice example below and say "seven plus five". This narrows the vocabulary and may still mishear speech. Unknown words and silence produce no plan. Speech only previews. Review the expression and issue a separate task command to apply.

## Supported commands

- `note name.txt: text`, `check name.txt`, `list files`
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

This section covers the older developer installer, `install-windows.ps1`, not the public [source installer](#windows-source-installer-public-release-path), which needs Python 3.14.11 or a later 3.14 patch. The developer installer accepts only Python 3.11, 3.12 or 3.13 and rejects 3.14. It tries 3.12 first, then 3.11, then 3.13; CI runs it on 3.12. From the repository directory:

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

`verified` for a desktop action means a new expected OCR label or native display value was observed, not proof of a broader real-world outcome. Without an expectation the result is `dispatched`; if an action may have partly executed or the expected label cannot be observed, the result is `uncertain`. Do not auto-retry. Review the target window. Only screen hashes and hashed target/expectation are written to receipts; the inspect command prints recognized words locally. Screen images stay in memory and are not sent to a cloud service.

## Offline speech preview

Obtain a compatible local model from the [Vosk model catalog](https://alphacephei.com/vosk/models). Prefer a small model for low-RAM computers. Supply the actual extracted folder:

```powershell
.\.venv\Scripts\python.exe -m operator_core voice --model-dir "G:\Models\vosk-model-small-en-us-0.15" --seconds 5
```

For prerecorded audio, add `--wav path-to-16k-mono-16bit.wav` instead of microphone recording. Wait for the explicit recording prompt before speaking. The result includes peak, RMS, and recorded duration for diagnosis, without storing audio. Use `--device INDEX` to choose a microphone (list devices with `python -m sounddevice`). The transcript is parsed into a preview only; it never triggers input. The microphone is explicitly activated for at most 15 seconds. Optional language support is documented separately. Live speech recognition has not been tested here.

The dashboard supports reviewed workflows and offline voice input. Standalone desktop inspect, click and type commands remain CLI-based.

### Hybrid Calculator detection

For numeric Calculator clicks, the optional Windows UI Automation adapter uses exact Calculator digit AutomationIds owned by the verified process. This avoids confusing displayed numbers with buttons. It refuses an unavailable or ambiguous button instead of clicking an OCR digit. The optional CalculatorResults accessibility name can verify a new numeric display. Install the updated desktop requirements before testing; UIA remains limited to Calculator digits and arithmetic controls and is not a general desktop accessibility engine.

## v0.7.0: recordings, schedules and system awareness

The dashboard **Tools** menu provides recording, schedule management, system resources and recorded outcome summaries. All commands below run in the repository using Python 3.11+.

### Workflow recordings

Run a reviewed workflow, then in Tools choose **Record last complete workflow**. The recording binds exact source text and its compiled plan to the originating receipt hashes. **Load a recording** opens a fresh preview; it never applies actions automatically. Only complete verified or dispatched v0.7.0 workflow runs can be recorded. A dispatch receipt is not evidence that an application opened successfully.

CLI example (substitute the actual run ID):
```powershell
.\.venv\Scripts\python.exe -m operator_core flow "list files" --apply
.\.venv\Scripts\python.exe -m operator_core record inventory "list files" --run RUN_ID --apply
.\.venv\Scripts\python.exe -m operator_core recordings
.\.venv\Scripts\python.exe -m operator_core replay inventory
.\.venv\Scripts\python.exe -m operator_core replay inventory --apply
```
Recording preserves command text, not mouse positions, keystrokes or screen recordings. It can contain user-entered data in plain text; do not record secrets. Replay may fail when a destination file already exists; no automatic overwrite or retry occurs.

### One-shot read-only schedules

Preview the workflow before scheduling it using Tools. The scheduler accepts only `list files`, `find files`, `search text` and `list apps`. Use a unique job name and a timestamp with a timezone offset. The dashboard can run one due job on demand; to run due jobs automatically, keep a CLI watcher running. No background service or startup task is installed.

```powershell
$at = (Get-Date).AddMinutes(1).ToString("yyyy-MM-ddTHH:mm:sszzz")
.\.venv\Scripts\python.exe -m operator_core schedule add inventory "list files" --at $at
.\.venv\Scripts\python.exe -m operator_core schedule add inventory "list files" --at $at --apply
.\.venv\Scripts\python.exe -m operator_core schedule watch --interval 5
```

Press Ctrl+C to stop the watcher. Use `schedule list`, `schedule tick` or `schedule cancel inventory --apply` separately. Due jobs are claimed before execution and are never automatically retried; an interrupted `running` job needs manual review. A pending job executes on the next watcher start if overdue. The schedule is local to the workspace, and running jobs cannot be cancelled with the pending-job cancellation command. Job names cannot be reused.

### Resource and outcome observations

```powershell
.\.venv\Scripts\python.exe -m operator_core resources
.\.venv\Scripts\python.exe -m operator_core outcomes --limit 20
```

Resource snapshots report logical CPUs, system RAM when supported, and workspace disk space. Optional loopback AI drafts are refused if known available system RAM falls below 512 MiB; this is a conservative guard, not a model-fit guarantee. No model is downloaded or started automatically. Unknown RAM is reported explicitly. The outcome view counts recorded verified, dispatched and other step statuses, not a benchmark or current-state guarantee. Use the existing `audit` command to recheck file hashes.

Windows-only `open paint` and `open workspace` dispatch allowlisted apps without arbitrary shell commands; opening the workspace directs Explorer to its files folder. Failures include review guidance, never automatic input retries. No new UI manipulation of Paint or Explorer is claimed. Record/schedule metadata depends on local workspace access controls; hashes are integrity checks, not signatures against a malicious local account. Physical Windows GUI, installer and new app launch validation remain required.

## v0.7.1 Windows launch and packaging hotfix

Paint dispatch uses the legacy executable if present, otherwise the fixed Microsoft Paint AppID through the system Explorer. Workspace dispatch uses the system Explorer and checks the workspace directory first. A successful dispatch receipt records the launch method, not confirmation of the app's visible window. Missing executables and access-denied errors produce specific diagnostics. No shell execution, arbitrary AppIDs or automatic retries are introduced. Windows Store Paint must already be installed. Windows physical launch testing is still required.

The installer builder uses a versioned unique filename for each build to avoid overwriting a running or locked older installer. CI uploads its matching versioned executable. Previous installers and installations are not removed.

## v0.8.0: native UI discovery and Calculator

Windows-only commands for the dashboard and CLI:

- `list installed apps`: read the current user's Start menu name and AppID catalog using a fixed, noninteractive Windows query, limited to 500 entries. It is not a complete software inventory. Only catalog count and digest are persisted; names and IDs appear in live local output.
- `inspect ui "Calculator"`: focus the exact named window before the countdown ends, entirely on the primary screen. Enumerate up to 300 UI Automation nodes, to depth 12; show visible process-owned control types, IDs and enabled state. Control values, labels and document text are not queried. IDs can nonetheless contain sensitive provider data; do not share logs without review.
- `verify ui {"window":"Calculator","id":"num7Button","type":"Button"}`: verify the presence of one exact enabled control; fail closed if the inspected tree is truncated. No click or modification.
- `semantic calculate 8*9`: explicitly clears one authenticated Calculator, then resolves native button IDs and invokes them directly with UI Automation. Recheck foreground identity and native display before and after actions. No OCR or mouse click is used for this new route. Identical displays are not considered proof of an action; an unchanged final result is uncertain. No automatic retries after input.

Example approved workflow:
```text
list installed apps
open calculator
semantic calculate 8*9
list files
```

Existing OCR Calculator workflow, Notepad OCR input, approval and receipt formats remain supported. Native input in this release is limited to the authenticated Calculator; discovery and verification of other apps are read-only. UI Automation availability depends on the application provider and desktop session. Node and polling bounds are not a guaranteed timeout for a hung native provider. The current-user catalog is never used to launch arbitrary applications. No additional model, GPU or cloud service is required. All new native functionality needs physical Windows validation.

## v0.8.1: Global Edition

English is the default interface and documentation language. Optional legacy command aliases and speech extensions are isolated from the English parser; see [Language support](docs/LANGUAGE_SUPPORT.md). Unicode document contents, existing workflows and workspace receipts are preserved. This is a presentation and compatibility release, not a claim of full multilingual UI automation or verified compatibility with every operating system.

## v0.9.0: Reasoning and explicit task memory

The **Draft** button and `plan` CLI use deterministic commands first, followed by
bounded explicit sequences (for example, `open calculator then calculate 8*9 then list files`),
an exact remembered alias and finally an explicitly configured local model. The
planner lists each action's effect, flags known file conflicts and returns a plan
hash. A preview is not an execution permission, and preflight observations may become
stale.

Use a completed receipt-bound recording to remember a personal task phrase:

```powershell
python -m operator_core flow "list files" --apply
python -m operator_core recordings
python -m operator_core memory remember "daily inventory" test01 --apply
python -m operator_core plan "daily inventory"
python -m operator_core memory list
python -m operator_core memory forget "daily inventory" --apply
python -m operator_core diagnose
```

The example assumes a recording named `test01` already exists. Create one using
the recording instructions above or the Tools menu. Memory aliases match exactly
after trimming surrounding whitespace; alias hashes and recording bindings persist
locally, not the raw request. A hash is not encryption and common phrases can be
guessed. Never store secrets in requests or recordings. Forgetting an alias does
not delete its recording or receipts. Memory cannot shadow a recognized rule and
does not send receipts or recordings to a model. Workflows still need fresh approval.

For free, optional local inference, use a separately installed, trusted,
OpenAI-compatible loopback model server:

```powershell
python -m operator_core plan "show me an inventory of my workspace" --local-port 8080 --model local
```

Use the model name and port configured by that server. No model is bundled and no
paid key or remote API is required. Rules and memory work without a model.
The Tools menu also exposes task memory management and diagnosis of the last
recorded run. Diagnosis reports receipt statuses and conservative recovery
guidance; it cannot infer missing receipts, prove current desktop state or
automatically retry an action.

The receipt chain and memory checksums detect inconsistencies, but they are not
signatures and cannot protect against an attacker who can rewrite the entire
local store. Windows GUI and installer checks are required on the target machine.

## v0.9.1: Small local model response compatibility

Prefer JSON command arrays. If a local model instead returns exactly one bare,
supported command (as observed with a Qwen 1.5B model), validate it with the same
workflow compiler and display it as a preview requiring approval. Unstructured
multi-line output, malformed JSON, unsupported commands and incomplete replies
are rejected. The response format is reported in the preview.

## v1.0.0: Managed local AI and release readiness

The Tools menu provides **Start managed Local AI** and **Stop managed Local AI**.
Select a trusted, separately installed llama.cpp server executable and a local
GGUF file. No executable or model is bundled, downloaded or started without the
user's selection and confirmation. The dashboard starts a child process on an
available loopback port with a random ephemeral bearer key, checks readiness and
rejects a server that accepts unauthenticated inference. The key stays out of
saved workflow data and receipts. After startup, Draft can use the owned server
without asking again for a port. The existing manual-server option remains
available. Normal dashboard closure stops the owned process; a crash or forced
termination may require manually stopping the orphaned server. No external
listener is adopted or terminated.

| Profile | Context | Threads | GPU layers |
|---|---:|---:|---:|
| low-ram | 1024 | 4 | 0 |
| cpu | 2048 | 6 | 0 |
| gpu | 2048 | 4 | 99 requested |

These are conservative presets, not measured hardware optimization. GPU mode
requires a compatible llama.cpp GPU build and driver; actual GPU placement and
speed must be verified separately. The memory check requires free RAM of at
least the GGUF file size plus 768 MiB when the OS reports available memory; it
is not a guarantee against allocation failures. Low-RAM mode may not fit long
prompts. Managed server startup has a 120-second time limit.

Additional Windows-only fixed app launch commands:

```text
open character map
open system information
open task manager
```

These launch the predefined Windows executables only; they are not verified app
opening, and no input automation for these applications is added. Dependency
checks and plan warnings are observations, not permission to dispatch. If the
workflow failed, recovery proposes only a read-only follow-up when supported:

```powershell
python -m operator_core doctor
python -m operator_core recover
python scripts/benchmark.py
```

The recovery preview does not repeat any completed or failed action and must
still be reviewed. The benchmark measures only rule planning and workspace
preflight, not model generation speed or desktop automation.

### Tagged release

After target-machine quality checks and a clean CI run, create a matching tag
(`v1.0.0` for this version). The tag workflow tests the source, builds and
smoke-tests the Windows installer and creates a draft GitHub Release with the
installer and its SHA-256 checksum. Review the draft before public publication.
The installer remains unsigned. No auto-update service is provided.


## v1.1.0 security and release evidence

- [Security review](docs/SECURITY_AUDIT_110.md) identifies findings, tests and open gates.
- [Code signing policy](docs/CODE_SIGNING.md) explains unsigned status and external provider requirements.
- [International comparison](docs/COMPETITOR_BENCHMARK_110.md) distinguishes reference measurements from untested competitor results.
- Tagged release builds now require a dependency audit and verify provenance before creating a draft. The Python build dependency SBOM is not a full packaged-binary inventory.
- Windows executable metadata, checksum and Authenticode verification support are prepared; trusted Authenticode signing requires provider approval.

## v1.1.1 security remediation

Desktop builds pin Pillow 13.0.0. The unfiltered Bandit report is retained; the review gate rejects changed or unreviewed findings and changed reviewed source files. See [the security retest](docs/SECURITY_RETEST_111.md) and [review ledger](docs/BANDIT_REVIEW_111.json).

## v1.1.2 third-party notices and native Windows input

Windows pointer and printable ASCII input are implemented using the Win32 APIs behind the existing approval and foreground guards. PyAutoGUI and its MouseInfo dependency are no longer required. Windows runtime validation of the new input adapter is required before publishing.

A draft Windows build includes `ThirdPartyNotices/` alongside the installed executable and an identical notice ZIP as a release sidecar. The package inventory, actual discovered notices and native-file hashes are review evidence, not a legal clearance or a full native SBOM. Consult [Third-Party Review](docs/THIRD_PARTY_REVIEW_112.md) before publication. The signing policy is described in [Code Signing](docs/CODE_SIGNING.md).

## v1.1.3 native typing stability

For approved Windows typing the backend records a focus identity and an OCR-checked screenshot. It requires two consecutive, byte-identical PNG matches to that original screenshot within a bounded confirmation window. A blinking caret can return to the same state without needing another OCR operation per sample. Changed focus, active menus, mismatched pixels and unstable targets cancel before typing. Focus is checked before each character; input is not retried after dispatch. This does not guarantee focus is semantically an editor field or eliminate OS races. The user must focus the intended editor body. See [typing stability tests](docs/NATIVE_TYPING_113.md).

## v1.1.4 Notepad caret stability

The Windows diagnostic showed a persistent 1-by-22 pixel vertical difference followed by 22 consecutive matching frames. For Notepad typing only, one stable alternate screenshot with a narrow vertical pixel difference can be independently OCR-checked; words and boxes must be identical to the original. The keyboard focus and window identity must stay unchanged and two new full-frame exact matches are required before input. No pixels are masked. See [the diagnostic regression](docs/NATIVE_TYPING_114.md).


## v1.1.5 foreground keyboard focus

The native focus guard reads the actual foreground input queue with GetGUIThreadInfo(0). If native focus is missing or only points to the Notepad root, a read-only UI Automation check may accept the focused, enabled, visible RichEditD2DPT Document inside the exact Notepad window. It binds the editor runtime ID and native focus state; a different identity, menu, capture, or foreign process still cancels input. The v1.1.4 screenshot and OCR gate remains intact. See [focus regression and live QA instructions](docs/NATIVE_TYPING_115.md).


## v1.1.6 build dependency remediation

The failed 1.1.5 tagged build audited the entire Windows build environment and reported vulnerabilities in its old pip. The Windows build and scanner environments now bootstrap a pinned pip 26.3.1 wheel with SHA-256 verification before installing dependencies. The normal Windows CI packaging job now runs the same resolved-dependency audit as the release job; a failed audit blocks release and preserves its evidence. The audited build environment is not modified by the audit script, and pip remains in the audit scope. See [the remediation record](docs/BUILD_SECURITY_116.md).

## v1.1.7 native notice evidence

The notice collector filters incidental source code and bytecode, preserves the
original notice bytes and records local source-file hash matches, PE version
metadata and component hints for bundled native binaries. It verifies the
embedded app notice files and native hashes against the installer payload and
adds a separate installer-layer native inventory to the release ZIP. Version-bound
upstream references are included only when the observed build-runtime version
matches. Missing references, unmatched binaries, embedded library obligations
and Microsoft redistribution rights remain manual release-review items. See
[the native notice review](docs/NATIVE_LICENSE_REVIEW_117.md). This does not
establish legal clearance, native vulnerability coverage or Authenticode signing.

## v1.1.8 source-only Windows delivery

The tagged release builds a ZIP of source files, not a self-contained EXE. It
contains no Microsoft DLL, Python DLL, wheel or bundled native library. The
source installer requires a separately obtained Python runtime, validates the
security baseline, downloads hash-pinned desktop wheels from PyPI, and verifies
tests and the dashboard before marking the installation ready. The frozen EXE
builder is restricted to internal QA with -InternalOnly. See
[the native security record](docs/NATIVE_SECURITY_118.md). The external runtime
SBOM and NVD query gate are partial and are not a full native vulnerability
assessment, legal clearance, independent audit or Authenticode signature.

## v1.1.9 shared Tesseract discovery

The source dashboard and desktop CLI use the same read-only local executable
resolver. On Windows it checks standard Program Files Tesseract-OCR
installations first, then absolute PATH directories for tesseract.exe. It
ignores current/relative PATH directories and scripts; explicit absolute
--tesseract overrides are never silently replaced. No persistent PATH
change, download, registry command or executable launch is performed during
dependency discovery. The doctor command reports tesseract_available and
tesseract_discovery (standard_install or path). A discovered binary is not
proof of its provenance or that the installed OCR language data works.
The v1.1.8 source-only release and external runtime gates remain unchanged.

## v1.1.10 browser approval hardening

The optional isolated browser disables redirect following before sending a document response to Chromium, refuses all subsequent requests, and uses context-wide interception. The ordinary default browser is unchanged. The new guard requires real Chromium and Windows CI validation before release. See [Security review](docs/SECURITY_AUDIT_1110.md).

## v1.1.11 bounded English command recognition

The workflow editor, Draft, and CLI accept additional full-sentence English aliases
for the existing approved apps and read-only workspace/application inventories.
Examples:

```text
Could you please open Notepad?
Open the calculator app, please.
Kindly launch Microsoft Paint.
Please show me all the files in my workspace.
List the installed applications.
```

The aliases do not add executable targets, modify note/form/URL payloads, or
discard negation, conditions, or trailing clauses. Mixed commands still require
the existing explicit multiline/sequence grammar and review. Draft is preview
only. No AI model is contacted for recognized deterministic commands.
See [recognition review](docs/ENGLISH_RECOGNITION_1111.md).

## Next-release native gate candidate

The expanded advisory gate is development-only and does not change the published
v1.1.11 release. The maintainer's observed SQLite 3.50.4 runtime does not meet
the new conservative 3.53.2 floor. This is a component finding, not a
demonstrated WENS exploit. Twelve component queries now require valid advisory
responses and, for zero results, an active exact-version NVD CPE entry.
See [native gate expansion](docs/NATIVE_GATE_EXPANSION.md) for audit-only
instructions, limitations and unresolved external dependencies.

The Windows follow-up raises the scoped SQLite floor to 3.54.0, rejects
release-candidate-only CPE coverage for stable versions, and records
installed wheel SBOM documents for manual review. It does not confer
vulnerability clearance or change the installed runtime. See
[Windows native gate retest](docs/NATIVE_GATE_WINDOWS_RETEST.md).

A separate [native vendor evidence review](docs/NATIVE_VENDOR_EVIDENCE.md)
adds pinned-wheel evidence comparison and supplementary advisory lookups
without changing the release gate. It does not assert binary redistribution
clearance or complete native vulnerability coverage.

### Planning accuracy candidate

Unreleased development changes recognize additional bounded workspace inventory
and single-term content-search phrases. The existing content search remains
case-insensitive substring matching. Unsupported explicit read/negative requests
may require a precise command rather than be guessed by the local model.
See [planning accuracy candidate](docs/PLANNING_ACCURACY_CANDIDATE.md) for the
measured failure cases, test scope and separate model-fallback retest.
