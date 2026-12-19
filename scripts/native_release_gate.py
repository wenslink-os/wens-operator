"""Source-distribution gate and limited external-runtime advisory inventory."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import zipfile
import zlib
import pyexpat

PYTHON_MIN = (3, 14, 11)
OPENSSL_MIN = (3, 5, 10)
NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0"
TEXT_SUFFIXES = {".md", ".py", ".ps1", ".txt", ".json", ".rst", ".yml", ".yaml", ".toml"}
TEXT_NAMES = {".gitattributes", ".gitignore", "LICENSE"}
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024


def version_tuple(value):
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Unrecognized version: " + value)
    return tuple(map(int, value.split(".")))


def openssl_version(description, number):
    """Verify OpenSSL 3's text and packed-number forms independently.

    CPython exposes the historical five-field tuple; e.g. OpenSSL 3.5.10
    is (3, 5, 0, 10, 0), not (3, 5, 10, ...).
    """
    match = re.fullmatch(r"OpenSSL (\d+\.\d+\.\d+)(?: +\d{1,2} [A-Za-z]{3} \d{4})?", description)
    if not match or type(number) is not int or not 0 <= number <= 0xffffffff:
        raise ValueError("Unrecognized stable OpenSSL runtime version")
    observed = version_tuple(match.group(1))
    # OpenSSL 3 packs major/minor/patch as 0xMNN00PP0.
    packed = ((number >> 28) & 15, (number >> 20) & 255, (number >> 4) & 255)
    if observed[0] != 3 or observed != packed or number & 0x000ff00f:
        raise ValueError("OpenSSL text and packed version disagree or are not stable OpenSSL 3")
    return match.group(1)


def runtime():
    import tkinter
    tcl = tkinter.Tcl()
    return {
        "platform": sys.platform,
        "machine": platform.machine(),
        "bits": 64 if sys.maxsize > 2**32 else 32,
        "implementation": platform.python_implementation(),
        "gil_enabled": getattr(sys, "_is_gil_enabled", lambda: True)(),
        "python": platform.python_version(),
        "openssl": openssl_version(ssl.OPENSSL_VERSION, ssl.OPENSSL_VERSION_NUMBER),
        "openssl_version_info": list(ssl.OPENSSL_VERSION_INFO),
        "openssl_version_number": hex(ssl.OPENSSL_VERSION_NUMBER),
        "openssl_description": ssl.OPENSSL_VERSION,
        "expat": ".".join(map(str, pyexpat.version_info)),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "zlib_ng": getattr(zlib, "ZLIBNG_VERSION", None),
        "tcl": tcl.eval("info patchlevel"),
    }


def validate_runtime(info):
    if (info["platform"] != "win32" or info["machine"].upper() not in {"AMD64", "X86_64"}
            or info["bits"] != 64 or info["implementation"] != "CPython" or not info["gil_enabled"]):
        raise ValueError("Requires standard GIL-enabled Windows x64 CPython")
    py = version_tuple(info["python"])
    tls = version_tuple(info["openssl"])
    if py[:2] != PYTHON_MIN[:2] or py < PYTHON_MIN:
        raise ValueError("Requires Python 3.14.11 or newer 3.14 security patch from python.org")
    if not info["openssl_description"].startswith("OpenSSL ") or tls[:2] != (3, 5) or tls < OPENSSL_MIN:
        raise ValueError("Requires OpenSSL 3.5.10 or newer 3.5 LTS patch")
    for key, minimum in (("expat", (2, 11, 0)), ("zlib_ng", (2, 2, 5)), ("tcl", (9, 0, 5))):
        if not info.get(key) or version_tuple(info[key]) < minimum:
            raise ValueError("External runtime missing reviewed baseline: " + key)


def inspect_source_zip(path):
    total = 0
    seen = set()
    entries = []
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            name = member.filename
            parts = name.rstrip("/").split("/")
            if ("\\" in name or ":" in name or not parts or parts[0] != "WENS-Operator"
                    or any(not p or p in {".", ".."} or p.endswith((" ", ".")) or any(ord(c) < 32 for c in p) for p in parts)
                    or name.startswith("/") or (member.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("Unsafe ZIP path: " + name)
            if member.is_dir():
                continue
            folded = name.casefold()
            if folded in seen:
                raise ValueError("Duplicate ZIP path: " + name)
            seen.add(folded)
            leaf = PurePosixPath(name).name
            if leaf not in TEXT_NAMES and PurePosixPath(leaf).suffix.lower() not in TEXT_SUFFIXES:
                raise ValueError("Non-source file in release: " + name)
            total += member.file_size
            if member.file_size > MAX_FILE or total > MAX_TOTAL:
                raise ValueError("Source ZIP size limit exceeded")
            data = archive.read(member)
            if b"\0" in data or data.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04")):
                raise ValueError("Binary disguised as source: " + name)
            data.decode("utf-8")
            entries.append({"path": name, "sha256": hashlib.sha256(data).hexdigest()})
    for required in ("operator_core/__init__.py", "LICENSE", "requirements-windows-secure.txt",
                     "scripts/install-source-windows.ps1", "scripts/start-source-windows.ps1"):
        if "wens-operator/" + required.casefold() not in seen:
            raise ValueError("Required source file missing: " + required)
    return {"distribution": "source_only", "bundled_native_files": 0, "files": entries}


def nvd_query(vendor, product, version, opener=urllib.request.urlopen):
    version_tuple(version)
    cpe = f"cpe:2.3:a:{vendor}:{product}:{version}:*:*:*:*:*:*:*"
    params = {"cpeName": cpe, "isVulnerable": "", "resultsPerPage": 2000}
    url = NVD + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "WENS-Operator-Native-Audit/1.1.11"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    rows = data["vulnerabilities"]
    if data["totalResults"] != len(rows) or data["startIndex"] != 0:
        raise ValueError("Incomplete NVD response")
    ids = sorted({r["cve"]["id"] for r in rows})
    return {"cpe": cpe, "query": url, "cve_ids": ids, "result": "matches" if ids else "no_indexed_matches"}


def audit_runtime(info, query=nvd_query, pause=time.sleep):
    results = []
    for vendor, product, key in (("python", "python", "python"), ("openssl", "openssl", "openssl"),
                                  ("libexpat_project", "libexpat", "expat")):
        if results:
            pause(7)
        try:
            results.append(dict(query(vendor, product, info[key]), component=key))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            results.append({"component": key, "result": "unavailable", "error": str(exc)})
    return {
        "scope": "CPE-based NVD queries for externally installed CPython, OpenSSL and Expat only; no results is not proof of security",
        "queried_utc": datetime.now(timezone.utc).isoformat(),
        "results": results,
        "unresolved_external_components": ["zlib-ng", "Tcl/Tk", "bzip2", "libffi", "XZ/liblzma",
                                           "libmpdec", "Pillow embedded libraries", "Microsoft runtime"],
        "gate_passed": all(r["result"] == "no_indexed_matches" for r in results),
    }


def native_sbom(info):
    components = []
    for key, name in (("python", "CPython"), ("openssl", "OpenSSL"), ("expat", "Expat"),
                      ("zlib_ng", "zlib-ng"), ("tcl", "Tcl")):
        components.append({"type": "library", "name": name, "version": info[key], "scope": "required",
                           "properties": [{"name": "wens:distribution", "value": "external_not_bundled"},
                                          {"name": "wens:evidence", "value": "observed_runtime"}]})
    return {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
            "metadata": {"properties": [{"name": "wens:scope", "value": "External runtime observation, partial; no native files shipped"}]},
            "components": components}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-only", action="store_true")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    info = runtime()
    print(json.dumps(info, indent=2), flush=True)
    validate_runtime(info)
    if args.runtime_only:
        return 0
    if args.archive is None:
        parser.error("--archive is required for a distribution audit")
    args.output.mkdir(parents=True, exist_ok=True)
    report = inspect_source_zip(args.archive)
    write_json(args.output / "source-native-inventory.json", report)
    write_json(args.output / "external-native-sbom.json", native_sbom(info))
    advisory = audit_runtime(info)
    write_json(args.output / "external-native-audit.json", advisory)
    print(json.dumps({"runtime": info, "bundled_native_files": 0, "advisory_gate_passed": advisory["gate_passed"]}, indent=2))
    return 0 if advisory["gate_passed"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print("Native release gate failed: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
