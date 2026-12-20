import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from operator_core.core import Engine, OperatorError
from operator_core.desktop import screen_shift, choose_calculator, Window, Frame
from operator_core.native import NativeButton, NativeState
from operator_core.tasks import plan_task
from operator_core.workflow import run_flow, calculate, save_flow
from operator_core.memory import suggest
from operator_core.form import fill_form
from operator_core.assamese import normalize, assamese_preview


class NewFeatures(unittest.TestCase):
    def test_boundary_shift(self):
        self.assertEqual(screen_shift((0,0,100,200),(1920,1080)),(0,0))
        dx,dy=screen_shift((1540,100,1940,800),(1920,1080))
        self.assertEqual((1540+dx,100+dy),(760,190))
        with self.assertRaises(OperatorError):
            screen_shift((0,0,3000,200),(1920,1080))

    def test_unique_window(self):
        win=Window(1,2,"Calculator","calculatorapp.exe",(10,10,400,500))
        self.assertEqual(choose_calculator([win]),win)
        for value in ([],[win,win]):
            with self.assertRaises(OperatorError):
                choose_calculator(value)

    def test_auto_clear_and_guarded_window(self):
        win=Window(1,2,"Calculator","calculatorapp.exe",(10,10,400,500))
        keys="7+5=C"
        buttons=tuple(NativeButton(c,c,(i*20,0,i*20+10,10),2) for i,c in enumerate(keys))
        def f(val):
            return Frame(win,"hash",(),NativeState("observed",buttons,val))
        with patch("operator_core.workflow.WindowsBackend") as factory, patch("operator_core.workflow.perform_task") as runner:
            b=factory.return_value
            b.prepare_calculator.return_value=win
            b.current.return_value=win
            b.observe.side_effect=[f("12"),f("12"),f("0")]
            runner.return_value={"status":"verified","evidence":{}}
            result=calculate(plan_task("7+5"),Event(),lambda _:None,0)
            self.assertEqual(result[0],"verified")
            self.assertEqual(result[1]["clear"]["status"],"zero_observed")
            b.click.assert_called_once()
            self.assertEqual(runner.call_args.kwargs["expected_window"],win)
            self.assertEqual(runner.call_args.kwargs["initial_frame"], f("0"))
            self.assertTrue(runner.call_args.kwargs["early_changed_display"])
            self.assertIs(b._calculator_fast_capture, True)
            self.assertIs(b._calculator_process_prefilter, True)
            self.assertEqual(result[1]["capture_policy"], "lossless_png_level_1_bounded")
            self.assertEqual(result[1]["uia_query_policy"], "owned_process_prefilter")
            self.assertEqual(result[1]["ocr_execution_policy"], "omp_thread_limit_1_requested")
            self.assertEqual(result[1]["observation_timing"]["completed_observations"], 0)

    def test_missing_clear_never_clicks(self):
        win=Window(1,2,"Calculator","calculatorapp.exe",(10,10,400,500))
        with patch("operator_core.workflow.WindowsBackend") as factory:
            b=factory.return_value
            b.prepare_calculator.return_value=win
            b.current.return_value=win
            b.observe.return_value=Frame(win,"hash",(),NativeState("observed",(),"0"))
            self.assertEqual(calculate(plan_task("7+5"),Event(),lambda _:None,0)[0],"failed")
            b.click.assert_not_called()

    def test_copy_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            e=Engine(d)
            e.path("a").write_bytes(b"hello")
            self.assertEqual(run_flow(e,"copy file a b",approved=True)["status"],"verified")
            self.assertEqual(e.path("b").read_bytes(),b"hello")
            self.assertEqual(run_flow(e,"copy file a b",approved=True)["status"],"uncertain")
            self.assertEqual(e.path("b").read_bytes(),b"hello")

    def test_saved_suggestions(self):
        with tempfile.TemporaryDirectory() as d:
            e=Engine(d)
            save_flow(e,"math","calculate seven plus five")
            save_flow(e,"files","list files")
            self.assertEqual(suggest(e,"calculate plus"),["math"])
            self.assertEqual(e.history(),[])

    def test_form_local_value(self):
        page=Mock()
        page.url="https://example.org/"
        field=page.get_by_label.return_value
        field.count.return_value=1
        field.and_.return_value=field
        field.input_value.return_value="Demo"
        result=fill_form(page,page.url,"Name","Demo",lambda:None)
        self.assertFalse(result[1]["submitted"])
        field.fill.assert_called_once_with("Demo",timeout=3000)
        field.count.return_value=2
        with self.assertRaises(OperatorError):
            fill_form(page,page.url,"Name","Demo",lambda:None)

    def test_form_reject_redirect(self):
        page=Mock()
        page.url="https://other.example/"
        with self.assertRaises(OperatorError):
            fill_form(page,"https://example.org/","Name","Demo",lambda:None)
        page.get_by_label.assert_not_called()

    def test_assamese_words(self):
        self.assertEqual(plan_task(normalize("\u09b8\u09be\u09a4 \u09af\u09cb\u0997 \u09aa\u09be\u0981\u099a\u0964"))["answer"],"12")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(OperatorError):
                assamese_preview(d)

    def test_form_preview_only(self):
        with tempfile.TemporaryDirectory() as d, patch("operator_core.workflow.browse") as browse:
            e=Engine(d)
            result=run_flow(e,'fill form https://example.org/ {"label":"Name","value":"Demo"}')
            self.assertEqual(result["plan"][0]["action"],"fill_form")
            browse.assert_not_called()
