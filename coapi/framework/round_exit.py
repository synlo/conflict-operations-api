"""Classify a single server console tail without retaining player/round identifiers.

Call once per immutable session. Never concatenate generations. A shutdown
marker tells us when teardown started, not why it stalled or who requested it.
"""
import re

STAMP = re.compile(rb"^(\d\d):(\d\d):(\d\d)\.(\d{3})\s+(.*)$")
MATCH = re.compile(rb"SCRIPT\s*:\s*\[COAPI_MATCH_(END|EXIT)\] match=([a-zA-Z0-9_-]{1,80})\b")
SHUTDOWN = re.compile(rb"SCRIPT\s*:\s*\[ConnectionManager\]\s*\*+ SYSTEM SHUTTING DOWN \*+$")
EXIT = re.compile(rb"NETWORK\s*:\s*Player disconnected:")
HANG = re.compile(rb"ENGINE\s*\(F\):\s*Application hangs \(force crash\) (\d{1,5}) s$")
DAY = 86400000


def classify_tail(raw):
    """Return bounded evidence counts. An absent marker is never a clean exit."""
    if not isinstance(raw, bytes) or len(raw) > 262144:
        raise ValueError("one console tail, at most 256 KiB")
    end = request = shutdown = fatal = duration = previous = None
    final_time = early = None
    after = seen = rollover = 0
    for line in raw.splitlines():
        row = STAMP.fullmatch(line)
        if not row:
            continue
        hours, minutes, seconds, ms = map(int, row.groups()[:4])
        if hours > 23 or minutes > 59 or seconds > 59:
            continue
        clock = ((hours * 60 + minutes) * 60 + seconds) * 1000 + ms
        if previous is not None and previous - clock > DAY // 2:
            rollover += DAY
        previous = clock
        t = clock + rollover
        body = row[5].rstrip()
        marker = MATCH.match(body)
        if marker and marker[1] == b"END":
            end = (marker[2], t)
            request = shutdown = early = None
            after = 0
        elif marker:
            request = t if end and end[0] == marker[2] and 0 <= t - end[1] <= 60000 else None
        elif SHUTDOWN.fullmatch(body):
            if shutdown is None:
                shutdown = t
                early = request if request is not None and 0 <= t - request <= 15000 else None
        elif EXIT.match(body):
            seen += 1
            if shutdown is not None and 0 <= t - shutdown <= 30000:
                after += 1
        elif HANG.fullmatch(body):
            duration = int(HANG.fullmatch(body)[1])
            fatal = t
            final_time = line[:12].decode("ascii")
            break

    state = "insufficient-evidence"
    lag = None
    if fatal is not None:
        state = "hang-without-matched-teardown"
        if shutdown is not None and abs((fatal - shutdown) - duration * 1000) <= 15000 and fatal >= shutdown:
            lag = fatal - shutdown
            state = "round-exit-hang" if early is not None else "shutdown-hang"
    elif shutdown is not None:
        state = "round-exit-observed" if early is not None else "shutdown-observed"
    return dict(state=state, fatalClock=final_time, hangSeconds=duration,
                shutdownToFatalMs=lag, tailDepartures=seen, shutdownDepartures=after,
                matchToExitMs=early - end[1] if early is not None else None)
