"""Atomic, idempotent, bounded bundle import. Claimed verification is not trust."""
from .contracts import (MAX_REQUEST, bounded_list, canonical, digest, identifier, identity, object_keys,
                        require, sha, stamp, text)
from .provenance import evidence, references
from .adapters import normalize_outcome


def validate_case(case, artifacts):
    object_keys(case, ("id", "lineageId", "signature", "summary", "recordedAt", "identity",
                       "originalStatus", "claims", "hypotheses", "experiments"))
    identifier(case["id"]); identifier(case["lineageId"])
    text(case["signature"]); text(case["summary"], 16384); text(case["originalStatus"], 128)
    stamp(case["recordedAt"]); identity(case["identity"])
    bounded_list(case["claims"], 32)
    seen = set()
    for claim in case["claims"]:
        object_keys(claim, ("id", "statement", "status", "supports", "contradicts"), ("reviewSha256",))
        identifier(claim["id"]); require(claim["id"] not in seen, "DUPLICATE_CLAIM"); seen.add(claim["id"])
        text(claim["statement"])
        require(claim["status"] in ("OBSERVED", "SUPPORTED", "VERIFIED_AT_SCOPE", "FALSIFIED", "INCONCLUSIVE"), "CLAIM_STATUS")
        references(claim["supports"], artifacts); references(claim["contradicts"], artifacts)
        if claim.get("reviewSha256"): sha(claim["reviewSha256"])
    bounded_list(case["hypotheses"], 16)
    for hypothesis in case["hypotheses"]:
        object_keys(hypothesis, ("id", "statement", "adapter", "outcome", "evidence"))
        identifier(hypothesis["id"]); text(hypothesis["statement"])
        normalize_outcome(hypothesis["adapter"], hypothesis["outcome"])
        references(hypothesis["evidence"], artifacts)
    bounded_list(case["experiments"], 64)
    seen = set()
    for trial in case["experiments"]:
        object_keys(trial, ("attemptId", "fingerprint", "adapter", "outcome", "evidence", "elapsedSeconds"))
        identifier(trial["attemptId"]); sha(trial["fingerprint"])
        require(trial["attemptId"] not in seen, "DUPLICATE_ATTEMPT"); seen.add(trial["attemptId"])
        normalize_outcome(trial["adapter"], trial["outcome"]); references(trial["evidence"], artifacts)
        from .contracts import finite
        if trial["elapsedSeconds"] is not None: finite(trial["elapsedSeconds"])


def import_bundle(store, bundle):
    object_keys(bundle, ("schema", "mode", "producer", "sourceCommit", "exportedAt", "evidence", "cases"))
    require(bundle["schema"] == "coapi.brain-bundle/v1" and bundle["mode"] == store.mode, "BUNDLE_IDENTITY")
    require(len(canonical(bundle).encode("utf-8")) <= MAX_REQUEST, "BUNDLE_BOUND")
    text(bundle["producer"], 128)
    import re
    require(isinstance(bundle["sourceCommit"], str) and re.fullmatch("[a-f0-9]{40}", bundle["sourceCommit"]), "SOURCE_COMMIT")
    exported = stamp(bundle["exportedAt"])
    bounded_list(bundle["evidence"], 64); bounded_list(bundle["cases"], 32, 1)
    key = digest(bundle)
    if store.db.execute("SELECT 1 FROM bundles WHERE sha=?", (key,)).fetchone():
        return {"status": "REUSED", "bundleSha256": key, "casesImported": 0}
    artifacts = {}; incoming = {}; cases = set()
    for row in bundle["evidence"]:
        store.checkpoint()
        item = evidence(row)
        require(item["id"] not in incoming, "DUPLICATE_EVIDENCE")
        previous = store.artifact(item["id"])
        require(previous is None or item == previous, "EVIDENCE_IDENTITY_DRIFT")
        incoming[item["id"]] = item
    artifacts.update(incoming)
    for case in bundle["cases"]:
        store.checkpoint()
        # Resolve only referenced artifacts, never materialize the whole evidence database.
        require(isinstance(case, dict), "CASE_OBJECT_REQUIRED")
        reference_groups = []
        for claim in bounded_list(case.get("claims", []), 32):
            require(isinstance(claim, dict), "CLAIM_OBJECT_REQUIRED")
            reference_groups.extend([claim.get("supports", []), claim.get("contradicts", [])])
        for field, limit in (("hypotheses", 16), ("experiments", 64)):
            for item in bounded_list(case.get(field, []), limit):
                require(isinstance(item, dict), "OBSERVATION_OBJECT_REQUIRED")
                reference_groups.append(item.get("evidence", []))
        for group in reference_groups:
            for ref in bounded_list(group, 32):
                require(isinstance(ref, dict), "REFERENCE_OBJECT_REQUIRED")
                key_ref = ref.get("evidenceId")
                identifier(key_ref)
                if key_ref not in artifacts:
                    previous = store.artifact(key_ref)
                    if previous: artifacts[key_ref] = previous
        validate_case(case, artifacts)
        require(case["id"] not in cases, "DUPLICATE_CASE"); cases.add(case["id"])
        require(stamp(case["recordedAt"]) <= exported, "CASE_AFTER_EXPORT")
        old = store.db.execute("SELECT sha FROM case_versions WHERE case_id=? AND recorded_at=?",
                               (case["id"], stamp(case["recordedAt"]))).fetchone()
        require(old is None or old[0] == digest(case), "CASE_TIME_CONFLICT")
    added = 0
    with store.db:
        store.db.execute("INSERT INTO bundles VALUES(?,?,?,?)", (key, bundle["producer"], bundle["sourceCommit"], exported))
        for item in incoming.values():
            store.db.execute("INSERT OR IGNORE INTO evidence VALUES(?,?)", (item["id"], canonical(item)))
        for case in bundle["cases"]:
            store.checkpoint()
            result = store.db.execute("INSERT OR IGNORE INTO case_versions VALUES(?,?,?,?,?,?)",
                (digest(case), case["id"], case["lineageId"], stamp(case["recordedAt"]), key, canonical(case)))
            if result.rowcount:
                store.db.execute("INSERT INTO case_fts VALUES(?,?,?)", (digest(case), case["signature"], case["summary"]))
                added += 1
        store.checkpoint()  # Cancellation must be raised before commit, not after it.
    return {"status": "IMPORTED", "bundleSha256": key, "casesImported": added}
