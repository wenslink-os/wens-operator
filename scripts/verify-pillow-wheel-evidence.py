"""Compare the pinned official wheel to reported installed artifacts, without executing it."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import struct
import sys
import time
import zipfile

from native_release_gate import PILLOW_CPE, query_checked, nvd_query

WHEEL_NAME = "pillow-13.0.0-cp314-cp314-win_amd64.whl"
WHEEL_SHA256 = "f7cbb7a64e7ec664775195e4f81923bc8a93d9451b963f844e59118f63147a7a"
MAX_WHEEL = 32 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_EVIDENCE = 16 * 1024 * 1024
METADATA = "pillow-13.0.0.dist-info/"
SBOM_PATH = METADATA + "sboms/pillow-13.0.0.cdx.json"
NATIVE_SUFFIXES = {".pyd", ".dll", ".exe", ".so", ".dylib"}
# Documented NVD identities, not inferred from names. Other optional
# components remain unresolved rather than guessing an identifier.
PYTHON_VENDOR_SBOM = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe.spdx.json"
# Exact Windows installer reference values from the PSF SPDX document.
# Not assertions about the user's installed native files.
PYTHON_VENDOR_CPE = (
    ("bzip2", "bzip", "bzip2", "1.0.8"),
    ("libffi", "libffi_project", "libffi", "3.4.4"),
    ("xz", "tukaani", "xz", "5.2.5"),
    ("tcl/tk", "tcl_tk", "tcl_tk", "9.0.5.0"),
    ("mpdecimal", "bytereef", "mpdecimal", "4.0.0"),
    ("zlib-ng", "zlib-ng", "zlib-ng", "2.2.5"),
    ("zstd", "facebook", "zstandard", "1.6.0"),
)
SBOM_CPE = {
    "HarfBuzz": next((v, p) for v, p, k in PILLOW_CPE if k == "harfbuzz"),
    "Little CMS 2": next((v, p) for v, p, k in PILLOW_CPE if k == "littlecms2"),
    "FriBiDi": ("gnu", "fribidi"),
}


def bounded_read(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Input exceeds size bound")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(data):
    return {"bytes": len(data), "sha256": sha(data)}


def pe_imports(data):
    """Bounded PE32+ x64 normal/delay-import names; no program execution."""
    def unpack(fmt, offset):
        size = struct.calcsize(fmt)
        if offset < 0 or offset + size > len(data):
            raise ValueError("Truncated PE data")
        return struct.unpack_from(fmt, data, offset)

    if data[:2] != b"MZ":
        raise ValueError("Missing DOS signature")
    pe, = unpack("<I", 0x3c)
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("Missing PE signature")
    machine, count, _, _, _, opt_size, _ = unpack("<HHIIIHH", pe + 4)
    opt = pe + 24
    magic, = unpack("<H", opt)
    if machine != 0x8664 or magic != 0x20b or not 1 <= count <= 96 or opt_size < 112:
        raise ValueError("Expected x64 PE32+")
    if opt + opt_size + 40 * count > len(data):
        raise ValueError("Truncated section table")
    directory_count, = unpack("<I", opt + 108)
    if directory_count > (opt_size - 112) // 8:
        raise ValueError("Truncated data directories")
    sections = []
    for index in range(count):
        entry = opt + opt_size + 40 * index
        _, rva, raw_size, raw = unpack("<IIII", entry + 8)
        if raw_size and (raw + raw_size > len(data) or rva + raw_size > 2**32):
            raise ValueError("Invalid section range")
        sections.append((rva, raw_size, raw))

    def locate(rva, size):
        matches = [(raw + rva - start, raw + length)
                   for start, length, raw in sections
                   if start <= rva and rva + size <= start + length]
        if len(matches) != 1:
            raise ValueError("Unmapped or ambiguous PE RVA")
        return matches[0]

    def name_at(rva):
        offset, end = locate(rva, 1)
        stop = data.find(b"\0", offset, min(end, offset + 512))
        if stop <= offset:
            raise ValueError("Invalid DLL name")
        name = data[offset:stop].decode("ascii")
        if any(not 32 <= ord(c) < 127 for c in name):
            raise ValueError("Invalid DLL name characters")
        return name.lower()

    def imports(index, width, name_index, delay=False):
        if directory_count <= index:
            return []
        rva, size = unpack("<II", opt + 112 + 8 * index)
        if not rva and not size:
            return []
        if not rva or size < width or size > width * 4096:
            raise ValueError("Invalid import table size")
        names = set()
        for delta in range(0, size - width + 1, width):
            offset, _ = locate(rva + delta, width)
            fields = unpack("<" + "I" * (width // 4), offset)
            if not any(fields):
                return sorted(names)
            if delay and fields[0] != 1:
                raise ValueError("Unsupported delay descriptor attributes")
            names.add(name_at(fields[name_index]))
        raise ValueError("Unterminated import table")

    return {"imports": imports(1, 20, 3), "delay_imports": imports(13, 32, 1, True)}


def wheel_rows(data):
    """Only run after the exact public wheel digest has been checked."""
    result = {}
    with zipfile.ZipFile(io.BytesIO(data)) as wheel:
        seen = set()
        total = 0
        for item in wheel.infolist():
            path = item.filename
            parts = path.rstrip("/").split("/")
            if ("\\" in path or ":" in path or any(p in {"", ".", ".."} for p in parts)
                    or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("Unsafe wheel path")
            folded = path.casefold()
            if folded in seen:
                raise ValueError("Duplicate wheel path")
            seen.add(folded)
            total += item.file_size
            if total > MAX_TOTAL or item.file_size > MAX_WHEEL:
                raise ValueError("Wheel member size bound exceeded")
            if item.is_dir():
                continue
            native = PurePosixPath(path).suffix.lower() in NATIVE_SUFFIXES
            notice = path.startswith(METADATA) and any(
                token in path.lower() for token in ("license", "notice", "copying"))
            sbom = path.startswith(METADATA + "sboms/")
            if not (native or notice or sbom):
                continue
            member = wheel.read(item)
            row = fingerprint(member)
            if native:
                row["kind"] = "native"
                if PurePosixPath(path).suffix.lower() in {".pyd", ".dll", ".exe"}:
                    try:
                        row["pe"] = pe_imports(member)
                    except (ValueError, UnicodeError) as exc:
                        row["pe_error"] = str(exc)
                else:
                    row["pe_error"] = "Unsupported non-PE native format"
            elif sbom:
                row["kind"] = "sbom"
                row["document"] = json.loads(member)
            else:
                row["kind"] = "notice"
            result[path] = row
    if SBOM_PATH not in result or not any(r["kind"] == "native" for r in result.values()):
        raise ValueError("Required wheel evidence absent")
    return result


def compare_rows(rows, evidence):
    if evidence.get("platform") != "win32" or evidence.get("machine", "").upper() not in {"AMD64", "X86_64"}:
        raise ValueError("Expected Windows x64 evidence")
    candidates = [d for d in evidence["distributions"] if d.get("name", "").lower() == "pillow"]
    if len(candidates) != 1 or candidates[0].get("version") != "13.0.0":
        raise ValueError("Expected one Pillow 13.0.0 distribution")
    p = candidates[0]
    if p.get("record_available") is not True or p.get("embedded_sboms_truncated") is not False:
        raise ValueError("Incomplete installed inventory")
    observed = {}
    for category, kind in (("native_files", "native"), ("notice_files", "notice"), ("embedded_sboms", "sbom")):
        for row in p[category]:
            path = row["path"]
            if path in observed:
                raise ValueError("Duplicate reported path")
            observed[path] = dict(row, kind=kind)
    matches, discrepancies = [], []
    for path in sorted(rows.keys() | observed.keys()):
        a, b = rows.get(path), observed.get(path)
        if a is None or b is None:
            discrepancies.append({"path": path, "reason": "Missing from wheel or installed inventory"})
        elif any(a.get(key) != b.get(key) for key in ("kind", "bytes", "sha256")) or "error_type" in b:
            discrepancies.append({"path": path, "reason": "File evidence mismatch"})
        elif a["kind"] == "sbom" and a["document"] != b.get("document"):
            discrepancies.append({"path": path, "reason": "SBOM content mismatch"})
        else:
            matches.append(path)
    return matches, discrepancies


def review_components(document):
    if document.get("bomFormat") != "CycloneDX" or not isinstance(document.get("components"), list):
        raise ValueError("Expected CycloneDX component list")
    components = []
    seen = set()
    for c in document["components"]:
        name, ref = c["name"], c["bom-ref"]
        if not isinstance(name, str) or not isinstance(ref, str) or ref in seen:
            raise ValueError("Invalid or duplicate component")
        seen.add(ref)
        components.append({"name": name, "ref": ref, "version": c.get("version"), "scope": c.get("scope"),
                           "licenses": c.get("licenses", []),
                           "state": "vendor_claim_not_linkage_proof"})
    return components


def audit_claims(components, query=nvd_query, pause=time.sleep):
    results = []
    for name, (vendor, product) in SBOM_CPE.items():
        matching = [c for c in components if c["name"] == name]
        if len(matching) != 1 or not matching[0]["version"]:
            results.append({"component": name, "result": "unavailable"})
            continue
        if any("attempts" in row for row in results):
            pause(7)
        version = matching[0]["version"]
        row = query_checked(query, vendor, product, version, pause)
        results.append(dict(row, component=name, version=version, evidence="pinned_wheel_sbom_claim"))
    return results


def python_vendor_claims(runtime, advisory=False, query=nvd_query, pause=time.sleep):
    if runtime.get("python") != "3.14.11":
        raise ValueError("Expected CPython 3.14.11 runtime evidence for this review")
    rows = []
    for name, vendor, product, version in PYTHON_VENDOR_CPE:
        row = {"component": name, "vendor": vendor, "product": product,
               "version": version, "source": PYTHON_VENDOR_SBOM,
               "evidence": "vendor_installer_sbom_claim_not_installed_linkage"}
        if advisory:
            if rows:
                pause(7)
            row.update(query_checked(query, vendor, product, version, pause))
        rows.append(row)
    return rows


def verify(wheel, evidence, advisory=False):
    if wheel.name != WHEEL_NAME:
        raise ValueError("Unexpected wheel filename")
    data = bounded_read(wheel, MAX_WHEEL)
    if sha(data) != WHEEL_SHA256:
        raise ValueError("Official pinned wheel SHA256 mismatch")
    rows = wheel_rows(data)
    observed = json.loads(bounded_read(evidence, MAX_EVIDENCE).decode("utf-8-sig"))
    matches, discrepancies = compare_rows(rows, observed)
    doc = rows[SBOM_PATH]["document"]
    components = review_components(doc)
    imports = [{"path": path, **{k: row[k] for k in ("pe", "pe_error") if k in row}}
               for path, row in rows.items() if row["kind"] == "native"]
    consistent = not discrepancies
    runtime = observed.get("runtime", {})
    pillow_advisories = audit_claims(components) if advisory and consistent else []
    if advisory and consistent and pillow_advisories:
        time.sleep(7)
    python_claims = python_vendor_claims(runtime, advisory and consistent)
    return {"wheel": WHEEL_NAME, "wheel_sha256": WHEEL_SHA256,
            "wheel_digest_verified": True, "reported_artifacts_match": consistent,
            "matched_paths": matches, "discrepancies": discrepancies, "pe_import_tables": imports,
            "sbom_components": components, "sbom_claim_advisories": pillow_advisories,
            "cpython_vendor_claims": python_claims,
            "sqlite_observed": observed.get("runtime", {}).get("sqlite"),
            "scope": "Pinned wheel bytes compared with supplied report; PE imports are direct/delay names only, not static or dynamically loaded library proof",
            "audit_complete": False, "binary_redistribution_cleared": False,
            "runtime_release_gate_overridden": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wheel", required=True, type=Path)
    p.add_argument("--evidence", required=True, type=Path)
    p.add_argument("--advisories", action="store_true")
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    try:
        report = verify(args.wheel, args.evidence, args.advisories)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"wheel_digest_verified": True,
                          "reported_artifacts_match": report["reported_artifacts_match"],
                          "audit_complete": False, "report": str(args.output)}, indent=2))
        return 0 if report["reported_artifacts_match"] else 1
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        print("Wheel verification failed: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
