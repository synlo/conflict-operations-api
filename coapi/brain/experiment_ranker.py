"""Versioned shadow policy over COAPI's existing deterministic chooser."""
import math
from collections import Counter

from ..framework.diagnostic_costs import choose, VENUES
from .contracts import advisory, bounded_list, identifier, object_keys, require, sha


def rank(request, registry):
    object_keys(request, ("contextFingerprint", "hypotheses", "actions", "failures"))
    sha(request["contextFingerprint"])
    hypotheses = bounded_list(request["hypotheses"], 16, 2)
    for item in hypotheses: identifier(item)
    require(len(set(hypotheses)) == len(hypotheses), "DUPLICATE_HYPOTHESIS")
    actions = bounded_list(request["actions"], 32)
    failures = bounded_list(request["failures"], 128)
    for row in failures:
        object_keys(row, ("id", "inputIdentity")); identifier(row["id"]); sha(row["inputIdentity"])
    accepted, excluded = [], []
    for row in actions:
        object_keys(row, ("id", "venue", "inputIdentity", "prerequisitesProved", "predictions", "matchedElapsedSeconds", "templateId", "templateVersion"))
        identifier(row["id"]); sha(row["inputIdentity"]); identifier(row["templateId"]); identifier(row["templateVersion"])
        require(type(row["prerequisitesProved"]) is bool, "PREREQUISITE_TYPE")
        require(isinstance(row["predictions"], dict), "PREDICTIONS_OBJECT_REQUIRED")
        require(row["venue"] in VENUES, "EXPERIMENT_VENUE")
        if (row["templateId"], row["templateVersion"]) not in registry:
            excluded.append(dict(id=row["id"], reason="CAPABILITY_REQUIRED")); continue
        if row["inputIdentity"] != request["contextFingerprint"]:
            excluded.append(dict(id=row["id"], reason="INPUT_IDENTITY_MISMATCH")); continue
        accepted.append(row)
    require(len({row["id"] for row in actions}) == len(actions), "DUPLICATE_ACTION")
    baseline = choose(accepted, hypotheses, failures)
    source = {r["id"]: r for r in accepted}
    ranked = []
    for item in baseline["ranked"]:
        counts = Counter(item["predictions"].values())
        # Entropy of outcome partitions under an explicitly uniform heuristic.
        # No claim that a real experiment is noiseless or that priors are calibrated.
        gain = -sum((n / len(hypotheses)) * math.log2(n / len(hypotheses)) for n in counts.values())
        cost = item["elapsedMedianSeconds"]
        ranked.append(dict(item, templateId=source[item["id"]]["templateId"],
                           templateVersion=source[item["id"]]["templateVersion"],
                           heuristicPartitionBits=gain,
                           heuristicBitsPerSecond=None if cost is None else gain / max(1, cost),
                           confidenceType="HEURISTIC", calibratedProbability=None,
                           inconclusiveOutcome="UNMODELED_POSSIBLE", executionAllowed=False))
    ranked.sort(key=lambda r: (VENUES.index(r["venue"]), r["heuristicBitsPerSecond"] is None,
                               -(r["heuristicBitsPerSecond"] or 0), -r["heuristicPartitionBits"], r["id"]))
    return advisory("coapi.brain-experiments/v1", policy="venue-partition-cost/v1",
                    contextFingerprint=request["contextFingerprint"], baseline=baseline,
                    ranked=ranked, excluded=baseline["excluded"] + excluded,
                    nextAction=ranked[0]["id"] if ranked else None,
                    disposition="RECOMMEND_EXPERIMENT" if ranked else "NEEDS_EVIDENCE")
