import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from operator_core.desktop import Window
from operator_core.native import notepad_editor_focus

WINDOW = Window(1, 10, "QA - Notepad", "notepad.exe", (0, 0, 300, 200))


def provider():
    root = SimpleNamespace(CurrentProcessId=10, CurrentControlType=50032)
    element = SimpleNamespace(
        CurrentProcessId=10, CurrentControlType=50030, CurrentClassName="RichEditD2DPT",
        CurrentHasKeyboardFocus=True, CurrentIsKeyboardFocusable=True, CurrentIsEnabled=True,
        CurrentIsOffscreen=False, CurrentIsPassword=False,
        CurrentBoundingRectangle=SimpleNamespace(left=10, top=50, right=290, bottom=190),
        GetRuntimeId=Mock(return_value=[42, 110, 5]))
    client = Mock()
    client.ElementFromHandle.return_value = root
    client.GetFocusedElement.return_value = element
    client.CompareElements.side_effect = lambda a, b: a is b
    client.RawViewWalker.GetParentElement.return_value = root
    return client, root, element


class NotepadEditorTests(unittest.TestCase):
    def test_focus_identity_is_read_only(self):
        client, root, element = provider()
        self.assertEqual(notepad_editor_focus(WINDOW, client), (42, 110, 5))
        client.ElementFromHandle.assert_called_once_with(1)
        self.assertEqual(client.GetFocusedElement.call_count, 2)
        self.assertEqual(element.GetRuntimeId.call_count, 2)
        self.assertEqual({call[0] for call in client.mock_calls},
                         {"ElementFromHandle", "GetFocusedElement", "CompareElements",
                          "RawViewWalker.GetParentElement"})

    def test_default_provider_uses_pinned_pywinauto_layout(self):
        client, _, _ = provider()
        package = ModuleType("pywinauto")
        package.__path__ = []
        module = ModuleType("pywinauto.uia_defines")
        module.IUIA = Mock(return_value=SimpleNamespace(iuia=client))
        with patch.dict(sys.modules, {"pywinauto": package,
                                      "pywinauto.uia_defines": module,
                                      "pywinauto.windows": None}):
            self.assertEqual(notepad_editor_focus(WINDOW), (42, 110, 5))
        module.IUIA.assert_called_once_with()

    def test_disallowed_controls_and_processes(self):
        for prop, value in (
            ("CurrentControlType", 50004), ("CurrentClassName", "TextBox"),
            ("CurrentProcessId", 99), ("CurrentHasKeyboardFocus", False),
            ("CurrentIsKeyboardFocusable", False), ("CurrentIsEnabled", False),
            ("CurrentIsOffscreen", True), ("CurrentIsPassword", True),
            ("CurrentBoundingRectangle", SimpleNamespace(left=-1, top=50, right=290, bottom=190))
        ):
            with self.subTest(prop=prop):
                client, _, element = provider()
                setattr(element, prop, value)
                self.assertIsNone(notepad_editor_focus(WINDOW, client))

    def test_wrong_root_even_with_same_pid(self):
        client, _, element = provider()
        other = SimpleNamespace(CurrentProcessId=10, CurrentControlType=50032)
        client.RawViewWalker.GetParentElement.return_value = other
        self.assertIsNone(notepad_editor_focus(WINDOW, client))

    def test_focus_changes_during_tree_walk(self):
        client, _, element = provider()
        client.GetFocusedElement.side_effect = [element, object()]
        self.assertIsNone(notepad_editor_focus(WINDOW, client))

    def test_runtime_id_changes_during_tree_walk(self):
        client, _, element = provider()
        element.GetRuntimeId.side_effect = [[42, 5], [42, 7]]
        self.assertIsNone(notepad_editor_focus(WINDOW, client))

    def test_missing_or_excessive_runtime_id(self):
        for runtime in ([], list(range(33))):
            client, _, element = provider()
            element.GetRuntimeId.return_value = runtime
            self.assertIsNone(notepad_editor_focus(WINDOW, client))

    def test_intermediate_foreign_or_dialog_ancestor(self):
        for pid, control_type in ((99, 50033), (10, 50032), (10, 50009)):
            client, root, _ = provider()
            client.RawViewWalker.GetParentElement.side_effect = [
                SimpleNamespace(CurrentProcessId=pid, CurrentControlType=control_type), root]
            self.assertIsNone(notepad_editor_focus(WINDOW, client))

    def test_provider_failure_returns_none(self):
        client, _, _ = provider()
        client.GetFocusedElement.side_effect = OSError("provider not available")
        self.assertIsNone(notepad_editor_focus(WINDOW, client))
