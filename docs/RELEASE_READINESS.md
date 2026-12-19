# v1.0.0 release readiness and security review

## Verified locally
- Unit suite: 172 tests on Linux.
- Managed process launch arguments, credentials and ownership: mocked regression tests.
- Refusal of unauthenticated managed inference, invalid GGUF, insufficient memory
  and cancellation: regression tests.
- Fixed-path app allowlist and recovery preview: regression tests.
- Planning benchmark: 300 previews; 0.190 ms median and 0.908 ms p95 in the
  recorded Linux workspace run. No model or desktop actions were executed.
  These numbers vary by hardware, filesystem and load.

## Security boundaries
- Local AI responses are untrusted proposals. The allowlisted workflow compiler
  validates them, and a fresh user approval is required before dispatch.
- Managed AI is an explicitly selected trusted external executable, not a
  sandbox. Name/header checks are not authenticity checks. Obtain the runtime
  and model from trusted sources and verify their hashes independently.
- Bind to loopback; no redirect or ambient HTTP proxy; ephemeral bearer key;
  verify rejection of unauthenticated inference. The key is inherited by the
  child process as an environment variable and not persisted by WENS Operator.
  A process with sufficient local access may still read the key or modify files.
- No automated application installation, arbitrary executable discovery,
  shell execution, escalation, submission or retry of uncertain actions.
- Application launches are dispatch only, and the additional Windows apps
  receive no automated input.
- Receipt hashes are not signatures. Local writable storage is a trust boundary.
- Normal shutdown stops the owned child, but abrupt termination may leave it
  running. The app never kills an unrelated server.
- No independent penetration test, signed binaries or supply-chain attestation.

## Target-machine release gates (not completed by this source build)
1. Run the Windows unit suite and installer build; check startup smoke report.
2. Start the managed CPU server using trusted runtime and known GGUF; confirm
   authenticated ready state, draft a natural-language request and approve it.
3. Stop managed server and check listener removal. Confirm external manual
   server is unaffected, and cancellation does not leave a started child.
4. Test each new fixed app launch, doctor and read-only recovery preview.
5. Test GPU mode with a compatible GPU binary and driver; independently observe
   actual offload and memory use. Do not claim acceleration from flags alone.
6. Verify GitHub Actions; create matching tag, review generated draft release
   artifacts and SHA-256, publish explicitly only after target tests.

References:
- https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
- https://pyinstaller.org/en/latest/common-issues-and-pitfalls.html
