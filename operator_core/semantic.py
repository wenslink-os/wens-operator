"""Local UI Automation inventory and native Calculator invocation; no screen capture."""
from collections import deque
import json

from .core import OperatorError, canonical, digest
from .desktop import WindowsBackend, sha, window_key
from .native import query_calculator

MAX_NODES = 300
MAX_DEPTH = 12
KINDS = frozenset(("Button", "MenuItem", "Edit", "Document", "ComboBox", "CheckBox",
                   "RadioButton", "TabItem", "Slider", "List", "Tree", "Text"))


def desktop_factory():
    try:
        from pywinauto import Desktop
        return Desktop(backend="uia")
    except Exception as exc:
        raise OperatorError("Windows UI Automation unavailable. Install desktop dependencies.") from exc


def _bounded(value, limit=160):
    # IDs and labels are untrusted provider data. Remove controls and bound output.
    return "".join(c for c in str(value or "")[:limit] if c.isprintable())


def describe_tree(window, desktop, checkpoint):
    root = desktop.window(handle=window.handle).wrapper_object()
    queue = deque([(root, 0)])
    rows = []
    visited = 0
    truncated = False
    owner = window.hosted_pid or window.pid
    while queue and visited < MAX_NODES:
        checkpoint()
        control, depth = queue.popleft()
        visited += 1
        info = control.element_info
        kind = info.control_type
        # Do not read text values, document content, passwords, or control names.
        if (info.process_id == owner and kind in KINDS and control.is_visible()):
            raw_id=info.automation_id or ""
            safe_id=_bounded(raw_id)
            rows.append({"type": kind, "id": safe_id if safe_id==raw_id else "",
                         "enabled": bool(control.is_enabled())})
        if depth < MAX_DEPTH:
            children = control.children()
            room = MAX_NODES - visited - len(queue)
            if len(children) > room:
                truncated = True
            queue.extend((child, depth + 1) for child in children[:max(0,room)])
        elif control.children():
            truncated = True
    return {"controls": rows, "nodes": visited, "truncated": truncated or bool(queue)}


def inspect_ui(title, stop, emit, delay, *, backend_factory=WindowsBackend,
               factory=desktop_factory, expected=None):
    backend = backend_factory(title)
    def checkpoint():
        if stop.is_set():
            raise OperatorError("UI inspection stopped.")
    # Exact foreground title is required. Do not steal focus from other apps.
    for remaining in range(delay, -1, -1):
        checkpoint()
        try:
            window = backend.current()
            break
        except OperatorError:
            if remaining == 0:
                raise OperatorError("Focus the exact requested window fully on the primary screen.")
            emit(f"Focus requested window: {remaining}s")
            stop.wait(1)
    tree = describe_tree(window, factory(), checkpoint)
    if backend.current() != window:
        raise OperatorError("Foreground window changed during UI inspection.")
    checkpoint()
    if expected is not None:
        if tree["truncated"]:
            raise OperatorError("UI tree truncated; cannot establish selector uniqueness.")
        matches=[c for c in tree["controls"] if c["type"]==expected["type"] and c["id"]==expected["id"]]
        if len(matches)!=1 or not matches[0]["enabled"]:
            raise OperatorError("Expected exactly one enabled semantic UI control.")
    # Raw IDs are shown locally but not stored in receipts; some providers put
    # document-specific identifiers in AutomationId.
    for item in tree["controls"]:
        emit(json.dumps(item, ensure_ascii=False))
    return {"executable": window.executable, "window_sha256": sha(title),
            "controls_sha256": digest(canonical(tree["controls"])),
            "control_count": len(tree["controls"]), "nodes": tree["nodes"],
            "truncated": tree["truncated"], "privacy": "control IDs in live output only",
            "selector_verified":expected is not None}


def _current_calc(backend):
    # Re-authenticate the known Calculator process on every observation.
    current = backend.current()
    fresh = backend.identify(current.handle, authenticate=True)
    if fresh != current:
        raise OperatorError("Calculator identity changed during lookup.")
    return fresh


