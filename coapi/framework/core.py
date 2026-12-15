"""Small, deterministic file receipts."""
from pathlib import Path
import hashlib
import json


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sha256_json(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def reference(root, ref):
    root = Path(root).resolve(strict=True)
    path = (root / ref["path"]).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > 2097152:
        raise ValueError("INVALID_REFERENCE")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
        raise ValueError("REFERENCE_CHANGED")
    return json.loads(raw)
