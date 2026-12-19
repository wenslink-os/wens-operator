import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    spec = importlib.util.spec_from_file_location("wheel_evidence", ROOT / "scripts/verify-pillow-wheel-evidence.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
finally:
    sys.path.pop(0)


def evidence(rows):
    categories = {"native": "native_files", "notice": "notice_files", "sbom": "embedded_sboms"}
    dist = {"name": "pillow", "version": "13.0.0", "record_available": True,
            "embedded_sboms_truncated": False, **{c: [] for c in categories.values()}}
    for name, row in rows.items():
        dist[categories[row["kind"]]].append(dict(row, path=name))
    return {"platform": "win32", "machine": "AMD64", "distributions": [dist],
            "runtime": {"python": "3.14.11", "sqlite": "3.50.4"}}


def sample_pe():
    data = bytearray(0x600)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3c, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", data, 0x84, 0x8664, 1, 0, 0, 0, 240, 0)
    opt = 0x98
    struct.pack_into("<H", data, opt, 0x20b)
    struct.pack_into("<I", data, opt + 108, 16)
    struct.pack_into("<II", data, opt + 112 + 8, 0x1000, 40)
    struct.pack_into("<II", data, opt + 112 + 13 * 8, 0x1080, 64)
    struct.pack_into("<IIII", data, opt + 240 + 8, 0x400, 0x1000, 0x400, 0x200)
    struct.pack_into("<IIIII", data, 0x200, 0, 0, 0, 0x1100, 0)
    struct.pack_into("<IIIIIIII", data, 0x280, 1, 0x1120, 0, 0, 0, 0, 0, 0)
    data[0x300:0x30d] = b"KERNEL32.dll\0"
    data[0x320:0x32c] = b"example.dll\0"
    return bytes(data)


class WheelEvidenceTests(unittest.TestCase):
    def test_pe_direct_and_delay_names(self):
        self.assertEqual(audit.pe_imports(sample_pe()),
                         {"imports": ["kernel32.dll"], "delay_imports": ["example.dll"]})

    def test_truncated_pe_refused(self):
        for value in (b"MZ", sample_pe()[:0x200]):
            with self.assertRaises(ValueError):
                audit.pe_imports(value)

    def test_invalid_import_rva_refused(self):
        data = bytearray(sample_pe())
        struct.pack_into("<I", data, 0x20c, 0xffffffff)
        with self.assertRaises(ValueError):
            audit.pe_imports(data)

    def test_wrong_wheel_digest_refused_before_archive_parse(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / audit.WHEEL_NAME
            path.write_bytes(b"not the pinned wheel")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                audit.verify(path, path)

    def test_artifact_inventory_matches(self):
        rows = {"PIL/a.pyd": dict(audit.fingerprint(b"data"), kind="native"),
                audit.SBOM_PATH: dict(audit.fingerprint(b"{}"), kind="sbom", document={})}
        matches, errors = audit.compare_rows(rows, evidence(rows))
        self.assertEqual(set(matches), set(rows))
        self.assertFalse(errors)

    def test_sha_or_embedded_document_mismatch_blocks(self):
        rows = {"PIL/a.pyd": dict(audit.fingerprint(b"data"), kind="native"),
                audit.SBOM_PATH: dict(audit.fingerprint(b"{}"), kind="sbom", document={})}
        info = evidence(rows)
        info["distributions"][0]["native_files"][0]["sha256"] = "0" * 64
        info["distributions"][0]["embedded_sboms"][0]["document"] = {"bogus": True}
        matches, errors = audit.compare_rows(rows, info)
        self.assertEqual(len(errors), 2)
        self.assertFalse(matches)

    def test_extra_or_missing_paths_not_accepted(self):
        rows = {"PIL/a.pyd": dict(audit.fingerprint(b"data"), kind="native")}
        info = evidence({"PIL/b.pyd": rows["PIL/a.pyd"]})
        self.assertEqual(len(audit.compare_rows(rows, info)[1]), 2)

    def test_sbom_component_scope_not_linkage(self):
        doc = {"bomFormat": "CycloneDX", "components": [
            {"name": "HarfBuzz", "bom-ref": "a", "version": "14.5.0", "scope": "optional"}]}
        row = audit.review_components(doc)[0]
        self.assertEqual(row["state"], "vendor_claim_not_linkage_proof")
        self.assertEqual(row["scope"], "optional")

    def test_supplementary_queries_preserve_claims_no_gate(self):
        rows = audit.python_vendor_claims({"python": "3.14.11"}, True,
                                         query=lambda *args: {"result": "matches"},
                                         pause=lambda _: None)
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(row["result"] == "matches" for row in rows))
        self.assertTrue(all("not_installed_linkage" in row["evidence"] for row in rows))
        with self.assertRaises(ValueError):
            audit.python_vendor_claims({"python": "3.15.3"})

    def test_no_audit_clearance_even_with_exact_artifacts(self):
        data = b"fake wheel"
        rows = {"PIL/a.pyd": dict(audit.fingerprint(b"data"), kind="native", pe={"imports": []}),
                audit.SBOM_PATH: dict(audit.fingerprint(b"{}"), kind="sbom",
                                      document={"bomFormat": "CycloneDX", "components": []})}
        with tempfile.TemporaryDirectory() as folder:
            wheel = Path(folder) / audit.WHEEL_NAME
            inp = Path(folder) / "report.json"
            wheel.write_bytes(data)
            inp.write_text(json.dumps(evidence(rows)), encoding="utf-8")
            with patch.object(audit, "WHEEL_SHA256", audit.sha(data)), patch.object(audit, "wheel_rows", return_value=rows):
                report = audit.verify(wheel, inp)
            self.assertTrue(report["reported_artifacts_match"])
            self.assertFalse(report["audit_complete"])
            self.assertFalse(report["binary_redistribution_cleared"])
            self.assertFalse(report["runtime_release_gate_overridden"])
