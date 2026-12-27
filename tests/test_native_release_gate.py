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
    "sqlite": "3.55.0", "sqlite_source_id": "test-source", "sqlite_compile_options": ["THREADSAFE=1", "ENABLE_FTS4"],
    "sqlite_modules": ["fts3", "fts4", "rtree"],
    "libmpdec": "4.0.0",
    "pillow_features": {"avif": "1.4.2", "freetype2": "2.14.4", "libjpeg_turbo": "3.2.0",
                        "jpg_2000": "2.5.4", "libtiff": "4.7.2", "littlecms2": "2.19",
                        "harfbuzz": "14.5.0", "webp": "1.6.0"},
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
        self.assertFalse(report["audit_complete"])
        self.assertEqual(len(report["results"]), 12)
        self.assertTrue(any("Pillow embedded libraries" in item for item in report["unresolved_external_components"]))

    def test_nvd_unavailable_blocks(self):
        def query(*args):
            raise OSError("unavailable")
        report = gate.audit_runtime(RUNTIME, query=query, pause=lambda _: None)
        self.assertFalse(report["gate_passed"])
        self.assertTrue(all(r["result"] == "unavailable" for r in report["results"]))

    def test_native_sbom_external_scope(self):
        report = gate.native_sbom(RUNTIME)
        self.assertEqual(len(report["components"]), 15)
        self.assertTrue(all(c["properties"][0]["value"] == "external_not_bundled" for c in report["components"]))

    def test_old_sqlite_fails_even_without_indexed_matches(self):
        report = gate.audit_runtime(dict(RUNTIME, sqlite="3.50.4"),
                                    query=lambda *args: {"result": "no_indexed_matches"},
                                    pause=lambda _: None)
        self.assertFalse(report["gate_passed"])
        self.assertFalse(report["sqlite_baseline"]["passed"])
        self.assertEqual(report["sqlite_baseline"]["source_id"], "test-source")

    def test_missing_pillow_feature_fails_closed(self):
        info = dict(RUNTIME, pillow_features={})
        report = gate.audit_runtime(info, query=lambda *args: {"result": "no_indexed_matches"},
                                    pause=lambda _: None)
        self.assertFalse(report["gate_passed"])
        self.assertEqual(sum(r["attempts"] == 0 for r in report["results"]), 8)

    def test_indexed_match_blocks(self):
        def query(vendor, product, version):
            return {"result": "matches" if product == "libwebp" else "no_indexed_matches"}
        self.assertFalse(gate.audit_runtime(RUNTIME, query=query, pause=lambda _: None)["gate_passed"])

    def test_bounded_transport_retry(self):
        attempts = []
        def query(*args):
            attempts.append(args)
            if len(attempts) == 1:
                raise TimeoutError("temporary")
            return {"result": "no_indexed_matches"}
        report = gate.audit_runtime(RUNTIME, query=query, pause=lambda _: None)
        self.assertTrue(report["gate_passed"])
        self.assertEqual(report["results"][0]["attempts"], 2)
        self.assertEqual(len(attempts), 13)

    def test_missing_or_invalid_sqlite_version_blocks(self):
        for value in (None, "3.53", "broken"):
            with self.subTest(value=value):
                report = gate.audit_runtime(dict(RUNTIME, sqlite=value),
                                            query=lambda *args: {"result": "no_indexed_matches"},
                                            pause=lambda _: None)
                self.assertFalse(report["gate_passed"])

    def test_two_part_cpe_version_preserved(self):
        def opener(request, timeout):
            self.assertIn("little_cms%3A2.19%3A", request.full_url)
            if "/cpes/" in request.full_url:
                return io.BytesIO(json.dumps({"totalResults": 1, "startIndex": 0,
                    "products": [{"cpe": {"cpeName": "cpe:2.3:a:littlecms:little_cms:2.19:*:*:*:*:*:*:*",
                                          "deprecated": False}}]}).encode())
            return io.BytesIO(json.dumps({"totalResults": 0, "startIndex": 0,
                                          "vulnerabilities": []}).encode())
        self.assertEqual(gate.nvd_query("littlecms", "little_cms", "2.19", opener, lambda _: None)["result"],
                         "no_indexed_matches")

    def test_duplicate_advisory_records_refused(self):
        def opener(request, timeout):
            return io.BytesIO(json.dumps({"totalResults": 2, "startIndex": 0,
                    "vulnerabilities": [{"cve": {"id": "CVE-2026-1234"}}] * 2}).encode())
        with self.assertRaises(ValueError):
            gate.nvd_query("sqlite", "sqlite", "3.50.4", opener)

    def test_unindexed_dictionary_cpe_blocks(self):
        def opener(request, timeout):
            key = "products" if "/cpes/" in request.full_url else "vulnerabilities"
            return io.BytesIO(json.dumps({"totalResults": 0, "startIndex": 0, key: []}).encode())
        row = gate.nvd_query("sqlite", "sqlite", "3.55.0", opener, lambda _: None)
        self.assertEqual(row["result"], "unindexed_cpe")
        report = gate.audit_runtime(RUNTIME, query=lambda *args: row, pause=lambda _: None)
        self.assertFalse(report["gate_passed"])

    def test_deprecated_or_wrong_version_dictionary_cpe_blocks(self):
        def opener(request, timeout):
            if "/cpes/" not in request.full_url:
                return io.BytesIO(json.dumps({"totalResults": 0, "startIndex": 0,
                                              "vulnerabilities": []}).encode())
            items = [{"cpe": {"cpeName": "cpe:2.3:a:sqlite:sqlite:3.55.0:*:*:*:*:*:*:*", "deprecated": True}},
                     {"cpe": {"cpeName": "cpe:2.3:a:sqlite:sqlite:3.55.1:*:*:*:*:*:*:*", "deprecated": False}}]
            return io.BytesIO(json.dumps({"totalResults": 2, "startIndex": 0, "products": items}).encode())
        self.assertEqual(gate.nvd_query("sqlite", "sqlite", "3.55.0", opener, lambda _: None)["result"],
                         "unindexed_cpe")

    def test_stable_cpe_cannot_be_cleared_by_rc_or_linux_entry(self):
        def opener(request, timeout):
            if "/cpes/" not in request.full_url:
                obj = {"totalResults": 0, "startIndex": 0, "vulnerabilities": []}
            else:
                names = ["cpe:2.3:a:littlecms:little_cms:2.19:rc1:*:*:*:*:*:*",
                         "cpe:2.3:a:littlecms:little_cms:2.19:*:*:*:*:linux:*:*"]
                obj = {"totalResults": len(names), "startIndex": 0,
                       "products": [{"cpe": {"cpeName": n, "deprecated": False}} for n in names]}
            return io.BytesIO(json.dumps(obj).encode())
        row = gate.nvd_query("littlecms", "little_cms", "2.19", opener, lambda _: None)
        self.assertEqual(row["result"], "unindexed_cpe")
        self.assertEqual(len(row["dictionary_excluded"]), 2)
        self.assertEqual(row["dictionary_matches"], [])

    def test_stable_cpe_with_no_update_accepted_alongside_rc(self):
        stable = "cpe:2.3:a:littlecms:little_cms:2.19:-:*:*:*:*:*:*"
        rc = stable.replace("2.19:-", "2.19:rc2")
        def opener(request, timeout):
            if "/cpes/" not in request.full_url:
                obj = {"totalResults": 0, "startIndex": 0, "vulnerabilities": []}
            else:
                obj = {"totalResults": 2, "startIndex": 0,
                       "products": [{"cpe": {"cpeName": n, "deprecated": False}} for n in (stable, rc)]}
            return io.BytesIO(json.dumps(obj).encode())
        row = gate.nvd_query("littlecms", "little_cms", "2.19", opener, lambda _: None)
        self.assertEqual(row["dictionary_matches"], [stable])
        self.assertEqual(row["dictionary_excluded"], [rc])
        self.assertEqual(row["result"], "no_indexed_matches")

    def test_sqlite_3532_is_no_longer_sufficient(self):
        for v, passed in (("3.53.2", False), ("3.53.4", False), ("3.54.0", False), ("3.55.0", True)):
            row = gate.audit_runtime(dict(RUNTIME, sqlite=v),
                                     query=lambda *args: {"result": "no_indexed_matches"},
                                     pause=lambda _: None)
            self.assertEqual(row["sqlite_baseline"]["passed"], passed)
            self.assertEqual(row["gate_passed"], passed)

    def test_harfbuzz_feature_absence_does_not_bypass_gate(self):
        info = dict(RUNTIME, pillow_features={k: v for k, v in RUNTIME["pillow_features"].items()
                                             if k != "harfbuzz"},
                    pillow_raqm_supported=False, pillow_harfbuzz_feature_supported=False)
        row = gate.audit_runtime(info, query=lambda *args: {"result": "no_indexed_matches"},
                                 pause=lambda _: None)
        self.assertFalse(row["gate_passed"])
        self.assertFalse(row["pillow_feature_observation"]["harfbuzz_feature_supported"])
        self.assertEqual(next(r for r in row["results"] if r["component"] == "pillow_harfbuzz")["result"],
                         "unavailable")

    def test_cli_match_stays_blocking_even_on_new_sqlite(self):
        def query(vendor, product, version):
            if product == "sqlite":
                return {"result": "matches", "cve_ids": ["CVE-2026-119586"]}
            return {"result": "no_indexed_matches"}
        row = gate.audit_runtime(RUNTIME, query=query, pause=lambda _: None)
        self.assertFalse(row["gate_passed"])
        self.assertTrue(row["sqlite_baseline"]["passed"])

    def test_fts5_and_missing_evidence_block_even_without_indexed_matches(self):
        for changes in (
            {"sqlite_compile_options": ["ENABLE_FTS5"]},
            {"sqlite_compile_options": ["enable_fts5=1"]},
            {"sqlite_modules": ["fts5"]},
            {"sqlite_modules": ["fts5vocab"]},
            {"sqlite_modules": None},
            {"sqlite_compile_options": []},
            {"sqlite_modules": [None]},
        ):
            with self.subTest(changes=changes):
                report = gate.audit_runtime(dict(RUNTIME, **changes),
                                            query=lambda *args: {"result": "no_indexed_matches"},
                                            pause=lambda _: None)
                self.assertFalse(report["sqlite_baseline"]["passed"])
                self.assertFalse(report["gate_passed"])

    def test_unreviewed_freetype_patch_blocks(self):
        features = dict(RUNTIME["pillow_features"], freetype2="2.14.3")
        report = gate.audit_runtime(dict(RUNTIME, pillow_features=features),
                                    query=lambda *args: {"result": "no_indexed_matches"},
                                    pause=lambda _: None)
        self.assertFalse(report["gate_passed"])
        self.assertEqual(report["manual_vendor_blockers"][0]["advisory"], "CVE-2026-50811")
