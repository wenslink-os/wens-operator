"""Bounded English aliases for existing app, inventory and text search actions.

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
    r"(?:workspace files|files(?: (?:(?:stored|saved|located|kept) )?in (?:(?:my|the) )?workspace)?)",
    re.ASCII,
)
_RUNNING = re.compile(
    r"(?:list|show|display) (?:me )?(?:all )?(?:the )?"
    r"(?:running|open) (?:apps|applications)",
    re.ASCII,
)
_INSTALLED = re.compile(
    r"(?:list|show|display) (?:me )?(?:all )?(?:the )?"
    r"(?:installed (?:apps|applications|programs)|(?:apps|applications|programs) installed)"
    r"(?: on (?:this|my|the) (?:computer|pc))?",
    re.ASCII,
)

_INSTALLED_NAMES = re.compile(
    r"(?:get me|show me|list|display|give me) (?:the )?names of (?:the )?"
    r"(?:installed (?:apps|applications|programs)|(?:apps|applications|programs) installed)"
    r"(?: on (?:this|my|the) (?:computer|pc))?",
    re.ASCII,
)

# Only a single simple literal term, with an explicit workspace content scope.
# The existing search performs case-insensitive substring matching, not word boundaries.
_CONTENT = re.compile(
    r"(?:find|locate|show) (?:all )?occurrences of (?:(?:the )?(?:word|term) )?"
    r"(?P<query>[a-z0-9][a-z0-9_-]{0,63}) in (?:(?:my|the) )?workspace (?:documents|files)"
    r"|search for (?P<search_query>[a-z0-9][a-z0-9_-]{0,63}) in "
    r"(?:(?:my|the) )?workspace (?:documents|files)",
    re.ASCII | re.IGNORECASE,
)
# Explicit single-read prefixes that we will not ask a model to reinterpret if
# the full grammar did not match. E.g. unsupported filters or additional clauses
# must never silently disappear from a file-list/search request.
_READ_PREFIX = re.compile(
    r"(?:list|show|display) (?:me )?(?:all )?(?:(?:my|the) )?(?:workspace files|files)\b"
    r"|(?:find|locate|show) (?:all )?occurrences of\b"
    r"|(?:find|locate) (?:all )?files\b"
    r"|search for\b"
    r"|(?:list|show|display) (?:me )?(?:all )?(?:the )?"
    r"(?:installed (?:apps|applications|programs)|(?:apps|applications|programs) installed)\b"
    r"|(?:get me|show me|list|display|give me) (?:the )?names of (?:the )?"
    r"(?:installed (?:apps|applications|programs)|(?:apps|applications|programs) installed)\b",
    re.ASCII | re.IGNORECASE,
)
_NEGATIVE_PREFIX = re.compile(
    r"(?:do not|don't|never|not|avoid)\b", re.ASCII | re.IGNORECASE
)


def fallback_needs_explicit_command(text):
    """Conservative, narrow English guard, not a general semantic classifier.

    Invoke only after deterministic compilation failed. An explicit unhandled
    inventory/search or negative request needs clarification, not model guessing.
    Other natural requests remain eligible for reviewed model proposals.
    """
    if not isinstance(text, str) or not text.isascii():
        return False
    normalized = " ".join(text.lower().split())
    match = _SENTENCE.fullmatch(normalized)
    if not match:
        return False
    body = match["body"]
    return bool(_READ_PREFIX.match(body) or _NEGATIVE_PREFIX.match(body))


def english_alias(text):
    """Return a canonical existing command, or None for an unmatched sentence."""
    if (not isinstance(text, str) or not 1 <= len(text) <= 160
            or not text.isascii()
            or any((ord(ch) < 32 and ch != "\t") or ord(ch) == 127 for ch in text)):
        return None
    original = " ".join(text.split())
    normalized = original.lower()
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
    content = _CONTENT.fullmatch(original[match.start("body"):match.end("body")])
    if content:
        return "search text " + (content["query"] or content["search_query"])
    if _RUNNING.fullmatch(body) or body in ("which apps are open", "which applications are open"):
        return "list apps"
    if _INSTALLED.fullmatch(body) or _INSTALLED_NAMES.fullmatch(body):
        return "list installed apps"
    return None
