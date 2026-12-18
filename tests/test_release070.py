import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from operator_core.core import Engine, OperatorError
from operator_core.workflow import run_flow, compile_flow
from operator_core.operations import (record_flow, recording_source, recordings, schedule_add,
    schedule_cancel, schedule_tick, schedules, outcomes)
from operator_core.resources import snapshot
from operator_core.draft import draft

PAST = "2000-01-01T00:00:00+05:30"
FUTURE = "9998-01-01T00:00:00+00:00"


class Release070(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = Engine(folder.name)

    def test_record_preview_and_replay(self):
        source = "list files\nfind files *.txt"
        result = run_flow(self.engine, source, approved=True)
        self.assertEqual(record_flow(self.engine, "demo", source, result["run"])["status"], "preview")
        self.assertEqual(recordings(self.engine), [])
        record_flow(self.engine, "demo", source, result["run"], approved=True)
        self.assertEqual(recordings(self.engine), ["demo"])
        self.assertEqual(recording_source(self.engine, "demo"), source)
        self.assertEqual(run_flow(self.engine, recording_source(self.engine, "demo"))["status"], "preview")
        self.assertEqual(len(self.engine.history()), 2)

    def test_record_refuses_mismatched_and_incomplete(self):
        result = run_flow(self.engine, "list files", approved=True)
        for source in ("list files\nlist files", "list files ", "find files *.txt"):
            with self.assertRaises(OperatorError):
                record_flow(self.engine, "bad", source, result["run"], approved=True)
        result = run_flow(self.engine, "check missing.txt\nlist files", approved=True)
        with self.assertRaises(OperatorError):
            record_flow(self.engine, "bad", "check missing.txt\nlist files", result["run"], approved=True)

    def test_record_tamper_and_duplicate(self):
        source = "list files"
        result = run_flow(self.engine, source, approved=True)
        record_flow(self.engine, "demo", source, result["run"], approved=True)
        with self.assertRaises(OperatorError):
            record_flow(self.engine, "DEMO", source,result["run"],approved=True)
        path = self.engine.root / "record-demo.json"
        original=json.loads(path.read_text())
        for key,value in (("source","open editor"),("receipt_hashes",[]),("plan_sha256","bad")):
            path.write_text(json.dumps({**original,key:value}))
            with self.assertRaises(OperatorError):
                recording_source(self.engine,"demo")

    def test_schedule_preview_and_restriction(self):
        self.assertEqual(schedule_add(self.engine,"demo",PAST,"list files")["status"],"preview")
        self.assertEqual(schedules(self.engine),[])
        for source in ("open paint","note a.txt: hello","calculate 8*9","copy file a.txt b.txt",
                       "inspect page https://example.org/","check a.txt"):
            with self.assertRaises(OperatorError):
                schedule_add(self.engine,"demo",PAST,source,approved=True)
        with self.assertRaises(OperatorError):
            schedule_add(self.engine,"demo","2026-12-19T09:00:00","list files",approved=True)

    def test_schedule_persistence_one_shot(self):
        schedule_add(self.engine,"demo",PAST,"list files",approved=True)
        schedule_add(self.engine,"future",FUTURE,"list files",approved=True)
        fresh=Engine(self.engine.root)
        self.assertEqual(schedule_tick(fresh)["status"],"finished")
        self.assertEqual(schedule_tick(fresh)["status"],"idle")
        self.assertEqual(len(fresh.history()),1)
        self.assertEqual([v["state"] for v in schedules(fresh)],["finished","pending"])
        with self.assertRaises(OperatorError):
            schedule_add(fresh,"DEMO",PAST,"list files",approved=True)

    def test_schedule_cancel_and_interrupted(self):
        schedule_add(self.engine,"demo",PAST,"list files",approved=True)
        schedule_cancel(self.engine,"demo")
        self.assertEqual(schedules(self.engine)[0]["state"],"pending")
        schedule_cancel(self.engine,"demo",approved=True)
        schedule_add(self.engine,"interrupted",PAST,"list files",approved=True)
        with patch("operator_core.operations.run_flow",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                schedule_tick(self.engine)
        self.assertEqual(schedule_tick(self.engine)["status"],"idle")
        self.assertEqual([v["state"] for v in schedules(self.engine)],["cancelled","running"])
        self.assertEqual(self.engine.history(),[])

    def test_schedule_claim_precedes_execution(self):
        schedule_add(self.engine,"demo",PAST,"list files",approved=True)
        def execute(*args,**kwargs):
            self.assertEqual(schedule_tick(self.engine)["status"],"idle")
            return run_flow(*args,**kwargs)
        with patch("operator_core.operations.run_flow",side_effect=execute):
            self.assertEqual(schedule_tick(self.engine)["status"],"finished")
        self.assertEqual(len(self.engine.history()),1)

    def test_schedule_tamper(self):
        schedule_add(self.engine,"demo",PAST,"list files",approved=True)
        path=self.engine.root/"job-demo.json"
        item=json.loads(path.read_text())
        item["source"]="open editor"
        path.write_text(json.dumps(item))
        with self.assertRaises(OperatorError):
            schedule_tick(self.engine)
        self.assertEqual(self.engine.history(),[])

    def test_outcomes_and_error_recovery(self):
        run_flow(self.engine,"note a.txt: hello",approved=True)
        failure=run_flow(self.engine,"note a.txt: again\nlist files",approved=True)
        self.assertIn("already exists",failure["receipts"][0]["evidence"]["recovery"])
        with patch("operator_core.core.webbrowser.open",return_value=True):
            run_flow(self.engine,"open https://example.org",approved=True)
        self.assertEqual(outcomes(self.engine)["recorded_steps"],{"verified":1,"dispatched":1,"other":1})
        self.assertEqual(self.engine.path("a.txt").read_text(),"hello")

    def test_resource_guard(self):
        value=snapshot(self.engine.root)
        self.assertGreater(value["workspace_disk_total_bytes"],0)
        with patch("operator_core.resources.memory_available",return_value=(100,1024)):
            with patch("urllib.request.build_opener") as opener:
                with self.assertRaisesRegex(OperatorError,"memory|RAM"):
                    draft("unknown prompt",8000)
                opener.assert_not_called()
            self.assertEqual(draft("list files",8000)["route"],"rules")

    def test_allowlisted_app_dispatch(self):
        self.assertEqual(compile_flow("open paint")[0]["app"],"paint")
        self.assertEqual(compile_flow("open workspace")[0]["app"],"workspace")
        system=self.engine.root/"Windows"
        system.mkdir()
        (system/"explorer.exe").touch()
        with patch.dict("os.environ",{"SystemRoot":str(system)}), patch("operator_core.core.sys.platform","win32"), patch("operator_core.core.subprocess.Popen") as popen:
            result=run_flow(self.engine,"open workspace",approved=True)
            self.assertEqual(result["status"],"dispatched")
            args=popen.call_args.args[0]
            self.assertEqual(args[1],str(self.engine.files))
            self.assertFalse(popen.call_args.kwargs["shell"])
        with self.assertRaises(OperatorError):
            compile_flow("open powershell")
