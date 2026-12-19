# Native typing stability fix
Date: 2026-12-19.

## Observed Windows issue
User reported v1.1.2: "Target unstable; action cancelled before dispatch."
Notepad remained blank. The two consecutive OCR screenshot hashes failed
to match. A blinking caret is one plausible cause; no Windows screenshot
trace was provided, so the precise cause is not established. This was a
pre-dispatch cancellation, not evidence of failed Win32 SendInput.

## Remediation
- GetGUIThreadInfo confirms active HWND, keyboard-focus HWND and owning
  thread/process. Off-window focus, unrecognized process, active menu,
  mouse capture and move/size modes are rejected.
- Capture and OCR one initial frame, with focus checks before and after.
  Then rapidly sample fresh PNGs, requiring two consecutive hash matches
  to the original frame. No masked pixels or reduced comparison precision.
  Up to 20 samples, 75ms interval, 3-second confirmation deadline measured
  around calls. OS capture duration itself is not forcibly interrupted.
- Focus and exact window identity checked around samples and before each
  character. Dirty-title transition limited to Notepad remains permitted
  after typing. No input retry after a dispatched action.
- Evidence reports stability sample count and matched focus status, not
  raw focus handles or document content. Verification still requires a new
  expected visible OCR label. User must focus the correct editor; HWND
  checks do not prove semantic editability, and an OS race remains possible.
- Click behavior and the original non-native backend guard remain unchanged.

## Tests
192 unit tests passed on Linux, including ten new focus/stability tests:
returning blink phase, persistent alternation, changed pixels, focus change,
missing focus, exact sample gate and single dispatch, no dispatch on
instability, partial typing stop, native focus decoding and foreign/menu
focus rejection. Unfiltered Bandit report retained ten reviewed low-severity
findings; the source-bound review ledger was revalidated.
Windows-specific API calls are mocked on Linux; the actual Windows Notepad
typing run, OCR verification, installer, license review and signing remain
pending. Do not claim complete runtime validation before real test evidence.

References:
https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getguithreadinfo
https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-guithreadinfo
https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-ischild
