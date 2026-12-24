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


@dataclass(frozen=True)
class BeltSample:
    """Settled round counts from one two-player trial, with each container counted once."""
    fired: int
    mounted: int
    gunner: int
    assistant: int
    ground: int

    def check(self, *, initial: int = 750, previous_fired: int = 0) -> None:
        """Reject incomplete counts, shots going backwards, or ammunition loss/gain."""
        remaining = self.mounted, self.gunner, self.assistant, self.ground
        if any(type(n) is not int or n < 0 for n in (initial, previous_fired, self.fired, *remaining)):
            raise ValueError("invalid round count")
        if not initial or self.fired < previous_fired:
            raise ValueError("inconsistent trial")
        if self.mounted > 500:
            raise ValueError("linked belt exceeds capacity")
        delta = self.fired + sum(remaining) - initial
        if delta:
            raise ValueError(f"unaccounted round change {delta:+d}")
