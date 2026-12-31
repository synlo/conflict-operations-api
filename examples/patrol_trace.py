"""Compare a limited observer with a fictional trace of native AI patrols."""
from dataclasses import dataclass
import json
from typing import Iterable


@dataclass(frozen=True)
class Event:
    tick: int
    site: str
    generation: int
    action: str
    tracked: bool = False  # The limited observer also saw this event.


def summarize(events: Iterable[Event], *, enabled: bool = True) -> dict:
    """Supply native patrol events in tick order from a single run.

    A site can host several patrols. Give each new patrol a fresh generation.
    Repeated deferrals belong to the same patrol until it spawns.
    The action "spawn-near" assumes a nearby observer was confirmed at spawn.
    """
    if type(enabled) is not bool:
        raise ValueError("Expected a boolean enabled flag")
    seen, tracked, far = set(), set(), set()
    deferred, nearby = {}, {}
    last_tick = -1
    for event in events:
        if (not isinstance(event, Event)
                or type(event.tick) is not int or event.tick < 0
                or not isinstance(event.site, str) or not event.site.strip()
                or type(event.generation) is not int or event.generation < 1
                or event.action not in ("defer", "spawn-near", "spawn-far")
                or type(event.tracked) is not bool):
            raise ValueError("Invalid patrol observation")
        if event in seen:
            continue
        seen.add(event)
        if event.tick < last_tick:
            raise ValueError("Expected events in tick order")
        last_tick = event.tick
        key = (event.site, event.generation)
        if event.action == "defer":
            deferred[key] = event.tick
            if event.tracked:
                tracked.add(key)
        elif event.action == "spawn-near":
            nearby.setdefault(key, event.tick)
        else:
            far.add(key)

    # Compare the first spawn with the last deferral. A reused generation
    # or conflicting proximity observations cannot establish a match.
    unmatched = [
        {"site": site, "generation": generation}
        for (site, generation), tick in deferred.items()
        if (site, generation) in far or nearby.get((site, generation), -1) <= tick
    ]
    if not enabled or not deferred:
        status = "inconclusive"
    else:
        status = "incomplete" if unmatched else "matched"
    return {
        "enabled": enabled,
        "status": status,
        "globalDeferred": len(deferred),
        "trackedDeferred": len(tracked),
        "nearbySpawns": len(nearby),
        "matched": len(deferred) - len(unmatched),
        "unmatched": unmatched,
    }


def sample_cases() -> dict:
    """Compare the same fictional patrols with and without a missing spawn."""
    partial = [
        Event(1, "Mill", 1, "defer"),
        Event(2, "Quarry", 2, "defer"),
        Event(3, "Mill", 1, "spawn-near"),
        Event(4, "Quarry", 1, "spawn-near"),  # Same site, older patrol.
    ]
    return {
        "partial": summarize(partial),
        "complete": summarize([*partial, Event(5, "Quarry", 2, "spawn-near")]),
        "disabled": summarize([], enabled=False),
    }


def main():
    print(json.dumps({
        "schema": "coapi.patrol-trace/v1",
        "source": "synthetic",
        "synthetic": True,
        "releaseEvidence": False,
        "cases": sample_cases(),
        "nextCheck": "Observe each pending site and generation when a player approaches.",
    }, indent=2))


if __name__ == "__main__":
    main()
