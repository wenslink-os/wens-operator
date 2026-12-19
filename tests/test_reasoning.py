import json
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import Engine, OperatorError
from operator_core.operations import record_flow
from operator_core.reasoning import diagnose, forget, memories, plan_request, remember
from operator_core.workflow import run_flow


class ReasoningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = Engine(self.tmp.name)
        result = run_flow(self.engine, "list files", approved=True)
        record_flow(self.engine, "inventory", "list files", result["run"], approved=True)

    def test_preview_then_recall_without_execution(self):
        before = self.engine.audit.read_bytes()
        preview = remember(self.engine, "daily inventory", "inventory")
        self.assertFalse(preview["side_effects"])
        self.assertEqual(memories(self.engine)["memories"], [])
        remember(self.engine, "daily inventory", "inventory", approved=True)
        with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError):
            result = plan_request(self.engine, " daily inventory ", 8080)
        self.assertEqual(result["route"], "task-memory")
        self.assertEqual(result["plan"], [{"action": "list_files"}])
        self.assertTrue(result["approval_required"])
        self.assertEqual(before, self.engine.audit.read_bytes())
        self.assertEqual(len(memories(self.engine)["memories"]), 1)
        self.assertNotIn("daily inventory", next(self.engine.root.glob("memo-*")).read_text())
        with self.assertRaises(OperatorError):
            plan_request(self.engine, "Daily inventory")

    def test_explicit_sequence_does_not_split_payload(self):
        result = plan_request(self.engine, "open calculator then calculate 8*9 then list files")
        self.assertEqual(result["route"], "rules-sequence")
        self.assertEqual([x["action"] for x in result["plan"]], ["open_app", "calculate", "list_files"])
        result = plan_request(self.engine, "note x.txt: first then list files")
        self.assertEqual(result["plan"][0]["text"], "first then list files")
        self.assertEqual(len(result["plan"]), 1)

    def test_no_shadow_or_overwrite(self):
        with self.assertRaises(OperatorError):
            remember(self.engine, "list files", "inventory", approved=True)
        remember(self.engine, "daily inventory", "inventory", approved=True)
        with self.assertRaises(OperatorError):
            remember(self.engine, "daily inventory", "inventory", approved=True)
        self.assertEqual(plan_request(self.engine, "list files", 8080)["route"], "rules")

    def test_forget_requires_approval(self):
        remember(self.engine, "daily inventory", "inventory", approved=True)
        forget(self.engine, "daily inventory")
        self.assertEqual(len(memories(self.engine)["memories"]), 1)
        forget(self.engine, "daily inventory", approved=True)
        self.assertEqual(memories(self.engine)["memories"], [])
        self.assertTrue((self.engine.root / "record-inventory.json").exists())

    def test_tampered_memory_refused_even_with_model(self):
        remember(self.engine, "daily inventory", "inventory", approved=True)
        path = next(self.engine.root.glob("memo-*"))
        item = json.loads(path.read_text())
        item["recording"] = "alternate"
        path.write_text(json.dumps(item))
        with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError):
            with self.assertRaises(OperatorError):
                plan_request(self.engine, "daily inventory", 8080)

    def test_changed_recording_refused(self):
        remember(self.engine, "daily inventory", "inventory", approved=True)
        path = self.engine.root / "record-inventory.json"
        data = json.loads(path.read_text())
        data["receipt_hashes"] = []
        path.write_text(json.dumps(data))
        with self.assertRaises(OperatorError):
            plan_request(self.engine, "daily inventory")

    def test_file_preflight_dependency_and_no_writes(self):
        result = plan_request(self.engine, "note x.txt: demo\ncopy file x.txt y.txt\ncheck y.txt")
        self.assertEqual(result["warnings"], [])
        self.assertFalse(self.engine.path("x.txt").exists())
        self.assertFalse(self.engine.path("y.txt").exists())
        self.engine.path("x.txt").write_text("original")
        result = plan_request(self.engine, "note x.txt: changed\ncopy file missing.txt y.txt\nnote y.txt: other")
        self.assertEqual([x["code"] for x in result["warnings"]],
                         ["destination_exists", "source_missing", "destination_exists"])
        self.assertEqual(self.engine.path("x.txt").read_text(), "original")

    def test_diagnosis_read_only(self):
        self.engine.path("x.txt").write_text("existing")
        result = run_flow(self.engine, "list files\nnote x.txt: new\nlist apps", approved=True)
        before = self.engine.audit.read_bytes()
        diagnostic = diagnose(self.engine, result["run"])
        self.assertEqual(diagnostic["last_recorded_status"], "uncertain")
        self.assertEqual(diagnostic["verified_steps"], 1)
        self.assertEqual(diagnostic["read_only_followup"], "list files")
        self.assertIn("already exists", diagnostic["guidance"])
        self.assertFalse(diagnostic["automatic_retry"])
        self.assertEqual(self.engine.audit.read_bytes(), before)
        self.assertEqual(self.engine.path("x.txt").read_text(), "existing")

    def test_chain_tamper_refused(self):
        self.engine.audit.write_text(self.engine.audit.read_text().replace("verified", "failed"))
        with self.assertRaises(OperatorError):
            diagnose(self.engine)

    def test_local_model_fallback_is_only_preview(self):
        proposal = {"status": "preview", "draft": "list files", "plan": [{"action": "list_files"}],
                    "route": "local-model", "model_tokens": 9, "side_effects": False}
        with patch("operator_core.reasoning.draft", side_effect=[OperatorError("unsupported"), proposal]) as mocked:
            result = plan_request(self.engine, "inventory please", 8080, "local")
        self.assertEqual(mocked.call_args.args, ("inventory please", 8080, "local"))
        self.assertEqual(result["route"], "local-model")
        self.assertTrue(result["approval_required"])
        self.assertFalse(result["side_effects"])
