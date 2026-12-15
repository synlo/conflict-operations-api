"""Compare Workbench sessions locally without returning log excerpts."""
from .report import profile


def triage(before, after):
    left, right = profile(before), profile(after)
    a, b = left["occurrences"], right["occurrences"]
    groups = sorted(a.keys() | b.keys())
    return dict(new=sorted(b.keys() - a.keys()), cleared=sorted(a.keys() - b.keys()),
                delta={k: b.get(k, 0) - a.get(k, 0) for k in groups},
                firstLine=right["firstLine"],
                attention=bool(b.get("fatal")) or any(b.get(k, 0) > a.get(k, 0) for k in groups))
