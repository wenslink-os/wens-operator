# Incremental receipt-tail verification candidate

Base: guarded file I/O candidate. The preceding Windows comparison reported
40 verified trials per workload and build, with 11.76% lower small-workflow
wall time, 1.78% higher history100 time, and 3.49% higher listing1000 time.
Those results motivated this candidate, not a public release.

The receipt tail always rereads persisted text. If it exactly matches the
bounded verified snapshot, reuse the verified tail. If it extends that
snapshot at a newline boundary, verify all appended rows and their hash links.
Otherwise verify from genesis. Invalid suffixes cannot update the cache.
The 65,536-character retention limit remains. Public history and final workflow
proof still perform complete chain verification and compare durable outcomes.
Fsync, workspace locking, approval, and no-overwrite rules are unchanged.
File enumeration uses one non-following regular-file check per entry; tests
exercise file and directory symlinks, including dangling links. No claim is
made that existing concurrent filesystem races or truncation limitations are
eliminated. Receipt hashes are not trusted digital signatures.

## Measured Linux evidence (Python 3.12.16)

Both timing runs used the preceding guarded I/O candidate as baseline, actual
approved workflows, synthetic fixtures and alternating separate processes.

| Workload | First median ms, baseline -> candidate (40 each) | Second median ms, baseline -> candidate (90 each) |
|---|---:|---:|
| Small workflow | 4.027 -> 4.821 (-19.73%) | 3.802 -> 2.968 (+21.92%) |
| History 100 | 25.921 -> 27.774 (-7.15%) | 18.399 -> 12.574 (+31.66%) |
| Listing 1000 | 2.612 -> 2.971 (-13.72%) | 1.977 -> 1.795 (+9.19%) |

Positive percentage denotes lower median elapsed time. All 780 trials verified.
First and second runs disagree; neither is a universal speed guarantee.
The isolated receipt-tail test (100 previous verified rows, one valid append)
measured 1.193 -> 0.059 ms median, 60 trials per build, all 120 valid; a full
independent history check was outside timing. This measures tail lookup only,
not end-to-end performance.

The allocation comparison against the earlier performance candidate (before
bounded file reads), 20 verified fixtures each, measured the following median
peak traced Python bytes. This is not RSS and not a speed measurement.

| Scope | Prior | Combined candidate |
|---|---:|---:|
| Content search | 268097 | 5990 |
| File outcome audit | 16782322 | 5771 |
| Approved copy | 16794618 | 17963 |

329 unit tests (328 pass, one skipped). Unfiltered Bandit 1.9.4: the same
10 reviewed LOW findings, zero new findings and zero scanner errors.
These are development tests, not independent audit or full native dependency
clearance.

## Retest
Run scripts/benchmark-file-performance.py and scripts/benchmark-receipt-tail.py
with the preceding I/O worktree as baseline; run scripts/benchmark-file-memory.py
with the original performance worktree as baseline to compare combined changes.
All accept --baseline, --candidate, --output and --repetitions. Use fresh
report paths; the scripts refuse overwrite. Windows speed and allocation
remain unverified for this candidate. Keep in an isolated worktree until
reviewed; do not tag a stable release. Native remediation, external audit and
trusted signing remain open.
