"""Collect actual license files and frozen native-file evidence for a draft build."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import io
import os
import zipfile
import re
import shutil
import sys
import sysconfig
from pathlib import Path, PurePosixPath

from native_notices import (NATIVE_SUFFIXES, source_index, runtime_versions, map_native,
                            native_summary, pe_metadata)

MAX_NOTICE = 8 * 1024 * 1024
NOTICE_NAME = re.compile(r"^(licen[cs]e|copying|notice|copyright|authors|third[-_ ]?party)", re.I)
ROOT = Path(__file__).resolve().parent.parent
CODE_SUFFIXES = {".py", ".pyc", ".pyo", ".pyd", ".dll", ".exe", ".so", ".dylib",
                 ".bat", ".cmd", ".ps1", ".js", ".ts", ".c", ".cpp", ".h", ".whl", ".zip"}

def is_notice_member(member):
    if member.suffix.casefold() in CODE_SUFFIXES or "__pycache__" in member.parts:
        return False
    parts = [part.casefold() for part in member.parts]
    in_license_metadata = any(part.endswith(".dist-info") and parts[i+1:i+2] == ["licenses"]
                              for i,part in enumerate(parts))
    return bool(NOTICE_NAME.match(member.name) or in_license_metadata)

def is_text_notice(data):
    if not data or b"\x00" in data:
        return False
    # Reject executable/binary data, even when a file has a license-like name.
    if data.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04")):
        return False
    return all(byte >= 32 or byte in {9,10,12,13} for byte in data)

def upstream_notices(output, versions):
    root = ROOT / "docs" / "native-licenses"
    references = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    results = []
    for reference in references:
        name = reference["name"]
        if Path(name).name != name:
            raise ValueError("Invalid upstream reference path")
        path = root / name
        if hash_file(path) != reference["sha256"]:
            raise ValueError("Upstream notice integrity mismatch: " + name)
        if reference["component"] == "OpenSSL":
            applies = versions.get("openssl","").split()[0:2] == ["OpenSSL",reference["version"]]
        else:
            applies = versions.get("cpython") == "3.12.10"
        if applies:
            target = output / "upstream"
            target.mkdir(exist_ok=True)
            shutil.copyfile(path,target/name)
            results.append(dict(reference, scope="upstream reference; binary origin and rights require review"))
    return results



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
    data = resolved.read_bytes()
    if not is_text_notice(data):
        return None
    digest = hashlib.sha256(data).hexdigest()
    name = digest[:16] + "-" + safe_name(path.name)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / name).write_bytes(data)
    return {"name": name, "sha256": digest, "source_path": resolved.relative_to(root.resolve()).as_posix()}


def collect(output, app):
    site = Path(sysconfig.get_path("purelib")).resolve()
    base = Path(sys.base_prefix).resolve()
    output.mkdir(parents=True, exist_ok=False)
    packages = []
    missing = []
    distributions = list(metadata.distributions(path=[str(site)]))
    for dist in sorted(distributions,
                       key=lambda d: (d.metadata.get("Name", "").casefold(), d.version)):
        name = dist.metadata["Name"]
        if not name:
            raise ValueError("Distribution name missing")
        folder = "python/" + safe_name(name.casefold() + "-" + dist.version)
        dest = output / folder
        actual = []
        for member in dist.files or ():
            if is_notice_member(member):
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
        candidates.extend(p for p in tcl.rglob("*") if is_notice_member(p))
    for path in candidates:
        entry = store_notice(path, base, output / "runtime")
        if entry and entry not in runtime:
            runtime.append(entry)
    if not runtime:
        missing.append("CPython/Tcl/Tk runtime notices not found in base installation")
    versions = runtime_versions()
    upstream = upstream_notices(output, versions)
    if not any(r["component"] == "OpenSSL" for r in upstream):
        missing.append("Version-specific OpenSSL upstream notice not found")
    if not any(r["component"] == "CPython" for r in upstream):
        missing.append("Version-specific CPython upstream license documentation not found")
    paths = [path for path in sorted(app.rglob("*"))
             if path.is_file() and not path.is_symlink() and path.suffix.casefold() in NATIVE_SUFFIXES]
    system = Path(os.environ["SystemRoot"]) / "System32" if sys.platform == "win32" and os.environ.get("SystemRoot") else None
    sources = source_index([path.name for path in paths], distributions, site, base, system)
    native = [map_native(path.relative_to(app).as_posix(), hash_file(path), sources, versions,
                         pe_metadata(path.read_bytes())) for path in paths]
    if not native:
        raise ValueError("Frozen native file inventory is empty")
    report = {
        "scope": "All installed Python build-environment distributions; not proof each is shipped. "
                 "Native mappings match locally available source hashes and identify candidates; "
                 "embedded components and legal redistribution rights remain review items.",
        "python_runtime": sys.version.split()[0],
        "runtime_versions": versions,
        "upstream_runtime_notices": upstream,
        "native_review": native_summary(native),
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
             "Python package inventory includes build-only components. Native source matches are not legal clearance.",
             "Upstream runtime notices are version-bound reference documents.",
             "Pillow upstream license is included under python/. Review inventory.json and all original notices.",
             "Manual distribution review is REQUIRED before public release.", "",
             "Packages:", *(f"- {p['name']} {p['version']}: {len(p['notice_files'])} notice file(s)" for p in packages),
             "", "Missing detected notice files (review required):", *(f"- {m}" for m in missing)]
    (output / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report



MAX_ARCHIVE_MEMBER = 256 * 1024 * 1024


def append_installer_inventory(installer, archive, output, reader_factory=None):
    """Inspect the installer CArchive without executing or extracting it to disk.

    The app notice inventory is already embedded in payload.zip; the outer
    installer evidence is a checksum-bound sidecar, avoiding self-reference.
    """
    if reader_factory is None:
        from PyInstaller.archive.readers import CArchiveReader
        reader_factory = CArchiveReader
    inventory_bytes = (output / "inventory.json").read_bytes()
    inventory = json.loads(inventory_bytes)
    with zipfile.ZipFile(archive) as sidecar:
        if sidecar.read("inventory.json") != inventory_bytes:
            raise ValueError("App notice archive does not match frozen inventory")
        if "installer-native-inventory.json" in sidecar.namelist():
            raise ValueError("Installer evidence already exists")
        notice_members = [item for item in sidecar.infolist() if not item.is_dir()]
        if len({item.filename for item in notice_members}) != len(notice_members):
            raise ValueError("Duplicate notice sidecar path")
        expected_notices = {}
        for item in notice_members:
            if item.file_size > MAX_NOTICE:
                raise ValueError("Notice sidecar member exceeds limit")
            with sidecar.open(item) as stream:
                expected_notices["ThirdPartyNotices/"+item.filename] = hashlib.file_digest(stream,"sha256").hexdigest()
    reader = reader_factory(str(installer))
    payload_names = [name for name in reader.toc if name.replace("\\","/") == "payload.zip"]
    if len(payload_names) != 1:
        raise ValueError("Expected exactly one embedded installer payload")
    members = [name for name in reader.toc if PurePosixPath(name.replace("\\","/")).suffix.casefold() in NATIVE_SUFFIXES]

    def read_member(name):
        if not 0 <= reader.toc[name][2] <= MAX_ARCHIVE_MEMBER:
            raise ValueError("Installer archive member exceeds limit")
        data = reader.extract(name)
        if len(data) != reader.toc[name][2]:
            raise ValueError("Installer archive member size mismatch")
        return data

    # Confirm that the installer carries the exact native app payload and notice
    # inventory that were reviewed before the installer itself was built.
    expected = {item["path"]: item["sha256"] for item in inventory["frozen_native_files"]}
    with zipfile.ZipFile(io.BytesIO(read_member(payload_names[0]))) as payload:
        if payload.read("ThirdPartyNotices/inventory.json") != inventory_bytes:
            raise ValueError("Embedded app notice inventory mismatch")
        payload_notices = [item for item in payload.infolist() if not item.is_dir()
                           and item.filename.startswith("ThirdPartyNotices/")]
        if (len({item.filename for item in payload_notices}) != len(payload_notices) or
                {item.filename for item in payload_notices} != set(expected_notices)):
            raise ValueError("Embedded notice file list mismatch")
        for item in payload_notices:
            if item.file_size > MAX_NOTICE:
                raise ValueError("Embedded notice exceeds limit")
            with payload.open(item) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest() != expected_notices[item.filename]:
                    raise ValueError("Embedded app notice hash mismatch: "+item.filename)
        native_entries = [item for item in payload.infolist() if not item.is_dir() and
                          PurePosixPath(item.filename).suffix.casefold() in NATIVE_SUFFIXES]
        if len({item.filename for item in native_entries}) != len(native_entries):
            raise ValueError("Duplicate native payload path")
        if {item.filename for item in native_entries} != set(expected):
            raise ValueError("Embedded app native file list mismatch")
        for item in native_entries:
            if item.file_size > MAX_ARCHIVE_MEMBER:
                raise ValueError("Embedded app native file exceeds limit")
            with payload.open(item) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest() != expected[item.filename]:
                    raise ValueError("Embedded app native hash mismatch: "+item.filename)

    site = Path(sysconfig.get_path("purelib")).resolve()
    base = Path(sys.base_prefix).resolve()
    distributions = list(metadata.distributions(path=[str(site)]))
    system = Path(os.environ["SystemRoot"])/"System32" if sys.platform=="win32" and os.environ.get("SystemRoot") else None
    sources = source_index(members, distributions, site, base, system)
    versions = inventory["runtime_versions"]
    records = []
    for name in sorted(members):
        data = read_member(name)
        records.append(map_native(name,hashlib.sha256(data).hexdigest(),sources,versions,pe_metadata(data)))
    if not records:
        raise ValueError("No native installer-layer archive members")
    digest = hash_file(installer)
    report = {
        "scope": "Installer outer executable and CArchive native members; embedded app native files verified separately.",
        "installer": map_native(installer.name,digest,{},versions,pe_metadata(installer.read_bytes())),
        "embedded_app_inventory_sha256": hashlib.sha256(inventory_bytes).hexdigest(),
        "embedded_app_native_hashes_verified": len(expected),
        "embedded_app_notice_hashes_verified": len(expected_notices),
        "installer_archive_native_files": records,
        "native_review": native_summary(records),
    }
    with zipfile.ZipFile(archive,"a",compression=zipfile.ZIP_DEFLATED) as sidecar:
        sidecar.writestr("installer-native-inventory.json",json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print(f"Installer notice evidence: {len(records)} outer native files, {len(expected)} app native hashes verified.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("app_directory", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--installer", type=Path, help="Append read-only installer-layer evidence after packaging")
    args = parser.parse_args()
    app = args.app_directory.resolve(strict=True)
    if not app.is_dir() or not (app / "WENS-Operator.exe").is_file():
        raise ValueError("Expected freshly built WENS Operator application directory")
    archive = args.archive.resolve()
    if archive.suffix.casefold() != ".zip" or archive.is_relative_to(app):
        raise ValueError("Notice ZIP must be outside the application directory")
    output = app / "ThirdPartyNotices"
    if args.installer:
        append_installer_inventory(args.installer.resolve(strict=True), archive, output)
        return
    report = collect(output, app)
    shutil.make_archive(str(archive.with_suffix("")), "zip", root_dir=output)
    print(f"Notice bundle: {len(report['packages'])} Python distributions; "
          f"{len(report['missing_detected_notice_files'])} missing detected notices; manual review required.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"Notice collection failed: {exc}")
