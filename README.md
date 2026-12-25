![Conflict Operations on Everon](assets/conflict-operations-everon.png)

# Conflict Operations Framework

**Everon game updates** · [2.5.34 changes and testing](releases/2.5.34.md) · [Enforce Script and Workbench files](game/everon/README.md) · [Compare server FPS](coapi/framework/frame_compare.py)

[![Community checks](https://github.com/synlo/conflict-operations-api/actions/workflows/public-policy.yml/badge.svg)](https://github.com/synlo/conflict-operations-api/actions/workflows/public-policy.yml) · [Download the latest release](https://github.com/synlo/conflict-operations-api/releases/latest)

**New in 0.5.2** · [Link a game account with one code](releases/2.5.28.md) · [Measure disconnects and returns](coapi/framework/connection_windows.py)

[Compare regional connection quality](docs/network.md) · [Recover a missed GitHub update](docs/synchronization.md) · [Run the offline recovery exercise](docs/operations.md#try-recovery-offline) or [trace an update from GitHub to Discord](docs/operations.md#how-an-update-travels).

When a Workbench preview goes missing after a mod update, the first question is often *have we seen this before?* The Brain stores incident notes, searches them locally and shows which details match the current environment. The framework also checks server configuration, summarizes logs and connects development activity to Discord.

[Play on Everon](https://reforger.armaplatform.com/workshop/214D2C8E8B057F3C) · [Join Discord](https://discord.gg/JhcPQbXdEB) · [Support on Ko-fi](https://ko-fi.com/conflictoperations) · [Operator guide](docs/operations.md) · [Contribute](CONTRIBUTING.md)

[Interactive tour](https://synlo.github.io/conflict-operations-api/) · [Field guide](docs/field-guide.md) · [OpenAPI](docs/openapi.json) · [Discussions](https://github.com/synlo/conflict-operations-api/discussions)

## Install

Download the wheel and SHA256SUMS from the same release. Verify the file checksum, then run `python -m pip install conflict_operations_community-0.5.2-py3-none-any.whl` in a virtual environment. For a source checkout, run `python -m pip install .` instead. The offline tools use the Python standard library.

## Check your installation

Run `python -m coapi status` to check the installed version, SQLite features and local state directory. It works offline and never prints account or host details. [Try the private linking example](docs/field-guide.md#test-a-player-link-offline) to see how a role expires.

## Try a catalog check

Two identical rows appear in a vehicle menu. Run `python -m coapi inspect examples/duplicate.json` to identify the duplicate and `python -m coapi inspect examples/candidate.json` to check the corrected manifest. The first command intentionally reports a finding. Both work offline.

```mermaid
flowchart LR
    A[Provider manifest] --> B[Dependency and catalog checks]
    C[Workbench sessions] --> D[Log comparison]
    B --> E[Operator review]
    D --> E
    E --> F[Local incident notes]
    E --> G[Package receipt]
  G --> H[Verify release download]
  I[GitHub activity] --> J[Validate source and recover gaps]
  J --> K[Discord delivery receipt]
```

## First five minutes

Use Python 3.11 or newer with SQLite FTS5. From the repository root, run the temporary demo. It needs no account and leaves no case database behind.

```sh
python -m coapi demo
```

To keep your own local incident log, try a missing preview.

```sh
python -m coapi init
python -m coapi record preview-missing "Workbench preview disappeared after a provider update."
python -m coapi search preview
```

The search returns the recorded note, its time and a compatibility assessment. Unknown engine or provider versions stay unknown. A search match never approves a release.

## Tools

| Goal | Starting point |
| --- | --- |
| Compare providers and dependencies | `python -m coapi compare examples/baseline.json examples/candidate.json` |
| Plan reviews against one evidence snapshot | `python -m coapi review-plan examples/review.json` |
| Compare Workbench sessions | `python -m coapi triage before.log after.log` |
| Match downloaded bytes to a revision | [Stamp and verify](docs/field-guide.md#match-the-delivery-to-the-build) |
| Check duplicate provider IDs or a missing scenario | `python -m coapi audit Server.json` |
| Count repeated error signatures without printing player details | `python -m coapi log console.log` |
| Connect a local program to the Brain | [Loopback API](docs/operations.md#local-api) |
| Post public development updates in one Discord guild | [Discord setup](docs/operations.md#discord) |
| See how repeated deliveries are handled | `python examples/supply_receipts.py` |
| Run the test suite | `python -m unittest discover -s tests` |

## Community edition

The community edition includes the local Brain and its API, the diagnostic framework, Workbench and server helpers, and a small Discord feed bot. The account-linking and contribution libraries are for integration testing. They require trusted provider connections before use with real players or payments. See [release notes](CHANGELOG.md) and [roadmap](docs/roadmap.md).

Support is voluntary. Give once or monthly on [Ko-fi](https://ko-fi.com/conflictoperations). Connect Discord on Ko-fi for the optional Supporter role. Type `/support` in Discord for recognition options. Every player gets the same gameplay access.

Free and source-available under the [Conflict Operations Community License](LICENSE). Original project by [synlo](https://github.com/synlo). See [rights and attribution](NOTICE.md) and [security reporting](SECURITY.md).
