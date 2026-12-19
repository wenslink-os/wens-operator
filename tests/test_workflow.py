import tempfile
import unittest
from threading import Event
from unittest.mock import Mock, patch

from operator_core.core import Engine, OperatorError
from operator_core.desktop import WindowsBackend
from operator_core.voice import microphone
from operator_core.workflow import (compile_flow, load_flow, save_flow, run_flow,
                                    guard, Stopped, check_page)


class Workflows(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = Engine(folder.name)

    def test_assamese_preview(self):
        with patch("operator_core.workflow.WindowsBackend") as backend:
            result=run_flow(self.engine, "\u0997\u09a3\u0995\u09af\u09a8\u09cd\u09a4\u09cd\u09f0 \u0996\u09cb\u09b2\u0995\n\u09b9\u09bf\u099a\u09be\u09aa \u0995\u09f0\u0995 \u09ed \u09af\u09cb\u0997 \u09eb\n\u09ab\u09be\u0987\u09b2 \u09a6\u09c7\u0996\u09c1\u09f1\u09be\u0993\u0995")
            self.assertEqual(result["plan"][1]["plan"]["answer"],"12")
            backend.assert_not_called()
            self.assertEqual(self.engine.history(),[])

    def test_approved_files(self):
        output=[]
        result=run_flow(self.engine,"\u099f\u09cb\u0995\u09be demo.txt: \u09a8\u09ae\u09b8\u09cd\u0995\u09be\u09f0\n\u09aa\u09f0\u09c0\u0995\u09cd\u09b7\u09be demo.txt\nlist files",
                        approved=True,emit=output.append)
        self.assertEqual(result["status"],"verified")
        self.assertEqual(self.engine.path("demo.txt").read_text(encoding="utf-8"),"\u09a8\u09ae\u09b8\u09cd\u0995\u09be\u09f0")
        self.assertEqual(len(self.engine.history()),3)
        self.assertNotIn("\u09a8\u09ae\u09b8\u09cd\u0995\u09be\u09f0",str(output)+str(self.engine.history()))

    def test_json_compatibility(self):
        self.assertEqual(compile_flow('[{"action":"list_files"}]'),[{"action":"list_files"}])

    def test_preflight_all_lines(self):
        with self.assertRaises(OperatorError):
            run_flow(self.engine,"note a: test\nrun shell",approved=True)
        self.assertFalse(self.engine.path("a").exists())

    def test_invalid_plans(self):
        for value in ("","list files\n"*21,"verify page http://example.com x",
                      "verify page https://x:y@example.com x","verify page https://example.com:90 x"):
            with self.assertRaises(OperatorError):
                compile_flow(value)

    def test_reopen_without_execution(self):
        save_flow(self.engine,"daily","note a: hello")
        fresh=Engine(self.engine.root)
        self.assertEqual(load_flow(fresh,"daily"),"note a: hello")
        self.assertEqual(fresh.history(),[])
        with self.assertRaises(FileExistsError):
            save_flow(fresh,"daily","list files")
        with self.assertRaises(OperatorError):
            load_flow(fresh,"../x")

    def test_stops_before_next(self):
        stop=Event()
        def notify(msg):
            if "verified" in msg:
                stop.set()
        result=run_flow(self.engine,"list files\nnote a: hello",approved=True,stop=stop,emit=notify)
        self.assertEqual(result["status"],"stopped")
        self.assertFalse(self.engine.path("a").exists())

    def test_click_cancelled_during_motion(self):
        stop=Event()
        backend=WindowsBackend.__new__(WindowsBackend)
        backend.pointer=Mock()
        backend.current=lambda: "window"
        backend.pointer.position.return_value=(5,10)
        backend.pointer.moveTo.side_effect=lambda *a,**k:stop.set()
        backend.stop_check=lambda:guard(stop)
        with self.assertRaises(Stopped):
            backend.click("window",5,10)
        backend.pointer.click.assert_not_called()

    def test_voice_cancel(self):
        stop=Event()
        stop.set()
        with patch.dict("sys.modules",{"sounddevice":Mock()}):
            with self.assertRaisesRegex(OperatorError,"Recording stopped"):
                microphone(5,stop=stop)

    def test_uncertain_blocks_followup(self):
        with patch("operator_core.workflow.calculate",return_value=("uncertain",{})):
            result=run_flow(self.engine,"7+5\nnote a: hello",approved=True)
        self.assertEqual(result["status"],"uncertain")
        self.assertFalse(self.engine.path("a").exists())

    def test_multi_app_dispatch(self):
        with patch("operator_core.core.subprocess.Popen"), patch("operator_core.core.windows_launch_command",return_value=([r"C:\Windows\System32\notepad.exe"],"fixed_system_executable")), patch("operator_core.core.sys.platform","win32"), patch(
                "operator_core.core.webbrowser.open",return_value=True):
            result=run_flow(self.engine,"open editor\nopen https://example.org/\nlist files",approved=True)
        self.assertEqual(result["status"],"dispatched")
        self.assertEqual(len(result["receipts"]),3)

    def test_page_proof(self):
        page=Mock()
        page.url="https://example.org/"
        page.goto.return_value.status=200
        page.locator.return_value.inner_text.return_value="Example\nDomain"
        status,evidence=check_page(page,page.url,"example domain",Event())
        self.assertEqual(status,"verified")
        self.assertNotIn(page.url,str(evidence))
        with self.assertRaises(OperatorError):
            check_page(page,page.url,"missing",Event())

    def test_unavailable_browser_stops(self):
        with patch.dict("sys.modules",{"playwright.sync_api":None}):
            result=run_flow(self.engine,"verify page https://example.org/ Example\nnote a: hello",approved=True)
        self.assertEqual(result["status"],"failed")
        self.assertFalse(self.engine.path("a").exists())

    def test_browser_command(self):
        cmd="\u09aa\u09c3\u09b7\u09cd\u09a0\u09be \u09aa\u09f0\u09c0\u0995\u09cd\u09b7\u09be \u0995\u09f0\u0995 https://example.org/ Example Domain"
        with patch("operator_core.workflow.browse",return_value=("verified",{})) as browser:
            run_flow(self.engine,cmd)
            browser.assert_not_called()
            run_flow(self.engine,cmd,approved=True)
            browser.assert_called_once()
