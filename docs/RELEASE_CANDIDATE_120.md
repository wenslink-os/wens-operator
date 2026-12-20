# v1.2.0 development evidence and release decision

Date: 2026-12-20. **Stable release blocked.** The public version remains
v1.1.11; the development version string is deliberately unchanged. These
are maintainer-reported measurements and developer tests, not an independent
audit, full native clearance, or a signed Windows artifact.

## Measured competitive evidence

Four identical fixed desktop tasks (8*9, 7*6, 12+19, and synthetic Notepad
typing), three completed rounds on the maintainer's Windows 11 laptop.
Robot Framework 7.5.1 used a custom pywinauto UIA adapter and some shared
WENS window-identity and final-observation helpers. The two arms use
different internal dispatch and verification mechanisms. The 24 measurement
rows in [desktop console evidence](BENCHMARK_120_DESKTOP_CONSOLE.json)
were transcribed from the supplied console JSON summaries, not independently
acquired raw report files. Earlier incomplete runs are not included in
this completed-round comparison and are not treated as successes.

| Metric (pooled medians across 12 verified trials per arm) | WENS candidate | Robot adapter |
|---|---:|---:|
| Verified outcomes | 12/12 | 12/12 |
| Wall time, ms | 3932.78 | 2060.23 |
| Python process CPU time, ms | 382.81 | 343.75 |
| Sampled Python peak working set, MiB | 75.80 | 80.77 |

WENS used 6.15% less sampled Python working-set memory; Robot completed
this workload about 1.91 times as fast by median wall time. Wall time
includes human focus delays. CPU and memory omit target applications,
OCR children and other processes; these are not total system metrics.
Three rounds of four familiar tasks do not support market-wide accuracy,
safety, reliability or speed claims, nor prove a causal improvement.

Earlier Windows file-workflow evidence (a separate, earlier candidate):

| Metric | Published v1.1.11 | File candidate | Robot Framework |
|---|---:|---:|---:|
| Successful fixed synthetic assertions | 360/360 | 360/360 | 360/360 |
| Median successful wall time, ms | 10.8895 | 7.8498 | 0.5694 |
| p95 successful wall time, ms | 22.4804 | 22.1584 | 18.941 |
| Median worker peak RSS, MiB | 42.25 | 26.54 | 40.67 |

The earlier candidate reduced median wall time by 27.91% versus the
published version in that run. Robot was faster, and the compared
implementations do not provide identical receipt and safety behavior.
Neither benchmark measures whole-agent capabilities.

The previous frozen English planning comparison had 24/24 correct WENS
previews and 8/24 Open Interpreter 0.0.71 previews, with median times
128.16 ms and 1164.35 ms respectively. WENS used zero model tokens for
those particular rule-covered requests. Separately, live local-model
contract retesting produced 18/18 frozen regression previews and
18/24 fresh developer-authored previews. These were not independent blind
tests and none executed a generated plan. See
[planning evidence and limitations](PLANNING_ACCURACY_CANDIDATE.md).

## Optimization scope

- [File workflows](PERFORMANCE_CANDIDATE.md), [bounded I/O](IO_OPTIMIZATION_CANDIDATE.md)
  and [receipt verification](CHAIN_OPTIMIZATION_CANDIDATE.md): reduce
  repeated reads and allocation, retaining final receipt-chain checks.
- [Calculator observations](DESKTOP_OBSERVATION_OPTIMIZATION.md),
  [exact OCR reuse](CALCULATOR_OCR_REUSE_CANDIDATE.md),
  [polling](CALCULATOR_EARLY_OBSERVATION_CANDIDATE.md),
  [OCR child threads](CALCULATOR_OCR_THREAD_CANDIDATE.md) and
  [lossless capture and UIA filtering](CALCULATOR_CAPTURE_UIA_CANDIDATE.md):
  reduce repeated work without accepting stale native state, weakening
  foreground guards, or retrying uncertain input.
- Windows microbenchmarks: OCR thread 18/18 matching pairs (0.79% median
  improvement); lossless capture 60/60 matching decoded frames and
  6/6 matching OCR outputs (12.34% encoding-only median reduction);
  UIA 10/10 matching states (1.78% median reduction). These are narrow
  measurements, not cumulative whole-application speedups.

## Remaining gates and owner actions

| Gate | State | Required evidence |
|---|---|---|
| Development functional verification | Maintainer Windows suite: 378 run, one skipped; developer Linux regression and static review retested | CI for final candidate commit, retain skip reasons and exact report hashes |
| Native dependency audit | Blocked, incomplete | Supported runtime meeting baseline; exact installed and transitive component versions, vendor build and patch evidence, advisories and license review |
| Independent security audit | Pending external evidence | Independent reviewer acceptance, scoped report, remediation and independent retest |
| Trusted Windows code signing | Pending external approval | Accepted signing provider, approved artifact policy, trusted Authenticode verification of owned PE artifacts before any binary distribution |
| Stable publication | Not authorized | Re-run all relevant gates on the exact release candidate; verify checksums and build provenance, review and authorize release |

Current source gate uses SQLite >=3.54.0; the separate remediation preflight
targets SQLite >=3.55.0 and XZ >=5.8.5. The recorded official CPython
3.14.11 Windows runtime/installer evidence identified SQLite 3.50.4 and
XZ 5.2.5 (vendor claim). The alternative Astral runtime reached SQLite
3.55.0 but reported zlib-ng 2.2.4 and Tcl 9.0.4, below current runtime
floors of 2.2.5 and 9.0.5. The recorded upstream issue is
https://github.com/astral-sh/python-build-standalone/issues/1529.
These are recorded version-policy mismatches, not proof of exploitable WENS
vulnerabilities. No gate downgrade, unsafe DLL swap, or advisory exception
is made. See [native gate](NATIVE_GATE_WINDOWS_RETEST.md) and
[vendor evidence](NATIVE_VENDOR_EVIDENCE.md). Unresolved scope includes
static/transitive Pillow libraries, Tcl/Tk exact build, bzip2, libffi,
XZ/liblzma, libmpdec, libtommath, zstd, Microsoft runtime and optional
Tesseract/llama.cpp components. A known package hash is not a completed
license or CVE assessment.

The public release's GitHub provenance does not establish Authenticode
publisher trust. See [signing policy](CODE_SIGNING.md). Project-owned
source stays MIT; no final native redistribution permission is asserted.

## Adoption case

Choose WENS for small, explicitly approved local workflows with deterministic
commands, inspectable evidence, low measured Python worker footprint and no
mandatory model API on supported rules. Recordings, review-based replay,
task memory and read-only scheduling support repeatability. Choose a broader
agent for general-purpose tasks, or mature RPA when its speed, integrations
and workflow scope are more important. The project does not claim exclusive
features, overall competitor superiority, or enterprise certification.
