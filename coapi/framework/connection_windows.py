"""Count disconnect clusters and completed return windows from one game session."""
import hashlib
import re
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


# Engine notifications, never chat text or an inferred reason code.
TIMEOUT = re.compile(
    r'^RPL\s*:\s*(?:Server L2 live connection timeout|ServerImpl event: connection timeout)'
    r'(?:\s+\((?:identity=(?P<handle>0x[0-9a-fA-F]+)|[^()\r\n]*)\))?\s*$')
TERMINAL = re.compile(
    r'^RPL\s*:\s*(?:Server event Disconnected|ServerImpl event: disconnected)'
    r' \(identity=(0x[0-9a-fA-F]+)(?:, slots=\d+/\d+)?\)?, group=(\d+), reason=(\d+)\)?\s*$')


def timeout_signal(body, clock, offset, recent, scope):
    """Keep a two-second correlation cache separate from the exported rows."""
    if not body.startswith('RPL') or not ('timeout' in body or 'isconnected' in body):
        return None
    hit = TIMEOUT.fullmatch(body)
    end = None if hit else TERMINAL.fullmatch(body)
    if not hit and not end:
        return None
    for token, item in list(recent.items()):
        if not 0 <= clock - item[0] <= 2:
            del recent[token]
    handle = hit['handle'] if hit else end[1]
    if not handle:
        return {'kind': 'connection_timeout'}
    key = hashlib.sha256((scope + '/' + handle.lower()).encode()).hexdigest()
    prior = recent.get(key)
    if hit:
        if prior:
            return None
        if len(recent) >= 256:
            del recent[next(iter(recent))]
        recent[key] = [clock, offset, False]
        return {'kind': 'connection_timeout'}
    if not prior or prior[2] or offset <= prior[1]:
        return None
    prior[2] = True
    if end.groups()[1:] == ('1', '4'):
        return {'kind': 'timeout_disconnect', 'timeoutOffset': prior[1]}
    return None


def summarize_timeouts(records: Iterable[tuple[float, int, str]]) -> dict:
    """Count native timeout events and matching disconnects from one server boot.

    Pass elapsed seconds, increasing log offset and the engine channel plus
    message, in order. Begin a new call after a log gap, rotation or restart.
    No identifiers or player-written messages appear in the result.
    """
    cache = {}
    last_time = last_offset = -1
    hits = matched = 0
    for second, offset, body in records:
        if (type(second) not in (int, float) or not 0 <= second < float("inf")
                or type(offset) is not int or offset <= last_offset or second < last_time
                or not isinstance(body, str) or "\n" in body or "\r" in body):
            raise ValueError("invalid event order or message")
        last_time, last_offset = second, offset
        entry = timeout_signal(body, second, offset, cache, "boot")
        if entry is None:
            continue
        hits += entry["kind"] == "connection_timeout"
        matched += entry["kind"] == "timeout_disconnect"
    return {"timeouts": hits, "matched_disconnects": matched, "unpaired_timeouts": hits - matched}


def recovery_windows(rows, now, *, gap=False):
    """Summarize the first return after each failure in a single boot.

    Input tuples contain server second, sequence, transient alias, event type
    and first-spawn delay (-1 for an observed unspawned departure). A return
    counts as stable only if a deployment is observed and the visit survives
    for at least 60 more seconds. Censored observations never count as failures.
    """
    active, pending, visits = {}, {}, []
    unique = {}
    for row in rows:
        at, seq, alias, action, delay = row
        if not now - 1800 <= at <= now:
            continue
        if unique.setdefault(seq, row) != row:
            gap = True
    for at, seq, alias, action, delay in sorted(unique.values(), key=lambda e: (e[0], e[1])):
        if action == "join":
            if alias in active:
                gap = True
            active[alias] = [at, delay, None]
            previous = pending.pop(alias, None)
            if previous is not None:
                previous[1] = active[alias]
            continue
        visit = active.pop(alias, None)
        if visit is not None:
            visit[2] = at
            if delay is not None:
                if visit[1] is not None and visit[1] != delay:
                    gap = True
                visit[1] = delay
        if action in ("system", "timeout", "stalled"):
            visits.append([at, None])
            pending[alias] = visits[-1]
    out = {}
    for seconds in (120, 300, 900):
        eligible = joined = deployed = stable = failed = unknown = 0
        for left, visit in visits:
            # Use complete observation windows with a one-minute survival margin.
            if not now - 1800 <= left <= now - seconds - 60:
                continue
            eligible += 1
            if visit is None or visit[0] > left + seconds:
                continue
            joined += 1
            at, delay, end = visit
            if delay is None or type(delay) is not int or delay < -1:
                unknown += 1
            elif delay == -1:
                if end is not None and end <= left + seconds:
                    failed += 1
            elif at + delay <= left + seconds:
                deployed += 1
                if end is None or end >= at + delay + 60:
                    stable += 1
        out[str(seconds)] = None if gap else dict(eligible=eligible, joined=joined, deployed=deployed,
                                                   stable=stable, preSpawnExit=failed, unknown=unknown)
    return out
