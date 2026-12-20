# Calculator OCR child-thread policy candidate

## Verified Windows baseline

User-supplied Windows desktop report for commit
`834eb6bad2398ece1b458e0cb3a6a923588189f2` (Python 3.12.10):
WENS and Robot Framework 7.5.1 custom UIA adapter both verified 4/4 trials.
WENS median wall time 3909.80 ms, Robot 2066.89 ms. WENS median sampled
Python working set 75.77 MiB, Robot 81.38 MiB. The three Calculator trials
reported cumulative capture 1088.81 ms, OCR 2628.41 ms (including runtime
resolution/fingerprinting/memoization) and UIA 1699.16 ms. Eleven of 37
fresh observations reused exact-image OCR. These are single task trials,
not a statistically robust speedup claim; Python process metrics exclude
OCR children and desktop applications.

## Candidate

Request `OMP_THREAD_LIMIT=1` for each fresh Calculator workflow Tesseract
subprocess, using a copy of the current environment. The parent environment,
executable selection, argv, full PNG input, timeout, shell=False, confidence
threshold, TSV parsing and OCR/UIA verification remain unchanged. The
existing exact-image memo is still one-use, bound to the full executable
fingerprint, image bytes, window, language and fixed OCR execution policy,
and invalidated before input or after errors. The same child policy applies
to oversized Calculator images/runtimes where memoization is disabled.
Non-Calculator and standalone task OCR retain inherited environment.
No additional process, persistent OCR session, UIA caching, or retry.
A runtime may ignore this OpenMP setting; the receipt records a request,
not verified thread usage. The setting can change performance or recognition
on another build, so do not promote until Windows equivalence and live
desktop verification have passed.

## Validation

367 automated tests (366 pass, one skip), including five new tests for
child-only environment, timeout without retry, input validation, exact
cache behavior and size/non-Calculator cases. Existing wiring and runtime
mutation tests preserved. Bandit 1.9.4: ten previously reviewed LOW findings,
zero unreviewed findings or scan errors; reviewed source digest and moved
subprocess line updated. Development review only, not an independent audit.

The reproducible script `scripts/benchmark-calculator-ocr-threads.py` uses
six synthetic Calculator-like images at varying dimensions and themes,
alternates baseline/limited invocation order, and compares nonempty parsed
Word tuples (including boxes and line IDs). No screenshots persisted. On
Linux with Tesseract 5.5.0 and DejaVu Sans, three rounds gave 18/18 matching
pairs; baseline median 374.23 ms, limited median 354.19 ms (5.36% reduction).
A preliminary direct-TSV trial on the same six synthetic layouts matched
18/18 raw TSV outputs, 335.16 vs 269.35 ms. The differing timings show
system variability. These checks establish equality only on those synthetic
fixtures, not general OCR correctness or a measured Windows improvement.

Windows acceptance: run the script on the installed Tesseract, followed by
the supervised desktop competitor benchmark. Retain actual OCR timing,
match count, task receipts, and task wall time before considering promotion.
