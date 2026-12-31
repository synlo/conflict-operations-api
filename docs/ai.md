[Conflict Operations](../README.md) / AI assistance

# Give your coding agent a reproducible case

An assistant with a local terminal can run these exercises from a source checkout with Python 3.11+. A chat-only assistant can review the synthetic JSON you paste. Keep real logs, accounts and access tokens local.

[Repository instructions](../AGENTS.md) · [Plain-text reading list](llms.txt) · [API schema](openapi.json) · [Workbench references](reforger.md)

## First run

```sh
python -m examples.field_lab
```

The [runner](../examples/field_lab.py) calls the same public Python functions used by the examples. Its JSON envelope includes `schema` set to `coapi.field-lab/v1`, `source` set to `synthetic`, `releaseEvidence` set to `false` and a `cases` object. Each case includes a next check. A successful process means the exercise ran. Read the individual results before drawing a conclusion.

## Four tasks to copy

### Track a patrol that disappeared

```text
Run python -m examples.patrol_trace and read examples/patrol_trace.py.
Why do two nearby spawns leave one patrol unaccounted for? Identify
the site, generation and event that close the gap in the complete case.
Explain why the disabled case is inconclusive. Keep the files unchanged.
```

**Check the answer.** The limited observer missed both deferrals. The full trace matches Mill 1, but Quarry 1 cannot stand in for Quarry 2. Tick 5 supplies the missing spawn for Quarry 2. With spawning disabled, there is no decision to evaluate. These are invented events to illustrate the matching rule.

[Read the native observations](native-testing.md) · [Try the interactive case](https://synlo.github.io/conflict-operations-api/#patrol) · [Inspect the regression tests](../tests/test_patrol_trace.py)

### Explain an FPS regression

```text
Read AGENTS.md. Run python -m examples.field_lab --case fps.
Using examples/frame-blocks.json and coapi/framework/frame_compare.py,
explain why this comparison returned its verdict. Show the paired count,
median and p10 changes. In memory only, try the first five rows on each
side. Explain what the reduced sample can establish. Do not edit files.
```

**Check the answer.** Six pairs show a 1% median gain but a 10% drop at the tenth percentile. The result is `review`. Five pairs give `insufficient`. Neither result identifies the cause of a live slowdown.

[Inspect the observations](../examples/frame-blocks.json) · [Read the tests](../tests/test_frame_compare.py)

### Trace a button that did nothing

```text
Read AGENTS.md. Run python -m examples.field_lab --case input.
Follow replicated_action in coapi/framework/release.py. Explain what
changes between the three client observations. Propose one negative
test for a mismatched run. List the evidence still needed to prove a
real player's click reached the server. Keep this review read-only.
```

**Check the answer.** In the fictional run, the server reports the same success every time. A disabled client control returns `check-availability`. A missing client update returns `check-replication`. A mismatched run must return `different-run` even if both records otherwise look good. A synthetic `verified` verdict only describes the supplied booleans.

[Try the shared action example](field-guide.md#check-the-players-side-of-a-shared-action) · [Plan a real input check](reforger.md#trace-a-player-action)

### Find a duplicate transport

```text
Read AGENTS.md. Run python -m examples.field_lab --case catalog.
Compare examples/duplicate.json with examples/candidate.json. Identify
the offending row, the fields that make it a duplicate and the smallest
correction. Check what happens if the same resource appears in a second
category. Work on a copy in memory and leave the fixtures untouched.
```

**Check the answer.** Row 2 repeats the same resource in the same category. The inspector trims and folds category case and normalizes the resource ID. A different category can be legitimate. Confirm both registrations point to the intended asset in Workbench.

[Review the inspector](../coapi/server/inspector.py) · [Inspect your own manifest](field-guide.md#inspect-a-real-installation)

## Plan a larger review

```sh
python -m coapi review-plan examples/review.json
```

The [sample](../examples/review.json) groups five tasks into two waves and identifies one writer. The command produces a plan. You or your agent system execute it. Use the same revision and evidence for each reviewer and keep unrelated failures visible.

## Keep a local notebook

For a temporary demonstration, run `python -m coapi demo`. For persistent notes, use SQLite 3.35+ with FTS5. The following commands create local state in `~/.coapi-community` and record a fictional incident. Use a fresh state directory for a disposable exercise.

```sh
python -m coapi init
python -m coapi record preview-missing "Workbench preview disappeared after a provider update."
python -m coapi search preview
```

To select a different store, place `--state PATH` **before** each subcommand. A historical match is a clue. It can describe a different engine, addon set or build. [Connect a local client](operations.md#local-api) using a separate query credential if you need structured retrieval.

## Hand off a finding

```text
Revision and input used
Command or player action
Observed result and exit code
Evidence type (offline, Workbench, server, rendered client, multiplayer)
What remains unverified
Smallest next test that could change the conclusion
```

[Run the complete tests](../CONTRIBUTING.md) · [Report a tool issue](https://github.com/synlo/conflict-operations-api/issues/new?template=bug_report.md)
