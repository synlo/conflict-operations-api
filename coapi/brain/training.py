"""Operator-invoked VPS-only training. No imports/downloads/training at startup."""
import sys

from .contracts import advisory, digest, object_keys, require, sha, stamp, text
from .evaluation import readiness
from .features import decision_features


def prepare_dataset(store, labels, *, expected_sha, cutoff):
    """A reviewed label manifest must bind each decision snapshot and verified case.

    The operator reviews classification labels; the model cannot create this
    manifest. Later conclusions are targets, never automatically input features.
    """
    require(store.mode == "VERIFIED_EXPORT" and sys.platform == "linux", "TRAINING_VPS_ONLY")
    sha(expected_sha); require(digest(labels) == expected_sha, "LABEL_MANIFEST_CHANGED")
    object_keys(labels, ("schema", "examples"))
    require(labels["schema"] == "coapi.brain-labels/v1", "LABEL_SCHEMA")
    from .contracts import bounded_list
    bounded_list(labels["examples"], 100000)
    known = dict(store.cases(cutoff)); rows = []; seen = set()
    for item in labels["examples"]:
        object_keys(item, ("caseSha256", "claimId", "label", "snapshot", "labelAvailableAt"))
        sha(item["caseSha256"]); text(item["label"], 128)
        case = known.get(item["caseSha256"]); require(case is not None, "LABEL_CASE_MISSING")
        features = decision_features(item["snapshot"])
        stamp(item["labelAvailableAt"])
        require(stamp(case["recordedAt"]) <= stamp(item["labelAvailableAt"]), "LABEL_CASE_NOT_AVAILABLE")
        require(item["claimId"] in store.verified_claims(item["caseSha256"], case, cutoff)
                and item["claimId"] in store.verified_claims(item["caseSha256"], case, item["labelAvailableAt"]), "LABEL_UNVERIFIED")
        require(case["lineageId"] not in seen, "DUPLICATE_TRAINING_LINEAGE"); seen.add(case["lineageId"])
        require(stamp(item["snapshot"]["asOf"]) <= stamp(item["labelAvailableAt"]) <= stamp(cutoff), "LABEL_TIME")
        rows.append(dict(lineageId=case["lineageId"], label=item["label"],
                         features=features, caseSha256=item["caseSha256"],
                         decisionAt=item["snapshot"]["asOf"], labelAvailableAt=item["labelAvailableAt"]))
    gate = readiness([(r["lineageId"], r["label"]) for r in rows])
    return {"schema": "coapi.brain-dataset/v1", "manifestSha256": expected_sha, "cutoff": cutoff,
            "examples": rows, "readiness": gate}
