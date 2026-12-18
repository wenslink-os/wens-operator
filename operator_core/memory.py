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
