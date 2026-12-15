"""Authenticated transport boundaries for trusted server-side adapters."""
import hashlib
import hmac
import json
import re
import time
import uuid


def signed_claim(db, body, mac, key, expected_server, now=None):
    """Only a trusted game server can attest an authenticated platform identity."""
    now = int(time.time()) if now is None else now
    if len(key) < 32 or len(body) > 2048 or not hmac.compare_digest(
        hmac.new(key, body, hashlib.sha256).hexdigest(), mac
    ):
        raise ValueError("AUTH")
    msg = json.loads(body)
    if set(msg) != {"server", "code", "identity", "issued", "nonce"}:
        raise ValueError("SHAPE")
    if msg["server"] != expected_server or type(msg["issued"]) is not int or abs(msg["issued"] - now) > 45:
        raise ValueError("STALE")
    if not re.fullmatch(r"[0-9a-f]{32}", msg["nonce"]):
        raise ValueError("NONCE")
    ident = uuid.UUID(msg["identity"])
    if not ident.int or str(ident) != msg["identity"]:
        raise ValueError("IDENTITY")
    with db:
        db.execute("DELETE FROM replay WHERE expires < ?", (now,))
        db.execute("INSERT INTO replay VALUES (?,?)", (msg["nonce"], now + 100))
        changed = db.execute(
            "UPDATE pending SET game=? WHERE digest=? AND game IS NULL AND expires>?",
            (str(ident), hashlib.sha256(msg["code"].encode()).hexdigest(), now),
        ).rowcount
        if changed != 1:
            raise ValueError("EXPIRED_OR_USED")
