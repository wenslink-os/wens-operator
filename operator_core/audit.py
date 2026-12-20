"""Read-only verification of recorded file outcomes; never replays desktop actions."""
import hashlib
import stat
from .core import OperatorError
from .bounded_io import read_bounded


def verify_receipts(engine, rows):
    checks=[]
    for row in rows:
        action,evidence=row["action"],row["evidence"]
        name=(evidence.get("destination") if action=="copy_file" else evidence.get("name"))
        if row["status"]=="verified" and action in ("write_note","check_file","copy_file"):
            try:
                p=engine.path(name)
                info=p.stat()
                if not stat.S_ISREG(info.st_mode) or info.st_size>16*1024*1024:
                    raise OperatorError("File missing or exceeds audit size limit.")
                data=read_bounded(p,16*1024*1024,info.st_size)
                if len(data)>16*1024*1024:
                    raise OperatorError("File exceeds audit size limit.")
                current=hashlib.sha256(data).hexdigest()
                state="verified" if current==evidence.get("sha256") else "changed"
            except (OperatorError,OSError,TypeError):
                state="unavailable"
            checks.append({"action":action,"name":name,"status":state})
    return {"checked_files":checks,"files_intact":all(c["status"]=="verified" for c in checks),
            "receipt_count":len(rows),"verified_steps":sum(r["status"]=="verified" for r in rows),
            "dispatch_only_steps":sum(r["status"]=="dispatched" for r in rows),
            "other_steps":sum(r["status"] not in ("verified","dispatched") for r in rows)}


def audit_run(engine,run=None):
    with engine.lock():
        rows=engine.history()
        if not rows:
            return {"status":"empty","receipt_chain":"valid","verification":verify_receipts(engine,[])}
        run=run or rows[-1]["run"]
        rows=[r for r in rows if r["run"]==run]
        if not rows:
            raise OperatorError("Run ID not found.")
        proof=verify_receipts(engine,rows)
        return {"status":"verified" if proof["files_intact"] and not proof["other_steps"] and
                not proof["dispatch_only_steps"] else "review_required",
                "run":run,"receipt_chain":"valid","verification":proof}
