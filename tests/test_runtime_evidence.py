import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "runtime_evidence", Path(__file__).resolve().parents[1] / "scripts" / "collect-runtime-evidence.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class RuntimeEvidenceTests(unittest.TestCase):
    def test_hash_and_relative_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "example.dll"
            target.write_bytes(b"abc")
            info = MODULE.file_evidence(target, root)
            self.assertEqual(info["path"], "example.dll")
            self.assertEqual(info["bytes"], 3)
            self.assertEqual(info["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_outside_root_is_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "inside").mkdir()
            target = root / "outside.dll"
            target.write_bytes(b"test")
            self.assertIn("error_type", MODULE.file_evidence(target, root / "inside"))

    def test_size_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "large.dll"
            target.write_bytes(b"1234")
            with patch.object(MODULE, "LIMIT", 3):
                self.assertIn("error_type", MODULE.file_evidence(target, target.parent))

    def test_incomplete_audit_is_never_certified(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(MODULE.sys, "base_prefix", tmp), \
                    patch.object(MODULE, "distribution_rows", return_value=[]), \
                    patch.object(MODULE, "observe_runtime", return_value={"python": "test"}):
                report = MODULE.collect()
            self.assertFalse(report["audit_complete"])
            self.assertTrue(report["unresolved"])

    def test_interpreter_scripts_record_is_hashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp).resolve()
            base = prefix / "Lib"
            scripts = prefix / "Scripts"
            base.mkdir()
            scripts.mkdir()
            target = scripts / "pip.exe"
            target.write_bytes(b"abc")
            with patch.object(MODULE.sys, "prefix", str(prefix)):
                row = MODULE.distribution_native_evidence(target, base, scripts)
            self.assertEqual(row["path"], "interpreter-scripts/pip.exe")
            self.assertIn("sha256", row)

    def test_interpreter_scripts_allowlist_does_not_broaden_other_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp).resolve()
            base = prefix / "Lib"
            scripts = prefix / "Scripts"
            base.mkdir()
            scripts.mkdir()
            deep = scripts / "sub"
            deep.mkdir()
            with patch.object(MODULE.sys, "prefix", str(prefix)):
                for target in (prefix / "outside.exe", deep / "nested.exe", scripts / "other.dll"):
                    target.write_bytes(b"abc")
                    row = MODULE.distribution_native_evidence(target, base, scripts)
                    self.assertIn("error_type", row)

    def test_embedded_sbom_is_hashed_and_retained_as_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "pillow-13.0.0.dist-info" / "sboms" / "deps.json"
            target.parent.mkdir(parents=True)
            target.write_text('{"components":[{"name":"harfbuzz","version":"14.5.0"}]}', encoding="utf-8")
            info = MODULE.embedded_sbom_evidence(target, root)
            self.assertEqual(info["document"]["components"][0]["name"], "harfbuzz")
            self.assertIn("sha256", info)
            self.assertIn("not independently verified", info["scope"])

    def test_invalid_or_outside_embedded_sbom_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "x.dist-info" / "sboms" / "deps.json"
            target.parent.mkdir(parents=True)
            target.write_text("not json", encoding="utf-8")
            self.assertIn("error_type", MODULE.embedded_sbom_evidence(target, root))
            target.write_text("{}", encoding="utf-8")
            self.assertIn("error_type", MODULE.embedded_sbom_evidence(target, root / "x.dist-info"))
            with patch.object(MODULE, "SBOM_LIMIT", 1):
                self.assertIn("error_type", MODULE.embedded_sbom_evidence(target, root))
