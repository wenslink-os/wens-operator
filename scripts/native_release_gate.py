"""Source-distribution gate and limited external-runtime advisory inventory."""
import argparse
from contextlib import closing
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
NVD_CPE = "https://services.nvd.nist.gov/rest/json/cpes/2.0"
# Product identifiers verified against the NVD dictionary/search examples.
# No inference from a DLL filename or JPEG API compatibility version.
CORE_CPE = (("python", "python", "python"), ("openssl", "openssl", "openssl"),
            ("libexpat_project", "libexpat", "expat"), ("sqlite", "sqlite", "sqlite"))
PILLOW_CPE = (
    ("aomedia", "libavif", "avif"), ("freetype", "freetype", "freetype2"),
    ("libjpeg-turbo", "libjpeg-turbo", "libjpeg_turbo"),
    ("uclouvain", "openjpeg", "jpg_2000"), ("libtiff", "libtiff", "libtiff"),
    ("littlecms", "little_cms", "littlecms2"),
    ("harfbuzz_project", "harfbuzz", "harfbuzz"), ("webmproject", "libwebp", "webp"),
)
# Conservative floor for the reviewed core-library findings, not a security claim.
# CLI-only and all additional indexed findings remain blocking.
SQLITE_MIN = (3, 55, 0)
SQLITE_FTS5_CVES = ["CVE-2026-152923", "CVE-2026-154739", "CVE-2026-154740",
                    "CVE-2026-154741", "CVE-2026-154742"]
# Affected <=3.55.0 FTS5 builds; this project's hardened profile omits
# the unused FTS5 extension. Never suppress NVD matches on this basis.

UNRESOLVED = ["zlib-ng (Python and Pillow)", "Tcl/Tk exact build and advisories",
              "bzip2", "libffi", "XZ/liblzma", "libmpdec", "libtommath", "zstd",
              "Pillow embedded libraries (additional/static/transitive dependencies)",
              "Microsoft runtime", "optional external runtimes",
              "unmapped component CPE coverage, exact build provenance and redistribution rights"]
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


def runtime(include_advisories=False):
    import tkinter
    tcl = tkinter.Tcl()
    info = {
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
    if include_advisories:
        import decimal
        import sqlite3
        from PIL import features
        with closing(sqlite3.connect(":memory:")) as connection:
            source_id = connection.execute("select sqlite_source_id()").fetchone()[0]
            compile_options = [r[0] for r in connection.execute("pragma compile_options")]
            modules = sorted(r[0] for r in connection.execute("pragma module_list"))
            defensive = connection.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE)
        info.update(sqlite=sqlite3.sqlite_version, sqlite_source_id=source_id,
                    sqlite_compile_options=compile_options,
                    sqlite_modules=modules, sqlite_defensive_default=defensive,
                    libmpdec=getattr(decimal, "__libmpdec_version__", None))
        info["pillow_features"] = {name: features.version(name)
                                   for name in sorted(features.get_supported())}
        info["pillow_raqm_supported"] = features.check_feature("raqm")
        info["pillow_harfbuzz_feature_supported"] = features.check_feature("harfbuzz")
    return info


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


