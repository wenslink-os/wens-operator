"""Test semantic dispatch without interacting with real desktop windows."""
from pathlib import Path
import json
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch
from operator_core.core import Engine, OperatorError
from operator_core.desktop import Window
from operator_core.native import NativeButton, NativeState
from operator_core.semantic import describe_tree, execute_native_plan, inspect_ui
from operator_core.tasks import plan_task
from operator_core.workflow import compile_flow, run_flow
from operator_core.inventory import installed_apps


class Release080(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine=Engine(folder.name)
        self.window=Window(11,42,"Calculator","calculatorapp.exe",(0,0,600,600))

    def test_compile_and_preview(self):
        source='list installed apps\ninspect ui "Calculator"\nsemantic calculate 8*9'
        result=run_flow(self.engine,source)
        self.assertEqual([a["action"] for a in result["plan"]],
                         ["list_installed_apps","inspect_ui","semantic_calculate"])
        self.assertEqual(result["plan"][2]["plan"]["answer"],"72")
        self.assertEqual(self.engine.history(),[])
        for bad in ("inspect ui Calculator",'inspect ui ""',"semantic calculate 1/0",
                    "semantic click download"):
            with self.assertRaises(OperatorError):
                compile_flow(bad)

    def test_catalog_fixed_script(self):
        system=self.engine.root/"Windows"
        power=system/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
        power.parent.mkdir(parents=True)
        power.touch()
        with patch("operator_core.inventory.sys.platform","win32"), \
             patch.dict("os.environ",{"SystemRoot":str(system)}), \
             patch("subprocess.run") as call:
            call.return_value.stdout=json.dumps({"Name":"Paint","AppID":"Microsoft.Paint_8wekyb3d8bbwe!App"}).encode()
            value=installed_apps()
            self.assertEqual(value["applications"][0]["name"],"Paint")
            self.assertFalse(call.call_args.kwargs["shell"])
            self.assertIn("Get-StartApps",call.call_args.args[0][-1])
            self.assertEqual(call.call_args.kwargs["timeout"],25)
            call.return_value.stdout=b"not json"
            with self.assertRaises(OperatorError):
                installed_apps()

    def test_catalog_receipt_no_raw_names(self):
        catalog={"applications":[{"name":"private application","appid":"private-id"}],
                 "scope":"current-user Start menu apps","truncated":False}
        with patch("operator_core.workflow.installed_apps",return_value=catalog) as catalog_mock:
            run_flow(self.engine,"list installed apps")
            catalog_mock.assert_not_called()
            output=[]
            result=run_flow(self.engine,"list installed apps",approved=True,emit=output.append)
        self.assertEqual(result["status"],"verified")
        self.assertNotIn("private-id",str(self.engine.history()))
        self.assertIn("private-id",str(output))

    def test_tree_no_values_or_names(self):
        desktop=Mock()
        root=desktop.window.return_value.wrapper_object.return_value
        root.children.return_value=[Mock()]
        root.element_info.process_id=42
        root.element_info.control_type="Window"
        child=root.children.return_value[0]
        child.element_info.process_id=42
        child.element_info.control_type="Edit"
        child.element_info.automation_id="editor"
        child.children.return_value=[]
        child.is_visible.return_value=True
        child.is_enabled.return_value=True
        tree=describe_tree(self.window,desktop,lambda:None)
        self.assertEqual(tree["controls"],[{"type":"Edit","id":"editor","enabled":True}])
        child.window_text.assert_not_called()
        child.get_value.assert_not_called()

    def test_exact_ui_verification(self):
        selector={"window":"Calculator","id":"num7Button","type":"Button"}
        source="verify ui "+json.dumps(selector)
        self.assertEqual(compile_flow(source)[0]["action"],"verify_ui")
        backend=Mock()
        backend.current.return_value=self.window
        expected={"id":"num7Button","type":"Button"}
        rows=[{**expected,"enabled":True}]
        tree={"controls":rows,"nodes":1,"truncated":False}
        with patch("operator_core.semantic.describe_tree",return_value=tree):
            proof=inspect_ui("Calculator",Event(),lambda msg:None,0,
                             backend_factory=lambda _:backend,factory=Mock(),expected=expected)
            self.assertTrue(proof["selector_verified"])
            self.assertNotIn("num7Button",str(proof))
            rows.append(rows[0])
            with self.assertRaises(OperatorError):
                inspect_ui("Calculator",Event(),lambda msg:None,0,
                           backend_factory=lambda _:backend,factory=Mock(),expected=expected)
            rows.pop()
            tree["truncated"]=True
            with self.assertRaises(OperatorError):
                inspect_ui("Calculator",Event(),lambda msg:None,0,
                           backend_factory=lambda _:backend,factory=Mock(),expected=expected)

    def fixture(self):
        backend=Mock()
        backend.current.return_value=self.window
        backend.identify.return_value=self.window
        desktop=Mock()
        buttons=[]
        ui=[]
        for i,key in enumerate(["C","8","*","9","="]):
            box=(10*i,10,10*i+8,20)
            aid="test"+str(i)
            buttons.append(NativeButton(key,aid,box,42))
            element=Mock()
            element.element_info.automation_id=aid
            element.element_info.process_id=42
            element.is_visible.return_value=True
            element.is_enabled.return_value=True
            element.rectangle.return_value=Mock(left=box[0],top=box[1],right=box[2],bottom=box[3])
            ui.append(element)
        desktop.window.return_value.wrapper_object.return_value.descendants.return_value=ui
        display=["3"]
        for el,value in zip(ui,("0","8","8","9","72")):
            el.invoke.side_effect=lambda x=value:display.__setitem__(0,x)
        def observe(window):
            return NativeState("observed",tuple(buttons),display[0])
        def run():
            return execute_native_plan(backend,desktop,self.window,plan_task("8*9"),Event(),
                                       lambda msg:None,observe=observe,pause=lambda _:None)
        return backend,desktop,ui,display,run

    def test_native_success(self):
        backend,desktop,ui,display,run=self.fixture()
        status,evidence=run()
        self.assertEqual(status,"verified")
        self.assertEqual(evidence["answer"],"72")
        self.assertEqual(evidence["steps"][2]["status"],"dispatched")
        for el in ui:
            el.invoke.assert_called_once()
        backend.click.assert_not_called()
        backend.observe.assert_not_called()

    def test_reject_ambiguous_before_invocation(self):
        _,desktop,ui,_,run=self.fixture()
        desktop.window.return_value.wrapper_object.return_value.descendants.return_value=ui+[ui[0]]
        status,evidence=run()
        self.assertEqual(status,"failed")
        for el in ui:
            el.invoke.assert_not_called()

    def test_no_retry_on_wrong_result(self):
        _,_,ui,display,run=self.fixture()
        ui[-1].invoke.side_effect=lambda:display.__setitem__(0,"71")
        status,evidence=run()
        self.assertEqual(status,"uncertain")
        self.assertFalse(evidence["retry"])
        ui[-1].invoke.assert_called_once()

    def test_foreground_change_after_input(self):
        backend,_,ui,display,run=self.fixture()
        def switch():
            display[0]="8"
            backend.current.return_value=Window(12,99,"Other","other.exe",(0,0,600,600))
        ui[1].invoke.side_effect=switch
        status,evidence=run()
        self.assertEqual(status,"uncertain")
        ui[2].invoke.assert_not_called()

    def test_no_retry_on_invoke_exception(self):
        _,_,ui,_,run=self.fixture()
        ui[0].invoke.side_effect=RuntimeError("provider unavailable")
        status,evidence=run()
        self.assertEqual(status,"uncertain")
        ui[0].invoke.assert_called_once()
        ui[1].invoke.assert_not_called()
