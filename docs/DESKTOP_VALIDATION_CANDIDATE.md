# Desktop validation and planning retest candidate

This candidate retains the released version number until the release gates are
resolved. It is not an independent security audit or a signed release.

## Planning changes

* Deterministic inventory phrases cover installed apps, applications and
  programs, including requests for their names. This maps to the existing
  Start-menu application catalogue, not an exhaustive inventory of every
  installed binary. Unrecognized filters and extra clauses in these bounded
  forms are refused rather than silently dropped.
* Exact read-intent contracts request a structured array of at most one
  command from the local server. The same compiler and exact action/payload
  check still apply. Invalid, unstructured, empty, or inconsistent output
  fails closed. No model repair or automatic retry.
* The preceding Windows contract report observed 36/42 correct previews
  (18/18 regression and 18/24 fresh). The installed inventory case was
  misplanned three times and the Summary.CSV existence case was refused
  three times. Re-run the frozen corpus; it is no longer a blind test.
  Structured-generation compatibility and live accuracy require a new
  Windows model run. The generic model route is unchanged.

## Native desktop evidence

Run on the interactive Windows desktop using the repository virtual
environment. Provide a new output directory. The program uses synthetic
fixtures, explicitly approved single trials, and stops on an unverified
outcome. Keep Calculator in Standard mode; use only the uniquely named
blank Notepad fixture. Do not use a real document.

The report records actual Calculator and Notepad receipt evidence, approval
and no-overwrite recovery checks, Python-process CPU time and sampled
working set, available system RAM, and optional system-wide GPU snapshots.
Wall time includes human focus delays; CPU/RAM do not include OCR child
processes or target applications, and GPU snapshots are not per-process
peak values. Notepad OCR proof is not proof that a file was saved.

These are WENS-only native execution measurements. The Open Interpreter
planning results and Robot Framework file benchmark are distinct workloads;
neither establishes comparative native desktop execution performance.
An equivalent actual desktop competitor test requires an isolated,
authorized environment and matched tasks and resource measurement scope.