def nvd_query(vendor, product, version, opener=urllib.request.urlopen, pause=time.sleep):
    if not all(isinstance(v, str) and re.fullmatch(r"[a-z0-9_-]+", v)
               for v in (vendor, product)):
        raise ValueError("Unrecognized CPE product")
    if not isinstance(version, str) or not re.fullmatch(r"\d+(?:\.\d+){1,3}", version):
        raise ValueError("Unrecognized CPE version")
    cpe = f"cpe:2.3:a:{vendor}:{product}:{version}:*:*:*:*:*:*:*"
    params = {"cpeName": cpe, "isVulnerable": "", "resultsPerPage": 2000}
    url = NVD + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "WENS-Operator-Native-Audit/2"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    rows = data["vulnerabilities"]
    if (not isinstance(rows, list) or type(data["totalResults"]) is not int
            or type(data["startIndex"]) is not int
            or data["totalResults"] != len(rows) or data["startIndex"] != 0):
        raise ValueError("Incomplete NVD response")
    ids = sorted({r["cve"]["id"] for r in rows})
    if len(ids) != len(rows) or any(not isinstance(i, str) or not re.fullmatch(r"CVE-\d{4}-\d{4,}", i)
                                   for i in ids):
        raise ValueError("Invalid or duplicate NVD advisory identifier")
    result = {"cpe": cpe, "query": url, "cve_ids": ids, "result": "matches"}
    if ids:
        return result
    # Zero CVEs on an invented/unindexed CPE is not clearance.
    pause(7)
    dictionary_url = NVD_CPE + "?" + urllib.parse.urlencode(
        {"cpeMatchString": cpe, "resultsPerPage": 2000})
    dictionary_request = urllib.request.Request(
        dictionary_url, headers={"User-Agent": "WENS-Operator-Native-Audit/2"})
    with opener(dictionary_request, timeout=30) as response:
        dictionary = json.load(response)
    products = dictionary["products"]
    if (not isinstance(products, list) or type(dictionary["totalResults"]) is not int
            or type(dictionary["startIndex"]) is not int
            or dictionary["totalResults"] != len(products) or dictionary["startIndex"] != 0):
        raise ValueError("Incomplete NVD CPE dictionary response")
    prefix = f"cpe:2.3:a:{vendor}:{product}:{version}:"
    names = set()
    excluded = set()
    for row in products:
        entry = row["cpe"]
        name = entry["cpeName"]
        deprecated = entry["deprecated"]
        if not isinstance(name, str) or type(deprecated) is not bool:
            raise ValueError("Invalid NVD CPE dictionary record")
        if not deprecated and name.startswith(prefix):
            # A stable numeric version must not be cleared using RC/beta
            # entries or entries restricted to a different target platform.
            # Accept only generic, non-update-specific names; specific
            # editions or targets need separate evidence, not a guess.
            fields = name.split(":")
            if len(fields) == 13 and all(field in {"*", "-"} for field in fields[6:]):
                names.add(name)
            else:
                excluded.add(name)
    names = sorted(names)
    return dict(result, dictionary_query=dictionary_url, dictionary_matches=names,
                dictionary_excluded=sorted(excluded),
                result="no_indexed_matches" if names else "unindexed_cpe")


def query_checked(query, vendor, product, version, pause):
    # One bounded repeat for transport failures; no successful result means fail closed.
    for attempt in range(2):
        try:
            row = query(vendor, product, version)
            if not isinstance(row, dict) or row.get("result") not in {"matches", "no_indexed_matches", "unindexed_cpe"}:
                raise ValueError("Unexpected advisory response")
            return dict(row, attempts=attempt + 1)
        except OSError as exc:
            if attempt == 0:
                pause(7)
                continue
            return {"result": "unavailable", "error": str(exc), "attempts": 2}
        except (ValueError, KeyError, TypeError) as exc:
            return {"result": "unavailable", "error": str(exc), "attempts": attempt + 1}


def component_inputs(info):
    for vendor, product, key in CORE_CPE:
        yield vendor, product, key, info.get(key)
    features = info.get("pillow_features") or {}
    for vendor, product, key in PILLOW_CPE:
        yield vendor, product, "pillow_" + key, features.get(key)


