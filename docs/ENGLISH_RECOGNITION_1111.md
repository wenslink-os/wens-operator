# v1.1.11 English recognition review

Baseline: v1.1.10. The earlier local, deterministic 26-prompt study found
4/16 English app-launch variants recognized by WENS vs 14/16 by Jiwa.
This is not a voice, AI model, security certification, or GUI benchmark.

## Change
- New bounded full-sentence ASCII English grammar, with an explicit app noun
  map to the existing allowlist and read-only inventory aliases.
- Allows polite prefixes/suffixes, app/application suffixes, familiar app
  names, case and horizontal whitespace, and one final punctuation mark.
- The existing locale dispatch integrates the grammar in Workflow and CLI;
  Draft also emits the canonical form. No new executable, input, file,
  network, or approval capabilities are added.
- No fuzzy matching, substring selection, generic word removal, command
  splitting, shell invocation, or automatic model dispatch by this grammar.
  URL, JSON and free-text file/form payloads remain handled by their existing
  parsers. Explicit multi-step workflows and previously supported
  reasoning sequences still behave as such.
- Rejection in a deterministic route is not proof that an opt-in local
  model would refuse. Its output still uses the existing validation and
  approval boundary. No claims of full-system security are made.

## Validation
Local Linux unit suite: 269 discovered, 268 passed, 1 optional archive
integration skipped. Nine regression methods include:
- Frozen 16 English positives, 8 guard prompts and 2 Assamese aliases: all
  passed using the actual draft function (and English workflow/CLI parsing).
- Separate developer-authored holdout: 14 app and 8 inventory positives,
  33 guard cases; all passed. This is not an independent blinded corpus.
- Verification that accepted requests are deterministic, model-free,
  preview-only and do not dispatch; unchanged URL/note/JSON/math payloads;
  bounds and explicit sequence semantics.
- Existing entire unit suite passed, including native input,
  browser redirect, file, scheduling and receipt protections.

Reproduce the cross-project parser comparison with:
```text
python scripts/benchmark_intents.py --wens-repo . --jiwa-repo ../jiwa-review --output intent-benchmark.json
```
Use the same Jiwa revision 822228c4d947b169934f6d4d465f31e14ca50c05 as the
baseline, Python and Node installed, no model/API/network execution
during benchmark. This script does not launch any app. Its output
includes timing, revisions, all prompts and observations.

The 100% recognition figure applies solely to the 16 previously frozen
English positives; it is not a general English accuracy or autonomous
task-success claim. Actual Windows GUI, voice, local model and independent
benchmark tests are still pending. No new dependency or paid service is
introduced. Static scanner was unavailable in the local environment;
existing unfiltered CI gate remains unchanged other than the installer
version-string hash, with no finding exclusion. Fresh Windows CI remains
required before release. Independent audit, complete native dependency
audit and trusted signing remain outstanding.
