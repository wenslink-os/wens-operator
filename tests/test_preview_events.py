"""Exercise delayed Tk modification callbacks without a display."""
import unittest
from unittest.mock import Mock
from operator_core.gui import Dashboard


class PreviewEvents(unittest.TestCase):
    def make_view(self, source):
        view=Dashboard.__new__(Dashboard)
        view.reviewed="list files"
        view.source=lambda:source
        view.editor=Mock()
        view.editor.edit_modified.return_value=True
        view.run_button=Mock()
        view.state=Mock()
        view.busy=False
        return view

    def test_queued_event_same_snapshot(self):
        view=self.make_view("list files")
        view.changed(None)
        self.assertEqual(view.reviewed,"list files")
        view.run_button.config.assert_not_called()

    def test_real_edit_invalidates(self):
        view=self.make_view("list files\nopen calculator")
        view.changed(None)
        self.assertIsNone(view.reviewed)
        view.run_button.config.assert_called_once_with(state="disabled")

    def test_preview_clears_pending_modified_flag(self):
        view=self.make_view("list files")
        view.show=Mock()
        view.preview()
        view.editor.edit_modified.assert_called_once_with(False)
        self.assertEqual(view.reviewed,"list files")

    def test_stale_snapshot_blocks_run_without_event(self):
        view=self.make_view("open calculator")
        view.start=Mock()
        view.run()
        view.start.assert_not_called()
