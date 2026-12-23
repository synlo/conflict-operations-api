"""Compare aggregate five-minute workload ranges without identifying players."""
from math import isfinite
from statistics import median

LOAD = ("players", "aiChar", "activeVehicles", "projectiles")
FIELDS = {"block", "count", "coverage", "spanSeconds", "median", "p10", "ranges"}


def _valid_number(value, limit):
    return type(value) in (int, float) and 0 <= value <= limit and isfinite(value)


def _read(rows):
    if type(rows) is not list or len(rows) > 2048:
        raise ValueError("Expected at most 2048 five-minute summaries")
    good, seen = [], set()
    for r in rows:
        if type(r) is not dict or set(r) != FIELDS:
            raise ValueError("Only documented aggregate fields are accepted")
        if (type(r["block"]) is not int or r["block"] < 0 or r["block"] in seen
                or type(r["count"]) is not int or not 0 <= r["count"] <= 300
                or not _valid_number(r["coverage"], 1)
                or not _valid_number(r["spanSeconds"], 300)):
            raise ValueError("Invalid or duplicate observation")
        seen.add(r["block"])
        if r["count"] != 30 or r["coverage"] < .99 or r["spanSeconds"] < 280:
            continue
        if (not _valid_number(r["median"], 1000) or not _valid_number(r["p10"], 1000)
                or not 0 < r["p10"] <= r["median"]):
            raise ValueError("Invalid FPS distribution")
        load = r["ranges"]
        if type(load) is not dict or set(load) - set(LOAD):
            raise ValueError("Unexpected workload fields")
        if set(load) != set(LOAD):
            continue
        for k in LOAD:
            pair = load[k]
            if (type(pair) is not list or len(pair) != 2
                    or any(type(v) is not int for v in pair)
                    or not 0 <= pair[0] <= pair[1] <= (128 if k == "players" else 10**7)):
                raise ValueError("Invalid workload range")
        if load["players"][0] > 0:
            good.append(r)
    return sorted(good, key=lambda r: r["block"])


def _distance(a, b):
    # Require comparable extrema for every load dimension. Do not treat a zero
    # baseline as evidence of active combat. Match integral counts exactly there.
    cost = 0
    for k in LOAD:
        for old, new in zip(a["ranges"][k], b["ranges"][k]):
            if (old == 0) != (new == 0) or abs(old-new) > max(1, old/10):
                return None
            cost += abs(old-new) / max(1, old)
    return cost


def compare_windows(baseline, current):
    """Chronological pairing, no reuse, no percentage below six pairs."""
    available, after = _read(baseline), _read(current)
    excluded = len(baseline) + len(current) - len(available) - len(after)
    pairs = []
    for row in after:
        best = min(((distance, i) for i, old in enumerate(available)
                    if (distance := _distance(old, row)) is not None), default=None)
        if best:
            pairs.append((available.pop(best[1]), row))
    result = dict(pairs=len(pairs), incompleteOrEmpty=excluded,
                  unmatchedBaseline=len(available), unmatchedCurrent=len(after)-len(pairs),
                  medianPairDeltaPct=None, causeProved=False)
    if len(pairs) >= 6:
        result["medianPairDeltaPct"] = {
            k: round(median(100*(new[k]/old[k]-1) for old, new in pairs), 2)
            for k in ("median", "p10")}
    return result
