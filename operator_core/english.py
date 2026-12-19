"""Bounded English aliases for existing app and read-only inventory actions.

No free-form rewriting, partial matches, payload modification, or new actions.
"""
import re

_APP_NAMES = {
    "calculator": "calculator",
    "calc": "calculator",
    "notepad": "editor",
    "editor": "editor",
    "text editor": "editor",
    "paint": "paint",
    "microsoft paint": "paint",
    "character map": "character map",
    "system information": "system information",
    "task manager": "task manager",
}

_SENTENCE = re.compile(
    r"(?:(?:please|kindly) )?"
    r"(?:(?:can|could|would|will) you (?:(?:please|kindly) )?)?"
    r"(?P<body>.+?)(?:,? please)?[.!?]?",
    re.ASCII,
)
_APP = re.compile(
    r"(?:open(?: up)?|launch|start) (?:the )?"
    r"(?P<name>[a-z]+(?: [a-z]+)*?)(?: (?:app|application))?",
    re.ASCII,
)
_WORKSPACE = re.compile(
    r"(?:open(?: up)?|launch) (?:(?:my|the) )?workspace(?: folder)?",
    re.ASCII,
)
_FILES = re.compile(
    r"(?:list|show|display) (?:me )?(?:all )?(?:(?:my|the) )?"
    r"(?:workspace files|files(?: in (?:(?:my|the) )?workspace)?)",
    re.ASCII,
)
_RUNNING = re.compile(
    r"(?:list|show|display) (?:me )?(?:all )?(?:the )?"
    r"(?:running|open) (?:apps|applications)",
    re.ASCII,
)
_INSTALLED = re.compile(
    r"(?:list|show|display) (?:me )?(?:all )?(?:the )?"
    r"installed (?:apps|applications)",
    re.ASCII,
)


def english_alias(text):
    """Return a canonical existing command, or None for an unmatched sentence."""
    if (not isinstance(text, str) or not 1 <= len(text) <= 160
            or not text.isascii()
            or any((ord(ch) < 32 and ch != "\t") or ord(ch) == 127 for ch in text)):
        return None
    normalized = " ".join(text.lower().split())
    match = _SENTENCE.fullmatch(normalized)
    if not match:
        return None
    body = match["body"]
    if _WORKSPACE.fullmatch(body):
        return "open workspace"
    app = _APP.fullmatch(body)
    if app and app["name"] in _APP_NAMES:
        return "open " + _APP_NAMES[app["name"]]
    if _FILES.fullmatch(body):
        return "list files"
    if _RUNNING.fullmatch(body) or body in ("which apps are open", "which applications are open"):
        return "list apps"
    if _INSTALLED.fullmatch(body):
        return "list installed apps"
    return None
