"""Separate append-only case versions. Never connect to the controller database."""
import json
import os
from pathlib import Path
import sqlite3
import sys

from .contracts import MODES, canonical, digest, require, sha
from .provenance import review

SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE bundles(sha TEXT PRIMARY KEY, producer TEXT NOT NULL, source_commit TEXT NOT NULL, exported_at TEXT NOT NULL);
CREATE TABLE evidence(id TEXT PRIMARY KEY, document TEXT NOT NULL);
CREATE TABLE case_versions(sha TEXT PRIMARY KEY, case_id TEXT NOT NULL, lineage TEXT NOT NULL,
 recorded_at TEXT NOT NULL, bundle_sha TEXT NOT NULL REFERENCES bundles(sha), document TEXT NOT NULL);
CREATE INDEX cases_time ON case_versions(case_id,recorded_at);
CREATE TABLE trusted_reviews(sha TEXT PRIMARY KEY, document TEXT NOT NULL);
CREATE TABLE review_revocations(sha TEXT PRIMARY KEY REFERENCES trusted_reviews(sha), document TEXT NOT NULL);
CREATE VIRTUAL TABLE case_fts USING fts5(case_sha UNINDEXED, signature, summary);
"""


class Store:
    def __init__(self, root, *, mode, create=False, read_only=False, budget=None):
        require(mode == "SYNTHETIC", "USE_LOCAL_MODE")
        require(type(read_only) is bool and not (read_only and create), "STORE_ACCESS_MODE")
        self.read_only = read_only
        self.budget = budget
        if budget is not None: budget.check()
        require(mode == "SYNTHETIC" or sys.platform == "linux", "REAL_DATA_VPS_ONLY")
        if mode == "VERIFIED_EXPORT":
            from .admission import require_vps_root
            require_vps_root(root)
        self.root = Path(root).absolute()
        require(not self.root.is_symlink() and self.root.resolve() == self.root, "STORE_SYMLINK")
        self.mode = mode
        if create: self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.root / "brain.sqlite"
        require(not path.is_symlink(), "STORE_SYMLINK")
        exists = path.exists()
        require(exists or create, "STORE_MISSING")
        access = "ro" if read_only else "rw" if exists else "rwc"
        self.db = sqlite3.connect(path.as_uri() + "?mode=" + access, uri=True)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=3000")
        if budget is not None:
            self.db.execute("PRAGMA busy_timeout=100")
            self.db.set_progress_handler(budget.progress, 1000)
        self.db.execute("PRAGMA trusted_schema=OFF")
        if read_only: self.db.execute("PRAGMA query_only=ON")
        try:
            if not exists:
                self.db.executescript(SCHEMA)
                with self.db:
                    self.db.executemany("INSERT INTO metadata VALUES(?,?)", [("schema", "1"), ("mode", mode)])
                if os.name != "nt": path.chmod(0o600)
            metadata = dict(self.db.execute("SELECT key,value FROM metadata"))
            require(metadata == {"schema": "1", "mode": mode}, "STORE_IDENTITY_INVALID")
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def checkpoint(self):
        if self.budget is not None: self.budget.check()

    def __enter__(self): return self

    def __exit__(self, *args): self.close()

    def trust_review(self, document, expected_sha):
        """Operator-only admission, never exposed by the HTTP or MCP interface."""
        review(document); sha(expected_sha)
        require(digest(document) == expected_sha, "REVIEW_DIGEST_MISMATCH")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO trusted_reviews VALUES(?,?)", (expected_sha, canonical(document)))
        return expected_sha

    def artifacts(self):
        return {r["id"]: json.loads(r["document"]) for r in self.db.execute("SELECT * FROM evidence")}

    def revoke_review(self, document):
        """Append-only operator correction; preserve the original adjudication."""
        from .contracts import object_keys, stamp, text
        object_keys(document, ("reviewSha256", "revokedAt", "reason"))
        sha(document["reviewSha256"]); stamp(document["revokedAt"]); text(document["reason"], 1024)
        old = self.db.execute("SELECT document FROM trusted_reviews WHERE sha=?", (document["reviewSha256"],)).fetchone()
        require(old is not None, "REVIEW_NOT_REGISTERED")
        require(stamp(document["revokedAt"]) >= stamp(json.loads(old[0])["verifiedAt"]), "REVOCATION_TIME")
        existing = self.db.execute("SELECT document FROM review_revocations WHERE sha=?", (document["reviewSha256"],)).fetchone()
        require(existing is None or existing[0] == canonical(document), "REVOCATION_IMMUTABLE")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO review_revocations VALUES(?,?)", (document["reviewSha256"], canonical(document)))
        return document["reviewSha256"]

    def artifact(self, key):
        row = self.db.execute("SELECT document FROM evidence WHERE id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def case_version(self, key):
        row = self.db.execute("SELECT document FROM case_versions WHERE sha=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def review_document(self, key):
        row = self.db.execute("SELECT document FROM trusted_reviews WHERE sha=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def revocation_document(self, key):
        row = self.db.execute("SELECT document FROM review_revocations WHERE sha=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def cases(self, cutoff):
        from .contracts import stamp
        cutoff = stamp(cutoff)
        rows = self.db.execute("""SELECT c.* FROM case_versions c WHERE c.recorded_at<=?
            AND NOT EXISTS (SELECT 1 FROM case_versions n WHERE n.case_id=c.case_id
              AND n.recorded_at<=? AND n.recorded_at>c.recorded_at)
            ORDER BY c.recorded_at DESC, c.sha LIMIT 5001""", (cutoff, cutoff))
        count = 0; byte_count = 0
        for row in rows:
            self.checkpoint()
            count += 1
            require(count <= 5000, "CASE_QUERY_CAPACITY_REVIEW_REQUIRED")
            byte_count += len(row["document"].encode("utf-8"))
            require(byte_count <= 16 * 1024 * 1024, "CASE_QUERY_BYTE_CAPACITY_REVIEW_REQUIRED")
            yield row["sha"], json.loads(row["document"])

    def verified_claims(self, case_sha, document, cutoff):
        return verified_claim_ids(document, cutoff, self.review_document, self.revocation_document, self.artifact)


def review_subject(case):
    document = json.loads(canonical(case))
    for claim in document["claims"]: claim.pop("reviewSha256", None)
    return digest(document)


def verified_claim_ids(document, cutoff, review_lookup, revocation_lookup, artifact_lookup):
    """Shared trust rules for the live store and cutoff-bound replay views."""
    from .contracts import stamp
    cutoff = stamp(cutoff); result = set()
    for claim in document["claims"]:
        if claim["status"] not in ("SUPPORTED", "VERIFIED_AT_SCOPE"): continue
        ref = claim.get("reviewSha256")
        if not ref: continue
        revoked = revocation_lookup(ref)
        if revoked and stamp(revoked["revokedAt"]) <= cutoff: continue
        rec = review_lookup(ref)
        if not rec or rec["caseSha256"] != review_subject(document) or stamp(rec["verifiedAt"]) > cutoff: continue
        required = {artifact_lookup(r["evidenceId"])["originalSha256"] for r in claim["supports"] + claim["contradicts"]}
        if (claim["id"] in rec["verifiedClaimIds"] and required <= set(rec["evidenceDigests"])
                and claim["supports"] and not claim["contradicts"]):
            result.add(claim["id"])
    return result
