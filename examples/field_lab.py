"""Run three offline Reforger diagnostics on fictional observations."""
import argparse
import json
from pathlib import Path

from coapi.framework.frame_compare import compare
from coapi.framework.release import replicated_action
from coapi.server.inspector import inspect


def fixture(name):
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


def fps():
    samples = fixture("frame-blocks.json")
    return {
        **compare(samples["baseline"], samples["current"]),
        "fivePairs": compare(samples["baseline"][:5], samples["current"][:5]),
        "nextCheck": "Compare low-end FPS as well as the median under matched workloads.",
    }


def input_checks():
    # Change one client observation at a time while the server reports success.
    common = dict(build="sample-1", run="rain-1", connected=True)
    server = dict(**common, accepted=True, active=True)

    def observe(enabled=True, replicated=True):
        client = dict(**common, shown=True, enabled=enabled, replicated=replicated)
        return replicated_action(server, client, expected_build=common["build"])

    return {
        "enabled": observe(),
        "disabled": observe(enabled=False),
        "missingReplication": observe(replicated=False),
        "nextCheck": "Trace a real button press from the client through server approval and back.",
    }


def catalog():
    def summary(name):
        result = inspect(fixture(name))
        return {key: result[key] for key in ("catalogCount", "ok", "findings")}

    return {
        "duplicate": summary("duplicate.json"),
        "candidate": summary("candidate.json"),
        "nextCheck": "Open the Transport menu in game and check that the vehicle appears once.",
    }


CASES = {"fps": fps, "input": input_checks, "catalog": catalog}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, help="Run just one exercise")
    args = parser.parse_args()
    names = [args.case] if args.case else CASES
    print(json.dumps({
        "schema": "coapi.field-lab/v1",
        "source": "synthetic",
        "releaseEvidence": False,
        "cases": {name: CASES[name]() for name in names},
    }, indent=2))


if __name__ == "__main__":
    main()
