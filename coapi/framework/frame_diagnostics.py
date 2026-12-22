"""Measure frame pressure in one server generation. Accept only aggregate inputs."""
from collections import Counter
from math import isfinite
from statistics import median


def _number(value, high):
    if type(value) not in (float, int) or not 0 <= value <= high or not isfinite(value):
        raise ValueError("Invalid observation")
    return value


def phase_rates(rows):
    """Weight each frame equally and keep each phase, boundary and platform separate."""
    groups = {}
    for row in rows:
        if set(row) != {"phase", "end", "platform", "frames", "slow", "severe", "worst"}:
            raise ValueError("Unexpected client fields")
        key = row["phase"], row["end"], row["platform"]
        if (key[0] not in ("spawn", "gm", "play") or type(key[1]) is not int or
                key[1] not in (2, 5, 10, 15, 20, 30, 45, 60) or
                key[2] not in ("unknown", "pc", "ps5", "xbox-s", "xbox-x")):
            raise ValueError("Unknown phase or platform")
        frames, slow, severe, worst = (row[k] for k in ("frames", "slow", "severe", "worst"))
        if (any(type(n) is not int for n in (frames, slow, severe, worst))
                or not 0 <= severe <= slow <= frames <= 20000 or frames == 0
                or not 0 <= worst <= 60000 or bool(severe) != (worst >= 100)
                or bool(slow) != (worst >= 50)):
            raise ValueError("Inconsistent counters")
        acc = groups.setdefault(key, Counter())
        acc.update(frames=frames, slow=slow, severe=severe, reports=1, over250=int(worst >= 250))
        acc["worst"] = max(acc["worst"], worst)
    return [dict(phase=key[0], end=key[1], platform=key[2], **counts,
                 slowPer1000=round(1000 * counts["slow"] / counts["frames"], 3),
                 severePer1000=round(1000 * counts["severe"] / counts["frames"], 3))
            for key, counts in sorted(groups.items())]


def pressure_intervals(samples, events):
    """Use adjacent ten-second observations. Count events in [start, end) once.

    Supply elapsed seconds from one boot. Sequence numbers identify event records,
    never players. A missing sample leaves its associated events unpaired.
    """
    windows = []
    last = None
    gaps = 0
    for row in samples:
        if set(row) != {"second", "fps"}:
            raise ValueError("Unexpected server fields")
        at = _number(row["second"], 1e9)
        fps = _number(row["fps"], 1000)
        if last is not None:
            if at <= last:
                raise ValueError("Non-increasing samples")
            if 8 <= at - last <= 12:
                windows.append(dict(start=last, end=at, fps=fps, timeout=0, replication=0))
            else:
                gaps += 1
        last = at
    seen = {}
    for event in events:
        if set(event) != {"second", "sequence", "kind"}:
            raise ValueError("Unexpected event fields")
        seq = event["sequence"]
        kind = event["kind"]
        if type(seq) is not int or seq < 0 or kind not in ("timeout", "replication"):
            raise ValueError("Invalid event")
        value = (_number(event["second"], 1e9), kind)
        if seen.setdefault(seq, value) != value:
            raise ValueError("Conflicting sequence")
    index = unpaired = 0
    for second, kind in sorted(seen.values()):
        while index < len(windows) and second >= windows[index]["end"]:
            index += 1
        if index == len(windows) or second < windows[index]["start"]:
            unpaired += 1
        else:
            windows[index][kind] += 1
    values = sorted(w["fps"] for w in windows)
    return dict(intervals=len(values), gaps=gaps, unpaired=unpaired,
                median=median(values) if values else None, p10=values[(len(values)-1)//10] if values else None,
                below60=sum(v < 60 for v in values), below45=sum(v < 45 for v in values),
                timeouts=sum(w["timeout"] for w in windows),
                replicationErrors=sum(w["replication"] for w in windows),
                overlaps=sum(bool(w["timeout"] and w["replication"]) for w in windows),
                timeoutBelow45=sum(w["timeout"] for w in windows if w["fps"] < 45),
                causeProved=False)
