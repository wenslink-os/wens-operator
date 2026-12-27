import threading
import unittest
from unittest.mock import Mock, patch
from operator_core import com_worker
from operator_core.gui import Dashboard


class TestComWorker(unittest.TestCase):
    def test_mta_success_and_exception_cleanup(self):
        ole = Mock()
        for hr in (0, 1):
            ole.reset_mock()
            ole.CoInitializeEx.return_value = hr
            with patch.object(com_worker.sys, "platform", "win32"), patch.object(com_worker, "_ole", return_value=ole):
                with self.assertRaisesRegex(ValueError, "job failed"):
                    with com_worker.mta_worker():
                        raise ValueError("job failed")
            ole.CoInitializeEx.assert_called_once_with(None,0)
            ole.CoUninitialize.assert_called_once_with()

    def test_failed_init_does_not_execute_or_uninitialize(self):
        ole = Mock()
        ole.CoInitializeEx.return_value = -2147417850
        with patch.object(com_worker.sys, "platform", "win32"), patch.object(com_worker, "_ole", return_value=ole):
            with self.assertRaisesRegex(RuntimeError, "0x80010106"):
                with com_worker.mta_worker():
                    self.fail("Job executed without COM")
        ole.CoUninitialize.assert_not_called()

    def test_anchor_balanced_on_exception(self):
        ole = Mock()
        ole.CoIncrementMTAUsage.return_value = 0
        ole.CoDecrementMTAUsage.return_value = 0
        with patch.object(com_worker.sys, "platform", "win32"), patch.object(com_worker, "_ole", return_value=ole):
            with self.assertRaisesRegex(ValueError, "shutdown"):
                with com_worker.keep_mta_alive():
                    raise ValueError("shutdown")
        ole.CoIncrementMTAUsage.assert_called_once()
        ole.CoDecrementMTAUsage.assert_called_once()

    def test_non_windows_no_com(self):
        with patch.object(com_worker.sys, "platform", "linux"), patch.object(com_worker, "_ole") as ole:
            with com_worker.keep_mta_alive(), com_worker.mta_worker():
                pass
            ole.assert_not_called()

    def test_dashboard_worker_initializes_before_job_and_balances(self):
        view = Dashboard.__new__(Dashboard)
        view.invalidate = Mock()
        view.stop = Mock()
        view.state = Mock()
        view.show = Mock()
        view.editor = Mock()
        view.halt = Mock()
        view.controls = []
        import queue
        view.events = queue.Queue()
        ole = Mock()
        ole.CoInitializeEx.return_value = 0
        caller = threading.get_ident()
        def job():
            self.assertNotEqual(threading.get_ident(), caller)
            ole.CoInitializeEx.assert_called_once_with(None,0)
            ole.CoUninitialize.assert_not_called()
            return {"status":"verified"}
        with patch.object(com_worker.sys, "platform", "win32"), patch.object(com_worker, "_ole", return_value=ole):
            view.start(job,"Running")
            self.assertEqual(view.events.get(timeout=5),("done",{"status":"verified"}))
        ole.CoUninitialize.assert_called_once_with()

    def test_dashboard_blocks_job_on_com_error(self):
        view = Dashboard.__new__(Dashboard)
        view.invalidate = Mock()
        view.stop = Mock()
        view.state = Mock()
        view.show = Mock()
        view.editor = Mock()
        view.halt = Mock()
        view.controls = []
        import queue
        view.events = queue.Queue()
        ole = Mock()
        ole.CoInitializeEx.return_value = -2147417850
        job = Mock()
        with patch.object(com_worker.sys, "platform", "win32"), patch.object(com_worker, "_ole", return_value=ole):
            view.start(job,"Running")
            kind, reason = view.events.get(timeout=5)
        self.assertEqual(kind,"error")
        self.assertIn("0x80010106",reason)
        job.assert_not_called()
        ole.CoUninitialize.assert_not_called()
