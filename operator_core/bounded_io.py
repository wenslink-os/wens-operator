"""Bounded file reads sized from metadata; the size is only an allocation hint."""


def read_bounded(path, limit, size_hint):
    """Return at most limit+1 bytes, preserving detection of a file that grows.

    Callers retain their existing path/type checks and size-limit rejection.
    A stale hint never turns a prefix into a complete file. Binary buffered
    reads return the requested bytes or EOF; if the small request fills, read
    the remainder up to the sentinel bound. No content is cached.
    """
    if limit < 0 or size_hint < 0:
        raise ValueError("Negative file size or limit")
    bound = limit + 1
    initial = min(bound, size_hint + 1)
    with open(path, "rb") as handle:
        data = handle.read(initial)
        if len(data) == initial and initial < bound:
            data += handle.read(bound - initial)
    return data
