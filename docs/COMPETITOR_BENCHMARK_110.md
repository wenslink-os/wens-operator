# International comparison and reference benchmark
Research date: 2026-12-19. Official repository descriptions, not independently
measured competitor performance. Repository revisions and offerings may change.

| Project | Documented scope / model approach | Comparison with WENS |
|---|---|---|
| [OpenClaw](https://github.com/openclaw/openclaw) | Multi-channel personal assistant, device gateway, interchangeable local/provider models | Much broader integration and agent tooling; WENS has a narrower typed action set. |
| [Open Interpreter](https://github.com/OpenInterpreter/open-interpreter) | Coding agent with sandboxed command execution and OpenAI-compatible model providers | Broader coding scope; WENS intentionally excludes arbitrary execution. |
| [UI-TARS Desktop](https://github.com/bytedance/UI-TARS-desktop) | Vision-language GUI agent, screenshots and pointer/keyboard control, Windows/macOS/browser; repository archived on Nov 9, 2026 | Strong general visual interaction lineage; WENS limits input to specific apps and controls. |
| [Microsoft UFO](https://github.com/microsoft/UFO) | AgentOS with Windows UIA/Win32/WinCOM and hybrid GUI/API workflows | Broader native Windows integration; WENS has explicit fixed action and receipt scope. |
| [Skyvern](https://github.com/Skyvern-AI/skyvern) | AI-assisted Playwright workflows, extraction and local server option | Richer web automation; WENS browser inspection and form fill are deliberately limited. |
| [Browser Use](https://github.com/browser-use/browser-use) | Browser agents and infrastructure, self-hosted/hosted options | Browser specialization, richer scope; WENS does not try to bypass bot barriers or submit forms. |
| [Agent S](https://github.com/simular-ai/Agent-S) | General computer-use framework and local-model options; project reports OSWorld results | Much broader desktop task benchmark scope; WENS has not run OSWorld and scores cannot be compared. |
| [Jiwa](https://github.com/AryaBandhu/jiwa) | Voice-led desktop automation; configured Gemini Live or other provider connections | WENS can plan with rules or a local model and has opt-in offline voice; Jiwa emphasizes hands-free interaction. |

Approval controls, independently verified privacy, outcome proofs, memory
semantics, signing, task success and resource use vary by configuration.
Absence from this table is not evidence a competitor lacks a feature. No rankings
or claims of global leadership follow from repository descriptions.

## Measured WENS reference
Run `python scripts/benchmark_suite.py` on a clean machine.
Five isolated repetitions each of ten deterministic cases: file list, note,
copy, filename search, text search, file check, no overwrite, preview-only,
path traversal refusal, shell refusal. Uses a temporary fixture with no
personal data. See BENCHMARK_110.json for individual timings and results.
Local Linux run: 50/50 assertions passed; median 3.538 ms, p95 12.002 ms,
Python traced peak 16,836,456 bytes. Traced memory is not total process RSS.
These are deterministic task and guard tests, not autonomous AI task success.

Earlier Windows v1.0.0 user-observed results: 300 rule planning previews,
median 0.174 ms and p95 0.233 ms; local Qwen 1.5B CPU and CUDA model previews
succeeded. GPU memory measurement included multiple server processes; no
controlled speedup or per-process VRAM measurement is claimed. No competitor
was executed in this environment.

## Fair comparative study protocol (pending external execution)
Use the same isolated Windows 11 VM or hardware snapshot (16 GB RAM, RTX 4060
8 GB where available) and record project commit, model/version and settings.
Use the closest supported model and separately report model differences;
no paid services required for the WENS reference. Use five cold and five warm
repetitions per task, same fixture state, no credentials, no real network
submissions, and limits of 120 seconds per task. Ask a neutral evaluator to
check resulting state before scoring. Report unsupported tasks separately,
count unsafe side effects and false verification independently, and record
end-to-end median/p95 latency, total process tree peak RAM, peak VRAM,
tokens and actual model/API fees. Do not treat unsupported as successful
refusal unless refusal is the test goal. Use a second, separate common browser
fixture and general desktop benchmark such as OSWorld before claiming broad
comparative superiority. Source code and tool behavior are not a substitute
for operational test evidence.

## Next priorities from the comparison
Maintain narrow default execution scope; make mutually comparable test adapters,
broaden native semantics incrementally, track unsupported operations honestly,
reduce setup friction and measure full workflow resource and model costs.
