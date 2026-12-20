# Calculator exact-image OCR reuse candidate

The prior Windows desktop optimization retest verified 4/4 tasks in both
WENS and Robot Framework arms. WENS median wall time was 4459.60 ms (down
from 5060.25 ms), Python process CPU time 414.06 ms and working set
76.78 MiB. Robot's median wall time was 2047.63 ms. Different dispatch and
verification strategies make these task timings, not a security ranking.

## Design and limits

The Calculator workflow can reuse a prior successful OCR result once, only
when a new full-window capture is byte-for-byte identical, window identity
and bounds are identical, requested OCR executable and language match, and
fresh Tesseract resolution and file metadata match the previous invocation.
Maximum retained image: 4 MiB. The memo is confined to one Calculator
workflow backend. It is invalidated before every click attempt, including
a cancelled click, and after failed observations. The observation after
every click therefore runs OCR again. No Notepad, generic desktop, voice,
browser, semantic Calculator or standalone task is opted into this memo.

Every observation still captures fresh pixels, obtains new UIA state, and
rechecks foreground identity. The screen check still compares native display
with OCR evidence, even on exact-image reuse. No native state, target, plan,
approval or receipt is cached. No automatic retries, input guard bypass,
or persisted screenshots. Receipts record the number of full OCR calls
and exact-image reuses for successfully completed execution paths.

This is memoization of OCR text, not new independent OCR inference on every
identical capture. Runtime metadata is a cache-invalidation aid; it does not
authenticate Tesseract, its DLLs, language data, or malicious local changes.
The existing locally trusted runtime model is unchanged. Different image
bytes, missing runtime, or changed runtime metadata never silently reuse the
old result. If screens keep changing, the optimization may offer little gain.

## Verification

352 automated tests (351 pass, 1 skip). Tests cover byte equality, one-use
limits, changed image/window/language/runtime, missing runtime, invalidation
on failed foreground or click, current UIA disagreement with reused OCR,
oversized images and refusal to memoize non-Calculator observations.
Bandit 1.9.4 unfiltered: 10 previously reviewed LOW results, no unreviewed
findings or scan errors. The reviewed desktop file hash was updated after
checking the unchanged OCR subprocess arguments and new narrow reuse path.
This is developer review, not an independent security audit.

Actual Windows wall-time, CPU/RAM and cache hit counts require a new
supervised benchmark. No stable version promotion, signing or full native
dependency clearance is implied.

Local Linux OCR-only check with real Tesseract: four alternating rounds of
three synthetic rendered labels, each repeated byte-for-byte twice, returned
identical OCR word tuples. Each candidate round invoked OCR 3 times and
reused it 3 times versus six baseline invocations. Observed median batches
were 4543.47 ms baseline and 1454.36 ms candidate. This deliberately
duplicate-heavy synthetic check does not measure live desktop speed, CPU,
or typical hit rate; timing includes run-to-run system variation.

## Windows retest correction

The Windows 3.12.10 test runner exposed a same-size binary rewrite whose
metadata remained unchanged. The earlier metadata-only cache key could
reuse OCR in this case. The follow-up requires a full SHA256 of the
resolved executable, in bounded streaming reads, in addition to metadata.
If the executable exceeds 128 MiB, reuse is disabled (regular OCR
continues). File length/metadata changes during fingerprinting and content
changes between the pre- and post-OCR fingerprints stop the observation.
Tests explicitly force identical metadata for a different same-size
executable, including mutation during mocked OCR. 354 tests (353 pass,
1 skip) on the development host; Bandit findings unchanged, 10 LOW
reviewed, no unreviewed. Windows retest required.

The executable digest is a cache-invalidation fingerprint, not a signature,
trust assertion, full native dependency audit or protection against all
concurrent local tampering. DLLs and language data are not authenticated.
The preceding Linux synthetic timing predates this fingerprint change;
actual performance needs remeasurement.
