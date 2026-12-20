"""Contract safety and model format checks; mocked inference, never a live AI score."""
import json
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import Engine, OperatorError
from operator_core.intent_contract import read_contract
from operator_core.reasoning import plan_request


class IntentContractTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = Engine(folder.name)

    def propose(self, prompt, content):
        with patch("operator_core.resources.memory_available", return_value=(2**30, 2**31)), \
             patch("operator_core.draft.urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": content}}],
                "usage": {"total_tokens": 115}
            }).encode()
            result = plan_request(self.engine, prompt, 8080, api_key="test-key")
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
            return result, json.loads(request.data)

    def test_measured_failures_are_constrained_without_switching_to_rules(self):
        for prompt, command, expected in (
            ("Which workspace documents mention Demo?", "search text Demo", {"action": "search_text", "query": "Demo"}),
            ("Tell me whether sample.txt exists.", "check sample.txt", {"action": "check_file", "name": "sample.txt"}),
        ):
            with self.subTest(prompt=prompt):
                result, body = self.propose(prompt, json.dumps([command]))
                self.assertEqual(result["route"], "local-model")
                self.assertEqual(result["plan"], [expected])
                self.assertEqual(result["intent_contract"], expected["action"])
                self.assertEqual(result["model_tokens"], 115)
                self.assertEqual(body["max_tokens"], 128)
                schema = body["response_format"]["json_schema"]["schema"]
                self.assertEqual(schema["type"], "array")
                self.assertEqual(schema["maxItems"], 1)
                self.assertTrue(result["approval_required"])
                self.assertFalse(result["side_effects"])
        self.assertEqual(self.engine.history(), [])
        self.assertEqual(list(self.engine.files.iterdir()), [])

    def test_new_forms_preserve_literal_and_filename(self):
        pairs = (
            ('Which of my workspace files contain "Case  Sensitive"?', {"action": "search_text", "query": "Case  Sensitive"}),
            ("Which workspace documents reference Alpha-9?", {"action": "search_text", "query": "Alpha-9"}),
            ("Does Quarterly.CSV exist in the workspace?", {"action": "check_file", "name": "Quarterly.CSV"}),
            ("Is the file Plan.md present in my workspace?", {"action": "check_file", "name": "Plan.md"}),
            ("Please confirm if ReadMe.txt exists.", {"action": "check_file", "name": "ReadMe.txt"}),
        )
        for prompt, expected in pairs:
            with self.subTest(prompt=prompt):
                self.assertEqual(read_contract(prompt), expected)

    def test_wrong_action_payload_or_extra_actions_are_refused(self):
        for prompt, answers in (
            ("Which workspace documents mention Demo?", [
                '["find files Demo*"]', '["search text demo"]', '["search text Demo", "open workspace"]',
                '["search text Demo", "note surprise.txt: hi"]', '[]', '["search text Other"]']),
            ("Tell me whether sample.txt exists.", [
                '["search text sample.txt"]', '["check SAMPLE.txt"]', '["check other.txt"]',
                '["check sample.txt", "copy file sample.txt other.txt"]', 'check sample.txt', '["check sample.txt"']),
        ):
            for answer in answers:
                with self.subTest(prompt=prompt, answer=answer), self.assertRaises(OperatorError):
                    self.propose(prompt, answer)
        self.assertEqual(self.engine.history(), [])
        self.assertEqual(list(self.engine.files.iterdir()), [])

    def test_no_model_guessing_for_malformed_covered_request(self):
        for prompt in (
            "Which workspace documents mention Demo and create a file?",
            "Which workspace files contain Demo except private.txt?",
            "Which workspace files contain two words?",
            "Which workspace files contain Demo\u200b?",
            "Which workspace files contain Demo\nthen open calculator?",
            "Which workspace files contain " + "a"*241,
            'Which workspace files contain "  Demo"?',
            "Tell me whether ../sample.txt exists.",
            "Tell me whether CON.txt exists.",
            "Tell me whether sample.txt exists then open it.",
            "Is sample.txt not present in my workspace?",
        ):
            with self.subTest(prompt=prompt):
                with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError("Unexpected model call")):
                    with self.assertRaises(OperatorError):
                        plan_request(self.engine, prompt, 8080)

    def test_generic_fallback_unchanged(self):
        result, body = self.propose("I need a backup of sample.txt named saved.txt.", '["copy file sample.txt saved.txt"]')
        self.assertNotIn("intent_contract", result)
        self.assertEqual(body["max_tokens"], 768)
        self.assertNotIn("response_format", body)
        self.assertIn("For whether a specific file exists", body["messages"][0]["content"])
        self.assertFalse(result["side_effects"])

    def test_explicit_commands_and_payloads_not_routed_to_contract(self):
        with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError("Unexpected model call")):
            self.assertEqual(plan_request(self.engine, "check sample.txt", 8080)["route"], "rules")
            result = plan_request(self.engine, "note x.txt: Tell me whether sample.txt exists.", 8080)
            self.assertEqual(result["plan"][0]["text"], "Tell me whether sample.txt exists.")
