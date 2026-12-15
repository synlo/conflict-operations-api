"""Outcome meaning is adapter-specific. Blocked is never a negative cause label."""
from .contracts import require

OUTCOMES = {
    "compatibility": {"PASS": "SUPPORTED", "FAIL": "FALSIFIED", "ERROR": "INCONCLUSIVE",
                      "UNRESOLVED": "INCONCLUSIVE", "BLOCKED": "INCONCLUSIVE"},
    "incident-target": {"FAIL": "TARGET_OBSERVED", "PASS": "TARGET_NOT_OBSERVED",
                        "UNRESOLVED": "INCONCLUSIVE", "BLOCKED": "INCONCLUSIVE",
                        "INTERRUPTED": "INCONCLUSIVE", "QUEUED": "NOT_ATTEMPTED"},
}


def normalize_outcome(adapter, outcome):
    require(adapter in OUTCOMES and outcome in OUTCOMES[adapter], "OUTCOME_ADAPTER_INVALID")
    return OUTCOMES[adapter][outcome]
