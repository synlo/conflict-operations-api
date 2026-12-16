"""Offline reconciliation primitives. No network, credentials or release authority."""
import math
import re

STATES = ("HEALTHY", "STALE", "DEGRADED", "OFFLINE", "UNKNOWN")


def observation(observed_at, ttl, *, now, valid=True, reachable=None, action="Refresh observation"):
    """Evaluate a completed check, independent of worker liveness."""
    if type(ttl) not in (int, float) or not math.isfinite(ttl) or ttl <= 0:
        raise ValueError("INVALID_TTL")
    stamped = type(observed_at) in (int, float) and math.isfinite(observed_at)
    age = now - observed_at if stamped else None
    if reachable is False:
        state = "OFFLINE"
    elif not stamped or age < -3:
        state = "UNKNOWN"
    elif valid is not True:
        state = "DEGRADED"
    elif age >= ttl:
        state = "STALE"
    else:
        state = "HEALTHY"
    return dict(status=state, checkedAt=observed_at if stamped else None,
                ageSeconds=max(0, int(age)) if age is not None else None,
                nextAction=None if state == "HEALTHY" else action)


def feed_checkpoint(previous, progress, pending=0):
    """Advance independent feeds only after delivery and cursor continuity."""
    if type(pending) is not int or pending < 0:
        raise ValueError("INVALID_PENDING")
    cursors = dict(previous.get("cursors", {}))
    gaps = set(previous.get("gaps", []))
    missing = set(progress.get("gaps", []))
    if not pending:
        for label, value in progress.get("cursors", {}).items():
            if label in missing or not value:
                continue
            # A legacy gap missing its lower bound needs independent reconciliation.
            if label in gaps and label not in cursors:
                continue
            cursors[label] = str(value)
            gaps.discard(label)
    gaps.update(missing)
    return dict(cursors=cursors, gaps=sorted(gaps), pending=pending,
                current=not gaps and pending == 0)


def repository_identity(meta, expected_id, expected_slug):
    if (type(expected_id) is not int or expected_id <= 0 or meta.get("id") != expected_id
            or meta.get("full_name") != expected_slug or meta.get("private") is not False
            or meta.get("archived") is not False or meta.get("disabled") is not False):
        raise ValueError("GITHUB_DESTINATION_MISMATCH")


def check_revision(expected, actual):
    return bool(isinstance(expected, str) and re.fullmatch("[0-9a-f]{40}", expected)
                and expected == actual)
