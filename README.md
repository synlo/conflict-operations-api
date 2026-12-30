<p align="center">
  <a href="docs/players.md"><img src="assets/play.svg" width="156" alt="Play on Everon"></a>
  <a href="docs/reforger.md"><img src="assets/build.svg" width="156" alt="Build an Arma Reforger mod"></a>
  <a href="docs/ai.md"><img src="assets/agent.svg" width="156" alt="Investigate with an AI agent"></a>
  <a href="https://discord.gg/JhcPQbXdEB"><img src="assets/discord.svg" width="156" alt="Join the community Discord"></a>
</p>

![Conflict Operations on Everon](assets/conflict-operations-everon.png)

# Conflict Operations · Everon 1989

**Arma Reforger · Crossplay** &nbsp; / &nbsp; [Python tools v0.5.2](https://github.com/synlo/conflict-operations-api/releases/tag/v0.5.2)

Join the US or USSR, keep the island supply routes open and fight for control of Everon. This repository brings together our player guide, Enforce Script examples and offline tools for investigating what happens during a match.

[![Community checks](https://github.com/synlo/conflict-operations-api/actions/workflows/public-policy.yml/badge.svg?branch=main)](https://github.com/synlo/conflict-operations-api/actions/workflows/public-policy.yml)
[**Interactive field guide**](https://synlo.github.io/conflict-operations-api/) · [Workshop](https://reforger.armaplatform.com/workshop/214D2C8E8B057F3C) · [Player patch notes](https://reforger.armaplatform.com/workshop/214D2C8E8B057F3C/changelog) · [Report a gameplay issue](https://github.com/synlo/conflict-operations-api/issues/new?template=gameplay.yml)

## Join the campaign

1. In **Multiplayer**, search for **Conflict Operations**. Allow modded results.
2. Select Cold War Everon. Review the required mods, then join and let Reforger download them.
3. Pick your faction and squad. Select **Default** at an available spawn. Collect saved kits at a friendly arsenal once you meet the rank requirement.

**Players on PC, Xbox and PlayStation can join from the game.** No Python or GitHub download is needed. [First deployment, island radios and connection help →](docs/players.md)

## Find your starting point

| I want to… | Start here | Go further |
| --- | --- | --- |
| Write Enforce Script | [Workbench starter guide](docs/reforger.md) | [Five Everon examples](game/everon/README.md) |
| Investigate server lag | [Compare six matched intervals](#why-did-a-faster-build-feel-worse) | [Client frame counters](examples/frame_windows.py) |
| Give an AI agent a useful task | [Try three investigations](docs/ai.md) | [Agent instructions](AGENTS.md) · [Machine-readable index](docs/llms.txt) |
| Fix a duplicate vehicle or missing item | [Reproduce the duplicate](docs/field-guide.md#reproduce-the-problem) | [Compare player menus](docs/field-guide.md#compare-the-menus-a-player-actually-opens) |
| Run a community server | [Operator guide](docs/operations.md) | [Network comparisons](docs/network.md) · [Discord recovery](docs/synchronization.md) |
| Integrate a local tool | [Local incident API](docs/operations.md#local-api) | [OpenAPI 3.1](docs/openapi.json) |

## Why did a faster build feel worse?

A sample update raises typical server FPS while the slowest moments get worse. Reproduce it with the public code. The examples use fictional observations, run locally and require no accounts or game installation.

**From a terminal with Git and Python 3.11+**

```sh
git clone https://github.com/synlo/conflict-operations-api.git
cd conflict-operations-api
python -m examples.field_lab
```

| Sample case | What the tool finds | What to check next |
| --- | --- | --- |
| Server FPS | Six matched pairs. Median **+1%**, low-end **−10%**. Result `review`. | Inspect slow intervals before claiming a gain. |
| Shared action | A visible but disabled control gives `check-availability`. | Check focus and permissions before blaming the network. |
| Vehicle catalog | Row 2 repeats the transport. The corrected sample has one entry. | Open the actual menu and confirm the intended vehicle appears once. |

[Explore the sample results in your browser](https://synlo.github.io/conflict-operations-api/#demo) · [Read the Python](examples/field_lab.py) · [See the test cases](tests/test_field_lab.py)

### Use the tools on your own project

Run these from the checkout. For local incident search, use a Python build with SQLite 3.35+ and FTS5. On Windows, try `py -3` in place of `python` if needed.

```sh
python -m coapi status
python -m coapi demo
python -m coapi inspect examples/candidate.json
python -m coapi compare examples/baseline.json examples/candidate.json
python -m unittest discover -s tests
```

The demo searches a temporary database for a missing Workbench preview. It leaves your own incident history untouched. [Keep notes between sessions](docs/ai.md#keep-a-local-notebook) or [verify a downloaded package](docs/field-guide.md#match-the-delivery-to-the-build).

<details>
<summary><strong>Install the Python CLI without cloning</strong></summary>

Download the wheel and `SHA256SUMS` from [Community Framework v0.5.2](https://github.com/synlo/conflict-operations-api/releases/tag/v0.5.2). Compare the wheel's SHA-256 with the matching line. In an activated virtual environment, run the following from your downloads folder.

```sh
python -m pip install conflict_operations_community-0.5.2-py3-none-any.whl
python -m coapi status
```

Use the source checkout for `examples/`, `game/` and `tests/`. The optional Discord bot has [separate setup instructions](docs/operations.md#discord).

</details>

## Releases and community

Use the [Workshop changelog](https://reforger.armaplatform.com/workshop/214D2C8E8B057F3C/changelog) for published addon changes. [GitHub releases](https://github.com/synlo/conflict-operations-api/releases) separate game notes (`game-v…`) from Python tools (`v…`). A source snapshot may cover an earlier version.

<details>
<summary>Source snapshot and history</summary>

# Conflict Operations Framework

**Everon game updates** · [2.5.30 release notes](releases/2.5.30.md) · [Enforce Script and Workbench files](game/everon/README.md) · [Compare server FPS](coapi/framework/frame_compare.py)

[Framework history](CHANGELOG.md) · [Roadmap](docs/roadmap.md)

</details>

The public edition includes selected game examples, offline diagnostics, a local incident store and optional community integrations. Live credentials, private player records, the full Workshop addon and production deployment tools stay outside this repository.

[Ask a question](https://github.com/synlo/conflict-operations-api/discussions) · [Contribute](CONTRIBUTING.md) · [Report sensitive issues privately](SECURITY.md) · [Support on Ko-fi](https://ko-fi.com/conflictoperations)

Voluntary support helps pay for hosting, hardware, tooling and storage. Everyone gets the same gameplay access.

Source available for noncommercial use under the [Community License](LICENSE). An independent project by [synlo](https://github.com/synlo). [Credits and rights](NOTICE.md).
