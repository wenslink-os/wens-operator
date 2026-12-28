# Security policy

## Supported versions

Only the latest published release receives security fixes. As of 28 December 2026 that is v1.1.11. Fixes are made on `main` and shipped in the next release; older releases are not patched. Unreleased code, including release candidate branches, is not supported for use.

## Reporting a vulnerability

Report security issues privately to the repository maintainer using GitHub's private vulnerability reporting once enabled. Open the repository's [Security page](https://github.com/wenslink-os/wens-operator/security) and choose **Report a vulnerability**. If that button is not shown, private reporting is not enabled yet: open an issue that only asks for a private contact, and do not describe the problem there. Avoid including secrets or personal data in issue reports.

A useful report includes:

- the WENS Operator version or commit, the operating system version and the Python version
- the steps that reproduce the problem, using test data only
- what happened, what you expected, and what an attacker could gain

## What happens after a report

1. The maintainer confirms receipt and tries to reproduce the problem.
2. If it is confirmed, the fix is prepared privately where possible, with a test that covers it.
3. The fix is released, and a GitHub security advisory describes the affected versions. Reporters are credited if they wish.
4. If it is not accepted, the maintainer explains why.

The project has one maintainer, so no fixed response time is promised. There is no bug bounty. Please allow a reasonable time for a fix before publishing details. See [Governance](GOVERNANCE.md) for who is responsible.

A problem in a third-party package should be reported to that package's own project. Please also tell us if WENS Operator is affected by it.

## Safe use

Only use WENS Operator for non-sensitive test tasks under your own account. Do not run as administrator. Review every plan before applying it. There is no generic shell executor, persistent microphone, or network model routing. Optional desktop OCR captures the selected foreground client area locally; optional voice recording is explicitly initiated and time-limited. URL opening sends data to the browser; never approve a URL you do not trust.

## Known limits

The workspace directory must be private and trusted. An OS-backed non-blocking lock serializes supported mutating operations. Untrusted local filesystem modification, malicious race conditions and crash recovery are not supported. Receipts are hash chained but not signed, and note creation and receipt persistence are not atomic across crashes. Rollback is limited and not crash-atomic. Do not rely on it for valuable data. No independent security audit has been completed.

Desktop input is deliberately restricted to Notepad and Calculator. Foreground checks and pointer failsafe are best-effort; there is an unavoidable race between checking focus and sending input. Never use the prototype for credentials, payments, destructive tasks, or sensitive documents. OCR can misrecognize labels; newly visible text is only an observed postcondition, not proof of a business outcome. A partially executed action is marked uncertain and is not automatically repeated.

## Reviews and signing

See [Security review](docs/SECURITY_AUDIT_110.md) and [Code signing policy](docs/CODE_SIGNING.md). The static review is not independent certification.
