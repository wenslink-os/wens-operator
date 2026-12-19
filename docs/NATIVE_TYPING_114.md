# Notepad persistent caret-like state regression
Date: 2026-12-19.

## Observed Windows diagnostic
v1.1.3 cancelled before dispatch. The user's subsequent diagnostic measured
a 1293 x 787 client capture, 24 samples, two unique hashes, one initial
baseline match, 22 consecutive matches, and zero dispatched inputs or saved
screenshots. The transition changed exactly 22 pixels in bounding rectangle
[20,113,21,135] (one pixel wide, 22 high). The alternate frame persisted.
This is consistent with a caret becoming hidden, not a demonstrated UI
failure in SendInput. The diagnostic does not establish semantic caret identity.

## Fix and limits
The normal exact-match path remains unchanged. Only for Notepad, two
consecutive matching alternate PNGs may trigger one bounded re-review if
their pixel difference from the OCR-checked baseline fits one narrow
vertical rectangle (1-3 pixels wide, 8-64 pixels high). All other changes
remain unapproved. The actual new PNG is independently OCR-checked, not
masked, and the complete recognized words, boxes and line identifiers
must equal the baseline. Window and focus identity must still match.
A second bounded sampling phase requires two consecutive exact full-PNG
matches to an OCR-reviewed state. No automatic retry of input after
dispatch. The baseline and final reviewed screenshot hashes, sample
count, refresh flag and focus guard status are recorded without raw PNGs.

The image test is conservative but not a semantic proof of caret identity;
human focus on the intended editor is still required. Neither OCR nor
focus checks eliminate all OS races. Larger changes, OCR mismatch,
unrecognized focus, or persistent instability cancel the operation.
Each sampling phase is bounded by 20 samples and a 3-second budget around
capture calls; one re-OCR may take up to its existing 20-second timeout.

## Retest
199 tests passed on Linux; seven new regressions using generated images
include the diagnostic's exact 1-by-22 pixel transition, broad or
disconnected changes, non-Notepad restrictions, changed OCR, instability
after re-review, focus-change rejection and single verified dispatch.
Bandit review passed with the existing ten reviewed low findings. Windows
capture, actual input/verification, installer and signature remain pending.
