import subprocess
import sys
import tempfile
import unittest
from operator_core.core import Engine

class LockTests(unittest.TestCase):
    def test_cross_process_contention_and_release(self):
        with tempfile.TemporaryDirectory() as folder:
            engine=Engine(folder)
            command=[sys.executable,"-m","operator_core","--root",folder,"run","list files","--apply"]
            with engine.lock():
                result=subprocess.run(command,capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,1)
                self.assertIn("Workspace is busy",result.stderr)
            result=subprocess.run(command,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(len(engine.history()),1)
