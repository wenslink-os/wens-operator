"""Explicit workflow recordings, read-only schedules, and outcome summaries."""
from datetime import datetime, timezone
import json
import os
import tempfile

from .core import OperatorError, canonical, digest, name_ok
from .workflow import compile_flow, run_flow

READ_ONLY = frozenset(("list_files", "find_files", "search_text", "list_apps"))


def fingerprint(source):
    return digest(source.encode("utf-8"))


def _path(engine, kind, name):
    p = engine.root / (kind + "-" + name_ok(name).lower() + ".json")
    if p.is_symlink():
        raise OperatorError("Metadata symlink refused.")
    return p


def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 512 * 1024:
        raise OperatorError("Metadata missing, unsafe or too large.")
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        if type(obj) is not dict:
            raise ValueError()
        return obj
    except (ValueError, UnicodeError) as exc:
        raise OperatorError("Invalid metadata.") from exc


def _write(path, obj):
    # Caller holds the workspace lock. Replace only a complete, flushed document.
    if path.is_symlink():
        raise OperatorError("Metadata symlink refused.")
    fd, tmp = tempfile.mkstemp(prefix=".operator-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(canonical(obj))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _source(item):
    try:
        source = item["source"]
        if not isinstance(source, str) or fingerprint(source) != item["source_sha256"]:
            raise ValueError()
        plan = compile_flow(source)
        if digest(canonical(plan)) != item["plan_sha256"]:
            raise ValueError()
        return source, plan
    except (KeyError, ValueError, TypeError) as exc:
        raise OperatorError("Recorded source or compiled plan changed.") from exc


def _snapshot(source, plan):
    return {"source": source, "source_sha256": fingerprint(source),
            "plan_sha256": digest(canonical(plan))}


def _run_matches(rows, source, plan, run):
    selected = [r for r in rows if r["run"] == run]
    if (len(selected) != len(plan) or
        any(r["action"] != a["action"] or r["status"] not in ("verified", "dispatched") or
            r["evidence"].get("workflow_sha256") != fingerprint(source) or
            r["evidence"].get("plan_sha256") != digest(canonical(plan))
            for r, a in zip(selected, plan))):
        raise OperatorError("Recording requires a complete matching workflow run from v0.7.0 or later.")
    return selected


def record_flow(engine, name, source, run, *, approved=False):
    plan = compile_flow(source)
    path = _path(engine, "record", name)
    if not approved:
        return {"status": "preview", "plan": plan, "side_effects": False}
    with engine.lock():
        rows = _run_matches(engine.history(), source, plan, run)
        if path.exists():
            raise OperatorError("Recording already exists. Choose a new name.")
        _write(path, {**_snapshot(source, plan), "run": run,
                      "receipt_hashes": [r["hash"] for r in rows]})
    return {"status": "recorded", "name": name.lower(), "run": run}


def _validated_recording(engine, name):
    """Caller must hold the workspace lock."""
    item = _read(_path(engine, "record", name))
    source, plan = _source(item)
    rows = _run_matches(engine.history(), source, plan, item.get("run"))
    if item.get("receipt_hashes") != [r["hash"] for r in rows]:
        raise OperatorError("Recording receipt binding mismatch.")
    return item


def recording_source(engine, name):
    with engine.lock():
        return _validated_recording(engine, name)["source"]


def recordings(engine):
    with engine.lock():
        return [p.stem[7:] for p in sorted(engine.root.glob("record-*.json")) if p.is_file() and not p.is_symlink()]


def _time(value):
    try:
        t = datetime.fromisoformat(value)
        if t.tzinfo is None or t.utcoffset() is None:
            raise ValueError()
        return t.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError) as exc:
        raise OperatorError("Use ISO date/time with a timezone offset, e.g. 2026-12-19T09:00:00+05:30.") from exc


def _schedule_plan(plan):
    if any(a["action"] not in READ_ONLY for a in plan):
        raise OperatorError("Schedules allow only list files, find files, search text and list apps.")


def schedule_add(engine, name, at, source, *, approved=False):
    due = _time(at)
    plan = compile_flow(source)
    _schedule_plan(plan)
    path = _path(engine, "job", name)
    if not approved:
        return {"status": "preview", "due_utc": due, "plan": plan, "side_effects": False}
    with engine.lock():
        if path.exists():
            raise OperatorError("Schedule name already exists.")
        _write(path, {**_snapshot(source, plan), "name": name.lower(), "due_utc": due, "state": "pending"})
    return {"status": "scheduled", "name": name.lower(), "due_utc": due}


def schedules(engine):
    with engine.lock():
        return [{k: v for k, v in _read(p).items() if k not in ("source", "source_sha256", "plan_sha256")}
                for p in sorted(engine.root.glob("job-*.json"))]


def schedule_cancel(engine, name, *, approved=False):
    with engine.lock():
        path = _path(engine, "job", name)
        item = _read(path)
        if item.get("state") != "pending":
            raise OperatorError("Only pending jobs can be cancelled.")
        if not approved:
            return {"status": "preview", "name": name.lower(), "side_effects": False}
        item["state"] = "cancelled"
        _write(path, item)
    return {"status": "cancelled", "name": name.lower()}


def schedule_tick(engine, *, stop=None):
    """Claim one due job durably before execution. Interrupted claims never auto-retry."""
    with engine.lock():
        jobs = []
        for path in sorted(engine.root.glob("job-*.json")):
            item = _read(path)
            if item.get("state") == "pending" and _time(item.get("due_utc")) <= datetime.now(timezone.utc).isoformat():
                jobs.append((item["due_utc"], path, item))
        if not jobs or (stop is not None and stop.is_set()):
            return {"status": "idle"}
        _, path, item = min(jobs, key=lambda j: (j[0], j[1].name))
        source, plan = _source(item)
        _schedule_plan(plan)
        item["state"] = "running"
        _write(path, item)
    try:
        result = run_flow(engine, source, approved=True, stop=stop)
        item["result"] = result["status"]
        item["run"] = result.get("run")
    except (OperatorError, OSError, ValueError) as exc:
        item["result"] = "failed"
        item["error"] = type(exc).__name__
    item["state"] = "finished" if item["result"] == "verified" else "review_required"
    with engine.lock():
        _write(path, item)
    return {"status": item["state"], "name": item["name"], "run": item.get("run"),
            "outcome": item["result"]}


def outcomes(engine, limit=20):
    from .memory import recent_runs
    runs = recent_runs(engine, limit)
    counts = {"verified": 0, "dispatched": 0, "other": 0}
    for run in runs:
        for action in run["actions"]:
            status = action["status"]
            counts[status if status in ("verified", "dispatched") else "other"] += 1
    return {"status": "observed", "receipt_chain": "valid", "run_count": len(runs),
            "recorded_steps": counts, "runs": runs,
            "scope": "Persisted receipt statuses, not a fresh check of desktop or file state."}
