"""Local operator console for the community edition."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import tempfile

from .brain.contracts import IDENTITIES
from .brain.ingest import import_bundle
from .brain.retrieval import search
from .brain.service import make_server
from .brain.store import Store

MODE = "SYNTHETIC"


def remember(db, signature, summary, identity=None):
    from .brain.contracts import digest
    timestamp = datetime.now(timezone.utc).isoformat()
    key = digest([signature, identity])[:20]
    case = dict(id=key, lineageId=key, signature=signature, summary=summary,
                identity=identity or dict.fromkeys(IDENTITIES), recordedAt=timestamp,
                originalStatus="OBSERVED", claims=[], hypotheses=[], experiments=[])
    return import_bundle(db, dict(schema="coapi.brain-bundle/v1", mode=MODE,
                                 producer="community-cli", sourceCommit="0" * 40,
                                 exportedAt=timestamp, evidence=[], cases=[case]))


def lookup(db, query, identity=None):
    return search(db, dict(query=query, identity=identity or dict.fromkeys(IDENTITIES),
                           asOf=datetime.now(timezone.utc).isoformat()))["hits"]


def main():
    parser = argparse.ArgumentParser(prog="python -m coapi")
    parser.add_argument("--state", type=Path, default=Path.home() / ".coapi-community")
    sub = parser.add_subparsers(dest="action", required=True)
    for command in ("init", "demo", "serve", "status"):
        sub.add_parser(command)
    add = sub.add_parser("record")
    add.add_argument("signature")
    add.add_argument("summary")
    sub.add_parser("search").add_argument("query")
    sub.add_parser("audit").add_argument("config", type=Path)
    sub.add_parser("log").add_argument("file", type=Path)
    from .framework import console
    console.register(sub)
    args = parser.parse_args()
    if args.action == "status":
        import sqlite3
        from . import __version__
        with sqlite3.connect(":memory:") as check:
            try:
                check.execute("CREATE VIRTUAL TABLE probe USING fts5(text)")
                ready = sqlite3.sqlite_version_info >= (3, 35)
            except sqlite3.OperationalError:
                ready = False
        print(json.dumps(dict(version=__version__, localReady=ready,
                              stateDirectory=args.state.is_dir(), networkChecked=False,
                              playerLinking="adapter required", payments="adapter required"), sort_keys=True))
        return 0 if ready else 1
    if args.action in console.COMMANDS:
        return console.run(args)
    if args.action == "demo":
        with tempfile.TemporaryDirectory() as tmp, Store(Path(tmp).resolve(), mode=MODE, create=True) as db:
            remember(db, "preview-missing", "Workbench preview is missing after a provider update.")
            print(json.dumps(lookup(db, "preview"), indent=2))
        return
    if args.action == "audit":
        from .server.audit import review
        report = review(json.loads(args.config.read_text(encoding="utf-8-sig")))
        print(json.dumps(report, indent=2))
        return int(bool(report["findings"]))
    if args.action == "log":
        from .workbench.report import profile
        with args.file.open(encoding="utf-8", errors="replace") as stream:
            print(json.dumps(profile(stream), indent=2))
        return
    if args.action == "serve":
        with make_server(args.state, mode=MODE, query_token=os.environ["CO_QUERY_KEY"],
                         import_token=os.environ["CO_IMPORT_KEY"]) as server:
            print("Listening on loopback port 17861")
            server.serve_forever()
        return
    with Store(args.state, mode=MODE, create=args.action == "init") as db:
        if args.action == "record":
            result = remember(db, args.signature, args.summary)
        elif args.action == "search":
            result = lookup(db, args.query)
        else:
            result = {"state": "ready"}
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
