# Security policy

Only use the v0.1 prototype for non-sensitive test tasks under your own account. Do not run as administrator. Review every plan before applying it. There is no generic shell executor, screen capture, persistent microphone, or network model routing. URL opening sends data to the browser; never approve a URL you do not trust.

The workspace directory must be private and trusted. Single-process operation only: concurrent access, malicious local filesystem modification, local race conditions and crash recovery are not supported. Receipts are hash chained but not signed, and note creation and receipt persistence are not atomic across crashes. Rollback is limited and not crash-atomic. Do not rely on it for valuable data. No independent security audit has been completed.

Report security issues privately to the repository maintainer using GitHub's private vulnerability reporting once enabled. Avoid including secrets or personal data in issue reports.
