"""Private offline windows with relative microsecond clocks, also usable with synthetic data."""
import math
from statistics import median

FIELDS = ("fps", "frameMinMs", "frameAvgMs", "frameMaxMs", "players", "aiChar", "activeVehicles",
          "frameMs", "gpuMs", "simulationMs", "renderMs", "workingSetMiB", "queueDepth",
          "inventoryTransactions", "vehiclesSpawned", "disconnects", "connections", "editorMs")
EVENTS = {"gm-open", "gm-close", "deploy", "reconnect", "timeout", "vm-exception", "bad-resource",
          "inventory", "vehicle-spawn", "queue-delay", "ai-admission", "clock-gap", "timeout-cluster"}
BANDS = ((60, 30), (45, 15), (30, 10))


def profile(rows, *, cadence=10, before=120, after=30):
    if not (0 < cadence <= 10 and 0 < before <= 120 and 0 <= after <= 30):
        raise ValueError("bounds")
    if not rows or len(rows) > 8192:
        raise ValueError("bounded non-empty recording required")
    if len({r["session"] for r in rows}) != 1 or not rows[0]["session"]:
        raise ValueError("one clock domain per recording")
    events, windows, starts, active, timeouts = [], [], {}, set(), []
    last_fps = prev = None
    origin = rows[0]["second"]
    for row in rows:
        t = row["second"]
        if type(t) not in (int, float) or not math.isfinite(t) or (prev is not None and t < prev):
            raise ValueError("invalid clock")
        prev = t
        ts = round((t-origin)*1_000_000)
        triggers = []
        counters = {k: row[k] for k in FIELDS if row.get(k) is not None}
        for i, k in enumerate(FIELDS, 1):
            if k not in counters:
                continue
            val = counters[k]
            if type(val) not in (int, float) or not math.isfinite(val) or val < 0:
                raise ValueError("invalid metric")
            events.append(dict(ph="C", pid=1, tid=i, name=k, ts=ts, args={"value": val}))
        if "fps" in counters:
            if last_fps is not None and t-last_fps > cadence*1.5:
                starts.clear()
                active.clear()
                timeouts.clear()
                events.append(dict(ph="i", pid=1, tid=0, s="t", ts=ts, name="clock-gap", args={}))
            last_fps = t
            for level, duration in BANDS:
                if counters["fps"] >= level:
                    starts.pop(level, None)
                    active.discard(level)
                elif t-starts.setdefault(level, t) >= duration and level not in active:
                    triggers.append("below-"+str(level))
                    active.add(level)
        if counters.get("frameMs", 0) >= 250 or counters.get("frameMaxMs", 0) >= 250:
            triggers.append("frame-stall")
        event = row.get("event")
        if event in EVENTS:
            events.append(dict(ph="i", pid=1, tid=0, s="t", ts=ts, name=event, args={}))
            if event == "timeout":
                timeouts = [x for x in timeouts if t-x <= 10] + [t]
                if len(timeouts) == 3:
                    triggers.append("timeout-cluster")
            if event in {"bad-resource", "vm-exception", "timeout-cluster", "queue-delay"}:
                triggers.append(event)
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
        w["critical"] = bool(set(w["reasons"]) & {"below-30", "vm-exception", "bad-resource"})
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
