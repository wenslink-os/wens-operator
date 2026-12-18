"""Regression tests for Windows app dispatch and diagnostics (no real launches)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from operator_core.core import Engine, OperatorError, windows_launch_command
from operator_core.workflow import run_flow


class Release071(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = Engine(Path(tmp.name)/"operator")
        self.system = Path(tmp.name)/"Windows"
        (self.system/"System32").mkdir(parents=True)
        self.explorer = self.system/"explorer.exe"
        self.explorer.touch()

    def test_legacy_paint(self):
        legacy=self.system/"System32"/"mspaint.exe"
        legacy.touch()
        self.assertEqual(windows_launch_command("paint",self.system,self.engine.files),
                         ([str(legacy)],"legacy_executable"))

    def test_store_paint_dispatch_only(self):
        with patch.dict("os.environ",{"SystemRoot":str(self.system)}), \
             patch("operator_core.core.sys.platform","win32"), \
             patch("operator_core.core.subprocess.Popen") as launch:
            preview=run_flow(self.engine,"open paint")
            self.assertEqual(preview["status"],"preview")
            launch.assert_not_called()
            result=run_flow(self.engine,"open paint",approved=True)
            args=launch.call_args.args[0]
            self.assertEqual(args,[str(self.explorer),
                r"shell:AppsFolder\Microsoft.Paint_8wekyb3d8bbwe!App"])
            self.assertFalse(launch.call_args.kwargs["shell"])
            launch.assert_called_once()
        self.assertEqual(result["status"],"dispatched")
        self.assertEqual(result["receipts"][0]["evidence"]["launch_method"],"packaged_paint")
        self.assertEqual(result["verification"]["verified_steps"],0)

    def test_missing_explorer_is_not_dispatched(self):
        self.explorer.unlink()
        with patch.dict("os.environ",{"SystemRoot":str(self.system)}), \
             patch("operator_core.core.sys.platform","win32"), \
             patch("operator_core.core.subprocess.Popen") as launch:
            result=run_flow(self.engine,"open paint",approved=True)
            launch.assert_not_called()
        self.assertEqual(result["status"],"uncertain")
        evidence=result["receipts"][0]["evidence"]
        self.assertIn("Explorer executable missing",evidence["reason"])
        self.assertIn("allowlisted app installation",evidence["recovery"])

    def test_workspace_requires_existing_directory(self):
        self.engine.files.rmdir()
        with self.assertRaisesRegex(OperatorError,"workspace directory missing"):
            windows_launch_command("workspace",self.system,self.engine.files)

    def test_refuse_arbitrary_app_and_relative_system_root(self):
        with self.assertRaises(OperatorError):
            windows_launch_command("powershell",self.system,self.engine.files)
        with self.assertRaises(OperatorError):
            windows_launch_command("paint",Path("relative"),self.engine.files)

    def test_dispatch_error_has_method_and_no_retry(self):
        with patch.dict("os.environ",{"SystemRoot":str(self.system)}), \
             patch("operator_core.core.sys.platform","win32"), \
             patch("operator_core.core.subprocess.Popen",side_effect=PermissionError()) as launch:
            result=run_flow(self.engine,"open workspace\nlist files",approved=True)
            launch.assert_called_once()
        evidence=result["receipts"][0]["evidence"]
        self.assertIn("access denied (workspace_explorer)",evidence["reason"])
        self.assertEqual(len(result["receipts"]),1)
        self.assertEqual(result["status"],"uncertain")


if __name__=="__main__":
    unittest.main()
