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


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    rows = json.loads(parser.parse_args().observations.read_text(encoding="utf-8"))
    if type(rows) is not dict or set(rows) != {"baseline", "current"}:
        parser.error("Expected baseline and current arrays")
    print(json.dumps(compare(rows["baseline"], rows["current"]), indent=2))
