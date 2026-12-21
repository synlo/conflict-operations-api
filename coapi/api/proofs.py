"""Authenticated transport boundaries for trusted server-side adapters."""
import hashlib
import hmac
import json
import re
import time
import uuid


def _validated(body, mac, key, expected_server, now):
    """Only a trusted game server can attest an authenticated platform identity."""
    if not isinstance(mac, str) or not mac.isascii() or len(key) < 32 or len(body) > 2048 or not hmac.compare_digest(
        hmac.new(key, body, hashlib.sha256).hexdigest(), mac
    ):
        raise ValueError("AUTH")
    msg = json.loads(body)
    if (not isinstance(msg, dict) or set(msg) != {"server", "code", "identity", "issued", "nonce"}
            or not all(isinstance(msg[k], str) for k in ("server", "code", "identity", "nonce"))):
        raise ValueError("SHAPE")
    if not expected_server or msg["server"] != expected_server or type(msg["issued"]) is not int or not -5 <= now-msg["issued"] <= 45:
        raise ValueError("STALE")
    if not re.fullmatch(r"[0-9a-f]{32}", msg["nonce"]):
        raise ValueError("NONCE")
    ident = uuid.UUID(msg["identity"])
    if not ident.int or str(ident) != msg["identity"]:
        raise ValueError("IDENTITY")
    return msg


def complete_link(db, body, mac, key, expected_server, now=None):
    """Commit a single authenticated claim and its provenance without granting access."""
    from coapi.community.links import normalize
    now = int(time.time()) if now is None else now
    msg = _validated(body, mac, key, expected_server, now)
    digest = hashlib.sha256(normalize(msg["code"]).encode()).hexdigest()
    with db:
        db.execute("DELETE FROM replay WHERE expires < ?", (now,))
        db.execute("INSERT INTO replay VALUES (?,?)", (msg["nonce"], now + 100))
        db.execute("""CREATE TABLE IF NOT EXISTS link_verified(
            member TEXT PRIMARY KEY REFERENCES links(member) ON DELETE CASCADE,
            game TEXT NOT NULL, server TEXT NOT NULL, verified INTEGER NOT NULL)""")
        row = db.execute("DELETE FROM pending WHERE digest=? AND game IS NULL AND expires>? "
                         "AND expires<=? RETURNING member",
                         (digest, now, msg["issued"] + 300)).fetchone()
        if not row:
            raise ValueError("EXPIRED_OR_USED")
        member = row[0]
        db.execute("INSERT INTO links(member,game) VALUES(?,?)", (member, msg["identity"]))
        db.execute("INSERT INTO link_verified(member,game,server,verified) VALUES(?,?,?,?)",
                   (member, msg["identity"], expected_server, now))
    return member


def signed_claim(db, body, mac, key, expected_server, now=None):
    now = int(time.time()) if now is None else now
    msg = _validated(body, mac, key, expected_server, now)
    with db:
        db.execute("DELETE FROM replay WHERE expires < ?", (now,))
        db.execute("INSERT INTO replay VALUES (?,?)", (msg["nonce"], now + 100))
        changed = db.execute(
            "UPDATE pending SET game=? WHERE digest=? AND game IS NULL AND expires>?",
            (msg["identity"], hashlib.sha256(msg["code"].encode()).hexdigest(), now),
        ).rowcount
        if changed != 1:
            raise ValueError("EXPIRED_OR_USED")


def attestation(body, mac, key, server, now):
    """Verify a short-lived qualification from the trusted server adapter."""
    if not isinstance(key, bytes) or len(key) < 32 or not isinstance(body, bytes) or len(body) > 1024:
        raise ValueError("HEALTH_AUTH")
    digest = hmac.new(key, b"coapi/health/v1\0" + body, hashlib.sha256).hexdigest()
    if not isinstance(mac, str) or not mac.isascii() or not hmac.compare_digest(digest, mac):
        raise ValueError("HEALTH_AUTH")
    msg = json.loads(body)
    fields = {"server", "verifiedAt", "identityVerified", "revocationVerified"}
    if not isinstance(msg, dict) or set(msg) != fields or not server or msg["server"] != server:
        raise ValueError("HEALTH_TARGET")
    if (type(msg["verifiedAt"]) is not int or not 0 <= now - msg["verifiedAt"] <= 60
            or msg["identityVerified"] is not True or msg["revocationVerified"] is not True):
        raise ValueError("HEALTH_STALE")
    return msg


def active_leases(policy, server, previous_revision, now):
    """Validate a newly received policy. Persist its revision before applying it."""
    if (not isinstance(policy, dict) or not server or policy.get("server") != server
            or policy.get("schemaVersion") != 2 or type(policy.get("revision")) is not int
            or not policy["revision"] > previous_revision or type(policy.get("validUntil")) is not int
            or not now < policy["validUntil"] <= now + 120 or not isinstance(policy.get("leases"), list)
            or len(policy["leases"]) > 128):
        raise ValueError("INVALID_POLICY")
    result = {}
    for lease in policy["leases"]:
        if not isinstance(lease, dict) or set(lease) != {"identity", "expires"}:
            raise ValueError("INVALID_LEASE")
        ident, expiry = lease["identity"], lease["expires"]
        if (not isinstance(ident, str) or ident in result or type(expiry) is not int
                or not now < expiry <= policy["validUntil"] or not uuid.UUID(ident).int
                or str(uuid.UUID(ident)) != ident):
            raise ValueError("INVALID_LEASE")
        result[ident] = expiry
    return result
