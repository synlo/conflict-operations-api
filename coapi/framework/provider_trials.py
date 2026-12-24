"""Offline comparisons for ordered mod lists and closed ammunition transfers.

Callers supply authoritative snapshots. A successful comparison cannot establish
that a client connected or that a server actually executed a transfer.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import re

Pin = tuple[str, str]


def _pins(rows: Sequence[Pin]) -> dict[str, str]:
    result = {}
    for uid, version in rows:
        if (not re.fullmatch(r'[0-9A-F]{16}', uid)
                or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version)
                or uid in result):
            raise ValueError('duplicate or malformed provider')
        result[uid] = version
    if not result:
        raise ValueError('empty roster')
    return result


def check_roster(baseline: Sequence[Pin], proposed: Sequence[Pin],
                 additions: Sequence[Pin], revisions: Mapping[str, str],
                 parents: Mapping[str, Sequence[str]]) -> None:
    """Keep retained providers in order, inserting reviewed pins before the runtime.

    Only list dependencies that must be present in the server roster. Built-in
    game resources are outside this graph.
    """
    before, actual = _pins(baseline), _pins(proposed)
    extra = _pins(additions) if additions else {}
    if before.keys() & extra.keys() or revisions.keys() - before.keys():
        raise ValueError('conflicting change')
    runtime = next(reversed(before))
    expected = [(key, revisions.get(key, previous)) for key, previous in baseline]
    expected[-1:-1] = extra.items()
    if list(actual.items()) != expected or next(reversed(actual)) != runtime:
        raise ValueError('provider order or version drift')
    if (extra.keys() - parents.keys()) or (parents.keys() - actual.keys()):
        raise ValueError('missing or unknown dependency record')
    seen = set()
    for uid in actual:
        if set(parents.get(uid, ())) - seen:
            raise ValueError('dependency absent or too late')
        seen.add(uid)


@dataclass(frozen=True)
class Transfer:
    # A container is counted once, including belts on the ground. Exclude aliases.
    before: Mapping[str, int]
    after: Mapping[str, int]
    source: str
    target: str
    transferred: int
    fired: int = 0
    interrupted: bool = False


def check_transfer(event: Transfer, observers: Sequence[Mapping[str, int]]) -> None:
    """Verify one isolated link, including concurrent fire from the target.

    Snapshot keys are stable container IDs. Consumed containers may disappear.
    Use a separate event for a later drop, repack or pickup. Observer identity
    and independence must be established by the caller.
    """
    def positive(snapshot):
        if any(not isinstance(key, str) or not key or type(n) is not int or n < 0
               for key, n in snapshot.items()):
            raise ValueError('invalid inventory')
        return {key: n for key, n in snapshot.items() if n}

    expected = positive(event.before)
    if (event.source == event.target or event.source not in expected
            or event.target not in event.before or type(event.fired) is not int
            or event.fired < 0 or type(event.transferred) is not int
            or event.transferred < 0 or type(event.interrupted) is not bool
            or event.interrupted != (event.transferred == 0)):
        raise ValueError('invalid transfer')
    expected[event.source] -= event.transferred
    expected[event.target] = expected.get(event.target, 0) + event.transferred - event.fired
    if positive(expected) != positive(event.after):
        raise ValueError('rounds lost, duplicated or moved to an unexpected container')
    if len(observers) < 2 or any(positive(view) != positive(event.after) for view in observers):
        raise ValueError('missing or divergent peer state')
