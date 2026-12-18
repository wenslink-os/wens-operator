"""Reviewed, line-oriented workflows shared by the dashboard and CLI."""
import json
import re
import uuid
import hashlib
from threading import Event
from urllib.parse import urlsplit

from .core import OperatorError, name_ok, parse_command, validate
from .desktop import WindowsBackend, sha, window_key
from .tasks import perform_task, plan_task, target, screen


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
            copy = re.fullmatch(r"(?:copy file|ফাইল কপি কৰক) (\S+) (\S+)",line,re.I)
            form = re.fullmatch(r"fill form (\S+) (.+)",line,re.I)
            if copy:
                source,dest=map(name_ok,copy.groups())
                if source.casefold()==dest.casefold():
                    raise OperatorError("Source and destination must differ.")
                actions.append({"action":"copy_file","source":source,"destination":dest})
            elif form:
                url,payload=form.groups()
                validate([{"action":"open_url","url":url}])
                parts=urlsplit(url)
                data=json.loads(payload)
                if ("\\" in url or parts.port not in (443,None) or not isinstance(data,dict)
                        or set(data)!={"label","value"} or
                        not isinstance(data["label"],str) or not 1<=len(data["label"])<=120 or
                        not isinstance(data["value"],str) or len(data["value"])>500):
                    raise OperatorError("Use HTTPS and JSON label/value strings.")
                actions.append({"action":"fill_form","url":url,**data})
            elif match:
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


def browse(url, phrase, stop, form=None):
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
                if form is not None:
                    from .form import fill_form
                    return fill_form(page,url,form["label"],form["value"],lambda:guard(stop))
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
    # Window recovery is allowed only before any input. No retry after clear or calculation.
    selected=None
    for seconds in range(delay, -1, -1):
        guard(stop)
        try:
            selected=backend.prepare_calculator(lambda:guard(stop))
            current=backend.current()
            if window_key(current)==window_key(selected):
                break
        except OperatorError:
            pass
        if seconds==0:
            raise OperatorError("Open exactly one Calculator on the primary screen and focus it.")
        emit(f"Waiting for Calculator focus: {seconds}s")
        if stop.wait(1):
            guard(stop)
    try:
        pre=backend.observe()
        if window_key(pre.window)!=window_key(selected):
            raise OperatorError("Calculator changed.")
        for key in {x["key"] for x in plan["steps"]} | {"C"}:
            target(pre,key)
        box=target(pre,"C")
        again=backend.observe()
        if again.window!=pre.window or target(again,"C")!=box:
            raise OperatorError("Calculator clear control moved.")
        guard(stop)
    except OperatorError as exc:
        return "failed", {"reason":str(exc),"retry":False}
    try:
        x,y,r,b=box
        backend.click(again.window,again.window.bounds[0]+(x+r)//2,again.window.bounds[1]+(y+b)//2)
        if stop.wait(.25):
            guard(stop)
        after=backend.observe()
        if after.window!=again.window or screen(after)[0]!="0":
            raise OperatorError("Calculator clear not verified.")
        emit("Calculator cleared; display 0 verified")
        result = perform_task(backend, plan, checkpoint=lambda: guard(stop), progress=emit,
                              expected_window=after.window)
        result["evidence"]["clear"]={"status":"zero_observed","after_sha256":after.digest}
        if result["status"]=="failed":
            result["status"]="uncertain"
    except Exception as exc:
        return "uncertain", {"reason":str(exc) if isinstance(exc,OperatorError) else type(exc).__name__,
                             "retry":False}
    return result["status"], result["evidence"]


def copy_file(engine, item, stop):
    src,dst=engine.path(item["source"]),engine.path(item["destination"])
    if not src.is_file() or src.stat().st_size>16*1024*1024:
        raise OperatorError("Source must be a workspace file up to 16 MiB.")
    guard(stop)
    with src.open("rb") as r:
        data=r.read(16*1024*1024+1)
    if len(data)>16*1024*1024:
        raise OperatorError("File too large.")
    guard(stop)
    with dst.open("xb") as out:
        out.write(data)
    if dst.read_bytes()!=data:
        raise OperatorError("Copy verification failed.")
    return "verified", {"source":src.name,"destination":dst.name,"sha256":hashlib.sha256(data).hexdigest()}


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
                elif action == "fill_form":
                    status, evidence = browse(item["url"],None,stop,form=item)
                elif action == "copy_file":
                    status, evidence = copy_file(engine,item,stop)
                else:
                    status, evidence = engine.apply(item)
            except Stopped as exc:
                status, evidence = "stopped", {"reason":str(exc)}
            except Exception as exc:
                status = "uncertain" if action in ("open_app","open_url","write_note","calculate","copy_file","fill_form") else "failed"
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
