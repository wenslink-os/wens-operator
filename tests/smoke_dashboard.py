"""Run with python -m unittest discover -s tests -p smoke_dashboard.py on a graphical desktop."""
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest

from operator_core.core import Engine
from operator_core.gui import Dashboard


class DashboardSmoke(unittest.TestCase):
    def test_review_edit_run(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        with TemporaryDirectory() as folder:
            engine = Engine(folder)
            view = Dashboard(root, engine)
            root.update()
            view.replace("note smoke.txt: reviewed\ncheck smoke.txt")
            view.preview()
            root.update()
            self.assertIsNotNone(view.reviewed)
            view.editor.insert("end","\nlist files")
            root.update()
            self.assertIsNone(view.reviewed)
            view.run()
            self.assertEqual(engine.history(),[])
            view.preview()
            view.run()
            deadline=time.monotonic()+10
            while view.busy and time.monotonic()<deadline:
                root.update()
                time.sleep(0.02)
            self.assertEqual(view.state.get(),"Verified")
            self.assertEqual(len(engine.history()),3)
            self.assertIsNone(view.reviewed)
