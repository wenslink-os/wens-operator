# Research and release roadmap

## Upstream inspection (18 December 2026)

Jiwa: https://github.com/AryaBandhu/jiwa, commit `822228c4d947b169934f6d4d465f31e14ca50c05`, version 0.5.0. Source clone was successful. Reviewed package.json, SECURITY.md, input-guard.js, workflows.js and on-device.js. The repo includes 74 entries under test/, Electron GUI, native input guard, workflow parameter binding, local model management with pinned model digests, and Linux packaging. The local Qwen VL model manifest says 8 GB RAM and 3 GB storage. This is a targeted source review, not an executed upstream test suite, full license audit, or vulnerability audit. The project's existing offline and workflow features must not be characterized as absent.

## Competitor reference points

- Microsoft UFO²: https://github.com/microsoft/UFO/blob/main/ufo/README.md - native UIA/Win32/WinCOM, hybrid GUI and API actions, agent orchestration.
- Open Interpreter: https://github.com/openinterpreter/openinterpreter - local execution with model switching and sandboxing; browser and native UI tools.
- Browser Use: https://github.com/browser-use/browser-harness - browser control via DevTools.
- LaVague: https://github.com/lavague-ai/LaVague - web agents and test generation.

The industry already has local models, multi-agent automation, workflows and visual control. No uniqueness worldwide or leadership claim is established. Differentiation hypothesis: first-class outcome receipts, explicit separation between dispatch and proof, conservative rollback, deterministic routing, and low-resource baseline.

## Milestones

1. v0.1 - deterministic command/plan execution, bilingual text commands, strict action validation, preview, local workspace verification, receipts, conditional note rollback, optional loopback planner, CLI/Tk UI, tests.
2. v0.2 - delivered OS-backed process lock, optional offline voice preview, Windows foreground-window OCR and guarded input, bounded pre-dispatch recovery, explicit postcondition checks, source installation scripts. Transactional SQLite journal, crash recovery, signed receipts, native accessibility adapters and physical desktop tests remain outstanding. Measure RAM, latency and accuracy on 4/8/16 GB machines.
3. v0.3 - screen perception with opt-in capture, semantic action selection, stale-state detection, cancellation, bounded recovery and independent postconditions; sandbox for external automation.
4. v0.4 - workflow learning and parameterization, local encrypted preferences, multi-agent collaboration with strict capabilities, multilingual voice evaluation. Assamese speech requires model availability and measured quality.
5. v1.0 candidate - cross-platform installer, signed builds if possible, independent audit, published reproducible comparisons with upstream and competitors, opt-in contributor governance.

## Benchmark policy

Use identical tasks and hardware, report verified completion (not click count), false success, rollback safety, memory peak, median and p95 latency, token count, and model/OS versions. Separate model-free and model-backed tests. Do not claim a ranking before matched measurements. No physical desktop benchmark has been performed yet.
