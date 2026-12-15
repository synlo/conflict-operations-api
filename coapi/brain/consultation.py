"""Shared advisory response binding, independent of local HTTP or SSH transport."""
import re

from .contracts import advisory, digest, object_keys, require, sha

SCHEMAS = {"status": "coapi.brain-status/v1", "cases/search": "coapi.brain-search/v1",
           "diagnoses": "coapi.brain-diagnosis/v1", "experiments/rank": "coapi.brain-experiments/v1",
           "regressions/prioritize": "coapi.brain-test-priority/v1", "evidence/read": "coapi.brain-evidence/v1",
           "performance/compare": "coapi.brain-performance/v1"}


def registry_digest(registry):
    return digest([dict(id=key, version=version) for key, version in sorted(set(registry))])


def expectation(value):
    object_keys(value, ("deploymentSha256", "dataMode", "registrySha256"))
    sha(value["deploymentSha256"]); sha(value["registrySha256"])
    require(value["dataMode"] in ("SYNTHETIC", "VERIFIED_EXPORT"), "CONSULTATION_MODE")
    return value


def binding(expected, operation, payload, nonce):
    expectation(expected)
    require(isinstance(nonce, str) and re.fullmatch("[a-f0-9]{32}", nonce), "CONSULTATION_NONCE")
    return dict(expected, operation=operation, requestSha256=digest(payload), nonce=nonce)


def validate_response(result, expected, operation, payload, nonce):
    require(operation in SCHEMAS, "ADVISORY_OPERATION_REQUIRED")
    require(isinstance(result, dict) and result.get("schema") == SCHEMAS[operation]
            and result.get("grantsAuthority") is False and result.get("releaseReady") is False, "ADVISORY_RESPONSE_INVALID")
    require(result.get("binding") == binding(expected, operation, payload, nonce), "CONSULTATION_BINDING_MISMATCH")
    if operation == "diagnoses":
        require(result.get("requestId") == payload.get("requestId") and result.get("incidentId") == payload.get("incidentId")
                and result.get("contextFingerprint") == digest(payload.get("identity")), "CONSULTATION_CONTEXT_MISMATCH")
    if operation == "experiments/rank":
        require(result.get("contextFingerprint") == payload.get("contextFingerprint"), "CONSULTATION_CONTEXT_MISMATCH")
    return result


def unavailable():
    return advisory("coapi.brain-unavailable/v1", disposition="USE_EXISTING_DETERMINISTIC_POLICY")
