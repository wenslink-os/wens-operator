"""Reviewed, line-oriented workflows shared by the dashboard and CLI."""
import json
import re
import uuid
import hashlib
import stat
from threading import Event
from urllib.parse import urlsplit, urldefrag

from .core import OperatorError, name_ok, parse_command, validate, canonical, digest
from .desktop import WindowsBackend, CalculatorOCRReuse, sha, window_key
from .tasks import perform_task, plan_task, target, screen
from .inventory import visible_apps, installed_apps
from .locales import command_alias
from .semantic import KINDS, inspect_ui, semantic_calculate
from .filesearch import search
from .audit import verify_receipts
from .bounded_io import read_bounded


def compile_flow(text):
    if len(text.encode("utf-8")) > 65536:
        raise OperatorError("Limit workflows to 64 KiB.")
    if text.strip().startswith("["):
        return parse_command(text)
    actions = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = command_alias(raw.strip())
        if not line:
            continue
        try:
            match = re.fullmatch(r"verify page (\S+) (.+)", line, re.I)
            copy = re.fullmatch(r"copy file (\S+) (\S+)",line,re.I)
            form = re.fullmatch(r"fill form (\S+) (.+)",line,re.I)
            multi = re.fullmatch(r"fill fields (\S+) (.+)",line,re.I)
            find = re.fullmatch(r"find files (\S+)",line,re.I)
            search_text = re.fullmatch(r"search text (.+)",line,re.I)
            inspect = re.fullmatch(r"inspect page (\S+)",line,re.I)
            if line.casefold()=="list installed apps":
                actions.append({"action":"list_installed_apps"})
            elif line.casefold().startswith("inspect ui "):
                title=json.loads(line[len("inspect ui "):])
                if type(title) is not str or not title.strip() or len(title)>512 or not title.isprintable():
                    raise OperatorError("Use a quoted exact foreground window title.")
                actions.append({"action":"inspect_ui","window":title})
            elif line.casefold().startswith("verify ui "):
                selector=json.loads(line[len("verify ui "):])
                if (type(selector) is not dict or set(selector)!={"window","id","type"}
                        or any(type(v) is not str or not v.strip() or not v.isprintable()
                               for v in selector.values())
                        or len(selector["window"])>512 or len(selector["id"])>160
                        or selector["type"] not in KINDS):
                    raise OperatorError('Provide window, id and type strings for an exact UI control.')
                actions.append({"action":"verify_ui",**selector})
            elif line.casefold().startswith("semantic calculate "):
                actions.append({"action":"semantic_calculate","plan":plan_task(line[len("semantic "):])})
            elif line.casefold()=="list apps":
                actions.append({"action":"list_apps"})
            elif line.casefold()=="verify app calculator":
                actions.append({"action":"verify_calculator"})
            elif find:
                pattern=find[1]
                if not re.fullmatch(r"[A-Za-z0-9_.*? -]{1,100}",pattern):
                    raise OperatorError("Use a simple filename pattern without paths.")
                actions.append({"action":"find_files","query":pattern})
            elif search_text:
                phrase=search_text[1].strip()
                if not 1<=len(phrase)<=160:
                    raise OperatorError("Search text must be 1 to 160 characters.")
                actions.append({"action":"search_text","query":phrase})
            elif inspect:
                url=inspect[1]
                validate([{"action":"open_url","url":url}])
                if "\\" in url or urlsplit(url).port not in (None,443):
                    raise OperatorError("Use an exact HTTPS URL.")
                actions.append({"action":"inspect_page","url":url})
            elif multi:
                url,payload=multi.groups()
                validate([{"action":"open_url","url":url}])
                values=json.loads(payload)
                if ("\\" in url or urlsplit(url).port not in (None,443) or
                    type(values) is not dict or not 1<=len(values)<=10 or
                    any(type(v) is not str or not 1<=len(k)<=120 or len(v)>500
                        for k,v in values.items())):
                    raise OperatorError("Provide 1–10 exact label/value strings.")
                actions.append({"action":"fill_fields","url":url,"values":values})
            elif copy:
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
    if not reply or not reply.ok or page.url != url or urlsplit(page.url).scheme != "https":
        raise OperatorError("HTTPS navigation failed or redirected from the approved URL.")
    content = page.locator("body").inner_text(timeout=3000)
    guard(stop)
    if " ".join(phrase.casefold().split()) not in " ".join(content.casefold().split()):
        raise OperatorError("Expected page text missing.")
    return "verified", {"url_sha256":sha(url), "final_url_sha256":sha(page.url),
                        "phrase_sha256":sha(phrase), "http_status":reply.status}


