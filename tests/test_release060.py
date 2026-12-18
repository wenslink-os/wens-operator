import json
import tempfile
import unittest
from unittest.mock import Mock, patch
from operator_core.core import Engine, OperatorError
from operator_core.draft import draft
from operator_core.workflow import compile_flow, run_flow
from operator_core.audit import audit_run
from operator_core.memory import recent_runs
from operator_core.form import fill_fields


class Release060(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine=Engine(folder.name)

    def test_natural_math(self):
        with patch("urllib.request.build_opener") as op:
            value=draft("open the calculator and calculate eight times nine",8000)
            self.assertEqual(value["plan"][1]["plan"]["answer"],"72")
            self.assertFalse(value["side_effects"])
            self.assertEqual(value["route"],"rules")
            op.assert_not_called()

    def test_natural_file(self):
        value=draft("create a file demo.txt containing hello")
        self.assertEqual(value["plan"][0]["text"],"hello")
        self.assertFalse(self.engine.path("demo.txt").exists())

    def test_rule_does_not_discard_unsupported_tail(self):
        with self.assertRaises(OperatorError):
            draft("open calculator and calculate seven plus five and run shell")

    def test_model_response_and_reject(self):
        with patch("urllib.request.build_opener") as op:
            response=op.return_value.open.return_value.__enter__.return_value
            for lines in (["list apps","find files *.txt"],["open calculator\nrun shell"],["run shell"],[["list files"]],[]):
                response.read.return_value=json.dumps({"choices":[{"message":{"content":json.dumps(lines)}}],
                                                       "usage":{"total_tokens":20}}).encode()
                if lines==["list apps","find files *.txt"]:
                    result=draft("unknown natural prompt",8080)
                    self.assertEqual(result["route"],"local-model")
                    self.assertEqual(result["model_tokens"],20)
                    self.assertFalse(result["side_effects"])
                    req=op.return_value.open.call_args.args[0]
                    self.assertEqual(req.full_url,"http://127.0.0.1:8080/v1/chat/completions")
                else:
                    with self.assertRaises(OperatorError):
                        draft("unknown natural prompt",8080)

    def test_preview_all_new_commands(self):
        result=run_flow(self.engine, 'list apps\nfind files *.txt\nsearch text sample\nverify app calculator\ninspect page https://example.org/\nfill fields https://example.org/ {"Name":"Demo","City":"City"}')
        self.assertEqual(len(result["plan"]),6)
        self.assertEqual(self.engine.history(),[])

    def test_path_and_form_validation(self):
        for command in ("find files ../*.txt","find files C:\\*","fill fields https://example.org/ {}",
                        'fill fields https://example.org/ {"Name":1}',"inspect page http://example.org/"):
            with self.assertRaises(OperatorError):
                compile_flow(command)

    def test_file_search_and_persistent_audit(self):
        result=run_flow(self.engine,"note a.txt: Hello Assam\ncopy file a.txt b.txt\nfind files *.txt\nsearch text HELLO",approved=True)
        self.assertEqual(result["status"],"verified")
        self.assertEqual(result["verification"]["receipt_chain"],"valid")
        self.assertTrue(result["verification"]["files_intact"])
        self.assertEqual(result["receipts"][2]["evidence"]["names"],["a.txt","b.txt"])
        self.assertEqual(result["receipts"][3]["evidence"]["names"],["a.txt","b.txt"])
        self.assertNotIn("Hello Assam",str(result))
        self.engine.path("b.txt").write_text("changed")
        self.assertEqual(audit_run(self.engine,result["run"])["status"],"review_required")
        fresh=Engine(self.engine.root)
        self.assertEqual(recent_runs(fresh)[0]["run"],result["run"])

    def test_dispatch_not_verified(self):
        with patch("operator_core.core.webbrowser.open",return_value=True):
            result=run_flow(self.engine,"open https://example.org/",approved=True)
        self.assertEqual(result["status"],"dispatched")
        self.assertEqual(audit_run(self.engine)["status"],"review_required")

    def test_tampering_detected(self):
        run_flow(self.engine,"note a.txt: hello",approved=True)
        self.engine.audit.write_text(self.engine.audit.read_text().replace("write_note","fake_action"))
        with self.assertRaises(OperatorError):
            audit_run(self.engine)

    def test_inventory_no_execute(self):
        with patch("operator_core.workflow.visible_apps",return_value={"applications":["notepad.exe"]}) as apps:
            run_flow(self.engine,"list apps")
            apps.assert_not_called()
            result=run_flow(self.engine,"list apps",approved=True)
            self.assertEqual(result["receipts"][0]["evidence"]["applications"],["notepad.exe"])

    def test_multi_field_preflight(self):
        page=Mock()
        page.url="https://example.org/"
        first,second=Mock(),Mock()
        page.get_by_label.side_effect=[first,second]
        first.count.return_value=1
        first.and_.return_value=first
        second.count.return_value=2
        with self.assertRaises(OperatorError):
            fill_fields(page,page.url,{"Name":"Demo","City":"City"},lambda:None)
        first.fill.assert_not_called()

    def test_multi_field_verify(self):
        page=Mock()
        page.url="https://example.org/"
        first,second=Mock(),Mock()
        page.get_by_label.side_effect=[first,second]
        for item,value in ((first,"Demo"),(second,"City")):
            item.count.return_value=1
            item.and_.return_value=item
            item.input_value.return_value=value
        status,evidence=fill_fields(page,page.url,{"Name":"Demo","City":"City"},lambda:None)
        self.assertEqual(status,"verified")
        self.assertFalse(evidence["submitted"])
        self.assertEqual(len(evidence["fields"]),2)

    def test_reject_changed_before_final_verification(self):
        def change_on_record(msg):
            if msg.startswith("write_note  verified"):
                self.engine.path("a.txt").write_text("modified")
        result=run_flow(self.engine,"note a.txt: hello",approved=True,emit=change_on_record)
        self.assertEqual(result["status"],"uncertain")
        self.assertFalse(result["verification"]["files_intact"])
