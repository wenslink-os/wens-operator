import json
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from operator_core.core import Engine, OperatorError
from operator_core.desktop import Frame, Window, Word
from operator_core.native import NativeButton, NativeState, query_calculator
from operator_core.tasks import execute_task, perform_task, plan_task, screen
from operator_core.voice import voice_preview

WIN = Window(10, 20, "Calculator", "calculatorapp.exe", (40, 50, 540, 550))
KEYS = "0123456789+-*/="
BUTTONS = tuple(NativeButton(k, str(i), (i*20, 80, i*20+16, 98), 20)
                for i, k in enumerate(KEYS))


def frame(value, window=WIN, buttons=BUTTONS, words=()):
    return Frame(window, "hash", words, NativeState("observed", buttons, value, (0, 0, 400, 60)))


def frames(values):
    return [frame(v) for v in values]


def simulate(observations, command="7+5"):
    backend = Mock()
    backend.observe.side_effect = observations
    result = perform_task(backend, plan_task(command), lambda _: None)
    return result, backend.click.call_count


class TaskTests(unittest.TestCase):
    def test_examples(self):
        for cmd, answer in [("what is seven plus five?", "12"), ("\u09b9\u09bf\u099a\u09be\u09aa \u0995\u09f0\u0995 \u09ed \u09af\u09cb\u0997 \u09eb", "12"),
                            ("3 minus 8", "-5"), ("999 × 999", "998001"),
                            ("one divided by eight", "0.125"), ("0/5", "0")]:
            self.assertEqual(plan_task(cmd)["answer"], answer)

    def test_invalid(self):
        for cmd in ("", "7+5;open editor", "07+1", "1/0", "1/3", "1+1+1", "1000*1", "7**2"):
            with self.assertRaises(OperatorError):
                plan_task(cmd)

    def test_success(self):
        result, count = simulate(frames(["0","0","7", "7","7","7", "7","7","5", "5","5","12"]))
        self.assertEqual((result["status"], count), ("verified", 4))
        self.assertEqual(result["evidence"]["steps"][1]["status"], "dispatched")

    def test_wrong_baseline(self):
        result, count = simulate([frame("7")])
        self.assertEqual((result["status"], count), ("failed", 0))

    def test_window_switch(self):
        result, count = simulate(frames("007")+[frame("7", Window(2,20,"Calculator","calculatorapp.exe", WIN.bounds))])
        self.assertEqual((result["status"], count), ("uncertain", 1))

    def test_wrong_result_no_retry(self):
        result, count = simulate(frames("00999"))
        self.assertEqual((result["status"], count), ("uncertain", 1))

    def test_moved_before_dispatch(self):
        moved = tuple(NativeButton(b.digit, b.automation_id, (1,2,3,4),20)
                      if b.digit=="7" else b for b in BUTTONS)
        result, count = simulate([frame("0",buttons=moved)]+frames("00777777555")+[frame("12")])
        self.assertEqual((result["status"], count), ("verified",4))
        self.assertEqual(result["evidence"]["steps"][0]["relocations"],1)

    def test_missing_equals_stops_before_first_input(self):
        result, count = simulate([frame("0",buttons=BUTTONS[:-1])])
        self.assertEqual((result["status"], count), ("failed", 0))

    def test_unchanged_answer(self):
        result, count = simulate(frames("001111115555"),"1*5")
        self.assertEqual((result["status"], count), ("uncertain", 4))

    def test_conflicting_ocr_stops(self):
        words = tuple(Word(n,(5,5,30,30),("1",)*4) for n in ("7","8"))
        with self.assertRaises(OperatorError):
            screen(frame("7",words=words))

    def test_error_after_possible_input(self):
        result, count = simulate(frames("00")+[OSError("lost focus")])
        self.assertEqual((result["status"],count),("uncertain",1))

    def test_crosscheck(self):
        word = Word("7",(5,5,30,30),("1",)*4)
        keypad = Word("9",(5,80,30,90),("1",)*4)
        self.assertEqual(screen(frame("7",words=(word,keypad))),("7","uia+ocr"))
        with self.assertRaises(OperatorError):
            screen(frame("5",words=(word,)))

    def test_real_receipt_and_preview(self):
        with tempfile.TemporaryDirectory() as d, patch("operator_core.tasks.WindowsBackend") as factory:
            engine = Engine(d)
            args = SimpleNamespace(command="7+5",apply=False,delay=0,window="Calculator",tesseract="tesseract",language="eng")
            self.assertEqual(execute_task(engine,args)["status"], "preview")
            factory.assert_not_called()
            args.apply = True
            factory.return_value.observe.return_value = frame("3")
            result = execute_task(engine,args)
            self.assertEqual(engine.history()[0]["run"],result["run"])
            self.assertNotIn("7+5",engine.audit.read_text())

    def test_voice_grammar(self):
        vosk = Mock()
        rec = vosk.KaldiRecognizer.return_value
        rec.AcceptWaveform.return_value = False
        with tempfile.TemporaryDirectory() as d, patch.dict(sys.modules,{"vosk":vosk}), patch(
                "operator_core.voice.microphone",return_value=b"\x10\x00"*100):
            rec.FinalResult.return_value = json.dumps({"text":"seven plus five"})
            result = voice_preview(d,commands=True)
            self.assertFalse(result["side_effects"])
            self.assertEqual(result["plan"]["calculator"]["answer"],"12")
            self.assertIn("[unk]",json.loads(vosk.KaldiRecognizer.call_args.args[2]))
            rec.FinalResult.return_value = json.dumps({"text":"seven [unk] five"})
            self.assertIsNone(voice_preview(d,commands=True)["plan"])

    def test_native_operator_ids(self):
        controls=[]
        for name in ("plusButton","minusButton","multiplyButton","divideButton","equalButton","otherButton"):
            button=Mock()
            button.element_info=SimpleNamespace(automation_id=name,process_id=20)
            button.rectangle.return_value=SimpleNamespace(left=50,top=60,right=70,bottom=80)
            controls.append(button)
        factory=Mock()
        root=factory.return_value.window.return_value.wrapper_object.return_value
        root.descendants.side_effect=[controls,[]]
        self.assertEqual([b.digit for b in query_calculator(WIN,factory).buttons],list("+-*/="))
