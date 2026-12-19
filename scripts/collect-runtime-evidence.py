"""Read-only local native-runtime evidence. Does not certify or scan for CVEs."""
import argparse
from contextlib import closing
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import platform
import sqlite3
import ssl
import sys
import sysconfig
import zlib
import pyexpat
import decimal
from datetime import datetime, timezone

NATIVE = {".dll", ".pyd", ".exe", ".so", ".dylib"}
LIMIT = 512 * 1024 * 1024
SBOM_LIMIT = 2 * 1024 * 1024
SBOM_COUNT = 8


def fingerprint(path):
    size = path.stat().st_size
    if size > LIMIT:
        raise ValueError("file exceeds evidence size limit")
    digest = hashlib.sha256()
    count = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            count += len(block)
            if count > LIMIT:
                raise ValueError("file exceeds evidence size limit")
            digest.update(block)
    if count != size or path.stat().st_size != size:
        raise ValueError("file changed during read")
    return {"bytes": count, "sha256": digest.hexdigest()}


def file_evidence(path, root):
    try:
        candidate = path.resolve(strict=True)
        relative = candidate.relative_to(root.resolve(strict=True))
        if not candidate.is_file():
            raise ValueError("not a regular file")
        return {"path": relative.as_posix(), **fingerprint(candidate)}
    except (OSError, ValueError) as exc:
        return {"path": path.name, "error_type": type(exc).__name__}


def distribution_native_evidence(path, base, scripts):
    # Pip RECORD can legitimately point outside site-packages to venv Scripts.
    # Only allow direct executable entries in the interpreter's own scripts dir.
    try:
        candidate = path.resolve(strict=True)
        if (candidate.parent == scripts and candidate.suffix.lower() == ".exe"
                and scripts.is_relative_to(Path(sys.prefix).resolve())):
            row = file_evidence(candidate, scripts)
            if "sha256" in row:
                row["path"] = "interpreter-scripts/" + row["path"]
            return row
    except (OSError, ValueError):
        pass
    return file_evidence(path, base)


def embedded_sbom_evidence(path, base):
    """Read only bounded JSON SBOM data under installed package metadata."""
    try:
        candidate = path.resolve(strict=True)
        relative = candidate.relative_to(base.resolve(strict=True))
        if (len(relative.parts) < 3 or not relative.parts[0].endswith(".dist-info")
                or relative.parts[1] != "sboms" or candidate.suffix.lower() != ".json"):
            raise ValueError("not an installed JSON SBOM")
        if not candidate.is_file() or candidate.stat().st_size > SBOM_LIMIT:
            raise ValueError("invalid SBOM size")
        with candidate.open("rb") as stream:
            data = stream.read(SBOM_LIMIT + 1)
        if len(data) > SBOM_LIMIT:
            raise ValueError("SBOM size limit exceeded")
        document = json.loads(data)
        if not isinstance(document, dict):
            raise ValueError("invalid SBOM document")
        return {"path": relative.as_posix(), "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(), "document": document,
                "scope": "Installed metadata claim, not independently verified build provenance"}
    except (OSError, ValueError) as exc:
        return {"path": path.name, "error_type": type(exc).__name__}


def distribution_rows():
    scripts = Path(sysconfig.get_path("scripts")).resolve()
    roots = {Path(sysconfig.get_path(key)).resolve() for key in ("purelib", "platlib")}
    for dist in sorted(metadata.distributions(path=[str(r) for r in roots]),
                       key=lambda d: (d.metadata.get("Name") or "").lower()):
        files = []
        notices = []
        sboms = []
        sbom_truncated = False
        base = Path(dist.locate_file("")).resolve()
        if base not in roots:
            continue
        for entry in dist.files or ():
            name = str(entry).replace("\\", "/")
            parts = name.split("/")
            if len(parts) >= 3 and parts[0].endswith(".dist-info") and parts[1] == "sboms":
                if len(sboms) >= SBOM_COUNT:
                    sbom_truncated = True
                else:
                    sboms.append(embedded_sbom_evidence(Path(dist.locate_file(entry)), base))
            elif Path(name).suffix.lower() in NATIVE:
                files.append(distribution_native_evidence(Path(dist.locate_file(entry)), base, scripts))
            elif "license" in name.lower() or "notice" in name.lower() or "copying" in name.lower():
                if ".dist-info/" in name.lower():
                    notices.append(file_evidence(Path(dist.locate_file(entry)), base))
        yield {"name": dist.metadata.get("Name"), "version": dist.version,
               "license_expression": dist.metadata.get("License-Expression"),
               "record_available": dist.files is not None,
               "native_files": files, "notice_files": notices,
               "embedded_sboms": sboms, "embedded_sboms_truncated": sbom_truncated}


def observe_runtime():
    out = {"python": platform.python_version(), "openssl": ssl.OPENSSL_VERSION,
           "expat": pyexpat.EXPAT_VERSION, "zlib": zlib.ZLIB_RUNTIME_VERSION,
           "zlib_ng": getattr(zlib, "ZLIBNG_VERSION", None),
           "sqlite": sqlite3.sqlite_version,
           "libmpdec": getattr(decimal, "__libmpdec_version__", None)}
    with closing(sqlite3.connect(":memory:")) as connection:
        out["sqlite_source_id"] = connection.execute("select sqlite_source_id()").fetchone()[0]
        out["sqlite_compile_options"] = [r[0] for r in connection.execute("pragma compile_options")]
        out["sqlite_modules"] = sorted(r[0] for r in connection.execute("pragma module_list"))
        if hasattr(connection, "getconfig"):
            out["sqlite_defensive_default"] = connection.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE)
    try:
        import tkinter
        out["tcl"] = tkinter.Tcl().eval("info patchlevel")
        out["tk_api_version"] = str(tkinter.TkVersion)
    except Exception as exc:
        out["tkinter_error_type"] = type(exc).__name__
    try:
        from PIL import features
        out["pillow_features"] = {
            name: features.version(name) for name in sorted(features.get_supported())
        }
        out["pillow_raqm_supported"] = features.check_feature("raqm")
        out["pillow_harfbuzz_feature_supported"] = features.check_feature("harfbuzz")
    except Exception as exc:
        out["pillow_error_type"] = type(exc).__name__
    return out


def collect(extra=()):
    base = Path(sys.base_prefix).resolve()
    candidates = set()
    for folder in (base, base / "DLLs"):
        if folder.is_dir():
            candidates.update(p for p in folder.iterdir() if p.suffix.lower() in NATIVE)
    # Only inspect explicitly supplied executable/DLL paths, never launch them.
    external = [file_evidence(p, p.parent) for p in extra]
    return {
        "scope": "Installed runtime observations and file hashes; not proof of origin, loaded-library mapping, licensing approval or vulnerability absence",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": sys.platform, "machine": platform.machine(),
        "runtime": observe_runtime(),
        "python_native_files": [file_evidence(p, base) for p in sorted(candidates)],
        "distributions": list(distribution_rows()), "explicit_external_files": external,
        "unresolved": ["bzip2 exact build", "libffi exact build", "XZ/liblzma exact build",
                       "Tk exact build", "libtommath exact build", "zstd exact build", "static and transitive native components",
                       "Microsoft runtime provenance", "advisory and redistribution review",
                       "optional external runtime ancestry"],
        "audit_complete": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--external-file", action="append", type=Path, default=[])
    args = parser.parse_args()
    try:
        print(json.dumps(collect(args.external_file), indent=2, ensure_ascii=True))
    except (OSError, ValueError) as exc:
        print("Evidence collection failed: " + type(exc).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
