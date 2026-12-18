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

def query_calculator(window, desktop_factory: Callable | None = None) -> NativeState:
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
        # Read only exact, app-owned, enabled and visible calculator controls.
        for element in root.descendants(control_type="Button"):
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
        for element in root.descendants(control_type="Text"):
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
