"""Verify immutable delivery inputs. This module has no hosting or publication access."""
import hashlib
from pathlib import Path
import re


def stamp(file, version, revision):
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.-]+)?", version):
        raise ValueError("Expected a semantic version")
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Expected a full source revision")
    h = hashlib.sha256()
    path = Path(file)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file")
    size = 0
    before = path.stat()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            h.update(chunk)
    after = path.stat()
    if not size or before.st_mtime_ns != after.st_mtime_ns or before.st_ino != after.st_ino or size != before.st_size:
        raise ValueError("Artifact empty or changed while reading")
    return dict(schema="coapi-artifact/v1", version=version, revision=revision, bytes=size, sha256=h.hexdigest())


def verify(path, receipt, version, revision):
    if not isinstance(receipt, dict) or type(receipt.get("bytes")) is not int:
        return False
    return stamp(path, version, revision) == receipt


def recovery(receipt, installed, previous, ready):
    """Advise an operator after a delivery attempt, without causing another restart."""
    if not receipt or not previous or receipt == previous:
        return "check-revisions"
    if not installed or installed not in (receipt, previous):
        return "reconcile-installed-package"
    if installed == previous:
        return "previous-running" if ready is True else "inspect-previous"
    if ready is False:
        return "review-rollback"
    return "verified" if ready is True else "await-health"
