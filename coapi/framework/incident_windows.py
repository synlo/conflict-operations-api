"""Private offline windows with relative microsecond clocks, also usable with synthetic data."""
import math
from statistics import median

FIELDS = ("fps", "frameMinMs", "frameAvgMs", "frameMaxMs", "players", "aiChar", "activeVehicles",
          "frameMs", "gpuMs", "simulationMs", "renderMs", "workingSetMiB", "queueDepth",
          "inventoryTransactions", "vehiclesSpawned", "disconnects", "connections", "editorMs")
FAULTS = {"vm-exception", "bad-resource", "replication-layout", "script-compile", "unknown-class"}
EVENTS = FAULTS | {"gm-open", "gm-close", "deploy", "reconnect", "timeout", "vm-exception", "bad-resource",
          "inventory", "vehicle-spawn", "queue-delay", "ai-admission", "clock-gap", "timeout-cluster"}
BANDS = ((60, 30), (45, 15), (30, 10))


class Signals:
    """One constant-size trigger state per clock domain."""
    def __init__(self, cadence):
        self.cadence = cadence
        self.starts, self.active, self.timeouts = {}, set(), []
        self.last_fps = self.prev = None

    def step(self, row):
        t = row["second"]
        if type(t) not in (int, float) or not math.isfinite(t) or (self.prev is not None and t < self.prev):
            raise ValueError("invalid clock")
        counters = {k: row[k] for k in FIELDS if row.get(k) is not None}
        if any(type(v) not in (float, int) or not math.isfinite(v) or v < 0 for v in counters.values()):
            raise ValueError("invalid metric")
        self.prev = t
        reasons = []
        gap = False
        if "fps" in counters:
            if self.last_fps is not None and t-self.last_fps > self.cadence*1.5:
                self.starts.clear()
                self.active.clear()
                self.timeouts.clear()
                gap = True
            self.last_fps = t
            for level, duration in BANDS:
                if counters["fps"] >= level:
                    self.starts.pop(level, None)
                    self.active.discard(level)
                elif t-self.starts.setdefault(level, t) >= duration and level not in self.active:
                    reasons.append("below-"+str(level))
                    self.active.add(level)
        if max(counters.get("frameMs", 0), counters.get("frameMaxMs", 0)) >= 250:
            reasons.append("frame-stall")
        event = row.get("event")
        if event == "timeout":
            self.timeouts = [x for x in self.timeouts if t-x <= 10][-2:] + [t]
            if len(self.timeouts) == 3:
                reasons.append("timeout-cluster")
        if event in FAULTS or event in {"timeout-cluster", "queue-delay"}:
            reasons.append(event)
        return counters, event if event in EVENTS else None, gap, reasons


def captures(stream, *, cadence=1, before=60, after=30, limit=8192):
    """Yield bounded incident recordings. No files or raw rows retained for healthy periods."""
    from collections import deque
    if not (0 < cadence <= 10 and 0 < before <= 120 and 0 <= after <= 30 and 2 <= limit <= 8192):
        raise ValueError("bounds")
    signals, ring = Signals(cadence), deque(maxlen=limit)
    session, trigger, end, dropped = None, None, None, None

    def export():
        trace = profile(list(ring), cadence=cadence, before=before, after=after)
        trace["metadata"].update(triggerReasons=sorted(trigger),
                                 sampleLimitReached=dropped is not None and dropped >= end-after-before,
                                 incompleteRecovery=ring[-1]["second"] < end, authorizesRelease=False)
        return trace

    for row in stream:
        if not row.get("session") or (session is not None and session != row["session"]):
            raise ValueError("one clock domain per recording")
        session = row["session"]
        counters, event, gap, reasons = signals.step(row)
        t = row["second"]
        if end is not None and t > end:
            yield export()
            end = trigger = None
        if end is None:
            while ring and ring[0]["second"] < t-before:
                ring.popleft()
        if len(ring) == limit:
            dropped = ring[0]["second"]
        ring.append(dict(counters, session="owned", second=t, event=event))
        if reasons:
            if end is None:
                end, trigger = t+after, set()
            trigger.update(reasons)
        if end is not None and t >= end:
            yield export()
            end = trigger = None
    if end is not None:
        yield export()


def profile(rows, *, cadence=10, before=120, after=30):
    if not (0 < cadence <= 10 and 0 < before <= 120 and 0 <= after <= 30):
        raise ValueError("bounds")
    if not rows or len(rows) > 8192:
        raise ValueError("bounded non-empty recording required")
    if len({r["session"] for r in rows}) != 1 or not rows[0]["session"]:
        raise ValueError("one clock domain per recording")
    events, windows = [], []
    signals = Signals(cadence)
    origin = rows[0]["second"]
    for row in rows:
        counters, event, gap, triggers = signals.step(row)
        ts = round((row["second"]-origin)*1_000_000)
        for i, k in enumerate(FIELDS, 1):
            if k in counters:
                events.append(dict(ph="C", pid=1, tid=i, name=k, ts=ts, args={"value": counters[k]}))
        for name in ("clock-gap" if gap else None, event):
            if name:
                events.append(dict(ph="i", pid=1, tid=0, s="t", ts=ts, name=name, args={}))
        if not triggers:
            continue
        if not windows or ts-before*1000000 > windows[-1]["end"]:
            windows.append(dict(start=max(0, ts-before*1000000), end=ts, reasons=[], first=ts))
        w = windows[-1]
        w["end"] = ts+after*1000000
        w["reasons"] = sorted(set(w["reasons"]+triggers))
    for w in windows:
        w["truncated"] = w["first"] < before*1000000 or w["end"] > ts
        w["end"] = min(w["end"], ts)
        part = [x for x in events if w["start"] <= x["ts"] <= w["end"]]
        w["worstMs"] = max((x["args"]["value"] for x in part
                            if x["name"] in {"frameMs", "frameMaxMs"}), default=None)
        w["gaps"] = sum(x["name"] == "clock-gap" for x in part)
        w["critical"] = bool(set(w["reasons"]) & (FAULTS | {"below-30"}))
    return dict(traceEvents=events, displayTimeUnit="ms", metadata=dict(windows=windows,
                clock="relative only", causeProved=False, rawPlayerDataIncluded=False))


def compare(control, observed):
    for key in ("engine", "order", "hardware", "settings", "scenario", "windows", "cache"):
        if not control.get(key) or control[key] != observed.get(key):
            return {"status": "unmatched", "reason": key}
    for key in ("players", "activeAI", "movingVehicles", "shots"):
        a, b = control.get(key), observed.get(key)
        if any(type(x) not in (float, int) or not math.isfinite(x) or x < 0 for x in (a, b)) or abs(b-a) > a*0.10:
            return {"status": "unmatched", "reason": key}
    def stats(row):
        frames = sorted(row["framesMs"])
        if not frames or any(type(x) not in (float, int) or not math.isfinite(x) or x <= 0 for x in frames):
            raise ValueError("frames required")
        return dict(medianMs=median(frames), medianFPS=median(1000/x for x in frames),
                    p95Ms=frames[math.ceil(len(frames)*0.95)-1], p99Ms=frames[math.ceil(len(frames)*0.99)-1],
                    low10FPS=1000/frames[math.ceil(len(frames)*0.90)-1],
                    severe=sum(x>=250 for x in frames), recoveryMs=row.get("recoveryMs"))
    a, b = stats(control), stats(observed)
    return dict(status="matched", control=a, observed=b,
                withinBudget=b["medianMs"] <= a["medianMs"]*1.01, productionCapacity=False)
