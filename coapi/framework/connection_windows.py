"""Count disconnect clusters and completed return windows from one game session."""
from collections import Counter, deque
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class Event:
    second: int
    sequence: int
    slot: int
    kind: str


FAILURES = ("timeout", "stalled", "system")


def summarize(rows: Iterable[Event], now: int, *, coverage_gap: bool = False) -> dict:
    """Use elapsed seconds and local aliases that persist only until the next boot.

    Sequence numbers identify events. Drop exact replays and reject collisions.
    A player may rejoin more than once, so count each completed opportunity
    separately. No player, event or session identifier appears in the output.
    """
    if type(now) is not int or now < 0 or type(coverage_gap) is not bool:
        raise ValueError("invalid window")
    unique = {}
    for row in rows:
        if not isinstance(row, Event) or any(
            type(n) is not int or n < 0 for n in (row.second, row.sequence, row.slot)
        ) or row.kind not in (*FAILURES, "join"):
            raise ValueError("invalid event")
        if not now - 1200 <= row.second <= now:
            continue
        if unique.setdefault(row.sequence, row) != row:
            raise ValueError("conflicting sequence in one boot")

    pending, recent = {}, []
    eligible = returned = 0
    for row in sorted(unique.values(), key=lambda r: (r.second, r.sequence)):
        left = pending.pop(row.slot, None)
        if left is not None and left <= now - 600:
            eligible += 1
            if row.kind == "join" and row.second - left <= 600:
                returned += 1
        if row.kind != "join":
            pending[row.slot] = row.second
            if row.second >= now - 900:
                recent.append(row)
    eligible += sum(left <= now - 600 for left in pending.values())
    counts = Counter(r.kind for r in recent)
    per_slot = Counter(r.slot for r in recent)
    bursts = []
    for width, threshold in ((15, 3), (30, 5)):
        window, distinct = deque(), Counter()
        for row in recent:
            while window and row.second - window[0].second > width:
                old = window.popleft().slot
                distinct[old] -= 1
                if not distinct[old]:
                    del distinct[old]
            window.append(row)
            distinct[row.slot] += 1
            if row.second >= now - 120 and len(distinct) >= threshold:
                bursts.append(width)
                break

    return {
        "affected_15m": len(per_slot),
        "failures_15m": {kind: counts[kind] for kind in FAILURES},
        "recent_burst_seconds": bursts,
        "repeat_failures": max(per_slot.values(), default=0) >= 3,
        "return_opportunities": None if coverage_gap else eligible,
        "returns_10m": None if coverage_gap else returned,
        "low_return_rate": not coverage_gap and eligible >= 5 and 5 * returned < 2 * eligible,
        "coverage_gap": coverage_gap,
    }
