# Native typing focus correction (1.1.5)

The reported 1.1.4 Windows run returned "Keyboard focus is unavailable or a menu is active" without typing. That error combined several independent conditions; the exact underlying condition is not established from the log.

## Correction

* Query GetGUIThreadInfo with thread id zero, documented to read the foreground thread. Check foreground HWND and PID before and after the query. Reject menus, move/resize, mouse capture, inconsistent active HWND, foreign focus HWND/PID and API failure.
* Preserve the HWND/thread/PID identity for a verified native child focus.
* For modern Notepad only, when native focus is missing or only indicates the root (or active HWND is absent), accept a positive read-only UI Automation focus observation of its RichEditD2DPT Document. The control must be enabled, visible, focused, focusable, non-password, in bounds and owned by the same process. Its parent chain must reach the actual window's UIA root without passing a foreign process or a nested window/menu/toolbar. Confirm that the focused element and runtime ID remain the same after traversal, then recheck native foreground state.
* Bind the runtime ID and the native state to the confirmation, OCR and per-character input guards. Do not activate a window, set focus, set UIA values, inject a fallback click or retry dispatched input. Existing native input and caret rebaseline verification remain unchanged.

The class/type selector is deliberately conservative. Unknown editor implementations or inaccessible UIA providers fail closed. The UIA provider call can block or fail; this is not a guarantee of a bounded COM round trip. The desktop checks cannot make the operating system focus and input delivery atomic. Native child HWND validation is not a semantic editor guarantee; explicitly select the document body.

## References

* [GetGUIThreadInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getguithreadinfo)
* [GUI thread flags](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-guithreadinfo)
* [GetFocusedElement](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomation-getfocusedelement)
* [Windows 11 Notepad RichEdit](https://devblogs.microsoft.com/math-in-office/windows-11-notepad/)

## Verification

213 Linux unit tests passed; mock regressions cover missing focus, foreground thread query, known editor identity, foreign focus, menu/capture rejection, unsupported app, provider failure, changed runtime ID, wrong ancestry, and partial-input interruption. Bandit findings remained the same ten LOW entries. These are development tests, not independent security review or live Windows evidence.

## Windows QA

Open a fresh temporary Notepad document, place the caret inside the editing area, and run the desktop type command with the exact window title and explicit approval. The user must switch focus to Notepad within the delay and release the mouse button.

Expect the visible text and the result "verified". The receipt field keyboard_focus_method records "win32" or "uia-editor"; no UIA runtime ID or content is stored in receipts. If refused, report the exact new error. Do not automatically retry after uncertain input; inspect the document first.

Windows COM and actual typing have not been exercised in the Linux development environment.
