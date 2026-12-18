"""Run with python -m unittest discover -s tests -p smoke_dashboard.py on a graphical desktop."""
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest

from operator_core.core import Engine
from operator_core.gui import Dashboard


class DashboardSmoke(unittest.TestCase):
    def test_startup_preview_before_event_drain(self):
        root=tk.Tk()
        self.addCleanup(root.destroy)
        with TemporaryDirectory() as folder:
            view=Dashboard(root,Engine(folder))
            view.preview()
            root.update()
            self.assertEqual(view.reviewed,"list files")
            self.assertEqual(view.run_button["state"],"normal")
            view.editor.insert("end","\nlist files")
            root.update()
            self.assertIsNone(view.reviewed)
            self.assertEqual(view.run_button["state"],"disabled")
            view.replace("show my files")
            view.make_draft()
            root.update()
            self.assertEqual(view.reviewed,"list files")
            self.assertEqual(view.engine.history(),[])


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

    def test_recording_and_resource_menu(self):
        root=tk.Tk()
        self.addCleanup(root.destroy)
        with TemporaryDirectory() as folder:
            engine=Engine(folder)
            view=Dashboard(root,engine)
            root.update()
            view.preview()
            view.run()
            deadline=time.monotonic()+10
            while view.busy and time.monotonic()<deadline:
                root.update()
                time.sleep(0.02)
            self.assertIsNotNone(view.last_recordable)
            from unittest.mock import patch
            from operator_core.operations import recording_source
            with patch("operator_core.gui.simpledialog.askstring",return_value="smoke"):
                view.record_last()
                deadline=time.monotonic()+10
                while view.busy and time.monotonic()<deadline:
                    root.update()
                    time.sleep(0.02)
                self.assertEqual(recording_source(engine,"smoke"),"list files")
                view.load_recording()
            self.assertEqual(view.reviewed,"list files")
            self.assertEqual(len(engine.history()),1)
            view.resources()
            deadline=time.monotonic()+10
            while view.busy and time.monotonic()<deadline:
                root.update()
                time.sleep(0.02)
            self.assertIn("workspace_disk_free_bytes",view.output.get("1.0","end"))
