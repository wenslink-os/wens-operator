# Security policy

Only use WENS Operator for non-sensitive test tasks under your own account. Do not run as administrator. Review every plan before applying it. There is no generic shell executor, persistent microphone, or network model routing. Optional desktop OCR captures the selected foreground client area locally; optional voice recording is explicitly initiated and time-limited. URL opening sends data to the browser; never approve a URL you do not trust.

The workspace directory must be private and trusted. An OS-backed non-blocking lock serializes supported mutating operations. Untrusted local filesystem modification, malicious race conditions and crash recovery are not supported. Receipts are hash chained but not signed, and note creation and receipt persistence are not atomic across crashes. Rollback is limited and not crash-atomic. Do not rely on it for valuable data. No independent security audit has been completed.

Report security issues privately to the repository maintainer using GitHub's private vulnerability reporting once enabled. Avoid including secrets or personal data in issue reports.

Desktop input is deliberately restricted to Notepad and Calculator. Foreground checks and pointer failsafe are best-effort; there is an unavoidable race between checking focus and sending input. Never use the prototype for credentials, payments, destructive tasks, or sensitive documents. OCR can misrecognize labels; newly visible text is only an observed postcondition, not proof of a business outcome. A partially executed action is marked uncertain and is not automatically repeated.

See [Security review](docs/SECURITY_AUDIT_110.md) and [Code signing policy](docs/CODE_SIGNING.md). The static review is not independent certification.
