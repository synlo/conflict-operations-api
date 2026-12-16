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


def catalog_parity(expected, observed):
    """Compare required item IDs per interface, keeping optional items out of scope."""
    def counts(rows):
        if isinstance(rows, (str, bytes, dict)):
            raise ValueError("Expected a sequence of item IDs")
        result = {}
        for item in rows:
            if not isinstance(item, str) or not item or item != item.strip():
                raise ValueError("Invalid item ID")
            key = item.casefold()
            result[key] = result.get(key, 0) + 1
        return result

    if not isinstance(expected, dict) or not expected or not isinstance(observed, dict):
        raise ValueError("Expected a nonempty catalog contract and observations")
    issues = {}
    for name, items in sorted(expected.items()):
        required = counts(items)
        if not name or not required or any(n != 1 for n in required.values()):
            raise ValueError("Each interface requires unique item IDs")
        actual = counts(observed[name]) if name in observed else {}
        missing = sorted(required.keys() - actual.keys())
        repeated = sorted(key for key in required if actual.get(key, 0) > 1)
        if missing or repeated:
            issues[name] = dict(observed=name in observed, missing=missing, repeated=repeated)
    return dict(passed=not issues, checked=len(expected), issues=issues)


def replicated_action(server, client, *, expected_build):
    """Check that a visible action worked on both peers in the same private run."""
    if not expected_build or not isinstance(expected_build, str):
        raise ValueError("A build identifier is required")
    if any(record.get("build") != expected_build for record in (server, client)):
        return "different-build"
    if not server.get("run") or server["run"] != client.get("run"):
        return "different-run"
    if any(record.get("connected") is not True for record in (server, client)):
        return "check-connection"
    if client.get("shown") is not True:
        return "check-visibility"
    if client.get("enabled") is not True:
        return "check-availability"
    if server.get("accepted") is not True:
        return "check-request"
    if client.get("replicated") is not True:
        return "check-replication"
    if server.get("active") is not True:
        return "check-activation"
    return "verified"
