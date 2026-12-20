# File workflow performance candidate (unreleased)

Baseline: local mirror of the v1.2.0 native-audit candidate, after the native vendor evidence patch; public version string remains 1.1.11. The tested local base is `1c21eb57e119da8ece745c24b9b517261b629f58`, not the upstream Git revision. This candidate neither changes the native security gate nor authorizes a release.

## Implementation

- A receipt append rereads the full on-disk text. It may reuse the verified tail hash only if the fresh text matches a bounded (65,536-character) previously verified immutable text snapshot exactly. A mismatch must undergo a fresh complete chain validation. Public history and final workflow verification still decode and validate all receipts. No timestamp/size shortcut, mutable receipt cache, cached file proof, deferred append, or removed fsync. Existing process lock and file outcome verification remain.
- File listing now uses `os.scandir`, excluding symlinks and non-files explicitly. Search computes case-folded query once. Scans still use their existing bounds/checkpoints.
- A malformed UTF-8 audit or non-object JSON is rejected with an OperatorError. Broken audit symlink rejected before existence check.

This is not a security certification. The existing hash chain is not a signature or a defense against all external concurrent filesystem mutation or complete valid-chain replacement. The changes do not extend assurance to those threats.

## Measured Linux results

Python 3.12.16, separate worker processes, four alternating rounds, 10 measured trials per case per build after a warm-up. Synthetic setup and independent validation excluded from the timed interval. Preview plus actual approved execution included. Actual persisted 5-step workflow outcomes are checked; the 1000-file case is a single list action. All 120 cases per build passed (240 total).

| Case | Baseline median ms | Candidate median ms | Latency reduction |
| --- | ---: | ---: | ---: |
| 23 files, five separate workflows | 9.897 | 6.218 | 37.17% |
| Same workload, 100 seeded valid receipts | 48.144 | 30.245 | 37.18% |
| 1000 files, one listing workflow | 19.075 | 2.951 | 84.53% |

This is not the user's Windows run or a comparison with a different product. Disk and CPU behavior varies. The large-directory result is scoped to listing; it does not imply 84% reduction for all tasks. The earlier Windows Robot Framework result remains unchanged. No GPU/model or browser performance measured.

Regression: 311 discovered, 310 passed, 1 skipped. New tests cover exact snapshot reuse, same-size/time tamper, malformed suffix, mutation of returned receipts, changed valid tail, bounded cache, symlink replacement, listing filters, fsync and post-preflight tamper. Bandit 1.9.4 full unfiltered operator_core/packaging scan: existing 10 LOW findings, no new findings; reviewed core hash and moved finding line refreshed without changing exclusions or gate. This is maintainer-side validation only.

Reproduce with `python scripts/benchmark-file-performance.py --baseline PATH_TO_UNCHANGED_TREE --candidate PATH_TO_UPDATED_TREE --output NEW_REPORT_PATH` (all paths explicit; use separate verified source trees and an unused report path). On user Windows use the same Python and storage for both builds, retain raw output. Do not publish/tag a stable release from these results. Native remediation, external audit, other competitor trials and Windows candidate verification remain pending.
