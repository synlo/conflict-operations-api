"""Exact identity checks and parameterized FTS; similarity never grants proof reuse."""
import re
import sqlite3

from .contracts import advisory, bounded_list, identity, object_keys, require, stamp, text


def applicability(recorded, current):
    unknown = [k for k in current if not current[k] or not recorded.get(k)]
    changed = [k for k in current if current[k] and recorded.get(k) and current[k] != recorded[k]]
    return {"status": "INCOMPATIBLE" if changed else "UNKNOWN" if unknown else "EXACT",
            "changed": changed, "unknown": unknown, "proofReusable": False}


def search(store, request):
    object_keys(request, ("query", "identity", "asOf"), ("limit", "excludeLineages"))
    query = text(request["query"]); identity(request["identity"]); cutoff = stamp(request["asOf"])
    limit = request.get("limit", 5)
    require(type(limit) is int and 1 <= limit <= 20, "SEARCH_LIMIT")
    excluded = bounded_list(request.get("excludeLineages", []), 256)
    require(all(isinstance(x, str) for x in excluded), "LINEAGE_INVALID")
    tokens = list(dict.fromkeys(re.findall(r"[\w:.-]{2,}", query)))[:16]
    # FTS document frequencies must also obey the cutoff. Filtering results from
    # the live index would still leak future documents into historical BM25 ranks.
    eligible = [(key, case) for key, case in store.cases(cutoff) if case["lineageId"] not in excluded]
    ranks = {}
    snapshot = sqlite3.connect(":memory:")
    try:
        if getattr(store, "budget", None) is not None: snapshot.set_progress_handler(store.budget.progress, 1000)
        snapshot.execute("CREATE VIRTUAL TABLE historical_fts USING fts5(case_sha UNINDEXED, signature, summary)")
        snapshot.executemany("INSERT INTO historical_fts VALUES(?,?,?)",
                             [(key, case["signature"], case["summary"]) for key, case in eligible])
        if tokens:
            match = " OR ".join('"' + token.replace('"', '""') + '"' for token in tokens)
            ranks = {row[0]: row[1] for row in snapshot.execute(
                "SELECT case_sha,bm25(historical_fts) FROM historical_fts WHERE historical_fts MATCH ? ORDER BY bm25(historical_fts) LIMIT 200", (match,))}
    finally: snapshot.close()
    hits = []
    for key, case in eligible:
        if hasattr(store, "checkpoint"): store.checkpoint()
        exact = case["signature"].strip() == query.strip()
        if case["lineageId"] in excluded or not exact and key not in ranks: continue
        app = applicability(case["identity"], request["identity"])
        hits.append({"caseId": case["id"], "caseSha256": key, "lineageId": case["lineageId"],
                     "recordedAt": case["recordedAt"], "signature": case["signature"], "summary": case["summary"],
                     "summaryStatus": "UNVERIFIED_CONTEXT", "exactSignature": exact, "applicability": app,
                     "verifiedClaimIds": sorted(store.verified_claims(key, case, cutoff)),
                     "lexicalScore": ranks.get(key), "claims": case["claims"], "hypotheses": case["hypotheses"]})
    hits.sort(key=lambda r: (not r["exactSignature"], {"EXACT": 0, "UNKNOWN": 1, "INCOMPATIBLE": 2}[r["applicability"]["status"]],
                             r["lexicalScore"] if r["lexicalScore"] is not None else 0, r["caseSha256"]))
    return advisory("coapi.brain-search/v1", asOf=cutoff, hits=hits[:limit], vectorRetrievalUsed=False)
