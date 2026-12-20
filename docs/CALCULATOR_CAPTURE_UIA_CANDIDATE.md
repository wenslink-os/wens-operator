# Calculator capture encoding and UIA process prefilter candidate

## Windows baseline

User-supplied Windows 11 / Python 3.12.10 report for commit
`13676fad94a4f80c50ab4bcc6489862ee783e112`:
WENS and Robot Framework 7.5.1 custom UIA adapter verified all 4/4 tasks.
WENS median wall 3794.99 ms, Robot 2060.51 ms; sampled Python working set
75.75 MiB vs 80.74 MiB. Three Calculator tasks reported cumulative capture
1108.656 ms, OCR 2323.306 ms, UIA 1750.188 ms. The distinct Windows
OCR thread benchmark matched 18/18 pairs, with 0.79% median improvement.
Single trials do not establish a statistically robust or causal speedup.
Resource samples exclude OCR children and desktop applications.

## Candidate

Only the approved workflow Calculator backend opts into two changes.

* Encode the fresh full RGB screenshot as lossless PNG with compression
  level 1. No resizing, masking, cropping, quantization or removal of
  pixels. If the result exceeds the prior 4 MiB memoization limit,
  re-encode with the original settings so eligible memo hits are not lost.
  Non-RGB and other workflows retain the old encoder. Original capture
  dimensions, limits, PNG SHA256, exact-byte memoization and OCR behavior
  remain the same in purpose. The actual encoded bytes and digest can
  differ from prior versions because compression is different.
* Pass the authenticated Calc/hosted Calculator process ID to both
  pywinauto descendant queries as an additional provider-side filter.
  Continue checking every returned element's ID, process, visibility,
  enabled state (for buttons), bounds and uniqueness using the existing
  local checks. No UIA object or observation cache. On provider error,
  return unavailable, as before; no broader-query retry. This narrows
  enumeration but is not proof of identity or of faster actual UIA.
  The existing Robot adapter and standalone path retain original options.

Public pywinauto UIAElementInfo docs describe the process criterion for
descendants, and BaseWrapper documents the descendants kwargs:
https://pywinauto.readthedocs.io/en/atspi/code/pywinauto.windows.uia_element_info.html
https://pywinauto.readthedocs.io/en/latest/code/pywinauto.base_wrapper.html
These refer to 0.6.8; the installed 0.6.9 Windows provider needs live
verification. If the narrowed query is incompatible or returns a different
state, stop and reassess, rather than weakening guards.

## Verification

378 tests (377 pass, 1 skip) on development Linux. Eleven added tests
cover full decoded pixel equality, deterministic bytes and changed pixels,
oversize fallback, non-RGB, Calculator-only capture, geometry validation,
local checks despite provider filter, ambiguity, errors, hosted/direct PID,
unapproved hosts and opt-in observation. Existing workflow wiring test
checks both settings. Bandit 1.9.4: ten previously reviewed LOW,
zero unreviewed/scan errors. Developer review only, not independent.

New reproducible script `scripts/benchmark-calculator-capture-uia.py`:
60/60 paired synthetic RGB encodes decoded to the original pixels.
6/6 paired OCR nonempty Word tuples matched. Median default encoding
15.108 ms vs candidate 8.051 ms (46.71% reduction), on Linux. This measures
PNG encoding only, not OS capture or whole task performance. Faster
compression can produce larger PNG data and have different results on
other content; fallback may cost extra work. No screenshots are saved.
Optional Windows --uia compares ten alternating original/prefilter
queries against a stationary authenticated foreground Standard Calculator.
It checks exact complete owned control tuples and display and stops on
mismatch or changed foreground. It sends no input. This live UIA
experiment has not been run on the development host.

Before promotion, require the Windows paired capture and read-only UIA
benchmark, then supervised repeated desktop competitor rounds with
separate fresh output folders and existing explicit per-trial approval.
Treat candidate improvements as provisional until equivalent successful
trials on that machine; repeat screening is not independent certification.