def _native_button(desktop, window, key, state):
    candidates = [b for b in state.buttons if b.digit == key]
    if len(candidates) != 1:
        raise OperatorError("Missing or ambiguous Calculator semantic button.")
    info = candidates[0]
    root = desktop.window(handle=window.handle).wrapper_object()
    matches = []
    left, top, right, bottom = window.bounds
    for element in root.descendants(control_type="Button"):
        identity = element.element_info
        if identity.automation_id != info.automation_id or identity.process_id != info.pid:
            continue
        if not element.is_visible() or not element.is_enabled():
            continue
        rect = element.rectangle()
        if not(left<=rect.left<rect.right<=right and top<=rect.top<rect.bottom<=bottom):
            continue
        box = (rect.left-left, rect.top-top, rect.right-left, rect.bottom-top)
        if box == info.box:
            matches.append(element)
    if len(matches) != 1:
        raise OperatorError("Calculator control moved or became ambiguous before invoke.")
    return matches[0]


def execute_native_plan(backend, desktop, selected, plan, stop, emit,
                        observe=query_calculator, pause=None):
    """Invoke fixed Calculator controls; verify fresh native display after each input."""
    history = []
    dispatched = False
    if pause is None:
        pause = stop.wait
    def checkpoint():
        if stop.is_set():
            raise OperatorError("Semantic Calculator stopped; inspect current display.")
    def read():
        checkpoint()
        window = _current_calc(backend)
        if window_key(window) != window_key(selected):
            raise OperatorError("Calculator identity or foreground changed.")
        state = observe(window)
        if state.status != "observed" or state.display is None:
            raise OperatorError("Native Calculator display unavailable.")
        if _current_calc(backend) != window:
            raise OperatorError("Calculator changed during native observation.")
        return window, state
    try:
        # Check all required selectors before clearing anything.
        _, baseline = read()
        for key in {"C"} | {step["key"] for step in plan["steps"]}:
            if sum(b.digit == key for b in baseline.buttons) != 1:
                raise OperatorError("Missing or ambiguous Calculator semantic control.")
        expected = baseline.display
        steps = [{"key":"C", "display":"0"}] + plan["steps"]
        for index, step in enumerate(steps):
            window, state = read()
            if state.display != expected:
                raise OperatorError("Calculator display changed before input.")
            button = _native_button(desktop, window, step["key"], state)
            checkpoint()
            if _current_calc(backend) != window:
                raise OperatorError("Calculator changed before invoke.")
            # No retry after invoke, even on provider failure.
            dispatched = True
            history.append({"key": step["key"], "expected":step["display"], "status":"uncertain"})
            button.invoke()
            for _ in range(8):
                pause(0.2)
                _, after = read()
                if after.display == step["display"]:
                    break
                if after.display != expected:
                    raise OperatorError("Unexpected Calculator display after invoke.")
            else:
                raise OperatorError("Expected Calculator display not observed.")
            status = "verified" if after.display != expected else "dispatched"
            history[-1].update(status=status, observed=after.display)
            emit(f"Native {step['key']}  Display {after.display}  {status}")
            expected = after.display
        if history[-1]["status"] != "verified":
            return "uncertain", {"method":"native_uia_invoke","steps":history,
                                  "reason":"Equals did not change the visible result.","retry":False}
        return "verified", {"method":"native_uia_invoke","steps":history,
                            "answer":expected,"retry":False}
    except Exception as exc:
        return ("uncertain" if dispatched else "failed"), {
            "method":"native_uia_invoke","steps":history,
            "reason":str(exc) if isinstance(exc,OperatorError) else type(exc).__name__,"retry":False}


def semantic_calculate(plan, stop, emit, delay):
    backend = WindowsBackend("Calculator")
    def checkpoint():
        if stop.is_set():
            raise OperatorError("Semantic Calculator stopped.")
    # Reuse authenticated Calculator positioning and foreground recovery.
    for remaining in range(delay, -1, -1):
        checkpoint()
        try:
            selected = backend.prepare_calculator(checkpoint)
            if window_key(_current_calc(backend)) == window_key(selected):
                break
        except OperatorError:
            pass
        if remaining == 0:
            raise OperatorError("Focus one authenticated Calculator window.")
        emit(f"Waiting for Calculator focus: {remaining}s")
        stop.wait(1)
    return execute_native_plan(backend, desktop_factory(), selected, plan, stop, emit)
