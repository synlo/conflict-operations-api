"""Compare anonymous city samples. No player IDs, geolocation or deployment actions."""
from collections import Counter, defaultdict
from math import ceil, isfinite
from statistics import median

REGIONS = {
    "AU": ("Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide"),
    "EU": ("London", "Frankfurt", "Amsterdam", "Paris", "Warsaw"),
    "NA": ("San Francisco", "Dallas", "Chicago", "Washington", "Toronto"),
}
PERIOD = 900
DAY = 86400
WEEK = DAY * 7


def valid_latency(x):
    return type(x) in (int, float) and isfinite(x) and 0 < x <= 60000


def stats(values):
    data = sorted(x for x in values if valid_latency(x))
    if not data:
        return {"count": 0}
    mid = median(data)
    high = data[ceil(len(data) * .95) - 1]
    return dict(count=len(data), medianMs=round(mid, 2), p95Ms=round(high, 2),
                spreadMs=round(high - mid, 2))


def summarize(rows, end):
    """One vote per city per interval. A missing route never becomes a zero."""
    groups = defaultdict(dict)
    for at, city, ms in rows:
        if type(at) is int and at % PERIOD == 0 and end - WEEK <= at < end and valid_latency(ms):
            groups[city][at] = ms
    result = {}
    for region, cities in REGIONS.items():
        series = [groups[city] for city in cities]
        presence = Counter(t for city in series for t in city)
        times = {t for t, count in presence.items() if count >= 4}
        days = Counter((end - 1 - t) // DAY for t in times)
        ready = (all(days[i] >= 72 for i in range(7))
                 and all(len(times.intersection(city)) >= 336 for city in series))
        result[region] = dict(stats(v for city in series for t, v in city.items() if t in times),
                              intervals=len(times), complete=ready,
                              cities={c: len(groups[c]) for c in cities})
    return result


def compare(pairs, end):
    """Input tuples are (UTC slot, city, reference ms, candidate ms) from matched probes."""
    rows = [(t, c, a, b) for t, c, a, b in pairs if valid_latency(a) and valid_latency(b)]
    base = summarize(((t, c, a) for t, c, a, b in rows), end)
    candidate = summarize(((t, c, b) for t, c, a, b in rows), end)
    reasons = []
    gains = []
    for key, ref in base.items():
        alt = candidate[key]
        if not ref["complete"]:
            reasons.append(key + "_INSUFFICIENT_COVERAGE")
            continue
        if key == "NA":
            if alt["medianMs"] > ref["medianMs"] + 10:
                reasons.append("NA_MEDIAN")
            continue
        for field in ("medianMs", "p95Ms"):
            if alt[field] > ref[field] + 5:
                reasons.append(key + "_" + field)
        if (ref["medianMs"] - alt["medianMs"] >= 15 or
                (ref["spreadMs"] > 0 and alt["spreadMs"] <= ref["spreadMs"] * .8)):
            gains.append(key)
    cities = {}
    for city in REGIONS["AU"] + REGIONS["EU"]:
        samples = {t: (a,b) for t,c,a,b in rows if c==city and type(t) is int
                   and t % PERIOD == 0 and end-WEEK <= t < end}
        ref_city = stats(a for a,b in samples.values())
        alt_city = stats(b for a,b in samples.values())
        cities[city] = dict(reference=ref_city, candidate=alt_city)
        if ref_city["count"] >= 336 and any(alt_city[k] > ref_city[k]+5 for k in ("medianMs","p95Ms")):
            reasons.append(city + "_LOCAL_REGRESSION")
    if not gains:
        reasons.append("NO_QUALIFIED_GAIN")
    return dict(reference=base, candidate=candidate, gains=gains, reasons=reasons,
                cities=cities, shortlist=not reasons, moveAuthorized=False)


def transition(previous, slot, degraded):
    """Hysteresis over distinct intervals. Gaps do not count as recovery."""
    if previous.get("at", -1) >= slot:
        return previous
    continuous = slot == previous.get("at", -1) + PERIOD
    bad = previous.get("bad", 0) if continuous else 0
    good = previous.get("good", 0) if continuous else 0
    bad = min(3, bad + 1) if degraded is True else 0
    good = min(2, good + 1) if degraded is False else 0
    active = bad == 3 or (bool(previous.get("active")) and good < 2)
    return dict(at=slot, bad=bad, good=good, active=active)
