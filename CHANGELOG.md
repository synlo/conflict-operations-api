# Release notes

## Development tools · In review

- Compare factions by player-hours across independent sessions. Separate PvP, AI, friendly fire and suicide outcomes. Replay interval samples without mixing server generations. Missing evidence stays unknown.

- Require fresh dependency records for revised providers, including the runtime. An empty list now differs from a missing declaration.
- Check inherited catalog references, trace the tests affected by a change and reject stale evidence.
- Compare frame timing under matched loads and build bounded, relative Perfetto traces from allowlisted observations.
- Exercise inventory transfers and player state with generated sequences. These offline checks carry no release authority.

Run `python -m unittest discover -s tests` from the repository root. For generated tests, install `hypothesis==6.165.11` in an isolated development environment. Set `COAPI_EXPANDED_QA=1` to run 500 examples per model. Retain the minimized failing sequence as a focused regression before changing the model.

## Everon 2.5.33 · In development

- [Christmas infantry changes](releases/2.5.33.md) include a [carry limit example](coapi/framework/carry.py) with synthetic inventory tests.

## Everon 2.5.32 · Private testing

- [Review the candidate changes](releases/2.5.32.md) and [compare busy sessions](coapi/framework/busy_windows.py) using aggregate data.

## Everon 2.5.31 · Connection stability

- [Read the hotfix notes](releases/2.5.31.md) for the temporary equipment change.
- [Measure successful returns](coapi/framework/connection_windows.py) separately from reconnect attempts.

## Everon 2.5.30 · Busy-session performance

- [Read the player notes](releases/2.5.30.md) for the patrol changes and the live Kinetic checks.
- [Compare client reports and server intervals](coapi/framework/frame_diagnostics.py) without counting missing samples as smooth frames.

## Everon 2.5.29 · Game Master streaming and deployment

- [See the player notes](releases/2.5.29.md) for the editor loading changes, patrol scheduling and first deployment measurements.

- [Compare two controlled replays](coapi/framework/frame_compare.py) with `compare_replays`. Keep engine, provider order, placement layout, orders and measurement window identical. A change to any of them invalidates the pair.
- Check character, occupied seat, ammunition, moving vehicle and vehicle fire counts separately. An inactive baseline or more than 10% variation in any count suppresses the FPS percentage. [Run the synthetic examples](tests/test_frame_compare.py) to see the boundary cases.
- The existing five-minute server comparison still works with the same input format.

## 0.5.2 · One-code linking and connection windows

- [Issue a private code](coapi/community/links.py) with `begin(..., direct=True)`. [Complete the link](coapi/api/proofs.py) from a verified server claim. The original two-step method remains available for existing integrations. [See the player instructions](releases/2.5.28.md).

- [Group connection failures](coapi/framework/connection_windows.py) by distinct players and separate repeated drops from simultaneous departures. [The tests](tests/test_connection_windows.py) use synthetic events.
- Pass one boot at a time. Use elapsed seconds, a unique event sequence, and an ephemeral integer alias that survives rejoins. Keep the last 20 minutes of events. Mark missing intervals with `coverage_gap=True`.
- The 15-minute summary counts affected players. A burst requires three players in 15 seconds or five in 30 seconds, ending within the last two minutes. A low return signal requires at least five completed ten-minute windows and fewer than 40% returning. These signals help operators pick a time to investigate. They cannot determine why a player left.

```python
from coapi.framework.connection_windows import Event, summarize

rows = [Event(20, 1, 7, "timeout"), Event(110, 2, 7, "join")]
print(summarize(rows, now=650)["returns_10m"])  # 1
```

## 0.5.1 · Comparable server frame rates

- Pair five-minute observations with similar player, AI and vehicle counts and mission ages.
- Compare median and lower-tail performance. Display how many blocks have no suitable match.
- Try the [sample observations](examples/frame-blocks.json) and [Everon development files](game/everon/README.md).
- Game updates now have separate release notes and source downloads.

## 0.5.0 · Regional network comparisons

- Compare two hosting locations from the same cities over seven days.
- Flag missing coverage and local regressions even when the regional median improves.
- Track sustained increases and recovery without treating a missed reading as success.

## 0.4.0 · Synchronization and recovery

- Track the last confirmed position for each GitHub feed during interruptions. Recover observable pull request changes from the source.
- Distinguish stale evidence, offline services and unknown state. Reject replaced repositories and abbreviated release identifiers.
- Check catalog parity and replicated actions against observations from the same build.
- Added an offline recovery walkthrough and release consistency tests. Existing incident databases remain compatible.

## 0.3.1 · Reliable community updates

- Recover a previous status snapshot after a partial write. Retry independent tasks with a capped delay.
- Track GitHub events across pages, notice missing history and group successful checks.
- Retry a confirmed unsent update. Keep an ambiguous delivery reserved until a moderator or adapter can check Discord.
- Added an offline recovery exercise and an operator checklist for small servers.

## 0.3.0 · Community operations

- Run `python -m coapi status` to check the local environment without contacting a server.
- Verify expiring server evidence, reject duplicate claims and check role removal with synthetic identities.
- Read issue, pull request and workflow updates in plain English. Unreviewed payload text stays out of chat.
- Keep supporter names opt-in. Monthly and overall totals appear separately in rounded groups of five or more contributors.

## 0.2.0 · Operator tools

- Inspect provider graphs, detect catalog conflicts and compare two manifests.
- Compare Workbench sessions without exporting raw log excerpts.
- Group read-only reviews by evidence and flag stale results.
- Bind package receipts to a version and full source revision.
- Explore synthetic examples, the field guide and eight local API routes.

Existing incident stores need no migration. Run `python -m coapi demo` after updating. This release changes the community tools only.

## 0.1.0 · Community preview

- Start an empty local incident database and search previous observations.
- Connect a local application with separate query and import credentials.
- Compare diagnostic outcomes, review duplicate mod IDs and summarize Workbench errors.
- Deliver public repository activity to a dedicated Discord bot.
- Test notification controls, player-linking proofs and supporter accounting in isolation.

The game-server version has its own release cycle. Installing this package does not install an Arma addon or grant access to hosted services.
