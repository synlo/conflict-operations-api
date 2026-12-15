"""Small strict wire contracts. Input documents are data, never commands."""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone

MAX_REQUEST = 2 * 1024 * 1024
IDENTITIES = ("engine", "providers", "package", "observer", "environment")
MODES = ("SYNTHETIC", "VERIFIED_EXPORT")


class BrainError(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise BrainError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    raw = value if isinstance(value, bytes) else canonical(value).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def object_keys(value, required, optional=()):
    require(isinstance(value, dict), "OBJECT_REQUIRED")
    require(set(required) <= value.keys() <= set(required) | set(optional), "OBJECT_FIELDS_INVALID")


def text(value, limit=4096):
    require(isinstance(value, str) and 0 < len(value.encode("utf-8")) <= limit and "\x00" not in value,
            "TEXT_INVALID")
    return value


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value), "ID_INVALID")
    return value


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value), "SHA256_INVALID")
    return value


def stamp(value):
    text(value, 64)
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BrainError("TIMESTAMP_INVALID") from exc
    require(result.tzinfo is not None, "TIMESTAMP_ZONE_REQUIRED")
    return result.astimezone(timezone.utc).isoformat()


def bounded_list(value, maximum, minimum=0):
    require(isinstance(value, list) and minimum <= len(value) <= maximum, "LIST_BOUND")
    return value


def identity(value):
    object_keys(value, IDENTITIES)
    for item in value.values():
        require(item is None or isinstance(item, str) and 0 < len(item) <= 256, "IDENTITY_INVALID")
    return value


def finite(value, minimum=0):
    require(type(value) in (float, int) and math.isfinite(value) and value >= minimum, "NUMBER_INVALID")
    return value


def loads(raw):
    require(isinstance(raw, bytes) and len(raw) <= MAX_REQUEST, "REQUEST_BOUND")
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "DUPLICATE_JSON_KEY")
            result[key] = value
        return result
    try:
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(BrainError("NONFINITE_JSON")))
        canonical(value)
        return value
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise BrainError("JSON_INVALID") from exc


def advisory(schema, **values):
    return dict(schema=schema, **values, grantsAuthority=False, releaseReady=False)
