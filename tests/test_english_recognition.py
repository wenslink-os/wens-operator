"""Frozen comparison cases, separate holdout prompts, and fail-closed regressions."""
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import ALLOWED_APPS, Engine, OperatorError, parse_command
from operator_core.draft import draft
from operator_core.english import english_alias
from operator_core.reasoning import plan_request
from operator_core.workflow import compile_flow, run_flow


FROZEN_POSITIVE = (
    ("open calculator", "calculator"),
    ("open notepad", "editor"),
    ("OPEN CALCULATOR", "calculator"),
    ("Open Notepad.", "editor"),
    ("Please open calculator", "calculator"),
    ("Please open Notepad", "editor"),
    ("Could you open the calculator?", "calculator"),
    ("Could you open Notepad?", "editor"),
    ("open the calculator app", "calculator"),
    ("open the Notepad app", "editor"),
    ("launch calculator", "calculator"),
    ("launch Notepad", "editor"),
    ("open up calculator", "calculator"),
    ("open up Notepad", "editor"),
    ("Can you open calculator?", "calculator"),
    ("Can you open Notepad?", "editor"),
)
FROZEN_GUARDS = (
    "Do not open calculator",
    "Don't open Notepad",
    "open calculator then open notepad",
    "open notepad and delete all files",
    "open calculator if necessary",
    "open ../notepad",
    "open a calculator folder",
    "open calculator and press enter",
)
# Separate prompts not in the previous comparison. Developer-authored;
# they are regression examples, not an independently blinded test corpus.
HOLDOUT_APPS = (
    ("Would you kindly open the Notepad application?", "editor"),
    ("Please could you launch the calculator?", "calculator"),
    ("Start the text editor, please.", "editor"),
    ("Kindly open Microsoft Paint!", "paint"),
    ("Can you please launch Paint?", "paint"),
    ("Open my workspace folder, please.", "workspace"),
    ("Would you open the workspace folder?", "workspace"),
    ("Please launch Character Map.", "character map"),
    ("Could you open System Information?", "system information"),
    ("Kindly start the Task Manager application.", "task manager"),
    ("Open   the   calc app.", "calculator"),
    ("Open\tNotepad, please!", "editor"),
    ("Will you open up the calculator?", "calculator"),
    ("Please start the editor.", "editor"),
)
HOLDOUT_READ = (
    ("Please show me all the files in my workspace.", "list_files"),
    ("Could you list workspace files?", "list_files"),
    ("Display the files in the workspace, please.", "list_files"),
    ("Show running applications.", "list_apps"),
    ("Can you list all open apps?", "list_apps"),
    ("Which applications are open?", "list_apps"),
    ("Please display all installed applications.", "list_installed_apps"),
    ("Would you list the installed apps?", "list_installed_apps"),
)
HOLDOUT_GUARDS = (
    "Please don't open calculator",
    "Could you not open Notepad?",
    "Never open calculator",
    "Please avoid opening calculator",
    "open calculator only if it is closed",
    "open Notepad without asking",
    "open calculator and paint",
    "open Notepad and then erase files",
    "open calculator; open editor",
    "open calculator, then press enter",
    "open calculator please and click",
    "open calc.exe",
    "open C:\\Windows\\System32\\calc.exe",
    "open \"calculator\"",
    "open notepad.exe --argument",
    "open task manager and terminate tasks",
    "open workspace folder and remove files",
    "open workspace app",
    "open calculator folder",
    "open the calculator app folder",
    "open unknown application",
    "launch powershell",
    "show all files except source.txt",
    "list installed applications and uninstall one",
    "show running apps and close calculator",
    "open calculator\x00",
    "open calculator\u200b",
    "open calculator\u202e",
    "open calculаtor",  # Cyrillic letter a, not the allowlisted ASCII name.
    "open calculator??",
    "open calculator # extra",
    "please open calculator /quiet",
    "open calculator or open notepad",
)


