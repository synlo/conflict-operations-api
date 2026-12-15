"""Stable, explicit diagnostic features; no report-summary or final-answer features."""
import re
from .contracts import digest, identity, object_keys, stamp, text


def decision_features(snapshot):
    object_keys(snapshot, ("query", "identity", "asOf", "subsystem", "observedCodes"))
    text(snapshot["query"]); identity(snapshot["identity"]); stamp(snapshot["asOf"])
    text(snapshot["subsystem"], 128)
    from .contracts import bounded_list
    for code in bounded_list(snapshot["observedCodes"], 64): text(code, 256)
    tokens = re.findall(r"[\w:.-]+", snapshot["query"].casefold())[:512]
    return {"featureVersion": "symptom-only/v1", "text": " ".join(tokens),
            "subsystem": snapshot["subsystem"], "codes": sorted(set(snapshot["observedCodes"])),
            "knownIdentityFields": sum(bool(x) for x in snapshot["identity"].values()),
            "snapshotSha256": digest(snapshot)}


def prioritize_tests(mandatory, optional, scores):
    """Scores reorder optional tests only; required coverage is always preserved."""
    from .contracts import advisory, identifier, finite, require
    require(isinstance(mandatory, list) and isinstance(optional, list) and isinstance(scores, dict), "TEST_INPUT")
    require(len(mandatory) + len(optional) <= 2048, "TEST_BOUND")
    for name in mandatory + optional: identifier(name)
    for name, value in scores.items(): identifier(name); finite(value)
    required = list(dict.fromkeys(mandatory))
    candidates = sorted(set(optional) - set(required), key=lambda name: (-scores.get(name, 0), name))
    return advisory("coapi.brain-test-priority/v1", mandatory=required, optional=candidates,
                    coverageRemoved=False)
