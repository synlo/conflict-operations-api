"""Deterministic qualification planning. No native execution or release authority."""
from collections import defaultdict
from hashlib import sha256
import json
import re
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS qa_link (
  snapshot TEXT, dependency TEXT, consumer TEXT,
  PRIMARY KEY(snapshot,dependency,consumer));
CREATE TABLE IF NOT EXISTS qa_observation (
  seq INTEGER PRIMARY KEY, case_id TEXT NOT NULL, inputs TEXT NOT NULL,
  status TEXT NOT NULL, evidence TEXT NOT NULL, supersedes INTEGER REFERENCES qa_observation(seq),
  UNIQUE(case_id,inputs,status,evidence));
CREATE INDEX IF NOT EXISTS qa_lookup ON qa_observation(case_id,inputs,seq);
"""
DIMENSIONS = ("engine", "providers", "source", "harness", "evaluator", "configuration", "platform")
HEX = re.compile("[0-9a-f]{64}")


def identity(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def fingerprint(data):
    if any(not isinstance(data.get(k), str) or not data[k].strip() for k in DIMENSIONS):
        raise ValueError("unbound execution input")
    return identity(data)


def record(db, case, inputs, status, evidence, supersedes=None):
    if status not in {"pass", "fail", "incomplete", "blocked"} or not HEX.fullmatch(evidence):
        raise ValueError("invalid observation")
    key = fingerprint(inputs)
    prior = db.execute("SELECT seq,status,evidence FROM qa_observation WHERE case_id=? AND inputs=? "
                       "ORDER BY seq DESC LIMIT 1", (case, key)).fetchone()
    if prior and prior[1:] == (status, evidence):
        return prior[0]
    if supersedes is not None:
        replaced = db.execute("SELECT case_id FROM qa_observation WHERE seq=?", (supersedes,)).fetchone()
        if not replaced or replaced[0] != case:
            raise ValueError("wrong supersession")
    if status == "pass" and prior and prior[1] != "pass" and supersedes != prior[0]:
        raise ValueError("unresolved matching failure")
    return db.execute("INSERT INTO qa_observation(case_id,inputs,status,evidence,supersedes) "
                      "VALUES(?,?,?,?,?)", (case, key, status, evidence, supersedes)).lastrowid


def install_graph(db, edges):
    edges = sorted(set(map(tuple, edges)))
    if any(len(e) != 2 or not all(isinstance(x, str) and x for x in e) for e in edges):
        raise ValueError("bad graph edge")
    snap = identity(edges)
    db.executemany("INSERT OR IGNORE INTO qa_link VALUES(?,?,?)", [(snap, *e) for e in edges])
    return snap


def plan(db, snap, changes, cases, artifacts):
    """Artifacts map receipt digests to independently recomputed digests."""
    edges = db.execute("SELECT dependency,consumer FROM qa_link WHERE snapshot=? ORDER BY 1,2",
                       (snap,)).fetchall()
    if identity([tuple(x) for x in edges]) != snap:
        raise ValueError("changed graph")
    changes = sorted(set(changes))
    consumers = defaultdict(list)
    for a, b in edges:
        consumers[a].append(b)
    unresolved = set()
    causes = defaultdict(list)
    for change in changes:
        queue, visited, reached = [change], set(), False
        while queue:
            node = queue.pop()
            if node in visited:
                continue
            visited.add(node)
            if node in cases:
                causes[node].append(change)
                reached = True
            elif not consumers[node]:
                unresolved.add(change)
            queue.extend(consumers[node])
        if not reached:
            unresolved.add(change)
    rows = []
    for name, spec in sorted(cases.items(), key=lambda row: (row[1]["seconds"], row[0])):
        key = fingerprint(spec["inputs"])
        last = db.execute("SELECT status,evidence FROM qa_observation WHERE case_id=? AND inputs=? "
                          "ORDER BY seq DESC LIMIT 1", (name, key)).fetchone()
        if unresolved:
            reason = "unknown impact"
        elif causes[name]:
            reason = "changed dependency"
        elif not last:
            reason = "missing or different inputs"
        elif last[0] != "pass":
            reason = "last observation " + last[0]
        elif artifacts.get(last[1]) != last[1]:
            reason = "missing or changed artifact"
        else:
            reason = "verified identical evidence"
        rows.append(dict(case=name, why=reason, via=causes[name], seconds=spec["seconds"],
                         reuse=reason == "verified identical evidence", inputs=key,
                         previous=last[1] if last else None))
    pending = [r for r in rows if not r["reuse"]]
    return dict(snapshot=snap, changes=changes, unknown=sorted(unresolved), checks=rows,
                next=pending[0]["case"] if pending else None, seconds=sum(r["seconds"] for r in pending),
                authorizesRelease=False)


def memory_plan(edges, changes, cases, observations=(), artifacts=None):
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(SCHEMA)
        snap = install_graph(db, edges)
        for observation in observations:
            record(db, **observation)
        return plan(db, snap, changes, cases, artifacts or {})
    finally:
        db.close()


def admit(free_mib, required_mib, memory_ok, native_busy, reserve=5376):
    if type(free_mib) is not int or type(required_mib) is not int or required_mib < 0 or reserve < 5376:
        raise ValueError("invalid space estimate")
    if native_busy:
        return "busy"
    if memory_ok is not True:
        return "memory"
    return "ready" if free_mib >= reserve + required_mib else "disk"


def inspect_catalogs(layers, resources):
    """Inspect every source layer, even when a later patch shadows an invalid GUID."""
    issues, seen = [], set()
    for owner, text in layers:
        for match in re.finditer(r'(?m)^\s*m_sEntityPrefab\s+"([^"]*)"', text):
            ref = match[1]
            if not ref:
                continue
            parts = re.fullmatch(r"\{([A-Fa-f0-9]{16})\}(.+)", ref)
            if not parts:
                status = "malformed"
            else:
                key = parts[1].upper()
                paths = resources.get(key, set())
                if not paths:
                    status = "missing"
                elif parts[2].casefold() not in {p.casefold() for p in paths}:
                    status = "mismatch"
                elif len({p.casefold() for p in paths}) > 1:
                    status = "ambiguous"
                else:
                    status = "resolved"
            if (owner, ref) not in seen:
                issues.append(dict(layer=owner, ref=ref, status=status))
                seen.add((owner, ref))
    return issues
