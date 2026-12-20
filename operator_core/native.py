"""Bounded Windows UI Automation selectors for the authenticated Calculator."""
from dataclasses import dataclass
import re
from typing import Callable

@dataclass(frozen=True)
class NativeButton:
    digit: str
    automation_id: str
    box: tuple[int,int,int,int]
    pid: int

@dataclass(frozen=True)
class NativeState:
    status: str = "not_applicable"
    buttons: tuple[NativeButton,...] = ()
    display: str | None = None
    display_box: tuple[int,int,int,int] | None = None

OP_KEYS = {"plusButton": "+", "minusButton": "-", "multiplyButton": "*",
           "divideButton": "/", "equalButton": "=", "clearButton": "C"}

DIGITS = re.compile(r"num([0-9])Button\Z")
CALCULATOR_FAMILY = "Microsoft.WindowsCalculator_8wekyb3d8bbwe"

def is_calculator(window):
    if window.executable in {"calc.exe","calculatorapp.exe","calculator.exe"}:
        return True
    return (window.executable=="applicationframehost.exe" and
            window.hosted_package==CALCULATOR_FAMILY and window.hosted_pid is not None and
            window.hosted_pid>0 and window.hosted_pid!=window.pid)

def query_calculator(window, desktop_factory: Callable | None = None, *, process_prefilter=False) -> NativeState:
    if not is_calculator(window):
        return NativeState()
    if desktop_factory is None:
        try:
            from pywinauto import Desktop
            desktop_factory=Desktop
        except ImportError:
            return NativeState("missing_dependency")
        except Exception:
            return NativeState("uia_unavailable")
    expected_pid=window.hosted_pid if window.hosted_pid is not None else window.pid
    left,top,right,bottom=window.bounds
    buttons=[]
    displays=[]
    try:
        root=desktop_factory(backend="uia").window(handle=window.handle).wrapper_object()
        # Narrow the provider query before allocating wrappers. Keep every
        # existing local ownership and visibility check; never trust the
        # provider filter as proof or fall back to a broader query on error.
        criteria = {"process": expected_pid} if process_prefilter else {}
        # Read only exact, app-owned, enabled and visible calculator controls.
        for element in root.descendants(control_type="Button", **criteria):
            info=element.element_info
            match=DIGITS.fullmatch(info.automation_id or "")
            key = match[1] if match else OP_KEYS.get(info.automation_id)
            if not key or info.process_id!=expected_pid or not element.is_visible() or not element.is_enabled():
                continue
            rect=element.rectangle()
            if not(left<=rect.left<rect.right<=right and top<=rect.top<rect.bottom<=bottom):
                continue
            buttons.append(NativeButton(key,info.automation_id,
                                        (rect.left-left,rect.top-top,rect.right-left,rect.bottom-top),
                                        info.process_id))
        # The CalculatorResults element exposes an accessibility name such as
        # "Display is 78". Only use an unambiguous exact owned result.
        for element in root.descendants(control_type="Text", **criteria):
            info=element.element_info
            if info.automation_id!="CalculatorResults" or info.process_id!=expected_pid or not element.is_visible():
                continue
            name=(info.name or "").strip().replace("−", "-")
            if re.fullmatch(r"Display is\s+-?[0-9]{1,3},[0-9]{3}(?:\.[0-9]+)?", name, re.I):
                name = name.replace(",", "")
            found=re.fullmatch(r"(?:Display is\s+)?(-?[0-9]+(?:\.[0-9]+)?)",name,re.I)
            if found:
                rect = element.rectangle()
                box = (rect.left-left, rect.top-top, rect.right-left, rect.bottom-top)
                displays.append((found[1], box))
    except Exception:
        return NativeState("uia_unavailable")
    value, box = displays[0] if len(displays)==1 else (None, None)
    return NativeState("observed", tuple(buttons), value, box)


def notepad_editor_focus(window, automation=None) -> tuple[int, ...] | None:
    """Read-only positive proof for modern Notepad's RichEdit document.

    Do not search for any editable control or set focus. A focused search box,
    toolbar, dialog, foreign window or unrecognized provider is not a match.
    """
    if window.executable != "notepad.exe":
        return None
    try:
        if automation is None:
            from pywinauto.windows.uia_defines import IUIA
            automation = IUIA().iuia
        root = automation.ElementFromHandle(window.handle)
        element = automation.GetFocusedElement()
        if not root or not element or root.CurrentProcessId != window.pid:
            return None
        if (element.CurrentProcessId != window.pid
                or element.CurrentControlType != 50030  # UIA_DocumentControlTypeId
                or element.CurrentClassName.casefold() != "richeditd2dpt"
                or not element.CurrentHasKeyboardFocus or not element.CurrentIsKeyboardFocusable
                or not element.CurrentIsEnabled or element.CurrentIsOffscreen or element.CurrentIsPassword):
            return None
        rect = element.CurrentBoundingRectangle
        l, t, r, b = window.bounds
        if not (l <= rect.left < rect.right <= r and t <= rect.top < rect.bottom <= b):
            return None
        runtime = tuple(int(part) for part in element.GetRuntimeId())
        if not 1 <= len(runtime) <= 32:
            return None
        walker = automation.RawViewWalker
        parent = element
        # Establish ancestry to the exact HWND's UIA root, not just the PID.
        for _ in range(32):
            parent = walker.GetParentElement(parent)
            if not parent or parent.CurrentProcessId != window.pid:
                return None
            if automation.CompareElements(parent, root):
                # Re-read global focus after traversal, without touching content.
                current = automation.GetFocusedElement()
                if (current and automation.CompareElements(current, element)
                        and current.CurrentHasKeyboardFocus
                        and tuple(int(part) for part in current.GetRuntimeId()) == runtime):
                    return runtime
                return None
            # UIA_Window, Menu, MenuBar, ToolBar, and ComboBox
            # ancestors indicate an unrelated dialog or chrome control.
            if parent.CurrentControlType in {50032, 50009, 50010, 50021, 50003}:
                return None
    except Exception:
        return None
    return None
