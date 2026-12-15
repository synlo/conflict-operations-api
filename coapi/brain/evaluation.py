"""Group-preserving chronological splits and honest paired outcome metrics."""
from collections import Counter
from .contracts import advisory, bounded_list, finite, identifier, object_keys, require, stamp


def temporal_split(rows, train_before, test_from):
    train_before, test_from = stamp(train_before), stamp(test_from)
    require(train_before < test_from, "SPLIT_BOUNDARIES")
    bounded_list(rows, 100000)
    groups = {}; ids = set()
    for row in rows:
        object_keys(row, ("id", "lineageId", "decisionAt", "labelAvailableAt", "featureCutoff"))
        identifier(row["id"]); identifier(row["lineageId"])
        require(row["id"] not in ids, "DUPLICATE_EXAMPLE"); ids.add(row["id"])
        decision = stamp(row["decisionAt"]); label = stamp(row["labelAvailableAt"])
        require(stamp(row["featureCutoff"]) <= decision <= label, "TEMPORAL_LEAKAGE")
        groups.setdefault(row["lineageId"], []).append((row, decision, label))
    result = {"train": [], "validation": [], "test": [], "quarantine": []}
    for group in groups.values():
        decisions = [r[1] for r in group]; labels = [r[2] for r in group]
        if max(labels) < train_before: target = "train"
        elif min(decisions) >= test_from: target = "test"
        elif min(decisions) >= train_before and max(labels) < test_from: target = "validation"
        else: target = "quarantine"
        result[target].extend(r[0]["id"] for r in group)
    return advisory("coapi.brain-split/v1", **{k: sorted(v) for k, v in result.items()})


def readiness(labels):
    counts = Counter(label for _, label in labels)
    unique = len({lineage for lineage, _ in labels})
    require(len(labels) == unique, "DUPLICATE_TRAINING_LINEAGE")
    reasons = []
    if unique < 100: reasons.append("FEWER_THAN_100_INDEPENDENT_CASES")
    if len(counts) < 2: reasons.append("FEWER_THAN_TWO_CLASSES")
    if any(n < 20 for n in counts.values()): reasons.append("CLASS_BELOW_20_CASES")
    return advisory("coapi.brain-training-readiness/v1", eligible=not reasons, reasons=reasons,
                    independentCases=unique, classCounts=dict(counts), promotionAllowed=False)


def compare(rows):
    bounded_list(rows, 100000)
    ids = set(); baseline = []; candidate = []; root_improvements = []; harms = []; unsupported = 0
    for row in rows:
        object_keys(row, ("lineageId", "baselineSeconds", "candidateSeconds", "baselineTop3", "candidateTop3",
                          "candidateUnsupportedClaims", "claims", "resolvedWithoutRegression", "outcomeObserved"))
        identifier(row["lineageId"]); require(row["lineageId"] not in ids, "DUPLICATE_EVAL_LINEAGE"); ids.add(row["lineageId"])
        for name in ("baselineTop3", "candidateTop3", "resolvedWithoutRegression", "outcomeObserved"):
            require(type(row[name]) is bool, "EVAL_BOOLEAN")
        for name in ("claims", "candidateUnsupportedClaims"):
            require(type(row[name]) is int and row[name] >= 0, "EVAL_COUNT")
        require(row["candidateUnsupportedClaims"] <= row["claims"], "EVAL_CLAIM_COUNT")
        unsupported += row["candidateUnsupportedClaims"]
        root_improvements.append(int(row["candidateTop3"]) - int(row["baselineTop3"]))
        if not row["resolvedWithoutRegression"]: harms.append(row["lineageId"])
        if row["outcomeObserved"]:
            baseline.append(finite(row["baselineSeconds"], minimum=0.001))
            candidate.append(finite(row["candidateSeconds"]))
    import statistics
    savings = [1 - b / a for a, b in zip(baseline, candidate)]
    total_claims = sum(r["claims"] for r in rows)
    improvement = sum(root_improvements) / len(rows) if rows else None
    saving = statistics.median(savings) if savings else None
    return advisory("coapi.brain-evaluation/v1", independentCases=len(rows), observedCostPairs=len(savings),
                    top3AbsoluteImprovement=improvement, medianCostReduction=saving,
                    unsupportedClaimRate=unsupported / total_claims if total_claims else None,
                    harmfulCases=harms, pilot=len(rows) < 30,
                    promotionAllowed=False,
                    limitations=["Unobserved counterfactual experiment outcomes are excluded from cost metrics.",
                                 "This summary is not a promotion authorization or a confidence interval."])


def retrieval_metrics(rows, *, k=5):
    """Curated relevance judgments, grouped by incident lineage; no self-grading."""
    require(type(k) is int and 1 <= k <= 20, "RETRIEVAL_K")
    bounded_list(rows, 100000)
    recalls = []; reciprocal = []; seen = set()
    for row in rows:
        object_keys(row, ("lineageId", "relevantCaseIds", "retrievedCaseIds"))
        identifier(row["lineageId"])
        require(row["lineageId"] not in seen, "DUPLICATE_EVAL_LINEAGE"); seen.add(row["lineageId"])
        for field in ("relevantCaseIds", "retrievedCaseIds"):
            for item in bounded_list(row[field], 100): identifier(item)
            require(len(set(row[field])) == len(row[field]), "DUPLICATE_RETRIEVAL_ID")
        relevant = set(row["relevantCaseIds"])
        if not relevant: continue  # No judged positive: recall is undefined.
        found = row["retrievedCaseIds"][:k]
        recalls.append(len(relevant.intersection(found)) / len(relevant))
        reciprocal.append(next((1 / i for i, key in enumerate(found, 1) if key in relevant), 0))
    return advisory("coapi.brain-retrieval-evaluation/v1", k=k, judgedPositiveCases=len(recalls),
                    recallAtK=sum(recalls) / len(recalls) if recalls else None,
                    meanReciprocalRankAtK=sum(reciprocal) / len(reciprocal) if reciprocal else None,
                    promotionAllowed=False)
