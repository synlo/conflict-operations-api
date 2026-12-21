"""Summarize anonymous frame counters by release, format and nominal window."""
from collections import defaultdict


ENDPOINTS = {1: (5, 10, 15, 30), 2: (2, 5, 10, 15, 20, 30, 45, 60)}


def summarize(samples):
    """Use already deduplicated counts. Each record represents one window."""
    counts = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for release, phase, protocol, end, frames, slow, severe, peak in samples:
        if not all(type(n) is int for n in (protocol, end, frames, slow, severe, peak)):
            raise ValueError("Expected integer frame counters")
        ends = ENDPOINTS.get(protocol, ())
        if not release or phase not in ("gm", "spawn") or end not in ends:
            raise ValueError("Missing release or unsupported window")
        if not (frames > 0 and 0 <= severe <= slow <= frames and peak >= 0):
            raise ValueError("Inconsistent timing counters")
        start = (0, *ends)[ends.index(end)]
        row = counts[release, phase, protocol, start, end]
        row[0] += 1
        row[1] += frames
        row[2] += slow
        row[3] += severe
        row[4] = max(row[4], peak)
        row[5] += peak >= 250
    return {key: dict(reports=n, frames=f, slow_percent=100*s/f,
                      severe_percent=100*v/f, worst_ms=w, hitch_reports=h)
            for key, (n, f, s, v, w, h) in counts.items()}


if __name__ == "__main__":
    sample = [("A", "gm", 1, 5, 100, 50, 0, 65),
              ("B", "gm", 2, 5, 300, 0, 0, 19)]
    for (build, kind, version, start, end), stats in summarize(sample).items():
        print(f"{build} {kind} v{version} {start}-{end}s  {stats['slow_percent']:.1f}% slow")
