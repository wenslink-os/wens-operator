import json
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

from operator_core.core import Engine, OperatorError, windows_launch_command
from operator_core.local_server import ManagedServer, configuration
from operator_core.reasoning import plan_request, recovery_preview
from operator_core.workflow import compile_flow, run_flow
from operator_core.doctor import inspect_dependencies


class Release100Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.engine=Engine(self.root/"workspace")
        self.exe=self.root/"llama-server.exe"
        self.exe.write_bytes(b"fake")
        self.model=self.root/"sample.gguf"
        self.model.write_bytes(b"GGUF")
        self.server=ManagedServer()
        self.addCleanup(self.server.stop)

    def test_profiles_and_memory_guard(self):
        with patch("operator_core.local_server.memory_available",return_value=(2**30,2**31)):
            for mode,layers in (("low-ram",0),("cpu",0),("gpu",99)):
                self.assertEqual(configuration(str(self.exe),str(self.model),mode)[2]["gpu_layers"],layers)
        with patch("operator_core.local_server.memory_available",return_value=(1,2**31)):
            with self.assertRaises(OperatorError):
                configuration(str(self.exe),str(self.model),"cpu")

    def test_invalid_model_refused(self):
        self.model.write_bytes(b"invalid")
        with patch("operator_core.local_server.subprocess.Popen") as proc:
            with self.assertRaises(OperatorError):
                self.server.start(self.exe,self.model)
            proc.assert_not_called()

    def test_owned_authenticated_launch_and_stop(self):
        fake=Mock()
        fake.poll.return_value=None
        with patch("operator_core.local_server.subprocess.Popen",return_value=fake) as launch, \
             patch("operator_core.local_server._port",return_value=43210), \
             patch("operator_core.local_server.memory_available",return_value=(2**30,2**31)), \
             patch("operator_core.local_server._request",side_effect=[
                 {"status":"ok"}, urllib.error.HTTPError("http://127.0.0.1",401,"Unauthorized",{},None),
                 {"data":[{"id":"local"}]}]) as request:
            result=self.server.start(self.exe,self.model)
            self.assertTrue(result["authenticated"])
            self.assertEqual(result["port"],43210)
            cmd=launch.call_args.args[0]
            self.assertIn("127.0.0.1",cmd)
            self.assertIn("--parallel",cmd)
            self.assertEqual(launch.call_args.kwargs["env"]["LLAMA_API_KEY"],self.server.key)
            self.assertNotIn(self.server.key,cmd)
            self.assertNotIn(self.server.key,str(result))
            self.assertEqual(request.call_args.args,(43210,"/v1/models",self.server.key))
            self.server.stop()
            fake.terminate.assert_called_once()
            self.assertIsNone(self.server.key)

    def test_unauthenticated_server_refused_and_stopped(self):
        fake=Mock()
        fake.poll.return_value=None
        with patch("operator_core.local_server.subprocess.Popen",return_value=fake), \
             patch("operator_core.local_server.memory_available",return_value=(2**30,2**31)), \
             patch("operator_core.local_server._request",side_effect=[{"status":"ok"},{}]):
            with self.assertRaisesRegex(OperatorError,"authentication"):
                self.server.start(self.exe,self.model)
            fake.terminate.assert_called_once()
            self.assertFalse(self.server.active())

    def test_cancel_before_launch(self):
        stop=threading.Event()
        stop.set()
        with patch("operator_core.local_server.memory_available",return_value=(2**30,2**31)), \
             patch("operator_core.local_server.subprocess.Popen") as proc:
            with self.assertRaises(OperatorError):
                self.server.start(self.exe,self.model,stop=stop)
            proc.assert_not_called()

    def test_managed_key_in_header_not_receipts(self):
        with patch("operator_core.resources.memory_available",return_value=(2**30,2**31)), \
             patch("operator_core.draft.urllib.request.build_opener") as opener:
            response=opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value=json.dumps({"choices":[{"message":{"content":'["list files"]'}}]}).encode()
            result=plan_request(self.engine,"Please show all the files stored in my workspace.",43210,
                                api_key="secret-test")
            req=opener.return_value.open.call_args.args[0]
            self.assertEqual(req.get_header("Authorization"),"Bearer secret-test")
            self.assertNotIn("secret-test",str(result))
            self.assertTrue(result["approval_required"])
            self.assertEqual(self.engine.history(),[])

    def test_fixed_app_allowlist(self):
        system=self.root/"Windows"
        directory=system/"System32"
        directory.mkdir(parents=True)
        for name,exe in (("character map","charmap.exe"),("system information","msinfo32.exe"),("task manager","Taskmgr.exe")):
            target=directory/exe
            target.write_bytes(b"fake")
            self.assertEqual(compile_flow("open "+name),[{"action":"open_app","app":name}])
            self.assertEqual(windows_launch_command(name,system,self.engine.files),([str(target)],"fixed_system_executable"))
            target.unlink()
            with self.assertRaises(OperatorError):
                windows_launch_command(name,system,self.engine.files)
        with self.assertRaises(OperatorError):
            compile_flow("open powershell")

    def test_doctor_read_only(self):
        value=inspect_dependencies(self.engine)
        self.assertEqual(value["status"],"observed")
        self.assertIn("tkinter",value["module_discovery"])
        self.assertEqual(self.engine.history(),[])


    def test_recovery_is_read_only_preview(self):
        self.engine.path("existing.txt").write_text("original")
        run=run_flow(self.engine,"note existing.txt: new",approved=True)
        before=self.engine.audit.read_bytes()
        result=recovery_preview(self.engine,run["run"])
        self.assertEqual(result["route"],"receipt-recovery")
        self.assertEqual(result["plan"],[{"action":"list_files"}])
        self.assertFalse(result["automatic_retry"])
        self.assertTrue(result["approval_required"])
        self.assertEqual(before,self.engine.audit.read_bytes())
        self.assertEqual(self.engine.path("existing.txt").read_text(),"original")
