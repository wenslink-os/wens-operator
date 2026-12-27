import unittest
from threading import Event
from unittest.mock import Mock, patch
from operator_core.core import OperatorError
from operator_core.desktop import Window, WindowsBackend
from operator_core.tasks import plan_task, DIGITS, TEENS, TENS
from operator_core.workflow import calculate, compile_flow

def english(n):
    if n < 10:
        return DIGITS[n]
    if n < 20:
        return TEENS[n-10]
    if n < 100:
        return TENS[n//10-2] + ((" " + DIGITS[n%10]) if n%10 else "")
    return DIGITS[n//100] + " hundred" + ((" and " + english(n%100)) if n%100 else "")

class NumberTests(unittest.TestCase):
    def test_all_numbers(self):
        for n in range(1000):
            for cmd in (f"{english(n)} plus zero", f"zero plus {english(n)}"):
                self.assertEqual(plan_task(cmd)["answer"],str(n))
    def test_equivalent_plans(self):
        for words,numeric in [("eighty-four divided by seven","84/7"),
                              ("nine hundred ninety nine times one hundred and one","999*101"),
                              ("twenty minus thirty","20-30")]:
            self.assertEqual(plan_task(words),plan_task(numeric))
        self.assertEqual(compile_flow("calculate eighty four divided by seven\nlist files"),
                         compile_flow("calculate 84 divided by 7\nlist files"))
    def test_bad_words(self):
        for cmd in ("one thousand plus one","zero hundred plus one",
                    "three hundred and zero plus one","twenty zero plus one",
                    "one hundred and plus five","one two plus three","twenty nineteen plus one",
                    "eighty-four","five plus six; open editor","one hundred hundred plus two",
                    "1e2+2","01+1","seven plus five then open calculator"):
            with self.subTest(cmd=cmd), self.assertRaises(OperatorError):
                plan_task(cmd)

class FocusTests(unittest.TestCase):
    def setUp(self):
        self.win=Window(1,2,"Calculator","calculatorapp.exe",(10,10,400,500))
        self.other=Window(3,4,"Calculator","calculatorapp.exe",(10,10,400,500))
        self.backend=WindowsBackend.__new__(WindowsBackend)
        self.backend.user=Mock()
        self.backend.pointer=Mock()
        self.backend.pointer.size.return_value=(1920,1080)
        self.backend.find_calculator=Mock(return_value=self.win)
        self.backend.identify=Mock(return_value=self.win)
        self.backend.user.GetForegroundWindow.return_value=99
    def test_focus_once(self):
        self.backend.prepare_calculator(lambda:None)
        self.backend.prepare_calculator(lambda:None,activate=False,expected=self.win)
        self.backend.user.SetForegroundWindow.assert_called_once_with(1)
    def test_already_foreground(self):
        self.backend.user.GetForegroundWindow.return_value=1
        self.backend.prepare_calculator(lambda:None)
        self.backend.user.SetForegroundWindow.assert_not_called()
    def test_changed_identity_blocks(self):
        self.backend.find_calculator.return_value=self.other
        with self.assertRaises(OperatorError):
            self.backend.prepare_calculator(lambda:None,activate=False,expected=self.win)
        self.backend.user.SetForegroundWindow.assert_not_called()
    def test_post_move_verification(self):
        self.backend.identify.side_effect=[self.win,self.other]
        with self.assertRaises(OperatorError):
            self.backend.prepare_calculator(lambda:None)
        self.backend.user.SetForegroundWindow.assert_not_called()
    def test_workflow_refusal_no_click(self):
        with patch("operator_core.workflow.WindowsBackend") as factory:
            b=factory.return_value
            b.prepare_calculator.return_value=self.win
            b.current.return_value=self.other
            with self.assertRaises(OperatorError):
                calculate(plan_task("7+5"),Event(),lambda _:None,0)
            b.click.assert_not_called()
