"""Upgrade pip in the selected interpreter before installing build/audit dependencies."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements-build-bootstrap.txt"


def bootstrap():
    lines = [
        line.strip() for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    match = re.fullmatch(r"pip==([0-9]+\.[0-9]+\.[0-9]+) --hash=sha256:[0-9a-f]{64}", lines[0]) if len(lines) == 1 else None
    if match is None:
        raise ValueError("Expected one exact pip version and wheel SHA-256.")
    version = match.group(1)
    subprocess.run([
        sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check",
        "install", "--upgrade", "--no-deps", "--only-binary=:all:",
        "--require-hashes", "--index-url", "https://pypi.org/simple",
        "-r", str(REQUIREMENTS),
    ], check=True)
    # Use a fresh process so pip metadata is checked after the upgrade.
    actual = subprocess.run([
        sys.executable, "-c", "from importlib.metadata import version; print(version('pip'))",
    ], check=True, capture_output=True, text=True).stdout.strip()
    if actual != version:
        raise ValueError(f"Expected pip {version}; installed {actual!r}.")
    print(f"Verified bootstrap pip version: {actual}")


if __name__ == "__main__":
    try:
        bootstrap()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Build pip bootstrap failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
