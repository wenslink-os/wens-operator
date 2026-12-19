import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("native_release_gate", ROOT/"scripts"/"native_release_gate.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

RUNTIME = {
    "platform": "win32", "machine": "AMD64", "bits": 64, "implementation": "CPython",
    "gil_enabled": True, "python": "3.14.11", "openssl": "3.5.10",
    "openssl_description": "OpenSSL 3.5.10", "expat": "2.11.0",
    "zlib": "1.3.1", "zlib_ng": "2.2.5", "tcl": "9.0.5",
}


class NativeReleaseGateTests(unittest.TestCase):
    def test_openssl_3_version_normalization(self):
        self.assertEqual(gate.openssl_version("OpenSSL 3.5.10 1 Dec 2026", 0x305000a0), "3.5.10")
        self.assertEqual(gate.openssl_version("OpenSSL 3.5.11", 0x305000b0), "3.5.11")
        self.assertEqual(gate.openssl_version("OpenSSL 3.0.16 11 Feb 2025", 0x30000100), "3.0.16")

    def test_openssl_inconsistent_or_prerelease_refused(self):
        for desc, number in (
            ("OpenSSL 3.5.10 1 Dec 2026", 0x30500090),
            ("OpenSSL 3.5.10-beta1", 0x305000a0),
            ("LibreSSL 3.5.10", 0x305000a0),
            ("OpenSSL 3.5.10", 0x305010a0),
            ("OpenSSL 3.5.10", 0x305000a1),
        ):
            with self.subTest(desc=desc, number=number), self.assertRaises(ValueError):
                gate.openssl_version(desc, number)

    def test_normalized_old_openssl_still_blocked(self):
        tls = gate.openssl_version("OpenSSL 3.5.9", 0x30500090)
        with self.assertRaisesRegex(ValueError, "3.5.10"):
            gate.validate_runtime(dict(RUNTIME, openssl=tls, openssl_description="OpenSSL "+tls))

    def test_runtime_baseline(self):
        gate.validate_runtime(RUNTIME)
        for key, bad in (("python", "3.12.10"), ("openssl", "3.0.16"),
                         ("expat", "2.7.1"), ("zlib_ng", None), ("tcl", "8.6.15"),
                         ("platform", "linux"), ("machine", "ARM64"), ("bits", 32), ("gil_enabled", False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.validate_runtime(dict(RUNTIME, **{key: bad}))

    def fixture(self, path, extra=None):
        names = ["operator_core/__init__.py", "LICENSE", "requirements-windows-secure.txt",
                 "scripts/install-source-windows.ps1", "scripts/start-source-windows.ps1"]
        with zipfile.ZipFile(path, "w") as z:
            for name in names:
                z.writestr("WENS-Operator/"+name, "source")
            if extra is not None:
                z.writestr(*extra)

    def test_source_only(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"source.zip"
            self.fixture(path)
            report = gate.inspect_source_zip(path)
            self.assertEqual(report["bundled_native_files"], 0)
            self.assertEqual(len(report["files"]), 5)

    def test_bundled_native_refused(self):
        for name, data in (("WENS-Operator/x.dll", b"binary"), ("WENS-Operator/x.py", b"MZfake"),
                           ("WENS-Operator/../bad.py", b"source"), ("WENS-Operator/x.zip", b"PK"),
                           ("WENS-Operator/license", b"text"), ("WENS-Operator/LICENSE.txt", b"\0")):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                path = Path(d)/"source.zip"
                self.fixture(path, (name, data))
                with self.assertRaises(ValueError):
                    gate.inspect_source_zip(path)

    def test_case_collision_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"source.zip"
            self.fixture(path, ("WENS-Operator/license", "source"))
            with self.assertRaises(ValueError):
                gate.inspect_source_zip(path)

    def test_nvd_partial_response_refused(self):
        def opener(request, timeout):
            return io.BytesIO(json.dumps({"totalResults": 1, "startIndex": 0, "vulnerabilities": []}).encode())
        with self.assertRaises(ValueError):
            gate.nvd_query("openssl", "openssl", "3.5.10", opener)

    def test_nvd_records_and_no_matches(self):
        def opener(request, timeout):
            self.assertIn("isVulnerable", request.full_url)
            return io.BytesIO(json.dumps({"totalResults": 1, "startIndex": 0,
                                          "vulnerabilities": [{"cve": {"id": "CVE-2026-1234"}}]}).encode())
        self.assertEqual(gate.nvd_query("openssl", "openssl", "3.5.10", opener)["result"], "matches")
        report = gate.audit_runtime(RUNTIME, query=lambda *args: {"result": "no_indexed_matches"}, pause=lambda _: None)
        self.assertTrue(report["gate_passed"])
        self.assertIn("Pillow embedded libraries", report["unresolved_external_components"])

    def test_nvd_unavailable_blocks(self):
        def query(*args):
            raise OSError("unavailable")
        report = gate.audit_runtime(RUNTIME, query=query, pause=lambda _: None)
        self.assertFalse(report["gate_passed"])
        self.assertTrue(all(r["result"] == "unavailable" for r in report["results"]))

    def test_native_sbom_external_scope(self):
        report = gate.native_sbom(RUNTIME)
        self.assertEqual(len(report["components"]), 5)
        self.assertTrue(all(c["properties"][0]["value"] == "external_not_bundled" for c in report["components"]))
