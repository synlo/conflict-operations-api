"""Artifact bytes and explicit text representation checks; no filesystem paths from input."""
import base64
import binascii

from .contracts import bounded_list, digest, identifier, object_keys, require, sha, text


def evidence(row):
    object_keys(row, ("id", "sha256", "dataBase64", "hashMode", "sourceLabel"))
    identifier(row["id"]); sha(row["sha256"]); text(row["sourceLabel"], 512)
    require(row["hashMode"] in ("RAW", "LF", "CRLF"), "HASH_MODE_INVALID")
    text(row["dataBase64"], 1400000)
    try:
        raw = base64.b64decode(row["dataBase64"], validate=True)
        content = raw.decode("utf-8")
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise ValueError("EVIDENCE_ENCODING_INVALID") from exc
    require(len(raw) <= 1024 * 1024, "EVIDENCE_BOUND")
    normalized = raw.replace(b"\r\n", b"\n")
    represented = raw if row["hashMode"] == "RAW" else normalized
    if row["hashMode"] == "CRLF":
        represented = normalized.replace(b"\n", b"\r\n")
    require(digest(represented) == row["sha256"], "EVIDENCE_HASH_MISMATCH")
    return dict(id=row["id"], originalSha256=row["sha256"], suppliedSha256=digest(raw),
                hashMode=row["hashMode"], sourceLabel=row["sourceLabel"], content=content,
                offsetDomain="SUPPLIED_UTF8_BYTES",
                representationChanged=raw != represented)


def references(rows, artifacts):
    bounded_list(rows, 32)
    for ref in rows:
        object_keys(ref, ("evidenceId", "start", "end"))
        identifier(ref["evidenceId"])
        require(ref["evidenceId"] in artifacts, "EVIDENCE_REFERENCE_MISSING")
        raw = artifacts[ref["evidenceId"]]["content"].encode("utf-8")
        start, end = ref["start"], ref["end"]
        require(type(start) is int and type(end) is int and 0 <= start < end <= len(raw), "EVIDENCE_RANGE_INVALID")
        try:
            raw[start:end].decode("utf-8")
        except UnicodeError as exc:
            raise ValueError("EVIDENCE_RANGE_ENCODING") from exc
    return rows


def review(document):
    object_keys(document, ("schema", "caseSha256", "verifiedClaimIds", "evidenceDigests", "verifiedAt", "evaluator"))
    require(document["schema"] == "coapi.brain-review/v1", "REVIEW_SCHEMA")
    sha(document["caseSha256"])
    bounded_list(document["verifiedClaimIds"], 32, 1)
    require(len(set(document["verifiedClaimIds"])) == len(document["verifiedClaimIds"]), "DUPLICATE_CLAIM")
    for item in document["verifiedClaimIds"]: identifier(item)
    bounded_list(document["evidenceDigests"], 64, 1)
    for item in document["evidenceDigests"]: sha(item)
    from .contracts import stamp
    stamp(document["verifiedAt"]); text(document["evaluator"], 256)
    return document


def read_evidence(store, request):
    """Return a bounded cited byte span, never interpret a path supplied by a caller."""
    from .contracts import advisory
    object_keys(request, ("evidenceId", "start", "end"))
    identifier(request["evidenceId"])
    artifact = store.artifact(request["evidenceId"])
    require(artifact is not None, "EVIDENCE_REFERENCE_MISSING")
    references([request], {artifact["id"]: artifact})
    require(request["end"] - request["start"] <= 16384, "EVIDENCE_READ_BOUND")
    raw = artifact["content"].encode("utf-8")[request["start"]:request["end"]]
    return advisory("coapi.brain-evidence/v1", reference=request, text=raw.decode("utf-8"),
                    originalSha256=artifact["originalSha256"], suppliedSha256=artifact["suppliedSha256"],
                    hashMode=artifact["hashMode"], offsetDomain=artifact["offsetDomain"],
                    sourceLabel=artifact["sourceLabel"], contentStatus="UNTRUSTED_SOURCE_MATERIAL")
