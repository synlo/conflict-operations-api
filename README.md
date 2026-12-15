![Conflict Operations on Everon](assets/conflict-operations-everon.png)

# Conflict Operations Framework

When a Workbench preview goes missing after a mod update, the first question is often *have we seen this before?* The Brain stores incident notes, searches them locally and shows which details match the current environment. The framework also checks server configuration, summarizes logs and connects development activity to Discord.

[Play on Everon](https://reforger.armaplatform.com/workshop/214D2C8E8B057F3C) · [Join Discord](https://discord.gg/JhcPQbXdEB) · [Operator guide](docs/operations.md) · [Contribute](CONTRIBUTING.md)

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
| Check duplicate provider IDs or a missing scenario | `python -m coapi audit Server.json` |
| Count repeated error signatures without printing player details | `python -m coapi log console.log` |
| Connect a local program to the Brain | [Loopback API](docs/operations.md#local-api) |
| Post public development updates in one Discord guild | [Discord setup](docs/operations.md#discord) |
| See how repeated deliveries are handled | `python examples/supply_receipts.py` |
| Run the test suite | `python -m unittest discover -s tests` |

## Community edition

The 0.1 series includes the local Brain and its API, the diagnostic framework, Workbench and server helpers, and a small Discord feed bot. The account-linking and contribution libraries are for integration testing. They require trusted provider connections before use with real players or payments. See [release notes](CHANGELOG.md) and [roadmap](docs/roadmap.md).

Support is voluntary. Join the community Discord to find the current support options. Every player gets the same gameplay access.

Free and source-available under the [Conflict Operations Community License](LICENSE). Original project by [synlo](https://github.com/synlo). See [rights and attribution](NOTICE.md) and [security reporting](SECURITY.md).
