"""Preview-only reasoning and explicit, receipt-bound task memory."""
import re
import os
import sys
from pathlib import Path

from .core import OperatorError, canonical, digest, name_ok, WINDOWS_FIXED_APPS, WINDOWS_EXTRA_APPS, windows_launch_command
from .draft import draft
from .operations import _path, _read, _write, _validated_recording
from .workflow import compile_flow, recovery_hint

EFFECTS = {
    "list_files": "read_workspace", "find_files": "read_workspace",
    "search_text": "read_workspace", "check_file": "read_workspace",
    "list_apps": "read_desktop", "list_installed_apps": "read_desktop",
    "inspect_ui": "read_desktop", "verify_ui": "read_desktop",
    "verify_calculator": "read_desktop",
    "write_note": "create_file", "copy_file": "create_file",
    "open_app": "app_dispatch", "open_url": "network_dispatch",
    "calculate": "desktop_input", "semantic_calculate": "desktop_input",
    "verify_page": "network_read", "inspect_page": "network_read",
    "fill_form": "network_and_form_input", "fill_fields": "network_and_form_input",
}


def _key(request):
    if (not isinstance(request, str) or not request.strip()
            or len(request.encode("utf-8")) > 8192):
        raise OperatorError("Use a request up to 8 KiB.")
    return digest(request.strip().encode("utf-8"))


def _binding(record):
    return digest(canonical(record))


def _memo(engine, path, key):
    item = _read(path)
    if (set(item) != {"request_sha256", "recording", "recording_sha256", "checksum"}
            or item["request_sha256"] != key
            or item["checksum"] != digest(canonical({k: v for k, v in item.items() if k != "checksum"}))):
        raise OperatorError("Task memory checksum mismatch.")
    name = name_ok(item["recording"])
    record = _validated_recording(engine, name)
    if item["recording_sha256"] != _binding(record):
        raise OperatorError("Task memory recording changed.")
    return item, record


def remember(engine, request, name, *, approved=False):
    key = _key(request)
    name = name_ok(name).lower()
    # A remembered alias cannot shadow a valid deterministic command.
    try:
        draft(request)
    except OperatorError:
        pass
    else:
        raise OperatorError("This request already has a deterministic rule.")
    if _sequence(request) is not None:
        raise OperatorError("This request already has a deterministic sequence.")
    with engine.lock():
        path = _path(engine, "memo", key)
        if path.exists():
            raise OperatorError("Task memory already exists. Forget it explicitly first.")
        record = _validated_recording(engine, name)
        item = {"request_sha256": key, "recording": name,
                "recording_sha256": _binding(record)}
        if approved:
            _write(path, {**item, "checksum": digest(canonical(item))})
        return {"status": "remembered" if approved else "preview", **item,
                "side_effects": approved}


def memories(engine):
    with engine.lock():
        items = []
        for path in sorted(engine.root.glob("memo-*.json")):
            key = path.stem[5:]
            if not re.fullmatch(r"[0-9a-f]{64}", key):
                raise OperatorError("Invalid task memory filename.")
            item, _ = _memo(engine, path, key)
            items.append({k: item[k] for k in ("request_sha256", "recording")})
    return {"status": "observed", "memories": items}


def forget(engine, request, *, approved=False):
    key = _key(request)
    with engine.lock():
        path = _path(engine, "memo", key)
        if not path.is_file():
            raise OperatorError("Task memory not found.")
        if approved:
            path.unlink()
    return {"status": "forgotten" if approved else "preview",
            "request_sha256": key, "side_effects": approved}


def _recall(engine, key):
    with engine.lock():
        path = _path(engine, "memo", key)
        if not path.exists():
            return None
        item, record = _memo(engine, path, key)
        source = record["source"]
        return {"status": "preview", "draft": source, "plan": compile_flow(source),
                "route": "task-memory", "recording": item["recording"],
                "model_tokens": 0, "side_effects": False}


