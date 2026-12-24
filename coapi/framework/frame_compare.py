"""Compare paired five-minute server observations without any player records."""
from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path
from statistics import median

LIMITS = {"players": 3, "ai": 10, "activeVehicles": 3, "vehicles": 15, "ageSeconds": 1800}
METRICS = ("medianFps", "p10Fps")


def checked(rows):
    if not isinstance(rows, list) or len(rows) > 2048:
        raise ValueError("Expected a list of at most 2048 observations per version")
    seen = set()
    for r in rows:
        if type(r) is not dict or set(r) != set(LIMITS).union(METRICS, {"block"}):
            raise ValueError("Use only the documented aggregate fields")
        if any(type(r[k]) is not int or not 0 <= r[k] <= 10**9 for k in (*LIMITS, "block")):
            raise ValueError("Invalid population, time or block number")
        if r["players"] > 128 or r["activeVehicles"] > r["vehicles"] or r["block"] in seen:
            raise ValueError("Impossible counts or duplicate block")
        if any(type(r[k]) not in (int, float) or not 0 < r[k] <= 1000 or not isfinite(r[k]) for k in METRICS):
            raise ValueError("Invalid FPS")
        if r["p10Fps"] > r["medianFps"]:
            raise ValueError("Tenth percentile exceeds median")
        seen.add(r["block"])
    return sorted(rows, key=lambda row: row["block"])


def compare(baseline, current):
    """Pair each current block with its nearest unused baseline within all five limits."""
    pool = checked(baseline)
    pairs = []
    for row in checked(current):
        best = None
        for index, old in enumerate(pool):
            if abs(old["players"] - row["players"]) > LIMITS["players"]:
                continue
            gaps = [abs(old[k] - row[k]) / limit for k, limit in LIMITS.items()]
            if max(gaps) <= 1:
                candidate = (sum(gaps), old["block"], index)
                if best is None or candidate < best:
                    best = candidate
        if best is not None:
            pairs.append((pool.pop(best[2]), row))
    result = dict(pairs=len(pairs), baselineUnmatched=len(pool), currentUnmatched=len(current) - len(pairs))
    if len(pairs) < 6:
        return dict(result, status="insufficient")
    changes = {key: round(median(100 * (n[key] / p[key] - 1) for p, n in pairs), 2) for key in METRICS}
    return dict(result, status="review" if min(changes.values()) <= -5 else "observed", medianDeltaPct=changes)


def compare_replays(baseline, current):
    """Compare an isolated pair with fixed inputs. No live capacity prediction.

    Profile values are opaque revision labels or content digests. Supply
    player-free aggregates for the same measurement interval in both runs.
    """
    profile = ("engine", "providers", "layout", "orders", "window")
    workload = ("characters", "seats", "rounds", "movingVehicles", "vehicleShots")
    for trial in (baseline, current):
        if type(trial) is not dict or set(trial) != {*profile, *workload, *METRICS, "version"}:
            raise ValueError("Expected the documented replay fields only")
        if any(type(trial[k]) is not str or not trial[k].strip() for k in (*profile, "version")):
            raise ValueError("Missing revision or input identity")
        if any(type(trial[k]) is not int or not 0 <= trial[k] <= 10**9 for k in workload):
            raise ValueError("Invalid workload")
        if (any(type(trial[k]) not in (int, float) or not 0 < trial[k] <= 1000 for k in METRICS)
                or trial["p10Fps"] > trial["medianFps"]):
            raise ValueError("Invalid FPS")
    if baseline["version"] == current["version"] or any(baseline[k] != current[k] for k in profile):
        raise ValueError("Expected distinct versions with matching inputs")
    reasons = [k for k in workload if baseline[k] == 0
               or 10 * abs(current[k] - baseline[k]) > baseline[k]]
    changes = None
    if not reasons:
        changes = {key: round(100 * (current[key]/baseline[key]-1), 2) for key in METRICS}
    return dict(matched=not reasons, unmatchedFields=reasons, deltaPct=changes, liveCapacityProved=False)


def sustained_pressure(samples, *, live_alerts=False):
    """Analyze one mission's anonymized ten-second observations in clock order."""
    if type(samples) is not list or len(samples) > 8640:
        raise ValueError("Expected at most one day of readings")
    if type(live_alerts) is not bool:
        raise ValueError("Expected a boolean alert profile")
    bands = ((60, 120), (45, 60), (30, 30)) if live_alerts else ((60, 60), (45, 30), (35, 20))
    last = None
    since = {}
    events = []
    current = 0
    healthy = None
    gaps = 0
    for row in samples:
        if type(row) is not dict or set(row) != {"second", "players", "fps"}:
            raise ValueError("Unexpected sample fields")
        time = row["second"]
        fps = row["fps"]
        if (type(time) is not int or time < 0 or type(row["players"]) is not int
                or not 0 <= row["players"] <= 128 or type(fps) not in (int, float)
                or not 0 < fps <= 1000 or not isfinite(fps)):
            raise ValueError("Invalid observation")
        if last is not None and time <= last:
            raise ValueError("Out-of-order or duplicate observation")
        if last is not None and not 8 <= time-last <= 15:
            since.clear()
            healthy = None
            gaps += 1
        last = time
        if not row["players"] or time < 120:
            since.clear()
            healthy = None
            continue
        level = 0
        for index, (limit, duration) in enumerate(bands, 1):
            if fps < limit:
                if time - since.setdefault(limit, time) >= duration:
                    level = index
            else:
                since.pop(limit, None)
        if level > current:
            current = level
            events.append(dict(second=time, belowFps=bands[level-1][0]))
        if fps < (60 if live_alerts else 90):
            healthy = None
        elif healthy is None:
            healthy = time
        elif current and time - healthy >= 60:
            current = 0
            events.append(dict(second=time, recovered=True))
    return dict(transitions=events, gaps=gaps, openLevel=current)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    rows = json.loads(parser.parse_args().observations.read_text(encoding="utf-8"))
    if type(rows) is not dict or set(rows) != {"baseline", "current"}:
        parser.error("Expected baseline and current arrays")
    print(json.dumps(compare(rows["baseline"], rows["current"]), indent=2))
