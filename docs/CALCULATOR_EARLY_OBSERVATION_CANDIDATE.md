# Calculator early changed-display observation candidate

## Windows baseline

The user-supplied Windows 11 / Python 3.12.10 report for commit
`3cc98ecb51c60c3f5c318e7a0d9ee79a3310c064` verified all four tasks in both
arms. WENS median wall time 4125.03 ms, median Python CPU 398.44 ms,
median sampled Python working set 75.62 MiB. Robot Framework 7.5.1 with
the custom UIA adapter: 2059.44 ms, 335.94 ms and 83.21 MiB.
WENS avoided 15 of 37 full OCR invocations in the three Calculator trials.
The previous WENS median was 4459.60 ms. These are single trials per task,
not an independent benchmark or a security ranking. Python resource
metrics exclude OCR child and application processes.

## Change

For the explicitly approved workflow Calculator path only, observe at
150 ms instead of 250 ms after the existing guarded click returns if the
expected numeric display differs from the previous display. If it is not
yet observed, the next waits are 350 ms and 250 ms, preserving the original
500 ms and 750 ms cumulative requested waits and three-observation limit.
Actual elapsed time also includes observation time. Unchanged display steps
retain three 250 ms waits, including operators and unchanged equals results;
clear retains its original timing. The standalone Calculator task retains
its original timing. No automatic input retries.

A successful early read requires exactly the same fresh window identity,
full capture, fresh UIA display and OCR consistency checks as before.
No control, native state, pixel capture, approval or executable fingerprint
is reused in a new way. Existing exact PNG OCR memoization and invalidation
are unchanged. A foreground change, OCR disagreement, exception or stop
request still halts the operation. The earlier observation may expose
transient OCR/UIA disagreement or lead to an additional observation on
slower systems; fail closed rather than relaxing the guard. Actual Windows
success and performance require a supervised retest.

## Profiling

Calculator workflow receipts expose aggregate observation timing in ms:
identity (initial and final foreground checks, frame digest and construction),
capture (including PNG encoding), OCR (including runtime fingerprint and
memoization), and UIA. Only completed observations enter these aggregates,
including the initial/clear observations. Per-task evidence also counts
post-input observations and requested post-input wait ms, excluding clear,
pointer movement, input dispatch and verification time. No raw screen data
is persisted. These timings are not end-to-end execution times.

## Validation

362 automated tests, 361 passing and one skipped on the development host.
Eight new tests cover first-read success with identical dispatch/proof,
delayed display, poll limit, OCR disagreement, changed foreground, unchanged
equals, stop requests and measurement boundaries. Existing workflow wiring
test confirms opt-in. Synthetic fixed-observation sequence: requested wait
reduces from 1000 to 700 ms (8*9 and 7*6) and 1500 to 1000 ms (12+19),
with identical click and observation counts. These savings are **requested
sleep only**, not measured Windows speedup.

Bandit 1.9.4 unfiltered scan: ten previously reviewed LOW findings, no
unreviewed findings or scan errors. Reviewed file digest updated after
checking that OCR subprocess behavior is unchanged. Developer review only;
not an independent audit or production release approval.
