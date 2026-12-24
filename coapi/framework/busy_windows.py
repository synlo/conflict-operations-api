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


# One uninterrupted session per side. The caller supplies the same SHA-256 of
# game build, provider order, scenario, engine and game settings on both sides.
BANDS = ((10, 19), (20, 29), (30, 39), (40, 49), (50, 59), (60, 79), (80, 128))
OBSERVATIONS = {"below45", "below60", "playerSeconds", "timeouts", "frames", "severe"}


def session_pressure(windows):
    """Report stable population bands for one boot. Histogram keys are tenths of FPS.

    Never split a window crossing a population boundary across bands. A restart
    starts a new list. No clock times, host names or user identifiers are needed.
    """
    if type(windows) is not list or len(windows) > 288:
        raise ValueError("Expected at most one day per boot")
    accepted = {}
    previous = None
    incomplete = crossed = 0
    for row in windows:
        if type(row) is not dict or set(row) != FIELDS | {"histogram", "missionAgeSeconds"}:
            raise ValueError("Expected one aggregate per window")
        age = row["missionAgeSeconds"]
        if type(age) is not int or age < 0 or type(row["block"]) is not int:
            raise ValueError("Missing session clock")
        if previous and (previous[0] >= row["block"] or previous[1] >= age):
            raise ValueError("Duplicate, out of order or mixed session")
        previous = row["block"], age
        if not _read([{key: row[key] for key in FIELDS}]):
            incomplete += 1
            continue
        h = row["histogram"]
        if (type(h) is not dict or not 0 < len(h) <= row["count"]
                or any(type(k) is not int or not 0 <= k <= 10000
                       or type(n) is not int or n < 1 for k, n in h.items())
                or sum(h.values()) != row["count"]):
            raise ValueError("Count or histogram drift")
        low, high = row["ranges"]["players"]
        for lo, hi in BANDS:
            if lo <= low <= high <= hi:
                samples, vehicles, characters = accepted.setdefault(f"{lo}-{hi}", ([], [], []))
                samples.extend(k for k, n in h.items() for _ in range(n))
                vehicles.append(row["ranges"]["activeVehicles"][1])
                characters.append(row["ranges"]["aiChar"][1])
                break
        else:
            crossed += 1
    bands = {}
    for key, (samples, vehicles, characters) in accepted.items():
        samples.sort()
        n = len(samples)
        bands[key] = dict(windows=len(vehicles), samples=n, medianFps=round(median(samples)/10, 2),
                          p10Fps=samples[(n-1)//10]/10,
                          below60Pct=round(100*sum(x < 600 for x in samples)/n, 1),
                          below45Pct=round(100*sum(x < 450 for x in samples)/n, 1),
                          activeVehiclePeaks=[min(vehicles), max(vehicles)],
                          activeCharacterPeaks=[min(characters), max(characters)])
    return dict(bands=bands, incomplete=incomplete, crossedOrLow=crossed, causeProved=False)


def _stratify(rows):
    if type(rows) is not list or len(rows) > 288:
        raise ValueError("Expected at most 24 hours per session")
    grouped = {low: [] for low, _ in BANDS}
    base, data = [], {}
    for row in rows:
        if (type(row) is not dict or set(row) - FIELDS - OBSERVATIONS - {"missionAgeSeconds"}
                or type(row.get("missionAgeSeconds")) is not int
                or not 0 <= row["missionAgeSeconds"] <= 10**8 or type(row.get("block")) is not int):
            raise ValueError("Expected aggregate fields and mission age")
        for k in OBSERVATIONS:
            if row.get(k) is not None and (type(row[k]) is not int or not 0 <= row[k] <= 10**10):
                raise ValueError("Invalid observation count")
        for k, limit in (("below45", "below60"), ("below60", "count"), ("below45", "count"),
                         ("severe", "frames")):
            if row.get(k) is not None and type(row.get(limit)) is int and row[k] > row[limit]:
                raise ValueError("Count exceeds denominator")
        base.append({k: row[k] for k in FIELDS if k in row})
        data[row["block"]] = row
    eligible = _read(base)
    last = None
    for item in eligible:
        row = data[item["block"]]
        age = row["missionAgeSeconds"]
        if last is not None and abs(age-last[0]-300*(row["block"]-last[1])) > 20:
            raise ValueError("Mixed sessions or overlapping five-minute blocks")
        last = (age, row["block"])
        for low, high in BANDS:
            start, end = item["ranges"]["players"]
            if low <= start <= end <= high:
                grouped[low].append(row)
                break
    return grouped, len(rows)-len(eligible), len(eligible)-sum(map(len, grouped.values()))


def _pair(old, new):
    # Maximum ordered match count, then minimum total workload and age
    # distance. Retain chronology without allowing a block to be spent twice.
    costs = [(0, 0.)]*(len(new)+1)
    steps = []
    for left in old:
        prior, costs = costs, [(0, 0.)]
        direction = bytearray()
        for j, right in enumerate(new):
            best, choice = min((prior[j+1], 0), (costs[j], 1))
            age = abs(left["missionAgeSeconds"]-right["missionAgeSeconds"])
            distance = _distance(left, right) if age <= 900 else None
            if distance is not None:
                score = (prior[j][0]-1, prior[j][1]+distance+age/900)
                if score < best:
                    best, choice = score, 2
            costs.append(best)
            direction.append(choice)
        steps.append(direction)
    pairs = []
    i, j = len(old), len(new)
    while i and j:
        choice = steps[i-1][j-1]
        if choice == 2:
            pairs.append((old[i-1], new[j-1]))
        if choice != 1:
            i -= 1
        if choice != 0:
            j -= 1
    return pairs[::-1]


def _metrics(group):
    def normalized(key, denominator, scale):
        if any(row.get(k) is None for row in group for k in (key, denominator)):
            return None
        total = sum(row[denominator] for row in group)
        return round(scale*sum(row[key] for row in group)/total, 3) if total else None
    return dict(medianWindowFPS=round(median(r["median"] for r in group), 2),
                medianWindowP10=round(median(r["p10"] for r in group), 2),
                below60Pct=normalized("below60", "count", 100),
                below45Pct=normalized("below45", "count", 100),
                severePerMillionFrames=normalized("severe", "frames", 10**6),
                matchedTimeoutsPer100PlayerHours=normalized("timeouts", "playerSeconds", 360000))


def compare_by_population(baseline, current, *, baseline_scope, current_scope):
    """First-day host comparison. Omit deltas for small or incomparable samples."""
    if (type(baseline_scope) is not str or type(current_scope) is not str
            or len(baseline_scope) != 64 or any(c not in "0123456789abcdef" for c in baseline_scope)
            or baseline_scope != current_scope):
        raise ValueError("Verify matching build and configuration before comparing hosts")
    before, incomplete_a, crossed_a = _stratify(baseline)
    after, incomplete_b, crossed_b = _stratify(current)
    bands = {}
    for lo, hi in BANDS:
        pairs = _pair(before[lo], after[lo])
        data = dict(pairs=len(pairs), unmatchedBaseline=len(before[lo])-len(pairs),
                    unmatchedCurrent=len(after[lo])-len(pairs), comparison=None)
        if len(pairs) >= 6:
            a, b = zip(*pairs)
            data["comparison"] = dict(baseline=_metrics(a), current=_metrics(b),
                medianPairDeltaPct={k: round(median(100*(y[k]/x[k]-1) for x,y in pairs),2)
                                    for k in ("median","p10")})
        bands[f"{lo}-{hi}"] = data
    return dict(bands=bands, incompleteOrEmpty=[incomplete_a, incomplete_b],
                mixedOrOutsideBands=[crossed_a, crossed_b], causeProved=False)
