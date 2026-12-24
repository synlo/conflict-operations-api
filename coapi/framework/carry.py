"""Rehearse a carry rule against anonymized before / after inventory snapshots."""
from dataclasses import dataclass
from collections.abc import Mapping


@dataclass(frozen=True)
class Item:
    """A shot is represented by its round or its loaded tube, never both."""
    shots: int = 0
    contents: tuple[str, ...] = ()
    tube: bool = False


def count(items: Mapping[str, Item], roots: tuple[str, ...]) -> int:
    """Walk containers once. Repeated references are common in inventory previews."""
    seen = set()
    stack = list(roots)
    shots = 0
    while stack:
        key = stack.pop()
        if key in seen:
            continue
        if key not in items or len(seen) >= 512:
            raise ValueError("incomplete inventory")
        seen.add(key)
        item = items[key]
        if type(item.shots) is not int or item.shots < 0 or (item.tube and item.shots > 1):
            raise ValueError("invalid shot count")
        shots += item.shots
        if not item.tube:
            stack.extend(item.contents)
    return shots


def allow(items: Mapping[str, Item], before: tuple[str, ...], after: tuple[str, ...],
          limit: int = 3) -> bool:
    """Evaluate both sides of a swap on their own carrier's latest inventory."""
    if type(limit) is not int or limit < 0:
        raise ValueError("invalid carry limit")
    return count(items, after) <= max(limit, count(items, before))
