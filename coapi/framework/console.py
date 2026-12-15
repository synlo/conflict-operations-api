"""Small local commands. Only derived summaries go to stdout."""
from pathlib import Path
import json
from . import investigation, release
from ..server import inspector
from ..workbench.diagnostics import triage

COMMANDS = {
    "inspect": ("manifest",), "compare": ("before", "after"),
    "triage": ("before", "after"), "review-plan": ("review",),
    "stamp": ("package", "version", "revision"),
    "verify": ("package", "receipt", "version", "revision"),
}


def register(sub):
    for name, keys in COMMANDS.items():
        cmd = sub.add_parser(name)
        for key in keys:
            cmd.add_argument(key)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def execute(args):
    if args.action == "inspect":
        return inspector.inspect(read(args.manifest))
    if args.action == "compare":
        return inspector.compare(read(args.before), read(args.after))
    if args.action == "triage":
        with open(args.before, encoding="utf-8-sig", errors="replace") as a, open(
                args.after, encoding="utf-8-sig", errors="replace") as b:
            return triage(a, b)
    if args.action == "review-plan":
        task = read(args.review)
        return investigation.waves(task["tasks"], task["identity"], task.get("limit", 4))
    if args.action == "stamp":
        return release.stamp(args.package, args.version, args.revision)
    return {"ok": release.verify(args.package, read(args.receipt), args.version, args.revision)}


def run(args):
    try:
        result = execute(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print(json.dumps({"error": "Check input format, access and file stability."}))
        return 2
    print(json.dumps(result, indent=2))
    return int(result.get("ok") is False or result.get("attention", False))
