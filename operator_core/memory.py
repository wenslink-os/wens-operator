"""Local search over explicit saved workflows. Matches are suggestions only."""
from pathlib import Path
import unicodedata
from .core import OperatorError


def tokens(text):
    return set("".join(ch.casefold() if unicodedata.category(ch)[0] in "LMN" else " "
                       for ch in text).split())


def suggest(engine, query):
    terms=tokens(query)
    if not terms:
        return []
    results=[]
    for path in sorted(engine.root.glob("flow-*.txt"))[:500]:
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size>131072:
                continue
            name=path.name[5:-4]
            text=path.read_text(encoding="utf-8")
            overlap=terms & tokens(name+" "+text)
            if overlap:
                results.append((len(overlap), name))
        except (OSError, UnicodeError):
            continue
    return [name for _,name in sorted(results,key=lambda x:(-x[0],x[1]))[:10]]


def recent_runs(engine,limit=20):
    """Persisted receipts are the only source. Never re-execute recorded actions."""
    if type(limit) is not int or not 1<=limit<=100:
        raise OperatorError("Limit must be 1 to 100.")
    with engine.lock():
        rows=engine.history()
    grouped={}
    for row in reversed(rows):
        rid=row["run"]
        if rid not in grouped:
            if len(grouped)>=limit:
                continue
            grouped[rid]={"run":rid,"last_time_ns":row["time_ns"],"actions":[]}
        grouped[rid]["actions"].append({"action":row["action"],"status":row["status"]})
    for item in grouped.values():
        item["actions"].reverse()
    return list(grouped.values())
