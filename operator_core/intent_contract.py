"""Narrow read-only intent contracts for model fallback.

A contract restricts the model's proposal; it never applies or rewrites one.
Unknown language remains subject to the existing review and compiler.
"""
import re

from .core import OperatorError, name_ok

_FLAGS = re.ASCII | re.IGNORECASE
_WORKSPACE = r"(?:(?:my|the) )?workspace"
_CONTENT_PREFIX = rf"which (?:of )?{_WORKSPACE} (?:files|documents) (?:mention|contain|include|reference) "
_CONTENT = re.compile(
    _CONTENT_PREFIX + r"""(?P<literal>[a-z0-9][a-z0-9_.-]{0,79}|"[^"\r\n]{1,100}"|'[^'\r\n]{1,100}')""",
    _FLAGS,
)
_NAME = r"(?P<name>[a-z0-9][a-z0-9_.-]{0,99})"
_EXISTS_PREFIX = r"(?:(?:tell me|let me know|confirm) (?:whether|if) |(?:does|is) )(?:the file |file )?"
_EXISTS = (
    re.compile(r"(?:tell me|let me know|confirm) (?:whether|if) (?:the file |file )?"
               + _NAME + rf" (?:exists|is present)(?: in {_WORKSPACE})?", _FLAGS),
    re.compile(r"does (?:the file |file )?" + _NAME + rf" exist(?: in {_WORKSPACE})?", _FLAGS),
    re.compile(r"is (?:the file |file )?" + _NAME + rf" present(?: in {_WORKSPACE})?", _FLAGS),
)
_CONTENT_START = re.compile(_CONTENT_PREFIX, _FLAGS)
_EXISTS_START = re.compile(
    _EXISTS_PREFIX + r"\S+ (?:(?:does not |doesn't )?exist(?:s)?|(?:is )?(?:not )?present)\b",
    _FLAGS,
)

_PROMPTS = {
    "search_text": """You translate one workspace CONTENT search request.
Return only a JSON array containing one command: ["search text literal"].
Copy the requested literal exactly, without surrounding quotation marks.
This searches text inside files, NOT filenames. Do not use find files or check.
Example: Which workspace files contain Budget? -> ["search text Budget"]
Example: Which workspace documents reference "Q4 Notes"? -> ["search text Q4 Notes"]
No extra actions. If impossible, return []. Preview only.""",
    "check_file": """You translate one workspace FILE EXISTENCE request.
Return only a JSON array containing one command: ["check filename"].
Copy the exact filename, including extension and letter case. No paths.
Do not use search text, find files, or list files to check existence.
Example: Does report.csv exist? -> ["check report.csv"]
Example: Is the file Plan.md present in my workspace? -> ["check Plan.md"]
No extra actions. If impossible, return []. Preview only.""",
}


def read_contract(text):
    """Return a single exact expected action or None; reject malformed covered forms."""
    if not isinstance(text, str):
        return None
    body = text.strip()
    if body.lower().startswith("please "):
        body = body[7:].strip()
    if body.endswith((".", "?", "!")):
        body = body[:-1].strip()
    covered = bool(_CONTENT_START.match(body) or _EXISTS_START.match(body))
    if not 1 <= len(body) <= 240 or not body.isascii() or not body.isprintable():
        if covered:
            raise OperatorError("Use a bounded, printable explicit workspace read command.")
        return None
    match = _CONTENT.fullmatch(body)
    if match:
        literal = match["literal"]
        if literal[0] in ('"', "'"):
            literal = literal[1:-1]
        if not literal or literal != literal.strip():
            raise OperatorError("Use a nonempty exact workspace text literal.")
        return {"action": "search_text", "query": literal}
    for pattern in _EXISTS:
        match = pattern.fullmatch(body)
        if match:
            return {"action": "check_file", "name": name_ok(match["name"])}
    if covered:
        raise OperatorError("Use an explicit command for this qualified workspace read request.")
    return None


def contract_prompt(contract):
    return _PROMPTS[contract["action"]]


def verify_contract(plan, contract):
    if contract is not None and plan != [contract]:
        raise OperatorError("Local model plan did not match the requested read-only action and literal. Review an explicit command.")
