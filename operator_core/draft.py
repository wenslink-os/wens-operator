"""Local-only natural language proposal. A draft can never execute."""
import json
import re
import urllib.request
from .core import OperatorError
from .planner import NoRedirect
from .workflow import compile_flow
from .locales import draft_alias
from .english import english_alias, fallback_needs_explicit_command
from .intent_contract import read_contract, contract_prompt, verify_contract

SYSTEM = """Return only a JSON array of 1 to 20 single-line commands. Supported commands:
open calculator
open editor
open paint
open workspace
open character map
open system information
open task manager
calculate 8*9
list files
list apps
list installed apps
inspect ui "Calculator"
verify ui {"window":"Calculator","id":"num7Button","type":"Button"}
semantic calculate 8*9
verify app calculator
note demo.txt: text
check demo.txt
copy file demo.txt backup.txt
find files *.txt
search text phrase
open https://example.org/
inspect page https://example.org/
verify page https://example.org/ Example Domain
fill form https://example.org/ {"label":"Name","value":"Demo"}
fill fields https://example.org/ {"Name":"Demo","City":"Demo City"}
No shell, scripts, arbitrary apps, deletion, login, submission, or sensitive fields.
Use filenames without paths. If impossible return []. Do not invent URLs or content.
Use only actions explicitly requested, in order. Do not infer extra app launches or file writes.
For listing workspace files, use list files alone; opening Explorer is a separate action.
For a filename pattern use find files; for a literal in file contents use search text.
For whether a specific file exists, use check filename, not search text.
Examples: find files *.csv matches names; search text Revenue matches contents; check report.csv checks existence.
If a condition, exclusion, negation or other constraint is unsupported, return [].
Every proposed action will be reviewed by the user.
Output format examples (including brackets and quotes):
["list files"]
["open calculator", "calculate 8*9"]
Return only the JSON array, without prose or Markdown."""


def _rule(text):
    # Natural-language aliases are deliberately bounded and never discard extra clauses.
    canonical = english_alias(text)
    if canonical is not None:
        return canonical
    translated=draft_alias(text.casefold().rstrip("?"))
    if translated!=text.casefold().rstrip("?"):
        return translated
    m=re.fullmatch(r"(?:please )?open (?:the )?calculator and calculate (.+)",text,re.I)
    if m:
        return "open calculator\ncalculate "+m[1]
    m=re.fullmatch(r"(?:please )?find (?:all )?files (?:matching|named) (\S+)",text,re.I)
    if m:
        return "find files "+m[1]
    m=re.fullmatch(r"(?:please )?create (?:a )?file (\S+) (?:containing|with text) (.+)",text,re.I)
    if m:
        return "note "+m[1]+": "+m[2]
    return text


def draft(text, port=None, model="local", *, api_key=None):
    if not isinstance(text,str) or not text.strip() or len(text.encode("utf-8"))>8192:
        raise OperatorError("Use a request up to 8 KiB.")
    command=_rule(text.strip())
    try:
        plan=compile_flow(command)
        return {"status":"preview","draft":command,"plan":plan,"route":"rules","model_tokens":0,"side_effects":False}
    except OperatorError:
        if port is None or text.lstrip().startswith("["):
            raise
    if type(port) is not int or not 1<=port<=65535 or not isinstance(model,str) or not 1<=len(model)<=128:
        raise OperatorError("Invalid local model settings.")
    if fallback_needs_explicit_command(text):
        raise OperatorError("Use an explicit supported command or workflow; this request is not safe to infer.")
    contract = read_contract(text.strip())
    from .resources import memory_available
    free, _ = memory_available()
    if free is not None and free < 512 * 1024 ** 2:
        raise OperatorError("Local model request paused: less than 512 MiB available system RAM.")
    payload={"model":model,"temperature":0,"max_tokens":128 if contract else 768,"messages":[
        {"role":"system","content":contract_prompt(contract) if contract else SYSTEM},{"role":"user","content":text}]}
    if contract:
        # Restrict generation to one command (or refusal), not its meaning.
        # The independently compiled plan still must satisfy the exact contract.
        payload["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "wens_single_read_plan",
            "schema": {"type": "array", "items": {"type": "string", "maxLength": 512},
                       "minItems": 0, "maxItems": 1}}}
    body=json.dumps(payload).encode("utf-8")
    headers={"Content-Type":"application/json"}
    if api_key is not None:
        if not isinstance(api_key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",api_key):
            raise OperatorError("Invalid managed server credential.")
        headers["Authorization"]="Bearer "+api_key
    req=urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",data=body,
                               headers=headers,method="POST")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with opener.open(req,timeout=30) as response:
            raw=response.read(262145)
        if len(raw)>262144:
            raise OperatorError("Local model reply is too large.")
        answer=json.loads(raw)
        choice=answer["choices"][0]
        if type(choice) is not dict:
            raise OperatorError("Local model response contains an invalid choice.")
        if choice.get("finish_reason") not in (None,"stop"):
            raise OperatorError("Local model response did not finish normally.")
        content=choice["message"]["content"]
        if type(content) is not str:
            raise OperatorError("Local model response must contain text.")
        response_format="json-array"
        try:
            lines=json.loads(content)
        except json.JSONDecodeError:
            # Some small models emit a bare command despite the JSON instruction.
            # Never repair malformed JSON, strip prose, or split unstructured text.
            if contract:
                raise OperatorError("Contract model output must be a JSON array.")
            if (not content or not content.isprintable() or
                    content.lstrip().startswith(("[","{",'"',"'","`"))):
                raise OperatorError("Local model output must be a JSON array or one supported command.")
            lines=[content.strip()]
            response_format="single-command"
        if (type(lines) is not list or not 1<=len(lines)<=20 or
                any(type(line) is not str or not line.strip() or not line.isprintable() or
                    line.lstrip().startswith("[") for line in lines)):
            raise OperatorError("Model must return a bounded array of command lines.")
        command="\n".join(lines)
        plan=compile_flow(command)
        if response_format=="single-command" and len(plan)!=1:
            raise OperatorError("Plain model output must compile to exactly one action.")
        verify_contract(plan, contract)
        usage=answer.get("usage") or {}
        count=usage.get("total_tokens") if isinstance(usage,dict) else None
        return {"status":"preview","draft":command,"plan":plan,"route":"local-model",
                "model_tokens":count if type(count) is int and count>=0 else None,
                "response_format":response_format,"side_effects":False,
                **({"intent_contract":contract["action"]} if contract else {})}
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        raise OperatorError("Local model unavailable or invalid response.") from exc
