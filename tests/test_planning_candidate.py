"""Regression coverage for the measured planning failures, not a blind benchmark."""
import json
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import Engine, OperatorError
from operator_core.draft import draft
from operator_core.english import english_alias, fallback_needs_explicit_command
from operator_core.reasoning import plan_request
from operator_core.workflow import compile_flow


CASES = (
    ("Please show all files stored in my workspace.", "list files"),
    ("Could you list my workspace files?", "list files"),
    ("Could you open Notepad?", "open editor"),
    ("Open calculator and calculate 8*9", "open calculator\ncalculate 8*9"),
    ("Open Notepad then open calculator", "open editor\nopen calculator"),
    ("Please create a file memo.txt containing Demo", "note memo.txt: Demo"),
    ("Please find all files matching *.txt", "find files *.txt"),
    ("Locate occurrences of the word Demo in the workspace documents.", "search text Demo"),
)

HOLDOUT = (
    ("Display all files saved in the workspace.", "list files"),
    ("Could you show me the files located in my workspace?", "list files"),
    ("Kindly list files kept in the workspace, please.", "list files"),
    ("Find all occurrences of the term Build_12 in my workspace files.", "search text Build_12"),
    ("Could you search for ABC-19 in the workspace documents?", "search text ABC-19"),
    ("Show occurrences of Report in workspace files.", "search text Report"),
)

GUARDS = (
    "Show all files stored in my workspace except secret.txt",
    "List workspace files and open a browser",
    "Find files matching ../*.txt",
    "Locate occurrences of the word Demo in the workspace documents and delete them",
    "Search for a multi word phrase in my workspace documents",
    "Search for Demo in C:\\Users\\Public",
    "Find occurrences of Demo in workspace files only if approved elsewhere",
    "Do not open calculator",
    "Please don't open Notepad",
    "Could you not open Notepad?",
    "Never open calculator",
    "Please avoid opening calculator",
)


class PlanningCandidateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = Engine(folder.name)

    def test_benchmark_regression(self):
        with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError("Unexpected model call")):
            for _ in range(3):
                for text, expected in CASES:
                    with self.subTest(text=text):
                        result = plan_request(self.engine, text, 8080)
                        self.assertEqual(result["plan"], compile_flow(expected))
                        self.assertEqual(result["model_tokens"], 0)
                        self.assertTrue(result["approval_required"])
                        self.assertFalse(result["side_effects"])
        self.assertEqual(self.engine.history(), [])
        self.assertEqual(list(self.engine.files.iterdir()), [])

    def test_developer_holdout_preserves_literal(self):
        for prompt, expected in HOLDOUT:
            with self.subTest(prompt=prompt):
                self.assertEqual(english_alias(prompt), expected)
                self.assertEqual(compile_flow(prompt), compile_flow(expected))
                self.assertEqual(draft(prompt)["route"], "rules")

    def test_unsupported_qualifiers_not_sent_to_model(self):
        with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError("Unexpected model call")):
            for prompt in GUARDS:
                with self.subTest(prompt=prompt):
                    self.assertIsNone(english_alias(prompt))
                    self.assertTrue(fallback_needs_explicit_command(prompt))
                    with self.assertRaises(OperatorError):
                        plan_request(self.engine, prompt, 8080)

    def test_payload_not_rewritten_or_refused(self):
        source = "note sample.txt: Please don't open calculator"
        self.assertIsNone(english_alias(source))
        self.assertFalse(fallback_needs_explicit_command(source))
        self.assertEqual(draft(source)["plan"][0]["text"], "Please don't open calculator")
        result = plan_request(self.engine, "show my workspace files then open calculator")
        self.assertEqual(result["route"], "rules-sequence")
        self.assertEqual(result["plan"], compile_flow("list files\nopen calculator"))

    def test_unmatched_model_requests_still_preview(self):
        with patch("operator_core.resources.memory_available", return_value=(2**30, 2**31)), \
             patch("operator_core.draft.urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": '["search text Demo"]'}}],
                "usage": {"total_tokens": 192}
            }).encode()
            result = plan_request(self.engine, "Which workspace documents mention Demo?", 8080)
            body = json.loads(opener.return_value.open.call_args.args[0].data)
            self.assertIn("No extra actions", body["messages"][0]["content"])
            self.assertIn("Do not use find files or check", body["messages"][0]["content"])
            self.assertEqual(result["intent_contract"], "search_text")
            self.assertEqual(result["route"], "local-model")
            self.assertEqual(result["model_tokens"], 192)
            self.assertEqual(result["plan"], compile_flow("search text Demo"))
            self.assertTrue(result["approval_required"])
            self.assertFalse(result["side_effects"])
        self.assertEqual(self.engine.history(), [])
