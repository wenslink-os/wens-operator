"""Collect actual license files and frozen native-file evidence for a draft build."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import re
import shutil
import sys
import sysconfig
from pathlib import Path

MAX_NOTICE = 8 * 1024 * 1024
NOTICE_NAME = re.compile(r"^(licen[cs]e|copying|notice|copyright|authors|third[-_ ]?party)", re.I)


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:120]


def store_notice(path, root, destination):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return None
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()) or resolved.stat().st_size > MAX_NOTICE:
        return None
    digest = hash_file(resolved)
    name = digest[:16] + "-" + safe_name(path.name)
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(resolved, destination / name)
    return {"name": name, "sha256": digest}


def collect(output, app):
    site = Path(sysconfig.get_path("purelib")).resolve()
    base = Path(sys.base_prefix).resolve()
    output.mkdir(parents=True, exist_ok=False)
    packages = []
    missing = []
    for dist in sorted(metadata.distributions(path=[str(site)]),
                       key=lambda d: (d.metadata.get("Name", "").casefold(), d.version)):
        name = dist.metadata["Name"]
        if not name:
            raise ValueError("Distribution name missing")
        folder = "python/" + safe_name(name.casefold() + "-" + dist.version)
        dest = output / folder
        actual = []
        for member in dist.files or ():
            if NOTICE_NAME.match(member.name) or any(part.casefold() == "licenses" for part in member.parts):
                entry = store_notice(dist.locate_file(member), site, dest)
                if entry and entry not in actual:
                    actual.append(entry)
        package = {"name": name, "version": dist.version, "license_expression": dist.metadata.get("License-Expression"),
                   "license_metadata": dist.metadata.get("License"),
                   "license_classifiers": [value for value in dist.metadata.get_all("Classifier", [])
                                           if value.startswith("License ::")],
                   "notice_directory": folder, "notice_files": actual}
        packages.append(package)
        if not actual:
            missing.append(f"Python distribution: {name} {dist.version}")
    pillow = [p for p in packages if p["name"].casefold() == "pillow"]
    if len(pillow) != 1 or not any(
        b"Secret Labs AB" in (output / pillow[0]["notice_directory"] / n["name"]).read_bytes()
        and b"Permission to use, copy" in (output / pillow[0]["notice_directory"] / n["name"]).read_bytes()
        for n in pillow[0]["notice_files"]
    ):
        raise ValueError("Pillow upstream copyright/license text missing from notice bundle")

    runtime = []
    candidates = [base / "LICENSE.txt", base / "LICENSE", base / "LICENSE.rst"]
    tcl = base / "tcl"
    if tcl.is_dir():
        candidates.extend(p for p in tcl.rglob("*") if NOTICE_NAME.match(p.name) or p.name == "license.terms")
    for path in candidates:
        entry = store_notice(path, base, output / "runtime")
        if entry and entry not in runtime:
            runtime.append(entry)
    if not runtime:
        missing.append("CPython/Tcl/Tk runtime notices not found in base installation")
    native = [{"path": path.relative_to(app).as_posix(), "sha256": hash_file(path)}
              for path in sorted(app.rglob("*"))
              if path.is_file() and not path.is_symlink() and path.suffix.casefold() in {".exe", ".dll", ".pyd"}]
    if not native:
        raise ValueError("Frozen native file inventory is empty")
    report = {
        "scope": "All installed Python build-environment distributions; not proof each is shipped. "
                 "Native hashes inventory the frozen application, not a license mapping.",
        "python_runtime": sys.version.split()[0],
        "packages": packages, "runtime_notice_files": runtime,
        "frozen_native_files": native, "missing_detected_notice_files": missing,
        "manual_review_required": True,
        "manual_review_scope": [
            "Review all missing notices and verify license obligations for actually bundled files.",
            "Map native binaries to upstream components (including Pillow's bundled libraries, Python, Tcl/Tk and system libraries).",
            "Apply any source-disclosure or redistribution requirements before public release.",
            "Confirm PyInstaller exception applies; do not treat a package classifier as the full license."
        ]
    }
    (output / "inventory.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["WENS Operator - Third-party notices and review inventory",
             "These components are not authored by WENSLink. Original terms and copyright remain with their owners.",
             "Python package inventory includes build-only components. Native inventory is not a license mapping.",
             "Pillow upstream license is included under python/. Review inventory.json and all original notices.",
             "Manual distribution review is REQUIRED before public release.", "",
             "Packages:", *(f"- {p['name']} {p['version']}: {len(p['notice_files'])} notice file(s)" for p in packages),
             "", "Missing detected notice files (review required):", *(f"- {m}" for m in missing)]
    (output / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("app_directory", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    app = args.app_directory.resolve(strict=True)
    if not app.is_dir() or not (app / "WENS-Operator.exe").is_file():
        raise ValueError("Expected freshly built WENS Operator application directory")
    archive = args.archive.resolve()
    if archive.suffix.casefold() != ".zip" or archive.is_relative_to(app):
        raise ValueError("Notice ZIP must be outside the application directory")
    output = app / "ThirdPartyNotices"
    report = collect(output, app)
    shutil.make_archive(str(archive.with_suffix("")), "zip", root_dir=output)
    print(f"Notice bundle: {len(report['packages'])} Python distributions; "
          f"{len(report['missing_detected_notice_files'])} missing detected notices; manual review required.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"Notice collection failed: {exc}")
