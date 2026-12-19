# Build dependency remediation (v1.1.6)

## Incident

Tagged Windows release run [50482240055](https://github.com/wenslink-os/wens-operator/actions/runs/50482240055) built and smoke-tested the installer but failed its resolved dependency audit. The audit log reported 12 known vulnerabilities in one distribution. The submitted SBOM excerpt identified pip archive/install advisories, and the inventory showed pip==25.0.1. The visible advisory rows include a duplicate identifier, so the seven visible rows are not a complete independent count of the 12 reported findings. The failed release was not published.

## Changes

- Bootstrap the selected interpreter with pip==26.3.1, using the published PyPI wheel SHA-256 in requirements-build-bootstrap.txt, HTTPS PyPI index, binary-only installation, no dependencies and hash enforcement. Verify the installed version in a fresh interpreter. A bootstrap failure stops the build.
- Apply the bootstrap before Windows build dependencies, optional source installation dependencies, and scanner dependencies. The temporary audit tool environment is separate; the audit does not modify the target build environment.
- Add the actual resolved Windows build environment audit to normal CI, before its installer-artifact upload. Both normal CI and tagged releases preserve audit evidence even when the audit fails.
- Keep pip in the full build-environment audit, including the inventory from pip freeze --all. Do not skip advisory IDs, relax strict mode, or bypass the draft release dependency/provenance gates.
- Keep the v1.1.5 tag intact; use v1.1.6 for the remediation.

The bootstrap pin is for pip only, not a fully hash-locked build dependency graph. Existing installed distributions are checked for version, not authenticated byte-for-byte. Fresh CI environments and a live audit remain required. This update is not trusted Authenticode signing or an independent security assessment.

## References

- [pip 26.3.1 on PyPI, wheel SHA-256 and provenance](https://pypi.org/project/pip/26.3.1/)
- [pip release notes](https://pip.pypa.io/en/stable/news/)
- [PYSEC-2026-3721, fix in pip 26.2](https://osv.dev/vulnerability/PYSEC-2026-3721)

## Local validation

The pinned pip wheel was downloaded, its hash enforced and the resulting pip 26.3.1 version verified in a disposable Linux Python 3.12 environment. All 220 unit tests passed, including seven new build-bootstrap regressions. The unfiltered Bandit scan retained exactly the ten previously reviewed LOW findings. All three workflow YAML documents parsed successfully.

A live advisory lookup using pip-audit 2.10.1 compared all 13 exact distribution versions from the user's Windows inventory, changing only pip. The old list returned exit 1 with 12 findings in pip (six distinct advisory IDs); the updated list returned exit 0, zero known vulnerabilities and 13 SBOM components. The raw evidence is in [audit-116](audit-116/). The local inventory lookup used strict mode with --no-deps --disable-pip because Windows-only wheels cannot be installed on this Linux runner. It is a version-inventory comparison, not a new Windows build. The production audit still scans the actual resolved Windows environment using --strict --path, without ignoring any vulnerability.

The Windows packaging job, complete resolved Windows dependency audit, tagged build, installer provenance and trusted signing require separate verification. A clean audit is time-specific and is not proof that there are no undiscovered vulnerabilities.