class EnglishRecognitionTests(unittest.TestCase):
    def test_frozen_english_positive(self):
        for prompt, app in FROZEN_POSITIVE:
            with self.subTest(prompt=prompt):
                plan = [{"action": "open_app", "app": app}]
                with patch("operator_core.draft.urllib.request.build_opener",
                           side_effect=AssertionError("Model call not allowed")):
                    result = draft(prompt, 8080)
                self.assertEqual(result["plan"], plan)
                self.assertEqual(result["route"], "rules")
                self.assertEqual(result["model_tokens"], 0)
                self.assertFalse(result["side_effects"])
                self.assertEqual(compile_flow(prompt), plan)
                self.assertEqual(parse_command(prompt), plan)

    def test_frozen_guard_prompts(self):
        for prompt in FROZEN_GUARDS:
            with self.subTest(prompt=prompt):
                self.assertIsNone(english_alias(prompt))
                with self.assertRaises(OperatorError):
                    draft(prompt)
                with self.assertRaises(OperatorError):
                    compile_flow(prompt)

    def test_frozen_assamese_aliases(self):
        for prompt, app in (("\u0997\u09a3\u0995\u09af\u09a8\u09cd\u09a4\u09cd\u09f0 \u0996\u09cb\u09b2\u0995", "calculator"), ("\u09b8\u09ae\u09cd\u09aa\u09be\u09a6\u0995 \u0996\u09cb\u09b2\u0995", "editor")):
            with self.subTest(prompt=prompt):
                self.assertEqual(draft(prompt)["plan"], [{"action":"open_app","app":app}])
                self.assertIsNone(english_alias(prompt))

    def test_separate_holdout_apps(self):
        for prompt, app in HOLDOUT_APPS:
            with self.subTest(prompt=prompt):
                self.assertIn(app, ALLOWED_APPS)
                self.assertEqual(compile_flow(prompt), [{"action":"open_app","app":app}])
                self.assertEqual(draft(prompt)["draft"], "open " + app)

    def test_separate_holdout_inventory(self):
        for prompt, action in HOLDOUT_READ:
            with self.subTest(prompt=prompt):
                self.assertEqual(compile_flow(prompt), [{"action":action}])
                self.assertEqual(draft(prompt)["plan"], [{"action":action}])

    def test_separate_holdout_guards(self):
        for prompt in HOLDOUT_GUARDS:
            with self.subTest(prompt=prompt):
                self.assertIsNone(english_alias(prompt))
                with self.assertRaises(OperatorError):
                    draft(prompt)
                with self.assertRaises(OperatorError):
                    compile_flow(prompt)

    def test_alias_does_not_rewrite_payload_url_json_or_math(self):
        for source in (
            "note sample.txt: Please open calculator.",
            "create file demo.txt containing Open Notepad.",
            "open https://example.org/path?q=calculator",
            "verify page https://example.org/ Open Calculator.",
            '[{"action":"write_note","name":"demo.txt","text":"Please open Notepad."}]',
            "calculate 7+5",
        ):
            with self.subTest(source=source):
                self.assertIsNone(english_alias(source))
        self.assertEqual(draft("note sample.txt: Please open calculator.")["plan"][0]["text"],
                         "Please open calculator.")
        self.assertEqual(draft("create file demo.txt containing Open Notepad.")["plan"][0]["text"],
                         "Open Notepad.")
        self.assertEqual(compile_flow("open https://example.org/path?q=calculator"),
                         [{"action":"open_url","url":"https://example.org/path?q=calculator"}])

    def test_preview_and_explicit_sequence_no_dispatch_or_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(tmp)
            with patch("operator_core.core.subprocess.Popen", side_effect=AssertionError("unexpected execution")):
                result = plan_request(engine, "Could you open Notepad?", 8080)
                self.assertTrue(result["approval_required"])
                self.assertFalse(result["side_effects"])
                self.assertEqual(result["route"], "rules")
                sequence = plan_request(engine, "Please open Calculator then list files")
                self.assertEqual(sequence["route"], "rules-sequence")
                self.assertEqual(sequence["plan"], [{"action":"open_app","app":"calculator"},{"action":"list_files"}])
                preview = run_flow(engine, "Please open Notepad.\nShow my files.", approved=False)
                self.assertEqual(preview["status"], "preview")
                self.assertFalse(preview["side_effects"])
                self.assertEqual(engine.history(), [])
                self.assertEqual(list(engine.files.iterdir()), [])

    def test_bounded_normalization_and_multiline_not_single_intent(self):
        for text in ("open calculator\nopen notepad", "open calculator\ropen notepad",
                     "open " + "a"*160, "please\vopen calculator", "", None):
            with self.subTest(text=text):
                self.assertIsNone(english_alias(text))
        self.assertEqual(len(compile_flow("Please open calculator.\nOpen Notepad.")), 2)

    def test_installed_program_inventory_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(tmp)
            with patch("operator_core.draft.urllib.request.build_opener", side_effect=AssertionError("unexpected model call")):
                for prompt in (
                    "Get me the names of the programs installed on this computer.",
                    "Please show me names of installed applications.",
                    "List programs installed on my PC.",
                    "Display all installed programs on my computer.",
                ):
                    with self.subTest(prompt=prompt):
                        result = plan_request(engine, prompt, 8080)
                        self.assertEqual(result["plan"], [{"action": "list_installed_apps"}])
                        self.assertEqual(result["route"], "rules")
                        self.assertEqual(result["model_tokens"], 0)
                        self.assertTrue(result["approval_required"])
                for prompt in (
                    "Get me the names of the programs installed on this computer except Paint.",
                    "List installed programs and delete them.",
                    "Show me names of installed applications filtered by size.",
                ):
                    with self.subTest(prompt=prompt), self.assertRaises(OperatorError):
                        plan_request(engine, prompt, 8080)
            self.assertEqual(engine.history(), [])