def exact_document_route(page, url, stop):
    """Allow one approved document GET; never send a redirect or another request."""
    approved = urldefrag(url).url
    used = False

    def handle(route):
        nonlocal used
        request = route.request
        if (used or stop.is_set() or request.method != "GET"
                or request.resource_type != "document" or request.frame != page.main_frame
                or request.url != approved or urlsplit(request.url).scheme != "https"):
            route.abort()
            return
        used = True
        # Playwright's normal route.continue_ follows redirects without invoking
        # this handler again. Fetch with redirects disabled before fulfilling.
        response = None
        try:
            response = route.fetch(max_redirects=0, timeout=10000)
            if (stop.is_set() or not 200 <= response.status < 300
                    or response.url != approved):
                route.abort()
                return
            route.fulfill(response=response)
        except Exception:
            # Never fall back to continue_ or retry the network request.
            route.abort()
        finally:
            if response is not None:
                response.dispose()

    return handle


def browse(url, phrase, stop, form=None, inspect=False):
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
                page.context.route("**/*", exact_document_route(page, url, stop))
                if inspect:
                    guard(stop)
                    response=page.goto(url,wait_until="domcontentloaded",timeout=12000)
                    guard(stop)
                    if not response or not response.ok or page.url!=url or urlsplit(page.url).scheme!="https":
                        raise OperatorError("Page failed to load or redirected from the approved URL.")
                    return "verified",{"title":page.title()[:200],"links":page.locator("a[href]").count(),
                                       "final_url_sha256":sha(page.url),"http_status":response.status}
                if form is not None:
                    if "values" in form:
                        from .form import fill_fields
                        return fill_fields(page,url,form["values"],lambda:guard(stop))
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
    ocr_reuse = CalculatorOCRReuse()
    backend._calculator_ocr_reuse = ocr_reuse
    backend._calculator_fast_capture = True
    backend._calculator_process_prefilter = True
    timing = dict(completed_observations=0, identity_ns=0, capture_ns=0, ocr_ns=0, uia_ns=0)
    backend._calculator_observation_timing = timing
    backend.stop_check = lambda: guard(stop)
    # Window recovery is allowed only before any input. No retry after clear or calculation.
    selected=None
    last_reason="Calculator is not focused."
    for seconds in range(delay, -1, -1):
        guard(stop)
        try:
            candidate=backend.prepare_calculator(lambda:guard(stop),activate=selected is None,expected=selected)
            selected=candidate
            current=backend.current()
            if window_key(current)==window_key(selected):
                break
            last_reason="Bring the authenticated Calculator to the foreground."
        except OperatorError as exc:
            last_reason=str(exc)
        if seconds==0:
            raise OperatorError("Calculator focus not verified. " + last_reason)
        emit(f"Waiting for Calculator focus: {seconds}s. {last_reason}")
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
                              expected_window=after.window, initial_frame=after,
                              early_changed_display=True)
        result["evidence"]["clear"]={"status":"zero_observed","after_sha256":after.digest}
        result["evidence"]["ocr_reuse"] = ocr_reuse.stats()
        result["evidence"]["ocr_execution_policy"] = "omp_thread_limit_1_requested"
        result["evidence"]["capture_policy"] = "lossless_png_level_1_bounded"
        result["evidence"]["uia_query_policy"] = "owned_process_prefilter"
        result["evidence"]["observation_timing"] = {
            key.removesuffix("_ns") + "_ms" if key.endswith("_ns") else key:
                round(value / 1_000_000, 3) if key.endswith("_ns") else value
            for key, value in timing.items()
        }
        if result["status"]=="failed":
            result["status"]="uncertain"
    except Exception as exc:
        return "uncertain", {"reason":str(exc) if isinstance(exc,OperatorError) else type(exc).__name__,
                             "retry":False}
    return result["status"], result["evidence"]


