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

## Windows retest and intent-contract follow-up (unreleased)

Observed Windows commit 540501dbad704281235f046ff1187eb5982340db:
the frozen comparator workload was 24/24 correct for WENS, 8/24 for the peer;
median 128.1605 ms vs 1164.347 ms. WENS reported zero model tokens for this
specific rule-covered workload. The separate live local-model holdout was
12/18 correct (64.784 ms median in-process); the content-mention and exact
file-existence requests failed all three repetitions each. Synthetic files
and receipts remained unchanged. No independent blind testing or desktop
task completion is implied.

Instead of routing those two holdout forms through a deterministic shortcut,
the follow-up introduces a narrow English read-only intent contract. For
recognized complete content-question and file-existence forms, the planner
selects one short, category-specific model prompt. The actual model must
return a compile-valid proposal with precisely the expected action and
literal/filename, without extra steps. Otherwise the proposal is refused
without automatic retry or repair. Unknown forms continue using the existing
general prompt and review; some qualified requests need explicit syntax.
This is deliberately bounded redundant validation of model output, not a
general natural-language security boundary. Quoted printable ASCII search
phrases preserve internal spaces and case. The existing search still returns
case-insensitive substring matches within bounded workspace files. File
existence checks use the existing check action and filename validation.
The generic prompt also contrasts name, contents, and exact-file existence.

Local tests: 340 tests run, one skipped; mocked model tests cover valid
responses, wrong action, wrong literal, extra actions, malformed covered
requests, and unaffected generic fallback. Bandit 1.9.4 passed the existing
10-finding reviewed baseline. These are not live inference measurements.

Retest the six frozen local-model prompts and eight fresh developer-authored
prompts separately (42 trials total at three repetitions):

```powershell
.\.venv\Scripts\python.exe .\scripts\benchmark-planning-holdout.py `
    --llama "G:\Models\llama-cpp-cuda\llama-server.exe" `
    --model "G:\Models\qwen2.5-1.5b-instruct-q4_k_m.gguf" `
    --repetitions 3 --suite both `
    --output "G:\WENS-Operator\Planning-Contract-Retest.json"
```

Fresh prompts are not independently blinded. Refusals are failures for
accuracy and stay in denominators; model preview counts are not counts of
all attempted inference calls. No live follow-up score or release clearance
is asserted before Windows results.
