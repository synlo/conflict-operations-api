"""Summarize a single file generation. Only typed events and opaque resource keys leave the reader."""
import hashlib
import re
from collections import Counter

ROW = re.compile(r"^\s*(?:\d\d:\d\d:\d\d\.\d+\s+)?([A-Z_]+)\s*(?:\(([A-Z])\))?:\s*(.*)")
ASSET = re.compile(r'(Wrong GUID/name for resource|GetResourceObject|Failed to open)\s+@"\{([0-9a-fA-F]{16})\}([^"]+)"')
LIMIT = 64 * 1024
MAX_KEYS = 4096


class Window:
    """Call once per session and log generation. A short read never implies zero faults."""
    def __init__(self):
        self.phase = "startup"
        self.previous = None
        self.events = Counter()
        self.counts = Counter()
        self.gaps = 0
        self.pending = b""
        self.skip = False
        self.digest = hashlib.sha256()
        self.size = 0

    def feed(self, chunk):
        self.digest.update(chunk)
        self.size += len(chunk)
        lines = (self.pending + chunk).split(b"\n")
        self.pending = lines.pop()
        for raw in lines:
            if not self.skip:
                if len(raw) > LIMIT:
                    self.gaps += 1
                    self.previous = None
                else:
                    yield self.line(raw.rstrip(b"\r").decode("utf8", "replace"))
            self.skip = False
        if self.skip or len(self.pending) > LIMIT:
            self.gaps += int(not self.skip)
            self.previous = None
            self.pending = b""
            self.skip = True

    def event(self, label, asset=None):
        family = hashlib.sha256((label + "|" + (asset or "")).encode()).hexdigest()
        index = self.phase, label, family
        self.counts[(self.phase, label)] += 1
        if len(self.events) < MAX_KEYS or index in self.events:
            self.events[index] += 1
        else:
            self.gaps += 1

    def line(self, text):
        previous, self.previous = self.previous, None
        row = ROW.match(text)
        if not row:
            return text
        channel, severity, body = row.groups()
        if channel in ("CHAT", "VON"):
            return ""
        if channel in ("SCRIPT", "DEFAULT") and re.search(r"\bCOAPI_RUNTIME_FINAL_STATE_GATE phase=GAME_READY\b", body):
            self.phase = "gameplay"
        # Severity is independent of the subsystem. A resource failure can
        # carry both a resource signature and a fatal marker.
        if severity == "F" or "Unhandled exception" in body:
            self.event("fatalMarker")
        elif "Virtual Machine Exception" in body or "VM Exception" in body:
            self.event("vmMarker")
        if channel == "RESOURCES":
            match = ASSET.match(body)
            if match:
                op, guid, path = match.groups()
                path = guid.upper() + "/" + path.replace("\\", "/").casefold()
                if op == "GetResourceObject":
                    self.previous = path
                elif op == "Wrong GUID/name for resource":
                    self.event("wrongGuidName", path)
                else:
                    self.event("failedOpen", path)
            elif body.strip() == "Failed to open":
                self.event("failedOpen" if previous else "unattributedOpen", previous)
        elif channel == "RPL" and severity == "E" and re.search(r"through unregist(?:er|r)ed item", body):
            if "SCR_ArsenalComponent" in body and "RPC_OnArsenalUpdated" in body:
                self.event("arsenalRpc")
            elif "ScriptedRadioComponent" in body:
                self.event("radioRpc")
            else:
                self.event("otherRpc")
        elif channel == "WORLD" and "Unknown keyword/data 'm_bShowDebugShape'" in body:
            self.event("debugShape")
        elif channel == "SCRIPT" and severity == "E" and not any(
                marker in body for marker in ("Virtual Machine Exception", "VM Exception", "Unhandled exception")):
            self.event("scriptError")
        return text

    def report(self, expected, stable=True):
        return dict(
            bytes=self.size, expected=expected, sample=self.digest.hexdigest(),
            complete=bool(self.size and stable and self.size == expected and not self.gaps
                          and not self.skip and not self.pending),
            ready=self.phase == "gameplay", gaps=self.gaps, partial=bool(self.pending or self.skip),
            phases={phase: {k:n for (p,k),n in self.counts.items() if p == phase}
                    for phase in ("startup", "gameplay")},
            signatures=[dict(phase=p, event=k, family=f, count=n)
                        for (p,k,f),n in sorted(self.events.items())],
            diagnosticOnly=True,
        )


def compare(current, prior):
    """Same signature in a different boot is a recurrence, not a duplicate observation."""
    old = {(s["phase"], s["family"]):s["count"] for s in prior["signatures"]}
    result = []
    for row in current["signatures"]:
        previous = old.get((row["phase"], row["family"]))
        comparable = prior["complete"] and (row["phase"] == "startup" or prior["ready"])
        status = "observed-before" if previous else ("new-in-sample" if comparable else "unknown")
        result.append(dict(row, previous=previous, comparison=status))
    return result
