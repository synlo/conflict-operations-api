"""Present only approved, pre-aggregated receipts to the public board."""
from typing import NamedTuple


class Entry(NamedTuple):
    rank: int | None
    alias: str
    cents: int
    gifts: int


def leaderboard(people, disclosed, *, include_names=True):
    """Both inputs are keyed by account, never by a formatted display name.

    people maps currently verified members to aliases. disclosed contains only
    approved (alias, integer cents, gift count) tuples for the requested window.
    The output deliberately contains no member IDs or private balances.
    """
    ranked, names = [], []
    for member, alias in people.items():
        record = disclosed.get(member)
        if record and record[0] == alias and record[1] > 0 and record[2] > 0:
            ranked.append((-record[1], alias.casefold(), str(member), alias, record[2]))
        elif include_names:
            names.append(alias)
    rows = [Entry(i, alias, -neg, count)
            for i, (neg, _, _, alias, count) in enumerate(sorted(ranked), 1)]
    return rows + [Entry(None, name, 0, 0) for name in sorted(names, key=str.casefold)]
