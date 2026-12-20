"""Synthetic timing and guard checks; no Windows input is dispatched."""
import unittest
from unittest.mock import Mock, patch
from dataclasses import replace

from operator_core.desktop import WindowsBackend, Word
from operator_core.core import OperatorError
from operator_core.tasks import perform_task, plan_task
from operator_core.native import NativeState
from test_tasks import WIN, frame, frames


class EarlyPollingTests(unittest.TestCase):
    def run_plan(self, samples, expression="7+5", early=True):
        backend = Mock()
        backend.observe.side_effect = samples
        sleep = Mock()
        result = perform_task(backend, plan_task(expression), sleep,
                              expected_window=WIN, initial_frame=frame("0"),
                              early_changed_display=early)
        return result, backend, [entry.args[0] for entry in sleep.call_args_list]

    def test_earlier_changed_observation_with_same_dispatch_and_proof(self):
        baseline, old, old_waits = self.run_plan(frames(["0", "7", "7", "7", "7", "5", "5", "12"]), early=False)
        candidate, new, waits = self.run_plan(frames(["0", "7", "7", "7", "7", "5", "5", "12"]))
        self.assertEqual(candidate["status"], "verified")
        self.assertEqual(candidate["evidence"]["steps"], baseline["evidence"]["steps"])
        self.assertEqual(new.click.call_args_list, old.click.call_args_list)
        self.assertEqual(new.observe.call_count, old.observe.call_count)
        self.assertEqual(old_waits, [.25] * 4)
        self.assertEqual(waits, [.15, .25, .15, .15])
        self.assertEqual(candidate["evidence"]["post_input_wait_requested_ms"], 700)
        self.assertEqual(candidate["evidence"]["post_input_observations"], 4)

    def test_delayed_value_keeps_later_wait_and_does_not_reclick(self):
        result, backend, waits = self.run_plan(frames(["0", "0", "7", "7", "7", "7", "5", "5", "12"]))
        self.assertEqual(result["status"], "verified")
        self.assertEqual(waits, [.15, .35, .25, .15, .15])
        self.assertEqual(backend.click.call_count, 4)
        self.assertEqual(result["evidence"]["post_input_observations"], 5)

    def test_missing_result_stops_after_three_observations(self):
        result, backend, waits = self.run_plan(frames(["0", "0", "0", "0"]))
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(backend.click.call_count, 1)
        self.assertEqual(waits, [.15, .35, .25])
        self.assertEqual(result["evidence"]["post_input_wait_requested_ms"], 750)

    def test_conflicting_ocr_is_not_retried(self):
        bad = frame("7", words=(Word("9", (5, 5, 30, 30), ("1",)*4),))
        result, backend, waits = self.run_plan([frame("0"), bad])
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(backend.click.call_count, 1)
        self.assertEqual(waits, [.15])

    def test_foreground_change_is_not_retried(self):
        result, backend, waits = self.run_plan([frame("0"), frame("7", window=replace(WIN, handle=99))])
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(backend.click.call_count, 1)
        self.assertEqual(waits, [.15])

    def test_unchanged_equals_never_verified(self):
        result, backend, waits = self.run_plan(frames(["0", "1", "1", "1", "1", "5", "5", "5"]), expression="1*5")
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(result["evidence"]["steps"][-1]["status"], "dispatched")
        self.assertEqual(backend.click.call_count, 4)
        self.assertEqual(waits, [.15, .25, .15, .25])

    def test_stop_before_post_input_observation(self):
        backend = Mock()
        backend.observe.return_value = frame("0")
        stopped = False
        def stop_on_sleep(delay):
            nonlocal stopped
            stopped = True
        def checkpoint():
            if stopped:
                raise OperatorError("Stop requested")
        result = perform_task(backend, plan_task("7+5"), stop_on_sleep,
                              checkpoint=checkpoint, expected_window=WIN,
                              initial_frame=frame("0"), early_changed_display=True)
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(backend.observe.call_count, 1)
        self.assertEqual(backend.click.call_count, 1)


class ObservationTimingTests(unittest.TestCase):
    def test_timings_only_for_completed_fresh_observations(self):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend.current = Mock(return_value=WIN)
        backend.capture_png = Mock(return_value=b"synthetic")
        backend.tesseract, backend.language = "tesseract", "eng"
        timing = dict(completed_observations=0, identity_ns=0, capture_ns=0, ocr_ns=0, uia_ns=0)
        backend._calculator_observation_timing = timing
        with patch("operator_core.desktop.ocr_png", return_value=()), patch(
                "operator_core.desktop.query_calculator", return_value=NativeState()), patch(
                "operator_core.desktop.time.perf_counter_ns", side_effect=[0, 10, 30, 60, 100, 150]):
            backend.observe()
        self.assertEqual(timing, dict(completed_observations=1, identity_ns=60, capture_ns=20, ocr_ns=30, uia_ns=40))
        backend.current.side_effect = [WIN, replace(WIN, handle=99)]
        with patch("operator_core.desktop.ocr_png", return_value=()), patch(
                "operator_core.desktop.query_calculator", return_value=NativeState()):
            with self.assertRaises(OperatorError):
                backend.observe()
        self.assertEqual(timing["completed_observations"], 1)
