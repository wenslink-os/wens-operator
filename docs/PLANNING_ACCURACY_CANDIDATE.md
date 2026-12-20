# Planning accuracy candidate (unreleased)

## Observed Windows comparison

The maintainer ran 24 planning trials for each engine, using Qwen2.5-1.5B-Instruct Q4_K_M, llama.cpp, 16,384 context, and a shared bounded command grammar. The WENS candidate at d7e38bc was 18/24 correct, with median fresh-process latency 146.2875 ms; Open Interpreter 0.0.71 was 5/24 correct, at 1145.073 ms. These results measure adherence to this specific planning format, not desktop execution or general agent capability. Reported token totals are not necessarily comparable; the peer's first turn reported 10,810 tokens while later turns reported much smaller counts. Cache and accounting differences may matter.

WENS's 18 deterministic trials were correct; its six local-model trials proposed an unrequested workspace launch before listing files, or filename search rather than content search. This candidate makes both phrases bounded deterministic rules, rather than presenting the same local-model failures as solved by better inference.

## Changes and limits

- Full-sentence inventory aliases include files stored, saved, located, or kept in the workspace.
- Explicit content-search phrases accept a single simple ASCII term; case is preserved. Existing search semantics remain case-insensitive literal substring matching in bounded UTF-8 workspace files. This does not implement exact word boundaries, recursive search, or full-text indexing.
- If deterministic compilation fails, narrowly matched English file inventory/content search prefixes and explicit negative prefixes require an explicit supported command/workflow instead of model reinterpretation. Unsupported filters may now require reformulation. This guard is not a general intent or prompt-injection detector.
- Model instructions distinguish filename patterns from content search and prohibit inferred extra actions. Arbitrary paraphrases can still yield wrong valid plans. Existing compiler, explicit approval, receipt verification, and limits are unchanged.

## Evidence and retest

Local Python regression suite: 334 tests run, one skipped. The measured eight prompts are tested three times with the model transport mocked to fail on any call: 24/24 expected plans, zero model tokens, no execution. This is a regression, not a blinded holdout. Six additional rule phrases and twelve guard prompts were tested. Unfiltered Bandit 1.9.4: 10 previously reviewed low-severity findings, no unreviewed findings. This is developer review, not independent assurance.

Repeat the existing Windows planning comparison using the same model, script and settings. The frozen benchmark now measures whether fixes hold on the real Windows runtime. To explicitly test model fallback, use:

```powershell
.\.venv\Scripts\python.exe .\scripts\benchmark-planning-holdout.py `
    --llama "G:\Models\llama-cpp-cuda\llama-server.exe" `
    --model "G:\Models\qwen2.5-1.5b-instruct-q4_k_m.gguf" `
    --repetitions 3 `
    --output "G:\WENS-Operator\Planning-Holdout-Results.json"
```

The second script uses the existing authenticated managed GPU profile (2,048 context) and six distinct developer-authored requests, repeated three times, with isolated synthetic files. It does not execute any generated plan. Its latency is not directly comparable with the first benchmark's process-inclusive 16,384-context timings.

No new stable release, native audit completion, signing, independent audit, or overall competitive superiority is claimed. Windows tests and live holdout model outcomes are pending.
