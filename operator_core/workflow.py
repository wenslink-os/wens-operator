"""Reviewed, line-oriented workflows shared by the dashboard and CLI."""
import json
import re
import uuid
from threading import Event
from urllib.parse import urlsplit

from .core import OperatorError, name_ok, parse_command, validate
from .desktop import WindowsBackend, sha
from .tasks import perform_task, plan_task


def compile_flow(text):
    if len(text.encode("utf-8")) > 65536:
        raise OperatorError("Limit workflows to 64 KiB.")
    if text.strip().startswith("["):
        return parse_command(text)
    actions = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            match = re.fullmatch(r"(?:verify page|পৃষ্ঠা পৰীক্ষা কৰক) (\S+) (.+)", line, re.I)
            if match:
                url, phrase = match.groups()
                validate([{"action":"open_url", "url":url}])
                parts = urlsplit(url)
                if ("\\" in url or "@" in parts.netloc or parts.port not in (443,None)
                        or len(phrase) > 200 or not phrase.strip()):
                    raise OperatorError("Use an HTTPS page and up to 200 characters of text.")
                actions.append({"action":"verify_page", "url":url, "phrase":phrase.strip()})
            elif line.startswith("["):
                raise OperatorError("Submit a JSON plan by itself.")
            else:
                try:
                    actions.extend(parse_command(line))
                except OperatorError:
                    actions.append({"action":"calculate", "plan":plan_task(line)})
        except (OperatorError, ValueError) as exc:
            raise OperatorError(f"Line {n}: {exc}") from exc
    if not 1 <= len(actions) <= 20:
        raise OperatorError("Use 1 to 20 commands, one per line.")
    return actions


def save_flow(engine, name, text):
    compile_flow(text)
    path = engine.root / ("flow-" + name_ok(name) + ".txt")
    with engine.lock():
        with path.open("x", encoding="utf-8") as out:
            out.write(text)
    return path


def load_flow(engine, name):
    path = engine.root / ("flow-" + name_ok(name) + ".txt")
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 131072:
        raise OperatorError("Saved workflow unavailable.")
    text = path.read_text(encoding="utf-8")
    compile_flow(text)
    return text


class Stopped(OperatorError):
    pass


def guard(stop):
    if stop.is_set():
        raise Stopped("Stop requested. Check completed steps before running again.")


def check_page(page, url, phrase, stop):
    guard(stop)
    reply = page.goto(url, wait_until="domcontentloaded", timeout=12000)
    guard(stop)
    if not reply or not reply.ok or urlsplit(page.url).scheme != "https":
        raise OperatorError("HTTPS navigation failed.")
    content = page.locator("body").inner_text(timeout=3000)
    guard(stop)
    if " ".join(phrase.casefold().split()) not in " ".join(content.casefold().split()):
        raise OperatorError("Expected page text missing.")
    return "verified", {"url_sha256":sha(url), "final_url_sha256":sha(page.url),
                        "phrase_sha256":sha(phrase), "http_status":reply.status}


def browse(url, phrase, stop):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise OperatorError("Install Playwright and Chromium for verify page.") from exc
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch(headless=True, timeout=12000)
            try:
                page = browser.new_page(java_script_enabled=False, accept_downloads=False,
                                        service_workers="block")
                def route_request(route):
                    request = route.request
                    if (not stop.is_set() and request.method == "GET"
                            and request.resource_type == "document" and request.frame == page.main_frame
                            and urlsplit(request.url).scheme == "https"):
                        route.continue_()
                    else:
                        route.abort()
                page.route("**/*", route_request)
                return check_page(page, url, phrase, stop)
            finally:
                browser.close()
    except OperatorError:
        raise
    except Exception as exc:
        raise OperatorError(f"Browser check failed ({type(exc).__name__}). Check Chromium installation and URL.") from exc


def calculate(plan, stop, emit, delay):
    backend = WindowsBackend("Calculator", "tesseract", "eng")
    backend.stop_check = lambda: guard(stop)
    for seconds in range(delay, 0, -1):
        emit(f"Clear and focus Calculator within {seconds}s")
        if stop.wait(1):
            guard(stop)
    guard(stop)
    result = perform_task(backend, plan, checkpoint=lambda: guard(stop), progress=emit)
    return result["status"], result["evidence"]


def run_flow(engine, text, *, approved=False, stop=None, emit=lambda message: None, delay=15):
    plan = compile_flow(text)
    if not approved:
        return {"status":"preview", "plan":plan, "side_effects":False}
    stop = stop if stop is not None else Event()
    run = uuid.uuid4().hex
    receipts = []
    outcome = "verified"
    with engine.lock():
        engine.history()
        for index, item in enumerate(plan, 1):
            action = item["action"]
            emit(f"{index}/{len(plan)}  {action}")
            try:
                guard(stop)
                if action == "calculate":
                    status, evidence = calculate(item["plan"], stop, emit, delay)
                elif action == "verify_page":
                    status, evidence = browse(item["url"], item["phrase"], stop)
                else:
                    status, evidence = engine.apply(item)
            except Stopped as exc:
                status, evidence = "stopped", {"reason":str(exc)}
            except Exception as exc:
                status = "uncertain" if action in ("open_app","open_url","write_note","calculate") else "failed"
                evidence = {"reason":str(exc) if isinstance(exc, OperatorError) else type(exc).__name__}
            try:
                receipts.append(engine.record(run, action, status, evidence))
            except (OperatorError, OSError):
                return {"run":run, "status":"uncertain", "reason":"Receipt write failed. Check prior actions.",
                        "receipts":receipts}
            emit(f'{action}  {status}  {evidence.get("reason","")}')
            if status not in ("verified","dispatched"):
                outcome = status
                break
            if status == "dispatched":
                outcome = status
            if stop.is_set() and index < len(plan):
                outcome = "stopped"
                break
    return {"run":run, "status":outcome, "receipts":receipts}
