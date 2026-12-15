"""Count common Workbench log signatures without printing players, paths or log content."""
import re
from collections import Counter

PATTERNS = {
    "fatal": r"\bfatal\b|unhandled exception",
    "script": r"virtual machine exception|can't compile|script\s*\(e\)",
    "resource": r"failed to open|cannot load resource|wrong guid|guid.*mismatch",
    "dependency": r"missing dependency|dependency.*not found",
    "network": r"\bdisconnect(?:ed)?\b|connection timed out",
}


def profile(lines):
    totals = Counter()
    first = {}
    for n, line in enumerate(lines, start=1):
        for category, pattern in PATTERNS.items():
            if re.search(pattern, line, re.IGNORECASE):
                first.setdefault(category, n)
                totals[category] += 1
    return {"occurrences": dict(totals), "firstLine": first}
