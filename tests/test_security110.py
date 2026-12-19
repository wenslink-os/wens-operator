import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from operator_core.core import Engine, OperatorError, parse_command, windows_launch_command
from operator_core.local_server import runtime_environment
from operator_core.workflow import check_page, run_flow

class Security110(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.engine=Engine(self.root/"operator")
        self.system=self.root/"Windows"
        (self.system/"System32").mkdir(parents=True)

    def test_windows_exes_never_searched_on_path(self):
        for app,filename in (("editor","notepad.exe"),("calculator","calc.exe")):
            target=self.system/"System32"/filename
            with self.assertRaises(OperatorError):
                windows_launch_command(app,self.system,self.engine.files)
            target.touch()
            with patch.dict(os.environ,{"SystemRoot":str(self.system)}), \
                 patch("operator_core.core.sys.platform","win32"), \
                 patch("operator_core.core.subprocess.Popen") as proc:
                result=run_flow(self.engine,"open "+app,approved=True)
                self.assertEqual(result["status"],"dispatched")
                self.assertEqual(proc.call_args.args[0],[str(target)])
                self.assertEqual(proc.call_args.kwargs["cwd"],str(target.parent))
                self.assertFalse(proc.call_args.kwargs["shell"])

    def test_external_runtime_does_not_inherit_secrets(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"private","GITHUB_TOKEN":"private",
                                    "PATH":"unexpected","LLAMA_ARG_HOST":"unexpected",
                                    "TEMP":"test"}):
            env=runtime_environment(self.root/"llama-server.exe","runtime-key")
        for name in ("OPENAI_API_KEY","GITHUB_TOKEN","LLAMA_ARG_HOST"):
            self.assertNotIn(name,env)
        self.assertNotIn("unexpected",env["PATH"])
        self.assertEqual(env["LLAMA_API_KEY"],"runtime-key")

    def test_redirect_cannot_verify_wrong_page(self):
        page=Mock()
        page.url="https://other.example/"
        page.goto.return_value.ok=True
        page.locator.return_value.inner_text.return_value="expected"
        with self.assertRaises(OperatorError):
            check_page(page,"https://approved.example/","expected",Event())
        page.locator.assert_not_called()

    def test_ambiguous_urls_refused(self):
        for url in ("https://example.org\\@other.example/", "https://example.org:99999/"):
            with self.assertRaises(OperatorError):
                parse_command("open "+url)
