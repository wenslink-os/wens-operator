# WENS Operator: international comparison and adoption case

Date: 2026-12-19. Scope: documentation comparison and measured deterministic
reference, not independent security certification or market leadership.

## Competitive landscape

| Product | Documented capability and why users choose it | WENS choice and tradeoff |
|---|---|---|
| [ChatGPT computer use](https://openai.com/index/chatgpt-for-your-most-ambitious-work/) | Broad research, connected data, browser and desktop tasks | Narrow local rules can run without model inference or mandatory AI subscription. WENS cannot match broad agent task coverage. |
| [Claude computer use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) | Model-driven screenshots and desktop input in an integration-controlled environment | WENS uses a typed allowlist and outcome checks on supported operations rather than offering general GUI control. |
| [Power Automate](https://learn.microsoft.com/power-platform/admin/power-automate-licensing/types) | Attended, unattended and hosted RPA with enterprise controls and licensing options | Free MIT core and small workflows; no claim of equivalence to enterprise orchestration. |
| [UiPath](https://docs.uipath.com/robot/standalone/latest/admin-guide/introduction) | Attended and unattended robot execution and orchestration | Lightweight source deployment for limited local tasks, not full RPA coverage. |
| [OpenClaw](https://github.com/openclaw/openclaw) | Self-hosted assistant, broad chat integrations and configurable models | Simpler bounded local task path; local ownership alone is not unique. |
| [Open Interpreter](https://github.com/OpenInterpreter/open-interpreter) | Coding and model-driven operations, local provider options | WENS does not expose arbitrary shell execution; much narrower coding scope. |
| [Microsoft UFO](https://github.com/microsoft/UFO/blob/main/ufo/README.md) | Hybrid native Windows application and GUI/API automation | WENS targets specific guarded operations instead of broad application control. |
| [Agent S](https://github.com/simular-ai/Agent-S) | General computer-use agent with published OSWorld results | WENS has not run that benchmark; cannot compare percentages. |
| [browser-use](https://github.com/browser-use/browser-use) | Browser agent and web automation tools | WENS isolated inspection is deliberately restrictive and does not share the signed-in session. |
| [AutoHotkey](https://github.com/AutoHotkey/AutoHotkey) | Flexible Windows scripting and macros | WENS offers curated English workflow commands with approval and receipts; less scripting flexibility. |
| [Jiwa](https://github.com/AryaBandhu/jiwa) | Voice-oriented desktop assistant and local shortcut parser | Only the local deterministic app-launch parser was measured here. |

[Windows Agent Arena](https://www.microsoft.com/applied-sciences/projects/windows-agent-arena)
is a benchmark, not a competing commercial product. Use it for a later
general Windows agent assessment, not as a competitor in a market ranking.

## Measured evidence

Fresh local Linux measurements, WENS mirror revision 7aa5165 and Jiwa
822228c4d947b169934f6d4d465f31e14ca50c05, 100 repetitions of each frozen
prompt. No model, app launch, external API or GUI was invoked.

| Metric | WENS v1.1.11 | Jiwa shortcut parser |
|---|---:|---:|
| English app-launch recognition | 16/16 | 14/16 |
| No single-step prediction for guard prompts | 8/8 | 8/8 |
| Assamese aliases | 2/2 | 0/2 |
| Warm parser median, ms | 0.0246165 | 0.0054205 |
| Warm parser p95, ms | 0.169308 | 0.038222 |

Jiwa is faster in this parser test. Small developer-selected corpus, different
runtimes and prior familiarity with the frozen cases limit inference.
No inference about whole-agent accuracy, privacy, speed or security follows.

WENS standalone reference: 50/50 rule-based file/guard assertions, median
1.424 ms, p95 3.023 ms; 16,851,829 bytes Python traced peak (not process RSS).
See BENCHMARK_1111_REFERENCE.json and BENCHMARK_1111_INTENTS.json.
Full v1.1.11 local unit suite: 269 discovered, 268 passed, 1 skipped.

## Why adopt WENS

Best initial user: Windows users with repeatable, bounded tasks, especially
privacy-conscious individuals and small teams comfortable with source setup.
Offer free Community forever; keep future commercial editions separate.
Do not claim other agents lack privacy, confirmations or audit logging.
The differentiator is the combination of deterministic local operation,
explicit approval, limited action scope, honest dispatch/verification status,
and openly inspectable evidence without a mandatory AI subscription.
For model-dependent requests, local model accuracy and hardware cost remain.

Public copy: "Local-first Windows automation that lets you review supported
tasks before execution and inspect checked outcomes afterward. Free MIT source.
No mandatory AI API for deterministic workflows."

## Release assurance and next evidence

Maintainer-reported v1.1.11 release:
- Stable source release, seven assets verified by SHA-256, attestation matched
  the tagged GitHub workflow. Source ZIP digest:
  2381b3c68143bc84981da44090b05653bdc847637bdbdcf38f1edd1c4e56c315.
- CPython 3.14.11 / OpenSSL 3.5.10 / Expat 2.11.0 had no indexed NVD CPE
  matches in the successful audit on 2026-12-19. First attempt timed out;
  fail-closed gate was retained. This is not proof of no vulnerabilities.
- Eight unresolved native categories remain. No signed PE is present in the
  current source-only delivery; attestation is not Authenticode.
- Collect installed native evidence by running the new
  scripts/collect-runtime-evidence.py with the actual installed .venv-secure
  interpreter. It records version observations, native file and notice hashes,
  without launching optional executables. It is not a complete SBOM or
  vulnerability scan, and explicitly sets audit_complete false.
- Use exact upstream build manifests, native transitive/static linkage,
  advisory sources and license texts to resolve each component. Do not
  infer identity from filename or version alone. Independent reviewer must
  confirm the findings and any applicable redistributions.
- Await an external reviewer; https://ostif.org/get-an-audit/ is a potential
  sponsored route, not a promise of acceptance. Submit an honest scope and
  request independent findings and retest. No independent audit was performed.
- Free signing eligibility: https://signpath.org/terms requires, among other
  conditions, an eligible open-source project and release in the form to be
  signed. Current source-only ZIP does not need a PE signature; a future
  binary must first have native-license and dependency clearance. Provider
  acceptance, an approved build and actual signature verification remain
  necessary. Separate future proprietary editions from the OSS signing scope.

For end-to-end competitor comparison use a disposable Windows 11 machine with
the same synthetic workspace, evaluator and timed task protocol from
COMPETITOR_BENCHMARK_110.md. Record unsupported tasks separately; do not award
safety credit for unsupported ordinary tasks. Include process-tree peak RAM,
VRAM, real cost, independent state checks, false verification and unsafe
effects. No measured results for the other products are currently available.
Do not promote v1.2.0 as independently audited or signed until evidence exists.

## Subsequent development evidence

See [v1.2.0 development evidence](RELEASE_CANDIDATE_120.md) for the
separate Windows file, native desktop and planning comparisons, including
results where the peer is faster. These are not measurements of the
published v1.1.11 desktop release or an independent assurance review.
