from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from operator_core.desktop import Window, CALCULATOR_PACKAGE
from operator_core.native import query_calculator

WIN=Window(12,20,"Calculator","applicationframehost.exe",(100,50,600,500),90,CALCULATOR_PACKAGE)
def element(auto_id,pid,rect,name="",visible=True,enabled=True):
    mock=Mock()
    mock.element_info=SimpleNamespace(automation_id=auto_id,process_id=pid,name=name)
    mock.is_visible.return_value=visible
    mock.is_enabled.return_value=enabled
    mock.rectangle.return_value=SimpleNamespace(left=rect[0],top=rect[1],right=rect[2],bottom=rect[3])
    return mock

class NativeTests(TestCase):
    def test_exact_owned_visible_button(self):
        good=element("num7Button",90,(110,60,130,80))
        bad_pid=element("num8Button",91,(140,60,160,80))
        hidden=element("num9Button",90,(140,60,160,80),visible=False)
        outside=element("num6Button",90,(1,2,3,4))
        text=element("CalculatorResults",90,(110,60,130,80),"Display is 78")
        factory=Mock(); root=factory.return_value.window.return_value.wrapper_object.return_value
        root.descendants.side_effect=[[good,bad_pid,hidden,outside],[text]]
        state=query_calculator(WIN,factory)
        self.assertEqual(state.status,"observed")
        self.assertEqual([b.digit for b in state.buttons],["7"])
        self.assertEqual(state.buttons[0].box,(10,10,30,30))
        self.assertEqual(state.display,"78")
        factory.assert_called_once_with(backend="uia")

    def test_generic_host_never_queries(self):
        factory=Mock()
        window=Window(12,20,"Calculator","applicationframehost.exe",(100,50,600,500))
        self.assertEqual(query_calculator(window,factory).status,"not_applicable")
        factory.assert_not_called()
