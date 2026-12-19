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
