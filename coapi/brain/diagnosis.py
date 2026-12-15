"""Evidence-linked packets. No model is required to find relevant past decisions."""
from .adapters import normalize_outcome
from .contracts import advisory, digest, identifier, object_keys, require, stamp
from .retrieval import search
from .experiment_ranker import rank


def diagnose(store, request, registry=()):
    object_keys(request, ("requestId", "incidentId", "query", "identity", "asOf"), ("experiments", "excludeLineages"))
    identifier(request["requestId"]); identifier(request["incidentId"])
    found = search(store, {k: request[k] for k in ("query", "identity", "asOf", "excludeLineages") if k in request})
    statements, hypotheses, contradictions = [], [], []
    for hit in found["hits"]:
        for claim in hit["claims"]:
            row = dict(caseId=hit["caseId"], caseSha256=hit["caseSha256"], claimId=claim["id"],
                       statement=claim["statement"], supports=claim["supports"], contradicts=claim["contradicts"],
                       verification="VERIFIED_AT_RECORDED_SCOPE" if claim["id"] in hit["verifiedClaimIds"] else "UNVERIFIED",
                       applicability=hit["applicability"])
            statements.append(row)
            if claim["contradicts"]: contradictions.append(row)
        for hypothesis in hit["hypotheses"]:
            hypotheses.append(dict(caseId=hit["caseId"], **hypothesis,
                semanticOutcome=normalize_outcome(hypothesis["adapter"], hypothesis["outcome"]),
                applicability=hit["applicability"], probability=None, confidenceType="HISTORICAL_OBSERVATION"))
    advice = None
    if "experiments" in request:
        require(isinstance(request["experiments"], dict), "EXPERIMENT_REQUEST_OBJECT")
        require(request["experiments"].get("contextFingerprint") == digest(request["identity"]),
                "DIAGNOSIS_EXPERIMENT_CONTEXT_MISMATCH")
        advice = rank(request["experiments"], registry)
    # Past resolutions are returned as evidence, never converted into a current root cause.
    disposition = advice["disposition"] if advice else "NEEDS_EVIDENCE"
    exact = [h for h in found["hits"] if h["exactSignature"] and h["applicability"]["status"] == "EXACT"]
    if exact and any(h["verifiedClaimIds"] for h in exact) and not contradictions and not advice:
        disposition = "ANSWER_FROM_EVIDENCE"
    return advisory("coapi.brain-diagnosis/v1", requestId=request["requestId"], incidentId=request["incidentId"],
                    asOf=stamp(request["asOf"]), contextFingerprint=digest(request["identity"]),
                    policyVersion="deterministic-memory/v1", modelVersion=None,
                    relevantCases=found["hits"], claims=statements, hypotheses=hypotheses,
                    contradictions=contradictions, experimentAdvice=advice, disposition=disposition,
                    currentRootCauseVerified=False,
                    limitations=["Historical verification does not establish the current root cause.",
                                 "Missing or incompatible identity cannot grant proof reuse."])