def _annotate(engine, proposal):
    effects, warnings = [], []
    created = set()
    with engine.lock():
        for index, step in enumerate(proposal["plan"], 1):
            action = step["action"]
            effects.append({"step": index, "action": action, "effect": EFFECTS[action]})
            if action=="open_app" and (sys.platform=="win32" or step["app"] in ("paint","workspace",*WINDOWS_EXTRA_APPS)):
                if sys.platform!="win32":
                    warnings.append({"step":index,"code":"platform_unsupported","message":"This app launch requires Windows."})
                else:
                    try:
                        windows_launch_command(step["app"],Path(os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"),engine.files)
                    except OperatorError as exc:
                        warnings.append({"step":index,"code":"app_dependency_missing","message":str(exc)})
            for field in (("source",) if action == "copy_file" else
                          ("name",) if action == "check_file" else ()):
                name = step[field]
                if name.casefold() not in created and not engine.path(name).is_file():
                    warnings.append({"step": index, "code": "source_missing",
                                     "message": "Source file is not currently present."})
            if action in ("write_note", "copy_file"):
                name = step["name"] if action == "write_note" else step["destination"]
                if name.casefold() in created or engine.path(name).exists():
                    warnings.append({"step": index, "code": "destination_exists",
                                     "message": "Choose an unused destination; no overwrite."})
                created.add(name.casefold())
    return {**proposal, "plan_sha256": digest(canonical(proposal["plan"])),
            "effects": effects, "warnings": warnings, "approval_required": True,
            "scope": "Preview only. Files and desktop state can change before execution."}


def _sequence(request):
    """Only split explicit 'then' between non-payload commands."""
    parts = re.split(r"\s+(?:and )?then\s+", request.strip(), flags=re.I)
    if not 2 <= len(parts) <= 20 or any("\n" in part or "\r" in part for part in parts):
        return None
    allowed = {"list_files", "list_apps", "list_installed_apps", "open_app",
               "calculate", "semantic_calculate", "verify_calculator"}
    proposals = []
    for part in parts:
        try:
            result = draft(part)
        except OperatorError:
            return None
        if any(step["action"] not in allowed for step in result["plan"]):
            return None
        proposals.append(result["draft"])
    source = "\n".join(proposals)
    return {"status": "preview", "draft": source, "plan": compile_flow(source),
            "route": "rules-sequence", "model_tokens": 0, "side_effects": False}


def plan_request(engine, request, port=None, model="local", *, api_key=None):
    key = _key(request)
    try:
        proposal = draft(request)
    except OperatorError:
        proposal = _sequence(request) or _recall(engine, key)
        if proposal is None:
            proposal = draft(request, port, model, api_key=api_key) if api_key is not None else draft(request, port, model)
    return _annotate(engine, proposal)


def diagnose(engine, run=None):
    """Explain persisted evidence, never dispatch or retry a task."""
    with engine.lock():
        rows = engine.history()
    if not rows:
        return {"status": "observed", "receipt_chain": "valid", "run": None,
                "guidance": "No recorded outcomes.", "automatic_retry": False}
    selected = run if run is not None else rows[-1]["run"]
    records = [row for row in rows if row["run"] == selected]
    if not records:
        raise OperatorError("Run not found.")
    last = records[-1]
    issue = next((r for r in records if r["status"] not in ("verified", "dispatched")), None)
    if issue:
        action = issue["action"]
        reason = issue["evidence"].get("reason", "")
        guidance = recovery_hint(reason if isinstance(reason, str) else "")
        followup = ("list files" if action in ("copy_file", "write_note", "check_file", "find_files", "search_text")
                    else "list apps" if action in ("open_app", "calculate", "semantic_calculate", "verify_calculator", "inspect_ui", "verify_ui")
                    else None)
    else:
        guidance = "No failed step recorded. Check current state; dispatch receipts are not proof of completion."
        followup = None
    return {"status": "observed", "run": selected, "receipt_chain": "valid",
            "recorded_steps": [{"action": r["action"], "status": r["status"]} for r in records],
            "last_recorded_status": last["status"],
            "guidance": guidance, "read_only_followup": followup,
            "verified_steps": sum(r["status"] == "verified" for r in records),
            "dispatch_only_steps": sum(r["status"] == "dispatched" for r in records),
            "automatic_retry": False, "scope": "Persisted receipts only; not a fresh state check or proof of full workflow completion."}



def recovery_preview(engine, run=None):
    """Propose only a read-only follow-up; do not replay any failed action."""
    result=diagnose(engine,run)
    request=result.get("read_only_followup")
    if request is None:
        return result
    proposal=plan_request(engine,request)
    if any(step["action"] not in ("list_files","list_apps") for step in proposal["plan"]):
        raise OperatorError("Recovery follow-up is not read-only.")
    return {**proposal,"route":"receipt-recovery","prior_run":result["run"],
            "guidance":result["guidance"],"automatic_retry":False}
