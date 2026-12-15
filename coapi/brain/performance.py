"""Reuse existing workload comparison; Brain never establishes receipt authority."""
from ..workbench import worker_campaign
from .contracts import advisory, bounded_list, object_keys, require, sha


def compare_performance(request):
    object_keys(request, ("runs",), ("calibrations",))
    runs = bounded_list(request["runs"], 4, 4)
    for run in runs:
        require(isinstance(run, dict), "PERFORMANCE_RUN_OBJECT")
        sha(run.get("receiptSha256"))
        require(isinstance(run.get("inputs"), dict) and isinstance(run.get("workload", {}), dict), "PERFORMANCE_INPUT_OBJECT")
        bounded_list(run.get("frameAverageMs", []), 10000)
    result = worker_campaign.compare(runs, request.get("calibrations"))
    return advisory("coapi.brain-performance/v1", comparison=result,
                    receiptHashes=[r["receiptSha256"] for r in runs], receiptsValidated=False,
                    interpretation="Consistency check of supplied assessments; canonical receipt verification remains required.")
