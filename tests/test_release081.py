"""English-first presentation, optional localization, and compatibility regression."""
import subprocess
import sys
import unittest
from pathlib import Path

from operator_core.core import parse_command
from operator_core.draft import draft
from operator_core.workflow import compile_flow


class GlobalEditionTests(unittest.TestCase):
    def test_english_path_does_not_load_locale(self):
        code = (
            "import sys; from operator_core.workflow import compile_flow; "
            "compile_flow('list files\\nsemantic calculate 8*9'); "
            "assert 'operator_core.locale_as' not in sys.modules"
        )
        subprocess.run([sys.executable, "-c", code], check=True, timeout=15)

    def test_localized_plan_compatibility(self):
        from operator_core.locale_as import EXACT_COMMANDS, PREFIX_COMMANDS
        for localized, english in EXACT_COMMANDS.items():
            self.assertEqual(compile_flow(localized), compile_flow(english))
        for localized, english in PREFIX_COMMANDS.items():
            suffix = {
                "note": " a.txt: sample",
                "check": " a.txt",
                "open": " https://example.org/",
                "verify page": " https://example.org/ Example Domain",
                "copy file": " a.txt b.txt",
                "find files": " *.txt",
                "search text": " sample",
            }[english]
            self.assertEqual(compile_flow(localized+suffix),compile_flow(english+suffix))

    def test_unicode_payloads_preserved(self):
        value = "\u09a8\u09ae\u09b8\u09cd\u0995\u09be\u09f0"
        item=parse_command("note sample.txt: "+value)[0]
        self.assertEqual(item["text"],value)
        self.assertEqual(compile_flow("search text "+value)[0]["query"],value)

    def test_optional_draft_aliases(self):
        from operator_core.locale_as import DRAFT_ALIASES
        for local, english in DRAFT_ALIASES.items():
            self.assertEqual(draft(local)["draft"],english)

    def test_source_presentation_no_literal_bengali_assamese_script(self):
        root=Path(__file__).resolve().parents[1]
        paths=[root/"README.md",root/"SECURITY.md"]
        for sub in ("operator_core","docs","tests","packaging","scripts"):
            paths.extend(p for p in (root/sub).rglob("*") if p.is_file()
                         and p.suffix in (".py",".md",".txt",".ps1"))
        for path in paths:
            with self.subTest(path=path.relative_to(root)):
                text=path.read_text(encoding="utf-8")
                self.assertFalse(any(0x0980<=ord(c)<=0x09FF for c in text))


if __name__ == "__main__":
    unittest.main()
