# Guarded I/O candidate (not a release)

The Windows diagnostic on the preceding candidate measured a five-action workload
at 45.2253 ms (no prior receipts), versus 42.78785 ms in one batch. The median
audit read phase was 20.544 ms, content search 9.081 ms and outcome verification
5.519 ms. Fsync accounted for about 3.7% of measured elapsed time. This change
does not remove any sync or receipt verification, and does not cache receipts.

The candidate reduces duplicated metadata calls and uses a file-size hint for
bounded reads. A stale hint is not a proof of file content or size: the reader
still detects growth up to the original limit-plus-one sentinel. Receipt history
is reread and verified; file outcomes still hash actual bytes. Symlink and
no-overwrite checks remain in place. Existing concurrent filesystem race limits
remain; these tests are not proof of race-free filesystem security.

## Linux development results

Python 3.12.16, separate warm workers, alternating execution order, 40 trials
per case per branch; all 240 trials verified actual outcomes and receipt chains.

| Workload | Previous median ms | Candidate median ms | Relative wall reduction |
|---|---:|---:|---:|
| Five actions, no history | 5.210 | 6.520 | -25.15% |
| Five actions, 100 historical receipts | 23.014 | 23.729 | -3.11% |
| 1,000-file listing | 2.314 | 2.370 | -2.38% |

These timings do not establish a speed benefit. A separate 20-trial-per-build
allocation diagnostic on 23 small text files measured median peak traced
Python allocations (not RSS):

| Operation | Previous bytes | Candidate bytes |
|---|---:|---:|
| Content search | 268079 | 5972 |
| File outcome verification | 16782313 | 5762 |
| Approved copy workflow | 16794600 | 18050 |

The allocation measurements used tracemalloc around each operation and verified
the expected search match, intact receipt outcome and copied bytes. They
demonstrate lower temporary allocations in this fixture, not lower system RAM
or a guarantee on other workloads.

322 unit tests ran (321 passed, one skipped); unfiltered Bandit 1.9.4 retained
10 existing reviewed LOW findings, no new findings, no scan errors. This is a
development review, not an independent audit.

Keep this candidate on an isolated worktree until Windows speed, allocation
and correctness are retested. No release or production performance claims
are authorized. Native dependency remediation, external audit and trusted
code signing remain outstanding.