def copy_file(engine, item, stop):
    src,dst=engine.path(item["source"]),engine.path(item["destination"])
    try:
        info=src.stat()
    except FileNotFoundError as exc:
        raise OperatorError("Source must be a workspace file up to 16 MiB.") from exc
    if not stat.S_ISREG(info.st_mode) or info.st_size>16*1024*1024:
        raise OperatorError("Source must be a workspace file up to 16 MiB.")
    guard(stop)
    data=read_bounded(src,16*1024*1024,info.st_size)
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
    binding = {"workflow_sha256": sha(text), "plan_sha256": digest(canonical(plan))}
    outcome = "verified"
    with engine.lock():
        engine._receipt_tail()
        for index, item in enumerate(plan, 1):
            action = item["action"]
            emit(f"{index}/{len(plan)}  {action}")
            try:
                guard(stop)
                if action == "calculate":
                    status, evidence = calculate(item["plan"], stop, emit, delay)
                elif action == "semantic_calculate":
                    status,evidence=semantic_calculate(item["plan"],stop,emit,delay)
                elif action == "inspect_ui":
                    status,evidence="verified",inspect_ui(item["window"],stop,emit,delay)
                elif action == "verify_ui":
                    status,evidence="verified",inspect_ui(item["window"],stop,emit,delay,
                        expected={"id":item["id"],"type":item["type"]})
                elif action == "list_installed_apps":
                    catalog=installed_apps()
                    guard(stop)
                    for app in catalog["applications"]:
                        emit(json.dumps(app,ensure_ascii=False))
                    status,evidence="verified",{"count":len(catalog["applications"]),
                        "inventory_sha256":digest(canonical(catalog["applications"])),
                        "truncated":catalog["truncated"],"scope":catalog["scope"]}
                elif action == "verify_page":
                    status, evidence = browse(item["url"], item["phrase"], stop)
                elif action in ("fill_form","fill_fields"):
                    status, evidence = browse(item["url"],None,stop,form=item)
                elif action == "inspect_page":
                    status,evidence=browse(item["url"],None,stop,inspect=True)
                elif action == "list_apps":
                    status,evidence="verified",visible_apps()
                elif action == "verify_calculator":
                    window=WindowsBackend("Calculator","tesseract","eng").find_calculator()
                    status,evidence="verified",{"executable":window.executable,"package":window.hosted_package}
                elif action in ("find_files","search_text"):
                    status,evidence="verified",search(engine,item["query"],content=action=="search_text",
                                                      checkpoint=lambda:guard(stop))
                elif action == "copy_file":
                    status, evidence = copy_file(engine,item,stop)
                else:
                    status, evidence = engine.apply(item)
            except Stopped as exc:
                status, evidence = "stopped", {"reason":str(exc)}
            except Exception as exc:
                status = "uncertain" if action in ("open_app","open_url","write_note","calculate","semantic_calculate","copy_file","fill_form","fill_fields") else "failed"
                evidence = {"reason":str(exc) if isinstance(exc, OperatorError) else type(exc).__name__}
            evidence = {**evidence, **binding}
            if status not in ("verified", "dispatched"):
                evidence["recovery"] = recovery_hint(evidence.get("reason", ""))
            try:
                receipts.append(engine.record(run, action, status, evidence))
            except (OperatorError, OSError):
                return {"run":run, "status":"uncertain", "reason":"Receipt write failed. Check prior actions.",
                        "receipts":receipts}
            emit(f'{action}  {status}  {evidence.get("reason","")}')
            if status not in ("verified","dispatched"):
                emit(evidence["recovery"])
                outcome = status
                break
            if status == "dispatched":
                outcome = status
            if stop.is_set() and index < len(plan):
                outcome = "stopped"
                break
        # Recheck durable file outcomes and the chain before reporting completion.
        try:
            current=engine.history()
            persisted=[r for r in current if r["run"]==run]
            if persisted!=receipts:
                raise OperatorError("Receipt mismatch.")
            verification=verify_receipts(engine,persisted)
            verification["receipt_chain"]="valid"
            if not verification["files_intact"] and outcome in ("verified","dispatched"):
                outcome="uncertain"
        except (OSError,OperatorError):
            outcome="uncertain"
            verification={"receipt_chain":"unverified"}
    return {"run":run, "status":outcome, "receipts":receipts,"verification":verification}

def recovery_hint(reason):
    reason = reason.casefold()
    if "fileexistserror" in reason:
        return "Destination already exists. Inspect it or choose another filename; never overwrite automatically."
    if "application launch" in reason:
        return "Check the allowlisted app installation, Windows SystemRoot and workspace directory. Review before another dispatch."
    if "calculator" in reason or "focus" in reason or "screen" in reason:
        return "Check the target window and current display before preparing a new preview."
    if "playwright" in reason or "chromium" in reason or "browser" in reason:
        return "Check browser dependencies and the exact HTTPS URL."
    if "file not found" in reason or "source must" in reason:
        return "Check the workspace filename and source file."
    return "Inspect receipts and current state before reviewing a new workflow. No automatic retry."
