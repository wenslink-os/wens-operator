"""Read-only component mapping for frozen Windows binaries and notice evidence.

A filename hint is never a verified origin. Exact matching hashes identify a
local source copy, not its legal redistribution rights or every embedded library.
"""
from __future__ import annotations

import hashlib
import re
import ssl
import sys
import zlib
from pathlib import Path, PurePosixPath

NATIVE_SUFFIXES = {".exe", ".dll", ".pyd"}
MICROSOFT = re.compile(
    r"^(?:api-ms-win-.*|ext-ms-win-.*|ucrtbase|vcruntime\d+.*|msvcp\d+.*|"
    r"mfc\d+.*|concrt\d+.*|vccorlib\d+.*|atl\d+.*|vcamp\d+.*)\.dll$", re.I
)
MS_REFERENCE = "https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files"
CPYTHON_REFERENCE = "https://github.com/python/cpython/blob/v3.12.10/PCbuild/get_externals.bat"


def digest_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def native_name(name):
    return PurePosixPath(str(name).replace("\\", "/")).name.casefold()


def runtime_versions():
    versions = {
        "cpython": ".".join(str(n) for n in sys.version_info[:3]),
        "openssl": ssl.OPENSSL_VERSION,
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
    }
    try:
        import pyexpat
        versions["expat"] = pyexpat.EXPAT_VERSION
    except ImportError:
        versions["expat"] = None
    try:
        import tkinter
        versions["tcl"] = tkinter.Tcl().eval("info patchlevel")
    except Exception:
        versions["tcl"] = None
    return versions


def source_index(names, distributions, site, base, system=None):
    """Index hashes only of relevant local candidates, never absolute paths."""
    wanted = {native_name(name) for name in names}
    result = {}
    seen = set()

    def add(path, root, component, version, origin):
        path = Path(path)
        if native_name(path.name) not in wanted or path.is_symlink() or not path.is_file():
            return
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()):
            return
        rel = resolved.relative_to(root.resolve()).as_posix()
        key = (component, origin, rel)
        if key in seen:
            return
        seen.add(key)
        entry = {"component": component, "version": version, "origin": origin,
                 "relative_path": rel, "sha256": digest_file(resolved)}
        result.setdefault(native_name(path.name), []).append(entry)

    for dist in distributions:
        for member in dist.files or ():
            if native_name(member.name) in wanted:
                add(dist.locate_file(member), site, dist.metadata["Name"], dist.version,
                    "python_distribution")
    # CPython's Windows native libraries live in the installation root or DLLs.
    for folder in (base, base / "DLLs", base / "tcl" / "bin"):
        if folder.is_dir():
            for path in folder.iterdir():
                add(path, base, "CPython runtime distribution",
                    ".".join(str(n) for n in sys.version_info[:3]), "python_runtime")
    if system and system.is_dir():
        for name in sorted(wanted):
            if MICROSOFT.fullmatch(name):
                add(system / name, system, "Microsoft Windows runtime", None, "windows_system32")
    return result


def pe_metadata(data):
    """Parse version resources without executing the binary."""
    try:
        import pefile
        pe = pefile.PE(data=data, fast_load=True)
        try:
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
            result = {}
            for value in getattr(pe, "VS_FIXEDFILEINFO", ()) or ():
                for field in ("FileVersion", "ProductVersion"):
                    ms, ls = getattr(value, field + "MS"), getattr(value, field + "LS")
                    result[field] = ".".join(str(v) for v in (ms >> 16, ms & 65535, ls >> 16, ls & 65535))
            for group in getattr(pe, "FileInfo", ()) or ():
                for item in group:
                    for table in getattr(item, "StringTable", ()) or ():
                        for key, value in table.entries.items():
                            key = key.decode("utf-8", "replace") if isinstance(key, bytes) else str(key)
                            if key in {"CompanyName", "ProductName", "OriginalFilename", "FileVersion", "ProductVersion"}:
                                value = value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
                                result.setdefault(key, value[:240])
            return result
        finally:
            pe.close()
    except Exception:
        return {}


def map_native(path, digest, sources, versions, pe=None):
    name = native_name(path)
    matches = [s for s in sources.get(name, ()) if s["sha256"] == digest]
    record = {
        "path": path.replace("\\", "/"), "sha256": digest,
        "source_matches": matches, "pe_version_metadata": pe or {},
        "component_hint": None, "version_hint": None,
        "status": "source_matched" if matches else "source_unresolved",
        "license_evidence": [], "manual_review_required": True,
    }
    if name in {"wens-operator.exe"} or name.startswith("wens-operator-setup-"):
        record.update(component_hint="WENS Operator + PyInstaller bootloader",
                      status="generated_executable_review_required",
                      license_evidence=["WENS Operator LICENSE", "PyInstaller upstream COPYING and bootloader exception"])
    elif MICROSOFT.fullmatch(name):
        record.update(component_hint="Microsoft runtime DLL", status="microsoft_redistribution_unverified",
                      license_evidence=[MS_REFERENCE])
    elif name in {"libcrypto-3.dll", "libssl-3.dll"}:
        record.update(component_hint="OpenSSL", version_hint=versions.get("openssl"),
                      status="runtime_license_review_required",
                      license_evidence=["upstream OpenSSL version-specific license", "CPython upstream license documentation"])
    elif name.startswith("libffi-"):
        record.update(component_hint="libffi", version_hint="3.4.4" if versions.get("cpython")=="3.12.10" else None,
                      status="runtime_license_review_required",
                      license_evidence=["CPython upstream license documentation", CPYTHON_REFERENCE])
    elif name == "zlib1.dll" or name == "zlib.pyd":
        record.update(component_hint="zlib", version_hint=versions.get("zlib"),
                      status="runtime_license_review_required", license_evidence=["CPython upstream license documentation"])
    elif name in {"tcl86t.dll", "tk86t.dll", "_tkinter.pyd"}:
        record.update(component_hint="Tcl/Tk", version_hint=versions.get("tcl"),
                      status="runtime_license_review_required", license_evidence=["local Tcl/Tk notice files"])
    elif name in {"_bz2.pyd", "_lzma.pyd", "pyexpat.pyd", "_decimal.pyd"}:
        hints={"_bz2.pyd":("bzip2","1.0.8"), "_lzma.pyd":("XZ Utils / liblzma","5.2.5"),
               "pyexpat.pyd":("Expat",versions.get("expat")), "_decimal.pyd":("libmpdec",None)}
        component, version = hints[name]
        if name in {"_bz2.pyd","_lzma.pyd"} and versions.get("cpython")!="3.12.10":
            version = None
        record.update(component_hint=component, version_hint=version,
                      status="embedded_component_review_required",
                      license_evidence=["CPython upstream license documentation and build references"])
    elif matches:
        record.update(component_hint=matches[0]["component"], version_hint=matches[0]["version"],
                      license_evidence=["matching local component notice inventory"])
        if any(s["component"].casefold()=="pillow" for s in matches):
            record["status"] = "embedded_component_review_required"
            record["license_evidence"] = ["Pillow wheel license and bundled-library notices"]
        if len({s["component"] for s in matches}) > 1:
            record["status"] = "ambiguous_source_review_required"
    return record


def native_summary(records):
    counts = {}
    for item in records:
        status = item["status"]
        counts[status] = counts.get(status, 0) + 1
    return {"native_file_count": len(records), "exact_source_matches": sum(bool(r["source_matches"]) for r in records),
            "status_counts": counts, "manual_review_required": True,
            "redistribution_clearance": "not_established"}
