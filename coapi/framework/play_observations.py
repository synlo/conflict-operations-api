"""Aggregate-only comparisons. A flag requests review and never changes a rule."""
from math import isfinite
from statistics import median


def count(v):
    return type(v) is int and v >= 0


def outcome(row):
    """Classify a server observation without guessing an unknown relationship."""
    if (row.get("authority") != "server" or row.get("careerEligible") is not True
            or any(row.get(k) for k in ("gmAssisted", "testing", "adminDespawn"))):
        return "excluded"
    if row.get("suicide") is True:
        return "suicide"
    if row.get("environmental") is True:
        return "environment"
    a, b = row.get("killerType"), row.get("victimType")
    if a == "AI" and b == "PLAYER":
        return "pveDeath"
    if a != "PLAYER" or b not in ("AI", "PLAYER"):
        return "unknown"
    if row.get("teamkill") is True and row.get("enemyKill") is False:
        return "friendly"
    if row.get("teamkill") is not False or row.get("enemyKill") is not True:
        return "unknown"
    if b == "AI":
        return "pveKill"
    if {row.get("killerFaction"), row.get("victimFaction")} != {"US", "USSR"}:
        return "unknown"
    return "pvpKill"


def compare(sessions):
    """Compare matched opposing sides within sessions, preserving the exposure denominator."""
    rates = []
    seen = set()
    for s in sessions:
        key = s.get("session")
        if not key or key in seen or s.get("complete") is not True:
            continue
        seen.add(key)
        a, b = s.get("US", {}), s.get("USSR", {})
        if not all(count(side.get(k)) for side in (a,b) for k in ("seconds","pvpKill","unknown")):
            continue
        if min(a["seconds"],b["seconds"]) < 3600 or min(a["seconds"],b["seconds"]) < .9*max(a["seconds"],b["seconds"]):
            continue
        kills = a["pvpKill"] + b["pvpKill"]
        if kills < 30 or a["unknown"]+b["unknown"] > .1*kills:
            continue
        rates.append(tuple(round(v["pvpKill"]*3600/v["seconds"], 3) for v in (a,b)))
    result = dict(matched=len(rates), action="insufficient", automatic=False)
    if len(rates) >= 3:
        result.update(action="observe", perHour=dict(US=median(x for x,y in rates),
                                                     USSR=median(y for x,y in rates)))
        for i, side in enumerate(("US","USSR")):
            if all(pair[i] > 1.25*pair[1-i] for pair in rates):
                result.update(action="review", side=side)
    return result


def summarize_samples(rows, generation, start, end):
    """Half-open event-time window. Conflicting replays invalidate a sample."""
    if not generation or not start < end:
        raise ValueError("missing generation or window")
    samples, conflicts = {}, set()
    for r in rows:
        if r.get("generation") != generation:
            continue
        seq, at, fps = r.get("sequence"), r.get("at"), r.get("fps")
        if not count(seq) or not all(type(x) in (float,int) and isfinite(x) for x in (at,fps)) or fps < 0:
            continue
        if samples.setdefault(seq,(at,fps)) != (at,fps):
            conflicts.add(seq)
    values = sorted(fps for key,(at,fps) in samples.items() if start <= at < end and key not in conflicts)
    return dict(samples=len(values), conflicts=len(conflicts), median=median(values) if values else None,
                p10=values[len(values)//10] if values else None,
                below60=sum(x < 60 for x in values) if values else None)
