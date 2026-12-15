"""Plan read-only investigation waves and bind results to the exact evidence."""
import json
import hashlib
import re


def checkpoint(snapshot):
    if not isinstance(snapshot, dict) or not snapshot:
        raise ValueError("Supply the evidence identity")
    data = json.dumps(snapshot, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def waves(tasks, identity, limit=4):
    if type(limit) is not int or not 1 <= limit <= 4:
        raise ValueError("One to four reviewers per wave")
    if not isinstance(tasks, list) or not tasks or not all(isinstance(t, str) and
            re.fullmatch("[a-z][a-z0-9-]{0,47}", t) for t in tasks) or len(set(tasks)) != len(tasks):
        raise ValueError("Supply unique short task names")
    return dict(evidence=checkpoint(identity), mode="read-only", writers=1,
                waves=[tasks[i:i+limit] for i in range(0, len(tasks), limit)])


def reconcile(plan, results, identity):
    expected = {t for group in plan["waves"] for t in group}
    if plan["evidence"] != checkpoint(identity):
        raise ValueError("Evidence changed")
    recorded = {}
    for row in results:
        name = row["task"]
        if name not in expected or name in recorded or row["evidence"] != plan["evidence"]:
            raise ValueError("Unexpected, duplicate or stale result")
        if row["status"] not in ("pass", "blocked", "finding"):
            raise ValueError("Unknown result")
        recorded[name] = row["status"]
    return dict(missing=sorted(expected - recorded.keys()),
                attention=sorted(t for t, state in recorded.items() if state != "pass"),
                complete=len(recorded) == len(expected))