def audit_runtime(info, query=nvd_query, pause=time.sleep):
    results = []
    for vendor, product, key, version in component_inputs(info):
        if not isinstance(version, str) or not re.fullmatch(r"\d+(?:\.\d+){1,3}", version):
            results.append({"component": key, "version": version, "result": "unavailable",
                            "error": "Missing or unrecognized observed version", "attempts": 0})
            continue
        if any(r["attempts"] for r in results):
            pause(7)
        row = query_checked(query, vendor, product, version, pause)
        results.append(dict(row, component=key, version=version))
    try:
        sqlite_ok = version_tuple(info["sqlite"]) >= SQLITE_MIN
    except (KeyError, ValueError, TypeError):
        sqlite_ok = False
    options = info.get("sqlite_compile_options")
    modules = info.get("sqlite_modules")
    feature_evidence = (isinstance(options, list) and bool(options)
                        and all(isinstance(o, str) and o for o in options)
                        and isinstance(modules, list) and bool(modules)
                        and all(isinstance(m, str) and m for m in modules))
    fts5_absent = bool(feature_evidence
                       and not any(o.upper().split("=", 1)[0].strip() == "ENABLE_FTS5" for o in options)
                       and not any(m.casefold().strip().startswith("fts5") for m in modules))
    sqlite_ok = sqlite_ok and fts5_absent
    freetype = (info.get("pillow_features") or {}).get("freetype2")
    # Version alone cannot demonstrate an applied backport. Block the exact
    # observed vulnerable version until wheel-specific patch evidence is reviewed.
    freetype_unresolved = freetype == "2.14.3"
    baseline = {"sqlite": info.get("sqlite"), "minimum": ".".join(map(str, SQLITE_MIN)),
                "passed": sqlite_ok, "source_id": info.get("sqlite_source_id"),
                "compile_options": info.get("sqlite_compile_options"),
                "reason": "Conservative 3.55.0 floor plus FTS5-disabled hardened profile; no advisory exceptions",
                "fts5_feature_evidence": feature_evidence,
                "fts5_absent": fts5_absent,
                "fts5_advisories": SQLITE_FTS5_CVES,
                "observed_modules": info.get("sqlite_modules"),
                "observed_defensive_default": info.get("sqlite_defensive_default"),
                "scope": "Version and feature observations only; no CVE suppression or application exploitability claim"}
    return {
        "scope": "CPE-based advisory scan of observed Python, OpenSSL, Expat, SQLite and eight Pillow feature libraries; no indexed results is not proof of security",
        "queried_utc": datetime.now(timezone.utc).isoformat(),
        "results": results,
        "observed_pillow_features": info.get("pillow_features"),
        "pillow_feature_observation": {
            "raqm_supported": info.get("pillow_raqm_supported"),
            "harfbuzz_feature_supported": info.get("pillow_harfbuzz_feature_supported"),
            "scope": "Feature detection is not native linkage or absence proof. Missing HarfBuzz version still blocks."
        },
        "sqlite_baseline": baseline,
        "manual_vendor_blockers": ([{"component": "pillow_freetype2", "version": freetype,
                                      "advisory": "CVE-2026-50811",
                                      "reason": "Wheel-specific FreeType patch evidence unresolved"}]
                                   if freetype_unresolved else []),
        "unresolved_external_components": list(UNRESOLVED),
        "audit_complete": False,
        "binary_redistribution_cleared": False,
        "gate_passed": sqlite_ok and not freetype_unresolved and all(r["result"] == "no_indexed_matches" for r in results),
    }


def native_sbom(info):
    components = []
    runtime_names = (("python", "CPython"), ("openssl", "OpenSSL"), ("expat", "Expat"),
                     ("sqlite", "SQLite"), ("zlib_ng", "zlib-ng"), ("tcl", "Tcl"), ("libmpdec", "libmpdec"))
    observed = [(name, info.get(key), "python_runtime") for key, name in runtime_names]
    features = info.get("pillow_features") or {}
    observed += [(product, features.get(key), "pillow_feature") for _, product, key in PILLOW_CPE]
    observed += [("Pillow", features.get("pil"), "pillow_feature"),
                 ("zlib-ng", features.get("zlib_ng"), "pillow_feature")]
    for name, version, origin in observed:
        if not isinstance(version, str) or not version:
            continue
        components.append({"type": "library", "name": name, "version": version, "scope": "required",
                           "properties": [{"name": "wens:distribution", "value": "external_not_bundled"},
                                          {"name": "wens:evidence", "value": "observed_runtime"},
                                          {"name": "wens:origin", "value": origin}]})
    return {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
            "metadata": {"properties": [{"name": "wens:scope", "value": "External runtime observation, partial; no native files shipped"}]},
            "components": components}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--runtime-only", action="store_true")
    mode.add_argument("--audit-only", action="store_true")
    mode.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    info = runtime(include_advisories=not args.runtime_only)
    print(json.dumps(info, indent=2), flush=True)
    validate_runtime(info)
    if args.runtime_only:
        return 0
    args.output.mkdir(parents=True, exist_ok=True)
    if args.archive is not None:
        report = inspect_source_zip(args.archive)
        write_json(args.output / "source-native-inventory.json", report)
    write_json(args.output / "external-native-sbom.json", native_sbom(info))
    advisory = audit_runtime(info)
    write_json(args.output / "external-native-audit.json", advisory)
    print(json.dumps({"runtime": info, "source_archive_checked": args.archive is not None, "advisory_gate_passed": advisory["gate_passed"]}, indent=2))
    return 0 if advisory["gate_passed"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print("Native release gate failed: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
