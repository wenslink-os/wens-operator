# Desktop observation optimization candidate

## Measured Windows baseline

The supervised four-case WENS vs Robot Framework 7.5.1 run on 20 December
2026 verified both arms 4/4 after the benchmark adapter import was repaired.
Median wall times: WENS 5060.25 ms, Robot 2047.58 ms. Python process median
working sets: WENS 79130624 bytes, Robot 84447232 bytes. These measurements
exclude OCR child process CPU and RAM; GPU readings are system snapshots.
The custom Robot adapter and WENS share identity and observation helpers but
have different dispatch and verification sequences. This is not an independent
security comparison or an overall product ranking.

## Change

After workflow Calculator clear, the verified post-clear observation serves
as the first stability sample for the first key. Thereafter, the verified
post-input observation serves as the first sample for the next key.
Every click still needs a new screenshot, native UIA query, OCR result,
matching foreground window, expected display, and stable target rectangle.
A relocated target requires two matching observations before dispatch.
The foreground/pointer/stop guards, automatic retry prohibition, verification
after every click, unchanged-result handling, and final receipt validation
remain in place. Standalone Calculator task execution without an initial
workflow clear frame retains its previous observation sequence.

Evidence records fresh observation attempts and reused prior samples.
Prior frames are local to the current invocation and never persisted as
executable state. There is no cross-workflow or OCR-output cache.

## Validation

For a four-key plan, the mocked stable workload uses 8 instead of 12 fresh
post-clear observations (33.3% fewer). Including the existing three clear
observations: 11 instead of 15 (26.7% fewer). For a six-key plan the comparable
counts are 15 vs 21 including clear (28.6% fewer). The worst-case relocation
and post-input polling paths remain bounded and fail closed. Tests cover
identical click coordinates and step evidence, fresh display mismatches,
foreground changes, relocation, and conflicting OCR evidence.

Actual Windows wall time, CPU and RAM must be remeasured; observation count
is not a measured speedup. No version promotion or release authorization is
implied. Independent audit, full native audit and signing remain unresolved.
