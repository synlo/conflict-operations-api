"""Reference checks for a selected-player event menu.

Inputs come from the server's current authenticated editor session. Treat each
tier as an opaque identifier. Recheck the actor and the target on confirmation.
"""
from dataclasses import dataclass
from math import isfinite


def event_tools(level, mask):
    """Resolve only the event tools in policy 2. No grants for stale policies."""
    if type(level) is not int or type(mask) is not int:
        return frozenset()
    if (level, mask) == (2, 2):
        return frozenset({"place", "transfer"})
    if (level, mask) in {(6, 10), (3, 14), (4, 30), (5, 62)}:
        return frozenset({"place", "transfer", "rank", "restore"})
    return frozenset()


@dataclass(frozen=True)
class Selection:
    actor_session: str
    target_session: str
    faction: str
    operation: str
    value: str


RANKS = frozenset({"private", "corporal", "sergeant", "lieutenant",
                   "captain", "major", "colonel"})


def confirm_rank(pending, current, elapsed, *, level, mask, issuer=None):
    """Check a single temporary rank operation. Consume the pending action on use.

    Supply fresh, server-resolved session keys and gameplay state for current.
    The caller must already have verified an active editor and valid link.
    """
    if not isinstance(current, Selection) or pending != current:
        return False
    if type(elapsed) not in (int, float) or not 0 <= elapsed <= 8 or not isfinite(elapsed):
        return False
    if not current.actor_session or not current.target_session or current.faction not in ("US", "USSR"):
        return False
    if current.operation not in event_tools(level, mask):
        return False
    if level == 6 and (current.actor_session == current.target_session or
                       issuer not in (None, current.actor_session)):
        return False
    if current.operation == "restore":
        return current.value == "" and issuer is not None
    return current.operation == "rank" and current.value in RANKS
