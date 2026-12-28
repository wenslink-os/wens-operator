# Governance

This document describes how WENS Operator is run today. It is a small, new project, and this page does not claim more structure than exists.

## Ownership and roles

- **Owner:** WENSLink Private Limited holds the copyright. The code is released under the [MIT License](LICENSE).
- **Maintainer:** the project has one maintainer, who works through the [wenslink-os](https://github.com/wenslink-os) GitHub account. The maintainer reviews and merges changes, publishes releases and sets the roadmap.
- **Security contact:** the maintainer receives and handles security reports. No separate security lead has been appointed.
- **Contributors:** anyone who opens an issue or a pull request. Contributing does not give write access.

There is no steering committee and no second maintainer. No successor has been named if the maintainer becomes unavailable. The MIT License lets anyone fork and continue the work.

## How decisions are made

The maintainer makes the final decision on features, design and releases. Proposals and objections are welcome as GitHub issues, except for security reports, which follow the [security policy](SECURITY.md).

These principles guide decisions:

- Actions stay limited to a reviewed allowlist and need the user's explicit approval.
- Documentation states what was measured or observed, and names what is still unverified.
- A smaller feature with a checkable result is preferred over a broader one without it.

## How changes are accepted

- Changes are proposed as pull requests against `main`.
- The core test workflow runs on every push and pull request. The security workflow, which audits optional dependencies and runs a static scan, runs on every push to `main`.
- A failing security check is fixed at its cause. Checks are not weakened and advisories are not ignored to make a result pass.
- A change to a source file covered by the static review needs that file to be reviewed again.
- Some code and documentation is written with AI coding assistants. The maintainer is responsible for every merged change, however it was written.

## How releases are made

- A version tag starts the release workflow. It runs the tests, the static review gate and the dependency audits, then prepares checksums, dependency reports and a build provenance attestation.
- If those steps pass, the workflow creates a draft release. The maintainer publishes it by hand.
- Current releases are source only and are not code signed. See the [code signing policy](docs/CODE_SIGNING.md).

## Becoming a maintainer

There is no fixed process yet. The maintainer may invite someone who has made useful, careful contributions over time. Any new maintainer or security lead will be named in this file.

## Changing this document

Changes to governance are made by pull request, so that the history stays public.
