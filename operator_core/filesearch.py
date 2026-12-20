"""Bounded, read-only workspace search."""
import fnmatch
import os
from .core import OperatorError
from .bounded_io import read_bounded


def search(engine, query, *, content=False, checkpoint=lambda:None):
    results=[]; scanned=0; skipped=0; truncated=False
    folded_query=query.casefold()
    with os.scandir(engine.files) as entries:
        for entry in entries:
            checkpoint()
            if scanned>=1000:
                truncated=True
                break
            scanned+=1
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                continue
            if content:
                try:
                    size = entry.stat(follow_symlinks=False).st_size
                    if size>262144:
                        skipped+=1
                        continue
                    raw=read_bounded(entry.path,262144,size)
                    if len(raw)>262144 or b"\0" in raw:
                        skipped+=1
                        continue
                    matched=folded_query in raw.decode("utf-8").casefold()
                except (OSError,UnicodeError):
                    skipped+=1
                    continue
            else:
                matched=fnmatch.fnmatchcase(entry.name.casefold(),folded_query)
            if matched:
                results.append(entry.name)
                if len(results)>=200:
                    truncated=True
                    break
    return {"names":sorted(results,key=str.casefold),"scanned":scanned,"skipped":skipped,"truncated":truncated}
