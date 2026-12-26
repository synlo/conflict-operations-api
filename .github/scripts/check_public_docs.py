#!/usr/bin/env python3
"""Check the approved public showcase with the Python standard library.

The disclosure checks cover selected common mistakes, not every sensitive value.
Passing this script does not replace a review of material intended for publication.
Only tracked files are checked; local Git metadata and scratch files are ignored.
"""

import argparse
import hashlib
import json
import ipaddress
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit


ARTWORK = {
    "assets/conflict-operations-everon.png": (
        2283303, "fd626237381f5693b3a75c7cf954f5c7ace338ae34ac2af2dcded31bfaaed1c1",
    ),
}

ALLOWED = {
    "coapi/framework/play_observations.py",
    "tests/test_play_observations.py",
    "coapi/framework/carry.py",
    "coapi/framework/provider_trials.py",
    "coapi/framework/assurance.py",
    "coapi/framework/incident_windows.py",
    "tests/test_assurance.py",
    "tests/test_assurance_stateful.py",
    "tests/test_carry.py",
    "tests/test_provider_trials.py",
    "releases/2.5.33.md",
    "releases/2.5.34.md",
    "coapi/framework/support_ranking.py",
    "tests/test_support_ranking.py",
    "coapi/framework/round_exit.py",
    "tests/test_round_exit.py",
    "coapi/framework/connection_windows.py",
    "coapi/framework/busy_windows.py",
    "tests/test_connection_windows.py",
    "tests/test_busy_windows.py",
    "game/everon/COAPI_OptionalWorkBudget.c",
    "game/everon/COExample_Balance.c",
    "game/everon/COExample_Checks.c",
    "coapi/framework/frame_compare.py",
    "tests/test_frame_compare.py",
    "coapi/framework/frame_diagnostics.py",
    "tests/test_frame_diagnostics.py",
    "examples/frame-blocks.json",
    "examples/frame_windows.py",
    "tests/test_frame_windows.py",
    "game/everon/README.md",
    "releases/2.5.25.md",
    "releases/2.5.26.md",
    "releases/2.5.27.md",
    "releases/2.5.28.md",
    "releases/2.5.29.md",
    "releases/2.5.30.md",
    "releases/2.5.31.md",
    "releases/2.5.32.md",
    "game/everon/COExample_Duty.c",
    "game/everon/COExample_FrameWindow.c",
    "scripts/game_source.py",
    "coapi/framework/network.py",
    "tests/test_network.py",
    "docs/network.md",
    "coapi/framework/sync.py",
    "tests/test_synchronization.py",
    "docs/synchronization.md",
    "coapi/community/reliability.py",
    "tests/test_reliability.py",
    ".github/FUNDING.yml",
    ".github/dependabot.yml",
    *ARTWORK,
    "coapi/framework/console.py",
    "coapi/framework/investigation.py",
    "coapi/framework/release.py",
    "coapi/server/inspector.py",
    "coapi/workbench/diagnostics.py",
    "docs/field-guide.md",
    "docs/index.html",
    "docs/openapi.json",
    "examples/baseline.json",
    "examples/candidate.json",
    "examples/duplicate.json",
    "examples/review.json",
    "tests/test_contracts_02.py",
    "tests/test_operations.py",
    ".github/ISSUE_TEMPLATE/bug_report.md",
    ".github/ISSUE_TEMPLATE/feature_request.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/scripts/check_public_docs.py",
    ".github/workflows/public-policy.yml",
    ".gitignore",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "NOTICE.md",
    "README.md",
    "SECURITY.md",
    "coapi/__init__.py",
    "coapi/__main__.py",
    "coapi/api/__init__.py",
    "coapi/api/proofs.py",
    "coapi/brain/__init__.py",
    "coapi/brain/adapters.py",
    "coapi/brain/admission.py",
    "coapi/brain/api_admission.py",
    "coapi/brain/classifier.py",
    "coapi/brain/consultation.py",
    "coapi/brain/contracts.py",
    "coapi/brain/correlation.py",
    "coapi/brain/diagnosis.py",
    "coapi/brain/evaluation.py",
    "coapi/brain/experiment_ranker.py",
    "coapi/brain/features.py",
    "coapi/brain/ingest.py",
    "coapi/brain/performance.py",
    "coapi/brain/provenance.py",
    "coapi/brain/retrieval.py",
    "coapi/brain/service.py",
    "coapi/brain/store.py",
    "coapi/brain/training.py",
    "coapi/community/__init__.py",
    "coapi/community/activity.py",
    "coapi/community/alerts.py",
    "coapi/community/bot.py",
    "coapi/community/compact.py",
    "coapi/community/funding.py",
    "coapi/community/links.py",
    "coapi/community/recognition.py",
    "coapi/framework/__init__.py",
    "coapi/framework/core.py",
    "coapi/framework/diagnostic_costs.py",
    "coapi/framework/experiment_contract.py",
    "coapi/framework/retry_policy.py",
    "coapi/framework/runtime_patterns.py",
    "coapi/server/__init__.py",
    "coapi/server/audit.py",
    "coapi/workbench/__init__.py",
    "coapi/workbench/measurement_contracts.py",
    "coapi/workbench/report.py",
    "coapi/workbench/worker_campaign.py",
    "docs/operations.md",
    "docs/roadmap.md",
    "examples/supply_receipts.py",
    "pyproject.toml",
    "tests/test_community.py",
    "tests/test_recognition.py",
}
MAX_FILE_BYTES = 256 * 1024
PATTERNS = (
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("github-fine-token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}\b")),
    ("api-secret", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}\b")),
    ("discord-webhook", re.compile(
        r"https://(?:(?:canary|ptb)\.)?discord(?:app)?\.com/api/webhooks/"
        r"[0-9]{15,22}/[A-Za-z0-9._-]{30,}")),
    ("private-windows-workspace", re.compile(r"(?i)\b[A-Z]:[\\/]w[\\/]")),
    ("private-user-path", re.compile(
        r"(?i)(?:[A-Z]:[\\/]Users[\\/]|/(?:home|Users)/)"
        r"(?!Public(?:[\\/]|$)|Default(?:[\\/]|$)|<|\{|\[|%)"
        r"[^\\/\s`'\"]+[\\/]")),
    ("private-session-path", re.compile(r"/(?:workspace/scratch|mnt/data)/")),
)
URL = re.compile(r"https?://[^\s<>\"'`]+")
INLINE_LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|[^\s)]+)(?:\s+[\"'][^\n]*?[\"'])?\s*\)")
REFERENCE_LINK = re.compile(r"(?m)^ {0,3}\[(?!\^)[^\]\n]+\]:\s*(<[^>\n]+>|\S+)")


def placeholder(value):
    """Recognize deliberate examples without allowing arbitrary redaction labels."""
    upper = value.upper()
    return any(word in upper for word in (
        "YOUR_USERNAME", "YOUR_USER", "EXAMPLE_USER", "EXAMPLEUSER",
        "YOUR_TOKEN", "TOKEN_FROM_ENV", "REPLACE_WITH", "EXAMPLE_TOKEN",
    ))


def disclosure_errors(name, text):
    errors = []
    for rule, pattern in PATTERNS:
        for match in pattern.finditer(text):
            if not placeholder(match.group()):
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{name}:{line}: review {rule}")
    documentation_ranges = (
        ipaddress.ip_network("192.0.2.0/24"),
        ipaddress.ip_network("198.51.100.0/24"),
        ipaddress.ip_network("203.0.113.0/24"),
        ipaddress.ip_network("2001:db8::/32"),
    )
    for match in URL.finditer(text):
        try:
            host = urlsplit(match.group().rstrip(".,;)")).hostname
            address = ipaddress.ip_address(host or "")
        except ValueError:
            continue
        if address.is_loopback or address.is_unspecified:
            continue
        if any(address.version == net.version and address in net for net in documentation_ranges):
            continue
        line = text.count("\n", 0, match.start()) + 1
        errors.append(f"{name}:{line}: review literal-host-address")
    return errors


def without_code_fences(text):
    result = []
    fence = None
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            result.append("")
        else:
            result.append("" if fence else line)
    return "\n".join(result)


def link_errors(root, name, text):
    errors = []
    prose = without_code_fences(text)
    targets = [m.group(1).strip("<>") for pattern in (INLINE_LINK, REFERENCE_LINK)
               for m in pattern.finditer(prose)]
    for target in targets:
        try:
            parsed = urlsplit(target)
        except ValueError:
            errors.append(f"{name}: malformed link")
            continue
        if parsed.scheme in {"http", "https", "mailto"} or target.startswith("//"):
            continue
        if not parsed.path and not parsed.scheme:
            continue
        if parsed.scheme or "\\" in parsed.path or parsed.path.startswith("/"):
            errors.append(f"{name}: unsupported local link")
            continue
        candidate = (root / name).parent / unquote(parsed.path)
        try:
            relative = candidate.resolve().relative_to(root).as_posix()
        except ValueError:
            errors.append(f"{name}: link escapes repository")
            continue
        if relative not in ALLOWED or not candidate.is_file():
            errors.append(f"{name}: missing or unapproved relative link target: {parsed.path}")
    return errors


def check(root):
    root = Path(root).resolve()
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--stage", "-z"],
        check=True, capture_output=True,
    )
    entries = result.stdout.decode("utf-8").split("\0")
    tracked = {}
    errors = []
    for entry in filter(None, entries):
        metadata, name = entry.split("\t", 1)
        mode, _, stage = metadata.split()
        if name in tracked or stage != "0":
            errors.append(f"{name}: unresolved index entry")
        tracked[name] = mode
    for rel in tracked:
        if rel in ALLOWED and (root/rel).is_file():
            staged = subprocess.check_output(["git", "show", ":" + rel], cwd=root)
            if (root/rel).read_bytes().replace(b"\r\n", b"\n") != staged.replace(b"\r\n", b"\n"):
                errors.append(f"{rel}: staged bytes changed")
    errors.extend(f"unexpected tracked file: {name}" for name in sorted(set(tracked) - ALLOWED))
    errors.extend(f"required document missing from index: {name}" for name in sorted(ALLOWED - set(tracked)))
    for name in sorted(set(tracked) & ALLOWED):
        path = root / name
        ancestors = [path, *path.parents]
        if tracked[name] not in {"100644", "100755"} or any(p.is_symlink() for p in ancestors if p != root):
            errors.append(f"{name}: tracked content must be a regular file without symlinks")
            continue
        if not path.is_file() or not path.resolve().is_relative_to(root):
            errors.append(f"{name}: missing or out-of-root tracked file")
            continue
        if name in ARTWORK:
            expected_size, expected_hash = ARTWORK[name]
            if path.stat().st_size != expected_size:
                errors.append(f"{name}: unapproved artwork size")
                continue
            data = path.read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n") or hashlib.sha256(data).hexdigest() != expected_hash:
                errors.append(f"{name}: unapproved artwork content")
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            errors.append(f"{name}: file exceeds documentation size limit")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeError:
            errors.append(f"{name}: content must be UTF-8")
            continue
        errors.extend(disclosure_errors(name, text))
        if name.endswith(".json"):
            json.loads(text)
        if name.endswith(".md"):
            errors.extend(link_errors(root, name, text))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    try:
        errors = check(args.root)
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError):
        print("FAIL: could not inspect the tracked documentation tree")
        return 1
    if errors:
        print("FAIL: public documentation checks")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"PASS: {len(ALLOWED)} approved public files; boundary, links, artwork and selected disclosure checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
