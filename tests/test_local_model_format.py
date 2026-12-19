"""Regression tests for the exact bare response seen with Qwen on Windows."""
import json
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import Engine, OperatorError
from operator_core.reasoning import plan_request


class LocalModelFormatTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = Engine(folder.name)

    def propose(self, content, finish="stop"):
        with patch("operator_core.resources.memory_available", return_value=(2**30, 2**31)), \
             patch("operator_core.draft.urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps({
                "choices": [{"finish_reason": finish, "message": {"content": content}}],
                "usage": {"total_tokens": 232}
            }).encode()
            return plan_request(self.engine, "Please show all the files stored in my workspace.", 8080)

    def test_exact_observed_response(self):
        result = self.propose("list files")
        self.assertEqual(result["route"], "local-model")
        self.assertEqual(result["response_format"], "single-command")
        self.assertEqual(result["model_tokens"], 232)
        self.assertEqual(result["plan"], [{"action": "list_files"}])
        self.assertTrue(result["approval_required"])
        self.assertFalse(result["side_effects"])
        self.assertEqual(self.engine.history(), [])

    def test_json_array_still_accepted(self):
        result = self.propose('["list files", "list apps"]')
        self.assertEqual(result["response_format"], "json-array")
        self.assertEqual(len(result["plan"]), 2)

    def test_unsupported_or_malformed_output_rejected(self):
        for content in ('["list files"', '[]', '"list files"', '{"action":"list_files"}',
                        'delete all files', 'run powershell', '```list files```',
                        'list files\nlist apps', 'list files\u2028list apps',
                        'Here is your command: list files', 'list files; run shell',
                        '["list files\\u2028list apps"]', None):
            with self.subTest(content=content), self.assertRaises(OperatorError):
                self.propose(content)

    def test_truncated_response_rejected(self):
        with self.assertRaises(OperatorError):
            self.propose("list files", finish="length")

    def test_valid_write_command_is_still_preview_only(self):
        result = self.propose("note draft.txt: sample")
        self.assertEqual(result["plan"][0]["action"], "write_note")
        self.assertFalse(self.engine.path("draft.txt").exists())
        self.assertEqual(self.engine.history(), [])
